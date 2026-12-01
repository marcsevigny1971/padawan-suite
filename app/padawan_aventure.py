# -*- coding: utf-8 -*-
"""Moteur d'aventure de Padawan (v43.1) — Fallout, Polar 1947, Donjon BBS, Galaxie 42, La Légende s'écrit.

Moteur DÉTERMINISTE (graine + compteur dans l'état) : dés, feuille, inventaire, quêtes en chapitres, ennemis,
boss, butin, écussons. Le modèle de langue ne fait que raconter les faits qu'on lui donne.
Bibliothèque standard seulement : le même fichier sert au bureau (padawan39.py) et au Web (padawan.php via web_fidel.py).
"""
import json
import random
import re
import sys
import unicodedata
from typing import Any, Dict, List, Optional, Tuple


GAMES = {}

# ═══════════════════════════ ☢ FALLOUT : TERRES DÉSOLÉES DU QUÉBEC ═══════════════════════════
GAMES["fallout_qc"] = {
    "fam": "fallout", "dice": "d20", "hp": "HP", "money": "CAPS", "xp": True, "hp0": 100,
    "stats": ["F", "P", "E", "C", "I", "A", "L"],
    "stat_name": {"F": "FORCE", "P": "PERCEPTION", "E": "ENDURANCE", "C": "CHARISME", "I": "INTELLIGENCE",
                  "A": "AGILITÉ", "L": "CHANCE"},
    "kind_stat": {"combat": ["F", "A"], "fouille": ["P"], "parler": ["C"], "furtif": ["A"], "tech": ["I"],
                  "move": ["E"], "repos": ["E"], "magie": ["I"], "autre": ["P", "C", "I"]},
    "gauges": {"RAD": [0, 1000], "FAIM": [0, 100], "SOIF": [0, 100]},
    "money_icon": "CAPS", "money_scale": 10,
    "consumables": [
        (r"stimpak", "Stimpak", {"hp": 30}, "💉"),
        (r"rad.?away", "RadAway", {"RAD": -150}, "☢"),
        (r"rad.?x", "Rad-X", {"RAD": -60}, "☢"),
        (r"poutine", "poutine en canne", {"FAIM": -40, "hp": 4}, "🥫"),
        (r"sirop", "sirop d'érable irradié", {"FAIM": -25, "RAD": 15, "hp": 6}, "🍁"),
        (r"conserve|canne de|fèves|beans|pâté chinois", "conserve", {"FAIM": -35}, "🥫"),
        (r"viande|jerky|steak|orignal|écureuil", "viande séchée", {"FAIM": -30, "RAD": 5}, "🍖"),
        (r"nuka", "Nuka-Cola", {"SOIF": -40, "RAD": 5, "hp": 3}, "🥤"),
        (r"eau (?:pure|purifi)", "eau purifiée", {"SOIF": -50}, "💧"),
        (r"\beau\b|gourde", "eau sale", {"SOIF": -40, "RAD": 20}, "💧"),
        (r"bière|molson|labatt|broue", "bière tiède", {"SOIF": -25, "hp": 2}, "🍺"),
    ],
    "shop": ["Stimpak", "RadAway", "Nuka-Cola", "poutine en canne", "eau purifiée", "munitions 10 mm"],
    "prices": {"Stimpak": 40, "RadAway": 35, "Nuka-Cola": 8, "poutine en canne": 10, "eau purifiée": 12,
               "munitions 10 mm": 15},
    "loot": [
        ["Nuka-Cola", "poutine en canne", "munitions 10 mm", "tape gris", "capsule de bière Molson", "$8", "$12",
         "fourchette de l'Expo 67", "eau sale", "boîte de fèves au lard"],
        ["Stimpak", "RadAway", "eau purifiée", "carte du métro de 2077", "$20", "$25", "batterie à fusion",
         "numéro de « Science-Fiction Québec »", "casque de hockey blindé"],
        ["Stimpak", "Stimpak", "$45", "$60", "fusil laser d'Hydro", "Nuka-Cola Quantum", "clé magnétique de l'Enclave",
         "bobble-head Vault-Boy (chance)", "armure de combat rapiécée"],
    ],
    "foes": [
        [("Radcafard géant", 14, 3, (4, 9)), ("Rat-taupe du Plateau", 16, 3, (5, 10)),
         ("Pillard en patins", 22, 4, (6, 12)), ("Chien sauvage à deux têtes", 18, 4, (5, 11))],
        [("Goule du Vieux-Port", 28, 5, (7, 14)), ("Pillard du pont Jacques-Cartier", 30, 5, (8, 15)),
         ("Robot Mister Déneigeur détraqué", 34, 6, (8, 16)), ("Orignal de la Bombe", 40, 6, (10, 18))],
        [("Super Mutant de la Côte-Nord", 50, 7, (12, 22)), ("Soldat de l'Enclave d'Hydro", 46, 8, (12, 20)),
         ("Griffemort des Laurentides", 60, 8, (14, 25)), ("Sentinelle Vault-Tec", 55, 8, (13, 22))],
    ],
    "places": ["Abri 111", "Mont-Royal", "Montréal en ruines", "Stade olympique", "métro", "Vieux-Port",
               "pont Jacques-Cartier", "Sherbrooke", "Laurentides", "Cité du Barrage", "Baie-James", "Québec",
               "Château Frontenac", "Côte-Nord"],
    "zone_key": "", "loc_key": "LIEU",
    "chapters": [
        {"t": "Sortir de l'Abri 111", "goal": "trouver une sortie et survivre à ta première journée sous le soleil",
         "places": ["Mont-Royal", "Montréal en ruines", "Abri 111"], "need": 3,
         "boss": ("Super-Radcafard de la croix du Mont-Royal", 30, 4, (6, 12))},
        {"t": "Le marché du Stade", "goal": "gagner la confiance des marchands du Stade olympique",
         "places": ["Stade olympique"], "need": 4, "boss": ("Big Boss Ti-Rouge, chef des Pillards", 42, 6, (9, 16))},
        {"t": "Le métro des goules", "goal": "traverser le métro inondé jusqu'à Berri-UQAM",
         "places": ["métro", "Vieux-Port"], "need": 4, "boss": ("la Goule-Reine de Berri-UQAM", 55, 7, (10, 18))},
        {"t": "Le courant de la Baie-James", "goal": "rallumer la turbine de la Cité du Barrage",
         "places": ["Cité du Barrage", "Baie-James"], "need": 4, "boss": ("le Robot-Contremaître d'Hydro", 65, 8, (11, 20))},
        {"t": "Le siège du Château Frontenac", "goal": "arrêter l'Enclave d'Hydro-Québec avant le Grand Délestage",
         "places": ["Québec", "Château Frontenac"], "need": 5, "boss": ("le Commandeur Delisle de l'Enclave", 90, 9, (14, 26))},
    ],
    "badges": [
        ("first_kill", "🎯 Premier sang", "ton premier ennemi au tapis"),
        ("kills10", "💀 Terreur des Terres désolées", "10 ennemis vaincus"),
        ("finds8", "🧺 Fouineux de Vault-Tec", "8 fouilles réussies"),
        ("talk6", "🗣 Langue de Ti-Guy Lumière", "6 discussions réussies"),
        ("crit", "🍀 Coup de chance atomique", "un 20 naturel"),
        ("fumble", "🤦 Maladresse pré-guerre", "un 1 naturel (ça arrive aux meilleurs)"),
        ("survivor", "🩸 Sur la corde raide", "gagner un combat à 25 % de vie ou moins"),
        ("rich", "💰 Capitaliste des Ruines", "200 CAPS en poche"),
        ("traveler", "🥾 Coureur des Terres", "6 voyages"),
        ("rad", "☢ Lumineux la nuit", "plus de 300 RAD (et toujours debout)"),
        ("ch1", "🚪 Enfin dehors", "chapitre 1 terminé"), ("ch2", "🏟 Ami du Stade", "chapitre 2 terminé"),
        ("ch3", "🚇 Survivant du métro", "chapitre 3 terminé"), ("ch4", "⚡ Que la lumière soit", "chapitre 4 terminé"),
        ("win", "🏆 Héros du Québec désolé", "la quête principale accomplie"),
    ],
    "events": [
        ("Radio Abri grésille : Ti-Guy Lumière annonce « 40 % de chances de pluie radioactive, sortez vos tuques en plomb ».", {}),
        ("Une pub pré-guerre clignote encore : « Poutine-O-Matic : la seule poutine qui survit à l'apocalypse ! »", {}),
        ("Tu marches dans une flaque qui brille un peu trop.", {"RAD": 25}),
        ("Un vieux distributeur Nuka-Cola crache une bouteille quand tu lui donnes un coup de pied.", {"item": "Nuka-Cola"}),
        ("Un marchand des Coureurs des bois te troque une poutine contre un sourire.", {"item": "poutine en canne"}),
        ("Tu trouves une boîte aux lettres de Postes Canada intacte depuis 210 ans… avec des capsules dedans.", {"money": 9}),
        ("Une tempête de poussière radioactive t'oblige à te mettre à l'abri.", {"RAD": 15, "FAIM": 5}),
        ("Un Mister Déneigeur te salue poliment : « Bonne fin de semaine ! » puis repart tasser la neige de 2077.", {}),
    ],
    "help": "Fouille, parle, faufile-toi, voyage ; mange et bois avant que FAIM et SOIF montent trop.",
}

# ═══════════════════════════ 🗡 LE DONJON DU 2400 BAUDS ═══════════════════════════
GAMES["donjon_bbs"] = {
    "fam": "donjon", "dice": "d20", "hp": "PV", "money": "OR", "xp": True, "hp0": 20,
    "stats": ["FOR", "INT", "DEX"],
    "stat_name": {"FOR": "FORCE", "INT": "INTELLIGENCE", "DEX": "DEXTÉRITÉ"},
    "kind_stat": {"combat": ["FOR"], "fouille": ["INT", "DEX"], "parler": ["INT"], "furtif": ["DEX"], "tech": ["INT"],
                  "move": ["DEX"], "repos": ["FOR"], "magie": ["INT"], "autre": ["DEX", "INT"]},
    "gauges": {"MANA": [10, 10]},
    "money_icon": "OR", "money_scale": 2,
    "consumables": [
        (r"potion (?:de )?(?:mana|magie|bleue)|éther", "potion de mana", {"MANA": 6}, "🔵"),
        (r"potion", "potion de soin", {"hp": 9}, "🧪"),
        (r"pizza|pogo|chips|ration|pain|sandwich", "pointe de pizza froide", {"hp": 4}, "🍕"),
        (r"jolt|café|coke|liqueur", "canette de Jolt Cola", {"hp": 2, "MANA": 2}, "🥤"),
    ],
    "shop": ["potion de soin", "potion de mana", "pointe de pizza froide", "disquette de sauvegarde"],
    "prices": {"potion de soin": 12, "potion de mana": 10, "pointe de pizza froide": 3, "disquette de sauvegarde": 20},
    "loot": [
        ["potion de soin", "$3", "$5", "disquette 5¼ étiquetée « NE PAS OUVRIR »", "pointe de pizza froide",
         "clé USB… en bois", "canette de Jolt Cola", "manuel de DOS 3.3", "souris à boule"],
        ["potion de soin", "potion de mana", "$8", "$12", "anneau du Turbo (+1 vitesse d'horloge)",
         "parchemin AUTOEXEC.BAT", "dague .COM", "cotte de mailles en câbles RS-232"],
        ["potion de soin", "potion de soin", "$20", "$30", "épée +3 du Mode Protégé", "amulette du Coprocesseur 387",
         "grimoire de QBASIC interdit", "bouclier Sound Blaster (crépite)"],
    ],
    "foes": [
        [("Rat de câble coaxial", 6, 2, (1, 3)), ("Gobelin du spam", 7, 2, (1, 4)), ("Virus Ping-Pong", 6, 3, (1, 3)),
         ("Slime de toner", 8, 2, (2, 4))],
        [("Squelette d'IRQ", 11, 4, (2, 5)), ("Orc du port parallèle", 13, 4, (2, 6)), ("Fantôme de fichier .TMP", 10, 5, (2, 5)),
         ("Kobold modérateur", 12, 4, (2, 5))],
        [("Troll de forum", 18, 6, (3, 7)), ("Minotaure du labyrinthe FAT", 20, 6, (3, 8)),
         ("Nécromancien du Undelete", 16, 7, (3, 7)), ("Dragon ASCII", 24, 7, (4, 9))],
    ],
    "places": ["Entrée du donjon", "couloir", "salle", "crypte", "taverne", "escalier", "arsenal", "bibliothèque",
               "salle du trône", "labyrinthe", "cellier", "puits"],
    "zone_key": "ÉTAGE", "loc_key": "SALLE",
    "chapters": [
        {"t": "Niveau 1 — Le Hall des Disquettes", "goal": "trouver l'escalier du niveau 2 (et la clé du SysOp)",
         "places": ["Hall", "Entrée"], "need": 3, "boss": ("le Rat-Souris à fil, roi des égouts du BBS", 12, 3, (1, 4))},
        {"t": "Niveau 2 — Les Catacombes du CONFIG.SYS", "goal": "libérer la mémoire conventionnelle hantée",
         "places": ["catacombe", "crypte"], "need": 4, "boss": ("le Squelette IRQ 7, gardien des interruptions", 16, 4, (2, 5))},
        {"t": "Niveau 3 — La Taverne du Hayes", "goal": "obtenir le mot de passe de l'aubergiste Modem-Bob",
         "places": ["taverne", "cellier"], "need": 4, "boss": ("le Troll du port COM2", 22, 5, (2, 6))},
        {"t": "Niveau 4 — La Crypte du Shareware", "goal": "briser la malédiction du 30e jour d'essai",
         "places": ["crypte", "bibliothèque"], "need": 4, "boss": ("la Liche du 30e jour", 26, 6, (3, 7))},
        {"t": "Niveau 5 — Le Cœur du Serveur", "goal": "vaincre le SysOp Noir avant qu'il tape FORMAT C:",
         "places": ["salle du trône", "serveur"], "need": 5, "boss": ("le SysOp Noir, maître du FORMAT C:", 36, 7, (3, 8))},
    ],
    "badges": [
        ("first_kill", "🗡 Premier frag", "ton premier monstre au tapis"),
        ("kills10", "☠ Exterminateur de bogues", "10 monstres vaincus"),
        ("finds8", "💾 Collectionneur de disquettes", "8 fouilles réussies"),
        ("talk6", "💬 Roi du chat IRC", "6 discussions réussies"),
        ("crit", "⚡ Coup critique en 16 couleurs", "un 20 naturel"),
        ("fumble", "📼 Erreur de parité", "un 1 naturel"),
        ("survivor", "❤ Sauvé par le Ctrl+S", "gagner un combat à 25 % de PV ou moins"),
        ("rich", "🪙 Riche à 2400 bauds", "60 pièces d'or"),
        ("level3", "📈 Niveau 3 atteint", "tu montes en grade"),
        ("mage", "🔮 Compilateur de sorts", "5 sorts lancés"),
        ("ch1", "🪜 Niveau 1 nettoyé", "chapitre 1"), ("ch2", "⚙ CONFIG.SYS libéré", "chapitre 2"),
        ("ch3", "🍺 Ami de Modem-Bob", "chapitre 3"), ("ch4", "📜 Licence enregistrée", "chapitre 4"),
        ("win", "🏆 SysOp d'honneur", "le SysOp Noir est vaincu"),
    ],
    "events": [
        ("Le modem siffle : « iiiiiih-krrrr » — quelqu'un a décroché le téléphone dans la cuisine ! L'écran se remplit de caractères bizarres.", {}),
        ("Un message défile en haut de l'écran : « SYSOP : y a de la pizza au niveau 3, faites vite ».", {}),
        ("Tu trouves 1 Ko de XP sous une dalle.", {"xp": 10}),
        ("Une disquette traîne par terre, étiquetée « JEUX ».", {"item": "disquette 5¼ étiquetée « JEUX »"}),
        ("Un écran de veille de grille-pain volant traverse le couloir. Hypnotisant.", {}),
        ("Le plafond s'effrite : PILE OU FACE ? Tu reçois un bout de Turbo Pascal sur la tête.", {"hp": -1}),
        ("Un coffre te demande « Êtes-vous sûr ? (O/N) ». Tu réponds O. Il crache des pièces.", {"money": 4}),
    ],
    "help": "Explore, fouille les coffres, lance des sorts (MANA), descends les 5 niveaux ; chaque niveau a son boss.",
}

