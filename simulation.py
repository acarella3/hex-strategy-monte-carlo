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

GRID_COORDS = generate_hex_grid(5)
GRID_SET = set(GRID_COORDS)
NEIGHBORS_MAP: Dict[Tuple[int, int], List[Tuple[int, int]]] = {
    c: get_neighbors(c, GRID_SET) for c in GRID_COORDS
}

def hex_distance(c1: Tuple[int, int], c2: Tuple[int, int]) -> int:
    q1, r1 = c1
    q2, r2 = c2
    return max(abs(q1 - q2), abs(r1 - r2), abs((-q1 - r1) - (-q2 - r2)))

from objectives_data import OBJECTIVES_INFO, NIGHT_DECK, DAY_DECK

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
class StrategyWeights:
    w_explore: float = 0.5     # 0.0 -> 1 passo Alpha, 1.0 -> fino a 3 passi nell'ignoto
    w_breed: float = 0.5       # Spinta a generare nuove femmine
    w_trees: float = 0.5       # Spinta a concentrare femmine in Foresta e piantare Alberi
    w_aggression: float = 0.5  # Spinta a cacciare nemici con Alpha e attaccare
    w_goals: float = 0.5       # Attrazione verso le caselle degli obiettivi attivi
    w_defense: float = 0.5     # Spinta a piazzare maschi Beta sui bordi

PRESET_STRATEGIES: Dict[str, StrategyWeights] = {
    'goal_rusher':    StrategyWeights(w_explore=0.4, w_breed=0.5, w_trees=0.2, w_aggression=0.3, w_goals=1.0, w_defense=0.2),
    'ecobuilder':     StrategyWeights(w_explore=0.3, w_breed=0.5, w_trees=1.0, w_aggression=0.1, w_goals=0.5, w_defense=0.4),
    'breeder':        StrategyWeights(w_explore=0.3, w_breed=1.0, w_trees=0.3, w_aggression=0.2, w_goals=0.5, w_defense=0.2),
    'scout_explorer': StrategyWeights(w_explore=0.85, w_breed=0.7, w_trees=0.3, w_aggression=0.2, w_goals=0.5, w_defense=0.2),
    'aggressor':      StrategyWeights(w_explore=0.5, w_breed=0.4, w_trees=0.1, w_aggression=1.0, w_goals=0.5, w_defense=0.3),
}

@dataclass
class Player:
    pid: int
    archetype: str
    alpha_pos: Tuple[int, int]
    cubs: int = 0
    aid_cards: int = 1
    leftover_food: int = 0
    points: int = 0
    pts_night: int = 0
    pts_extra: int = 0
    pts_day: int = 0
    pts_bonus: int = 0
    pts_maj: int = 0
    tiles_revealed: int = 0
    night_objectives: List[str] = field(default_factory=list)
    completed_night: Set[str] = field(default_factory=set)
    secret_night_candidate: Optional[str] = None
    day_objective: Optional[str] = None
    day_done: bool = False
    group_targets: Set[Tuple[int, int]] = field(default_factory=set)
    completed_groups: Set[Tuple[int, int]] = field(default_factory=set)
    weights: StrategyWeights = field(default_factory=StrategyWeights)


