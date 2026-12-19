import random
from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional, Set

# --- 1. GEOMETRIA ESAGONALE & GRAFO ---
HEX_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
Edge = Tuple[Tuple[int, int], Tuple[int, int]]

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

# --- 2. STRUTTURE DATI DEL GIOCO ---
@dataclass
class Tile:
    coord: Tuple[int, int]
    terrain: str  # 'foresta', 'montagna', 'palude', 'gruppo', 'deserto', 'partenza'
    revealed: bool = False
    owner: Optional[int] = None
    females: int = 0
    has_tree: bool = False

    def max_capacity(self) -> int:
        return 4 if self.terrain in ('foresta', 'partenza') else 3

    def food_production(self) -> int:
        if self.owner is None or self.females == 0:
            return 0
        if self.terrain in ('palude', 'montagna'):
            return 1 if self.females in (1, 2) else 2
        elif self.terrain == 'foresta':
            base = min(self.females, 3)
            return base + (3 if self.has_tree else 0)
        elif self.terrain == 'partenza':
            return min(self.females, 3)  # Come foresta ma senza albero
        return 0  # 'gruppo' e 'deserto' non danno cibo

@dataclass
class Player:
    pid: int
    archetype: str  # 'rusher', 'ecobuilder', 'aggressor'
    alpha_pos: Tuple[int, int]
    cubs: int = 0
    aid_cards: int = 1
    leftover_food: int = 0
    points: int = 0
    night_done: bool = False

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

        idx = 0
        for coord in self.coords:
            if coord in corner_set:
                self.board[coord] = Tile(coord=coord, terrain='partenza')
            else:
                self.board[coord] = Tile(coord=coord, terrain=non_start_terrains[idx])
                idx += 1

        if not archetypes:
            archetypes = ['rusher', 'ecobuilder', 'aggressor'] * 2
            archetypes = archetypes[:num_players]

        self.players: List[Player] = []
        for i in range(num_players):
            start = corners[i]
            self.board[start].revealed = True
            self.board[start].owner = i
            self.board[start].females = 2
            self.players.append(Player(pid=i, archetype=archetypes[i], alpha_pos=start))

    def get_tile_betas(self, coord: Tuple[int, int], owner_pid: int) -> int:
        # Conta tutti i Beta del proprietario sui 6 bordi dell'esagono
        total = 0
        for n in get_neighbors(coord, self.valid_coords):
            edge = make_edge(coord, n)
            if edge in self.edge_betas and self.edge_betas[edge][0] == owner_pid:
                total += self.edge_betas[edge][1]
        return total

    def get_attack_cost(self, tile: Tile, defense_bonus: int = 0) -> int:
        if tile.owner is None:
            return 0
        b = self.get_tile_betas(tile.coord, tile.owner)
        f = tile.females
        return (b * (b + 1) // 2) + (f * (f + 1) // 2) + defense_bonus

    def get_connected_revealed(self, start_coord: Tuple[int, int]) -> Set[Tuple[int, int]]:
        # Componente connessa di territori già rivelati (per movimento Beta)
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
        if tile.terrain == 'foresta':
            player.cubs += 1
        elif tile.terrain == 'palude':
            player.aid_cards += 1
        elif tile.terrain == 'montagna':
            unrevealed = [self.board[c] for c in get_neighbors(tile.coord, self.valid_coords)
                          if not self.board[c].revealed]
            if unrevealed:
                random.choice(unrevealed).revealed = True

    def play_turn(self, p: Player) -> bool:
        owned_tiles = [t for t in self.board.values() if t.owner == p.pid and t.females > 0]
        food = sum(t.food_production() for t in owned_tiles)
        p.aid_cards += 1

        # 1. Esplorazione con Alpha (1 cibo -> scopre casella ma NON la possiede ancora)
        unrevealed_adj = [self.board[c] for c in get_neighbors(p.alpha_pos, self.valid_coords)
                          if not self.board[c].revealed]
        if food >= 1 and unrevealed_adj:
            # EcoBuilder preferisce cercare foreste, gli altri esplorano a caso
            target = random.choice(unrevealed_adj)
            food -= 1
            p.alpha_pos = target.coord
            self.reveal_tile(p, target)

        # 2. Costruzione Albero (solo EcoBuilder su Foresta con 4 femmine)
        if p.archetype == 'ecobuilder':
            for t in owned_tiles:
                if t.terrain == 'foresta' and t.females == 4 and not t.has_tree and food >= 1:
                    food -= 1
                    t.has_tree = True
                    break

        # 3. Attacco su esagono nemico adiacente (soprattutto Aggressor)
        if p.archetype == 'aggressor' and food >= 2:
            for t in owned_tiles:
                for n_coord in get_neighbors(t.coord, self.valid_coords):
                    n_tile = self.board[n_coord]
                    if n_tile.owner is not None and n_tile.owner != p.pid and n_tile.females > 0:
                        defender = self.players[n_tile.owner]
                        cost = self.get_attack_cost(n_tile, defense_bonus=min(1, defender.leftover_food))
                        if food >= cost and cost > 0:
                            food -= cost
                            # Rimuove i Beta sui bordi dell'esagono conquistato
                            for adj in get_neighbors(n_tile.coord, self.valid_coords):
                                edge = make_edge(n_tile.coord, adj)
                                if edge in self.edge_betas and self.edge_betas[edge][0] == n_tile.owner:
                                    del self.edge_betas[edge]
                            # Sostituisce le femmine nemiche con quelle dell'attaccante
                            n_tile.owner = p.pid
                            break

        # 4. Nascita / Crescita Femmine (solo su caselle proprie o adiacenti rivelate e libere)
        valid_spawn_tiles = self._get_valid_spawn_tiles(p, owned_tiles)
        if valid_spawn_tiles:
            # EcoBuilder dà priorità alle foreste per arrivare a 4 femmine
            if p.archetype == 'ecobuilder':
                valid_spawn_tiles.sort(key=lambda x: (x.terrain != 'foresta', x.females))
            else:
                # Rusher preferisce espandersi su caselle vuote rivelate per controllare più territori
                valid_spawn_tiles.sort(key=lambda x: x.females)

            for target in valid_spawn_tiles:
                while p.cubs > 0 and food >= 1 and target.females < target.max_capacity():
                    p.cubs -= 1
                    target.females += 1
                    target.owner = p.pid
                    food -= 1
                while food >= 2 and target.females < target.max_capacity():
                    target.females += 1
                    target.owner = p.pid
                    food -= 2

        # 5. Movimento Femmine per espansione (1 cibo -> sposta 1 femmina su adiacente vuota rivelata)
        if food >= 1:
            owned_tiles = [t for t in self.board.values() if t.owner == p.pid and t.females > 0]
            for t in owned_tiles:
                if t.females >= 2 and food >= 1:
                    empty_adj = [self.board[c] for c in get_neighbors(t.coord, self.valid_coords)
                                 if self.board[c].revealed and self.board[c].owner is None]
                    if empty_adj:
                        dest = random.choice(empty_adj)
                        t.females -= 1
                        dest.females += 1
                        dest.owner = p.pid
                        food -= 1

        # 6. Posizionamento / Spostamento Beta difensivi su componente connessa (1 cibo)
        if food == 1 and owned_tiles:
            connected = self.get_connected_revealed(owned_tiles[0].coord)
            frontier_tiles = [self.board[c] for c in connected if self.board[c].owner == p.pid]
        # 6. Posizionamento / Spostamento Beta difensivi su componente connessa (1 cibo)
        if food == 1 and owned_tiles:
            connected = self.get_connected_revealed(owned_tiles[0].coord)
            frontier_tiles = [self.board[c] for c in connected if self.board[c].owner == p.pid]
            if frontier_tiles:
                def_tile = random.choice(frontier_tiles)
                adj_coords = get_neighbors(def_tile.coord, self.valid_coords)
                if adj_coords:
                    edge = make_edge(def_tile.coord, random.choice(adj_coords))
                    curr_owner, curr_cnt = self.edge_betas.get(edge, (p.pid, 0))
                    if curr_owner == p.pid and curr_cnt < 2:
                        self.edge_betas[edge] = (p.pid, curr_cnt + 1)
                        food = 0

        # Cibo avanzato diventa difesa passiva fino al prossimo turno
        p.leftover_food = food

        # 7. Controllo Obiettivi (ancora provvisori, pronti per essere sostituiti dai tuoi reali)
        owned_tiles = [t for t in self.board.values() if t.owner == p.pid and t.females > 0]
        if not p.night_done and len(owned_tiles) >= 5 and sum(t.females for t in owned_tiles) >= 7:
            p.night_done = True
            p.points += 5
            p.aid_cards += 1
            if self.phase == 'NIGHT':
                self.phase = 'DAY'
        elif p.night_done and self.phase == 'DAY' and len(owned_tiles) >= 9 and sum(t.females for t in owned_tiles) >= 13:
            p.points += 8
            return True
        return False

    def _get_valid_spawn_tiles(self, p: Player, owned_tiles: List[Tile]) -> List[Tile]:
        candidates = set()
        for t in owned_tiles:
            if t.females < t.max_capacity():
                candidates.add(t.coord)
            for n_coord in get_neighbors(t.coord, self.valid_coords):
                n_tile = self.board[n_coord]
                if n_tile.revealed and (n_tile.owner is None or n_tile.owner == p.pid):
                    if n_tile.females < n_tile.max_capacity():
                        candidates.add(n_coord)
        return [self.board[c] for c in candidates]

    def run(self, max_turns: int = 50) -> Tuple[str, int, int]:
        for t in range(1, max_turns + 1):
            self.turn = t
            for p in self.players:
                if self.play_turn(p):
                    trees = sum(1 for tile in self.board.values() if tile.has_tree)
                    return p.archetype, t, trees
        winner = max(self.players, key=lambda x: (x.points, len([t for t in self.board.values() if t.owner == x.pid])))
        trees = sum(1 for tile in self.board.values() if tile.has_tree)
        return winner.archetype, max_turns, trees

# --- 4. ESECUZIONE MONTE CARLO ---
if __name__ == "__main__":
    N_SIMS = 2000
    wins = {'rusher': 0, 'ecobuilder': 0, 'aggressor': 0}
    total_turns = 0
    total_trees = 0

    for _ in range(N_SIMS):
        archetypes = ['rusher', 'ecobuilder', 'aggressor'] * 2
        random.shuffle(archetypes)
        sim = GorillaGameSim(num_players=6, archetypes=archetypes)
        winner, turns, trees = sim.run()
        wins[winner] += 1
        total_turns += turns
        total_trees += trees

    print(f"Simulazioni: {N_SIMS} (6 Giocatori) | Durata media: {total_turns / N_SIMS:.1f} turni | Alberi medi costruiti: {total_trees / N_SIMS:.2f}")
    for k, v in wins.items():
        print(f"Archetipo {k:12s}: {v / N_SIMS * 100:.1f}% vittorie")