# ═══════════════════════════ 🚀 GALAXIE 42 ═══════════════════════════
GAMES["galaxie_42"] = {
    "fam": "galaxie", "dice": "d20", "hp": "COQUE", "money": "CRÉDITS", "xp": False, "hp0": 100,
    "stats": ["PILOTAGE", "BRICOLAGE", "NÉGOCIATION"],
    "stat_name": {"PILOTAGE": "PILOTAGE", "BRICOLAGE": "BRICOLAGE", "NÉGOCIATION": "NÉGOCIATION"},
    "kind_stat": {"combat": ["PILOTAGE"], "fouille": ["BRICOLAGE"], "parler": ["NÉGOCIATION"], "furtif": ["PILOTAGE"],
                  "tech": ["BRICOLAGE"], "move": ["PILOTAGE"], "repos": ["BRICOLAGE"], "magie": ["BRICOLAGE"],
                  "autre": ["NÉGOCIATION", "BRICOLAGE"]},
    "gauges": {"CARBURANT": [100, 100], "OXYGÈNE": [100, 100], "ÉNERGIE": [100, 100]},
    "money_icon": "crédits", "money_scale": 25,
    "consumables": [
        (r"kit de réparation|kit", "kit de réparation", {"hp": 25}, "🔧"),
        (r"cellule|batterie|pile", "cellule d'énergie", {"ÉNERGIE": 35}, "🔋"),
        (r"bonbonne|oxygène|o2", "bonbonne d'oxygène", {"OXYGÈNE": 40}, "🫧"),
        (r"bidon|carburant|deutérium", "bidon de deutérium", {"CARBURANT": 30}, "⛽"),
        (r"café|sirop|beigne|tim", "café d'Europe", {"ÉNERGIE": 5, "hp": 0}, "☕"),
    ],
    "shop": ["kit de réparation", "cellule d'énergie", "bonbonne d'oxygène", "bidon de deutérium"],
    "prices": {"kit de réparation": 60, "cellule d'énergie": 45, "bonbonne d'oxygène": 40, "bidon de deutérium": 50},
    "loot": [
        ["kit de réparation", "$30", "$50", "boulon de Falcon 9 souvenir", "cellule d'énergie", "beigne lyophilisé",
         "carte postale de Cérès", "échantillon de régolithe"],
        ["kit de réparation", "bonbonne d'oxygène", "$80", "$120", "puce de navigation pirate", "cristal de glace d'Europe",
         "formulaire 42-B (vierge)", "bidon de deutérium"],
        ["kit de réparation", "$200", "$260", "moteur ionique d'occasion", "boussole à improbabilité",
         "carte holographique de la Nébuleuse", "cellule d'énergie"],
    ],
    "foes": [
        [("Drone publicitaire agressif", 20, 3, (5, 10)), ("Astéroïde mal luné", 18, 3, (6, 12)),
         ("Pirate du Rond-Point en scooter spatial", 24, 4, (6, 12))],
        [("Corsaire des anneaux de Saturne", 34, 5, (8, 15)), ("Contrôleur fiscal galactique armé", 30, 6, (7, 14)),
         ("Essaim de micro-météorites", 28, 5, (8, 14))],
        [("Croiseur bureaucrate de classe Formulaire", 50, 7, (10, 20)), ("Calmar spatial d'Encelade", 55, 7, (11, 20)),
         ("Robot-huissier de la Nébuleuse", 46, 8, (10, 18))],
    ],
    "places": ["Montréal orbital", "Lune", "Mars", "Cérès", "Ceinture d'astéroïdes", "Jupiter", "Europe", "Io", "Saturne",
               "Titan", "Encelade", "Uranus", "Neptune", "Pluton", "Proxima", "TRAPPIST-1", "Tau Ceti", "Kepler-452",
               "Nébuleuse de la Facture", "starbase", "Lagrange"],
    "jumps": {"Montréal orbital": 0, "Lune": 8, "Lagrange": 6, "starbase": 6, "Mars": 14, "Cérès": 18,
              "Ceinture d'astéroïdes": 18, "Jupiter": 22, "Europe": 22, "Io": 22, "Saturne": 26, "Titan": 26,
              "Encelade": 26, "Uranus": 30, "Neptune": 32, "Pluton": 34, "Proxima": 40, "TRAPPIST-1": 44,
              "Tau Ceti": 42, "Kepler-452": 48, "Nébuleuse de la Facture": 50},
    "systems": {"Lune": ("Soleil", "Lune"), "Mars": ("Soleil", "Mars"), "Cérès": ("Soleil", "Cérès"),
                "Ceinture d'astéroïdes": ("Soleil", "Cérès"), "Jupiter": ("Soleil", "Jupiter"), "Europe": ("Soleil", "Europe"),
                "Io": ("Soleil", "Io"), "Saturne": ("Soleil", "Saturne"), "Titan": ("Soleil", "Titan"),
                "Encelade": ("Soleil", "Encelade"), "Uranus": ("Soleil", "Uranus"), "Neptune": ("Soleil", "Neptune"),
                "Pluton": ("Soleil", "Pluton"), "Proxima": ("Proxima du Centaure", "Proxima b"),
                "TRAPPIST-1": ("TRAPPIST-1", "TRAPPIST-1 e"), "Tau Ceti": ("Tau Ceti", "relais d'exploration"),
                "Kepler-452": ("Kepler-452", "Kepler-452 b"), "Nébuleuse de la Facture": ("Nébuleuse de la Facture", "monde inventé"),
                "Montréal orbital": ("Soleil", "Terre"), "Lagrange": ("Soleil", "Terre"), "starbase": ("Soleil", "Terre")},
    "zone_key": "SYSTÈME", "loc_key": "LIEU",
    "chapters": [
        {"t": "Le formulaire 42-B", "goal": "faire tamponner le formulaire 42-B à la starbase du Rond-Point de Lagrange",
         "places": ["Lagrange", "starbase", "Montréal orbital"], "need": 3,
         "boss": ("le Guichetier Automatique en grève", 26, 4, (5, 10))},
        {"t": "Le café d'Europe", "goal": "retrouver le barista extraterrestre qui connaîtrait l'indice de la Question",
         "places": ["Europe", "Jupiter", "Io"], "need": 4, "boss": ("Krrrlak, le dealer de café décaféiné", 32, 5, (7, 13))},
        {"t": "Les anneaux du doute", "goal": "décoder l'écho mystérieux entre les anneaux de Saturne",
         "places": ["Saturne", "Titan", "Encelade"], "need": 4, "boss": ("le Calmar-Archiviste d'Encelade", 42, 6, (8, 15))},
        {"t": "Le relais de Tau Ceti", "goal": "réparer le relais d'exploration et capter la Fréquence 42",
         "places": ["Tau Ceti", "Proxima", "TRAPPIST-1"], "need": 4, "boss": ("la Sonde-Mère paranoïaque", 50, 7, (9, 17))},
        {"t": "La Nébuleuse de la Facture", "goal": "poser enfin la Question au Grand Percepteur",
         "places": ["Nébuleuse de la Facture", "Kepler-452"], "need": 5,
         "boss": ("le Grand Percepteur de la Facture Universelle", 75, 8, (11, 22))},
    ],
    "badges": [
        ("first_kill", "🎯 Premier ennemi désarmé", "ta première victoire spatiale"),
        ("kills10", "🚀 As du cosmos", "10 victoires"),
        ("finds8", "🔭 Glaneur d'étoiles", "8 fouilles réussies"),
        ("talk6", "🤝 Diplomate interstellaire", "6 négociations réussies"),
        ("crit", "✨ Improbabilité favorable", "un 20 naturel"),
        ("fumble", "📄 Garantie expirée", "un 1 naturel (DÉPRIMÈTRE l'avait prédit)"),
        ("survivor", "🩹 Tenu au tape gris", "gagner un combat avec la coque à 25 % ou moins"),
        ("rich", "💳 Crédit illimité (presque)", "1000 crédits"),
        ("traveler", "🌌 Sauteur fou", "8 sauts"),
        ("towel", "🧣 Serviette toujours à portée", "survivre 20 tours"),
        ("ch1", "📋 Tamponné !", "chapitre 1"), ("ch2", "☕ Double-double cosmique", "chapitre 2"),
        ("ch3", "🪐 Les anneaux ont parlé", "chapitre 3"), ("ch4", "📡 Fréquence 42 captée", "chapitre 4"),
        ("win", "🏆 La Question est posée", "la quête de la Question accomplie"),
    ],
    "events": [
        ("DÉPRIMÈTRE soupire : « Selon mes calculs, ce voyage a 4 % de chances d'être agréable. Je vous le dis pour vous préparer. »", {}),
        ("Un panneau-réclame flotte dans le vide : « Vacances sur Mars : le seul endroit où votre bronzage est rouge ET radioactif ! »", {}),
        ("Une micro-météorite fait « tink » sur la coque.", {"hp": -4}),
        ("Tu captes une capsule de ravitaillement oubliée : quelqu'un a laissé un kit de réparation dedans.", {"item": "kit de réparation"}),
        ("Un marchand ambulant extraterrestre te vend des crédits… contre des crédits. Tu y gagnes, étrangement.", {"money": 30}),
        ("Le recycleur d'air tousse. DÉPRIMÈTRE : « Respirez moins, c'est un conseil d'amie. »", {"OXYGÈNE": -6}),
        ("Fait du jour : la lumière du Soleil met environ 8 minutes à atteindre la Terre. DÉPRIMÈTRE trouve ça lent.", {}),
    ],
    "help": "Saute de planète en planète (le saut coûte du CARBURANT), négocie, répare (kits), garde un œil sur l'OXYGÈNE.",
}

# ═══════════════════════════ 📜 LA LÉGENDE S'ÉCRIT ═══════════════════════════
GAMES["legende_ecrit"] = {
    "fam": "legende", "dice": "2d6", "hp": "ENDURANCE", "money": "OR", "xp": False, "hp0": 20,
    "stats": ["HABILETÉ", "CHANCE", "MAGIE"],
    "stat_name": {"HABILETÉ": "HABILETÉ", "CHANCE": "CHANCE", "MAGIE": "MAGIE"},
    "kind_stat": {"combat": ["HABILETÉ"], "fouille": ["HABILETÉ"], "parler": ["HABILETÉ"], "furtif": ["HABILETÉ"],
                  "tech": ["HABILETÉ"], "move": ["HABILETÉ"], "repos": ["HABILETÉ"], "magie": ["MAGIE"],
                  "autre": ["HABILETÉ"]},
    "gauges": {"PROVISIONS": [5, None], "POTIONS": [1, None]},
    "money_icon": "pièces d'or", "money_scale": 3,
    "consumables": [
        (r"potion", "potion", {"hp": 8, "POTIONS": -1}, "🧪"),
        (r"provision|mange|repas|ration|pain|fromage|sirop", "provisions", {"hp": 4, "PROVISIONS": -1}, "🍞"),
    ],
    "shop": ["potion", "provisions", "corde elfique", "lanterne"],
    "prices": {"potion": 10, "provisions": 2, "corde elfique": 6, "lanterne": 5},
    "loot": [
        ["$3", "$5", "provisions", "corde", "dague rouillée", "fiole d'eau bénite", "carte griffonnée", "chandelle de suif"],
        ["potion", "$8", "$10", "anneau de cuivre gravé", "plume de griffon", "pierre de lune", "cape elfique"],
        ["potion", "$15", "$20", "lame runique", "écaille de dragon", "bouclier d'Avalonne", "parchemin d'Aube"],
    ],
    "foes": [
        [("Loup des brumes", 6, 5, (2, 2)), ("Brigand des grands chemins", 7, 6, (2, 2)), ("Gobelin chapardeur", 5, 5, (2, 2)),
         ("Feu follet farceur", 5, 7, (2, 2))],
        [("Troll des ponts", 10, 7, (2, 3)), ("Draugr du nord", 9, 7, (2, 3)), ("Loup-garou de la Beauce", 10, 8, (2, 3)),
         ("Harpie de Thalassie", 8, 7, (2, 3))],
        [("Minotaure", 12, 8, (3, 3)), ("Géant de givre", 13, 8, (3, 3)), ("Gorgone", 11, 8, (3, 3)),
         ("Chevalier noir d'Avalonne", 12, 8, (3, 3))],
    ],
    "places": ["Val-Clairon", "Sylvanie", "Monts de Grondefer", "Ombreterre", "Désert d'Ambre", "Archipel des Brumes",
               "Thalassie", "Avalonne", "Terres de Givre", "Pays-d'en-Haut", "auberge", "taverne", "château", "forêt",
               "Scriptorium"],
    "zone_key": "ROYAUME", "loc_key": "LIEU",
    "chapters": [
        {"t": "La piste du voleur", "goal": "trouver qui a vu passer le voleur de la Plume d'Aube",
         "places": ["auberge", "taverne", "Val-Clairon", "Archipel des Brumes", "Avalonne", "Pays-d'en-Haut"], "need": 3,
         "boss": ("Corbeau-Gris, l'espion masqué", 8, 6, (2, 2))},
        {"t": "La forêt qui murmure", "goal": "obtenir l'aide des elfes de Sylvanie",
         "places": ["Sylvanie", "forêt"], "need": 4, "boss": ("l'Ent pourri du Bois-Noir", 11, 7, (2, 3))},
        {"t": "Les forges de Grondefer", "goal": "faire forger la Clé d'Encre chez les nains",
         "places": ["Monts de Grondefer", "forge"], "need": 4, "boss": ("Braise-de-Fer, le dragon des forges", 14, 7, (3, 3))},
        {"t": "La descente en Ombreterre", "goal": "suivre l'encre noire jusqu'au royaume souterrain",
         "places": ["Ombreterre"], "need": 4, "boss": ("la Reine-Araignée d'Ombreterre", 13, 8, (3, 3))},
        {"t": "Le Scriptorium noir", "goal": "reprendre la Plume d'Aube à la liche Encre-Morte",
         "places": ["Scriptorium", "tour"], "need": 5, "boss": ("Encre-Morte, la liche qui efface les légendes", 16, 9, (3, 4))},
    ],
    "badges": [
        ("first_kill", "⚔ Première victoire", "ton premier adversaire vaincu"),
        ("kills10", "🐉 Pourfendeur de légendes", "10 adversaires vaincus"),
        ("finds8", "🗝 Fureteur des ruines", "8 fouilles réussies"),
        ("talk6", "🎻 Parole d'or", "6 discussions réussies"),
        ("crit", "🌟 Double un !", "un 2 aux dés (prodige)"),
        ("fumble", "🎲 Double six maudit", "un 12 aux dés (catastrophe)"),
        ("survivor", "❤ D'un cheveu", "gagner un combat avec 4 d'ENDURANCE ou moins"),
        ("rich", "👑 Bourse de seigneur", "60 pièces d'or"),
        ("traveler", "🧭 Grand voyageur", "6 voyages"),
        ("mage", "✨ Lettré des runes", "5 sorts lancés"),
        ("ch1", "🪶 Sur la piste", "chapitre 1"), ("ch2", "🌳 Ami des elfes", "chapitre 2"),
        ("ch3", "🔨 La Clé d'Encre", "chapitre 3"), ("ch4", "🕸 Revenu d'Ombreterre", "chapitre 4"),
        ("win", "🏆 La Plume d'Aube retrouvée", "ta légende est écrite"),
    ],
    "events": [
        ("Un ménestrel chante déjà ta légende… avec quelques exagérations flatteuses.", {}),
        ("La Chasse-galerie passe au-dessus de toi dans le ciel, canot plein de bûcherons hilares.", {}),
        ("Un lutin te vole une provision et laisse une pièce d'or en échange. Honnête, pour un lutin.", {"PROVISIONS": -1, "money": 2}),
        ("Tu trouves une source claire : tu bois et tu te sens mieux.", {"hp": 2}),
        ("Un feu follet t'égare une heure dans les marais.", {"hp": -1}),
        ("Une fée t'offre une potion « presque pas expirée ».", {"POTIONS": 1}),
    ],
    "help": "Tests aux dés (2d6 ≤ HABILETÉ), combats en assauts, « Tenter ta chance » quand ça tourne mal, sorts (MAGIE).",
}

# ═══════════════════════════ 🕵 MONTRÉAL 1947 — LA NUIT DU RED LIGHT ═══════════════════════════
GAMES["polar_1947"] = {
    "fam": "polar", "dice": "2d6", "hp": "SANTÉ", "money": "PIASTRES", "xp": False, "hp0": 10,
    "stats": ["FLAIR", "BAGOU", "MUSCLE", "SANG-FROID"],
    "stat_name": {"FLAIR": "FLAIR", "BAGOU": "BAGOU", "MUSCLE": "MUSCLE", "SANG-FROID": "SANG-FROID"},
    "kind_stat": {"combat": ["MUSCLE"], "fouille": ["FLAIR"], "parler": ["BAGOU"], "furtif": ["SANG-FROID"],
                  "tech": ["FLAIR"], "move": ["SANG-FROID"], "repos": ["SANG-FROID"], "magie": ["FLAIR"],
                  "autre": ["FLAIR", "BAGOU"]},
    "gauges": {"NERFS": [10, 10], "CIGARETTES": [10, None]},
    "money_icon": "piastres", "money_scale": 1,
    "consumables": [
        (r"cigarette|clope|fume|sweet caporal|player", "cigarette", {"NERFS": 2, "CIGARETTES": -1}, "🚬"),
        (r"flasque|gin|whisky|caribou|rye|verre", "gorgée de flasque", {"NERFS": 3, "hp": -0}, "🥃"),
        (r"café|smoked meat|sandwich|repas|manger|patate", "smoked meat chez Ben's", {"hp": 2, "NERFS": 1}, "🥪"),
    ],
    "shop": ["paquet de Sweet Caporal", "smoked meat chez Ben's", "billet de tramway"],
    "prices": {"paquet de Sweet Caporal": 1, "smoked meat chez Ben's": 1, "billet de tramway": 1},
    "loot": [["$1", "$2", "allumettes du Rockhead's", "billet de tramway", "carte d'affaires tachée"],
             ["$3", "$4", "photo compromettante", "clé de chambre d'hôtel", "jeton de barbotte"],
             ["$6", "$8", "lettre anonyme", "carnet de comptes", "négatif photo"]],
    "foes": [[("Fier-à-bras du Red Light", 4, 2, (1, 2)), ("Pickpocket de la gare Windsor", 3, 1, (1, 1))],
             [("Gorille de la pègre", 6, 3, (1, 2)), ("Policier acheté", 5, 3, (1, 2))],
             [("Tueur à gages de Chicago", 7, 4, (2, 3)), ("Les deux frères Bélanger", 8, 3, (1, 3))]],
    "places": ["La Main", "Red Light", "Petite-Bourgogne", "Chinatown", "Vieux-Port", "Griffintown", "Gare Windsor",
               "Rue Saint-Jacques", "Westmount", "Poste n° 4", "Plateau", "bureau"],
    "zone_key": "QUARTIER", "loc_key": "LIEU",
    "chapters": [
        {"t": "Le premier indice", "goal": "examiner la scène du crime", "places": [], "need": 99},
        {"t": "Les papiers", "goal": "trouver la preuve écrite", "places": [], "need": 99},
        {"t": "Le mensonge", "goal": "faire craquer un alibi", "places": [], "need": 99},
        {"t": "L'accusation", "goal": "accuser le coupable, preuves en main", "places": [], "need": 99},
    ],
    "badges": [
        ("clue1", "🔎 Premier indice", "le premier indice trouvé"),
        ("clue3", "🗂 Dossier en béton", "les 3 indices trouvés"),
        ("weapon", "🔪 L'arme du crime", "l'arme retrouvée"),
        ("talk6", "🎙 Bagou du Red Light", "6 interrogatoires réussis"),
        ("crit", "🎷 Coup de génie", "un 12 aux dés"),
        ("fumble", "🍌 Pelure de banane", "un 2 aux dés"),
        ("first_kill", "🥊 K.-O. au premier round", "ta première bagarre gagnée"),
        ("smoker", "🚬 Paquet vide", "10 cigarettes fumées"),
        ("traveler", "🚋 Abonné du tramway", "6 déplacements"),
        ("cool", "🧊 Nerfs d'acier", "finir l'affaire avec 6 NERFS ou plus"),
        ("win", "⚖ Affaire classée", "le bon coupable, preuves à l'appui"),
    ],
    "events": [
        ("À la radio de la taverne, Duplessis promet encore « l'ordre » ; le tavernier éteint en grommelant.", {}),
        ("Un tramway grince sur Sainte-Catherine et t'éclabousse de slush grise.", {"NERFS": -1}),
        ("Un vendeur de journaux crie : « Extra ! Extra ! La police n'a rien vu ! »", {}),
        ("Tu trouves une piastre gelée dans la neige.", {"money": 1}),
        ("Une chanteuse du Rockhead's te fait un clin d'œil. Tes nerfs se calment un brin.", {"NERFS": 1}),
    ],
    "help": "Fouille et interroge dans le bon quartier : la PISTE te dit où chercher. Trois indices, puis « J'accuse … ».",
}

