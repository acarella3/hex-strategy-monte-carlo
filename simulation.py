import random
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Set

# --- 1. GEOMETRIA ESAGONALE & GRAFO ---
HEX_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
Edge = Tuple[Tuple[int, int], Tuple[int, int]]
MAX_FEMALES_PER_PLAYER = 20

def make_edge(c1: Tuple[int, int], c2: Tuple[int, int]) -> Edge:
    return (c1, c2) if c1 < c2 else (c2, c1)

def generate_hex_grid(radius: int = 5) -> List[Tuple[int, int]]:
    coords = []
    for q in range(-radius, radius + 1):
        r1 = max(-radius, -q - radius)
        r2 = min(radius, -q + radius)
        for r in range(r1, r2 + 1):
            coords.append((q, r))
    return coords  # 91 esagoni

def get_neighbors(coord: Tuple[int, int], valid_coords: Set[Tuple[int, int]]) -> List[Tuple[int, int]]:
    q, r = coord
    return [(q + dq, r + dr) for dq, dr in HEX_DIRECTIONS if (q + dq, r + dr) in valid_coords]

def hex_distance(c1: Tuple[int, int], c2: Tuple[int, int]) -> int:
    q1, r1 = c1
    q2, r2 = c2
    return max(abs(q1 - q2), abs(r1 - r2), abs((-q1 - r1) - (-q2 - r2)))

NIGHT_DECK = ['N_AVAMPOSTO', 'N_RIFUGIO', 'N_PALUDI', 'N_BLINDATO']
DAY_DECK = ['D_CUORE', 'D_RISERVA', 'D_ECOSISTEMA', 'D_EGEMONIA']

# --- 2. STRUTTURE DATI DEL GIOCO (Co-occupazione + Obiettivi + Gruppi) ---
@dataclass
class Tile:
    coord: Tuple[int, int]
    terrain: str  # 'foresta', 'montagna', 'palude', 'gruppo', 'deserto', 'partenza'
    revealed: bool = False
    females_by_player: Dict[int, int] = field(default_factory=dict)
    has_tree: bool = False
    group_pid: Optional[int] = None  # Solo per i 6 territori 'gruppo' (0..5)

    def max_capacity(self) -> int:
        return 4 if self.terrain in ('foresta', 'partenza') else 3

    def total_females(self) -> int:
        return sum(self.females_by_player.values())

    def get_females(self, pid: int) -> int:
        return self.females_by_player.get(pid, 0)

    def add_female(self, pid: int, count: int = 1):
        self.females_by_player[pid] = self.females_by_player.get(pid, 0) + count

    def remove_female(self, pid: int, count: int = 1):
        curr = self.females_by_player.get(pid, 0)
        if curr <= count:
            self.females_by_player.pop(pid, None)
        else:
            self.females_by_player[pid] = curr - count

    def food_production_for(self, pid: int) -> int:
        f = self.get_females(pid)
        if f == 0:
            return 0
        if self.terrain in ('palude', 'montagna'):
            return 1 if f in (1, 2) else 2
        elif self.terrain == 'foresta':
            base = min(f, 3)
            return base + (3 if self.has_tree else 0)
        elif self.terrain == 'partenza':
            return min(f, 3)
        return 0

@dataclass
class Player:
    pid: int
    archetype: str
    alpha_pos: Tuple[int, int]
    cubs: int = 0
    aid_cards: int = 1
    leftover_food: int = 0
    points: int = 0
    tiles_revealed: int = 0
    night_objectives: List[str] = field(default_factory=list)
    completed_night: Set[str] = field(default_factory=set)
    day_objective: Optional[str] = None
    day_done: bool = False
    group_targets: Set[Tuple[int, int]] = field(default_factory=set)
    completed_groups: Set[Tuple[int, int]] = field(default_factory=set)

