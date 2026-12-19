import random
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional

# --- 1. GEOMETRIA ESAGONALE (Raggio 5 = 91 esagoni) ---
HEX_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]

def generate_hex_grid(radius: int = 5) -> List[Tuple[int, int]]:
    coords = []
    for q in range(-radius, radius + 1):
        r1 = max(-radius, -q - radius)
        r2 = min(radius, -q + radius)
        for r in range(r1, r2 + 1):
            coords.append((q, r))
    return coords  # len(coords) == 91

def get_neighbors(coord: Tuple[int, int], valid_coords: set) -> List[Tuple[int, int]]:
    q, r = coord
    return [(q + dq, r + dr) for dq, dr in HEX_DIRECTIONS if (q + dq, r + dr) in valid_coords]

# --- 2. STRUTTURE DATI DEL GIOCO ---
@dataclass
class Tile:
    coord: Tuple[int, int]
    terrain: str  # 'foresta', 'montagna', 'palude', 'speciale'
    revealed: bool = False
    owner: Optional[int] = None
    females: int = 0
    betas: int = 0
    has_tree: bool = False

    def food_production(self) -> int:
        if self.owner is None or self.females == 0:
            return 0
        if self.terrain in ('palude', 'montagna'):
            return 1 if self.females in (1, 2) else 2
        elif self.terrain == 'foresta':
            base = min(self.females, 3)
            return base + (3 if self.has_tree else 0)
        return 1

    def attack_cost(self, defense_cards: int = 0) -> int:
        # Costo triangolare: somma 1..B + somma 1..F + bonus difesa
        beta_cost = self.betas * (self.betas + 1) // 2
        female_cost = self.females * (self.females + 1) // 2
        return beta_cost + female_cost + defense_cards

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

