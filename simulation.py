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

NIGHT_DECK = [
    'N_CLUST_2P_1M', 'N_CLUST_2F_1P', 'N_CLUST_2M_1F', 'N_CLUST_1F_1P_1M',
    'N_COL_4_PALUDI', 'N_COL_4_MONTAGNE', 'N_COL_4_FORESTE', 'N_COL_ALBERO',
    'N_POS_AVAMPOSTO', 'N_POS_FRONTIERA', 'N_DIF_BLINDATO', 'N_POP_BRANCO'
]

DAY_DECK = [
    'D_CUORE', 'D_RISERVA_TIPO', 'D_RISERVA_CLUST',
    'D_ECOSISTEMA', 'D_EGEMONIA', 'D_POPOLAZIONE'
]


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
        self.night_deck = NIGHT_DECK.copy()
        random.shuffle(self.night_deck)
        self.day_deck = DAY_DECK.copy()
        random.shuffle(self.day_deck)

        corners = [(5, 0), (0, 5), (-5, 5), (-5, 0), (0, -5), (5, -5)]
        corner_set = set(corners)

        non_start_terrains = (
            ['foresta'] * 25 +
            ['montagna'] * 25 +
            ['palude'] * 25 +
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
            first_night = self.night_deck.pop()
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

    def _trigger_group_tile(self, player: Player, tile: Tile):
        if tile.terrain != 'gruppo' or tile.group_pid is None:
            return
        if tile.group_pid == player.pid:
            # Pesca dal mazzo condiviso senza reinserimento: zero duplicati possibili!
            if self.night_deck:
                player.night_objectives.append(self.night_deck.pop())
        elif tile.group_pid < self.num_players:
            self.players[tile.group_pid].group_targets.add(tile.coord)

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
                scouted = random.choice(unrevealed)
                scouted.revealed = True
                # Anche se svelato dalla montagna, il territorio Gruppo si attiva comunque!
                self._trigger_group_tile(player, scouted)
        elif tile.terrain == 'gruppo':
            self._trigger_group_tile(player, tile)

    def _score_tile_for_player(self, p: Player, tile: Tile) -> float:
        """Mattoncino unico di Utility AI: valuta quanto una casella aiuta gli obiettivi + la strategia."""
        score = 0.0
        owned_tiles = self.get_player_tiles(p.pid)
        owned_coords = {t.coord for t in owned_tiles}
        is_adjacent_to_owned = any(n in owned_coords for n in get_neighbors(tile.coord, self.valid_coords))

        # 1. Bonus massimo per i propri territori Gruppo scoperti da altri (+5 pt immediati)
        if tile.coord in (p.group_targets - p.completed_groups):
            score += 150.0

        # 2. Valutazione in base agli Obiettivi Attivi (Notte + Giorno)
        active_objs = [o for o in p.night_objectives if o not in p.completed_night]
        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            active_objs.append(p.day_objective)

        for obj in active_objs:
            if obj == 'D_CUORE':
                dist = hex_distance(tile.coord, (0, 0))
                if dist == 0:
                    score += 140.0
                elif dist == 1:
                    score += 100.0
                else:
                    score += max(0.0, 50.0 - dist * 10.0)

            elif obj == 'N_POS_AVAMPOSTO':
                if hex_distance(tile.coord, (0, 0)) <= 3 and tile.get_females(p.pid) == 0:
                    score += 80.0

            elif obj == 'N_POS_FRONTIERA' and owned_coords:
                max_d = max(hex_distance(tile.coord, oc) for oc in owned_coords)
                if max_d >= 5:
                    score += 110.0
                else:
                    score += max_d * 12.0

            elif obj.startswith('N_CLUST_'):
                # Premia enormemente i terreni mancanti ADIACENTI a quelli gia' posseduti!
                if is_adjacent_to_owned and tile.get_females(p.pid) == 0:
                    if ('2P' in obj or '1P' in obj) and tile.terrain == 'palude':
                        score += 95.0
                    if ('2F' in obj or '1F' in obj) and tile.terrain == 'foresta':
                        score += 95.0
                    if ('2M' in obj or '1M' in obj) and tile.terrain == 'montagna':
                        score += 95.0

            elif obj in ('N_COL_4_PALUDI', 'D_ECOSISTEMA') and tile.terrain == 'palude' and tile.get_females(p.pid) == 0:
                score += 85.0
            elif obj in ('N_COL_4_MONTAGNE', 'D_ECOSISTEMA') and tile.terrain == 'montagna' and tile.get_females(p.pid) == 0:
                score += 85.0
            elif obj in ('N_COL_4_FORESTE', 'N_COL_ALBERO', 'D_ECOSISTEMA') and tile.terrain == 'foresta':
                if tile.get_females(p.pid) == 0 or ('ALBERO' in obj or obj == 'D_ECOSISTEMA') and not tile.has_tree:
                    score += 85.0

            elif obj in ('D_RISERVA_TIPO', 'D_RISERVA_CLUST'):
                # Premia riempire fino all'orlo le caselle gia' iniziate!
                if tile.get_females(p.pid) > 0 and tile.total_females() < tile.max_capacity():
                    score += 75.0 + (tile.total_females() * 15.0)
                elif obj == 'D_RISERVA_CLUST' and is_adjacent_to_owned:
                    score += 65.0

            elif obj in ('D_EGEMONIA', 'N_POP_BRANCO', 'D_POPOLAZIONE'):
                if tile.get_females(p.pid) == 0:
                    score += 60.0

        # 3. Bonus di Personalita' (Archetipo)
        if p.archetype == 'ecobuilder' and tile.terrain == 'foresta' and not tile.has_tree:
            score += 45.0
        elif p.archetype == 'rusher' and tile.get_females(p.pid) == 0:
            score += 35.0
        elif p.archetype == 'aggressor' and any(k != p.pid for k in tile.females_by_player):
            score += 45.0

        return score

    def _move_alpha_smart(self, p: Player, food: int, prefer_enemies: bool = False) -> int:
        if food < 1:
            return food
        adj_coords = [c for c in get_neighbors(p.alpha_pos, self.valid_coords)
                      if not self.has_enemy_alpha(c, p.pid)]
        if not adj_coords:
            return food

        # Trova le caselle rivelate con utilita' piu' alta su tutta la mappa per orientare il cammino
        revealed_tiles = [t for t in self.board.values() if t.revealed]
        best_map_tiles = sorted(revealed_tiles, key=lambda t: self._score_tile_for_player(p, t), reverse=True)[:5]

        best_choice = None
        best_step_score = -1.0

        for c in adj_coords:
            t = self.board[c]
            step_score = 0.0
            if not t.revealed:
                # Valore base dell'esplorazione
                step_score = 55.0 if p.archetype == 'rusher' else 45.0
            else:
                step_score = self._score_tile_for_player(p, t)
                if prefer_enemies and any(k != p.pid for k in t.females_by_player):
                    step_score += 40.0

            # Aggiunge attrazione gravitazionale verso le migliori caselle obiettivo della mappa
            if best_map_tiles:
                min_dist = min(hex_distance(c, bt.coord) for bt in best_map_tiles)
                curr_dist = min(hex_distance(p.alpha_pos, bt.coord) for bt in best_map_tiles)
                if min_dist < curr_dist:
                    step_score += 30.0

            if step_score > best_step_score:
                best_step_score = step_score
                best_choice = t

        if best_choice and best_step_score > 10.0:
            food -= 1
            p.alpha_pos = best_choice.coord
            self.reveal_tile(p, best_choice)
        return food

    def _execute_alpha_attack(self, p: Player, food: int, aggressive: bool = False) -> int:
        alpha_tile = self.board[p.alpha_pos]
        enemies_here = [pid for pid, cnt in alpha_tile.females_by_player.items() if pid != p.pid and cnt > 0]
        if not enemies_here or food < 1:
            return food

        target_pid = random.choice(enemies_here)
        defender = self.players[target_pid]
        betas = self.get_tile_betas_for(alpha_tile.coord, target_pid)
        beta_cost = betas * (betas + 1) // 2
        defense_card = min(1, defender.leftover_food)
        enemy_f = alpha_tile.get_females(target_pid)

        cost_one = beta_cost + enemy_f + defense_card
        if food >= cost_one and self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER:
            food -= cost_one
            if betas > 0:
                for adj in get_neighbors(alpha_tile.coord, self.valid_coords):
                    edge = make_edge(alpha_tile.coord, adj)
                    if edge in self.edge_betas and self.edge_betas[edge][0] == target_pid:
                        del self.edge_betas[edge]
            alpha_tile.remove_female(target_pid, 1)
            alpha_tile.add_female(p.pid, 1)

            enemy_f_rem = alpha_tile.get_females(target_pid)
            if aggressive and enemy_f_rem > 0 and food >= enemy_f_rem:
                if self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER:
                    food -= enemy_f_rem
                    alpha_tile.remove_female(target_pid, 1)
                    alpha_tile.add_female(p.pid, 1)
        return food

    def _spawn_and_expand(self, p: Player, food: int, priority_mode: str) -> int:
        owned_tiles = self.get_player_tiles(p.pid)
        valid_spawn = self._get_valid_spawn_tiles(p, owned_tiles)

        if valid_spawn:
            # Ordina tutte le caselle candidate usando il mattoncino di utilita' unificato!
            valid_spawn.sort(key=lambda t: self._score_tile_for_player(p, t), reverse=True)

            for target in valid_spawn:
                while (p.cubs > 0 and food >= 1 and target.total_females() < target.max_capacity()
                       and self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER):
                    p.cubs -= 1
                    target.add_female(p.pid, 1)
                    food -= 1
                while (food >= 2 and target.total_females() < target.max_capacity()
                       and self.get_player_total_females(p.pid) < MAX_FEMALES_PER_PLAYER):
                    target.add_female(p.pid, 1)
                    food -= 2

        # Spostamento femmine verso caselle adiacenti con punteggio di utilita' maggiore
        if food >= 1:
            for t in self.get_player_tiles(p.pid):
                if t.get_females(p.pid) >= 2 and food >= 1:
                    adj_rev = [self.board[c] for c in get_neighbors(t.coord, self.valid_coords)
                               if self.board[c].revealed and self.board[c].total_females() < self.board[c].max_capacity()
                               and self.board[c].get_females(p.pid) == 0]
                    if adj_rev:
                        adj_rev.sort(key=lambda x: self._score_tile_for_player(p, x), reverse=True)
                        dest = adj_rev[0]
                        t.remove_female(p.pid, 1)
                        dest.add_female(p.pid, 1)
                        food -= 1
        return food

    def _place_betas(self, p: Player, food: int, max_stack: int = 2) -> int:
        owned_tiles = self.get_player_tiles(p.pid)
        if food >= 1 and owned_tiles:
            connected = self.get_connected_revealed(owned_tiles[0].coord)
            frontier = [self.board[c] for c in connected if self.board[c].get_females(p.pid) > 0]
            if frontier:
                def_tile = random.choice(frontier)
                adj_coords = get_neighbors(def_tile.coord, self.valid_coords)
                if adj_coords:
                    edge = make_edge(def_tile.coord, random.choice(adj_coords))
                    curr_owner, curr_cnt = self.edge_betas.get(edge, (p.pid, 0))
                    if curr_owner == p.pid and curr_cnt < max_stack:
                        self.edge_betas[edge] = (p.pid, curr_cnt + 1)
                        food -= 1
        return food

    def play_turn(self, p: Player):
        owned_tiles = self.get_player_tiles(p.pid)
        food = sum(t.food_production_for(p.pid) for t in owned_tiles)
        p.aid_cards += 1

        # --- DECISIONI TOP-DOWN PER ARCHETIPO ---
        if p.archetype == 'rusher':
            # 1. Muove Alpha verso obiettivi/ignoto -> 2. Espande velocemente -> 3. Attacca solo se conveniente
            food = self._move_alpha_smart(p, food, prefer_enemies=False)
            food = self._spawn_and_expand(p, food, priority_mode='goal_and_spread')
            food = self._execute_alpha_attack(p, food, aggressive=False)
            if 'N_BLINDATO' in p.night_objectives and food >= 1:
                food = self._place_betas(p, food)

        elif p.archetype == 'ecobuilder':
            # 1. Cerca foreste -> 2. Costruisce Albero appena ha 4 femmine -> 3. Popola e blinda i confini
            food = self._move_alpha_smart(p, food, prefer_enemies=False)
            for t in self.get_player_tiles(p.pid):
                if t.terrain == 'foresta' and t.total_females() == 4 and not t.has_tree and food >= 1:
                    food -= 1
                    t.has_tree = True
                    break
            food = self._spawn_and_expand(p, food, priority_mode='forest_first')
            if food == 1:
                food = self._place_betas(p, food)

        elif p.archetype == 'aggressor':
            # 1. Punta i nemici con l'Alpha -> 2. Assalta a fondo -> 3. Rinforza i territori conquistati
            food = self._move_alpha_smart(p, food, prefer_enemies=True)
            food = self._execute_alpha_attack(p, food, aggressive=True)
            food = self._spawn_and_expand(p, food, priority_mode='goal_and_spread')
            if food == 1:
                food = self._place_betas(p, food)

        p.leftover_food = food
        self.evaluate_player_objectives(p)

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

    def _get_owned_clusters(self, owned_tiles: List[Tile]) -> List[List[Tile]]:
        """Trova tutte le componenti connesse (esagoni adiacenti) controllate dal giocatore."""
        owned_map = {t.coord: t for t in owned_tiles}
        visited = set()
        clusters = []
        for coord in owned_map:
            if coord not in visited:
                comp = []
                q = deque([coord])
                visited.add(coord)
                while q:
                    curr = q.popleft()
                    comp.append(owned_map[curr])
                    for n in get_neighbors(curr, self.valid_coords):
                        if n in owned_map and n not in visited:
                            visited.add(n)
                            q.append(n)
                clusters.append(comp)
        return clusters

    def _is_night_objective_met(self, p: Player, obj_name: str, owned_tiles: List[Tile]) -> bool:
        # 1. Famiglia Cluster Adiacenti (2+1 esagoni collegati)
        if obj_name.startswith('N_CLUST_'):
            for comp in self._get_owned_clusters(owned_tiles):
                f_cnt = sum(1 for t in comp if t.terrain == 'foresta')
                p_cnt = sum(1 for t in comp if t.terrain == 'palude')
                m_cnt = sum(1 for t in comp if t.terrain == 'montagna')
                if obj_name == 'N_CLUST_2P_1M' and p_cnt >= 2 and m_cnt >= 1:
                    return True
                elif obj_name == 'N_CLUST_2F_1P' and f_cnt >= 2 and p_cnt >= 1:
                    return True
                elif obj_name == 'N_CLUST_2M_1F' and m_cnt >= 2 and f_cnt >= 1:
                    return True
                elif obj_name == 'N_CLUST_1F_1P_1M' and f_cnt >= 1 and p_cnt >= 1 and m_cnt >= 1:
                    return True
            return False

        # 2. Famiglia Collezioni di Tipo
        elif obj_name == 'N_COL_4_PALUDI':
            return sum(1 for t in owned_tiles if t.terrain == 'palude') >= 4
        elif obj_name == 'N_COL_4_MONTAGNE':
            return sum(1 for t in owned_tiles if t.terrain == 'montagna') >= 4
        elif obj_name == 'N_COL_4_FORESTE':
            return sum(1 for t in owned_tiles if t.terrain == 'foresta') >= 4
        elif obj_name == 'N_COL_ALBERO':
            has_tree = any(t.terrain == 'foresta' and t.has_tree for t in owned_tiles)
            return has_tree and len(owned_tiles) >= 3

        # 3. Famiglia Posizione, Difesa e Popolazione
        elif obj_name == 'N_POS_AVAMPOSTO':
            inner = sum(1 for t in owned_tiles if hex_distance(t.coord, (0, 0)) <= 3)
            return inner >= 3 and p.tiles_revealed >= 6
        elif obj_name == 'N_POS_FRONTIERA':
            coords = [t.coord for t in owned_tiles]
            return any(hex_distance(c1, c2) >= 5 for c1 in coords for c2 in coords)
        elif obj_name == 'N_DIF_BLINDATO':
            total_betas = sum(cnt for owner, cnt in self.edge_betas.values() if owner == p.pid)
            return len(owned_tiles) >= 3 and total_betas >= 3
        elif obj_name == 'N_POP_BRANCO':
            return len(owned_tiles) >= 4 and self.get_player_total_females(p.pid) >= 8

        return False

    def _is_day_objective_met(self, p: Player, obj_name: str, owned_tiles: List[Tile]) -> bool:
        if obj_name == 'D_CUORE':
            center_ok = self.board[(0, 0)].get_females(p.pid) > 0
            ring1_cnt = sum(1 for n in get_neighbors((0, 0), self.valid_coords) if self.board[n].get_females(p.pid) > 0)
            return (center_ok and ring1_cnt >= 1) or (ring1_cnt >= 3)

        elif obj_name == 'D_RISERVA_TIPO':
            full_m = sum(1 for t in owned_tiles if t.terrain == 'montagna' and t.total_females() == t.max_capacity())
            full_p = sum(1 for t in owned_tiles if t.terrain == 'palude' and t.total_females() == t.max_capacity())
            full_f = sum(1 for t in owned_tiles if t.terrain == 'foresta' and t.total_females() == t.max_capacity())
            return full_m >= 1 and full_p >= 1 and full_f >= 1

        elif obj_name == 'D_RISERVA_CLUST':
            for comp in self._get_owned_clusters(owned_tiles):
                full_in_comp = sum(1 for t in comp if t.total_females() == t.max_capacity())
                if len(comp) >= 4 and full_in_comp >= 2:
                    return True
            return False

        elif obj_name == 'D_ECOSISTEMA':
            f_tree = sum(1 for t in owned_tiles if t.terrain == 'foresta' and t.has_tree)
            m_cnt = sum(1 for t in owned_tiles if t.terrain == 'montagna')
            p_cnt = sum(1 for t in owned_tiles if t.terrain == 'palude')
            return f_tree >= 2 and m_cnt >= 2 and p_cnt >= 2

        elif obj_name == 'D_EGEMONIA':
            return len(owned_tiles) >= 13

        elif obj_name == 'D_POPOLAZIONE':
            return len(owned_tiles) >= 8 and self.get_player_total_females(p.pid) >= 16

        return False

    def evaluate_player_objectives(self, p: Player):
        owned_tiles = self.get_player_tiles(p.pid)

        for g_coord in p.group_targets:
            if g_coord not in p.completed_groups and self.board[g_coord].get_females(p.pid) >= 1:
                p.completed_groups.add(g_coord)
                p.points += 5

        for n_obj in p.night_objectives:
            if n_obj not in p.completed_night and self._is_night_objective_met(p, n_obj, owned_tiles):
                p.completed_night.add(n_obj)
                p.points += 5
                p.aid_cards += 1
                if self.phase == 'NIGHT':
                    self.phase = 'DAY'
                    for pl in self.players:
                        if pl.day_objective is None and self.day_deck:
                            pl.day_objective = self.day_deck.pop()

        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            if self._is_day_objective_met(p, p.day_objective, owned_tiles):
                p.day_done = True
                p.points += 8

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

# --- 4. ESECUZIONE MONTE CARLO & ANALISI AVANZATA ---
if __name__ == "__main__":
    N_SIMS = 2000
    ARCHETYPES = ['rusher', 'ecobuilder', 'aggressor']
    ALL_OBJS = NIGHT_DECK + DAY_DECK

    wins = {a: 0 for a in ARCHETYPES}
    total_turns = 0
    total_trees = 0

    obj_drawn = {o: 0 for o in ALL_OBJS}
    obj_completed = {o: 0 for o in ALL_OBJS}
    obj_led_to_win = {o: 0 for o in ALL_OBJS}

    # Matrice: arch -> obj -> [pescati, completati]
    arch_obj_stats = {a: {o: [0, 0] for o in ALL_OBJS} for a in ARCHETYPES}

    for _ in range(N_SIMS):
        deck_arch = ARCHETYPES * 2
        random.shuffle(deck_arch)
        sim = GorillaGameSim(num_players=6, archetypes=deck_arch)
        winner_arch, turns, trees = sim.run(max_turns=40)
        wins[winner_arch] += 1
        total_turns += turns
        total_trees += trees

        # Identifica il giocatore vincitore esatto della partita
        winner_player = max(sim.players, key=lambda x: (x.points, sim.get_player_total_females(x.pid)))

        for pl in sim.players:
            is_winner = (pl.pid == winner_player.pid)
            for no in pl.night_objectives:
                obj_drawn[no] += 1
                arch_obj_stats[pl.archetype][no][0] += 1
                if no in pl.completed_night:
                    obj_completed[no] += 1
                    arch_obj_stats[pl.archetype][no][1] += 1
                    if is_winner:
                        obj_led_to_win[no] += 1

            if pl.day_objective:
                do = pl.day_objective
                obj_drawn[do] += 1
                arch_obj_stats[pl.archetype][do][0] += 1
                if pl.day_done:
                    obj_completed[do] += 1
                    arch_obj_stats[pl.archetype][do][1] += 1
                    if is_winner:
                        obj_led_to_win[do] += 1

    print(f"Simulazioni v1.3: {N_SIMS} (6 Giocatori) | Durata media: {total_turns / N_SIMS:.1f} turni | Alberi medi: {total_trees / N_SIMS:.2f}")
    for k, v in wins.items():
        print(f"Archetipo {k:12s}: {v / N_SIMS * 100:.1f}% vittorie")

    print("\n--- Bilanciamento & Impatto Vittoria delle Carte Obiettivo ---")
    print(f"{'Obiettivo':14s} | {'Completato':12s} | {'Vittoria se Completato':22s}")
    print("-" * 55)
    for obj in ALL_OBJS:
        comp_rate = (obj_completed[obj] / obj_drawn[obj] * 100) if obj_drawn[obj] > 0 else 0
        win_if_comp = (obj_led_to_win[obj] / obj_completed[obj] * 100) if obj_completed[obj] > 0 else 0
        print(f"{obj:14s} | {comp_rate:10.1f}% | {win_if_comp:20.1f}%")

    print("\n--- Matrice Strategia x Obiettivo (% completamento per archetipo) ---")
    header = f"{'Obiettivo':14s} | " + " | ".join(f"{a:10s}" for a in ARCHETYPES)
    print(header)
    print("-" * len(header))
    for obj in ALL_OBJS:
        row = f"{obj:14s} | "
        cells = []
        for a in ARCHETYPES:
            drawn, comp = arch_obj_stats[a][obj]
            pct = (comp / drawn * 100) if drawn > 0 else 0
            cells.append(f"{pct:9.1f}%")
        print(row + " | ".join(cells))