# ─── lexique : infinitifs français (d'après le dictionnaire Grammalecte/LibreOffice fr, MPL 2.0) ───
_INF_Z = (
    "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"
    "qhW7QGi8IbrCRJI39sJi95ehJxWhnokOo3JyIllUgPv9Y+yIW39FOqC67J62fdt/vSXtfJi0piaujeqc9TChuIEN2CJo/ZnogLUA"
    "kOCVaEdse77lbjjstN0jRUeBtN2FtM63lrTEl9Z8Wvde6tjhlv39zPRn4Z/pQhGfI7xf36ht2oZLQlGDzPCbLRiaNk4vtKJ3Uee0"
    "TWcB3cjj/0HuzMb/jn1qG94oHpTst1L282fkbsrJwRAav4Edey+HB44s03q/AeynHCz8CWJfB8jI9LFw/+KwypEPzjkqCKoqnorh"
    "ZYrbhAy+Qi7iqDFlVIQEWoQykOtMwHxOHzFSnaeYTQG0+hC4VAINloAMKSSsndo0sh4BTsKQojhYeFQOzBLD7eOgOEFw2G2OBMfG"
    "MGm8mOKdK30nbxeBfoCIJcDJ76edtI3yhIqfbIHrL5wBYciZ9F5VoF2g5Y8skHyoyiHPjhxiU+vIzTFK9cp5ltu4KNQlw8JlJgdX"
    "VP7IChirmg/fiwpQM8wKsxOONFBPffcKDJMCgfupMdiy5C8L1pRg6pGQMhAw8rHdCtda57BuiXMZCvYqjCy3ymS2DmM7GXhWJXY1"
    "TTDqVoa1hgvmKJRSgqu4xwyGogsyrafkHHpoeiIUjBsh7y2wbnoTlgzsVQbDEzBgdWJKaB1oQetYrdft67AVZV8doZ+cL3sA9BLE"
    "kRsQ44N6CxHcWvbANqk/eOuTumZ/LCSQUhaXAt+ls1nkTW21acsNnICd5syurReEHLKk1dUvmmUz+K0OSMM4jv56CKAAHlM234db"
    "LMY86fhgVT0mbHUDoSP3VaXBte/3ncXnRYX/KMfI7KXAJeChuni40KR8XPzhXdTf4l0zoKokZjzsiXzMzMHFPD40+D6yNz2+N97E"
    "M2wrjmVoiVU/gW/ObCDArPqHNIsByyZXreoC1yWdqzquMTygAa6ZmHxgpU1dTOR41IisKLstdsOqKFpRN1A0KD+LKCVKDr9AaUfb"
    "EePJoehuNSK4RwLEVCmrDjgL4J4TYAI2xrS1GjAB9CwBmxD6QoobA6pcGutOdnUdcRU1qSHSkGu+BxQAFZQGSQ2yjGYo5xqgYUpH"
    "zJSsJTqaOCHMbUo3bJodwbZfoEtu7LZ9vpLNAkOcrmUBAOhks/jkrAQBnh4Zcqp10aLq1L1wGUgOmlXnWD0Hgj+nX6SIDGJAo4Uk"
    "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"
    "wVylCw=="
)
_ERW_Z = (  # autres mots en -er/-ir/-re (noms, adjectifs) : jamais « corrigés »
    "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"
    "tf3/ATwQiMY="
)


# ════════════════════════════════════ MOTEUR ════════════════════════════════════

VERSION = 1
ENGINE_GAMES = tuple(GAMES)
DONJON_CLASSES = [("guerrier", {"FOR": 8, "INT": 3, "DEX": 5}), ("mage", {"FOR": 3, "INT": 9, "DEX": 4}),
                  ("voleur", {"FOR": 4, "INT": 5, "DEX": 9})]
PANEL = {"fallout_qc": "▓▓ PIP-BOY 3000 ▓▓", "donjon_bbs": "▓▓ FICHE DU HÉROS ▓▓", "galaxie_42": "▓▓ ORDINATEUR DE BORD ▓▓",
         "legende_ecrit": "▓▓ FEUILLE D'AVENTURE ▓▓", "polar_1947": "▓▓ CARNET DU DÉTECTIVE ▓▓"}
WEAPONS = {"fallout_qc": [(r"laser|plasma", 6), (r"fusil|carabine|shotgun|calibre", 4), (r"pistolet|revolver|10 ?mm", 2),
                          (r"cle a molette|batte|machette|couteau|hache|baton de hockey", 1)],
           "donjon_bbs": [(r"epee \+3|mode protege", 4), (r"epee|hache|masse", 2), (r"dague|baton|couteau", 1)],
           "galaxie_42": [(r"canon|laser|torpille", 4), (r"cle a molette quantique", 1)],
           "legende_ecrit": [(r"lame runique", 1)], "polar_1947": [(r"revolver|pistolet|colt|38", 1)]}
