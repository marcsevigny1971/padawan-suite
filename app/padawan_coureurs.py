# -*- coding: utf-8 -*-
"""Coureurs d'étoiles — la Traite du Fleuve galactique (jeu original de Padawan, v42.0).

Inspiré de l'esprit des jeux de commerce spatial des BBS des années 90, à notre sauce québécoise :
secteurs aux noms d'ici, comptoirs qui achètent et vendent trois marchandises, prix qui bougent,
Quai-Étoile (chantier et magasin), planètes à coloniser, Carcajous et Grippe-Sous, classement des fortunes.

Moteur DÉTERMINISTE : tous les chiffres sont tenus ici (graine + compteur de tirages dans l'état).
Le modèle de langue ne fait que raconter et jouer les personnages ; il ne change aucun chiffre.
Aucune dépendance (bibliothèque standard seulement) : le même fichier sert au bureau et à padawan.php.
"""
import json
import random
import sys
from typing import Any, Dict, List, Optional, Tuple

VERSION = 1
GOODS = ("min", "den", "qui")
GOOD_NAME = {"min": "Minerai du Bouclier", "den": "Denrées de la Beauce", "qui": "Quincaillerie"}
GOOD_SHORT = {"min": "Minerai", "den": "Denrées", "qui": "Quincaillerie"}
GOOD_ICON = {"min": "⛏", "den": "🍁", "qui": "🔧"}
GOOD_EN = {"min": "crates of raw blue ore", "den": "barrels of maple syrup and crates of food", "qui": "crates of tools and machine parts"}
BASE = {"min": 24, "den": 38, "qui": 62}
SHIPS = [
    {"id": "canot", "name": "Canot d'écorce stellaire", "holds": 20, "fmax": 60, "hull": 100, "price": 0, "flee": 60,
     "en": "birch-bark canoe spaceship"},
    {"id": "goelette", "name": "Goélette Saint-Laurent", "holds": 45, "fmax": 180, "hull": 150, "price": 16000, "flee": 50,
     "en": "solar-sail schooner spaceship"},
    {"id": "brise", "name": "Brise-glace Manic-5", "holds": 80, "fmax": 400, "hull": 250, "price": 60000, "flee": 38,
     "en": "red icebreaker freighter spaceship"},
]
DAYS = 12            # une saison de traite (≈ 1 à 3 soirées)
TURNS_PER_DAY = 25   # sauts par jour
N_SECT = 36
DOCK = 1
PLACES = [
    "Quai-Étoile de Sol-Laurent", "Kamouraska-Prime", "Rimouski du Centaure", "Val-d'Or Stellaire", "Sept-Îles Orbital",
    "Chibougamau-3", "Tadoussac IX", "Trois-Pistoles du Cygne", "Baie-Comeau Nébuleuse", "Matane-sur-Vega",
    "Natashquan Lointain", "Tête-à-la-Baleine", "Nicolet-Andromède", "Rivière-du-Loup Boréal", "Gaspé Prime",
    "Manicouagan Cratère", "Saint-Glinglin-des-Astres", "Anticosti Profond", "Kuujjuaq Polaire", "Percé-l'Anneau",
    "Rouyn-Noranda Ferreux", "Lotbinière Céleste", "Mistassini-Delta", "Saguenay Abyssal", "Charlevoix-Comète",
    "Sainte-Flavie des Étoiles", "Les Escoumins Lumineux", "Fermont-de-Fer", "Havre-Saint-Pierre Bleu", "Beauce-Orion",
    "Magog-Nébuleuse", "Pohénégamook Mystère", "Saint-Louis-du-Ha! Ha!", "Témiscamingue Sombre", "Lac-Etchemin Gelé",
    "Bout-du-Monde",
]
TRADERS = [  # marchands des comptoirs (personnalités pour le narrateur)
    ("Ti-Gus Beaulieu", "jasant, vend son minerai comme si c'était de l'or, raconte toujours la même histoire de pêche"),
    ("La Veuve Pelletier", "sèche, honnête, compte ses piastres deux fois, a un faible pour les beaux parleurs"),
    ("Le Gros Bob de Sept-Îles", "énorme, rieur, négocie en mangeant une poutine, déteste les Carcajous"),
    ("Ginette « la Comète » Lachance", "ancienne pilote de course, parle vite, tutoie tout le monde"),
    ("Les frères Gagnon", "deux jumeaux qui se contredisent sans arrêt"),
    ("Sœur Marie-Galaxie", "religieuse comptable redoutable, bénit chaque transaction"),
    ("Ti-Loup Bouchard", "jeune, nerveux, fan de vieux modems, parle en codes ATDT"),
    ("Madame Thibodeau", "grand-mère commerçante, offre du sucre à la crème, marchande sans pitié"),
    ("Réal « Calcul » Côté", "ancien comptable du gouvernement, cite des chiffres inutiles"),
]
RIVALS = ["Ti-Gus Beaulieu", "La Veuve Pelletier", "Le Gros Bob de Sept-Îles", "Ginette « la Comète » Lachance",
          "Les frères Gagnon"]
PLANETS = [  # nom, spécialité, image
    ("Saint-Glinglin", "den", "lush green planet, maple forests"),
    ("Nouvelle-Kamouraska", "den", "farm planet, golden wheat fields, red barns"),
    ("Mont-Orignal", "min", "rocky blue mining planet, moose shaped mountains"),
    ("Poutinia", "qui", "industrial planet, glowing factories"),
    ("Terre-de-Baffin", "min", "frozen white ice planet, mining domes"),
    ("Île-aux-Grues-Prime", "qui", "small ocean planet, floating workshops"),
]
ENEMIES = {
    "carcajous": ("Les Carcajous de l'Anneau", "pirates en vestes de cuir, motos spatiales, chef : Big Ti-Carcajou",
                  "space pirates in leather jackets, space motorcycles"),
    "grippe": ("Les Grippe-Sous", "extraterrestres marchands, oreilles immenses, exigent un « péage de courtoisie »",
               "big-eared alien merchants in golden robes, gaudy golden spaceship"),
    "ambulant": ("Un marchand ambulant", "cousin de Ti-Gus, vend à rabais depuis sa roulotte spatiale",
                 "friendly trader in a small space camper van, cargo crates"),
}

NEWS = {  # 📰 Le Courrier du Fleuve : un événement de marché par jour (↑ : un comptoir qui ACHÈTE paie plus ; ↓ : un comptoir qui VEND brade)
    ("den", 1): "Pénurie de sirop d'érable à {p} : les Denrées de la Beauce s'y paient à prix d'or !",
    ("den", 0): "Récolte record en Beauce galactique : Denrées bradées à {p} !",
    ("min", 1): "Grand chantier de la Baie-James orbitale : {p} s'arrache le Minerai du Bouclier !",
    ("min", 0): "Éboulis géant sur {p} : le Minerai s'y donne presque !",
    ("qui", 1): "Tempête solaire : à {p}, tout le monde veut de la Quincaillerie pour réparer ses antennes !",
    ("qui", 0): "Liquidation totale du Rona-Sidéral de {p} : Quincaillerie en solde !",
}
NEWS_MULT = {1: 1.45, 0: 0.62}
WORM_NAME = "Tadoussac IX"   # 🌀 le Trou de ver de Tadoussac : un saut vers l'inconnu
BADGES = [  # 🏅 écussons de la Chambre de commerce du Fleuve (prime de 300 cr chacun)
    ("flair", "Flair de Kamouraska", "une vente avec plus de 1 000 cr de marge"),
    ("carcajou", "Chasseur·e de Carcajous", "une première victoire au combat"),
    ("pionnier", "Pionnier·e des étoiles", "une colonie fondée"),
    ("capitaine", "Capitaine au long cours", "un vaisseau plus gros"),
    ("livreur", "Livreur·se de confiance", "un contrat de Madame Thibodeau livré"),
    ("tadoussac", "Baleine de Tadoussac", "un plongeon dans le trou de ver"),
    ("fortune", "Piastres plein les poches", "une fortune de 50 000 cr"),
    ("tete", "Tête du palmarès", "la 1re place du palmarès"),
]
BADGE_BONUS = 300


