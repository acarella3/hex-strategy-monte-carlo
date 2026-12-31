import math
import random
from collections import Counter
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from simulation import GorillaGameSim, NIGHT_DECK, DAY_DECK, StrategyWeights, PRESET_STRATEGIES
from objectives_data import OBJECTIVES_INFO, STRATEGIES_INFO

LANG = "it"  # Cambia in "en" per tradurre tutta l'interfaccia in inglese!
OBJ_DESC = {k: v[LANG] for k, v in OBJECTIVES_INFO.items()}
STRATEGY_DESC = {k: v[LANG] for k, v in STRATEGIES_INFO.items()}

# --- INIZIALIZZAZIONE PESI MODIFICABILI IN SESSION_STATE ---
if "active_weights" not in st.session_state:
    st.session_state.active_weights = {
        k: StrategyWeights(**vars(v)) for k, v in PRESET_STRATEGIES.items()
    }
    st.session_state.active_weights["custom_bot"] = StrategyWeights(
        w_explore=0.6, w_breed=0.7, w_trees=0.6, w_aggression=0.4, w_goals=0.8, w_defense=0.4
    )

with st.sidebar:
    st.header("🎛️ Laboratorio Pesi AI")
    use_custom = st.checkbox("Includi 'custom_bot' (al posto di random_bot)", value=True)
    selected_strat = st.selectbox(
        "Modifica i pesi di:",
        options=list(("custom_bot", "goal_rusher", "ecobuilder", "breeder", "scout_explorer", "aggressor"))
    )
    w_obj = st.session_state.active_weights[selected_strat]

    w_obj.w_explore = st.slider("🔭 Esplorazione (Passi Alpha)", 0.0, 1.0, float(w_obj.w_explore), 0.1)
    w_obj.w_breed = st.slider("🦍 Crescita (Nuove Femmine)", 0.0, 1.0, float(w_obj.w_breed), 0.1)
    w_obj.w_trees = st.slider("🌳 Alberi (+3 cibo/turno)", 0.0, 1.0, float(w_obj.w_trees), 0.1)
    w_obj.w_aggression = st.slider("⚔️ Aggressione (Attacchi Alpha)", 0.0, 1.0, float(w_obj.w_aggression), 0.1)
    w_obj.w_goals = st.slider("🎯 Focus Obiettivi (Notte/Giorno)", 0.0, 1.0, float(w_obj.w_goals), 0.1)
    w_obj.w_defense = st.slider("🛡️ Difesa (Maschi Beta)", 0.0, 1.0, float(w_obj.w_defense), 0.1)

    if st.button("🔄 Ripristina Pesi Originali"):
        st.session_state.active_weights = {
            k: StrategyWeights(**vars(v)) for k, v in PRESET_STRATEGIES.items()
        }
        st.session_state.active_weights["custom_bot"] = StrategyWeights(0.6, 0.7, 0.6, 0.4, 0.8, 0.4)
        st.rerun()

st.set_page_config(page_title="Hex Strategy Monte Carlo Lab", layout="wide")
st.title("🦍 Hexagonal Multi-Agent Strategy Lab (91-Hex Board)")
st.caption("Agent-Based Modeling & Monte Carlo Simulation for Asymmetric Board Game Balancing")

# --- FUNZIONE DI CONVERSIONE ESAGONI (q, r) -> COORDINATE CARTESIANE (x, y) ---
def axial_to_xy(q: int, r: int, size: float = 1.0):
    x = size * (math.sqrt(3) * q + math.sqrt(3) / 2.0 * r)
    y = size * (3.0 / 2.0 * r)
    return x, y