# --- 3. MOTORE DI SIMULAZIONE ---
class GorillaGameSim:
    def __init__(self, num_players: int = 4, archetypes: List[str] = None):
        self.coords = generate_hex_grid(5)
        self.valid_coords = set(self.coords)
        self.board: Dict[Tuple[int, int], Tile] = {}
        self.num_players = num_players
        self.phase = 'NIGHT'
        self.turn = 0
        
        # 6 vertici dell'esagono grande di raggio 5
        corners = [(5, 0), (0, 5), (-5, 5), (-5, 0), (0, -5), (5, -5)]
        
        # Popolamento casuale dei 91 territori
        terrains = (['foresta'] * 28 + ['palude'] * 28 + ['montagna'] * 25 + ['speciale'] * 10)
        random.shuffle(terrains)
        for coord, t_type in zip(self.coords, terrains):
            self.board[coord] = Tile(coord=coord, terrain=t_type)

        if not archetypes:
            archetypes = ['rusher', 'ecobuilder', 'aggressor', 'rusher'][:num_players]

        self.players: List[Player] = []
        for i in range(num_players):
            start = corners[i]
            self.board[start].revealed = True
            self.board[start].owner = i
            self.board[start].females = 2
            self.players.append(Player(pid=i, archetype=archetypes[i], alpha_pos=start))

    def reveal_tile(self, player: Player, tile: Tile):
        if tile.revealed:
            return
        tile.revealed = True
        if tile.terrain == 'foresta':
            player.cubs += 1  # Cucciolo gratis
        elif tile.terrain == 'palude':
            player.aid_cards += 1  # Carta aiuto gratis
        elif tile.terrain == 'montagna':
            # Rivela un vicino casuale non ancora scoperto
            unrevealed = [self.board[c] for c in get_neighbors(tile.coord, self.valid_coords)
                          if not self.board[c].revealed]
            if unrevealed:
                random.choice(unrevealed).revealed = True

    def play_turn(self, p: Player):
        # 1. Calcolo produzione cibo (il cibo vecchio diventa solo difesa)
        owned_tiles = [t for t in self.board.values() if t.owner == p.pid]
        food = sum(t.food_production() for t in owned_tiles)
        
        # Pesca 1 carta aiuto ad inizio turno
        p.aid_cards += 1

        # 2. Esplorazione con Alpha (costo 1 cibo)
        neighbors = get_neighbors(p.alpha_pos, self.valid_coords)
        unrevealed_neighbors = [self.board[c] for c in neighbors if not self.board[c].revealed]
        if food >= 1 and unrevealed_neighbors:
            target = random.choice(unrevealed_neighbors)
            food -= 1
            p.alpha_pos = target.coord
            self.reveal_tile(p, target)
            if target.owner is None:
                target.owner = p.pid

        # 3. Decisioni in base all'archetipo del Bot
        if p.archetype == 'ecobuilder':
            # Cerca di portare una foresta a 4 femmine e costruire l'albero
            forests = [t for t in owned_tiles if t.terrain == 'foresta' and not t.has_tree]
            if forests:
                f_tile = forests[0]
                if f_tile.females == 4 and food >= 1:
                    food -= 1
                    f_tile.has_tree = True
                elif f_tile.females < 4:
                    food = self._grow_population(p, f_tile, food)

        elif p.archetype == 'aggressor':
            # Cerca territori nemici adiacenti attaccabili
            for t in owned_tiles:
                for n_coord in get_neighbors(t.coord, self.valid_coords):
                    n_tile = self.board[n_coord]
                    if n_tile.owner is not None and n_tile.owner != p.pid:
                        defender = self.players[n_tile.owner]
                        cost = n_tile.attack_cost(defense_cards=min(1, defender.leftover_food))
                        if food >= cost and cost > 0:
                            food -= cost
                            n_tile.betas = 0
                            n_tile.owner = p.pid
                            break

        # Spesa residua: genera e fai crescere gorilla
        if owned_tiles and food > 0:
            target_tile = random.choice(owned_tiles)
            food = self._grow_population(p, target_tile, food)

        # Il cibo non speso resta come difesa per il turno avversario
        p.leftover_food = food

        # 4. Controllo raggiungimento obiettivi (semplificato per test topologico/quantitativo)
        if not p.night_done and len(owned_tiles) >= 5 and sum(t.females for t in owned_tiles) >= 7:
            p.night_done = True
            p.points += 5
            p.aid_cards += 1
            if self.phase == 'NIGHT':
                self.phase = 'DAY'
        elif p.night_done and self.phase == 'DAY' and len(owned_tiles) >= 9 and sum(t.females for t in owned_tiles) >= 12:
            p.points += 8
            return True  # Vittoria!
        return False

    def _grow_population(self, p: Player, tile: Tile, food: int) -> int:
        # Fai crescere cuccioli esistenti (1 cibo -> femmina)
        while p.cubs > 0 and food >= 1 and tile.females < 4:
            p.cubs -= 1
            tile.females += 1
            food -= 1
        # Genera nuovi cuccioli e falli crescere (2 cibo -> femmina)
        while food >= 2 and tile.females < 4:
            tile.females += 1
            food -= 2
        # Se resta 1 cibo, genera cucciolo o piazza un Beta difensivo
        if food == 1:
            if p.archetype == 'ecobuilder' and tile.betas < 2:
                tile.betas += 1
            else:
                p.cubs += 1
            food = 0
        return food

    def run(self, max_turns: int = 40) -> Tuple[str, int]:
        for t in range(1, max_turns + 1):
            self.turn = t
            for p in self.players:
                if self.play_turn(p):
                    return p.archetype, t
        winner = max(self.players, key=lambda x: (x.points, len([t for t in self.board.values() if t.owner == x.pid])))
        return winner.archetype, max_turns

# --- 4. ESECUZIONE MONTE CARLO ---
if __name__ == "__main__":
    N_SIMS = 2000
    wins = {'rusher': 0, 'ecobuilder': 0, 'aggressor': 0}
    total_turns = 0

    for _ in range(N_SIMS):
        archetypes = ['rusher', 'ecobuilder', 'aggressor', 'rusher']
        random.shuffle(archetypes)
        sim = GorillaGameSim(num_players=4, archetypes=archetypes)
        winner, turns = sim.run()
        wins[winner] += 1
        total_turns += turns

    print(f"Simulazioni completate: {N_SIMS} | Durata media: {total_turns / N_SIMS:.1f} turni")
    for k, v in wins.items():
        print(f"Archetipo {k:12s}: {v / N_SIMS * 100:.1f}% vittorie")