# ───────────────────────── outils ─────────────────────────
def _rng(st: Dict[str, Any]) -> random.Random:
    st["ticks"] = int(st.get("ticks", 0)) + 1
    return random.Random(f"{st['seed']}:{st['ticks']}")


def cr(n: float) -> str:
    return f"{int(round(n)):,}".replace(",", " ") + " cr"


def ship(st) -> Dict[str, Any]:
    return next((s for s in SHIPS if s["id"] == st["ship"]), SHIPS[0])


def cargo_used(st) -> int:
    return sum(st["cargo"].values()) + int(st.get("colons", 0))


def holds_free(st) -> int:
    return max(0, ship(st)["holds"] - cargo_used(st))


def sect(st, n: int) -> Dict[str, Any]:
    return st["map"][str(n)]


def port_price(st, n: int, g: str) -> int:
    p = sect(st, n).get("port")
    if not p:
        return 0
    cap = p["cap"][g]
    lvl = p["lvl"][g] / float(cap) if cap else 0
    mood = p.get("mood", {}).get(g, 1.0)
    if p["cls"][GOODS.index(g)] == "S":  # le comptoir VEND : moins cher quand il en a plein
        f = 0.62 + 0.45 * (1 - lvl)
    else:                                # le comptoir ACHÈTE : plus cher quand il en veut beaucoup
        f = 1.05 + 0.50 * lvl
    f *= mood * (1.0 + 0.05 * p.get("vexed", 0)) if p["cls"][GOODS.index(g)] == "S" else mood * (1.0 - 0.05 * p.get("vexed", 0))
    f *= p.get("news", {}).get(g, 1.0)  # 📰 événement du jour
    return max(3, int(round(BASE[g] * f)))


def net_worth(st) -> int:
    v = st["credits"] + sum(st["cargo"][g] * BASE[g] for g in GOODS) + st["fighters"] * 25 + int(ship(st)["price"] * 0.6)
    for n, s in st["map"].items():
        pl = s.get("planet")
        if pl and pl.get("owner") == "moi":
            v += pl["colons"] * 40 + sum(pl["stock"][g] * BASE[g] for g in GOODS)
    return int(v)


def path_to(st, a: int, b: int) -> List[int]:
    prev = {a: None}
    q = [a]
    while q:
        x = q.pop(0)
        if x == b:
            break
        for y in sect(st, x)["warps"]:
            if y not in prev:
                prev[y] = x
                q.append(y)
    if b not in prev:
        return []
    out = [b]
    while prev[out[-1]] is not None:
        out.append(prev[out[-1]])
    return list(reversed(out))[1:]


# ───────────────────────── nouvelle partie ─────────────────────────
CAPTAINS = [
    {"label": "La Marchande de Kamouraska", "desc": "fine négociatrice, départ avec plus de crédits",
     "name": "Marc", "credits": 9000, "fighters": 10, "haggle": 2},
    {"label": "Le Pilote de brousse de Chibougamau", "desc": "fuit comme un lièvre, départ avec plus de chasseurs",
     "name": "Réjean", "credits": 6000, "fighters": 40, "haggle": 0},
    {"label": "L'Ingénieure de la Manic", "desc": "soute agrandie (+6) et coque renforcée",
     "name": "Mélanie", "credits": 6500, "fighters": 20, "haggle": 1, "holds": 6},
]