def execute_single_player_step(sim: GorillaGameSim):
    """Fa giocare esattamente UN giocatore alla volta e registra cosa ha fatto nel log."""
    if sim.game_over:
        return

    pid = sim.current_player_idx
    p = sim.players[pid]
    if pid == 0:
        sim.turn += 1

    old_alpha = p.alpha_pos
    old_f = sim.get_player_total_females(pid)
    old_t = len(sim.get_player_tiles(pid))
    old_trees = sum(1 for t in sim.board.values() if t.has_tree)
    old_pts = p.points

    sim.play_turn(p)

    new_f = sim.get_player_total_females(pid)
    new_t = len(sim.get_player_tiles(pid))
    new_trees = sum(1 for t in sim.board.values() if t.has_tree)
    actions = []

    if p.alpha_pos != old_alpha:
        terr = sim.board[p.alpha_pos].terrain.upper()
        actions.append(f"Alpha -> {p.alpha_pos} ({terr})")
    if new_trees > old_trees:
        actions.append("🌳 Costruito Albero (+3 cibo)")
    if new_f > old_f:
        actions.append(f"+{new_f - old_f} Femmine (tot {new_f})")
    if new_t > old_t:
        actions.append(f"+{new_t - old_t} Territori (tot {new_t})")
    if p.points > old_pts:
        actions.append(f"⭐ +{p.points - old_pts} Punti Obiettivo!")
    if not actions:
        actions.append("Consolida posizione / difesa")

    log_entry = f"**[R{sim.turn} - P{pid} {p.archetype.upper()}]** " + " | ".join(actions)
    sim.action_log.insert(0, log_entry)
    sim.last_moved_coord = p.alpha_pos

    sim.current_player_idx = (pid + 1) % sim.num_players
    if sim.current_player_idx == 0 and any(pl.day_done for pl in sim.players):
        sim.calculate_final_winner()
        sim.game_over = True
        sim.action_log.insert(0, "🏁 **FINE PARTITA! Assegnate maggioranze (+3F / +3T).**")

def init_live_game():
    arch = ['breeder', 'scout_explorer', 'ecobuilder', 'aggressor', 'goal_rusher']
    arch.append('custom_bot' if st.session_state.get("use_custom_flag", True) else 'random_bot')
    random.shuffle(arch)

    s = GorillaGameSim(num_players=6, archetypes=arch)
    # Applica i pesi correnti configurati nella sidebar a ciascun giocatore
    for p in s.players:
        if p.archetype in st.session_state.active_weights:
            p.weights = StrategyWeights(**vars(st.session_state.active_weights[p.archetype]))

    s.current_player_idx = 0
    s.game_over = False
    s.action_log = ["🎲 Partita iniziata con i pesi configurati nella sidebar!"]
    s.last_moved_coord = None
    return s