ARMOR = {"fallout_qc": [(r"armure de combat", 3), (r"casque de hockey", 1)],
         "donjon_bbs": [(r"cotte|bouclier|armure", 1)], "galaxie_42": [], "legende_ecrit": [(r"bouclier d.avalonne", 1)],
         "polar_1947": []}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower().replace("’", "'"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _int(s: Any, d: int = 0) -> int:
    m = re.search(r"-?\d+", str(s or ""))
    return int(m.group(0)) if m else d


def P(av_or_gid) -> Dict[str, Any]:
    gid = av_or_gid if isinstance(av_or_gid, str) else av_or_gid["gid"]
    return GAMES[gid]


def _rng(av: Dict[str, Any]) -> random.Random:
    av["k"] = int(av.get("k", 0)) + 1
    return random.Random(f"{av.get('seed', 1)}:{av['k']}")


# ─────────────────────────────── statut : lecture ───────────────────────────────
def parse_status(status: str) -> Tuple[str, List[List[List[str]]]]:
    title, lines = "", []
    for raw in (status or "").replace("\r", "").split("\n"):
        ln = raw.strip().strip("`").strip()
        if not ln:
            continue
        if "▓▓" in ln:
            title = title or ln
            continue
        parts = []
        for part in re.split(r"\s+\|\s+", ln):
            m = re.match(r"^\s*\**\s*([A-ZÀ-ÜÉÈ][A-ZÀ-ÜÉÈa-zà-ü0-9 ’'\-]{0,24}?)\s*\**\s*:\s*(.*)$", part)
            if m:
                parts.append([m.group(1).strip().upper(), m.group(2).strip()])
        if parts:
            lines.append(parts)
    return title, lines


def status_dict(status: str) -> Dict[str, str]:
    return {k: v for ln in parse_status(status)[1] for k, v in ln}


def _split_inv(v: str) -> List[List[Any]]:
    out, depth, cur = [], 0, ""
    for ch in v or "":
        if ch == "(":
            depth += 1
            continue
        if ch == ")":
            depth = max(0, depth - 1)
            continue
        if depth:
            continue
        if ch in ",;":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    items = []
    for x in out:
        x = re.sub(r"\s+", " ", x).strip(" .-")
        if not x or fold(x) in ("rien", "aucun", "aucune", "vide", "n/a", "?"):
            continue
        q = 1
        m = re.match(r"^(\d{1,3})\s*(?:x\s*)?(.+)$", x)
        if m and not re.match(r"^\d+\s*(mm|cm|kg|g|%)\b", x):
            q, x = max(1, int(m.group(1))), m.group(2).strip()
            if q > 1:
                w = x.split(" ", 1)
                if len(w[0]) > 3 and w[0][-1] in "sx" and not w[0].endswith(("ss", "us")):
                    w[0] = w[0][:-1]
                x = " ".join(w)
        x = x[:60]
        for it in items:
            if fold(it[0]) == fold(x):
                it[1] += q
                break
        else:
            items.append([x, q])
    return items[:24]


def _plural(name: str) -> str:
    w = name.split(" ", 1)
    if w[0][-1:] in "sxz":
        return name
    w[0] += "x" if w[0].endswith(("au", "eu")) else "s"
    return " ".join(w)


def inv_text(av) -> str:
    return ", ".join(f"{q} {_plural(n)}" if q > 1 else n for n, q in av["inv"]) or "rien"


def inv_find(av, rx: str) -> int:
    for i, (n, _q) in enumerate(av["inv"]):
        if re.search(rx, fold(n)):
            return i
    return -1


def inv_add(av, name: str, q: int = 1) -> None:
    for it in av["inv"]:
        if fold(it[0]) == fold(name):
            it[1] += q
            return
    av["inv"].append([name, q])
    av["inv"] = av["inv"][-24:]


def inv_take(av, i: int, q: int = 1) -> str:
    n = av["inv"][i][0]
    av["inv"][i][1] -= q
    if av["inv"][i][1] <= 0:
        av["inv"].pop(i)
    return n


# ─────────────────────────────── création / migration ───────────────────────────────
def new_sheet(gid: str, status: str = "", hero: str = "", seed: Optional[int] = None, turn: int = 0,
              special: str = "", case: Optional[Dict[str, Any]] = None, culprit: str = "") -> Dict[str, Any]:
    p = GAMES[gid]
    title, lines = parse_status(status)
    d = {k: v for ln in lines for k, v in ln}
    av: Dict[str, Any] = {"v": VERSION, "gid": gid, "seed": seed if seed is not None else random.randint(1, 10 ** 9), "k": 0,
                          "n": 0, "layout": lines, "title": PANEL.get(gid, title or "▓▓ ▓▓"),
                          "hero": (hero or d.get("NOM", "") or "Héros").strip()[:40]}
    hv = d.get(p["hp"], "")
    m = re.search(r"(-?\d+)\s*/\s*(\d+)", hv)
    if m:
        av["hp"], av["hpmax"] = int(m.group(1)), int(m.group(2))
    else:
        av["hp"] = _int(hv, p["hp0"]) or p["hp0"]
        av["hpmax"] = max(p["hp0"], av["hp"])
    av["hp"] = max(1, min(av["hp"], av["hpmax"]))
    av["money"] = max(0, _int(d.get(p["money"], "0")))
    av["g"] = {}
    for k, (v0, mx) in p["gauges"].items():
        gv = d.get(k, "")
        mm = re.search(r"(-?\d+)\s*/\s*(\d+)", gv)
        if mm:
            av["g"][k] = [int(mm.group(1)), int(mm.group(2))]
        else:
            av["g"][k] = [_int(gv, v0) if gv else v0, mx]
    if gid == "legende_ecrit":
        for k in ("CHANCE", "MAGIE"):
            mm = re.search(r"(-?\d+)\s*/\s*(\d+)", d.get(k, ""))
            av["g"][k] = [int(mm.group(1)), int(mm.group(2))] if mm else [_int(d.get(k), 8 if k == "CHANCE" else 3)] * 2
    st: Dict[str, int] = {}
    src = special or d.get("SPECIAL", "") or d.get("COMPÉTENCES", "") or d.get("STATS", "")
    if gid == "fallout_qc":
        for k, v in re.findall(r"\b([FPECIAL])\s*:?\s*(\d+)", src):
            st[k] = int(v)
        for k in p["stats"]:
            st.setdefault(k, 5)
    elif gid == "donjon_bbs":
        for k, v in re.findall(r"\b(FOR|INT|DEX)\w*\s*:?\s*(\d+)", src.upper()):
            st[k] = int(v)
        if len(st) < 3:
            cl = fold(d.get("CLASSE", "") + " " + special)
            for key, s in DONJON_CLASSES:
                if key in cl:
                    st = dict(s)
            for k in p["stats"]:
                st.setdefault(k, 5)
    elif gid == "galaxie_42":
        for k, v in re.findall(r"(PILOTAGE|BRICOLAGE|N[ÉE]GOCIATION)\s*:?\s*(\d+)", src.upper()):
            st["NÉGOCIATION" if k.startswith("N") else k] = int(v)
        for k in p["stats"]:
            st.setdefault(k, 6)
    elif gid == "legende_ecrit":
        st["HABILETÉ"] = _int(d.get("HABILETÉ"), 8) or 8
    elif gid == "polar_1947":
        for k in p["stats"]:
            st[k] = max(1, min(5, _int(d.get(k), 2) or 2))
    av["st"] = st
    av["inv"] = _split_inv(d.get("INVENTAIRE", ""))
    av["lieu"] = (d.get(p["loc_key"], "") or "").strip()[:60]
    av["zone"] = (d.get(p["zone_key"], "") or "").strip()[:40] if p["zone_key"] else ""
    av["planete"] = d.get("PLANÈTE", "")
    av["lvl"] = max(1, _int(d.get("NIV", "1"), 1)) if p["xp"] else 1
    av["xp"] = _int(d.get("XP", "0")) if p["xp"] else 0
    av["foe"] = None
    av["badges"] = []
    av["cnt"] = {}
    av["cd"] = {}
    av["flags"] = {}
    av["ch"], av["prog"], av["boss_up"] = 0, 0, False
    av["won"] = False
    av["log"] = []
    if gid == "donjon_bbs":
        av["zone"] = str(max(1, _int(d.get("ÉTAGE", "1"), 1)))
    if gid == "polar_1947":
        av["case"] = case or {}
        av["culprit"] = culprit or ""
        av["clues"] = []
        av["zone"] = av["zone"] or "La Main"
    if turn and gid != "polar_1947":  # 🔁 ancienne partie : on reprend au chapitre qui colle au lieu actuel
        ch = min(len(p["chapters"]) - 2, turn // 10)
        lf = fold(av["lieu"] + " " + av["zone"])
        for i, c in enumerate(p["chapters"][:-1]):
            if any(fold(x) in lf for x in c["places"] if len(x) > 3):
                ch = max(ch, i)
        av["ch"] = ch
        if gid == "donjon_bbs":
            av["zone"] = str(ch + 1)
        av["n"] = turn
        av["flags"]["migrated"] = turn
    return av


# ─────────────────────────────── statut : écriture ───────────────────────────────
def quest_text(av) -> str:
    p = P(av)
    if av.get("won"):
        return "✅ Quête accomplie — épilogue libre"
    c = p["chapters"][av["ch"]]
    return f"Ch.{av['ch'] + 1}/{len(p['chapters'])} {c['t']} — {c['goal']}"


def polar_piste(av) -> str:
    c = av.get("case") or {}
    if av.get("won") or av["flags"].get("accused"):
        return "affaire close"
    if not c:
        return "fouiller et interroger"
    cl = av.get("clues", [])
    if "tell" not in cl:
        return f"examiner la scène : {c.get('scene_place', '?')} ({c.get('scene_q', '?')})"
    cul = _culprit(av) or {}
    if "doc" not in cl:
        return f"chercher des papiers compromettants ({cul.get('doc_q', '?')})"
    if "brk" not in cl:
        return f"faire craquer un alibi : interroger les témoins ({cul.get('brk_q', '?')})"
    if "weapon" not in cl:
        return f"trouver l'arme ({c.get('weapon_q', '?')}) — ou accuser"
    return "tu as tes preuves : « J'accuse … »"


def values(av) -> Dict[str, str]:
    p = P(av)
    v = {"NOM": av["hero"], p["hp"]: f"{av['hp']}/{av['hpmax']}", p["money"]: str(av["money"]), "INVENTAIRE": inv_text(av)}
    for k, (cur, mx) in av["g"].items():
        v[k] = f"{cur}/{mx}" if mx and k != "RAD" else str(cur)
    if p["loc_key"]:
        v[p["loc_key"]] = av["lieu"] or "?"
    if p["zone_key"] and av.get("zone"):
        v[p["zone_key"]] = av["zone"] + ("/5" if av["gid"] == "donjon_bbs" else "")
    if av["gid"] == "galaxie_42" and av.get("planete"):
        v["PLANÈTE"] = av["planete"]
    if p["xp"]:
        v["NIV"] = str(av["lvl"])
        v["XP"] = f"{av['xp']}/{xp_need(av)}"
    if av["gid"] == "legende_ecrit":
        h = av["st"]["HABILETÉ"]
        v["HABILETÉ"] = f"{h}/{h}"
    if av["gid"] == "polar_1947":
        for k in p["stats"]:
            v[k] = str(av["st"][k])
        v["PISTE"] = polar_piste(av)
        v["INDICES"] = f"{len([c for c in av['clues'] if c != 'weapon'])}/3" + (" + l'arme" if "weapon" in av["clues"] else "")
    else:
        v["QUÊTE"] = quest_text(av)
        if not av.get("won"):
            c = p["chapters"][av["ch"]]
            v["ÉTAPE"] = "⚠ BOSS" if av.get("boss_up") else f"{av['prog']}/{c['need']}"
    v["ÉCUSSONS"] = f"{len(av['badges'])}/{len(p['badges'])}"
    if av.get("foe"):
        f = av["foe"]
        v["ADVERSAIRE"] = f"{f['name']} ({max(0, f['hp'])}/{f['hpmax']})"
    if av["gid"] == "donjon_bbs":
        v["STATS"] = " · ".join(f"{k} {av['st'][k]}" for k in p["stats"])
    if av["gid"] == "galaxie_42":
        v["COMPÉTENCES"] = " · ".join(f"{k} {av['st'][k]}" for k in p["stats"])
    return v


_ADD = {  # clé ajoutée → (ancre, même ligne ?)
    "XP": ("NIV", True), "ÉTAGE": ("SALLE", True), "QUÊTE": (None, False), "ÉTAPE": ("QUÊTE", False), "ÉCUSSONS": ("ÉTAPE", True),
    "INDICES": ("PISTE", True), "ADVERSAIRE": (None, False), "STATS": ("NOM", False), "COMPÉTENCES": ("NOM", False),
}


def status_text(av) -> str:
    p = P(av)
    v = values(av)
    lines = [[list(x) for x in ln] for ln in (av.get("layout") or [])]
    if not lines:
        lines = [[["NOM", ""]], [[p["hp"], ""], [p["money"], ""]], [[p["loc_key"], ""]], [["INVENTAIRE", ""]]]
    present = {k for ln in lines for k, _ in ln}
    for k in [x for x in v if x not in present and x in _ADD]:
        anchor, same = _ADD[k]
        if k == "ÉCUSSONS" and "ÉTAPE" not in v:
            anchor = "INDICES" if "INDICES" in present else ("PISTE" if "PISTE" in present else "QUÊTE")
        if k == "ADVERSAIRE":
            anchor = p["hp"]
        if k == "QUÊTE":
            anchor = p["loc_key"]
        idx = next((i for i, ln in enumerate(lines) for kk, _ in ln if kk == anchor), None)
        if idx is None:
            idx = max(0, len(lines) - 2)
            same = False
        if same:
            lines[idx].append([k, ""])
        else:
            lines.insert(idx + 1, [[k, ""]])
        present.add(k)
    inv_line = [ln for ln in lines if ln and ln[0][0] == "INVENTAIRE"]  # inventaire toujours en dernier
    lines = [ln for ln in lines if not (ln and ln[0][0] == "INVENTAIRE")] + inv_line
    out = [av.get("title") or PANEL.get(av["gid"], "▓▓ ▓▓")]
    for ln in lines:
        parts = []
        for k, old in ln:
            if k == "ADVERSAIRE" and not av.get("foe"):
                continue
            parts.append(f"{k}: {v.get(k, old)}")
        if parts:
            out.append(" | ".join(parts))
    return "\n".join(out)


# ─────────────────────────────── classement de l'action ───────────────────────────────
RX = {
    "journal": r"^\W*(📜|🗺)|^\s*(voir|ouvrir|consulter|afficher|montre)\w*\s+(le |la |mes |ma |mon )?(journal|carte|fiche|ecussons|badges|quete)",
    "accuse": r"\b(j.?accuse|accuser|j.?arrete|je denonce|denoncer)\b",
    "flee": r"\b(fuir|fuis|fuite|enfui|m.?enfuir|t.?enfuir|battre en retraite|retraite|decamp|sauve.toi|me sauver|prendre mes jambes|deguerpi)\w*",
    "buy": r"\b(achet|achat|acquerir|payer pour)\w*",
    "use": r"\b(utilis|boi[st]?\b|boire|bu\b|mange|aval|injecte|applique|consomm|fume|allume une|savour|gobe|sirot|prendre (un|une|le|la|ma|mon)|prends (un|une|le|la|ma|mon)|bois|grille une)\w*",
    "magie": r"\b(sort\b|sorts|sortilege|incant|magie|invoqu|enchant|trait de feu|lumiere|bouclier magique|charme|benediction|chant apaisant|compile|abracadabra|grimoire|rune)\w*",
    "combat": r"\b(attaqu|frapp|combat|cogn|tir(e|er|es)\b|tirer|abat|tue\b|tuer|assomm|charge[rz]?\b|riposte|fonce[rz]? sur|affront|bagarr|coup de poing|degain|ecrase|tranch|tabass|sabre|mitraill|eperonn|bombard|torpill|pourfend|poignard|egorg|transperc|defonce|plaque)\w*",
    "furtif": r"\b(discret|discretement|faufil|cache|furtiv|espionn|crochet|subtilis|infiltr|glisse|fil(e|er) (le|la|les)|guett|en douce|sans bruit|vol(e|er)\b|derob|planque|dans l.ombre|filature|contourn|esquiv)\w*",
    "tech": r"\b(repar|bricol|pirat|hack|terminal|ordinateur|console|desamorc|soud|calibr|analys|scann|decod|programm|reprogramm|modem|deverrouill|serrure|circuit|moteur|reacteur)\w*",
    "parler": r"\b(parl|discut|demand|interrog|negoci|convain|persuad|charm|menac|soudoy|marchand|question|salu|racont|bluff|flatt|promet|propos|appel|ecout|confront|accost|rassur|accept|refus|dialog|jase|jaser|cuisin|interpell|presente)\w*",
    "fouille": r"\b(fouill|cherch|examin|inspect|explor|observ|regard|ramass|pill|recuper|enquet|scrut|gratt|creus|ouvr|lis\b|lire|etudi|verifi|sond|trouv|releve|photograph|renifl|palp)\w*",
    "move": r"\b(va\b|vais|aller|allons|rends?\b|rendre|march|retourn|entr|sor(s|t|tir)\b|quitt|descend|monte|voyag|cap sur|saut|direction|avanc|rejoin|continu|travers|partir|pars\b|grimp|nag|ram(e|er)\b|pilot|decoll|atterr|accost|amarr|suivre|suis le|tramway|taxi|route|chemin|escalier|porte|couloir|jump|vole vers|met le cap)\w*",
    "repos": r"\b(repos|dor[st]?\b|dormir|campe|camp(ement)?\b|bivouac|souffl|attend|medit|prier|prie\b|pause|feu de camp|sieste|soigne|panse)\w*",
    "chance": r"\b(tenter ma chance|tente ta chance|tenter ta chance|tenter sa chance|chance)\b",
}
_ICONS = "💉🥫🥤🍁🧪🍞🔧🔋🫧⛽🚬🥃🔵🍕☢💧🍖🍺🥪☕"


def place_in(av, text: str) -> str:
    t = fold(text)
    best = ""
    for pl in P(av)["places"]:
        f = fold(pl)
        if len(f) >= 3 and re.search(r"(?<![a-z])" + re.escape(f) + r"(?![a-z])", t) and len(pl) > len(best):
            best = pl
    if av["gid"] == "polar_1947" and av.get("case"):  # lieux de l'affaire
        for s in av["case"].get("suspects", []):
            for q in (s.get("q"), s.get("doc_q"), s.get("brk_q")):
                if q and fold(q) in t and len(q) > len(best):
                    best = q
    return best


def classify(av, text: str) -> str:
    t = fold(text)
    t = re.sub(r"^\W*\d+\s*[.)]\s*", "", t)
    if re.search(RX["journal"], text if text.lstrip()[:1] in "📜🗺" else t):
        return "journal"
    if av["gid"] == "polar_1947" and re.search(RX["accuse"], t):
        return "accuse"
    if av.get("foe") and re.search(RX["flee"], t):
        return "flee"
    if av["gid"] == "legende_ecrit" and av.get("foe") and re.search(RX["chance"], t):
        return "chance"
    if re.search(RX["buy"], t):
        return "buy"
    if re.search(r"^\W*(vend|revend)", t) or re.search(r"\b(vendre|je vends|revendre)\b", t):
        return "sell"
    if consumable_in(av, t) and (re.search(RX["use"], t) or text.lstrip()[:1] in _ICONS):
        return "use"
    if av["gid"] in ("donjon_bbs", "legende_ecrit") and re.search(RX["magie"], t):
        return "magie"
    if re.search(RX["combat"], t):
        return "combat"
    pl = place_in(av, text)
    if pl and re.search(RX["move"], t):
        return "move"
    for k in ("furtif", "tech", "parler", "fouille", "repos", "move"):
        if re.search(RX[k], t):
            return k
    return "autre"


def consumable_in(av, t: str):
    """(regex, nom, effets, icône, index inventaire ou -1 pour une jauge) du consommable nommé dans t et disponible."""
    for rx, label, eff, ic in P(av)["consumables"]:
        if not re.search(rx, t):
            continue
        gauge_cost = [k for k, x in eff.items() if x < 0 and k in av["g"] and k in ("POTIONS", "PROVISIONS", "CIGARETTES")]
        if gauge_cost:
            if av["g"][gauge_cost[0]][0] > 0:
                return rx, label, eff, ic, -1
            continue
        i = inv_find(av, rx)
        if i >= 0:
            return rx, av["inv"][i][0], eff, ic, i
    return None


# ─────────────────────────────── dés ───────────────────────────────
def stat_val(av, k: str) -> int:
    if k in av["st"]:
        return int(av["st"][k])
    if k in av["g"]:
        return int(av["g"][k][0])
    return 5


def gear(av, table) -> int:
    best = 0
    for n, _q in av["inv"]:
        f = fold(n)
        for rx, b in table.get(av["gid"], []):
            if re.search(rx, f):
                best = max(best, b)
    return best


def _cnt(av, k: str, n: int = 1) -> int:
    av["cnt"][k] = int(av["cnt"].get(k, 0)) + n
    return av["cnt"][k]


def check(av, kind: str, r: random.Random, mod: int = 0) -> Dict[str, Any]:
    p = P(av)
    keys = p["kind_stat"].get(kind) or p["kind_stat"]["autre"]
    k = max(keys, key=lambda x: stat_val(av, x))
    val = stat_val(av, k)
    name = p["stat_name"].get(k, k)
    ch = av["ch"]
    if p["dice"] == "d20":
        d = r.randint(1, 20)
        bonus = (val - 5) + ((av["lvl"] - 1) // 2 if p["xp"] else 0)
        dc = 10 + min(ch, 4) + mod
        tot = d + bonus
        luck = av["gid"] == "fallout_qc" and stat_val(av, "L") >= 8
        res = "crit" if d == 20 or (d == 19 and luck) else "fumble" if d == 1 else ("ok" if tot >= dc else "fail")
        txt = f"🎲 {name} {val} : d20 {d} {'+' if bonus >= 0 else '−'} {abs(bonus)} = {tot} contre {dc}"
    elif av["gid"] == "legende_ecrit":
        a, b = r.randint(1, 6), r.randint(1, 6)
        s = a + b
        target = val - ch // 2 - mod
        res = "crit" if s == 2 else "fumble" if s == 12 else ("ok" if s <= target else "fail")
        txt = f"🎲 Test de {name} : 2d6 {a}+{b} = {s}, il fallait {target} ou moins"
    else:  # polar : 2d6 + compétence contre 9
        a, b = r.randint(1, 6), r.randint(1, 6)
        s = a + b
        dc = 9 + (1 if len(av.get("clues", [])) >= 2 else 0) + mod
        tot = s + val
        res = "crit" if s == 12 else "fumble" if s == 2 else ("ok" if tot >= dc else "fail")
        txt = f"🎲 {name} {val} : 2d6 {a}+{b} + {val} = {tot} contre {dc}"
    lab = {"crit": "RÉUSSITE CRITIQUE", "ok": "RÉUSSITE", "fail": "ÉCHEC", "fumble": "ÉCHEC GRAVE"}[res]
    if res == "crit":
        _cnt(av, "crits")
    if res == "fumble":
        _cnt(av, "fumbles")
    return {"res": res, "ok": res in ("ok", "crit"), "txt": f"{txt} → {lab}", "stat": name}


# ─────────────────────────────── effets ───────────────────────────────
def gauge(av, k: str, dlt: int) -> int:
    if k not in av["g"]:
        return 0
    cur, mx = av["g"][k]
    hi = mx if mx else 10 ** 6
    new = max(0, min(hi, cur + dlt))
    av["g"][k][0] = new
    return new - cur


def heal(av, n: int) -> int:
    old = av["hp"]
    av["hp"] = max(0, min(av["hpmax"], av["hp"] + n))
    return av["hp"] - old


def money(av, n: int) -> int:
    old = av["money"]
    av["money"] = max(0, av["money"] + n)
    return av["money"] - old


def apply_eff(av, eff: Dict[str, Any], facts: List[str], fx: List[str]) -> None:
    p = P(av)
    for k, x in eff.items():
        if k == "hp" and x:
            d = heal(av, x)
            if d:
                fx.append(f"{'+' if d > 0 else '−'}{abs(d)} {p['hp']}")
        elif k == "money" and x:
            d = money(av, x)
            if d:
                fx.append(f"{'+' if d > 0 else '−'}{abs(d)} {p['money']}")
        elif k == "item":
            inv_add(av, x)
            fx.append(f"+{x}")
        elif k == "xp":
            gain_xp(av, x, facts, fx)
        elif k in av["g"] and x:
            d = gauge(av, k, x)
            if d:
                fx.append(f"{'+' if d > 0 else '−'}{abs(d)} {k}")


def xp_need(av) -> int:
    return (100 if av["gid"] == "fallout_qc" else 50) * av["lvl"]


def gain_xp(av, n: int, facts: List[str], fx: List[str]) -> None:
    if not P(av)["xp"] or n <= 0:
        return
    av["xp"] += n
    fx.append(f"+{n} XP")
    while av["xp"] >= xp_need(av):
        av["xp"] -= xp_need(av)
        av["lvl"] += 1
        if av["gid"] == "fallout_qc":
            av["hpmax"] += 10
        else:
            av["hpmax"] += 5
            if "MANA" in av["g"]:
                av["g"]["MANA"][1] = (av["g"]["MANA"][1] or 10) + 3
                av["g"]["MANA"][0] = av["g"]["MANA"][1]
        av["hp"] = av["hpmax"]
        facts.append(f"⭐ NIVEAU {av['lvl']} ! {P(av)['hp']} max {av['hpmax']}, vie au maximum.")
        fx.append(f"⭐ niveau {av['lvl']}")


def tier(av) -> int:
    return min(2, (av["ch"] + 1) // 2)


def loot(av, r: random.Random, facts: List[str], fx: List[str], n: int = 1, up: int = 0) -> List[str]:
    p = P(av)
    got = []
    for _ in range(n):
        t = min(2, tier(av) + up)
        it = r.choice(p["loot"][t])
        if it.startswith("$"):
            g = money(av, int(it[1:]) + r.randint(0, int(it[1:]) // 2))
            got.append(f"{g} {p['money_icon']}")
            fx.append(f"+{g} {p['money']}")
        elif av["gid"] == "legende_ecrit" and it in ("potion", "provisions"):
            k = "POTIONS" if it == "potion" else "PROVISIONS"
            gauge(av, k, 1)
            got.append("1 " + it)
            fx.append(f"+1 {k}")
        else:
            inv_add(av, it)
            got.append(it)
            fx.append("+" + it)
    if got:
        facts.append("🎒 Tu obtiens : " + ", ".join(got) + ".")
    return got


# ─────────────────────────────── ennemis ───────────────────────────────
def spawn(av, r: random.Random, facts: List[str], why: str = "", boss: bool = False, name: str = "") -> Dict[str, Any]:
    p = P(av)
    if boss:
        n, hp, atk, dmg = p["chapters"][av["ch"]]["boss"]
    else:
        n, hp, atk, dmg = r.choice(p["foes"][tier(av)])
        if name:
            n = name
    f = {"name": n, "hp": hp, "hpmax": hp, "atk": atk, "dmg": list(dmg), "boss": boss}
    av["foe"] = f
    if boss:
        facts.append(f"👹 LE BOSS DU CHAPITRE SURGIT : {n} ({hp} pts de vie). "
                     "Fais-le entrer en scène, menaçant, avec une réplique — ne résous PAS le combat.")
    else:
        facts.append(f"⚠ RENCONTRE{(' (' + why + ')') if why else ''} : {n} ({hp} pts de vie) te barre la route. "
                     "Le combat commence : décris-le, ne le résous pas.")
    return f


def hero_def(av) -> int:
    k = {"fallout_qc": "A", "donjon_bbs": "DEX", "galaxie_42": "PILOTAGE"}.get(av["gid"], "")
    return (stat_val(av, k) - 5 if k else 0) + gear(av, ARMOR)


def foe_attack(av, r: random.Random, facts: List[str], fx: List[str], free: bool = False, sure: bool = False) -> int:
    f = av.get("foe")
    if not f or f["hp"] <= 0:
        return 0
    p = P(av)
    if p["dice"] == "d20":
        d = r.randint(1, 20)
        hit = sure or d == 20 or (d != 1 and d + f["atk"] >= 16 + hero_def(av))
    elif av["gid"] == "polar_1947":
        d = r.randint(1, 6) + r.randint(1, 6)
        hit = sure or d + f["atk"] >= 9 + (stat_val(av, "SANG-FROID") - 3)
    else:
        d = r.randint(1, 6) + r.randint(1, 6)
        hit = sure or d + f["atk"] > 7 + av["st"].get("HABILETÉ", 8)
    if not hit:
        facts.append(f"🛡 {f['name']} t'attaque mais te rate.")
        return 0
    dmg = r.randint(f["dmg"][0], f["dmg"][1])
    if av["gid"] == "fallout_qc":
        dmg = max(1, dmg - gear(av, ARMOR))
    dl = -heal(av, -dmg)
    facts.append(f"💥 {f['name']} {'profite de ton inattention et ' if free else ''}te touche : −{dl} {p['hp']}"
                 f" (il te reste {av['hp']}/{av['hpmax']}).")
    fx.append(f"−{dl} {p['hp']}")
    if av["gid"] == "polar_1947":
        gauge(av, "NERFS", -1)
    return dl


def hero_damage(av, r: random.Random, crit: bool, spell: bool = False) -> int:
    g = av["gid"]
    if g == "fallout_qc":
        d = r.randint(8, 15) + stat_val(av, "F") - 5 + gear(av, WEAPONS) * 2
    elif g == "donjon_bbs":
        d = (r.randint(4, 9) + stat_val(av, "INT") - 5) if spell else (r.randint(2, 6) + (stat_val(av, "FOR") - 5) // 2 + gear(av, WEAPONS))
    elif g == "galaxie_42":
        d = r.randint(8, 16) + (stat_val(av, "PILOTAGE") - 5) * 2 + gear(av, WEAPONS) * 2
    elif g == "polar_1947":
        d = r.randint(1, 2) + (1 if stat_val(av, "MUSCLE") >= 4 else 0) + gear(av, WEAPONS)
    else:
        d = 2 + gear(av, WEAPONS)
    if P(av)["dice"] == "d20":  # meilleur équipement au fil des chapitres et des niveaux
        d += (2 if g != "donjon_bbs" else 1) * (av["ch"] + (av["lvl"] - 1 if P(av)["xp"] else 0))
    d = max(1, d)
    return d * 2 if crit else d


def foe_down(av, r: random.Random, facts: List[str], fx: List[str]) -> None:
    f = av["foe"]
    av["foe"] = None
    _cnt(av, "kills")
    low = av["hp"] <= 4 if av["gid"] in ("legende_ecrit", "polar_1947") else av["hp"] <= max(1, av["hpmax"] // 4)
    if low:
        av["flags"]["survivor"] = 1
    facts.append(f"🏁 VICTOIRE : {f['name']} est hors de combat !")
    gain_xp(av, int(f["hpmax"] * (1.5 if av["gid"] == "fallout_qc" else 2)), facts, fx)
    if f.get("boss"):
        loot(av, r, facts, fx, 2, up=1)
        chapter_done(av, r, facts, fx)
    elif r.random() < 0.65:
        loot(av, r, facts, fx, 1)


def chapter_done(av, r: random.Random, facts: List[str], fx: List[str]) -> None:
    p = P(av)
    c = p["chapters"][av["ch"]]
    av["boss_up"] = False
    bonus = p["money_scale"] * (6 + 3 * av["ch"])
    money(av, bonus)
    fx.append(f"+{bonus} {p['money']}")
    gain_xp(av, 40 + 20 * av["ch"], facts, fx)
    av["flags"][f"ch{av['ch'] + 1}"] = 1
    av["ch"] += 1
    av["prog"] = 0
    if av["ch"] >= len(p["chapters"]):
        av["ch"] = len(p["chapters"]) - 1
        av["won"] = True
        av["flags"]["win"] = 1
        facts.append(f"🏆 QUÊTE ACCOMPLIE : « {c['t']} » était le dernier chapitre ! Raconte une fin héroïque et drôle, "
                     f"puis ouvre un épilogue libre (prime : {bonus} {p['money_icon']}).")
        return
    n = p["chapters"][av["ch"]]
    if av["gid"] == "donjon_bbs":
        av["zone"] = str(av["ch"] + 1)
        av["lieu"] = "Escalier vers le niveau " + str(av["ch"] + 1)
    facts.append(f"📖 CHAPITRE {av['ch']} TERMINÉ : « {c['t']} » (prime : {bonus} {p['money_icon']}). "
                 f"Prochain : chapitre {av['ch'] + 1} « {n['t']} », but : {n['goal']}. Annonce-le avec panache.")


def progress(av, r: random.Random, facts: List[str], n: int = 1) -> None:
    p = P(av)
    if av["gid"] == "polar_1947" or av.get("won") or av.get("boss_up") or n <= 0:
        return
    c = p["chapters"][av["ch"]]
    av["prog"] = min(c["need"], av["prog"] + n)
    if av["prog"] >= c["need"]:
        if c.get("boss"):
            if not av.get("foe"):
                av["boss_up"] = True
                spawn(av, r, facts, boss=True)
        else:
            chapter_done(av, r, facts, [])
    else:
        facts.append(f"🧭 La quête avance : {av['prog']}/{c['need']} — « {c['goal']} ».")


def ko(av, r: random.Random, facts: List[str], fx: List[str]) -> None:
    """Personne ne meurt pour de vrai : on se réveille, un peu plus pauvre."""
    if av["hp"] > 0:
        return
    p = P(av)
    lost = av["money"] // 3
    money(av, -lost)
    _cnt(av, "ko")
    av["hp"] = max(1, av["hpmax"] * 4 // 10)
    boss = (av.get("foe") or {}).get("boss")
    av["foe"] = None
    if boss:
        av["boss_up"] = False
        av["prog"] = max(0, p["chapters"][av["ch"]]["need"] - 1)
    msg = {"fallout_qc": "Tu t'effondres… et te réveilles chez le Doc Gagnon, un vieux médecin des Terres désolées qui t'a recousu au tape gris",
           "donjon_bbs": "GAME OVER… INSÈRE UNE PIÈCE : le SysOp te ressuscite à l'entrée de l'étage (dernier fichier .SAV)",
           "galaxie_42": "Coque à zéro : DÉPRIMÈTRE active l'éjection et une remorqueuse t'amène à la starbase la plus proche, facture comprise",
           "legende_ecrit": "Tu tombes… et une fée de la Plume te ramène à la vie au bord d'un chemin : ta légende n'est pas finie",
           "polar_1947": "Tu te réveilles à l'Hôtel-Dieu, la tête comme une citrouille ; la sœur infirmière te gronde"}[av["gid"]]
    facts.append(f"☠ K.-O. ! {msg}. Tu perds {lost} {p['money_icon']} et tu reviens à {av['hp']}/{av['hpmax']} {p['hp']}.")
    fx.append(f"☠ K.-O. (−{lost} {p['money']})")
    if av["gid"] == "polar_1947":
        gauge(av, "NERFS", -3)


def tick(av, r: random.Random, facts: List[str], fx: List[str], kind: str) -> None:
    g = av["gid"]
    if g == "fallout_qc":
        gauge(av, "FAIM", 2 + (3 if kind == "move" else 0))
        gauge(av, "SOIF", 3 + (3 if kind == "move" else 0))
        for k, msg in (("FAIM", "ton ventre crie famine"), ("SOIF", "ta gorge est du papier sablé")):
            v = av["g"][k][0]
            if v >= 100:
                d = -heal(av, -3)
                facts.append(f"⚠ {k} au maximum : {msg} (−{d} HP). Mange ou bois vite !")
                fx.append(f"−{d} HP ({k.lower()})")
            elif v >= 80 and av["n"] % 2 == 0:
                facts.append(f"⚠ {k} {v}/100 : {msg}.")
        if av["g"]["RAD"][0] >= 800:
            d = -heal(av, -5)
            facts.append(f"☢ Irradiation grave ({av['g']['RAD'][0]} RAD) : −{d} HP. Il te faut du RadAway.")
    elif g == "galaxie_42":
        gauge(av, "OXYGÈNE", -1 - (kind == "move"))
        gauge(av, "ÉNERGIE", -1)
        if av["g"]["OXYGÈNE"][0] <= 0:
            d = -heal(av, -10)
            facts.append(f"⚠ OXYGÈNE à zéro : tu suffoques, DÉPRIMÈTRE perce une réserve d'urgence (−{d} COQUE).")
            av["g"]["OXYGÈNE"][0] = 15
        elif av["g"]["OXYGÈNE"][0] <= 20:
            facts.append(f"⚠ OXYGÈNE {av['g']['OXYGÈNE'][0]}/100 : DÉPRIMÈTRE suggère de respirer « avec modération ».")
    elif g == "donjon_bbs":
        gauge(av, "MANA", 1)


def maybe_event(av, r: random.Random, facts: List[str], fx: List[str], chance: float) -> bool:
    if r.random() >= chance:
        return False
    txt, eff = r.choice(P(av)["events"])
    facts.append("✳ " + txt)
    apply_eff(av, eff, facts, fx)
    return True


# ─────────────────────────────── 🕵 enquête (Polar) ───────────────────────────────
def _culprit(av) -> Optional[Dict[str, Any]]:
    for s in (av.get("case") or {}).get("suspects", []):
        if s.get("name") == av.get("culprit"):
            return s
    return None


def _suspect_in(av, text: str) -> Optional[Dict[str, Any]]:
    t = fold(text)
    for s in (av.get("case") or {}).get("suspects", []):
        for n in (s.get("name", ""), s.get("short", "")):
            if n and fold(n) in t:
                return s
    return None


def polar_clue(av, kind: str, text: str, r: random.Random, facts: List[str], fx: List[str]) -> bool:
    c = av.get("case") or {}
    cul = _culprit(av)
    if not c or not cul:
        return False
    here = fold(av.get("zone", "") + " " + av.get("lieu", "") + " " + text)
    order = [("tell", ("fouille", "tech", "autre", "furtif"), c.get("scene_q", ""), f"sur la scène ({c.get('scene_place', '')}) : {cul.get('tell', '')}"),
             ("doc", ("fouille", "furtif", "tech", "autre"), cul.get("doc_q", ""), f"des papiers : {cul.get('doc', '')}"),
             ("brk", ("parler", "fouille", "autre"), cul.get("brk_q", ""), f"un alibi craque : {cul.get('brk', '')}"),
             ("weapon", ("fouille", "furtif", "autre"), c.get("weapon_q", ""), f"l'arme du crime : {c.get('weapon', '')} ({c.get('weapon_place', '')})")]
    for code, kinds, q, desc in order:
        if code in av["clues"]:
            continue
        if code == "weapon" and not av["clues"]:
            continue
        if kind in kinds and q and fold(q) in here:
            if av["clues"] and av["flags"].get("clue_work", 0) < 1:  # un indice de plus demande d'avoir creusé un peu
                av["flags"]["clue_work"] = av["flags"].get("clue_work", 0) + 1
                facts.append("🗒 Tu sens que tu chauffes : encore un effort ici et ça va lâcher.")
                return False
            av["flags"]["clue_work"] = 0
            av["clues"].append(code)
            n = len([x for x in av["clues"] if x != "weapon"])
            facts.append(f"🔎 INDICE TROUVÉ ({n}/3{' + arme' if code == 'weapon' else ''}) — {desc}. "
                         "Raconte la découverte avec précision, sans désigner le coupable.")
            fx.append("🔎 indice")
            return True
        if code != "weapon" and not (code in ("doc", "brk") and "weapon" not in av["clues"] and c.get("weapon_q") and fold(c.get("weapon_q", "")) in here):
            break  # les indices viennent dans l'ordre (la PISTE guide), sauf l'arme qu'on peut trouver dès le 1er indice
    facts.append(f"🗒 Rien de décisif ici. Un détail te remet sur la piste : {polar_piste(av)}.")
    return False


def polar_accuse(av, text: str, r: random.Random, facts: List[str], fx: List[str]) -> None:
    s = _suspect_in(av, text)
    n = len([x for x in av["clues"] if x != "weapon"])
    if not s:
        sus = ", ".join(x.get("name", "") for x in (av.get("case") or {}).get("suspects", []))
        facts.append(f"⚖ Tu n'as nommé aucun suspect connu. Suspects : {sus}. Ne dis pas qui est coupable.")
        return
    av["flags"]["accused"] = 1
    if s.get("name") == av.get("culprit") and n >= 2:
        av["won"] = True
        av["flags"]["win"] = 1
        money(av, 25)
        fx.append("+25 PIASTRES")
        facts.append(f"⚖ ACCUSATION JUSTE : {s['name']} est bien coupable ({s.get('motive', '')}). Avec tes {n} indices, "
                     "impossible de nier : arrestation, aveux, la une du Devoir. Prime : 25 piastres. Raconte le dénouement.")
    elif s.get("name") == av.get("culprit"):
        facts.append(f"⚖ C'est le bon suspect ({s['name']}), mais tu n'as que {n} indice(s) : son avocat le fait relâcher. "
                     "Dénouement amer : toute la ville sait, personne ne peut le prouver. Raconte-le.")
    else:
        gauge(av, "NERFS", -4)
        fx.append("−4 NERFS")
        cul = _culprit(av) or {}
        facts.append(f"⚖ ERREUR JUDICIAIRE : {s['name']} est innocent ({s.get('true_alibi', '')}). Le vrai coupable, "
                     f"{cul.get('name', '?')}, file par le train de nuit. Révèle-le maintenant, avec son mobile : {cul.get('motive', '')}.")


# ─────────────────────────────── 🎯 un tour ───────────────────────────────
def _target(text: str) -> str:
    m = re.search(r"(?:attaqu\w*|frapp\w*|tir\w* sur|combat\w*|assomm\w*|cogn\w*|affront\w*|tabass\w*)\s+"
                  r"((?:le|la|les|l'|l’|un|une|ce|cette|cet)\s*[^\s,.!?;]+(?:\s+(?:de|du|des)\s+[^\s,.!?;]+)?)", text, re.I)
    if not m:
        return ""
    t = m.group(1).strip()
    if re.search(r"\b(cr[ée]ature|ennemi|ennemie|monstre|b[êe]te|chose|truc|adversaire|plus proche|premier|premi[èe]re|cible)\b", t, re.I):
        return ""  # nom vague : le moteur choisit un vrai adversaire de la zone
    return t if 3 <= len(t) <= 40 else ""


def start_event(av) -> Dict[str, Any]:
    p = P(av)
    facts = []
    if av["gid"] == "polar_1947":
        facts.append("🕵 Padawan tient le dossier : trois indices à trouver (la PISTE du carnet dit où chercher), puis « J'accuse … ».")
    else:
        c = p["chapters"][av["ch"]]
        lab = "On reprend ta partie" if av["flags"].get("migrated") else "Début de l'aventure"
        facts.append(f"📖 {lab} — chapitre {av['ch'] + 1}/{len(p['chapters'])} « {c['t']} » : {c['goal']}.")
    return {"kind": "start", "facts": facts, "fx": [], "narrate": True, "img": True, "roll": "", "badges": []}


def resolve(av: Dict[str, Any], text: str) -> Dict[str, Any]:
    """Tire les dés et applique les conséquences de l'action. Le modèle ne fera que raconter ces faits."""
    p = P(av)
    gid = av["gid"]
    kind = classify(av, text)
    if kind == "journal":
        return {"kind": "journal", "facts": journal(av).split("\n"), "fx": [], "narrate": False, "img": False, "roll": "", "badges": []}
    r = _rng(av)
    t = fold(text)
    facts: List[str] = []
    fx: List[str] = []
    roll = ""
    narrate, img = True, True
    foe = av.get("foe")
    av["n"] = int(av.get("n", 0)) + 1
    if kind == "use":
        _rx, name, eff, ic, idx = consumable_in(av, t)
        if idx >= 0:
            if gid == "polar_1947" and "flasque" in fold(name):
                if av["cd"].get("flasque", 0) > av["n"]:
                    facts.append("🥃 Ta flasque est presque vide : garde la dernière gorgée pour plus tard.")
                    eff = {}
                else:
                    av["cd"]["flasque"] = av["n"] + 4
            else:
                inv_take(av, idx)
        _cnt(av, "uses")
        if "CIGARETTES" in eff:
            _cnt(av, "smokes")
        if eff:
            facts.append(f"{ic} Tu utilises : {name}.")
        apply_eff(av, eff, facts, fx)
        if fx:
            facts.append("Effet : " + ", ".join(fx) + ".")
        narrate, img = False, False
        if foe:
            foe_attack(av, r, facts, fx, free=True)
    elif kind == "flee" and foe:
        ck = check(av, "furtif", r, mod=2 if foe.get("boss") else 0)
        roll = ck["txt"]
        if ck["ok"]:
            facts.append(f"🏃 Tu échappes à {foe['name']}.")
            av["foe"] = None
            if foe.get("boss"):
                av["boss_up"] = False
                av["prog"] = max(0, p["chapters"][av["ch"]]["need"] - 1)
                facts.append("Le boss t'attendra : la quête reprendra quand tu reviendras l'affronter.")
        else:
            facts.append(f"🏃 Tu tentes de fuir, mais {foe['name']} te coupe la route.")
            foe_attack(av, r, facts, fx, sure=ck["res"] == "fumble")
    elif kind == "chance" and foe:
        a, b = r.randint(1, 6), r.randint(1, 6)
        cv = av["g"]["CHANCE"][0]
        okk = a + b <= cv
        gauge(av, "CHANCE", -1)
        fx.append("−1 CHANCE")
        roll = f"🍀 Tenter ta chance : 2d6 {a}+{b} = {a + b}, CHANCE {cv} → {'CHANCEUX' if okk else 'MALCHANCEUX'}"
        if okk:
            foe["hp"] -= 3
            heal(av, 1)
            facts.append(f"🍀 La chance te sourit : un coup heureux (−3 pour {foe['name']}) et +1 ENDURANCE pour toi.")
            if foe["hp"] <= 0:
                foe_down(av, r, facts, fx)
        else:
            facts.append("🍀 La chance tourne mal…")
            foe_attack(av, r, facts, fx, sure=True)
    elif kind == "accuse" and gid == "polar_1947":
        polar_accuse(av, text, r, facts, fx)
    elif kind == "combat" or (kind == "magie" and foe):
        spell_ok = True
        if kind == "magie":
            spell_ok = cast(av, text, facts, fx)
        if not foe:
            foe = spawn(av, r, [], name=_target(text))
            facts.append(f"⚔ Tu engages le combat contre {foe['name']} ({foe['hp']} pts de vie).")
        if not spell_ok:
            foe_attack(av, r, facts, fx, free=True)
        elif gid == "legende_ecrit":
            roll = fight_ff(av, r, facts, fx, spell=kind == "magie")
        else:
            ck = check(av, "magie" if kind == "magie" else "combat", r, mod=(foe["atk"] - 3) // 2 - 1 - min(av["ch"], 4))
            roll = ck["txt"]
            if ck["ok"]:
                d = hero_damage(av, r, ck["res"] == "crit", spell=kind == "magie")
                foe["hp"] -= d
                facts.append(f"⚔ Tu touches {foe['name']} : −{d} ({max(0, foe['hp'])}/{foe['hpmax']})"
                             + (" — COUP CRITIQUE, dégâts doublés !" if ck["res"] == "crit" else "."))
                if foe["hp"] <= 0:
                    foe_down(av, r, facts, fx)
                else:
                    foe_attack(av, r, facts, fx)
            else:
                facts.append(f"⚔ Tu rates {foe['name']}.")
                foe_attack(av, r, facts, fx, sure=ck["res"] == "fumble")
    elif kind == "magie":
        if cast(av, text, facts, fx):
            if re.search(r"soin|guer|chant apaisant", t):
                d = heal(av, 6)
                facts.append(f"✨ Le sort de soin te rend {d} {p['hp']}.")
            else:
                ck = check(av, "magie", r)
                roll = ck["txt"]
                if ck["ok"]:
                    facts.append("✨ Le sort fonctionne exactement comme voulu.")
                    progress(av, r, facts, 1 + (ck["res"] == "crit"))
                else:
                    facts.append("✨ Le sort crépite et s'éteint : effet raté (mais rien de grave).")
    elif kind == "buy":
        buy(av, text, facts, fx)
        img = False
    elif kind == "sell":
        sell(av, text, r, facts, fx)
        img = False
    elif kind == "move":
        move(av, text, r, facts, fx)
    elif kind == "repos":
        if foe:
            facts.append(f"😴 Impossible de te reposer avec {foe['name']} devant toi !")
            foe_attack(av, r, facts, fx, free=True)
        else:
            rest(av, r, facts, fx)
    else:  # fouille, parler, furtif, tech, autre
        roll = act_check(av, kind, text, t, r, facts, fx)
    if narrate:
        tick(av, r, facts, fx, kind)
    ko(av, r, facts, fx)
    new_b = badges(av)
    for b in new_b:
        bonus = p["money_scale"] * 2
        money(av, bonus)
        facts.append(f"🏅 ÉCUSSON DÉBLOQUÉ : {b[1]} — {b[2]} (+{bonus} {p['money_icon']}).")
        fx.append("🏅 " + b[1])
    av["log"] = (av.get("log", []) + [f"T{av['n']} {kind}: " + " ".join(facts)[:160]])[-12:]
    return {"kind": kind, "facts": facts, "fx": fx, "narrate": narrate, "img": img, "roll": roll, "badges": [b[1] for b in new_b]}


def act_check(av, kind: str, text: str, t: str, r: random.Random, facts: List[str], fx: List[str]) -> str:
    p = P(av)
    gid = av["gid"]
    foe = av.get("foe")
    ck = check(av, kind, r, {"tech": 1, "furtif": 1}.get(kind, 0))
    res = ck["res"]
    if foe:
        facts.append(f"⚠ {foe['name']} est toujours là pendant que tu agis.")
    if gid == "polar_1947":
        s = _suspect_in(av, text)
        if kind == "parler" and s:
            if ck["ok"]:
                facts.append(f"🗣 {s['name']} ({s.get('role', '')}) prétend : {s.get('alibi', '')}. Et lâche ceci : {s.get('knows', '')}.")
            else:
                facts.append(f"🗣 {s['name']} se ferme comme une huître et répète seulement : {s.get('alibi', '')}.")
        if ck["ok"]:
            if kind == "parler":
                _cnt(av, "talks")
            polar_clue(av, kind, text, r, facts, fx)
            if res == "crit":
                money(av, 2)
                fx.append("+2 PIASTRES")
        else:
            nn = 2 if res == "fumble" else 1
            gauge(av, "NERFS", -nn)
            fx.append(f"−{nn} NERFS")
            facts.append("🗒 Ça ne donne rien cette fois" + (" et tu te fais remarquer." if res == "fumble" else "."))
            if res == "fumble" and not av.get("foe") and r.random() < 0.5:
                spawn(av, r, facts, "ça tourne mal")
        if foe and av.get("foe") is foe and r.random() < 0.6:
            foe_attack(av, r, facts, fx, free=True)
        return ck["txt"]
    if ck["ok"]:
        if kind == "fouille":
            _cnt(av, "finds")
            loot(av, r, facts, fx, 2 if res == "crit" else 1, up=1 if res == "crit" else 0)
            gain_xp(av, 5, facts, fx)
            progress(av, r, facts, 1)
        elif kind == "parler":
            _cnt(av, "talks")
            facts.append("💬 La conversation tourne à ton avantage : on te confie une information utile pour ta quête.")
            if re.search(r"negoci|marchand|prix|rabais|soudoy|convain", t) or res == "crit":
                g = money(av, p["money_scale"] * r.randint(1, 3))
                fx.append(f"+{g} {p['money']}")
                facts.append(f"💰 Tu y gagnes {g} {p['money_icon']}.")
            gain_xp(av, 5, facts, fx)
            progress(av, r, facts, 1 + (res == "crit"))
        elif kind == "furtif":
            _cnt(av, "sneaks")
            facts.append("🤫 Personne ne te voit : tu passes comme une ombre.")
            if foe:
                facts.append(f"Tu laisses {foe['name']} derrière toi.")
                av["foe"] = None
                if foe.get("boss"):
                    av["boss_up"] = False
                    av["prog"] = max(0, p["chapters"][av["ch"]]["need"] - 1)
            if r.random() < 0.35:
                loot(av, r, facts, fx, 1)
            progress(av, r, facts, 1)
        elif kind == "tech":
            _cnt(av, "techs")
            facts.append("🔧 Ça marche : la machine t'obéit.")
            if gid == "galaxie_42":
                gauge(av, "ÉNERGIE", -4)
                if re.search(r"repar|coque|bricol", t):
                    d = heal(av, 12)
                    if d:
                        fx.append(f"+{d} COQUE")
                        facts.append(f"🔧 Réparation de fortune : +{d} COQUE.")
            if r.random() < 0.3:
                loot(av, r, facts, fx, 1)
            gain_xp(av, 5, facts, fx)
            progress(av, r, facts, 1)
        else:
            facts.append("✅ Ton action réussit.")
            if r.random() < 0.5:
                progress(av, r, facts, 1)
        if res == "crit":
            facts.append("🌟 Coup d'éclat : décris un moment spectaculaire.")
    else:
        facts.append({"fouille": "🔍 Tu ne trouves rien d'utile.", "parler": "💬 Ton interlocuteur ne mord pas à l'hameçon.",
                      "furtif": "🤫 Raté : on t'a vu.", "tech": "🔧 La machine refuse de coopérer."}.get(kind, "❌ Ça ne marche pas comme prévu."))
        if kind == "tech" and gid == "galaxie_42":
            gauge(av, "ÉNERGIE", -8)
            fx.append("−8 ÉNERGIE")
        if res == "fumble":
            trap(av, r, facts, fx)
        if not av.get("foe") and ((kind == "furtif" and r.random() < 0.6) or (res == "fumble" and r.random() < 0.4)):
            spawn(av, r, facts, "on t'a repéré")
    if foe and av.get("foe") is foe and kind != "furtif" and r.random() < 0.6:
        foe_attack(av, r, facts, fx, free=True)
    return ck["txt"]


def cast(av, text: str, facts: List[str], fx: List[str]) -> bool:
    if av["gid"] == "donjon_bbs":
        cost, g = 3, "MANA"
    else:
        m = re.search(r"\((\d+)\)", text)
        cost, g = (int(m.group(1)) if m else 2), "MAGIE"
    have = av["g"].get(g, [0])[0]
    if have < cost:
        facts.append(f"✨ Pas assez de {g} ({have}, il en faut {cost}) : le sort fait « pfffft » lamentablement.")
        return False
    gauge(av, g, -cost)
    fx.append(f"−{cost} {g}")
    _cnt(av, "spells")
    return True


def fight_ff(av, r: random.Random, facts: List[str], fx: List[str], spell: bool = False) -> str:
    """Assauts façon livres-jeux : 2d6 + HABILETÉ de chaque côté, le perdant perd de l'ENDURANCE (jusqu'à 3 assauts)."""
    f = av["foe"]
    hab = av["st"]["HABILETÉ"] + (2 if spell else 0)
    rolls = []
    for i in range(3):
        a = r.randint(1, 6) + r.randint(1, 6) + hab
        b = r.randint(1, 6) + r.randint(1, 6) + f["atk"]
        if a > b:
            d = 3 + gear(av, WEAPONS) + (1 if spell else 0)
            f["hp"] -= d
            rolls.append(f"assaut {i + 1} : {a} contre {b}, tu touches (−{d})")
        elif b > a:
            d = -heal(av, -max(1, r.randint(f["dmg"][0], f["dmg"][1]) - gear(av, ARMOR)))
            fx.append(f"−{d} ENDURANCE")
            rolls.append(f"assaut {i + 1} : {a} contre {b}, il te touche (−{d})")
        else:
            rolls.append(f"assaut {i + 1} : {a} contre {b}, parade")
        if f["hp"] <= 0 or av["hp"] <= 0:
            break
    facts.append(f"⚔ Combat contre {f['name']} — " + " ; ".join(rolls)
                 + f". Toi {av['hp']}/{av['hpmax']}, {f['name']} {max(0, f['hp'])}/{f['hpmax']}.")
    if f["hp"] <= 0:
        foe_down(av, r, facts, fx)
    return f"🎲 Assauts (2d6 + HABILETÉ {hab}) : " + " · ".join(x.split(" : ")[1].split(",")[0] for x in rolls)


def trap(av, r: random.Random, facts: List[str], fx: List[str]) -> None:
    g = av["gid"]
    if g == "fallout_qc" and r.random() < 0.5:
        d = gauge(av, "RAD", 40)
        facts.append(f"☢ Échec grave : un baril fuit sur toi (+{d} RAD).")
        fx.append(f"+{d} RAD")
        return
    d = -heal(av, -{"fallout_qc": r.randint(5, 10), "donjon_bbs": r.randint(2, 4), "galaxie_42": r.randint(6, 12)}.get(g, 2))
    facts.append(f"💢 Échec grave : un piège ou une maladresse te coûte −{d} {P(av)['hp']}.")
    fx.append(f"−{d} {P(av)['hp']}")


def _set_layout(av, key: str, val: str) -> None:
    for ln in av.get("layout") or []:
        for kv in ln:
            if kv[0] == key:
                kv[1] = val


def move(av, text: str, r: random.Random, facts: List[str], fx: List[str]) -> None:
    p = P(av)
    g = av["gid"]
    pl = place_in(av, text)
    if av.get("foe"):
        facts.append(f"⚠ {av['foe']['name']} te poursuit !")
        foe_attack(av, r, facts, fx, free=True)
        return
    if g == "galaxie_42" and pl and pl in p["jumps"]:
        cost = jump_cost(av, pl)
        if av["g"]["CARBURANT"][0] < cost:
            facts.append(f"⛽ SAUT IMPOSSIBLE vers {pl} : il faut {cost} de CARBURANT, il t'en reste "
                         f"{av['g']['CARBURANT'][0]}. Propose de te ravitailler ou de négocier.")
            return
        gauge(av, "CARBURANT", -cost)
        fx.append(f"−{cost} CARBURANT")
        sysn, plan = p["systems"].get(pl, ("Soleil", pl))
        av["zone"], av["planete"], av["lieu"] = sysn, plan, pl
        facts.append(f"🚀 SAUT vers {pl} ({sysn}) : −{cost} CARBURANT (il reste {av['g']['CARBURANT'][0]}/100).")
    elif pl:
        av["lieu"] = pl
        if g == "polar_1947" or (g == "legende_ecrit" and pl in p["places"][:10]):
            av["zone"] = pl
        facts.append(f"🧭 Tu te rends : {pl}.")
    else:
        av["flags"]["lieu_from_title"] = 1
        facts.append("🧭 Tu te déplaces vers un nouvel endroit. Donne-lui un nom dans le titre.")
    _cnt(av, "moves")
    if g != "polar_1947":
        c = p["chapters"][av["ch"]]
        if pl and any(fold(x) in fold(pl) or fold(pl) in fold(x) for x in c["places"]) and not av["flags"].get(f"goal{av['ch']}"):
            av["flags"][f"goal{av['ch']}"] = 1
            facts.append(f"📍 C'est un lieu clé du chapitre « {c['t']} ».")
            progress(av, r, facts, 2)
        elif not pl and r.random() < 0.4:
            progress(av, r, facts, 1)
    if not av.get("foe") and g != "polar_1947" and r.random() < 0.28:
        spawn(av, r, facts, "en chemin")
    elif not av.get("foe"):
        maybe_event(av, r, facts, fx, 0.35)


def jump_cost(av, pl: str) -> int:
    p = P(av)
    cur = next((k for k in sorted(p["jumps"], key=len, reverse=True) if fold(k) in fold(av["lieu"] + " " + av.get("planete", ""))), "Montréal orbital")
    if pl == cur:
        return 0
    return max(4, abs(p["jumps"][pl] - p["jumps"].get(cur, 0)) + 4 - (stat_val(av, "PILOTAGE") - 5))


def rest(av, r: random.Random, facts: List[str], fx: List[str]) -> None:
    g = av["gid"]
    p = P(av)
    _cnt(av, "rests")
    if g == "fallout_qc":
        d = heal(av, av["hpmax"] * 25 // 100)
        gauge(av, "FAIM", 8)
        gauge(av, "SOIF", 8)
    elif g == "donjon_bbs":
        d = heal(av, 5)
        av["g"]["MANA"][0] = av["g"]["MANA"][1]
        fx.append("MANA au max")
    elif g == "galaxie_42":
        d = heal(av, 8)
        gauge(av, "ÉNERGIE", 15)
        c = gauge(av, "CARBURANT", 10)
        if c:
            fx.append(f"+{c} CARBURANT")
            facts.append(f"☀ Le collecteur solaire de fortune récupère {c} de CARBURANT pendant la pause.")
    elif g == "legende_ecrit":
        if av["g"]["PROVISIONS"][0] > 0:
            gauge(av, "PROVISIONS", -1)
            d = heal(av, 4)
            fx.append("−1 PROVISIONS")
        else:
            d = heal(av, 1)
        gauge(av, "MAGIE", 1)
    else:
        d = heal(av, 1)
        gauge(av, "NERFS", 3)
        fx.append("+3 NERFS")
    if d:
        fx.append(f"+{d} {p['hp']}")
    facts.append(f"😴 Tu te reposes : +{d} {p['hp']} ({av['hp']}/{av['hpmax']}).")
    if g != "polar_1947" and r.random() < 0.2:
        spawn(av, r, facts, "réveil brutal")


def buy(av, text: str, facts: List[str], fx: List[str]) -> None:
    p = P(av)
    t = fold(text)
    item = next((s for s in p["shop"] if fold(s.split(" ")[0])[:5] in t), None)
    if not item:
        for rx, label, _e, _i in p["consumables"]:
            if re.search(rx, t) and label in p["prices"]:
                item = label
                break
    if not item:
        facts.append("🛒 Le marchand te montre ce qu'il a : " + ", ".join(f"{s} ({p['prices'][s]} {p['money_icon']})" for s in p["shop"]) + ".")
        return
    price = p["prices"][item]
    if av["money"] < price:
        facts.append(f"🛒 {item} coûte {price} {p['money_icon']} : tu n'en as que {av['money']}. Le marchand rit poliment.")
        return
    money(av, -price)
    if av["gid"] == "legende_ecrit" and item in ("potion", "provisions"):
        gauge(av, "POTIONS" if item == "potion" else "PROVISIONS", 1)
    elif av["gid"] == "polar_1947" and "caporal" in fold(item):
        gauge(av, "CIGARETTES", 10)
    else:
        inv_add(av, item)
    fx += [f"−{price} {p['money']}", "+" + item]
    facts.append(f"🛒 Tu achètes : {item} pour {price} {p['money_icon']} (il te reste {av['money']}).")


def sell(av, text: str, r: random.Random, facts: List[str], fx: List[str]) -> None:
    p = P(av)
    t = fold(text)
    best = -1
    for i, (n, _q) in enumerate(av["inv"]):
        w = re.findall(r"[a-z0-9]{4,}", fold(n))
        if w and any(x in t for x in w):
            best = i
            break
    if best < 0:
        facts.append("💱 Tu n'as rien de tel à vendre. Ton sac : " + inv_text(av) + ".")
        return
    n = av["inv"][best][0]
    val = p["prices"].get(n, 0) // 2 or p["money_scale"] * r.randint(1, 4)
    inv_take(av, best)
    money(av, val)
    fx += [f"−{n}", f"+{val} {p['money']}"]
    facts.append(f"💱 Tu vends {n} pour {val} {p['money_icon']}.")


# ─────────────────────────────── 🏅 écussons ───────────────────────────────
def _badge_ok(av, code: str) -> bool:
    c = av["cnt"]
    g = av["gid"]
    tests = {
        "first_kill": lambda: c.get("kills", 0) >= 1, "kills10": lambda: c.get("kills", 0) >= 10,
        "finds8": lambda: c.get("finds", 0) >= 8, "talk6": lambda: c.get("talks", 0) >= 6,
        "crit": lambda: c.get("crits", 0) >= 1, "fumble": lambda: c.get("fumbles", 0) >= 1,
        "survivor": lambda: bool(av["flags"].get("survivor")),
        "rich": lambda: av["money"] >= {"fallout_qc": 200, "donjon_bbs": 60, "galaxie_42": 1000, "legende_ecrit": 60}.get(g, 10 ** 9),
        "traveler": lambda: c.get("moves", 0) >= (8 if g == "galaxie_42" else 6),
        "rad": lambda: av["g"].get("RAD", [0])[0] >= 300 and av["hp"] > 0,
        "level3": lambda: av["lvl"] >= 3, "mage": lambda: c.get("spells", 0) >= 5, "towel": lambda: c.get("turns", av["n"]) >= 20,
        "smoker": lambda: c.get("smokes", 0) >= 10, "clue1": lambda: len(av.get("clues", [])) >= 1,
        "clue3": lambda: len([x for x in av.get("clues", []) if x != "weapon"]) >= 3,
        "weapon": lambda: "weapon" in av.get("clues", []),
        "cool": lambda: bool(av.get("won")) and av["g"].get("NERFS", [0])[0] >= 6,
    }
    f = tests.get(code)
    return f() if f else bool(av["flags"].get(code))


def badges(av) -> List[Tuple[str, str, str]]:
    new = []
    for b in P(av)["badges"]:
        if b[0] not in av["badges"] and _badge_ok(av, b[0]):
            av["badges"].append(b[0])
            new.append(b)
    return new


# ─────────────────────────────── 📜 journal ───────────────────────────────
def journal(av) -> str:
    p = P(av)
    out = [f"📜 JOURNAL DE {av['hero'].upper()} — tour {av.get('n', 0)}"]
    if av["gid"] == "polar_1947":
        c = av.get("case") or {}
        out.append(f"🕵 Affaire : {c.get('title', '?')}")
        out.append(f"🔎 Indices : {len([x for x in av.get('clues', []) if x != 'weapon'])}/3"
                   + (" + l'arme" if "weapon" in av.get("clues", []) else "") + f" · PISTE : {polar_piste(av)}")
        sus = ", ".join(s.get("name", "") for s in c.get("suspects", []))
        if sus:
            out.append(f"👥 Suspects : {sus}")
    else:
        for i, c in enumerate(p["chapters"]):
            done = i < av["ch"] or (av.get("won") and i == av["ch"])
            mark = "✅" if done else ("▶" if i == av["ch"] else "·")
            cur = i == av["ch"] and not av.get("won")
            out.append(f"{mark} Ch.{i + 1} {c['t']}" + (f" ({av['prog']}/{c['need']}) — {c['goal']}" if cur else ""))
    if av.get("foe"):
        out.append(f"⚔ Adversaire : {av['foe']['name']} ({max(0, av['foe']['hp'])}/{av['foe']['hpmax']})")
    out.append(f"🏅 Écussons {len(av['badges'])}/{len(p['badges'])} :")
    for b in p["badges"]:
        out.append(("  ✓ " if b[0] in av["badges"] else "  · ") + f"{b[1]} — {b[2]}")
    c = av["cnt"]
    out.append(f"📊 Victoires {c.get('kills', 0)} · fouilles {c.get('finds', 0)} · discussions {c.get('talks', 0)} · "
               f"voyages {c.get('moves', 0)} · coups critiques {c.get('crits', 0)} · K.-O. {c.get('ko', 0)}")
    if av["gid"] == "galaxie_42":
        dest = [f"{k} {jump_cost(av, k)}" for k in p["jumps"] if k not in ("starbase",) and jump_cost(av, k) > 0]
        out.append("🗺 Carte stellaire (coût en CARBURANT) : " + " · ".join(dest))
    out.append("💡 " + p["help"])
    return "\n".join(out)


# ─────────────────────────────── 🗣 consignes au modèle ───────────────────────────────
def lang_rules(hero: str = "", gid: str = "") -> str:
    h = (hero or "").strip() or "le héros"
    return ("\n\nNARRATION (règle absolue) : le joueur EST le héros. Écris à la 2e personne du singulier et au PRÉSENT : "
            "« Tu avances », « tu vois », « tu réponds ». N'écris JAMAIS « " + h + " fait… », ni « il » ou « elle » pour "
            "parler du héros, ni le passé simple. Les personnages tutoient le héros et peuvent l'appeler par son nom dans "
            "un dialogue (jamais « vous » au héros" + (", sauf un client ou un notable de 1947 qui vouvoie le détective" if gid == "polar_1947" else "") + "). "
            "Ne fais jamais parler le héros à sa place. Français soigné : accords et conjugaisons justes, "
            "ponctuation française, mots simples et exacts (pas de mots inventés), québécois léger seulement dans les "
            "dialogues, aucun mot anglais. Les 3 choix commencent par un verbe courant à l'infinitif bien orthographié "
            "(Examiner, Grimper, Parler, Fouiller, Suivre), sans gras.")


def engine_rules() -> str:
    return ("\n\nMOTEUR DE PADAWAN (prioritaire sur les règles plus haut) : Padawan tient la feuille (chiffres, inventaire, "
            "quête, ennemis, écussons) et lance lui-même les dés. Chaque message du joueur contient un [RÉSULTAT DU MOTEUR] : "
            "raconte CE résultat tel quel (réussite ou échec, dégâts, butin, ennemi vaincu ou qui arrive) sans changer un "
            "chiffre ni en inventer d'autres. N'écris PAS de bloc d'état ▓▓ ni de ``` : Padawan affiche la feuille "
            "lui-même. Format : « ## Titre », la ligne « SCÈNE: mot », la narration avec une réplique d'un personnage, "
            "puis « QUE FAIS-TU ? » et 3 choix numérotés courts (sans résultat).")


def prompt_block(av, ev: Dict[str, Any], action: str) -> str:
    p = P(av)
    lines = ["[RÉSULTAT DU MOTEUR — Padawan a lancé les dés ; ces faits sont VRAIS et définitifs : raconte-les sans changer "
             "ni ajouter de chiffres]"]
    if action:
        lines.append("Action du joueur : " + re.sub(r"\s+", " ", action).strip()[:300])
    if ev.get("roll"):
        lines.append(ev["roll"])
    lines += ["• " + f for f in ev.get("facts", [])]
    v = values(av)
    keep = [p["hp"], p["money"]] + list(av["g"]) + (["NIV"] if p["xp"] else [])
    lines.append("Feuille après ce tour : " + " · ".join(f"{k} {v[k]}" for k in keep if k in v)
                 + f" · lieu : {av['lieu'] or '?'}" + (f" ({av['zone']})" if av.get("zone") and av["gid"] != "donjon_bbs" else ""))
    lines.append("Sac : " + inv_text(av))
    if av["gid"] == "polar_1947":
        lines.append("Piste du carnet : " + polar_piste(av))
    elif not av.get("won"):
        c = p["chapters"][av["ch"]]
        lines.append(f"Quête en cours : chapitre {av['ch'] + 1} « {c['t']} » — {c['goal']}.")
    if av.get("foe"):
        lines.append(f"Adversaire présent : {av['foe']['name']} ({max(0, av['foe']['hp'])}/{av['foe']['hpmax']}) — les choix doivent y faire face.")
    lines.append("Écris au présent, à la 2e personne (« tu »), 90 à 160 mots, avec une réplique d'un personnage. "
                 "Pas de bloc d'état. Termine par « QUE FAIS-TU ? » et 3 choix numérotés courts.]")
    return "\n".join(lines)


# ─────────────────────────────── après la réponse du modèle ───────────────────────────────
_NO_ITEM = (r"\b(caps|capsules?|credits?|pieces?|or|piastres?|xp|hp|pv|points?|degats?|endurance|chance|indices?|information|"
            r"idee|reponse|confiance|aide|respect|moment|coup|vue|regard|souffle|courage|force|plaisir|sourire|temps|chemin|"
            r"place|refuge|abri|nouvelles?|rien|personne|traces?|signe|piste|odeur|bruit|silence|lumiere|ombre)\b")


def after_reply(av, story: str, title: str = "") -> Dict[str, Any]:
    """Objets racontés (sans chiffres) ajoutés au sac, nom du nouveau lieu ; tous les chiffres viennent du moteur."""
    gained = []
    for m in re.finditer(r"\bTu (?:obtiens|ramasses|reçois|récupères|empoches)\s+(?:un |une |des |le |la |l'|l’)?([^.,;!?:\n«»]{3,40})", story or ""):
        o = re.sub(r"\s+(?:sur|dans|sous|près|à|au|aux|de la|du|qui|que|et|avec|en|pour)\s.*$", "", m.group(1)).strip()
        fo = fold(o)
        if not o or re.search(r"\d", o) or re.search(_NO_ITEM, fo) or len(o) < 3 or len(o.split()) > 5:
            continue
        if any(fold(n)[:10] in fo or fo[:10] in fold(n) for n, _q in av["inv"]):
            continue
        inv_add(av, o)
        gained.append(o)
        if len(gained) >= 2:
            break
    if av["flags"].pop("lieu_from_title", None) and title:
        tl = re.sub(r"[#*_`]", "", title).strip(" -—:")
        if 3 <= len(tl) <= 50:
            av["lieu"] = tl
    return {"gained": gained}


_INF_SET: Optional[set] = None
_ERW_SET: Optional[set] = None


def _lex(z: str) -> set:
    import base64, zlib
    try:
        return set(zlib.decompress(base64.b64decode(z)).decode("utf-8").split("\n"))
    except Exception:
        return set()


def infinitives() -> set:
    global _INF_SET
    if _INF_SET is None:
        _INF_SET = _lex(_INF_Z)
    return _INF_SET


def known_er_words() -> set:
    global _ERW_SET
    if _ERW_SET is None:
        _ERW_SET = _lex(_ERW_Z)
    return _ERW_SET


def fix_first_verb(c: str) -> str:
    """« Examenner la carte » → « Examiner la carte », « Grimpier » → « Grimper » (rien si le doute est permis)."""
    m = re.match(r"^([A-ZÀ-Ýa-zà-ÿ][a-zà-ÿ]{3,})(er|ir|re)\b", c)
    if not m:
        return c
    w = (m.group(1) + m.group(2)).lower()
    inf = infinitives()
    if not inf or w in inf or w in known_er_words():
        return c
    import difflib
    near = [x for x in inf if x[:2] == w[:2] and abs(len(x) - len(w)) <= 2]
    best = difflib.get_close_matches(w, near, 4, 0.8)

    def sub(a, b):  # a s'obtient en retirant des lettres de b (« grimpier » → « grimper »)
        it = iter(b)
        return all(ch in it for ch in a)
    if len(best) > 1:
        best = [b for b in best if sub(b, w) and len(w) - len(b) == 1] or best
    if len(best) != 1:
        return c  # « Grader » : garder ou graduer ? on ne devine pas
    b = best[0]
    return (b[:1].upper() + b[1:] if c[:1].isupper() else b) + c[len(m.group(0)):]


def clean_choice(c: str) -> str:
    """« **Parles avec le marchand**: cherches… » → « Parle avec le marchand » (gras, faux impératif)."""
    m = re.match(r"^\s*\*\*([^*]{6,90}?)\*\*\s*[:—–-]\s*\S", c) or re.match(r"^\s*([^*:]{6,90}?)\*\*\s*[:—–-]\s*\S", c)
    if m:
        c = m.group(1)
    c = re.sub(r"\*+", "", c).strip(" :")
    c = re.sub(r"^([A-ZÀ-Ý]{3,})\b(?=.*[a-zà-ÿ])", lambda m: m.group(1)[:1] + m.group(1)[1:].lower() if m.group(1).lower() in infinitives() else m.group(1), c)  # « EXAMINER le barman »
    c = fix_first_verb(c)
    c = re.sub(r"\b([TtSsMm])a ([aeiouéèêâîôû][a-zà-ÿ]+)", lambda m: m.group(1) + "on " + m.group(2), c)
    w = re.match(r"^([A-ZÀ-Ý][a-zà-ÿ]{2,})es\b", c)
    if w and not c.startswith(("Les ", "Des ", "Mes ", "Tes ", "Ses ", "Ces ")):
        c = w.group(1) + "e" + c[len(w.group(0)):]
    return c[:140]


def merge_choices(av, llm: List[str]) -> List[str]:
    p = P(av)
    g = av["gid"]
    llm = [re.sub(r"^\W*\d+\s*[.)]\s*", "", c).strip() for c in (llm or []) if c and c.strip()]
    llm = [clean_choice(c) for c in llm if not c.startswith(("📜", "🔄"))]
    llm = [c for c in llm if c]
    f = av.get("foe")
    if av.get("won") or (g == "polar_1947" and av["flags"].get("accused")):
        return llm[:3] + ["🔄 Nouvelle partie", "📜 Journal & écussons"]
    out: List[str] = []
    if f:
        out.append(f"⚔ Attaquer {f['name']}")
        if g in ("donjon_bbs", "legende_ecrit"):
            out.append(f"✨ Lancer un sort sur {f['name']}")
        if g == "legende_ecrit":
            out.append(f"🍀 Tenter ta chance (CHANCE {av['g']['CHANCE'][0]})")
        out += llm[:1]
        out.append("🏃 Fuir")
    else:
        out = llm[:4]
    if av["hp"] <= av["hpmax"] * 0.6:
        for rx, label, eff, ic in p["consumables"]:
            if eff.get("hp", 0) >= 4:
                c = consumable_in(av, fold(label))
                if c:
                    out.append(f"{ic} Utiliser : {c[1]} ({p['hp']} {av['hp']}/{av['hpmax']})")
                    break
    if g == "fallout_qc" and not f:
        for k in ("FAIM", "SOIF"):
            if av["g"][k][0] >= 60:
                for rx, label, eff, ic in p["consumables"]:
                    if eff.get(k, 0) < 0:
                        c = consumable_in(av, fold(label))
                        if c:
                            out.append(f"{ic} {'Manger' if k == 'FAIM' else 'Boire'} : {c[1]} ({k} {av['g'][k][0]}/100)")
                            break
        if av["g"]["RAD"][0] >= 250:
            c = consumable_in(av, "radaway")
            if c:
                out.append(f"☢ Utiliser : {c[1]} (RAD {av['g']['RAD'][0]})")
    if g == "galaxie_42" and not f and av["g"]["OXYGÈNE"][0] <= 35:
        c = consumable_in(av, "bonbonne")
        if c:
            out.append(f"🫧 Utiliser : {c[1]} (OXYGÈNE {av['g']['OXYGÈNE'][0]})")
    seen, res = set(), []
    for c in out:
        k = fold(c)[:40]
        if k not in seen:
            seen.add(k)
            res.append(c[:110])
    return res[:6] + ["📜 Journal & écussons" + (" · 🗺 carte" if g == "galaxie_42" else "")]


# ─────────────────────────────── ✍ français : tutoiement forcé ───────────────────────────────
_IRR = {"est": "es", "a": "as", "va": "vas", "fait": "fais", "peut": "peux", "veut": "veux", "dit": "dis", "prend": "prends",
        "vient": "viens", "voit": "vois", "sait": "sais", "doit": "dois", "met": "mets", "tient": "tiens", "sort": "sors",
        "part": "pars", "court": "cours", "sent": "sens", "suit": "suis", "lit": "lis", "boit": "bois", "croit": "crois",
        "reçoit": "reçois", "connaît": "connais", "connait": "connais", "paraît": "parais", "apparaît": "apparais", "rit": "ris",
        "fut": "es", "eut": "as", "fit": "fais", "prit": "prends", "mit": "mets", "put": "peux", "sut": "sais", "vint": "viens",
        "tint": "tiens", "dut": "dois", "vit": "vois", "alla": "vas", "dort": "dors", "sourit": "souris", "ouvrit": "ouvres",
        "revint": "reviens", "devint": "deviens", "comprit": "comprends", "reprit": "reprends", "surprit": "surprends",
        "aperçut": "aperçois", "reçut": "reçois", "sentit": "sens", "partit": "pars", "sortit": "sors", "suivit": "suis",
        "était": "es", "avait": "as", "allait": "vas", "faisait": "fais", "pouvait": "peux", "voulait": "veux",
        "sera": "seras", "aura": "auras", "fera": "feras", "pourra": "pourras", "devra": "devras", "ira": "iras",
        "saura": "sauras", "verra": "verras", "voudra": "voudras", "viendra": "viendras", "ouvre": "ouvres", "offre": "offres",
        "découvre": "découvres", "couvre": "couvres", "souffre": "souffres", "accueille": "accueilles", "cueille": "cueilles"}
_STOP = {"et", "de", "du", "des", "le", "la", "les", "un", "une", "qui", "que", "lui", "aussi", "ou", "mais", "donc", "dans",
         "sur", "avec", "pour", "par", "en", "au", "aux", "son", "sa", "ses", "ne", "se", "y", "lui-même", "elle", "il",
         "tout", "toute", "seul", "seule", "encore", "déjà", "toujours", "jamais", "enfin", "alors", "bien", "très", "plus"}


def _conj(v: str) -> Optional[str]:
    lv = v.lower()
    if lv in _IRR:
        return _IRR[lv]
    if lv in _STOP or len(lv) < 3 or re.search(r"(é|ée|és|ées|ment|ant|tion|eur|euse)$", lv):
        return None
    if lv.endswith("ait"):
        return lv[:-1] + "s"
    if lv.endswith("ea"):
        return lv[:-1] + "s" if False else lv[:-2] + "es"
    if lv.endswith("ça"):
        return lv[:-2] + "ces"
    if lv.endswith(("rra", "dra", "vra", "era", "ira")) and len(lv) >= 5:
        return lv + "s"
    if lv.endswith("a") and len(lv) >= 4:
        return lv[:-1] + "es"
    if lv.endswith("e"):
        return lv + "s"
    if lv.endswith(("it", "ut", "ait")):
        return lv[:-1] + "s"
    if lv.endswith("d"):
        return lv + "s"
    if lv.endswith("t"):
        return lv[:-1] + "s"
    return None


_VOW = "aeiouyéèêâîôh"


def _tu(m, cap: bool) -> str:
    pre, neg, refl, verb = m.group(1), m.group("neg") or "", m.group("refl") or "", m.group("verb")
    c = _conj(verb)
    if not c:
        return m.group(0)
    if refl:
        refl = "t'" if c[:1].lower() in _VOW else "te "
    if neg:
        neg = "n'" if (not refl and c[:1].lower() in _VOW) else "ne "
    return f"{pre}{'Tu' if cap else 'tu'} {neg}{refl}{c}"


def _tu_sentence(m) -> str:
    """Dans une phrase qui commence par « Tu », « …, il s'avance » et « … et versa » parlent aussi du héros."""
    s = m.group(1)
    verb = r"(?P<neg>ne |n'|n’)?(?P<refl>se |s'|s’)?(?P<verb>[a-zà-ÿç]+)\b"
    def il(x):
        seg = s[:x.start()].split(",")[-1]
        if re.search(r"\b(le|la|les|un|une|des|l'|l’|ce|cet|cette|son|sa|ses|du)\b", seg):
            return x.group(0)  # « tu vois le garde, il dort » : « il » = le garde
        return _tu(x, False)
    s = re.sub(r"(,\s+)(?:il|elle)\s+" + verb, il, s)
    s = re.sub(r"\b(son|sa|ses)\s+(main|mains|tête|cape|sac|épée|arme|regard|cœur|poche|front|bras|jambes?|pieds?|chemin|"
               r"souffle|dos|visage|yeux|oreilles?|voix|carnet|chapeau|manteau|imperméable|veste|bouclier|dague|lame|revolver|"
               r"pistolet|ceinture|bourse|gourde|torche|lampe|vaisseau|casque|combinaison|doigts?|épaules?|genoux|lèvres|poing)\b",
               lambda x: {"son": "ton", "sa": "ta", "ses": "tes"}[x.group(1)] + " " + x.group(2), s)
    s = re.sub(r"(\s+et\s+)(?P<neg>)(?P<refl>se |s'|s’)?(?P<verb>[a-zà-ÿç]{3,}(?:a|it|ut|e|ond|end|ord))\b(?=[\s.,;!?]|$)",
               lambda x: _tu(x, False).replace(" tu ", " ", 1) if x.group("verb") not in _STOP | {"cette", "notre", "votre", "comme", "même", "autre", "elle", "chaque", "quelque", "une"} else x.group(0), s)
    return s


_PS2 = {"fis": "fais", "pris": "prends", "mis": "mets", "vis": "vois", "fus": "es", "eus": "as", "pus": "peux", "sus": "sais",
        "vins": "viens", "tins": "tiens", "dus": "dois", "sentis": "sens", "partis": "pars", "sortis": "sors", "dormis": "dors",
        "ouvris": "ouvres", "offris": "offres", "découvris": "découvres", "compris": "comprends", "repris": "reprends",
        "surpris": "surprends", "appris": "apprends", "aperçus": "aperçois", "reçus": "reçois", "courus": "cours", "bus": "bois",
        "lus": "lis", "crus": "crois", "connus": "connais", "voulus": "veux", "revins": "reviens", "devins": "deviens",
        "souris": "souris", "suivis": "suis", "écrivis": "écris", "mourus": "meurs", "naquis": "nais", "vécus": "vis"}


def tu_present(s: str) -> str:
    """« tu marchas », « tu pris », « tu répondis » (passé simple) → présent."""
    inf = infinitives()

    def one(m):
        pre, w = m.group(1), m.group(2)
        lw = w.lower()
        if lw in _PS2:
            r = _PS2[lw]
        elif lw.endswith("as") and len(lw) >= 5 and (lw[:-2] + "er") in inf:
            r = lw[:-2] + ("es" if not lw[:-2].endswith(("g", "c")) else "es")
            r = re.sub(r"ge?es$", "ges", r) if lw.endswith("geas") else r
            if lw.endswith("ças"):
                r = lw[:-3] + "ces"
            if lw.endswith("geas"):
                r = lw[:-4] + "ges"
        elif lw.endswith("dis") and len(lw) >= 6 and (lw[:-2] + "re") in inf:
            r = lw[:-2] + "s"
        else:
            return m.group(0)
        return pre + r
    return re.sub(r"(\b[Tt]u (?:ne |n'|n’)?(?:te |t'|t’|lui |leur |le |la |les |l'|l’|en |y )?)([a-zà-ÿç]{2,})\b", one, s)


_VOUS = {"avez": "as", "êtes": "es", "faites": "fais", "allez": "vas", "pouvez": "peux", "voulez": "veux", "devez": "dois",
         "savez": "sais", "voyez": "vois", "prenez": "prends", "venez": "viens", "dites": "dis", "sentez": "sens",
         "tenez": "tiens", "mettez": "mets", "sortez": "sors", "partez": "pars", "suivez": "suis", "connaissez": "connais",
         "croyez": "crois", "entendez": "entends", "attendez": "attends", "répondez": "réponds", "descendez": "descends"}


def _vous_verb(v: str) -> Optional[str]:
    lv = v.lower()
    if lv in _VOUS:
        return _VOUS[lv]
    if lv.endswith("ez") and len(lv) >= 5 and (lv[:-2] + "er") in infinitives():
        return lv[:-2] + ("es" if not lv.endswith("geez") else "es")
    if lv.endswith("issez") and (lv[:-5] + "ir") in infinitives():
        return lv[:-5] + "is"
    return None


def narr_vous(s: str) -> str:
    """« Vous avancez dans le couloir » écrit par le NARRATEUR → « Tu avances… ». Les dialogues ne sont pas touchés."""
    out = []
    for ln in s.split("\n"):
        st = ln.lstrip(" *")
        if not re.search(r"\b[Vv]ous\b", ln) or st.startswith(("—", "–", "-", "«", '"', "“")) or re.match(r"^\**[^:*\n]{1,30}\**\s*:", st):
            out.append(ln)
            continue
        parts = re.split(r"(«[^»]*»|“[^”]*”|\"[^\"]*\")", ln)  # hors guillemets seulement
        for i in range(0, len(parts), 2):
            seg = parts[i]

            def subj(m):
                c = _vous_verb(m.group(3))
                if not c:
                    return m.group(0)
                t = "Tu" if m.group(1)[:1] == "V" else "tu"
                mid = (m.group(2) or "")
                mid = {"vous ": "te ", "ne ": "ne ", "n'": "n'"}.get(mid, mid)
                return f"{t} {mid}{c}"
            seg = re.sub(r"\b([Vv]ous) ((?:ne |n'|vous ))?([a-zà-ÿç]{2,})\b", subj, seg)
            seg = re.sub(r"\b([Vv])os\b", lambda m: "Tes" if m.group(1) == "V" else "tes", seg)
            seg = re.sub(r"\bvotre ([aeiouyéèêh])", r"ton \1", seg)
            parts[i] = seg
        out.append("".join(parts))
    return "\n".join(out)


def tu_filter(text: str, hero: str = "") -> str:
    """« Marc avance… » → « Tu avances… » : le joueur est toujours « tu » (filet de sécurité après le modèle)."""
    if not text:
        return text
    names = []
    for n in (hero or "", (hero or "").split(" ")[0], "Marc"):
        n = n.strip()
        if len(n) >= 3 and n not in names:
            names.append(n)
    out = text
    verb = r"(?P<neg>ne |n'|n’)?(?P<refl>se |s'|s’)?(?P<verb>[a-zà-ÿç]+)\b"
    for n in names:
        en = re.escape(n)
        out = re.sub(r"(^|\n)(\s*[-–—]\s*)" + en + r"\s*:", r"\1\2Toi :", out)  # réplique « - Marc : »
        out = re.sub(r"((?:^|\n|[.!?…»]\s+|\*\*)\s*)" + en + r"\s+" + verb, lambda m: _tu(m, True), out)
        out = re.sub(r"((?:,|;| et| puis| alors| mais)\s+)" + en + r"\s+" + verb, lambda m: _tu(m, False), out)
        out = re.sub(r"\b([a-zà-ÿ]{3,}ant)\s+" + en + r"\b(?!\s*[,:])", r"te \1", out)  # « en surveillant Mireille »
        out = re.sub(r"\b(dit|demande|répond|sourit|lance|explique|montre|donne|offre|tend|murmure|crie|souffle|chuchote|"
                     r"annonce|confie|propose|rappelle|fait signe)\s+à\s+" + en + r"\b", r"te \1", out)
        out = re.sub(r"\b(regarde|fixe|observe|salue|surveille|dévisage|interpelle|attend|aide|remercie|accueille|reconnaît|"
                     r"rassure|menace|frappe|attaque|pousse|toise|scrute|écoute|guide|invite|conduit|emmène|suit|ignore)\s+"
                     + en + r"\b(?!\s*[,:])", r"te \1", out)
        out = re.sub(r"\b(vers|pour|avec|chez|contre|derrière|devant|sans|à côté de|autour de|près de)\s+" + en
                     + r"\b(?!\s*[,:])", r"\1 toi", out)  # « vers Mireille » → « vers toi »
        def _inv(m):  # « ? demanda Marc, » → « ? demandes-tu, »
            c = _conj(m.group(2))
            return m.group(1) + (c + "-tu" if c else m.group(2) + " " + n)
        out = re.sub(r"([,?!…»]\s*)([a-zà-ÿç]{3,})\s+" + en + r"\b", _inv, out)
        out = re.sub(r"\b(?:le|la|les|l'|l’)\s*([a-zà-ÿœ]{2,})\s+(?:de|d'|d’)\s*" + en + r"\b",
                     lambda m: ("tes " if m.group(0).lower().startswith("les") else
                                "ta " if m.group(0).lower().startswith("la ") and not re.match(r"[aeiouyéèêh]", m.group(1)) else "ton ") + m.group(1)
                     if m.group(0)[0].islower() else
                     ("Tes " if m.group(0).lower().startswith("les") else
                      "Ta " if m.group(0).lower().startswith("la ") and not re.match(r"[aeiouyéèêh]", m.group(1)) else "Ton ") + m.group(1),
                     out, flags=re.I)
        out = re.sub(r"\b(de|d'|d’)\s*" + en + r"\b(?!\s*[,:])", "de toi", out)
    out = clean_labels(out)
    out = tu_present(out)
    out = narr_vous(out)
    out = re.sub(r"(?:^|(?<=[.!?…»\n]))(\s*Tu [^.!?\n]*)", _tu_sentence, out)
    out = re.sub(r"(^|[.!?]\s+|\n\s*)te ([a-zà-ÿ])", lambda m: m.group(1) + "Te " + m.group(2), out)
    out = re.sub(r"\b([Tt])e ([aeiouyéèêâîôh])", r"\1'\2", out)
    return fr_polish(out)


def clean_labels(s: str) -> str:
    """Étiquettes de gabarit recopiées par le modèle : « Narration : », « PNJ (Ti-Guy) : », lignes EN MAJUSCULES."""
    s = re.sub(r"(?m)^[ \t]*\**[ \t]*Narration[ \t]*\**[ \t]*:[ \t]*", "", s)
    s = re.sub(r"(?m)^[ \t]*\**[ \t]*PNJ[ \t]*\(([^)\n]{1,40})\)[ \t]*\**[ \t]*:[ \t]*", r"- \1 : ", s)
    s = re.sub(r"(?m)^[ \t]*\**[ \t]*PNJ[ \t]*\**[ \t]*:[ \t]*", "- ", s)
    s = re.sub(r"(?m)^[ \t]*\**[ \t]*TU AS TROUVÉ[ \t]*\**[ \t]*:[ \t]*", "Tu trouves : ", s)

    def low(m):
        ln = m.group(0)
        if ln.lstrip().startswith(("▓▓", "QUE FAIS", "#", "SCÈNE")) or len(re.findall(r"[a-zà-ÿ]", ln)) > 0:
            return ln
        t = ln.strip().lower()
        return ln[:len(ln) - len(ln.lstrip())] + t[:1].upper() + t[1:]
    return re.sub(r"(?m)^[^\n]{30,}$", low, s)


def fr_polish(s: str) -> str:
    s = s.replace("...", "…")
    s = re.sub(r"(\S)[ \t]*([!?;»])", lambda m: m.group(1) + "\u00a0" + m.group(2) if m.group(1) not in "!?\u00a0" else m.group(0), s)
    s = re.sub(r"«[ \t]*", "«\u00a0", s)
    s = re.sub(r"\u00a0+", "\u00a0", s)
    s = re.sub(r"(?m)^\s*\**\s*Que fais-tu\s*\u00a0?\?\s*\**\s*$", "QUE FAIS-TU ?", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\bscrutines\b", "scrutes", s)
    s = re.sub(r"\b([TtSsMm])a ([aeiouéèêâîôû][a-zà-ÿ]+)", lambda m: m.group(1) + "on " + m.group(2), s)  # « ta épée » → « ton épée »
    return s


def strip_status(ans: str) -> str:
    """Retire un bloc d'état recopié par le modèle (Padawan affiche le sien)."""
    a = re.sub(r"```[a-z]*\s*\n?\s*▓▓[\s\S]*?(```|$)", "", ans or "")
    a = re.sub(r"(?m)^\s*▓▓[^\n]*\n(?:[ \t]*[A-ZÀ-ÜÉÈ][^\n:]{1,24}:[^\n]*\n?)+", "", a)
    keys = (r"QUÊTE|QUETE|INVENTAIRE|HP|PV|CAPS|LIEU|NIV|XP|FAIM|SOIF|RAD|MANA|OR|ÉTAPE|ÉCUSSONS|SALLE|ÉTAGE|STATS|SPECIAL|"
            r"NOM|CLASSE|COQUE|CARBURANT|OXYGÈNE|CRÉDITS|SANTÉ|NERFS|PIASTRES|INDICES|PISTE|ENDURANCE|HABILETÉ|ADVERSAIRE|ÉTAT")
    a = re.sub(r"(?m)^[ \t]*\**[ \t]*(?:" + keys + r")(?:[ \t]+[A-ZÀ-Ü]+)?[ \t]*\**[ \t]*:[^\n]*\n?", "", a)  # lignes d'état recopiées
    return re.sub(r"\n{3,}", "\n\n", a)


# ─────────────────────────────── affichage des faits (bureau et Web) ───────────────────────────────
_CUE = re.compile(r"\s*(?:—\s*)?(?:Raconte|Fais-le|Le combat commence|Annonce|Propose|Révèle|Ne dis pas|Ne résous|décris|"
                  r"Décris|ne le résous|donne-lui)[^.]*\.?", re.I)


def facts_display(ev: Dict[str, Any]) -> List[str]:
    """Faits du moteur pour l'écran (sans les consignes destinées au narrateur)."""
    out = [ev["roll"]] if ev.get("roll") else []
    for f in ev.get("facts") or []:
        g = _CUE.sub("", f).strip()
        g = re.sub(r"\s*[:—-]\s*$", "", g)
        if g:
            out.append(g)
    return out


# ─────────────────────────────── 🏅 écussons « légers » des jeux qui ont déjà leur moteur (bureau) ───────────────────────────────
OVERLAY = {
    "galaxie_42": [("ov_t10", "🧣 Serviette toujours à portée", "10 tours dans l'espace"),
                   ("ov_t30", "🌌 Vieux loup de l'espace", "30 tours"),
                   ("ov_worlds", "🪐 Touriste du système solaire", "4 mondes visités"),
                   ("ov_mission", "📋 Mission accomplie", "une mission terminée"),
                   ("ov_rich", "💳 Crédit illimité (presque)", "1000 crédits"),
                   ("ov_hull", "🩹 Tenu au tape gris", "coque sous 25 et toujours là")],
    "legende_ecrit": [("ov_t10", "📖 Dix pages écrites", "10 tours de légende"),
                      ("ov_t30", "📚 Un tome complet", "30 tours"),
                      ("ov_worlds", "🧭 Trois royaumes", "3 royaumes visités"),
                      ("ov_mission", "⚔ Quête accomplie", "une quête terminée"),
                      ("ov_rich", "👑 Bourse de seigneur", "60 pièces d'or"),
                      ("ov_friend", "🤝 Compagnon de route", "un compagnon rejoint ta légende")],
    "polar_1947": [("ov_t10", "🌃 Nuit blanche", "10 tours d'enquête"),
                   ("ov_worlds", "🚋 Abonné du tramway", "4 quartiers visités"),
                   ("ov_clue", "🔎 Premier indice", "une note au dossier"),
                   ("ov_clue3", "🗂 Dossier en béton", "3 notes au dossier"),
                   ("ov_rich", "💵 Poche pleine", "30 piastres")],
}


def overlay_badges(gid: str, st: Dict[str, Any]) -> List[str]:
    """Écussons des jeux qui ont déjà leur moteur (Galaxie, Légende, Polar au bureau) : lus dans l'état, sans rien changer."""
    if gid not in OVERLAY:
        return []
    d = status_dict(st.get("status", ""))
    got = st.setdefault("av_ov", [])
    seen = st.setdefault("av_seen", [])
    w = d.get({"galaxie_42": "PLANÈTE", "legende_ecrit": "ROYAUME", "polar_1947": "QUARTIER"}[gid], "").strip()
    if w and w not in seen:
        seen.append(w)
        del seen[:-40]
    turn = int(st.get("turn") or 0)
    money_k = {"galaxie_42": ("CRÉDITS", 1000), "legende_ecrit": ("OR", 60), "polar_1947": ("PIASTRES", 30)}[gid]
    blob = fold(d.get("MISSIONS", "") + " " + d.get("JOURNAL", "") + " " + json.dumps(st.get("missions") or [], ensure_ascii=False)
                + " " + json.dumps((st.get("lg") or {}).get("quests") or [], ensure_ascii=False))
    notes = len((st.get("pl") or {}).get("notes") or [])
    hull = _int(d.get("COQUE", "100"), 100)
    tests = {"ov_t10": turn >= 10, "ov_t30": turn >= 30, "ov_worlds": len(seen) >= (3 if gid == "legende_ecrit" else 4),
             "ov_mission": "terminee" in blob, "ov_rich": _int(d.get(money_k[0], "0")) >= money_k[1],
             "ov_hull": 0 < hull <= 25, "ov_friend": fold(d.get("COMPAGNONS", "aucun")) not in ("", "aucun", "aucune", "personne"),
             "ov_clue": notes >= 1, "ov_clue3": notes >= 3}
    new = []
    for code, name, desc in OVERLAY[gid]:
        if code not in got and tests.get(code):
            got.append(code)
            new.append(f"{name} — {desc}")
    return new


# ─────────────────────────────── entrée commune (Web) ───────────────────────────────
def run(inp: Dict[str, Any]) -> Dict[str, Any]:
    try:
        op = inp.get("op", "pre")
        gid = inp.get("gid", "")
        if gid not in GAMES:
            return {"ok": False, "error": "jeu inconnu"}
        av = inp.get("av") or None
        if inp.get("av_json"):  # v43.0 : la feuille voyage en texte JSON (PHP change {} vide en [])
            av = json.loads(inp["av_json"])
        if op == "pre":
            if not av:
                av = new_sheet(gid, inp.get("status", ""), inp.get("hero", ""), turn=0 if inp.get("first") else int(inp.get("turn") or 0),
                               special=inp.get("special", ""), case=inp.get("case"), culprit=inp.get("culprit", ""))
                ev = start_event(av) if (inp.get("first") or not inp.get("text")) else resolve(av, inp.get("text", ""))
                if not inp.get("first") and ev["kind"] != "journal":
                    ev["facts"].insert(0, start_event(av)["facts"][0])
            elif inp.get("first"):
                ev = start_event(av)
            else:
                ev = resolve(av, inp.get("text", ""))
            instant = not ev["narrate"]
            return {"ok": True, "av": av, "av_json": json.dumps(av, ensure_ascii=False), "ev": ev, "status": status_text(av),
                    "prompt": prompt_block(av, ev, "" if ev["kind"] == "start" else inp.get("text", "")),
                    "term": "\n".join(facts_display(ev)), "badges": ev.get("badges") or [], "kind": ev.get("kind", ""), "roll": ev.get("roll") or "",
                    "choices": merge_choices(av, inp.get("prev_choices") or []) if instant else [],
                    "system_add": engine_rules() + lang_rules(av["hero"], gid)}
        if op == "post":
            story = tu_filter(strip_status(inp.get("story", "")), av.get("hero", ""))
            a = after_reply(av, story, inp.get("title", ""))
            return {"ok": True, "av": av, "av_json": json.dumps(av, ensure_ascii=False), "story": story, "status": status_text(av),
                    "choices": merge_choices(av, inp.get("choices") or []), "gained": a["gained"]}
        if op == "filter":
            return {"ok": True, "story": tu_filter(inp.get("story", ""), inp.get("hero", ""))}
        return {"ok": False, "error": "op inconnue"}
    except Exception as e:
        return {"ok": False, "error": f"moteur : {type(e).__name__}: {e}"[:200]}


def main(argv: List[str]) -> int:
    with open(argv[1], encoding="utf-8") as f:
        inp = json.load(f)
    res = run(inp)
    with open(argv[2], "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
