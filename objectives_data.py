OBJECTIVES_INFO = {
    # 12 OBIETTIVI NOTTE (5 pt)
    'N_CLUST_2P_1M': {"phase": "NIGHT", "it": "Cluster: 2 Paludi + 1 Montagna adiacenti", "en": "Cluster: 2 Swamps + 1 Mountain adjacent"},
    'N_CLUST_2F_1P': {"phase": "NIGHT", "it": "Cluster: 2 Foreste + 1 Palude adiacenti", "en": "Cluster: 2 Forests + 1 Swamp adjacent"},
    'N_CLUST_2M_1F': {"phase": "NIGHT", "it": "Cluster: 2 Montagne + 1 Foresta adiacenti", "en": "Cluster: 2 Mountains + 1 Forest adjacent"},
    'N_CLUST_1F_1P_1M': {"phase": "NIGHT", "it": "Cluster: 1 Foresta + 1 Palude + 1 Montagna", "en": "Cluster: 1 Forest + 1 Swamp + 1 Mountain"},
    'N_COL_3_PALUDI': {"phase": "NIGHT", "it": "Collezione: controlla almeno 3 Paludi", "en": "Collection: control at least 3 Swamps"},
    'N_COL_3_MONTAGNE': {"phase": "NIGHT", "it": "Collezione: controlla almeno 3 Montagne", "en": "Collection: control at least 3 Mountains"},
    'N_COL_3_FORESTE': {"phase": "NIGHT", "it": "Collezione: controlla almeno 3 Foreste", "en": "Collection: control at least 3 Forests"},
    'N_COL_ALBERO': {"phase": "NIGHT", "it": "Sviluppo: 1 Foresta con Albero + 3 territori", "en": "Growth: 1 Forest with Tree + 3 tiles"},
    'N_POS_AVAMPOSTO': {"phase": "NIGHT", "it": "Avamposto: 2 territori entro raggio 3 + 5 rivelati", "en": "Outpost: 2 tiles within radius 3 + 5 revealed"},
    'N_POS_FRONTIERA': {"phase": "NIGHT", "it": "Frontiera: 2 tuoi territori a distanza >= 5", "en": "Frontier: 2 owned tiles at distance >= 5"},
    'N_DIF_BLINDATO': {"phase": "NIGHT", "it": "Difesa: almeno 2 territori protetti da >= 2 Beta", "en": "Defense: at least 2 tiles guarded by >= 2 Betas"},
    'N_POP_BRANCO': {"phase": "NIGHT", "it": "Branco: almeno 4 territori e >= 9 femmine", "en": "Pack: at least 4 tiles and >= 9 females"},

    # 6 OBIETTIVI GIORNO (8 pt)
    'D_CUORE': {"phase": "DAY", "it": "Cuore: controlla (0,0) o 2 esagoni a raggio <= 2", "en": "Heart: control (0,0) or 2 tiles within radius <= 2"},
    'D_RISERVA_TIPO': {"phase": "DAY", "it": "Riserva: riempi 1 Foresta + 1 Palude + 1 Montagna", "en": "Reserve: fill 1 Forest + 1 Swamp + 1 Mountain"},
    'D_RISERVA_CLUST': {"phase": "DAY", "it": "Grande Cluster: 5 adiacenti con almeno 4 pieni", "en": "Great Cluster: 5 adjacent tiles with >= 4 full"},
    'D_ECOSISTEMA': {"phase": "DAY", "it": "Ecosistema: 1 Albero + 1 Montagna(2F) + 1 Palude(2F)", "en": "Ecosystem: 1 Tree + 1 Mountain(2F) + 1 Swamp(2F)"},
    'D_EGEMONIA': {"phase": "DAY", "it": "Egemonia: controlla almeno 11 territori totali", "en": "Hegemony: control at least 11 total tiles"},
    'D_POPOLAZIONE': {"phase": "DAY", "it": "Popolazione: almeno 19 femmine su >= 10 territori", "en": "Population: at least 19 females across >= 10 tiles"},
}

NIGHT_DECK = [k for k, v in OBJECTIVES_INFO.items() if v["phase"] == "NIGHT"]
DAY_DECK = [k for k, v in OBJECTIVES_INFO.items() if v["phase"] == "DAY"]