def build_board_figure(sim: GorillaGameSim):
    terrain_colors = {
        'foresta': '#2e7d32',
        'palude': '#00838f',
        'montagna': '#757575',
        'partenza': '#f9a825',
        'gruppo': '#8e24aa',
        'deserto': '#e0c097',
    }
    player_colors = ['#e53935', '#1e88e5', '#43a047', '#fb8c00', '#8e24aa', '#00acc1']

    fig = go.Figure()

    # Disegna i 91 esagoni
    for (q, r), tile in sim.board.items():
        cx, cy = axial_to_xy(q, r, size=1.0)
        angles = [math.radians(60 * i - 30) for i in range(6)]
        hx = [cx + 0.96 * math.cos(a) for a in angles] + [cx + 0.96 * math.cos(angles[0])]
        hy = [cy + 0.96 * math.sin(a) for a in angles] + [cy + 0.96 * math.sin(angles[0])]

        fill_col = terrain_colors.get(tile.terrain, '#cccccc') if tile.revealed else '#263238'
        is_highlighted = (getattr(sim, 'last_moved_coord', None) == (q, r))
        border_col = "#ffeb3b" if is_highlighted else "#111111"
        border_w = 3.0 if is_highlighted else 1.2

        label_lines = [f"<b>({q},{r})</b> {tile.terrain.upper() if tile.revealed else 'HIDDEN'}"]
        if tile.has_tree:
            label_lines.append("🌳 ALBERO (+3 cibo)")
        if tile.terrain == 'gruppo' and tile.group_pid is not None:
            label_lines.append(f"🎯 Gruppo P{tile.group_pid}")
        for pid, cnt in tile.females_by_player.items():
            label_lines.append(f"P{pid} ({sim.players[pid].archetype[:3]}): {cnt}F")

        # Testo sintetico dentro l'esagono
        short_txt = ""
        if tile.revealed:
            f_str = "".join(f"P{pid}:{cnt}" for pid, cnt in tile.females_by_player.items())
            tree_str = "🌳" if tile.has_tree else ""
            short_txt = f"{tile.terrain[:3].upper()}{tree_str}<br>{f_str}"

        fig.add_trace(go.Scatter(
            x=hx, y=hy,
            fill="toself",
            fillcolor=fill_col,
            line=dict(color=border_col, width=border_w),
            mode="lines",
            text="<br>".join(label_lines),
            hoverinfo="text",
            showlegend=False
        ))
        if short_txt:
            fig.add_annotation(x=cx, y=cy, text=short_txt, showarrow=False,
                               font=dict(size=9, color="white"))

    # Disegna gli Alpha come stelle/marcatori grandi
    for p in sim.players:
        ax, ay = axial_to_xy(*p.alpha_pos, size=1.0)
        fig.add_trace(go.Scatter(
            x=[ax], y=[ay + 0.35],
            mode="markers+text",
            marker=dict(size=14, color=player_colors[p.pid], symbol="star", line=dict(color="white", width=1)),
            text=[f"A{p.pid}"],
            textposition="top center",
            textfont=dict(color="white", size=10),
            name=f"Alpha P{p.pid} ({p.archetype})"
        ))

    fig.update_layout(
        height=720,
        plot_bgcolor="#121212",
        paper_bgcolor="#121212",
        xaxis=dict(visible=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(visible=False),
        margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(font=dict(color="white"))
    )
    return fig

# --- DUE SCHEDE: 1) PLANCIA INTERATTIVA LIVE  2) ANALISI MONTE CARLO ---
tab_board, tab_stats = st.tabs(["🗺️ Plancia Esagonale Live (Step-by-Step)", "📊 Dashboard Statistiche Monte Carlo"])

with tab_board:
    if 'live_sim' not in st.session_state or not hasattr(st.session_state.live_sim, 'action_log'):
        st.session_state.live_sim = init_live_game()

    sim = st.session_state.live_sim
    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1, 2])
    with c1:
        if st.button("⏭️ Turno Singolo (1 Giocatore)", disabled=sim.game_over):
            execute_single_player_step(sim)
    with c2:
        if st.button("▶️ Round Completo (6 Giocatori)", disabled=sim.game_over):
            for _ in range(6):
                if not sim.game_over:
                    execute_single_player_step(sim)
    with c3:
        if st.button("🔄 Nuova Partita"):
            st.session_state.live_sim = init_live_game()
            sim = st.session_state.live_sim
    with c4:
        next_p = f"P{sim.current_player_idx} ({sim.players[sim.current_player_idx].archetype})" if not sim.game_over else "FINITA"
        st.markdown(f"**Round:** `{sim.turn}` | **Fase:** `{sim.phase}` | **Prossimo:** `{next_p}` | **Mazzo Notte:** `{len(sim.night_deck)} carte`")

    col_map, col_side = st.columns([2.1, 1.2])
    with col_map:
        st.plotly_chart(build_board_figure(sim), use_container_width=True)
    with col_side:
        st.subheader("📜 Diario Azioni (Ultime mosse)")
        with st.container(height=200):
            for msg in sim.action_log[:12]:
                st.markdown(msg)

        st.subheader("🦍 Obiettivi & Stato Giocatori")
        for p in sim.players:
            tot_f = sim.get_player_total_females(p.pid)
            tot_t = len(sim.get_player_tiles(p.pid))
            is_turn = (p.pid == sim.current_player_idx and not sim.game_over)
            prefix = "👉 " if is_turn else ""
            with st.expander(f"{prefix}P{p.pid} ({p.archetype.upper()}) — {p.points} pt | {tot_f}F, {tot_t}T", expanded=is_turn):
                for no in p.night_objectives:
                    done_icon = "✅" if no in p.completed_night else "⏳"
                    st.markdown(f"{done_icon} **Notte (`{no}`):** {OBJ_DESC.get(no, '')}")
                if p.group_targets:
                    done_g = "✅" if len(p.completed_groups) > 0 else "🎯"
                    st.markdown(f"{done_g} **Gruppo:** raggiungi `{list(p.group_targets)}` (+5 pt)")
                if p.day_objective:
                    done_d = "✅" if p.day_done else "⏳"
                    st.markdown(f"{done_d} **Giorno (`{p.day_objective}`):** {OBJ_DESC.get(p.day_objective, '')}")