def new_game(seed: int, name: str, n: int = 1) -> Dict[str, Any]:
    cap = CAPTAINS[max(0, min(len(CAPTAINS) - 1, n - 1))]
    r = random.Random(f"{seed}:map")
    order = list(range(2, N_SECT + 1))
    r.shuffle(order)
    m: Dict[str, Any] = {}
    names = PLACES[1:]
    r.shuffle(names)
    for i in range(1, N_SECT + 1):
        m[str(i)] = {"name": PLACES[0] if i == DOCK else names[(i - 2) % len(names)], "warps": [], "danger": 0}
    ring = [DOCK] + order
    for i, a in enumerate(ring):  # anneau (tout est relié) + raccourcis
        b = ring[(i + 1) % len(ring)]
        m[str(a)]["warps"].append(b)
        m[str(b)]["warps"].append(a)
    for _ in range(N_SECT // 2):
        a, b = r.sample(range(1, N_SECT + 1), 2)
        if b not in m[str(a)]["warps"] and len(m[str(a)]["warps"]) < 4 and len(m[str(b)]["warps"]) < 4:
            m[str(a)]["warps"].append(b)
            m[str(b)]["warps"].append(a)
    classes = ["BBS", "BSB", "SBB", "SSB", "SBS", "BSS"]
    for i in range(2, N_SECT + 1):
        s = m[str(i)]
        s["danger"] = r.choice((0, 0, 1, 1, 2, 3))
        if r.random() < 0.66:
            cls = r.choice(classes)
            capd = {g: r.randint(1400, 3200) for g in GOODS}
            s["port"] = {"cls": cls, "cap": capd, "lvl": {g: int(capd[g] * r.uniform(0.45, 0.95)) for g in GOODS},
                         "mood": {g: 1.0 for g in GOODS}, "trader": r.randrange(len(TRADERS)), "vexed": 0}
    free = [i for i in range(3, N_SECT + 1)]
    r.shuffle(free)
    for k, (pn, spec, _en) in enumerate(PLANETS):
        m[str(free[k])]["planet"] = {"name": pn, "spec": spec, "owner": "", "colons": 0, "stock": {g: 0 for g in GOODS}}
    # le Quai-Étoile vend un peu de tout (comptoir de départ, prix « de ville »)
    m[str(DOCK)]["port"] = {"cls": "SBS", "cap": {g: 2000 for g in GOODS}, "lvl": {g: 1200 for g in GOODS},
                            "mood": {g: 1.08 for g in GOODS}, "trader": 5, "vexed": 0}
    for w in m.values():
        w["warps"] = sorted(set(w["warps"]))
    st = {"v": VERSION, "seed": int(seed), "ticks": 0, "name": (name or cap["name"])[:30], "profile": cap["label"],
          "haggle": cap.get("haggle", 0), "ship": "canot", "extra_holds": cap.get("holds", 0),
          "credits": cap["credits"], "cargo": {g: 0 for g in GOODS}, "colons": 0, "fighters": cap["fighters"],
          "hull": SHIPS[0]["hull"] + (20 if cap.get("holds") else 0), "day": 1, "turns": TURNS_PER_DAY, "sector": DOCK,
          "map": m, "known": [DOCK], "menu": "main", "enc": None, "bonus": 0, "haggled": [], "over": False,
          "rivals": {nm: 11000 + random.Random(f"{seed}:{nm}").randint(0, 9000) for nm in RIVALS},
          "start_worth": 0, "kills": 0, "trades": 0, "profit": 0, "log": []}
    st["start_worth"] = net_worth(st)
    st["worm"] = next(int(k) for k, x in m.items() if x["name"] == WORM_NAME)
    st["badges"], st["contract"], st["contracts_done"], st["best_sale"], st["rumor_day"] = [], None, 0, 0, 0
    r2 = random.Random(f"{seed}:jour1")
    _news(st, r2)
    _offer(st, r2)
    return st


def _news(st, r: random.Random) -> None:
    """📰 Le Courrier du Fleuve : un comptoir a une nouvelle (prix ↑ ou ↓ sur une marchandise) pour la journée."""
    for s in st["map"].values():
        if s.get("port"):
            s["port"].pop("news", None)
    cand = []
    for k, s in st["map"].items():
        p = s.get("port")
        if not p or int(k) == DOCK:
            continue
        for i, g in enumerate(GOODS):
            cand.append((int(k), g, 1 if p["cls"][i] == "B" else 0))
    if not cand:
        st["news"] = None
        return
    n, g, up = r.choice(cand)
    sect(st, n)["port"]["news"] = {g: NEWS_MULT[up]}
    st["news"] = {"sector": n, "good": g, "up": up, "day": st["day"],
                  "text": NEWS[(g, up)].format(p=f"{sect(st, n)['name']} (secteur {n})")}


def _offer(st, r: random.Random) -> None:
    """📜 Contrat proposé par Madame Thibodeau à la Taverne : livrer une marchandise à un comptoir avant une date."""
    opts = []
    for k, s in st["map"].items():
        p = s.get("port")
        if not p or int(k) == DOCK:
            continue
        d = len(path_to(st, DOCK, int(k)))
        if 2 <= d <= 7:
            opts += [(int(k), g, d) for i, g in enumerate(GOODS) if p["cls"][i] == "B"]
    if not opts or st["day"] >= DAYS:
        st["offer"] = None
        return
    n, g, d = r.choice(opts)
    q = max(8, min(_holds_max(st), r.randint(12, 40)))
    st["offer"] = {"good": g, "qty": q, "to": n, "due": min(DAYS, st["day"] + r.randint(2, 3)),
                   "reward": int(q * BASE[g] * 0.75 + 220 * d)}


def contract_label(c: Dict[str, Any]) -> str:
    return f"{c['qty']} {GOOD_ICON[c['good']]} {GOOD_SHORT[c['good']]} → secteur {c['to']} avant la fin du jour {c['due']} (+{cr(c['reward'])})"


def _badges(st) -> List[str]:
    """🏅 Écussons gagnés depuis le dernier tour (chacun une seule fois, prime de 300 cr)."""
    have = st.setdefault("badges", [])
    rk = ranking(st)
    got = {"flair": st.get("best_sale", 0) >= 1000, "carcajou": st.get("kills", 0) >= 1,
           "pionnier": any(x.get("planet", {}).get("owner") == "moi" for x in st["map"].values()),
           "capitaine": st.get("ship") != "canot", "livreur": st.get("contracts_done", 0) >= 1,
           "tadoussac": bool(st.get("worm_used")), "fortune": net_worth(st) >= 50000,
           "tete": bool(rk) and rk[0][0] == st["name"] and st.get("day", 1) >= 2}
    out = []
    for bid, nm, why in BADGES:
        if got.get(bid) and bid not in have:
            have.append(bid)
            st["credits"] += BADGE_BONUS
            out.append(f"🏅 ÉCUSSON « {nm} » ({why}) : prime de la Chambre de commerce du Fleuve +{cr(BADGE_BONUS)}.")
    return out


def _holds_max(st) -> int:
    return ship(st)["holds"] + int(st.get("extra_holds", 0))


# soute : on tient compte du bonus de l'ingénieure
def holds_free2(st) -> int:
    return max(0, _holds_max(st) - cargo_used(st))


# ───────────────────────── écrans ─────────────────────────
def port_label(st, n: int) -> str:
    s = sect(st, n)
    bits = []
    if n == DOCK:
        bits.append("🛠 Quai-Étoile")
    if s.get("port") and (n in st["known"]):
        bits.append("comptoir " + s["port"]["cls"])
    if s.get("planet") and (n in st["known"]):
        bits.append("🪐 " + s["planet"]["name"])
    if n == st.get("worm") and n in st["known"]:
        bits.append("🌀 trou de ver")
    if n not in st["known"]:
        bits.append("inconnu")
    return " · ".join(bits)


def status_text(st) -> str:
    sh = ship(st)
    s = sect(st, st["sector"])
    c = st["cargo"]
    rank = ranking(st)
    me = next(i for i, (nm, _v) in enumerate(rank, 1) if nm == st["name"])
    lines = [
        "▓▓ TERMINAL DE TRAITE ▓▓",
        f"NOM: {st['name']} | VAISSEAU: {sh['name']}",
        f"CRÉDITS: {cr(st['credits'])} | FORTUNE: {cr(net_worth(st))} | RANG: {me}/{len(rank)}",
        f"JOUR: {min(st['day'], DAYS)}/{DAYS} | SAUTS: {st['turns'] if st['day'] <= DAYS else 0}/{TURNS_PER_DAY}",
        f"COQUE: {st['hull']}/{sh['hull'] + (20 if st.get('extra_holds') else 0)} | CHASSEURS: {st['fighters']}/{sh['fmax']}",
        f"SOUTE: {cargo_used(st)}/{_holds_max(st)} — ⛏ {c['min']} · 🍁 {c['den']} · 🔧 {c['qui']}"
        + (f" · 👪 {st['colons']} colons" if st.get("colons") else ""),
        f"LIEU: Secteur {st['sector']} — {s['name']}",
        "VOISINS: " + ", ".join(str(w) for w in s["warps"]),
    ]
    pl = [x["planet"]["name"] for x in st["map"].values() if x.get("planet", {}).get("owner") == "moi"]
    if pl:
        lines.append("PLANÈTES: " + ", ".join(pl))
    nw = st.get("news")
    if nw:
        lines.append(f"COURRIER: secteur {nw['sector']} · {GOOD_ICON[nw['good']]} {GOOD_SHORT[nw['good']]} "
                     + ("↑ s'y vend cher" if nw["up"] else "↓ s'y achète à rabais"))
    if st.get("contract"):
        lines.append("CONTRAT: " + contract_label(st["contract"]))
    if st.get("badges"):
        lines.append(f"ÉCUSSONS: {len(st['badges'])}/{len(BADGES)}")
    return "\n".join(lines)


def port_report(st, n: Optional[int] = None) -> str:
    n = st["sector"] if n is None else n
    p = sect(st, n).get("port")
    if not p:
        return "Pas de comptoir dans ce secteur."
    out = [f"COMPTOIR DU SECTEUR {n} — classe {p['cls']} (B = achète, S = vend) · marchand : {TRADERS[p['trader']][0]}"]
    for i, g in enumerate(GOODS):
        verb = "VEND  " if p["cls"][i] == "S" else "ACHÈTE"
        out.append(f"  {GOOD_ICON[g]} {GOOD_SHORT[g]:<13} {verb} {port_price(st, n, g):>3} cr · réserve {p['lvl'][g]}/{p['cap'][g]}"
                   + ("  📰 NOUVELLE DU JOUR !" if g in p.get("news", {}) else ""))
    return "\n".join(out)


def scan_report(st) -> str:
    s = sect(st, st["sector"])
    out = [f"📡 SCANNER — voisins du secteur {st['sector']}"]
    for w in s["warps"]:
        x = sect(st, w)
        if w not in st["known"]:
            st["known"].append(w)
        dang = ["calme", "quelques débris", "traces de Carcajous", "zone chaude !"][x["danger"]]
        bit = []
        if x.get("port"):
            p = x["port"]
            deals = [f"{GOOD_ICON[g]}{'S' if p['cls'][i] == 'S' else 'B'}{port_price(st, w, g)}" for i, g in enumerate(GOODS)]
            bit.append("comptoir " + p["cls"] + " (" + " ".join(deals) + ")")
        if x.get("planet"):
            o = x["planet"]["owner"]
            bit.append(f"🪐 {x['planet']['name']} ({'à toi' if o == 'moi' else 'libre'})")
        if w == DOCK:
            bit.append("🛠 Quai-Étoile")
        if w == st.get("worm"):
            bit.append("🌀 trou de ver")
        if x.get("port", {}).get("news"):
            bit.append("📰")
        out.append(f"  → {w:>2} · {x['name']} : " + (", ".join(bit) if bit else "vide") + f" · {dang}")
    return "\n".join(out)


def ranking(st) -> List[Tuple[str, int]]:
    r = [(nm, int(v)) for nm, v in st["rivals"].items()] + [(st["name"], net_worth(st))]
    return sorted(r, key=lambda x: -x[1])


def ranking_report(st) -> str:
    out = ["🏆 PALMARÈS DES COUREURS D'ÉTOILES — " + (f"jour {st['day']}/{DAYS}" if st["day"] <= DAYS else "SAISON TERMINÉE")]
    for i, (nm, v) in enumerate(ranking(st), 1):
        me = " ◀ TOI" if nm == st["name"] else ""
        out.append(f"  {i}. {nm} — {cr(v)}{me}")
    gain = net_worth(st) - st["start_worth"]
    out.append(f"  Profit depuis le départ : {'+' if gain >= 0 else ''}{cr(gain)} · échanges : {st['trades']} · Carcajous chassés : {st['kills']}")
    have = st.get("badges", [])
    out.append(f"  🏅 Écussons {len(have)}/{len(BADGES)} : " + (", ".join(nm for bid, nm, _w in BADGES if bid in have) or "aucun encore"))
    nxt = [f"{nm} ({w})" for bid, nm, w in BADGES if bid not in have][:2]
    if nxt:
        out.append("  À décrocher : " + " · ".join(nxt))
    return "\n".join(out)


# ───────────────────────── choix (menus) ─────────────────────────
def choices(st) -> List[Tuple[str, str]]:
    """(code, libellé) — 8 au plus. Le code est ce que le moteur exécute."""
    if st.get("over"):
        return [("new", "🔄 Nouvelle saison de traite"), ("rank", "🏆 Voir le palmarès final")]
    if st.get("enc"):
        e = st["enc"]
        if e["kind"] == "ambulant":
            g = e["good"]
            return [("enc_buy", f"🤝 Acheter {e['qty']} {GOOD_ICON[g]} {GOOD_SHORT[g]} à {e['price']} cr"),
                    ("enc_no", "🙅 Décliner poliment")]
        out = [("enc_fight", f"⚔ Combattre ({st['fighters']} chasseurs contre {e['force']}, ≈ {win_chance(st)} % de victoire)"),
               ("enc_flee", f"🏃 Fuir (≈ {flee_chance(st)} %)")]
        if e["kind"] == "grippe":
            out.append(("enc_pay", f"💰 Payer le « péage de courtoisie » ({cr(e['toll'])})"))
        else:
            out.append(("enc_pay", f"🎁 Négocier : céder {e['toll_pct']} % de la cargaison"))
        return out
    n = st["sector"]
    s = sect(st, n)
    m = st.get("menu", "main")
    if m == "trade" and s.get("port"):
        out = []
        p = s["port"]
        for i, g in enumerate(GOODS):
            pr = port_price(st, n, g)
            if p["cls"][i] == "S":
                q = min(holds_free2(st), st["credits"] // max(1, pr), p["lvl"][g])
                if q > 0:
                    out.append((f"buy:{g}:{q}", f"🛒 Acheter {q} {GOOD_ICON[g]} {GOOD_SHORT[g]} à {pr} cr ({cr(q * pr)})"))
            else:
                q = min(st["cargo"][g], p["lvl"][g])
                if q > 0:
                    out.append((f"sell:{g}:{q}", f"💵 Vendre {q} {GOOD_ICON[g]} {GOOD_SHORT[g]} à {pr} cr ({cr(q * pr)})"))
        c = st.get("contract")
        if c and c["to"] == n and st["cargo"][c["good"]] >= c["qty"]:
            out.insert(0, ("deliver", f"📜 Livrer le contrat ({c['qty']} {GOOD_ICON[c['good']]} {GOOD_SHORT[c['good']]}, +{cr(c['reward'])})"))
        if n not in st.get("haggled", []):
            out.append(("haggle", f"🗣 Marchander avec {TRADERS[p['trader']][0]}"))
        out.append(("menu:main", "↩ Retour"))
        return out[:8]
    if m == "move":
        out = [(f"go:{w}", f"🧭 → Secteur {w} · {sect(st, w)['name']}" + (f" ({port_label(st, w)})" if port_label(st, w) else ""))
               for w in s["warps"]]
        if n == st.get("worm") and st["turns"] > 0:
            out.append(("worm", "🌀 Plonger dans le Trou de ver de Tadoussac (destination inconnue)"))
        out.append(("menu:main", "↩ Retour"))
        return out[:8]
    if m == "dock" and n == DOCK:
        sh = ship(st)
        out = []
        room = sh["fmax"] - st["fighters"]
        if room > 0:
            q = min(room, 20, st["credits"] // 60)
            if q > 0:
                out.append((f"fight:{q}", f"🛩 Acheter {q} chasseurs ({cr(q * 60)})"))
        dmg = sh["hull"] + (20 if st.get("extra_holds") else 0) - st["hull"]
        if dmg > 0 and st["credits"] >= 12:
            q = min(dmg, st["credits"] // 12)
            out.append((f"repair:{q}", f"🔧 Réparer la coque (+{q}, {cr(q * 12)})"))
        if holds_free2(st) > 0 and st["credits"] >= 25:
            q = min(10, holds_free2(st), st["credits"] // 25)
            out.append((f"colons:{q}", f"👪 Embarquer {q} colons volontaires ({cr(q * 25)})"))
        i = next(k for k, x in enumerate(SHIPS) if x["id"] == st["ship"])
        if i + 1 < len(SHIPS):
            nx = SHIPS[i + 1]
            cost = nx["price"] - int(sh["price"] * 0.6)
            out.append((f"ship:{nx['id']}", f"🚀 Échanger contre une {nx['name']} ({cr(cost)}, soute {nx['holds']})"
                        + (f" — il te manque {cr(cost - st['credits'])}" if st["credits"] < cost else "")))
        if not st.get("contract") and st.get("offer"):
            out.append(("contract", "📜 Contrat : " + contract_label(st["offer"])))
        if st.get("rumor_day") != st["day"] and st["credits"] >= 20:
            out.append(("rumor", "☕ Rumeurs de la Taverne (café et sucre à la crème, 20 cr)"))
        out.append(("menu:main", "↩ Retour"))
        return out[:8]
    if m == "planet" and s.get("planet"):
        pl = s["planet"]
        out = []
        if pl["owner"] != "moi":
            if st.get("colons"):
                out.append(("colonize", f"🏳 Fonder la colonie de {pl['name']} ({st['colons']} colons)"))
        else:
            if st.get("colons"):
                out.append(("colonize", f"👪 Déposer {st['colons']} colons de plus"))
            tot = sum(pl["stock"].values())
            if tot and holds_free2(st):
                out.append(("harvest", f"📦 Charger la production ({min(tot, holds_free2(st))} unités)"))
        out.append(("menu:main", "↩ Retour"))
        return out
    # menu principal
    out = []
    if st["turns"] > 0:
        if s.get("port"):
            out.append(("menu:trade", "💱 Commercer"))
        out.append(("menu:move", "🧭 Déplacer"))
    if s.get("port"):
        out.append(("port", "🏪 Port (prix du comptoir)"))
    out.append(("scan", "📡 Scanner les secteurs voisins"))
    if n == DOCK:
        out.append(("menu:dock", "🛠 StarDock (Quai-Étoile)"))
    elif st["turns"] > 0:
        pth = path_to(st, n, DOCK)
        out.append((f"go:{pth[0]}", f"🛠 StarDock : cap sur le Quai-Étoile ({len(pth)} saut{'s' if len(pth) > 1 else ''})"))
    if s.get("planet"):
        out.append(("menu:planet", f"🪐 Planète {s['planet']['name']}"))
    out.append(("rank", "🏆 Palmarès"))
    out.append(("sleep", "🌙 Dormir (fin de la journée)" if st["turns"] > 0 else "🌙 Dormir : plus de sauts aujourd'hui"))
    return out[:8]


def win_chance(st) -> int:
    F, E = st["fighters"], (st.get("enc") or {}).get("force", 0)
    return int(round(100 * ((F / float(F + E)) ** 0.85 if F + E else 0)))


def flee_chance(st) -> int:
    e = st.get("enc") or {}
    base = ship(st)["flee"] + (15 if st.get("profile", "").startswith("Le Pilote") else 0)
    return max(10, min(90, base - int(e.get("force", 0) / 8)))


# ───────────────────────── actions ─────────────────────────
def _tick_prices(st, r: random.Random, big: bool = False) -> None:
    for s in st["map"].values():
        p = s.get("port")
        if not p:
            continue
        for g in GOODS:
            amp = 0.06 if big else 0.012
            p["mood"][g] = max(0.8, min(1.25, p["mood"][g] * (1 + r.uniform(-amp, amp))))
            if big:  # la nuit, les comptoirs se réapprovisionnent / retrouvent leur demande
                p["lvl"][g] = min(p["cap"][g], p["lvl"][g] + int(p["cap"][g] * r.uniform(0.08, 0.16)))
        if big:
            p["vexed"] = 0


def _encounter(st, r: random.Random) -> Optional[Dict[str, Any]]:
    s = sect(st, st["sector"])
    if st["sector"] == DOCK:
        return None
    cargo_v = sum(st["cargo"][g] * BASE[g] for g in GOODS)
    p = 0.07 + 0.04 * s["danger"] + min(0.08, cargo_v / 40000.0)
    if r.random() > p:
        return None
    k = r.choices(["carcajous", "grippe", "ambulant"], weights=[5 + s["danger"] * 2, 3, 3])[0]
    if k == "ambulant":
        g = r.choice(GOODS)
        q = max(1, min(holds_free2(st), r.randint(8, 25)))
        if holds_free2(st) <= 0:
            return None
        return {"kind": k, "good": g, "qty": q, "price": int(BASE[g] * r.uniform(0.45, 0.6))}
    force = int((12 + 6 * st["day"]) * r.uniform(0.6, 1.4) * (1.6 if k == "grippe" else 1))
    return {"kind": k, "force": force, "toll": max(200, int(st["credits"] * 0.08)), "toll_pct": 30}


IMG_KINDS = ("new", "move", "combat", "enc", "planet", "sleep", "dock")  # une image = une nouvelle scène


def _ev(kind: str, facts: List[str], scene: str, narrate: bool = True, npc: str = "", en: str = "") -> Dict[str, Any]:
    return {"kind": kind, "facts": facts, "scene": scene, "narrate": narrate, "npc": npc, "en": en,
            "img": narrate and kind in IMG_KINDS}


def act(st: Dict[str, Any], code: str) -> Dict[str, Any]:
    """Exécute un code de choix. Retourne un événement (faits chiffrés + décor) ; l'état est modifié sur place."""
    ev = _act(st, code)
    b = _badges(st) if not st.get("over") or code == "sleep" else []
    if b:
        ev["facts"] = ev["facts"] + b
    return ev


def _act(st: Dict[str, Any], code: str) -> Dict[str, Any]:
    r = _rng(st)
    n = st["sector"]
    s = sect(st, n)
    if code.startswith("menu:"):
        st["menu"] = code[5:]
        lab = {"trade": "💱 Le comptoir t'écoute.", "move": "🧭 Où veux-tu sauter ?", "dock": "🛠 Bienvenue au Quai-Étoile.",
               "planet": "🪐 Orbite de la planète.", "main": "Menu principal."}.get(st["menu"], "")
        txt = lab
        if st["menu"] == "trade":
            txt = port_report(st)
        return _ev("menu", [txt], "", narrate=False)
    if code == "port":
        return _ev("info", [port_report(st)], "", narrate=False)
    if code == "scan":
        return _ev("info", [scan_report(st)], "", narrate=False)
    if code == "rank":
        return _ev("info", [ranking_report(st)], "", narrate=False)
    if code == "new":
        return _ev("new", ["Nouvelle saison demandée."], "", narrate=False)
    # ---- rencontres
    if code.startswith("enc_") and st.get("enc"):
        e = st["enc"]
        nm, desc, en = ENEMIES[e["kind"]]
        st["enc"] = None
        st["menu"] = "main"
        scene = f"Secteur {n} — {s['name']} : face à face avec {nm} dans l'espace"
        if code == "enc_buy":
            g, q, pr = e["good"], min(e["qty"], holds_free2(st), st["credits"] // max(1, e["price"])), e["price"]
            st["credits"] -= q * pr
            st["cargo"][g] += q
            return _ev("trade", [f"Achat au marchand ambulant : {q} {GOOD_NAME[g]} à {pr} cr = {cr(q * pr)}."],
                       scene, npc=f"{nm} ({desc})", en=f"{en}, {GOOD_EN[g]}")
        if code == "enc_no":
            return _ev("enc", [f"Tu déclines l'offre de {nm}. Il repart en klaxonnant."], scene, npc=f"{nm} ({desc})", en=en)
        if code == "enc_pay":
            if e["kind"] == "grippe":
                t = min(st["credits"], e["toll"])
                st["credits"] -= t
                return _ev("enc", [f"Tu paies {cr(t)} aux Grippe-Sous. Ils te laissent passer avec un reçu de 4 pages."],
                           scene, npc=f"{nm} ({desc})", en=en)
            lost = {g: int(st["cargo"][g] * e["toll_pct"] / 100) for g in GOODS}
            for g in GOODS:
                st["cargo"][g] -= lost[g]
            ls = ", ".join(f"{lost[g]} {GOOD_SHORT[g]}" for g in GOODS if lost[g]) or "rien (ta soute était vide, ils rient de toi)"
            return _ev("enc", [f"Négociation avec les Carcajous : tu leur cèdes {ls}."], scene, npc=f"{nm} ({desc})", en=en)
        if code == "enc_flee":
            ch = flee_chance(st)
            if r.randint(1, 100) <= ch:
                back = sect(st, n)["warps"]
                dest = r.choice(back)
                st["sector"] = dest
                if dest not in st["known"]:
                    st["known"].append(dest)
                return _ev("enc", [f"Fuite réussie ({ch} %) ! Tu te poses en catastrophe au secteur {dest} ({sect(st, dest)['name']})."],
                           f"Secteur {dest} — {sect(st, dest)['name']} : fuite à toute vitesse", npc=f"{nm} ({desc})", en=en)
            dmg = r.randint(12, 30)
            st["hull"] = max(0, st["hull"] - dmg)
            facts = [f"Fuite ratée ({ch} %) : {nm} t'accrochent. Coque −{dmg}."]
            facts += _hull_check(st)
            return _ev("combat", facts, scene, npc=f"{nm} ({desc})", en=en + ", laser fire")
        # combat
        F, E = st["fighters"], e["force"]
        p_win = (F / float(F + E)) ** 0.85 if F + E else 0
        if r.random() < p_win:
            lost = min(F, int(E * r.uniform(0.25, 0.6)))
            st["fighters"] -= lost
            bounty = int(E * r.uniform(18, 30))
            st["credits"] += bounty
            st["kills"] += 1
            s["danger"] = max(0, s["danger"] - 1)
            return _ev("combat", [f"VICTOIRE contre {nm} ({E} chasseurs) ! Tu perds {lost} chasseurs. Prime de la Sûreté stellaire : +{cr(bounty)}."],
                       scene, npc=f"{nm} ({desc})", en=en + ", space dogfight, explosions")
        lost = F
        st["fighters"] = 0
        dmg = r.randint(25, 55)
        st["hull"] = max(0, st["hull"] - dmg)
        taken = {g: st["cargo"][g] // 2 for g in GOODS}
        for g in GOODS:
            st["cargo"][g] -= taken[g]
        facts = [f"DÉFAITE contre {nm} ({E} chasseurs) : tes {lost} chasseurs sont perdus, coque −{dmg}, ils pillent la moitié de ta soute."]
        facts += _hull_check(st)
        return _ev("combat", facts, scene, npc=f"{nm} ({desc})", en=en + ", space battle, damaged ship")
    # ---- déplacement
    if code.startswith("go:"):
        d = int(code[3:])
        if d not in s["warps"] or st["turns"] <= 0:
            return _ev("info", ["Saut impossible d'ici."], "", narrate=False)
        st["turns"] -= 1
        st["sector"] = d
        st["menu"] = "main"
        if d not in st["known"]:
            st["known"].append(d)
        _tick_prices(st, r)
        x = sect(st, d)
        facts = [f"Saut du secteur {n} au secteur {d} — {x['name']} (1 saut, il en reste {st['turns']})."]
        bits = []
        if x.get("port"):
            bits.append(f"un comptoir de classe {x['port']['cls']} tenu par {TRADERS[x['port']['trader']][0]}")
        if x.get("planet"):
            bits.append(f"la planète {x['planet']['name']} ({'ta colonie' if x['planet']['owner'] == 'moi' else 'libre, à coloniser'})")
        if d == DOCK:
            bits.append("le Quai-Étoile, chantier et magasin des coureurs")
        facts.append("Sur place : " + (", ".join(bits) if bits else "rien que le vide et quelques débris") + ".")
        npc = TRADERS[x["port"]["trader"]][0] + " (" + TRADERS[x["port"]["trader"]][1] + ")" if x.get("port") else ""
        en = "space trading outpost station, cargo cranes, neon signs" if x.get("port") else "empty deep space, drifting debris"
        if x.get("planet"):
            en = next(p[2] for p in PLANETS if p[0] == x["planet"]["name"]) + ", seen from orbit"
        if d == DOCK:
            en = "huge busy space dock shipyard, spaceships under repair"
        e = _encounter(st, r)
        if e:
            st["enc"] = e
            nm, desc, een = ENEMIES[e["kind"]]
            if e["kind"] == "ambulant":
                facts.append(f"RENCONTRE : {nm} ({desc}) t'offre {e['qty']} {GOOD_NAME[e['good']]} à {e['price']} cr l'unité.")
            else:
                facts.append(f"ALERTE : {nm} ({desc}) surgissent avec {e['force']} chasseurs !"
                             + (f" Ils exigent {cr(e['toll'])}." if e["kind"] == "grippe" else ""))
            npc = f"{nm} ({desc})"
            en = een + ", " + en.split(", ")[0]
        return _ev("move", facts, f"Secteur {d} — {x['name']}", npc=npc, en=en)
    # ---- commerce
    if code.startswith(("buy:", "sell:")) and s.get("port"):
        kind, g, q = code.split(":")
        q = int(q)
        p = s["port"]
        pr = port_price(st, n, g)
        if st.get("bonus"):
            pr = int(round(pr * (0.92 if kind == "buy" else 1.08)))
        trader = TRADERS[p["trader"]]
        if kind == "buy":
            q = min(q, holds_free2(st), st["credits"] // max(1, pr), p["lvl"][g])
            if q <= 0:
                return _ev("info", ["Plus de place ou plus de crédits."], "", narrate=False)
            st["credits"] -= q * pr
            st["cargo"][g] += q
            p["lvl"][g] -= q
            st.setdefault("paid", {})[g] = pr
            facts = [f"ACHAT : {q} {GOOD_NAME[g]} à {pr} cr = {cr(q * pr)}. Crédits : {cr(st['credits'])}."]
        else:
            q = min(q, st["cargo"][g], p["lvl"][g])
            if q <= 0:
                return _ev("info", ["Rien à vendre ici."], "", narrate=False)
            st["credits"] += q * pr
            st["cargo"][g] -= q
            p["lvl"][g] -= q
            paid = st.get("paid", {}).get(g, BASE[g])
            gain = (pr - paid) * q
            st["profit"] = st.get("profit", 0) + gain
            st["best_sale"] = max(st.get("best_sale", 0), gain)
            facts = [f"VENTE : {q} {GOOD_NAME[g]} à {pr} cr = {cr(q * pr)} (marge ≈ {'+' if gain >= 0 else ''}{cr(gain)}). "
                     f"Crédits : {cr(st['credits'])}."]
        st["bonus"] = 0
        st["trades"] += 1
        st["menu"] = "trade" if any(c[0].startswith(("buy", "sell")) for c in choices(st)) else "main"
        return _ev("trade", facts, f"Comptoir du secteur {n} — {s['name']}, marchand {trader[0]}",
                   npc=f"{trader[0]} ({trader[1]})", en=f"cluttered space trading post counter, {GOOD_EN[g]}, a merchant")
    if code == "haggle" and s.get("port"):
        p = s["port"]
        trader = TRADERS[p["trader"]]
        st.setdefault("haggled", []).append(n)
        ok = r.randint(1, 10) + st.get("haggle", 0) >= 6
        if ok:
            st["bonus"] = 1
            f = f"Marchandage RÉUSSI avec {trader[0]} : −8 % à l'achat ou +8 % à la vente sur ta PROCHAINE transaction ici."
        else:
            p["vexed"] = 1
            f = f"Marchandage RATÉ : {trader[0]} est vexé·e, prix 5 % moins bons à ce comptoir jusqu'à demain."
        st["menu"] = "trade"
        return _ev("haggle", [f], f"Comptoir du secteur {n} — {s['name']}", npc=f"{trader[0]} ({trader[1]})",
                   en="space trading post counter, two merchants haggling")
    # ---- Quai-Étoile
    if n == DOCK and code.startswith(("fight:", "repair:", "colons:", "ship:")):
        k, v = code.split(":")
        sh = ship(st)
        if k == "fight":
            q = min(int(v), sh["fmax"] - st["fighters"], st["credits"] // 60)
            st["credits"] -= q * 60
            st["fighters"] += q
            f = f"Achat de {q} chasseurs ({cr(q * 60)}). Escadrille : {st['fighters']}."
        elif k == "repair":
            q = min(int(v), st["credits"] // 12)
            st["credits"] -= q * 12
            st["hull"] += q
            f = f"Coque réparée de {q} points ({cr(q * 12)})."
        elif k == "colons":
            q = min(int(v), holds_free2(st), st["credits"] // 25)
            st["credits"] -= q * 25
            st["colons"] = st.get("colons", 0) + q
            f = f"{q} colons volontaires embarquent ({cr(q * 25)}), avec leurs tourtières et une guitare."
        else:
            nx = next((x for x in SHIPS if x["id"] == v), None)
            cost = nx["price"] - int(sh["price"] * 0.6) if nx else 0
            if not nx or st["credits"] < cost:
                st["menu"] = "dock"
                return _ev("info", [f"Pas assez de crédits pour la {nx['name'] if nx else '?'} ({cr(cost)})."], "", narrate=False)
            st["credits"] -= cost
            st["ship"] = nx["id"]
            st["hull"] = nx["hull"] + (20 if st.get("extra_holds") else 0)
            st["fighters"] = min(st["fighters"], nx["fmax"])
            f = f"NOUVEAU VAISSEAU : {nx['name']} (soute {nx['holds'] + st.get('extra_holds', 0)}, coque {st['hull']}) pour {cr(cost)}."
        st["menu"] = "dock"
        return _ev("dock", [f], "Quai-Étoile de Sol-Laurent — chantier spatial", npc="Sœur Marie-Galaxie (religieuse comptable redoutable)",
                   en="huge busy space dock shipyard, " + ship(st)["en"])
    # ---- planètes
    if code in ("colonize", "harvest") and s.get("planet"):
        pl = s["planet"]
        en = next(p[2] for p in PLANETS if p[0] == pl["name"])
        if code == "colonize" and st.get("colons"):
            first = pl["owner"] != "moi"
            pl["owner"] = "moi"
            pl["colons"] += st["colons"]
            f = (f"COLONIE FONDÉE sur {pl['name']} avec {st['colons']} colons ! Spécialité : {GOOD_NAME[pl['spec']]}."
                 if first else f"{st['colons']} colons de plus sur {pl['name']} (total {pl['colons']}).")
            st["colons"] = 0
            st["menu"] = "planet"
            return _ev("planet", [f], f"Planète {pl['name']} — premiers colons", en=en + ", settlers planting a flag, small cabins")
        if code == "harvest" and pl["owner"] == "moi":
            got = []
            for g in GOODS:
                q = min(pl["stock"][g], holds_free2(st))
                if q:
                    pl["stock"][g] -= q
                    st["cargo"][g] += q
                    got.append(f"{q} {GOOD_SHORT[g]}")
            st["menu"] = "planet"
            return _ev("planet", ["Production chargée : " + (", ".join(got) or "rien")], f"Planète {pl['name']} — entrepôts",
                       en=en + ", cargo crates being loaded")
    if code == "deliver" and st.get("contract") and s.get("port"):
        c = st["contract"]
        if c["to"] != n or st["cargo"][c["good"]] < c["qty"]:
            return _ev("info", ["Contrat pas encore livrable ici."], "", narrate=False)
        st["cargo"][c["good"]] -= c["qty"]
        st["credits"] += c["reward"]
        st["contract"] = None
        st["contracts_done"] = st.get("contracts_done", 0) + 1
        st["menu"] = "trade"
        trader = TRADERS[s["port"]["trader"]]
        return _ev("trade", [f"CONTRAT LIVRÉ : {c['qty']} {GOOD_NAME[c['good']]} remis à {trader[0]} pour Madame Thibodeau. Paiement : +{cr(c['reward'])}."],
                   f"Comptoir du secteur {n} — {s['name']}, livraison du contrat", npc=f"{trader[0]} ({trader[1]})",
                   en=f"space trading post loading dock, {GOOD_EN[c['good']]}, workers cheering")
    if code == "contract" and n == DOCK and st.get("offer") and not st.get("contract"):
        st["contract"], st["offer"] = st["offer"], None
        st["menu"] = "dock"
        c = st["contract"]
        return _ev("talk", [f"CONTRAT SIGNÉ avec Madame Thibodeau : {contract_label(c)}. Elle te glisse un sucre à la crème pour la route."],
                   "Taverne du Coureur, au Quai-Étoile", npc="Madame Thibodeau (grand-mère commerçante, sucre à la crème, sans pitié en affaires)",
                   en="cozy rustic space tavern, log walls, old woman with a contract scroll")
    if code == "rumor" and n == DOCK and st.get("rumor_day") != st["day"] and st["credits"] >= 20:
        st["credits"] -= 20
        st["rumor_day"] = st["day"]
        st["menu"] = "dock"
        best = None
        for g in GOODS:
            sells = [(port_price(st, int(k), g), int(k)) for k, x in st["map"].items()
                     if x.get("port") and x["port"]["cls"][GOODS.index(g)] == "S" and x["port"]["lvl"][g] > 10]
            buys = [(port_price(st, int(k), g), int(k)) for k, x in st["map"].items()
                    if x.get("port") and x["port"]["cls"][GOODS.index(g)] == "B" and x["port"]["lvl"][g] > 10]
            if sells and buys:
                a, b = min(sells), max(buys)
                if best is None or b[0] - a[0] > best[0]:
                    best = (b[0] - a[0], g, a, b)
        if not best:
            f = "Madame Thibodeau hausse les épaules : rien de bon à dire aujourd'hui."
        else:
            _d, g, a, b = best
            for k in (a[1], b[1]):
                if k not in st["known"]:
                    st["known"].append(k)
            f = (f"RUMEUR (20 cr) : « Mon p'tit, achète ton {GOOD_ICON[g]} {GOOD_SHORT[g]} au secteur {a[1]} ({sect(st, a[1])['name']}, {a[0]} cr) "
                 f"et revends-le au secteur {b[1]} ({sect(st, b[1])['name']}, {b[0]} cr). Dis-le à personne ! »")
        return _ev("talk", [f], "Taverne du Coureur, au Quai-Étoile", npc="Madame Thibodeau (grand-mère commerçante, sucre à la crème, sans pitié en affaires)")
    if code == "worm" and n == st.get("worm") and st["turns"] > 0:
        st["turns"] -= 1
        far = [int(k) for k in st["map"] if int(k) not in (n, DOCK) and int(k) not in s["warps"]]
        d = r.choice(far)
        st["sector"] = d
        st["menu"] = "main"
        st["worm_used"] = True
        if d not in st["known"]:
            st["known"].append(d)
        x = sect(st, d)
        what = (f"un comptoir de classe {x['port']['cls']}" if x.get("port") else "le vide") + \
               (f" et la planète {x['planet']['name']}" if x.get("planet") else "")
        return _ev("move", [f"PLONGEON dans le Trou de ver de Tadoussac (1 saut) : des baleines de lumière t'escortent… "
                            f"tu ressors au secteur {d} — {x['name']} ! Sur place : {what}."],
                   f"Secteur {d} — {x['name']}, au sortir du trou de ver",
                   en="swirling purple wormhole in space, glowing space whales, small spaceship")
    if code == "sleep":
        return _sleep(st, r)
    return _ev("info", ["Commande inconnue."], "", narrate=False)


def _hull_check(st) -> List[str]:
    if st["hull"] > 0:
        return []
    lost = int(st["credits"] * 0.25)
    st["credits"] -= lost
    st["cargo"] = {g: 0 for g in GOODS}
    st["colons"] = 0
    st["hull"] = 40
    st["sector"] = DOCK
    st["menu"] = "main"
    return [f"COQUE À ZÉRO : remorquage d'urgence au Quai-Étoile, soute perdue, facture de {cr(lost)}."]


def _sleep(st, r: random.Random) -> Dict[str, Any]:
    st["day"] += 1
    st["turns"] = TURNS_PER_DAY
    st["menu"] = "main"
    st["haggled"] = []
    st["bonus"] = 0
    _tick_prices(st, r, big=True)
    prod = []
    for s in st["map"].values():
        pl = s.get("planet")
        if pl and pl.get("owner") == "moi":
            for g in GOODS:
                q = pl["colons"] // (3 if g == pl["spec"] else 8)
                pl["stock"][g] = min(500, pl["stock"][g] + q)
            prod.append(pl["name"])
    for nm in st["rivals"]:
        rr = random.Random(f"{st['seed']}:{nm}:{st['day']}")
        st["rivals"][nm] = int(st["rivals"][nm] * (1 + rr.uniform(0.08, 0.20)))
    # 📣 le meilleur rival copie tes routes (la course reste serrée, même pour un·e pro de la traite)
    nw = net_worth(st)
    gain = max(0, nw - int(st.get("worth_prev") or st.get("start_worth") or nw))
    st["worth_prev"] = nw
    copy_news = ""
    for nm in sorted(st["rivals"], key=lambda k: -st["rivals"][k])[:1]:
        rr = random.Random(f"{st['seed']}:{nm}:copie:{st['day']}")
        add = int(gain * rr.uniform(0.15, 0.4))
        st["rivals"][nm] += add
        if add > 1500 and not copy_news:
            copy_news = f"📣 RUMEUR DE TAVERNE : {nm} a copié tes routes de traite et grimpe au palmarès (+{cr(add)}) !"
    home = st["sector"] == DOCK
    where = "à la Taverne du Coureur" if home else f"à bord de ton {ship(st)['name']}, en orbite du secteur {st['sector']} ({sect(st, st['sector'])['name']})"
    facts = ([f"Nuit {where}. JOUR {st['day']}/{DAYS} : sauts remis à {TURNS_PER_DAY}, les comptoirs se réapprovisionnent, les prix ont bougé."]
             if st["day"] <= DAYS else [f"Dernière nuit de la saison, {where}. Le Palmarès est figé : place aux comptes !"])
    if prod:
        facts.append("Tes colonies ont produit : " + ", ".join(prod) + ".")
    if copy_news:
        facts.append(copy_news)
    c = st.get("contract")
    if c and st["day"] > c["due"]:
        st["contract"] = None
        facts.append(f"CONTRAT EXPIRÉ ({c['qty']} {GOOD_SHORT[c['good']]} pour le secteur {c['to']}) : Madame Thibodeau soupire, sans pénalité… cette fois.")
    if st["day"] <= DAYS:
        _news(st, r)
        _offer(st, r)
        if st.get("news"):
            facts.append("📰 LE COURRIER DU FLEUVE : " + st["news"]["text"])
    if st["day"] > DAYS:
        st["over"] = True
        rk = ranking(st)
        pos = next(i for i, (nm, _v) in enumerate(rk, 1) if nm == st["name"])
        facts.append(f"FIN DE LA SAISON DE TRAITE ! Fortune finale {cr(net_worth(st))}, rang {pos}/{len(rk)}."
                     + (" TU ES LE GRAND COUREUR D'ÉTOILES DE LA SAISON !" if pos == 1 else ""))
    if home:
        return _ev("sleep", facts, "Taverne du Coureur, au Quai-Étoile, la nuit", npc="la tavernière Madame Thibodeau",
                   en="cozy rustic space tavern, log walls, maple syrup bottles")
    return _ev("sleep", facts, f"Secteur {st['sector']} — {sect(st, st['sector'])['name']}, la nuit à bord",
               en="cozy small spaceship cabin at night, hammock, porthole with stars")


def parse_free(st, text: str) -> Optional[str]:
    """Action écrite → code du moteur (sinon None : simple dialogue raconté)."""
    import re as _re
    t = text.lower()
    m = _re.search(r"(?:aller|sauter|secteur|go)\D{0,12}(\d{1,2})", t)
    if m and int(m.group(1)) in sect(st, st["sector"])["warps"]:
        return f"go:{int(m.group(1))}"
    for code, lab in choices(st):
        if lab.lower() == t.strip():
            return code
    keys = {"scan": "scan", "port": "port", "palmar": "rank", "classement": "rank", "dormir": "sleep", "commerc": "menu:trade",
            "acheter": "menu:trade", "vendre": "menu:trade", "stardock": "menu:dock", "quai": "menu:dock", "planète": "menu:planet",
            "planete": "menu:planet", "déplacer": "menu:move", "deplacer": "menu:move", "fuir": "enc_flee", "combat": "enc_fight",
            "trou de ver": "worm", "rumeur": "rumor", "contrat": "contract", "livrer": "deliver"}
    for k, c in keys.items():
        if k in t and any(x[0] == c for x in choices(st)):
            return c
    return None


def narrator_prompt(st, ev: Dict[str, Any], action_label: str) -> str:
    """Message envoyé au narrateur (dolphin3) : faits du moteur, jamais modifiables."""
    return ("[RÉSULTAT DU MOTEUR DE TRAITE — vérité du jeu, chiffres tenus par Padawan, NE CHANGE AUCUN CHIFFRE]\n"
            f"Action du joueur : {action_label}\n" + "\n".join("• " + f for f in ev["facts"])
            + (f"\nPersonnage présent : {ev['npc']}" if ev.get("npc") else "")
            + f"\nLieu : {ev.get('scene') or 'Secteur ' + str(st['sector'])}"
            + f"\nLe joueur s'appelle {st['name']} : parle-lui au « tu » (jamais « {st['name']} fait… » à la troisième personne)."
            + "\n\nRaconte CE résultat en " + ("25 à 60" if ev.get("kind") in ("trade", "haggle", "talk") else "50 à 110") + " mots, au présent, tutoiement, humour québécois, une réplique courte du "
              "personnage présent s'il y en a un (sa personnalité !). Commence par une ligne « ## Titre court ». "
              "N'invente AUCUN chiffre, prix, quantité ni gain ; n'écris PAS de bloc d'état, PAS de liste de choix, "
              "PAS de « QUE FAIS-TU ». Padawan affichera lui-même le terminal et les boutons.")


def scene_text(st, ev: Dict[str, Any]) -> str:
    """Texte de scène pour l'image (décor + objets en anglais déjà prêts)."""
    return (ev.get("scene") or "") + ". " + "; ".join(ev.get("facts", []))[:300] + (" || " + ev["en"] if ev.get("en") else "")


IMG_PROPS = {"new": ["scaffolding", "welding sparks", "small spaceship"], "move": ["small patched-up spaceship"],
             "combat": ["laser beams", "explosions"], "enc": ["alien spaceship", "starfield"], "dock": ["scaffolding", "welding sparks"],
             "planet": ["small log cabins", "flag"], "sleep": ["log walls", "maple syrup bottles"], "trade": ["cargo crates"]}


def img_brief(st, ev: Dict[str, Any]) -> Dict[str, Any]:
    """Résumé d'image déjà en anglais (pas besoin de faire lire la scène au modèle : plus rapide et fidèle)."""
    setting = (ev.get("en") or "deep space with distant stars").split(", ")
    props = [p for p in setting[1:] if p][:2] + IMG_PROPS.get(ev.get("kind", ""), [])
    return {"change": True, "kind": "lieu", "closeup": False, "setting": setting[0], "key_props": props[:3],
            "action": "", "lighting": "neon glow", "shot": "wide", "people": [], "characters_present": [],
            "prompt": ev.get("en") or setting[0], "prompt_v2": True, "scene_vis": "", "hero": "", "secs": 0.0}


def screen(st, ev: Optional[Dict[str, Any]] = None) -> str:
    """Écran BBS (texte monospace) affiché par Padawan sous le récit."""
    out = []
    if ev:
        out += ev["facts"]
    return "\n".join(out)


def start_event(st) -> Dict[str, Any]:
    ev = _start_event(st)
    if st.get("news"):
        ev["facts"].append("📰 LE COURRIER DU FLEUVE : " + st["news"]["text"])
    return ev


def _start_event(st) -> Dict[str, Any]:
    return _ev("new", [f"CONNECT 14400/ARQ/V42BIS — Bienvenue {st['name']}, {st['profile']}. "
                       f"Ton {ship(st)['name']} t'attend au Quai-Étoile avec {cr(st['credits'])} et {st['fighters']} chasseurs. "
                       f"Saison de traite : {DAYS} jours de {TURNS_PER_DAY} sauts."],
               "Quai-Étoile de Sol-Laurent — départ de la saison de traite",
               npc="Sœur Marie-Galaxie (religieuse comptable redoutable, bénit chaque transaction)",
               en="huge busy space dock shipyard, " + ship(st)["en"])


def talk_event(st, text: str) -> Dict[str, Any]:
    s = sect(st, st["sector"])
    p = s.get("port")
    npc = (TRADERS[p["trader"]][0] + " (" + TRADERS[p["trader"]][1] + ")") if p else ""
    return _ev("talk", [f"Le joueur dit ou fait : « {text[:300]} ». Aucun effet sur les chiffres (le moteur n'a rien changé)."],
               f"Secteur {st['sector']} — {s['name']}", npc=npc)


# ───────────────────────── interface ligne de commande (padawan.php) ─────────────────────────
def _cli(inp: Dict[str, Any]) -> Dict[str, Any]:
    st = inp.get("eng")
    op = inp.get("op", "")
    if op == "new" or not st:
        st = new_game(int(inp.get("seed") or random.randint(1, 10 ** 9)), inp.get("name", ""), int(inp.get("n") or 1))
        ev = start_event(st)
    else:
        code = inp.get("code") or ""
        if not code:
            code = parse_free(st, inp.get("text", "")) or ""
        ev = act(st, code) if code else talk_event(st, inp.get("text", ""))
    ch = choices(st)
    return {"ok": True, "eng": st, "ev": ev, "status": status_text(st), "choices": [c[1] for c in ch],
            "codes": [c[0] for c in ch], "prompt": narrator_prompt(st, ev, inp.get("label") or inp.get("text") or ""),
            "scene": scene_text(st, ev), "worth": net_worth(st)}


def run(inp: Dict[str, Any]) -> Dict[str, Any]:
    """Point d'entrée commun (padawan.php via web_fidel.py, ou ligne de commande)."""
    try:
        if not inp.get("code") and inp.get("label") and inp.get("eng"):  # choix envoyé par son libellé
            for c, lab in choices(inp["eng"]):
                if lab == inp["label"]:
                    inp["code"] = c
        return _cli(inp)
    except Exception as e:  # jamais de trace brute vers le Web
        return {"ok": False, "error": f"moteur : {type(e).__name__}"}


def main(argv: List[str]) -> int:
    with open(argv[1], encoding="utf-8") as f:
        inp = json.load(f)
    res = run(inp)
    with open(argv[2], "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