# --- 3. MOTORE DI SIMULAZIONE V1.0 ---
class GorillaGameSim:
    def __init__(self, num_players: int = 6, archetypes: List[str] = None):
        self.coords = generate_hex_grid(5)
        self.valid_coords = set(self.coords)
        self.board: Dict[Tuple[int, int], Tile] = {}
        # Spigoli con maschi Beta: Edge -> (owner_pid, count)
        self.edge_betas: Dict[Edge, Tuple[int, int]] = {}
        self.num_players = num_players
        self.phase = 'NIGHT'
        self.turn = 0

        corners = [(5, 0), (0, 5), (-5, 5), (-5, 0), (0, -5), (5, -5)]
        corner_set = set(corners)

        # Esatta distribuzione degli 85 esagoni interni/bordo + 6 partenze = 91
        non_start_terrains = (
            ['foresta'] * 25 +   # 23 base + 2 speciali (bonus/malus)
            ['montagna'] * 25 +  # 23 base + 2 speciali
            ['palude'] * 25 +    # 23 base + 2 speciali
            ['gruppo'] * 6 +
            ['deserto'] * 4
        )
        random.shuffle(non_start_terrains)

        group_ids = list(range(6))
        random.shuffle(group_ids)
        g_idx = 0

        idx = 0
        for coord in self.coords:
            if coord in corner_set:
                self.board[coord] = Tile(coord=coord, terrain='partenza')
            else:
                t_type = non_start_terrains[idx]
                idx += 1
                g_owner = None
                if t_type == 'gruppo':
                    g_owner = group_ids[g_idx]
                    g_idx += 1
                self.board[coord] = Tile(coord=coord, terrain=t_type, group_pid=g_owner)

        if not archetypes:
            archetypes = (['rusher', 'ecobuilder', 'aggressor'] * 2)[:num_players]

        self.players: List[Player] = []
        for i in range(num_players):
            start = corners[i]
            self.board[start].revealed = True
            self.board[start].add_female(i, 2)
            first_night = random.choice(NIGHT_DECK)
            self.players.append(Player(
                pid=i,
                archetype=archetypes[i],
                alpha_pos=start,
                night_objectives=[first_night]
            ))

    def get_player_total_females(self, pid: int) -> int:
        return sum(t.get_females(pid) for t in self.board.values())

    def get_player_tiles(self, pid: int) -> List[Tile]:
        return [t for t in self.board.values() if t.get_females(pid) > 0]

    def has_enemy_alpha(self, coord: Tuple[int, int], my_pid: int) -> bool:
        return any(other.alpha_pos == coord for other in self.players if other.pid != my_pid)

    def get_tile_betas_for(self, coord: Tuple[int, int], defender_pid: int) -> int:
        total = 0
        for n in get_neighbors(coord, self.valid_coords):
            edge = make_edge(coord, n)
            if edge in self.edge_betas and self.edge_betas[edge][0] == defender_pid:
                total += self.edge_betas[edge][1]
        return total

    def get_connected_revealed(self, start_coord: Tuple[int, int]) -> Set[Tuple[int, int]]:
        visited = {start_coord}
        queue = deque([start_coord])
        while queue:
            curr = queue.popleft()
            for n in get_neighbors(curr, self.valid_coords):
                if n not in visited and self.board[n].revealed:
                    visited.add(n)
                    queue.append(n)
        return visited

    def reveal_tile(self, player: Player, tile: Tile):
        if tile.revealed:
            return
        tile.revealed = True
        player.tiles_revealed += 1

        if tile.terrain == 'foresta':
            player.cubs += 1
        elif tile.terrain == 'palude':
            player.aid_cards += 1
        elif tile.terrain == 'montagna':
            unrevealed = [self.board[c] for c in get_neighbors(tile.coord, self.valid_coords)
                          if not self.board[c].revealed]
            if unrevealed:
                random.choice(unrevealed).revealed = True
        elif tile.terrain == 'gruppo' and tile.group_pid is not None:
            if tile.group_pid == player.pid:
                # Scoperto il proprio territorio gruppo -> pesca un secondo obiettivo Notte!
                available_nights = [o for o in NIGHT_DECK if o not in player.night_objectives]
                if available_nights:
                    player.night_objectives.append(random.choice(available_nights))
            elif tile.group_pid < self.num_players:
                # Scoperto territorio gruppo di un altro giocatore -> diventa obiettivo (+5 pt) per lui
                self.players[tile.group_pid].group_targets.add(tile.coord)

    def play_turn(self, p: Player):
        owned_tiles = self.get_player_tiles(p.pid)
        food = sum(t.food_production_for(p.pid) for t in owned_tiles)
        p.aid_cards += 1

        # 1. Movimento Alpha (1 cibo): esplora o entra in una casella (bloccato se c'e' un altro Alpha)
        adj_coords = [c for c in get_neighbors(p.alpha_pos, self.valid_coords)
                      if not self.has_enemy_alpha(c, p.pid)]
        if food >= 1 and adj_coords:
            unrevealed = [self.board[c] for c in adj_coords if not self.board[c].revealed]
            enemy_occupied = [self.board[c] for c in adj_coords
                              if self.board[c].revealed and any(k != p.pid for k in self.board[c].females_by_player)]

            target_tile = None
            if p.archetype == 'aggressor' and enemy_occupied:
                target_tile = random.choice(enemy_occupied)
            elif unrevealed:
                target_tile = random.choice(unrevealed)
            elif enemy_occupied and random.random() < 0.4:
                target_tile = random.choice(enemy_occupied)

            if target_tile:
                food -= 1
                p.alpha_pos = target_tile.coord
                self.reveal_tile(p, target_tile)

        # 2. Attacco dall'INTERNO della casella in cui si trova l'Alpha
        alpha_tile = self.board[p.alpha_pos]
        enemies_here = [pid for pid, cnt in alpha_tile.females_by_player.items() if pid != p.pid and cnt > 0]
        if enemies_here and food >= 1:
            target_pid = random.choice(enemies_here)
            defender = self.players[target_pid]
            betas = self.get_tile_betas_for(alpha_tile.coord, target_pid)
            beta_cost = betas * (betas + 1) // 2
            defense_card = min(1, defender.leftover_food)
            enemy_f = alpha_tile.get_females(target_pid)

            cost_one_female = beta_cost + enemy_f + defense_card
            if food >= cost_one_female and self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER:
                food -= cost_one_female
                if betas > 0:
                    for adj in get_neighbors(alpha_tile.coord, self.valid_coords):
                        edge = make_edge(alpha_tile.coord, adj)
                        if edge in self.edge_betas and self.edge_betas[edge][0] == target_pid:
                            del self.edge_betas[edge]
                alpha_tile.remove_female(target_pid, 1)
                alpha_tile.add_female(p.pid, 1)

                enemy_f_rem = alpha_tile.get_females(target_pid)
                if p.archetype == 'aggressor' and enemy_f_rem > 0 and food >= enemy_f_rem:
                    if self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER:
                        food -= enemy_f_rem
                        alpha_tile.remove_female(target_pid, 1)
                        alpha_tile.add_female(p.pid, 1)

        # 3. Costruzione Albero (EcoBuilder su Foresta con 4 femmine totali)
        owned_tiles = self.get_player_tiles(p.pid)
        if p.archetype == 'ecobuilder':
            for t in owned_tiles:
                if t.terrain == 'foresta' and t.total_females() == 4 and not t.has_tree and food >= 1:
                    food -= 1
                    t.has_tree = True
                    break

        # 4. Nascita / Crescita Femmine (rispettando il limite massimo di 20 femmine)
        valid_spawn_tiles = self._get_valid_spawn_tiles(p, owned_tiles)
        if valid_spawn_tiles:
            if p.archetype == 'ecobuilder':
                valid_spawn_tiles.sort(key=lambda x: (x.terrain != 'foresta', x.total_females()))
            else:
                valid_spawn_tiles.sort(key=lambda x: x.total_females())

            for target in valid_spawn_tiles:
                while (p.cubs > 0 and food >= 1 and target.total_females() < target.max_capacity()
                       and self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER):
                    p.cubs -= 1
                    target.add_female(p.pid, 1)
                    food -= 1
                while (food >= 2 and target.total_females() < target.max_capacity()
                       and self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER):
                    target.add_female(p.pid, 1)
                    food -= 2

        # 5. Movimento Femmine per espansione (1 cibo -> sposta 1 femmina su casella adiacente rivelata)
        if food >= 1:
            owned_tiles = self.get_player_tiles(p.pid)
            for t in owned_tiles:
                if t.get_females(p.pid) >= 2 and food >= 1:
                    adj_revealed = [self.board[c] for c in get_neighbors(t.coord, self.valid_coords)
                                    if self.board[c].revealed and self.board[c].total_females() < self.board[c].max_capacity()
                                    and self.board[c].get_females(p.pid) == 0]
                    if adj_revealed:
                        dest = random.choice(adj_revealed)
                        t.remove_female(p.pid, 1)
                        dest.add_female(p.pid, 1)
                        food -= 1

        # 6. Posizionamento Beta difensivi su componente connessa (1 cibo)
        if food == 1 and owned_tiles:
            connected = self.get_connected_revealed(owned_tiles[0].coord)
            frontier_tiles = [self.board[c] for c in connected if self.board[c].get_females(p.pid) > 0]
            if frontier_tiles:
                def_tile = random.choice(frontier_tiles)
                adj_coords = get_neighbors(def_tile.coord, self.valid_coords)
                if adj_coords:
                    edge = make_edge(def_tile.coord, random.choice(adj_coords))
                    curr_owner, curr_cnt = self.edge_betas.get(edge, (p.pid, 0))
                    if curr_owner == p.pid and curr_cnt < 2:
                        self.edge_betas[edge] = (p.pid, curr_cnt + 1)
                        food = 0

        p.leftover_food = food

        # 7. Verifica Obiettivi Notte, Giorno e Territori Gruppo
        self.evaluate_player_objectives(p)

    def _is_night_objective_met(self, p: Player, obj_name: str, owned_tiles: List[Tile]) -> bool:
        if obj_name == 'N_AVAMPOSTO':
            # Controlla almeno 2 esagoni nella corona a raggio <= 3 dal centro e rivela >= 6 territori
            inner_controlled = sum(1 for t in owned_tiles if hex_distance(t.coord, (0, 0)) <= 3)
            return inner_controlled >= 2 and p.tiles_revealed >= 6

        elif obj_name == 'N_RIFUGIO':
            # Riempi 1 Foresta (con Albero) + 1 terreno adiacente (Palude o Montagna) al massimo
            for t in owned_tiles:
                if t.terrain == 'foresta' and t.has_tree and t.total_females() == t.max_capacity():
                    for n in get_neighbors(t.coord, self.valid_coords):
                        nt = self.board[n]
                        if nt.terrain in ('palude', 'montagna') and nt.get_females(p.pid) > 0 and nt.total_females() == nt.max_capacity():
                            return True
            return False

        elif obj_name == 'N_PALUDI':
            # Controlla almeno 4 Paludi
            return sum(1 for t in owned_tiles if t.terrain == 'palude') >= 4

        elif obj_name == 'N_BLINDATO':
            # Controlla almeno 3 territori difesi complessivamente da >= 4 maschi Beta sui bordi
            if len(owned_tiles) < 3:
                return False
            total_betas = sum(cnt for owner, cnt in self.edge_betas.values() if owner == p.pid)
            return total_betas >= 4

        return False

    def _is_day_objective_met(self, p: Player, obj_name: str, owned_tiles: List[Tile]) -> bool:
        if obj_name == 'D_CUORE':
            # Controlla il centro (0,0) + almeno 2 esagoni adiacenti (anello a raggio 1)
            center_ok = self.board[(0, 0)].get_females(p.pid) > 0
            ring1_cnt = sum(1 for n in get_neighbors((0, 0), self.valid_coords) if self.board[n].get_females(p.pid) > 0)
            return center_ok and ring1_cnt >= 2

        elif obj_name == 'D_RISERVA':
            # Controlla 4 territori pieni (2 Montagne, 1 Palude, 1 Foresta)
            full_m = sum(1 for t in owned_tiles if t.terrain == 'montagna' and t.total_females() == t.max_capacity())
            full_p = sum(1 for t in owned_tiles if t.terrain == 'palude' and t.total_females() == t.max_capacity())
            full_f = sum(1 for t in owned_tiles if t.terrain == 'foresta' and t.total_females() == t.max_capacity())
            return full_m >= 2 and full_p >= 1 and full_f >= 1

        elif obj_name == 'D_ECOSISTEMA':
            # Controlla almeno 3 Foreste con Albero, 3 Montagne e 3 Paludi
            f_tree = sum(1 for t in owned_tiles if t.terrain == 'foresta' and t.has_tree)
            m_cnt = sum(1 for t in owned_tiles if t.terrain == 'montagna')
            p_cnt = sum(1 for t in owned_tiles if t.terrain == 'palude')
            return f_tree >= 3 and m_cnt >= 3 and p_cnt >= 3

        elif obj_name == 'D_EGEMONIA':
            # Controlla almeno 11 territori totali
            return len(owned_tiles) >= 11

        return False

    def evaluate_player_objectives(self, p: Player):
        owned_tiles = self.get_player_tiles(p.pid)

        # A. Verifica obiettivi Gruppo (piazzare almeno 1 femmina sul proprio esagono Gruppo scoperto da altri)
        for g_coord in p.group_targets:
            if g_coord not in p.completed_groups and self.board[g_coord].get_females(p.pid) >= 1:
                p.completed_groups.add(g_coord)
                p.points += 5

        # B. Verifica obiettivi Notte (5 punti ciascuno)
        for n_obj in p.night_objectives:
            if n_obj not in p.completed_night and self._is_night_objective_met(p, n_obj, owned_tiles):
                p.completed_night.add(n_obj)
                p.points += 5
                p.aid_cards += 1
                # Transizione globale Notte -> Giorno: tutti pescano l'obiettivo Giorno
                if self.phase == 'NIGHT':
                    self.phase = 'DAY'
                    for pl in self.players:
                        if pl.day_objective is None:
                            pl.day_objective = random.choice(DAY_DECK)

        # C. Verifica obiettivo Giorno (8 punti)
        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            if self._is_day_objective_met(p, p.day_objective, owned_tiles):
                p.day_done = True
                p.points += 8

    def _get_valid_spawn_tiles(self, p: Player, owned_tiles: List[Tile]) -> List[Tile]:
        candidates = set()
        for t in owned_tiles:
            if t.total_females() < t.max_capacity():
                candidates.add(t.coord)
            for n_coord in get_neighbors(t.coord, self.valid_coords):
                n_tile = self.board[n_coord]
                if n_tile.revealed and n_tile.total_females() == 0:
                    candidates.add(n_coord)
        return [self.board[c] for c in candidates]

    def calculate_final_winner(self) -> str:
        max_f = max(self.get_player_total_females(p.pid) for p in self.players)
        max_t = max(len(self.get_player_tiles(p.pid)) for p in self.players)
        for p in self.players:
            if self.get_player_total_females(p.pid) == max_f and max_f > 0:
                p.points += 3
            if len(self.get_player_tiles(p.pid)) == max_t and max_t > 0:
                p.points += 3
        winner = max(self.players, key=lambda x: (x.points, self.get_player_total_females(x.pid)))
        return winner.archetype

    def run(self, max_turns: int = 50) -> Tuple[str, int, int]:
        for t in range(1, max_turns + 1):
            self.turn = t
            for p in self.players:
                self.play_turn(p)
            if any(p.day_done for p in self.players):
                trees = sum(1 for tile in self.board.values() if tile.has_tree)
                return self.calculate_final_winner(), t, trees
        trees = sum(1 for tile in self.board.values() if tile.has_tree)
        return self.calculate_final_winner(), max_turns, trees