STRATEGY_DESC = {
    'goal_rusher': "**Goal Rusher:** Ottimizza il percorso verso gli obiettivi Notte/Giorno, spostando femmine solo quando chiude un obiettivo.",
    'ecobuilder': "**EcoBuilder:** Concentra le femmine sulle Foreste per arrivare a 4 e piantare Alberi (+3 cibo/turno), massimizzando la rendita.",
    'breeder': "**Breeder:** Spende il 100% del cibo per generare quante più femmine possibili ogni turno (zero spostamenti superflui).",
    'scout_explorer': "**Scout Explorer:** Fa correre l'Alpha fino a 3 caselle a turno nell'ignoto per scoprire Foreste (cuccioli gratis) e territori Gruppo.",
    'aggressor': "**Aggressor:** Costruisce una base di 5 femmine e poi caccia gli avversari con l'Alpha, assaltando i territori nemici dall'interno.",
    'random_bot': "**Random Bot (Baseline):** Esegue azioni legali casuali; serve come controllo scientifico per misurare il peso della strategia sul caso.",
    'custom_bot': "Strategia personalizzata configurata dagli slider nella barra laterale."
}

with tab_stats:
    with st.expander("📖 Guida & Pesi Numerici Attivi delle Strategie", expanded=True):
        weight_rows = list()
        for st_key, w_val in st.session_state.active_weights.items():
            weight_rows.append({
                "Strategia": st_key,
                "Descrizione": STRATEGY_DESC.get(st_key, "Strategia personalizzata configurabile dalla sidebar."),
                "Esplorazione": w_val.w_explore,
                "Crescita": w_val.w_breed,
                "Alberi": w_val.w_trees,
                "Aggressione": w_val.w_aggression,
                "Obiettivi": w_val.w_goals,
                "Difesa": w_val.w_defense,
            })
        st.dataframe(
         pd.DataFrame(weight_rows),
         use_container_width=True,
         hide_index=True,
         column_config={
             "Descrizione": st.column_config.TextColumn("Descrizione", width="large")
         }
        )

    n_runs = st.slider("Numero di partite simulate", min_value=200, max_value=3000, value=1000, step=200)
    if st.button("🚀 Lancia Simulazione Monte Carlo"):
        ARCHETYPES = ['breeder', 'scout_explorer', 'ecobuilder', 'aggressor', 'goal_rusher']
        ARCHETYPES.append('custom_bot' if use_custom else 'random_bot')
        ALL_OBJS = NIGHT_DECK + DAY_DECK + ['TARGET_GRUPPO']

        wins = {a: 0 for a in ARCHETYPES}
        obj_drawn = {o: 0 for o in ALL_OBJS}
        obj_completed = {o: 0 for o in ALL_OBJS}
        obj_led_to_win = {o: 0 for o in ALL_OBJS}

        win_breakdown = {a: {"1° Notte": 0, "Extra (2°Notte/Gruppo)": 0, "Giorno": 0, "Bonus Vel/Segr": 0, "Maggioranze": 0} for a in ARCHETYPES}
        all_breakdown = {a: {"1° Notte": 0, "Extra (2°Notte/Gruppo)": 0, "Giorno": 0, "Bonus Vel/Segr": 0, "Maggioranze": 0} for a in ARCHETYPES}
        winner_extra_profile = {"Nessun Extra": 0, "Solo 2° Notte": 0, "Solo Gruppo": 0, "Entrambi (2° Notte + Gruppo)": 0}

        tot_turns = 0
        tot_trees = 0
        tot_attacks = 0
        maj_comebacks = 0
        min_winner_pts = 999

        prog = st.progress(0, text="Simulazione partite in corso...")
        for i in range(n_runs):
            deck_a = ARCHETYPES.copy()
            random.shuffle(deck_a)
            s = GorillaGameSim(num_players=6, archetypes=deck_a)
            for pl_init in s.players:
                if pl_init.archetype in st.session_state.active_weights:
                    pl_init.weights = st.session_state.active_weights[pl_init.archetype]

            w_arch, turns, trees = s.run(max_turns=80)

            wins[w_arch] += 1
            tot_turns += turns
            tot_trees += trees
            tot_attacks += getattr(s, 'total_attacks', 0)

            ranked = sorted(s.players, key=lambda x: (x.points, s.get_player_total_females(x.pid)), reverse=True)
            wp = ranked[0]
            second_p = ranked[1]
            if wp.points < min_winner_pts:
                min_winner_pts = wp.points

            if (wp.points - wp.pts_maj) < (second_p.points - second_p.pts_maj):
                maj_comebacks += 1

            win_breakdown[wp.archetype]["1° Notte"] += wp.pts_night
            win_breakdown[wp.archetype]["Extra (2°Notte/Gruppo)"] += wp.pts_extra
            win_breakdown[wp.archetype]["Giorno"] += wp.pts_day
            win_breakdown[wp.archetype]["Bonus Vel/Segr"] += wp.pts_bonus
            win_breakdown[wp.archetype]["Maggioranze"] += wp.pts_maj

            w_has_2n = len(wp.night_objectives) >= 2 and (wp.night_objectives[1] in wp.completed_night)
            w_has_g = len(wp.completed_groups) > 0
            if w_has_2n and w_has_g:
                winner_extra_profile["Entrambi (2° Notte + Gruppo)"] += 1
            elif w_has_2n:
                winner_extra_profile["Solo 2° Notte"] += 1
            elif w_has_g:
                winner_extra_profile["Solo Gruppo"] += 1
            else:
                winner_extra_profile["Nessun Extra"] += 1

            for pl in s.players:
                is_w = (pl.pid == wp.pid)
                for no in pl.night_objectives:
                    obj_drawn[no] += 1
                    if no in pl.completed_night:
                        obj_completed[no] += 1
                        if is_w:
                            obj_led_to_win[no] += 1
                if pl.day_objective:
                    do = pl.day_objective
                    obj_drawn[do] += 1
                    if pl.day_done:
                        obj_completed[do] += 1
                        if is_w:
                            obj_led_to_win[do] += 1
                if len(pl.group_targets) > 0:
                    obj_drawn['TARGET_GRUPPO'] += 1
                    if len(pl.completed_groups) > 0:
                        obj_completed['TARGET_GRUPPO'] += 1
                        if is_w:
                            obj_led_to_win['TARGET_GRUPPO'] += 1
                
                all_breakdown[pl.archetype]["1° Notte"] += pl.pts_night
                all_breakdown[pl.archetype]["Extra (2°Notte/Gruppo)"] += pl.pts_extra
                all_breakdown[pl.archetype]["Giorno"] += pl.pts_day
                all_breakdown[pl.archetype]["Bonus Vel/Segr"] += pl.pts_bonus
                all_breakdown[pl.archetype]["Maggioranze"] += pl.pts_maj


            if (i + 1) % max(1, (n_runs // 20)) == 0 or (i + 1) == n_runs:
                prog.progress((i + 1) / n_runs, text=f"Completate {i + 1}/{n_runs} partite...")
        prog.empty()

        st.session_state.mc_results = {
            "n_runs": n_runs, "wins": wins, "tot_turns": tot_turns,
            "tot_trees": tot_trees, "tot_attacks": tot_attacks,
            "maj_comebacks": maj_comebacks, "min_winner_pts": min_winner_pts,
            "win_breakdown": win_breakdown, "winner_extra_profile": winner_extra_profile,
            "all_breakdown": all_breakdown,
            "obj_drawn": obj_drawn, "obj_completed": obj_completed, "obj_led_to_win": obj_led_to_win,
        }

    # --- VISUALIZZAZIONE PERSISTENTE DA SESSION_STATE ---
    if "mc_results" in st.session_state and "winner_extra_profile" in st.session_state.mc_results:
        res = st.session_state.mc_results
        nr = res["n_runs"]
        STRATEGY_COLORS = {
            'goal_rusher': '#00e676', 'ecobuilder': '#ff9100', 'breeder': '#29b6f6',
            'scout_explorer': '#ab47bc', 'aggressor': '#ff1744', 'random_bot': '#78909c',
            'custom_bot': '#ffd600'
        }

        st.subheader(f"📌 Metriche Medie su {nr} Partite (Punteggio Minimo Vincitore: {res['min_winner_pts']} pt)")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Durata Media", f"{res['tot_turns'] / nr:.1f} turni")
        k2.metric("Alberi Piantati", f"{res['tot_trees'] / nr:.2f} / partita")
        k3.metric("Aggressioni Alpha", f"{res['tot_attacks'] / nr:.2f} / partita")
        k4.metric("Ribaltamenti da Maggioranze", f"{res['maj_comebacks'] / nr * 100:.1f}%")

        st.divider()

        col1, col2 = st.columns(2)
        with col1:
            df_w = pd.DataFrame({
                "Strategia": list(res["wins"].keys()),
                "Vittorie (%)": [round(v / nr * 100, 1) for v in res["wins"].values()]
            }).sort_values("Vittorie (%)", ascending=False)
            fig_w = px.bar(
                df_w, x="Strategia", y="Vittorie (%)", color="Strategia",
                color_discrete_map=STRATEGY_COLORS, text="Vittorie (%)",
                title="1. Win-Rate Globale per Strategia"
            )
            fig_w.update_traces(texttemplate='%{text}%', textposition='outside')
            fig_w.update_layout(showlegend=False, yaxis_range=list((0, max(df_w["Vittorie (%)"]) * 1.18)))
            st.plotly_chart(fig_w, use_container_width=True)

        with col2:
            bd_mode = st.radio(
                "Popolazione analizzata:",
                options=["Tutti i Giocatori (Media Globale)", "Solo Vincitori"],
                horizontal=True
            )
            bd_rows = list()
            use_all = (bd_mode == "Tutti i Giocatori (Media Globale)" and "all_breakdown" in res)
            source_dict = res["all_breakdown"] if use_all else res["win_breakdown"]

            for arch in res["wins"].keys():
                denom = nr if use_all else res["wins"][arch]
                if denom > 0:
                    for cat, pts_sum in source_dict[arch].items():
                        bd_rows.append({"Strategia": arch, "Fonte Punti": cat, "Punti Medi": round(pts_sum / denom, 2)})

            df_bd = pd.DataFrame(bd_rows)
            fig_bd = px.bar(
                df_bd, x="Strategia", y="Punti Medi", color="Fonte Punti", barmode="stack",
                title=f"2. Composizione Media Punti ({bd_mode})"
            )
            st.plotly_chart(fig_bd, use_container_width=True)

        df_ex = pd.DataFrame({
            "Extra Completati dal Vincitore": list(res["winner_extra_profile"].keys()),
            "Partite Vinte": list(res["winner_extra_profile"].values())
        })
        fig_pie = px.pie(
            df_ex, names="Extra Completati dal Vincitore", values="Partite Vinte", hole=0.4,
            title="3. Obiettivi Extra nei Vincitori (Totale = 100%)"
        )
        st.plotly_chart(fig_pie, use_container_width=True)

        st.divider()

        rows = list()
        for o in (NIGHT_DECK + ['TARGET_GRUPPO'] + DAY_DECK):
            drawn = res["obj_drawn"][o]
            comp = res["obj_completed"][o]
            led_w = res["obj_led_to_win"][o]
            c_rate = (comp / drawn * 100) if drawn > 0 else 0
            w_rate = (led_w / comp * 100) if comp > 0 else 0
            impact_idx = round((c_rate / 100.0) * (w_rate / 100.0), 3)
            fase_lbl = "Gruppo (5 pt)" if o == 'TARGET_GRUPPO' else ("Notte (5 pt)" if o.startswith("N_") else "Giorno (8 pt)")
            desc_lbl = "Raggiungi il tuo territorio Gruppo scoperto da altri" if o == 'TARGET_GRUPPO' else OBJ_DESC.get(o, "")
            rows.append({
                "Obiettivo": o, "Fase": fase_lbl, "Descrizione": desc_lbl,
                "% Completamento": round(c_rate, 1),
                "% Vittoria se Completato": round(w_rate, 1),
                "Indice Impatto (0-1)": impact_idx
            })
        df_obj = pd.DataFrame(rows)

        fig_scatter = px.scatter(
            df_obj, x="% Completamento", y="% Vittoria se Completato",
            size="Indice Impatto (0-1)", color="Fase", text="Obiettivo",
            hover_data=list(("Descrizione", "Indice Impatto (0-1)")),
            color_discrete_map={"Notte (5 pt)": "#42a5f5", "Gruppo (5 pt)": "#ab47bc", "Giorno (8 pt)": "#ffa726"},
            title="4. Mappa di Bilanciamento (Notte + Gruppo + Giorno) con Curva Iso-Impatto"
        )
        fig_scatter.update_traces(textposition="top center", textfont=dict(size=10))
        x_curve = [x for x in range(12, 75)]
        y_curve = [1550.0 / x for x in x_curve]
        fig_scatter.add_trace(go.Scatter(
            x=x_curve, y=y_curve, mode="lines",
            line=dict(color="rgba(255, 255, 255, 0.35)", dash="dash", width=2),
            name="Curva Iso-Impatto Ideale (I = 0.155)"
        ))
        fig_scatter.update_layout(height=620, xaxis_range=list((0, 75)), yaxis_range=list((0, 100)))
        st.plotly_chart(fig_scatter, use_container_width=True)

        st.subheader("📋 Tabella Dettagliata & Esportazione CSV")
        st.dataframe(df_obj, use_container_width=True, hide_index=True)

        summary_lines = [
            "=== RIEPILOGO GENERALE SIMULAZIONE ===",
            f"Partite Simulate,{nr}",
            f"Punteggio Minimo Vincitore,{res['min_winner_pts']}",
            f"Durata Media (turni),{res['tot_turns'] / nr:.2f}",
            f"Alberi Piantati per Partita,{res['tot_trees'] / nr:.2f}",
            f"Aggressioni Alpha per Partita,{res['tot_attacks'] / nr:.2f}",
            f"Ribaltamenti da Maggioranze (%),{res['maj_comebacks'] / nr * 100:.1f}%",
            "",
            "=== WIN-RATE PER STRATEGIA ===",
            "Strategia,Vittorie,Win-Rate (%)"
        ]
        for st_name, w_cnt in res["wins"].items():
            summary_lines.append(f"{st_name},{w_cnt},{w_cnt / nr * 100:.1f}%")
        summary_lines.append("")
        summary_lines.append("=== PESI UTILIZZATI NELLA SIMULAZIONE ===")
        summary_lines.append("Strategia,w_explore,w_breed,w_trees,w_aggression,w_goals,w_defense")
        for st_k, w_v in st.session_state.active_weights.items():
            summary_lines.append(f"{st_k},{w_v.w_explore},{w_v.w_breed},{w_v.w_trees},{w_v.w_aggression},{w_v.w_goals},{w_v.w_defense}")
        summary_lines.append("")
        summary_lines.append("=== DETTAGLIO OBIETTIVI ===")

        full_csv = ("\n".join(summary_lines) + "\n" + df_obj.to_csv(index=False)).encode('utf-8')
        st.download_button("⬇️ Scarica Report Completo (CSV)", data=full_csv,
                           file_name="gorilla_full_simulation_report.csv", mime="text/csv")
