# 🦍 Hexagonal Multi-Agent Strategy Lab (91-Hex Monte Carlo Engine)

An **Agent-Based Modeling (ABM) and Monte Carlo simulation laboratory** built in Python to analyze, stress-test, and mathematically balance an asymmetric hexagonal board game (`R = 5`, 91 tiles, up to 6 players).

---

## 🎯 Project Overview & Physics of the System
This project models a complex multi-agent environment on an axial hexagonal grid `(q, r)` featuring:
* **Perishable Resource Economy (*Use-it-or-Lose-it*):** Food generated each turn expires at the end of the turn, acting as passive defense if unspent—eliminating infinite resource hoarding.
* **Non-Linear Combat Mechanics:** Attacking a territory guarded by $B$ edge-mounted Beta males and $F$ co-occupying Females requires triangular food expenditure:
  $$\text{Cost} = \frac{B(B+1)}{2} + \frac{F(F+1)}{2} + \text{Defense Cards}$$
* **Dynamic Graph & Fog of War:** Explored tiles form a connected subgraph governing Beta movement (via BFS), while Alpha units act both as explorers and mobile siege/interdiction zones.
* **Global Phase Transition (`NIGHT` $\rightarrow$ `DAY`):** Completing the first Night objective triggers a global state shift, unlocking Day objectives, speed bonuses, and end-of-round majority scoring.

---

## 📊 Key Findings (3,000 Simulated 6-Player Matches)
* **Skill vs. Chance Validation:** Goal-directed Utility AI agents (`goal_rusher`: **25.9%**, `ecobuilder`: **17.6%**, `breeder`: **17.6%**, `aggressor`: **16.3%**, `scout_explorer`: **12.0%**) consistently outperform the baseline `random_bot` (**10.6%**).
* **End-Game Tension:** **15.3%** of matches are overturned in the final scoring phase via territory/population majorities (`+3 pt` each).
* **Iso-Impact Objective Calibration:** Night (12 cards) and Day (6 cards) objective decks were iteratively balanced around an equal joint probability impact curve ($I = P(\text{Completed}) \times P(\text{Win} \mid \text{Completed}) \approx 0.12\text{--}0.19$).

---

## 🛠️ Tech Stack & Architecture
* **`simulation.py`:** Core hexagonal grid geometry, BFS connected components, edge-based defense, and 6 distinct Utility AI strategies.
* **`objectives_data.py`:** Centralized, localization-ready (`IT`/`EN`) deck definitions for the 18 unique objectives.
* **`app.py`:** Interactive **Streamlit + Plotly** web application featuring a turn-by-turn live hexagonal board viewer, action log, and Monte Carlo analytics dashboard with CSV export.

### Quickstart
```bash
pip install -r requirements.txt
streamlit run app.py
```

---

## 🤝 Credits & Attribution
* **Original Board Game Concept & Game Design:** Co-created by **Alberto Carella** and **Giacomo Gerosa**.
* **Mathematical Modeling, Agent-Based Simulation & Software Development:** **Alberto Carella**.
