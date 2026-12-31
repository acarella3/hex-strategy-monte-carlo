OBJECTIVES_INFO = {
    # 12 OBIETTIVI NOTTE (5 pt)
    'N_CLUST_2P_1M': {"phase": "NIGHT", "it": "Cluster: 2 Paludi + 1 Montagna adiacenti", "en": "Cluster: 2 Swamps + 1 Mountain adjacent"},
    'N_CLUST_2F_1P': {"phase": "NIGHT", "it": "Cluster: 2 Foreste + 1 Palude adiacenti", "en": "Cluster: 2 Forests + 1 Swamp adjacent"},
    'N_CLUST_2M_1F': {"phase": "NIGHT", "it": "Cluster: 2 Montagne + 1 Foresta adiacenti", "en": "Cluster: 2 Mountains + 1 Forest adjacent"},
    'N_CLUST_1F_1P_1M': {"phase": "NIGHT", "it": "Cluster: 1 Foresta + 1 Palude + 1 Montagna", "en": "Cluster: 1 Forest + 1 Swamp + 1 Mountain"},
    'N_COL_3_PALUDI': {"phase": "NIGHT", "it": "Paludi: controlla 2 Paludi + almeno 3 territori", "en": "Swamps: control 2 Swamps + at least 3 tiles"},
    'N_COL_3_MONTAGNE': {"phase": "NIGHT", "it": "Montagne: controlla 2 Montagne + almeno 3 territori", "en": "Mountains: control 2 Mountains + at least 3 tiles"},
    'N_COL_3_FORESTE': {"phase": "NIGHT", "it": "Foreste: controlla 2 Foreste + almeno 3 territori", "en": "Forests: control 2 Forests + at least 3 tiles"},
    'N_COL_ALBERO': {"phase": "NIGHT", "it": "Sviluppo: costruisci almeno 1 Albero in Foresta", "en": "Growth: build at least 1 Tree in a Forest"},
    'N_POS_AVAMPOSTO': {"phase": "NIGHT", "it": "Avamposto: 2 territori entro raggio 3 + 5 rivelati", "en": "Outpost: 2 tiles within radius 3 + 5 revealed"},
    'N_POS_FRONTIERA': {"phase": "NIGHT", "it": "Frontiera: 2 tuoi territori a distanza >= 5", "en": "Frontier: 2 owned tiles at distance >= 5"},
    'N_DIF_BLINDATO': {"phase": "NIGHT", "it": "Difesa: almeno 3 territori protetti da >= 4 Beta", "en": "Defense: at least 3 tiles guarded by >= 4 Betas"},
    'N_POP_BRANCO': {"phase": "NIGHT", "it": "Branco: almeno 5 territori e >= 10 femmine", "en": "Pack: at least 5 tiles and >= 10 females"},

    # 6 OBIETTIVI GIORNO (8 pt)
    'D_CUORE': {"phase": "DAY", "it": "Cuore: (0,0) + 1 adiacente, oppure 4 esagoni a raggio <= 2", "en": "Heart: (0,0) + 1 adjacent, or 4 tiles within radius <= 2"},
    'D_RISERVA_TIPO': {"phase": "DAY", "it": "Riserva: riempi al massimo 4 territori qualsiasi", "en": "Reserve: fill 4 territories to max capacity"},
    'D_RISERVA_CLUST': {"phase": "DAY", "it": "Grande Cluster: 4 adiacenti tutti pieni", "en": "Great Cluster: 4 adjacent tiles all full"},
    'D_ECOSISTEMA': {"phase": "DAY", "it": "Ecosistema: 1 Albero + 2 Montagne + 2 Paludi", "en": "Ecosystem: 1 Tree + 2 Mountains + 2 Swamps"},
    'D_EGEMONIA': {"phase": "DAY", "it": "Egemonia: controlla almeno 12 territori totali", "en": "Hegemony: control at least 12 total tiles"},
    'D_POPOLAZIONE': {"phase": "DAY", "it": "Popolazione: almeno 17 femmine su >= 9 territori", "en": "Population: at least 17 females across >= 9 tiles"},
}

NIGHT_DECK = [k for k, v in OBJECTIVES_INFO.items() if v["phase"] == "NIGHT"]
DAY_DECK = [k for k, v in OBJECTIVES_INFO.items() if v["phase"] == "DAY"]

STRATEGIES_INFO = {
    'goal_rusher': {
        "it": "Ottimizza il percorso verso gli obiettivi Notte/Giorno e sposta femmine solo per chiuderli.",
        "en": "Optimizes pathing toward Night/Day objectives, moving females only to complete goals."
    },
    'ecobuilder': {
        "it": "Concentra femmine nelle Foreste per arrivare a 4 e piantare Alberi (+3 cibo/turno).",
        "en": "Concentrates females in Forests to reach 4 and build Trees (+3 food/turn)."
    },
    'breeder': {
        "it": "Spende il 100% del cibo per generare quante più femmine possibili ogni turno.",
        "en": "Spends 100% of available food to spawn as many females as possible every turn."
    },
    'scout_explorer': {
        "it": "Fa correre l'Alpha fino a 3 caselle nell'ignoto per scoprire Foreste e territori Gruppo.",
        "en": "Rushes the Alpha up to 3 tiles into fog of war to uncover Forests and Group tiles."
    },
    'aggressor': {
        "it": "Costruisce una base di 3 femmine e poi caccia gli avversari attaccando dall'interno.",
        "en": "Builds a 3-female economic base, then hunts rivals with Alpha interior assaults."
    },
    'custom_bot': {
        "it": "Strategia personalizzata configurata tramite gli slider nella barra laterale.",
        "en": "Custom strategy configured via the sidebar weight sliders."
    },
    'random_bot': {
        "it": "Esegue azioni legali casuali (controllo scientifico per misurare strategia vs caso).",
        "en": "Executes random legal moves (scientific baseline to measure skill vs. chance)."
    }
}