# --- 4. ESECUZIONE MONTE CARLO ---
if __name__ == "__main__":
    N_SIMS = 2000
    wins = {'rusher': 0, 'ecobuilder': 0, 'aggressor': 0}
    total_turns = 0
    total_trees = 0
    obj_drawn = {k: 0 for k in NIGHT_DECK + DAY_DECK}
    obj_completed = {k: 0 for k in NIGHT_DECK + DAY_DECK}

    for _ in range(N_SIMS):
        archetypes = ['rusher', 'ecobuilder', 'aggressor'] * 2
        random.shuffle(archetypes)
        sim = GorillaGameSim(num_players=6, archetypes=archetypes)
        winner, turns, trees = sim.run(max_turns=40)
        wins[winner] += 1
        total_turns += turns
        total_trees += trees

        for pl in sim.players:
            for no in pl.night_objectives:
                obj_drawn[no] += 1
                if no in pl.completed_night:
                    obj_completed[no] += 1
            if pl.day_objective:
                obj_drawn[pl.day_objective] += 1
                if pl.day_done:
                    obj_completed[pl.day_objective] += 1

    print(f"Simulazioni v1.2: {N_SIMS} (6 Giocatori) | Durata media: {total_turns / N_SIMS:.1f} turni | Alberi medi: {total_trees / N_SIMS:.2f}")
    for k, v in wins.items():
        print(f"Archetipo {k:12s}: {v / N_SIMS * 100:.1f}% vittorie")

    print("\n--- Bilanciamento Carte Obiettivo (% completamento quando pescate) ---")
    for obj in NIGHT_DECK + DAY_DECK:
        rate = (obj_completed[obj] / obj_drawn[obj] * 100) if obj_drawn[obj] > 0 else 0
        print(f"{obj:14s}: {rate:5.1f}% ({obj_completed[obj]}/{obj_drawn[obj]})")