# --- 3. MOTORE DI SIMULAZIONE V1.0 ---
class GorillaGameSim:
    def __init__(self, num_players: int = 6, archetypes: List[str] = None,
                 custom_weights: Optional[StrategyWeights] = None):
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
            archetypes = ['breeder', 'scout_explorer', 'ecobuilder', 'aggressor', 'goal_rusher', 'random_bot'][:num_players]

        self.players: List[Player] = []
        for i in range(num_players):
            start = corners[i]
            self.board[start].revealed = True
            self.board[start].add_female(i, 2)
            first_night = self.night_deck.pop()
            arch = archetypes[i]
            if arch == 'custom_bot' and custom_weights is not None:
                w = custom_weights
            else:
                w = PRESET_STRATEGIES.get(arch, StrategyWeights())
            self.players.append(Player(
                pid=i,
                archetype=arch,
                alpha_pos=start,
                night_objectives=[first_night],
                weights=w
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
        """Mattoncino unico di Utility AI con gradiente di marcia verso gli obiettivi."""
        score = 0.0
        owned_tiles = self.get_player_tiles(p.pid)
        owned_coords = {t.coord for t in owned_tiles}
        is_adjacent_to_owned = any(n in owned_coords for n in get_neighbors(tile.coord, self.valid_coords))

        # 1. Bonus massimo per i propri territori Gruppo scoperti da altri
        if tile.coord in (p.group_targets - p.completed_groups):
            score += 160.0
        elif p.group_targets - p.completed_groups:
            min_g_dist = min(hex_distance(tile.coord, gc) for gc in (p.group_targets - p.completed_groups))
            score += max(0.0, 70.0 - min_g_dist * 12.0)

        # 2. Valutazione in base agli Obiettivi Attivi (Notte + Giorno)
        active_objs = [o for o in p.night_objectives if o not in p.completed_night]
        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            active_objs.append(p.day_objective)

        for obj in active_objs:
            if obj == 'D_CUORE':
                dist = hex_distance(tile.coord, (0, 0))
                if dist <= 2:
                    score += 130.0 - (dist * 10.0)
                else:
                    # Gradiente continuo: spinge le femmine a marciare dai vertici verso il centro!
                    score += max(0.0, 90.0 - dist * 15.0)

            elif obj == 'N_POS_AVAMPOSTO':
                dist = hex_distance(tile.coord, (0, 0))
                if dist <= 3 and tile.get_females(p.pid) == 0:
                    score += 100.0
                else:
                    score += max(0.0, 75.0 - dist * 12.0)

            elif obj == 'N_POS_FRONTIERA' and owned_coords:
                max_d = max(hex_distance(tile.coord, oc) for oc in owned_coords)
                score += 110.0 if max_d >= 5 else (max_d * 14.0)

            elif obj.startswith('N_CLUST_'):
                if is_adjacent_to_owned and tile.get_females(p.pid) == 0:
                    if ('2P' in obj or '1P' in obj) and tile.terrain == 'palude':
                        score += 95.0
                    if ('2F' in obj or '1F' in obj) and tile.terrain == 'foresta':
                        score += 95.0
                    if ('2M' in obj or '1M' in obj) and tile.terrain == 'montagna':
                        score += 95.0

            elif obj in ('N_COL_4_PALUDI', 'D_ECOSISTEMA') and tile.terrain == 'palude':
                if tile.get_females(p.pid) == 0 or (obj == 'D_ECOSISTEMA' and tile.get_females(p.pid) < 2):
                    score += 95.0
            elif obj in ('N_COL_4_MONTAGNE', 'D_ECOSISTEMA') and tile.terrain == 'montagna':
                if tile.get_females(p.pid) == 0 or (obj == 'D_ECOSISTEMA' and tile.get_females(p.pid) < 2):
                    score += 95.0
            elif obj in ('N_COL_4_FORESTE', 'N_COL_ALBERO', 'D_ECOSISTEMA') and tile.terrain == 'foresta':
                if tile.get_females(p.pid) == 0 or (('ALBERO' in obj or obj == 'D_ECOSISTEMA') and not tile.has_tree):
                    score += 95.0

            elif obj in ('D_RISERVA_TIPO', 'D_RISERVA_CLUST'):
                if tile.get_females(p.pid) > 0 and tile.total_females() < tile.max_capacity():
                    score += 85.0 + (tile.total_females() * 15.0)
                elif obj == 'D_RISERVA_CLUST' and is_adjacent_to_owned:
                    score += 65.0

            elif obj in ('D_EGEMONIA', 'N_POP_BRANCO', 'D_POPOLAZIONE'):
                if tile.get_females(p.pid) == 0:
                    score += 65.0

        # --- Dentro _score_tile_for_player (moltiplica il punteggio obiettivi per w.w_goals) ---
        # Sostituisci il vecchio blocco '# 3. Bonus di Personalita' con questo:
        w = p.weights
        score *= (0.4 + 0.8 * w.w_goals)  # Modula quanto il bot segue gli obiettivi vs le proprie inclinazioni

        if tile.terrain == 'foresta' and not tile.has_tree:
            score += w.w_trees * (45.0 + tile.total_females() * 20.0)
        if tile.get_females(p.pid) == 0:
            score += w.w_breed * 35.0
        if any(k != p.pid for k in tile.females_by_player):
            enemy_cnt = sum(cnt for k, cnt in tile.females_by_player.items() if k != p.pid)
            score += w.w_aggression * max(10.0, 80.0 - enemy_cnt * 12.0)

        return score

    def _compute_all_tile_scores(self, p: Player) -> Dict[Tuple[int, int], float]:
        """Calcola la mappa di utilita' UNA sola volta per turno (velocizza di 10x)."""
        return {coord: self._score_tile_for_player(p, tile) for coord, tile in self.board.items()}

    def _move_alpha_smart(self, p: Player, food: int, tile_scores: Dict[Tuple[int, int], float],
                          max_steps: int = 1, prefer_enemies: bool = False, prefer_unknown: bool = False) -> int:
        for _ in range(max_steps):
            if food < 1:
                break
            adj_coords = [c for c in NEIGHBORS_MAP[p.alpha_pos]
                          if not self.has_enemy_alpha(c, p.pid)]
            if not adj_coords:
                break

            unrevealed = [self.board[c] for c in adj_coords if not self.board[c].revealed]
            if unrevealed and (prefer_unknown or random.random() < 0.30):
                best_choice = random.choice(unrevealed)
                food -= 1
                p.alpha_pos = best_choice.coord
                self.reveal_tile(p, best_choice)
                continue

            best_coords = sorted([c for c in tile_scores if self.board[c].revealed],
                                 key=lambda c: tile_scores.get(c, 0.0), reverse=True)[:3]

            best_choice = None
            best_step_score = -1.0

            for c in adj_coords:
                t = self.board[c]
                step_score = 65.0 if not t.revealed else tile_scores.get(c, 30.0)
                if prefer_enemies and t.revealed and any(k != p.pid for k in t.females_by_player):
                    step_score += 60.0

                if best_coords:
                    min_dist = min(hex_distance(c, bc) for bc in best_coords)
                    curr_dist = min(hex_distance(p.alpha_pos, bc) for bc in best_coords)
                    if min_dist < curr_dist:
                        step_score += 35.0

                step_score += random.uniform(0, 12.0)

                if step_score > best_step_score:
                    best_step_score = step_score
                    best_choice = t

            if best_choice:
                food -= 1
                p.alpha_pos = best_choice.coord
                self.reveal_tile(p, best_choice)
            else:
                break
        return food

    def _spawn_and_expand(self, p: Player, food: int, tile_scores: Dict[Tuple[int, int], float], allow_walk: bool = False) -> int:
        owned_tiles = self.get_player_tiles(p.pid)
        valid_spawn = self._get_valid_spawn_tiles(p, owned_tiles)

        if valid_spawn:
            valid_spawn.sort(key=lambda t: tile_scores.get(t.coord, 0.0) + random.uniform(0, 10.0), reverse=True)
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

        if allow_walk and food >= 1:
            for t in self.get_player_tiles(p.pid):
                if t.get_females(p.pid) >= 2 and food >= 1:
                    adj_rev = [self.board[c] for c in get_neighbors(t.coord, self.valid_coords)
                               if self.board[c].revealed and self.board[c].total_females() < self.board[c].max_capacity()
                               and self.board[c].get_females(p.pid) == 0]
                    if adj_rev:
                        adj_rev.sort(key=lambda x: tile_scores.get(x.coord, 0.0), reverse=True)
                        dest = adj_rev[0]
                        t.remove_female(p.pid, 1)
                        dest.add_female(p.pid, 1)
                        food -= 1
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
            self.total_attacks = getattr(self, 'total_attacks', 0) + 1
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
                    self.total_attacks += 1
                    alpha_tile.remove_female(target_pid, 1)
                    alpha_tile.add_female(p.pid, 1)
        return food

        # Spostamento femmine (1 cibo) attivato SOLO se allow_walk=True (es. per chiudere un obiettivo specifico)
        if allow_walk and food >= 1:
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

    def _compute_local_tile_scores(self, p: Player) -> Dict[Tuple[int, int], float]:
        """Valuta SOLO le caselle rilevanti (possedute + adiacenti + vicini Alpha) invece di tutte le 91."""
        relevant = set(NEIGHBORS_MAP[p.alpha_pos])
        relevant.add(p.alpha_pos)
        for t in self.board.values():
            if t.get_females(p.pid) > 0:
                relevant.add(t.coord)
                relevant.update(NEIGHBORS_MAP[t.coord])
        relevant.update(p.group_targets)
        relevant.add((0, 0))
        return {coord: self._score_tile_for_player(p, self.board[coord]) for coord in relevant}

    def _needs_tree_for_objective(self, p: Player) -> bool:
        active = [o for o in p.night_objectives if o not in p.completed_night]
        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            active.append(p.day_objective)
        return any(o in ('N_COL_ALBERO', 'D_ECOSISTEMA') for o in active)

    def _try_build_tree(self, p: Player, food: int) -> int:
        if food < 1:
            return food
        for t in self.get_player_tiles(p.pid):
            if t.terrain == 'foresta' and t.total_females() == 4 and not t.has_tree:
                food -= 1
                t.has_tree = True
                break
        return food
    def _get_prioritized_goal_potential(self, p: Player) -> Dict[Tuple[int, int], float]:
        """Calcola il campo potenziale degli obiettivi dando priorita' a:
        1) Obiettivo Giorno (1.4x) -> 2) Obiettivo Notte piu' vicino al completamento (1.0x) -> 3) Gruppo (0.85x).
        """
        potential: Dict[Tuple[int, int], float] = {}
        owned_tiles = self.get_player_tiles(p.pid)
        owned_coords = {t.coord for t in owned_tiles}
        tot_f = self.get_player_total_females(p.pid)

        # Lista tuple: (nome_obiettivo, peso_priorita)
        goals_to_eval = []

        # 1. Obiettivo Giorno (massima priorita' perche' chiude la partita e vale 8 pt)
        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            goals_to_eval.append((p.day_objective, 1.4))

        # 2. Obiettivi Notte: ordina dal piu' vicino al completamento al piu' lontano
        pending_nights = [o for o in p.night_objectives if o not in p.completed_night]
        if pending_nights:
            def night_completion_ratio(obj: str) -> float:
                if obj.startswith('N_CLUST_'):
                    return min(0.95, len(owned_tiles) / 3.0)
                elif obj.startswith('N_COL_3_'):
                    t_map = {'N_COL_3_PALUDI': 'palude', 'N_COL_3_MONTAGNE': 'montagna', 'N_COL_3_FORESTE': 'foresta'}
                    cnt = sum(1 for t in owned_tiles if t.terrain == t_map[obj])
                    return min(0.95, cnt / 2.0)
                elif obj == 'N_COL_ALBERO':
                    max_f_in_forest = max((t.total_females() for t in owned_tiles if t.terrain == 'foresta'), default=0)
                    return min(0.95, max_f_in_forest / 4.0)
                elif obj == 'N_POS_AVAMPOSTO':
                    inner = sum(1 for t in owned_tiles if hex_distance(t.coord, (0, 0)) <= 3)
                    return min(0.95, inner / 2.0)
                elif obj == 'N_DIF_BLINDATO':
                    betas = sum(cnt for owner, cnt in self.edge_betas.values() if owner == p.pid)
                    return min(0.95, betas / 2.0)
                elif obj == 'N_POP_BRANCO':
                    return min(0.95, tot_f / 10.0)
                return 0.5

            pending_nights.sort(key=night_completion_ratio, reverse=True)
            for rank_idx, n_obj in enumerate(pending_nights):
                # Il piu' vicino al completamento prende 1.0x, l'eventuale secondo 0.7x
                goals_to_eval.append((n_obj, 1.0 if rank_idx == 0 else 0.7))

        # Calcola il potenziale sulle caselle rilevanti (possedute + adiacenti + vicini Alpha + target)
        relevant = set(NEIGHBORS_MAP[p.alpha_pos]) | {p.alpha_pos, (0, 0)} | p.group_targets
        for c in owned_coords:
            relevant.add(c)
            relevant.update(NEIGHBORS_MAP[c])

        for coord in relevant:
            tile = self.board[coord]
            val = 0.0
            is_adj = any(n in owned_coords for n in NEIGHBORS_MAP[coord])

            # 3. Territori Gruppo (priorita' 0.85x)
            for gc in (p.group_targets - p.completed_groups):
                dist_g = hex_distance(coord, gc)
                val += 0.85 * max(0.0, 120.0 - dist_g * 22.0)

            for obj, prio in goals_to_eval:
                obj_val = 0.0
                if obj == 'D_CUORE':
                    d = hex_distance(coord, (0, 0))
                    obj_val = 120.0 - d * 20.0 if d <= 2 else max(0.0, 85.0 - d * 15.0)
                elif obj == 'N_POS_AVAMPOSTO':
                    d = hex_distance(coord, (0, 0))
                    obj_val = 95.0 if (d <= 3 and tile.get_females(p.pid) == 0) else max(0.0, 75.0 - d * 12.0)
                elif obj == 'N_POS_FRONTIERA' and owned_coords:
                    max_d = max(hex_distance(coord, oc) for oc in owned_coords)
                    obj_val = 105.0 if max_d >= 5 else max_d * 14.0
                elif obj.startswith('N_CLUST_') and is_adj and tile.get_females(p.pid) == 0:
                    if (('2P' in obj or '1P' in obj) and tile.terrain == 'palude') or \
                       (('2F' in obj or '1F' in obj) and tile.terrain == 'foresta') or \
                       (('2M' in obj or '1M' in obj) and tile.terrain == 'montagna'):
                        obj_val = 95.0
                elif obj == 'N_COL_3_PALUDI' and tile.terrain == 'palude' and tile.get_females(p.pid) == 0:
                    obj_val = 90.0
                elif obj == 'N_COL_3_MONTAGNE' and tile.terrain == 'montagna' and tile.get_females(p.pid) == 0:
                    obj_val = 90.0
                elif obj == 'N_COL_3_FORESTE' and tile.terrain == 'foresta' and tile.get_females(p.pid) == 0:
                    obj_val = 90.0
                elif obj in ('N_COL_ALBERO', 'D_ECOSISTEMA'):
                    if tile.terrain == 'foresta' and not tile.has_tree:
                        obj_val = 80.0 + tile.total_females() * 15.0
                    elif obj == 'D_ECOSISTEMA' and tile.terrain in ('montagna', 'palude') and tile.get_females(p.pid) == 0:
                        obj_val = 85.0
                elif obj in ('D_RISERVA_TIPO', 'D_RISERVA_CLUST'):
                    if tile.get_females(p.pid) > 0 and tile.total_females() < tile.max_capacity():
                        obj_val = 80.0 + tile.total_females() * 15.0
                    elif obj == 'D_RISERVA_CLUST' and is_adj:
                        obj_val = 65.0
                elif obj in ('D_EGEMONIA', 'N_POP_BRANCO', 'D_POPOLAZIONE') and tile.get_females(p.pid) == 0:
                    obj_val = 65.0

                val += prio * obj_val

            potential[coord] = val
        return potential

    def _generate_candidate_actions(self, p: Player, food: int) -> List[dict]:
        """Genera tutte le azioni legali fattibili con il cibo attuale e ne calcola l'utilita' continua."""
        actions = []
        w = p.weights
        goal_pot = self._get_prioritized_goal_potential(p)
        curr_alpha_pot = goal_pot.get(p.alpha_pos, 0.0)
        owned_tiles = self.get_player_tiles(p.pid)
        tot_f = self.get_player_total_females(p.pid)

        # 1. MOVE_ALPHA (costo 1)
        if food >= 1:
            for c in NEIGHBORS_MAP[p.alpha_pos]:
                if not self.has_enemy_alpha(c, p.pid):
                    t = self.board[c]
                    u_explore = w.w_explore * (95.0 if not t.revealed else 15.0)
                    delta_pot = max(0.0, goal_pot.get(c, 0.0) - curr_alpha_pot)
                    u_goals = w.w_goals * delta_pot
                    has_enemy = t.revealed and any(k != p.pid for k in t.females_by_player)
                    u_agg = w.w_aggression * (85.0 if has_enemy else 0.0)
                    actions.append({
                        'type': 'MOVE_ALPHA', 'cost': 1, 'target': c,
                        'utility': u_explore + u_goals + u_agg
                    })

        # 2. BUILD_TREE (costo 1)
        if food >= 1:
            for t in owned_tiles:
                if t.terrain == 'foresta' and t.total_females() == 4 and not t.has_tree:
                    needs_tree = self._needs_tree_for_objective(p)
                    u_tree = w.w_trees * 130.0 + (w.w_goals * 110.0 if needs_tree else 0.0)
                    actions.append({
                        'type': 'BUILD_TREE', 'cost': 1, 'tile': t,
                        'utility': u_tree
                    })

        # 3. SPAWN_FEMALE (costo 1 se c'e' cucciolo, altrimenti 2)
        spawn_cost = 1 if p.cubs > 0 else 2
        if food >= spawn_cost and tot_f < MAX_FEMALES_PER_PLAYER:
            valid_sp = self._get_valid_spawn_tiles(p, owned_tiles)
            # Valuta le migliori 6 caselle di spawn per efficienza
            for t in valid_sp[:8]:
                if t.total_females() < t.max_capacity():
                    is_new_tile = (t.get_females(p.pid) == 0)
                    # Rendita economica: se ha poche femmine la crescita vale ancora di piu'
                    eco_boost = 1.35 if tot_f < 5 else 1.0
                    u_breed = w.w_breed * eco_boost * (95.0 if is_new_tile else 65.0)
                    u_tree_prep = w.w_trees * (50.0 + t.total_females() * 20.0) if (t.terrain == 'foresta' and not t.has_tree) else 0.0
                    u_goals = w.w_goals * goal_pot.get(t.coord, 0.0)
                    actions.append({
                        'type': 'SPAWN_FEMALE', 'cost': spawn_cost, 'tile': t, 'use_cub': (p.cubs > 0),
                        'utility': u_breed + u_tree_prep + u_goals
                    })

        # 4. ATTACK_FEMALE nella casella attuale dell'Alpha
        alpha_tile = self.board[p.alpha_pos]
        enemies_here = [pid for pid, cnt in alpha_tile.females_by_player.items() if pid != p.pid and cnt > 0]
        if enemies_here and tot_f < MAX_FEMALES_PER_PLAYER:
            target_pid = enemies_here[0]
            defender = self.players[target_pid]
            betas = self.get_tile_betas_for(alpha_tile.coord, target_pid)
            beta_cost = betas * (betas + 1) // 2
            def_card = min(1, defender.leftover_food)
            enemy_f = alpha_tile.get_females(target_pid)
            atk_cost = beta_cost + enemy_f + def_card
            if food >= atk_cost:
                u_agg = w.w_aggression * 140.0 + w.w_breed * 45.0 + w.w_goals * goal_pot.get(alpha_tile.coord, 0.0)
                actions.append({
                    'type': 'ATTACK_FEMALE', 'cost': atk_cost, 'tile': alpha_tile,
                    'target_pid': target_pid, 'betas': betas, 'utility': u_agg
                })

        # 5. WALK_FEMALE (costo 1) - solo da caselle con >= 2 femmine verso caselle a potenziale maggiore
        if food >= 1:
            for t in owned_tiles:
                if t.get_females(p.pid) >= 2:
                    src_pot = goal_pot.get(t.coord, 0.0)
                    for nc in NEIGHBORS_MAP[t.coord]:
                        nt = self.board[nc]
                        if nt.revealed and nt.total_females() < nt.max_capacity() and nt.get_females(p.pid) == 0:
                            gain = goal_pot.get(nc, 0.0) - src_pot
                            if gain > 15.0 or w.w_goals == 0.0:
                                actions.append({
                                    'type': 'WALK_FEMALE', 'cost': 1, 'src': t, 'dest': nt,
                                    'utility': w.w_goals * max(0.0, gain)
                                })

        # 6. PLACE_BETA (costo 1)
        if food >= 1 and owned_tiles:
            first_coord = next(iter(owned_tiles)).coord
            connected = self.get_connected_revealed(first_coord)
            frontier = [c for c in connected if self.board[c].get_females(p.pid) > 0]
            if frontier:
                c_def = random.choice(frontier)
                adj_c = random.choice(NEIGHBORS_MAP[c_def])
                edge = make_edge(c_def, adj_c)
                curr_owner, curr_cnt = self.edge_betas.get(edge, (p.pid, 0))
                if curr_owner == p.pid and curr_cnt < 2:
                    has_def_obj = 'N_DIF_BLINDATO' in [o for o in p.night_objectives if o not in p.completed_night]
                    u_def = w.w_defense * 75.0 + (w.w_goals * 80.0 if has_def_obj else 0.0)
                    actions.append({
                        'type': 'PLACE_BETA', 'cost': 1, 'edge': edge, 'curr_cnt': curr_cnt,
                        'utility': u_def
                    })

        return actions

    def _apply_action(self, p: Player, food: int, act: dict) -> int:
        """Esegue fisicamente l'azione selezionata e scala il relativo costo in cibo."""
        atype = act['type']
        food -= act['cost']

        if atype == 'MOVE_ALPHA':
            p.alpha_pos = act['target']
            self.reveal_tile(p, self.board[act['target']])

        elif atype == 'BUILD_TREE':
            act['tile'].has_tree = True

        elif atype == 'SPAWN_FEMALE':
            if act['use_cub'] and p.cubs > 0:
                p.cubs -= 1
            act['tile'].add_female(p.pid, 1)

        elif atype == 'ATTACK_FEMALE':
            self.total_attacks = getattr(self, 'total_attacks', 0) + 1
            t = act['tile']
            t_pid = act['target_pid']
            if act['betas'] > 0:
                for adj in NEIGHBORS_MAP[t.coord]:
                    edge = make_edge(t.coord, adj)
                    if edge in self.edge_betas and self.edge_betas[edge][0] == t_pid:
                        del self.edge_betas[edge]
            t.remove_female(t_pid, 1)
            t.add_female(p.pid, 1)

        elif atype == 'WALK_FEMALE':
            act['src'].remove_female(p.pid, 1)
            act['dest'].add_female(p.pid, 1)

        elif atype == 'PLACE_BETA':
            self.edge_betas[act['edge']] = (p.pid, act['curr_cnt'] + 1)

        return food

    def play_turn(self, p: Player):
        owned_tiles = self.get_player_tiles(p.pid)
        food = sum(t.food_production_for(p.pid) for t in owned_tiles)
        p.aid_cards += 1

        # Ciclo decisionale continuo: ad ogni passo sceglie l'azione con massima utilita'/cibo
        # finche' ha cibo disponibile e azioni con utilita' positiva!
        max_actions = 15
        for _ in range(max_actions):
            if food < 1:
                break
            candidates = self._generate_candidate_actions(p, food)
            if not candidates:
                break
            # Sceglie l'azione che massimizza (Utilita' / Costo) + piccolo rumore esplorativo
            best_action = max(candidates, key=lambda act: (act['utility'] / act['cost']) + random.uniform(0, 8.0))
            if best_action['utility'] <= 0.5:
                break  # Nessuna azione conveniente: conserva il cibo avanzato come difesa passiva!
            food = self._apply_action(p, food, best_action)

        p.leftover_food = food
        self.evaluate_player_objectives(p)

        # --- MOTORE UNIFICATO PARAMETRICO PER TUTTI GLI ALTRI BOT ---
        w = p.weights
        tile_scores = self._compute_local_tile_scores(p)
        tot_f = self.get_player_total_females(p.pid)
        needs_tree = self._needs_tree_for_objective(p)

        # 1. Calcola passi Alpha in base a w_explore (1, 2 o 3 passi se c'e' base economica)
        if tot_f < 4:
            alpha_steps = 1
        elif w.w_explore >= 0.85:
            alpha_steps = 3
        elif w.w_explore >= 0.45:
            alpha_steps = 2
        else:
            alpha_steps = 1

        food = self._move_alpha_smart(
            p, food, tile_scores,
            max_steps=alpha_steps,
            prefer_enemies=(w.w_aggression >= 0.7),
            prefer_unknown=(w.w_explore >= 0.8)
        )

        # 2. Costruzione Albero (se w_trees alto o richiesto da obiettivo)
        if w.w_trees >= 0.6 or needs_tree:
            food = self._try_build_tree(p, food)

        # 3. Attacco dall'interno (se w_aggression medio-alto e base economica minima)
        if w.w_aggression >= 0.6 and tot_f >= 3:
            food = self._execute_alpha_attack(p, food, aggressive=(w.w_aggression >= 0.8))

        # 4. Crescita / Nascita femmine (spostamento attivo solo se w_goals molto alto e surplus cibo)
        can_walk = (w.w_goals >= 0.8 and tot_f >= 5 and food >= 3)
        food = self._spawn_and_expand(p, food, tile_scores, allow_walk=can_walk)

        # 5. Attacco opportunistico residuo
        if w.w_aggression < 0.6 and food >= 2:
            food = self._execute_alpha_attack(p, food, aggressive=False)

        # 6. Difesa Beta (se w_defense alto o obiettivo difesa attivo)
        if food >= 1 and (w.w_defense >= 0.6 or 'N_DIF_BLINDATO' in p.night_objectives):
            if food == 1 or w.w_defense >= 0.8:
                food = self._place_betas(p, food)

        p.leftover_food = food
        self.evaluate_player_objectives(p)

    def _get_owned_clusters(self, owned_tiles: List[Tile]) -> List[List[Tile]]:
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
                    for n in NEIGHBORS_MAP[curr]:
                        if n in owned_map and n not in visited:
                            visited.add(n)
                            q.append(n)
                clusters.append(comp)
        return clusters

    def _is_night_objective_met(self, p: Player, obj_name: str, owned_tiles: List[Tile]) -> bool:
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

        elif obj_name == 'N_COL_3_PALUDI':
            return sum(1 for t in owned_tiles if t.terrain == 'palude') >= 2 and len(owned_tiles) >= 3
        elif obj_name == 'N_COL_3_MONTAGNE':
            return sum(1 for t in owned_tiles if t.terrain == 'montagna') >= 2 and len(owned_tiles) >= 3
        elif obj_name == 'N_COL_3_FORESTE':
            return sum(1 for t in owned_tiles if t.terrain == 'foresta') >= 2 and len(owned_tiles) >= 3
        elif obj_name == 'N_COL_ALBERO':
            return any(t.terrain == 'foresta' and t.has_tree for t in owned_tiles)

        elif obj_name == 'N_POS_AVAMPOSTO':
            inner = sum(1 for t in owned_tiles if hex_distance(t.coord, (0, 0)) <= 3)
            return inner >= 2 and p.tiles_revealed >= 5
        elif obj_name == 'N_POS_FRONTIERA':
            coords = [t.coord for t in owned_tiles]
            return any(hex_distance(c1, c2) >= 5 for c1 in coords for c2 in coords)
        elif obj_name == 'N_DIF_BLINDATO':
            # Alzato a 3 territori e >= 4 Beta per renderlo più significativo
            total_betas = sum(cnt for owner, cnt in self.edge_betas.values() if owner == p.pid)
            return len(owned_tiles) >= 3 and total_betas >= 4
        elif obj_name == 'N_POP_BRANCO':
            return len(owned_tiles) >= 5 and self.get_player_total_females(p.pid) >= 10

        return False

    def _is_day_objective_met(self, p: Player, obj_name: str, owned_tiles: List[Tile]) -> bool:
        if obj_name == 'D_CUORE':
            # Controlla (0,0) + 1 esagono adiacente, oppure 4 esagoni a raggio <= 2
            center_ok = self.board[(0, 0)].get_females(p.pid) > 0
            ring1_cnt = sum(1 for n in NEIGHBORS_MAP[(0, 0)] if self.board[n].get_females(p.pid) > 0)
            core_cnt = sum(1 for t in owned_tiles if hex_distance(t.coord, (0, 0)) <= 2)
            return (center_ok and ring1_cnt >= 1) or (core_cnt >= 4)

        elif obj_name == 'D_RISERVA_TIPO':
            # Riempi al massimo 4 territori qualsiasi (invece di 3)
            full_cnt = sum(1 for t in owned_tiles if t.total_females() == t.max_capacity())
            return full_cnt >= 4

        elif obj_name == 'D_RISERVA_CLUST':
            # 4 territori adiacenti tutti pieni (invece di 5, così sale dal 4.7% al ~18%)
            for comp in self._get_owned_clusters(owned_tiles):
                full_in_comp = sum(1 for t in comp if t.total_females() == t.max_capacity())
                if len(comp) >= 4 and full_in_comp >= 4:
                    return True
            return False

        elif obj_name == 'D_ECOSISTEMA':
            # 1 Foresta con Albero + 2 Montagne + 2 Paludi
            f_tree = sum(1 for t in owned_tiles if t.terrain == 'foresta' and t.has_tree)
            m_cnt = sum(1 for t in owned_tiles if t.terrain == 'montagna')
            p_cnt = sum(1 for t in owned_tiles if t.terrain == 'palude')
            return f_tree >= 1 and m_cnt >= 2 and p_cnt >= 2

        elif obj_name == 'D_EGEMONIA':
            # Controlla almeno 12 territori totali (invece di 10)
            return len(owned_tiles) >= 12

        elif obj_name == 'D_POPOLAZIONE':
            # 17 femmine su >= 9 territori (invece di 19 su 10, così sale dal 4.4% al ~18%)
            return len(owned_tiles) >= 9 and self.get_player_total_females(p.pid) >= 17

        return False

    def evaluate_player_objectives(self, p: Player):
        owned_tiles = self.get_player_tiles(p.pid)

        # A. Territori Gruppo scoperti da altri (+5 pt)
        for g_coord in p.group_targets:
            if g_coord not in p.completed_groups and self.board[g_coord].get_females(p.pid) >= 1:
                p.completed_groups.add(g_coord)
                p.pts_extra += 5
                p.points += 5

        # B. Obiettivi Notte (5 pt + 1 pt primo a completarlo, oppure tenuto segreto in fase Giorno per +1 pt finale)
        for idx, n_obj in enumerate(p.night_objectives):
            if n_obj not in p.completed_night and self._is_night_objective_met(p, n_obj, owned_tiles):
                p.completed_night.add(n_obj)
                p.aid_cards += 1
                if idx == 0:
                    p.pts_night += 5
                else:
                    p.pts_extra += 5
                p.points += 5

                if self.phase == 'NIGHT':
                    # Primo giocatore in assoluto a chiudere Notte -> +1 pt bonus velocita'!
                    p.pts_bonus += 1
                    p.points += 1
                    self.phase = 'DAY'
                    for pl in self.players:
                        if pl.day_objective is None and self.day_deck:
                            pl.day_objective = self.day_deck.pop()
                elif p.secret_night_candidate is None:
                    # Completato durante fase Giorno -> candidato al +1 pt segretezza a fine partita!
                    p.secret_night_candidate = n_obj

        # C. Obiettivo Giorno (8 pt + 1 pt al primo giocatore che lo raggiunge)
        if self.phase == 'DAY' and p.day_objective and not p.day_done:
            if self._is_day_objective_met(p, p.day_objective, owned_tiles):
                is_first_day = not any(other.day_done for other in self.players)
                p.day_done = True
                p.pts_day += 8
                p.points += 8
                if is_first_day:
                    p.pts_bonus += 1
                    p.points += 1

    def calculate_final_winner(self) -> str:
        # 1. Verifica mantenimento obiettivo Notte segreto (+1 pt)
        for p in self.players:
            if p.secret_night_candidate is not None:
                owned = self.get_player_tiles(p.pid)
                if self._is_night_objective_met(p, p.secret_night_candidate, owned):
                    p.pts_bonus += 1
                    p.points += 1

        # 2. Maggioranze (+3 pt femmine, +3 pt territori)
        max_f = max(self.get_player_total_females(p.pid) for p in self.players)
        max_t = max(len(self.get_player_tiles(p.pid)) for p in self.players)
        for p in self.players:
            if self.get_player_total_females(p.pid) == max_f and max_f > 0:
                p.pts_maj += 3
                p.points += 3
            if len(self.get_player_tiles(p.pid)) == max_t and max_t > 0:
                p.pts_maj += 3
                p.points += 3

        winner = max(self.players, key=lambda x: (x.points, self.get_player_total_females(x.pid)))
        return winner.archetype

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

# --- 4. ESECUZIONE MONTE CARLO & DIAGNOSTICA COMPLETA ---
if __name__ == "__main__":
    from collections import Counter

    N_SIMS = 2000
    ARCHETYPES = ['rusher', 'ecobuilder', 'aggressor']
    ALL_OBJS = NIGHT_DECK + DAY_DECK

    wins = {a: 0 for a in ARCHETYPES}
    total_turns = 0
    total_trees = 0
    winner_scores = []
    runner_up_scores = []

    obj_drawn = {o: 0 for o in ALL_OBJS}
    obj_completed = {o: 0 for o in ALL_OBJS}
    obj_led_to_win = {o: 0 for o in ALL_OBJS}

    # Statistiche 2° Obiettivo Notte & Territorio Gruppo: [occorrenze, vittorie]
    extra_stats = {
        'NESSUN_EXTRA': list((0, 0)),
        '2_OBIETTIVO_NOTTE_PESCATO': list((0, 0)),
        '2_OBIETTIVO_NOTTE_COMPLETATO': list((0, 0)),
        'TARGET_GRUPPO_ASSEGNATO': list((0, 0)),
        'TARGET_GRUPPO_COMPLETATO': list((0, 0)),
    }

    # Contatore combinazioni vincenti
    winning_combos = Counter()

    for _ in range(N_SIMS):
        deck_arch = ARCHETYPES * 2
        random.shuffle(deck_arch)
        sim = GorillaGameSim(num_players=6, archetypes=deck_arch)
        winner_arch, turns, trees = sim.run(max_turns=40)
        wins[winner_arch] += 1
        total_turns += turns
        total_trees += trees

        ranked = sorted(sim.players, key=lambda x: (x.points, sim.get_player_total_females(x.pid)), reverse=True)
        winner_player = ranked[0]
        winner_scores.append(ranked[0].points)
        runner_up_scores.append(ranked[1].points)

        for pl in sim.players:
            is_winner = (pl.pid == winner_player.pid)

            for no in pl.night_objectives:
                obj_drawn[no] += 1
                if no in pl.completed_night:
                    obj_completed[no] += 1
                    if is_winner:
                        obj_led_to_win[no] += 1

            if pl.day_objective:
                do = pl.day_objective
                obj_drawn[do] += 1
                if pl.day_done:
                    obj_completed[do] += 1
                    if is_winner:
                        obj_led_to_win[do] += 1

            # Analisi eventi extra (2° Notte vs Target Gruppo)
            has_2nd_night = len(pl.night_objectives) >= 2
            done_2nd_night = has_2nd_night and (pl.night_objectives[1] in pl.completed_night)
            has_group = len(pl.group_targets) > 0
            done_group = len(pl.completed_groups) > 0

            if not has_2nd_night and not has_group:
                extra_stats['NESSUN_EXTRA'][0] += 1
                if is_winner:
                    extra_stats['NESSUN_EXTRA'][1] += 1
            if has_2nd_night:
                extra_stats['2_OBIETTIVO_NOTTE_PESCATO'][0] += 1
                if is_winner:
                    extra_stats['2_OBIETTIVO_NOTTE_PESCATO'][1] += 1
            if done_2nd_night:
                extra_stats['2_OBIETTIVO_NOTTE_COMPLETATO'][0] += 1
                if is_winner:
                    extra_stats['2_OBIETTIVO_NOTTE_COMPLETATO'][1] += 1
            if has_group:
                extra_stats['TARGET_GRUPPO_ASSEGNATO'][0] += 1
                if is_winner:
                    extra_stats['TARGET_GRUPPO_ASSEGNATO'][1] += 1
            if done_group:
                extra_stats['TARGET_GRUPPO_COMPLETATO'][0] += 1
                if is_winner:
                    extra_stats['TARGET_GRUPPO_COMPLETATO'][1] += 1

            if is_winner:
                n1 = pl.night_objectives[0] if pl.night_objectives[0] in pl.completed_night else "NONE"
                extra_tag = "+2°NOTTE" if done_2nd_night else ("+GRUPPO" if done_group else "")
                d1 = pl.day_objective if pl.day_done else "NO_DAY"
                combo_label = f"{n1} {extra_tag} + {d1}".replace("  ", " ")
                winning_combos[combo_label] += 1

    print(f"Simulazioni v1.6: {N_SIMS} (6 Giocatori) | Durata media: {total_turns / N_SIMS:.1f} turni | Alberi medi: {total_trees / N_SIMS:.2f}")
    print(f"Punteggio medio vincitore: {sum(winner_scores)/N_SIMS:.2f} pt (2° classificato: {sum(runner_up_scores)/N_SIMS:.2f} pt)")
    for k, v in wins.items():
        print(f"Archetipo {k:12s}: {v / N_SIMS * 100:.1f}% vittorie")

    print("\n--- Bilanciamento & Impatto Vittoria delle 18 Carte Obiettivo ---")
    print(f"{'Obiettivo':18s} | {'Completato':12s} | {'Vittoria se Completato':22s}")
    print("-" * 58)
    for obj in ALL_OBJS:
        comp_rate = (obj_completed[obj] / obj_drawn[obj] * 100) if obj_drawn[obj] > 0 else 0
        win_if_comp = (obj_led_to_win[obj] / obj_completed[obj] * 100) if obj_completed[obj] > 0 else 0
        print(f"{obj:18s} | {comp_rate:10.1f}% | {win_if_comp:20.1f}%")

    print("\n--- Impatto 2° Obiettivo Notte vs Territorio Gruppo ---")
    for label, (tot, w) in extra_stats.items():
        wr = (w / tot * 100) if tot > 0 else 0
        print(f"{label:30s}: {wr:5.1f}% vittorie ({w}/{tot} casi)")

    print("\n--- Top 8 Combinazioni di Obiettivi piu' Vincenti ---")
    for combo, cnt in winning_combos.most_common(8):
        print(f"{combo:45s}: {cnt:4d} vittorie ({cnt / N_SIMS * 100:.1f}%)")
