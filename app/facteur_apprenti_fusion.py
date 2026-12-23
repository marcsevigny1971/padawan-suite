# -*- coding: utf-8 -*-
"""
L'Apprenti 2.0 — « One with everything » : fusion de Facteur et de L'Apprenti.

Ajoute autour de l'interface de L'Apprenti (facteur_apprenti.py, conservée) une barre de
navigation avec 5 espaces :
  🏠 Accueil · 🤖 Mes routines · ⚡ Automates & Déclencheurs · 🧠 Assistant IA local · ⚙️ Mode Avancé

Le moteur d'arrière-plan reste facteur1.py (commandes .padawan signées, règles, cartes Arduino/MQTT).
Ce module LIT la configuration de Facteur et ne l'écrit que lorsqu'on clique sur un interrupteur.
Il n'active jamais rien tout seul : les nouveaux automates sont créés EN PAUSE (éteints).
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import socket
import subprocess
import sys
import threading
import uuid
from typing import Any, Dict, List, Optional, Tuple

import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
IS_WIN = sys.platform.startswith("win")
VERSION_2 = "2.0"
TITRE_2 = "L'Apprenti 2.0 — Routines, IA locale & Automates · Tout-en-un"
FACTEUR_MUTEX = "Local\\Facteur_SingleInstance"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PAGES = (
    ("accueil", "🏠  Accueil"),
    ("routines", "🤖  Mes routines"),
    ("automates", "⚡  Automates & Déclencheurs"),
    ("ia", "🧠  Assistant IA local"),
    ("avance", "⚙️  Mode Avancé"),
)


# ================================================================ données de Facteur (lecture prudente)
def facteur_dir() -> str:
    # Dossier PRIVÉ de Facteur (C:\web_private\facteur) : parent du dossier de L'Apprenti.
    try:
        import facteur_apprenti_moteur as _m  # type: ignore
        return os.path.dirname(os.path.abspath(_m.apprenti_data_dir()))
    except Exception:
        return r"C:\web_private\facteur"


def config_path() -> str:
    return os.path.join(facteur_dir(), "facteur_config.json")


def read_config() -> Dict[str, Any]:
    try:
        with open(config_path(), "r", encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def write_config(d: Dict[str, Any]) -> None:
    """Écriture atomique ; garde une copie .bak_apprenti de la version précédente."""
    p = config_path()
    try:
        if os.path.isfile(p):
            with open(p, "rb") as src, open(p + ".bak_apprenti", "wb") as dst:
                dst.write(src.read())
    except Exception:
        pass
    tmp = p + ".tmp_apprenti"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def protected_topics() -> List[str]:
    lst = ((read_config().get("automates") or {}).get("sujets_proteges")) or []
    out = [str(x) for x in lst]
    if "buggy/#" not in out:
        out.append("buggy/#")
    return out


def topic_is_protected(topic: str) -> bool:
    topic = (topic or "").strip()
    try:
        import facteur_automates as fa  # type: ignore
        return bool(fa.protected(topic, protected_topics()))
    except Exception:
        for p in protected_topics():
            base = p[:-1] if p.endswith("#") else p
            if topic == p or (p.endswith("#") and topic.startswith(base)):
                return True
        return False


def describe_trigger(rule: Dict[str, Any]) -> str:
    t = rule.get("declencheur")
    if isinstance(t, dict) and t.get("type") and t.get("type") != "fichier":
        try:
            import facteur_automates as fa  # type: ignore
            return fa.describe_trigger(t)
        except Exception:
            typ = t.get("type")
            if typ == "heure":
                if t.get("mode") == "intervalle":
                    return f"⏰ toutes les {t.get('minutes') or 15} min"
                return f"⏰ chaque jour à {t.get('heure') or '08:00'}"
            if typ == "wifi":
                return f"📶 signal Wi-Fi « {t.get('sujet') or '?'} »"
            if typ == "usb":
                return f"🔌 signal USB « {t.get('chose') or '?'} »"
    dossiers = rule.get("dossiers") or []
    exts = rule.get("extensions") or []
    quoi = ", ".join(exts) if exts else (rule.get("masque") or "*")
    noms = ", ".join(os.path.basename(str(d).rstrip("\\/")) or str(d) for d in dossiers)
    if dossiers:
        actif_d = ""
        return f"📁 un fichier ({quoi}) arrive dans {noms}{actif_d}"
    cond = rule.get("conditions") or {}
    motifs = cond.get("motifs") if isinstance(cond, dict) else None
    return f"📁 quand un fichier arrive ({', '.join(motifs) if motifs else quoi})"


def describe_actions(rule: Dict[str, Any], routines: List[Dict[str, Any]]) -> str:
    labels = {
        "deplacer": "range le fichier", "copier": "copie le fichier", "renommer": "renomme le fichier",
        "grimoire": "envoie au Grimoire", "archiveur": "envoie à l'Archiveur", "executer": "lance un programme",
        "decompresser": "décompresse", "supprimer": "met à la corbeille", "notifier": "affiche un avis",
        "wifi_envoyer": "envoie un message à la carte Wi-Fi", "usb_envoyer": "envoie un message à la carte USB",
        "journal": "écrit dans le journal", "fichier_ligne": "ajoute une ligne à un fichier",
        "commande_signee": "exécute une commande à distance signée",
    }
    out = []
    for a in rule.get("actions") or []:
        t = a.get("type")
        if t == "routine":
            rid = a.get("routine_id")
            nom = next((r.get("nom") for r in routines if r.get("id") == rid), rid)
            out.append(f"🤖 lance la routine « {nom} »")
        elif t == "deplacer" and a.get("par_type"):
            out.append("range chaque fichier selon son type")
        else:
            txt = labels.get(t, str(t))
            if a.get("dest"):
                txt += f" vers {a.get('dest')}"
            out.append(txt)
    return " puis ".join(out) if out else "(aucune action)"


def engine_running() -> bool:
    if not IS_WIN:
        return False
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenMutexW(0x00100000, False, FACTEUR_MUTEX)
        if h:
            k32.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def pythonw() -> str:
    exe = sys.executable or "python"
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def tail_text(path: str, n: int = 60) -> List[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().splitlines()[-n:]
    except Exception:
        return []


def probe_tcp(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def count_commands() -> Tuple[str, int]:
    d = ((read_config().get("remote") or {}).get("dossier_commandes")) or ""
    if not d or not os.path.isdir(d):
        return d, 0
    try:
        return d, len([f for f in os.listdir(d) if f.lower().endswith(".padawan")])
    except Exception:
        return d, 0


def app_reduced(app) -> bool:
    try:
        return bool(app.prefs.get("animations_reduites"))
    except Exception:
        return False


# ================================================================ installation dans la fenêtre de L'Apprenti
def install(app, A, start_page: str = "accueil") -> None:
    """A = module facteur_apprenti (couleurs, boutons, bulles)."""
    app.fusion = Fusion(app, A, start_page)


class Fusion:
    def __init__(self, app, A, start_page: str) -> None:
        self.app = app
        self.A = A
        self.C = A.C
        self.M = A.M
        self.pages: Dict[str, tk.Frame] = {}
        self.nav_btns: Dict[str, tk.Button] = {}
        self.current = ""
        app.title(TITRE_2)
        self._retitle_header()
        self._build_nav()
        self._build_home()
        self._build_automates()
        self._build_ai()
        self._build_advanced()
        self._add_routine_search()
        self._wrap_routine_jumps()
        self.show(start_page if start_page in dict(PAGES) else "accueil")
        self.app.after(3000, self._refresh_status)

    def btn(self, parent, text, cmd, style="normal", tip="", big=False):
        return self.A.mk_btn(parent, text, cmd, style=style, tip=tip, big=big)

    def card(self, parent, **kw) -> tk.Frame:
        C = self.C
        return tk.Frame(parent, bg=C["CARD"], highlightthickness=1, highlightbackground=C["LINE"], **kw)

    def _retitle_header(self) -> None:
        C = self.C
        try:
            for fr in self.app.winfo_children():
                if isinstance(fr, tk.Frame) and fr.cget("bg") == C["PANEL"]:
                    for sub in fr.winfo_children():
                        for lab in sub.winfo_children():
                            if isinstance(lab, tk.Label):
                                txt = str(lab.cget("text"))
                                if txt == "🤖 L'Apprenti":
                                    lab.configure(text="🤖 L'Apprenti 2.0")
                                elif "100 % local" in txt:
                                    lab.configure(text="  —  Routines, IA locale & Automates · Tout-en-un · 100 % local")
                    break
        except Exception:
            pass

    # ------------------------------------------------------------ navigation
    def _build_nav(self) -> None:
        C, A = self.C, self.A
        app = self.app
        self.body = app.nb.master
        nav = tk.Frame(app, bg=C["DEEP"], padx=10, pady=6)
        nav.pack(fill="x", before=self.body)
        self.nav = nav
        for key, label in PAGES:
            b = tk.Button(
                nav, text=label, command=lambda k=key: self.show(k),
                bg=C["DEEP"], fg=C["DIM"], activebackground=C["BTN"], activeforeground=C["TEXT"],
                relief="flat", bd=0, font=("Segoe UI", 12, "bold"), padx=18, pady=9, cursor="hand2",
            )
            b.pack(side="left", padx=3)
            self.nav_btns[key] = b
        tips = {
            "accueil": "Vue d'ensemble : ton robot, ton grade, la veille automatique et les raccourcis.",
            "routines": "Tes routines : créer, montrer, essayer, approuver, rejouer, historique.",
            "automates": "Tout ce qui se lance tout seul : règles de rangement, heures, fichiers, cartes Arduino / ESP.",
            "ia": "Explique en français ce que tu veux : l'IA locale propose une routine à vérifier.",
            "avance": "Pour les curieux : moteur d'arrière-plan, commandes signées, diagnostic et journaux.",
        }
        for k, t in tips.items():
            A.Tooltip(self.nav_btns[k], t)
        self.lbl_nav_state = tk.Label(nav, text="", bg=C["DEEP"], fg=C["DIM"], font=A.FONT_BOLD)
        self.lbl_nav_state.pack(side="right", padx=10)

    def show(self, key: str) -> None:
        C = self.C
        for f in (self.body, *self.pages.values()):
            try:
                f.pack_forget()
            except Exception:
                pass
        if key == "routines":
            self.body.pack(fill="both", expand=True, padx=12, pady=10)
        else:
            self.pages[key].pack(fill="both", expand=True, padx=12, pady=10)
        for k, b in self.nav_btns.items():
            sel = k == key
            b.configure(bg=C["CARD"] if sel else C["DEEP"], fg=C["ACC"] if sel else C["DIM"])
        self.current = key
        try:
            if key == "accueil":
                self.refresh_home()
            elif key == "automates":
                self.refresh_automates()
            elif key == "avance":
                self.refresh_advanced()
            elif key == "ia":
                self._refresh_ai_status()
        except Exception as ex:
            self.M.log_event("ERREUR", f"L'Apprenti 2.0 page {key} : {ex}")

    def show_routines(self, tab=None) -> None:
        self.show("routines")
        if tab is not None:
            try:
                self.app.nb.select(tab)
            except Exception:
                pass

    def _wrap_routine_jumps(self) -> None:
        """Quand L'Apprenti change d'onglet interne, la page « Mes routines » devient visible."""
        nb = self.app.nb
        orig = nb.select

        def select(tab=None):
            if tab is None:
                return orig()
            if self.current != "routines":
                self.show("routines")
            return orig(tab)
        nb.select = select  # type: ignore[assignment]

    # ------------------------------------------------------------ recherche / filtres des routines
    def _add_routine_search(self) -> None:
        C, A, app = self.C, self.A, self.app
        try:
            parent = app.list_canvas.master.master  # left_inner
            row = tk.Frame(parent, bg=C["PANEL"])
            row.pack(fill="x", pady=(0, 6), before=app.list_canvas.master)
            tk.Label(row, text="🔎", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BODY).pack(side="left")
            self.v_search = tk.StringVar()
            e = tk.Entry(row, textvariable=self.v_search, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                         relief="flat", font=A.FONT_BODY)
            e.pack(side="left", fill="x", expand=True, ipady=4, padx=(4, 6))
            A.Tooltip(e, "Tape un mot pour retrouver une routine (ex. « bloc-notes »).")
            self.v_filter = tk.StringVar(value="toutes")
            frow = tk.Frame(parent, bg=C["PANEL"])
            frow.pack(fill="x", pady=(0, 6), before=app.list_canvas.master)
            for val, lab in (("toutes", "Toutes"), ("ok", "✅ Approuvées"), ("fav", "⭐ Favoris"), ("ex", "🌟 Exemples")):
                rb = tk.Radiobutton(frow, text=lab, variable=self.v_filter, value=val, indicatoron=False,
                                    command=app._refresh_routine_list, bg=C["DEEP"], fg=C["DIM"],
                                    selectcolor=C["SEL"], activebackground=C["BTN"], activeforeground=C["TEXT"],
                                    font=A.FONT_SM, relief="flat", padx=8, pady=3, cursor="hand2")
                rb.pack(side="left", padx=2)
            self.v_search.trace_add("write", lambda *_a: app._refresh_routine_list())
            orig = app._refresh_routine_list

            def refresh():
                orig()
                q = self.v_search.get().strip().lower()
                f = self.v_filter.get()
                for rid, lab in list(app.routine_cards.items()):
                    r = app.store.get(rid) or {}
                    hide = False
                    if q and q not in str(r.get("nom") or "").lower() and q not in str(r.get("description") or "").lower():
                        hide = True
                    if f == "ok" and not self.M.is_routine_approved(r):
                        hide = True
                    if f == "fav" and not self.M.is_favorite(app.prefs, rid):
                        hide = True
                    if f == "ex" and not r.get("exemple"):
                        hide = True
                    if hide:
                        lab.pack_forget()
            app._refresh_routine_list = refresh  # type: ignore[assignment]
            app._refresh_routine_list()
        except Exception as ex:
            self.M.log_event("INFO", f"L'Apprenti 2.0 : recherche routines non installée ({ex})")

    # ------------------------------------------------------------ 🏠 Accueil
    def _build_home(self) -> None:
        C, A, app = self.C, self.A, self.app
        p = tk.Frame(app, bg=C["BG"])
        self.pages["accueil"] = p

        top = self.card(p, padx=18, pady=8)
        top.pack(fill="x", pady=(0, 8))
        self.home_robot = A.RobotPadawan(top, size=104, bg=C["CARD"])
        self.home_robot.pack(side="left", padx=(0, 16))
        col = tk.Frame(top, bg=C["CARD"])
        col.pack(side="left", fill="both", expand=True)
        tk.Label(col, text="Bienvenue dans L'Apprenti 2.0 !", bg=C["CARD"], fg=C["ACC"],
                 font=("Segoe UI", 20, "bold")).pack(anchor="w")
        tk.Label(col, text="Tes routines, ton IA locale et tes automates, réunis en un seul endroit. Tout reste sur ton PC.",
                 bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BODY).pack(anchor="w", pady=(2, 6))
        self.lbl_home_robot = tk.Label(col, text="", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD)
        self.lbl_home_robot.pack(anchor="w")
        self.lbl_home_grade = tk.Label(col, text="", bg=C["CARD"], fg=C["ACC2"], font=("Segoe UI", 12, "bold"))
        self.lbl_home_grade.pack(anchor="w", pady=(4, 2))
        self.xp = tk.Canvas(col, height=18, bg=C["DEEP"], highlightthickness=0)
        self.xp.pack(fill="x", pady=(2, 2))
        self.lbl_home_xp = tk.Label(col, text="", bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM)
        self.lbl_home_xp.pack(anchor="w")
        A.Tooltip(self.home_robot.cv if hasattr(self.home_robot, "cv") else top,
                  "Le petit robot Padawan réagit : il se repose, observe ou travaille. Son grade monte avec les routines réussies.")

        sw = self.card(p, padx=18, pady=8)
        sw.pack(fill="x", pady=(0, 8))
        left = tk.Frame(sw, bg=C["CARD"])
        left.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="Veille automatique", bg=C["CARD"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w")
        self.btn_master = tk.Button(left, text="", command=self.toggle_pause, relief="flat", bd=0,
                                   font=("Segoe UI", 14, "bold"), padx=20, pady=8, cursor="hand2")
        self.btn_master.pack(anchor="w", pady=(6, 4))
        A.Tooltip(self.btn_master, "Interrupteur général des automates. En pause, rien ne se lance tout seul ; "
                                   "tu peux toujours lancer tes routines à la main.")
        self.lbl_master_help = tk.Label(left, text="", bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM,
                                        justify="left", wraplength=640)
        self.lbl_master_help.pack(anchor="w")
        right = tk.Frame(sw, bg=C["CARD"])
        right.pack(side="right", padx=(16, 0))
        self.lbl_engine = tk.Label(right, text="", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD, justify="left")
        self.lbl_engine.pack(anchor="e")
        self.btn_engine = self.btn(right, "", self.toggle_engine, style="ghost",
                                   tip="Démarre ou arrête le petit moteur d'arrière-plan qui surveille les automates. "
                                       "Même effet que la ligne « L'Apprenti : actif/passif » du menu de l'icône Padawan.")
        self.btn_engine.pack(anchor="e", pady=(6, 0))

        cards = tk.Frame(p, bg=C["BG"])
        cards.pack(fill="x", pady=(0, 8))
        items = (
            ("✨ Nouvelle routine", lambda: (self.show_routines(app.tab_main), app._new_routine()), "accent",
             "Crée une routine vide, puis ajoute tes étapes."),
            ("👀 Montre-moi", lambda: self.show_routines(app.tab_rec), "normal",
             "Fais les gestes une fois : L'Apprenti les enregistre comme routine."),
            ("🧠 Demander à l'IA", lambda: self.show("ia"), "normal",
             "Explique en français ce que tu veux ; l'IA locale propose un plan."),
            ("⚡ Mes automates", lambda: self.show("automates"), "normal",
             "Voir et régler ce qui se lance tout seul (heures, fichiers, cartes)."),
            ("🛑 STOP (Ctrl+Alt+Échap)", app._trigger_stop, "danger",
             "Arrêt d'urgence immédiat de la routine en cours."),
        )
        for i, (txt, cmd, st, tip) in enumerate(items):
            cards.columnconfigure(i, weight=1, uniform="c")
            b = self.btn(cards, txt, cmd, style=st, tip=tip, big=True)
            b.configure(font=("Segoe UI", 12, "bold"), pady=8)
            b.grid(row=0, column=i, sticky="nsew", padx=5)

        summ = tk.Frame(p, bg=C["BG"])
        summ.pack(fill="both", expand=True)
        self.summary_labels: Dict[str, tk.Label] = {}
        for i, (key, title) in enumerate((("routines", "🤖 Mes routines"), ("automates", "⚡ Mes automates"),
                                          ("ia", "🧠 IA locale (Ollama)"), ("moteur", "🛠️ Moteur d'arrière-plan"))):
            summ.columnconfigure(i, weight=1, uniform="s")
            c = self.card(summ, padx=14, pady=12)
            c.grid(row=0, column=i, sticky="nsew", padx=5)
            tk.Label(c, text=title, bg=C["CARD"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w")
            lab = tk.Label(c, text="…", bg=C["CARD"], fg=C["TEXT"], font=("Segoe UI", 11),
                           justify="left", anchor="nw", wraplength=300)
            lab.pack(anchor="w", fill="both", expand=True, pady=(6, 0))
            self.summary_labels[key] = lab

    def refresh_home(self) -> None:
        C, app = self.C, self.app
        cfg = read_config()
        paused = bool(cfg.get("pause_globale"))
        running = engine_running()
        rules = cfg.get("regles") or []
        routines = list(app.store.routines)
        g = self.M.grade_for(self.M.load_success_count())
        self.lbl_home_grade.configure(text=f"{g['icone']} Grade : {g['nom']}")
        self.lbl_home_xp.configure(
            text=(f"{g['compte']} routine(s) réussie(s) • encore {g['reste']} avant « {g['suivant']} »" if g["suivant"]
                  else f"{g['compte']} routine(s) réussie(s) • grade maximum !"))
        try:
            self.home_robot.set_grade(g["index"])
            self.home_robot.set_reduced(app_reduced(app))
        except Exception:
            pass
        self._draw_xp(g)
        if getattr(app, "busy", False):
            st, txt = "travaille", "Je travaille sur une routine…"
        elif paused or not running:
            st, txt = "repos", "Je veille paisiblement. Rien ne se lance tout seul en ce moment."
        else:
            st, txt = "observe", "Je surveille tes automates, prêt à aider !"
        try:
            self.home_robot.set_state(st)
        except Exception:
            pass
        self.lbl_home_robot.configure(text=txt)
        if paused:
            self.btn_master.configure(text="⏸️  Veille automatique : EN PAUSE", bg="#5a4510", fg=C["ACC2"],
                                      activebackground="#6e5516", activeforeground=C["ACC2"])
            self.lbl_master_help.configure(
                text="En pause, aucun automate ne se lance tout seul. Clique pour la rendre ACTIVE quand tu voudras.")
        else:
            self.btn_master.configure(text="▶️  Veille automatique : ACTIVE", bg="#13502f", fg=C["OK"],
                                      activebackground="#176239", activeforeground=C["OK"])
            self.lbl_master_help.configure(
                text="Les automates allumés peuvent se lancer tout seuls. Clique pour tout mettre EN PAUSE.")
        self.lbl_engine.configure(
            text=("🟢 Moteur d'arrière-plan : en marche" if running else "⚪ Moteur d'arrière-plan : arrêté"),
            fg=C["OK"] if running else C["DIM"])
        self.btn_engine.configure(text="⏹️ Arrêter le moteur" if running else "▶️ Démarrer le moteur")
        n_ok = sum(1 for r in routines if self.M.is_routine_approved(r))
        n_fav = sum(1 for r in routines if self.M.is_favorite(app.prefs, r.get("id")))
        self.summary_labels["routines"].configure(
            text=f"{len(routines)} routine(s)\n{n_ok} approuvée(s)\n{n_fav} favori(s)")
        on = sum(1 for r in rules if r.get("actif"))
        self.summary_labels["automates"].configure(
            text=f"{len(rules)} automate(s)\n{on} allumé(s)  •  {len(rules) - on} éteint(s)\n"
                 + ("Veille : EN PAUSE" if paused else "Veille : ACTIVE"))
        self.summary_labels["moteur"].configure(
            text=("🟢 En marche\nIl surveille en silence." if running
                  else "⚪ Arrêté\nLes automates attendent son démarrage."))
        self._nav_state(running, paused)
        self._refresh_ollama_summary()

    def _nav_state(self, running: bool, paused: bool) -> None:
        self.lbl_nav_state.configure(
            text=("🟢 moteur en marche" if running else "⚪ moteur arrêté")
                 + ("  •  ⏸️ veille en pause" if paused else "  •  ▶️ veille active"))

    def _draw_xp(self, g) -> None:
        C = self.C
        cv = self.xp
        w = max(50, cv.winfo_width())
        nxt = g.get("prochain_seuil")
        frac = 1.0
        if nxt:
            prev = 0
            try:
                prev = self.M.GRADES[g["index"]][0]
            except Exception:
                pass
            if nxt != prev:
                frac = max(0.0, min(1.0, (g["compte"] - prev) / float(nxt - prev)))
            frac = max(frac, 0.04)
        cur = getattr(self, "_xp_cur", 0.0)
        if app_reduced(self.app) or cur >= frac:
            cur = frac
        else:
            cur = cur + max(0.01, (frac - cur) * 0.25)
        self._xp_cur = cur
        cv.delete("all")
        cv.create_rectangle(0, 0, w, 18, fill=C["DEEP"], outline="")
        cv.create_rectangle(0, 0, int(w * cur), 18, fill=C["ACC"], outline="")
        cv.create_rectangle(0, 0, int(w * cur), 6, fill=C["ACC_H"], outline="")
        if cur < frac - 0.005 and self.current == "accueil":
            self.app.after(40, lambda: self._draw_xp(g) if self.current == "accueil" else None)

    def _refresh_ollama_summary(self) -> None:
        def work():
            try:
                running, models, _msg = self.M.ollama_status(timeout=1.5)
            except Exception:
                running, models = False, []

            def done():
                if running:
                    has = any("qwen2.5" in m for m in models)
                    txt = "🟢 Prête (hors ligne)\n" + ("Modèle qwen2.5 disponible" if has
                                                     else f"{len(models)} modèle(s) disponible(s)")
                else:
                    txt = "⚪ Ollama n'est pas ouvert\nTes routines marchent quand même."
                try:
                    self.summary_labels["ia"].configure(text=txt)
                    self.lbl_ai2_status.configure(
                        text=("🟢 IA locale prête (Ollama ouvert, 100 % hors ligne)" if running
                              else "⚪ Ollama n'est pas ouvert : ouvre-le pour utiliser l'IA locale."))
                except Exception:
                    pass
            try:
                self.app.ui_q.put(done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def toggle_pause(self) -> None:
        cfg = read_config()
        if not cfg:
            messagebox.showinfo("Veille automatique", "La configuration est introuvable pour l'instant.", parent=self.app)
            return
        new = not bool(cfg.get("pause_globale"))
        if not new:
            if not messagebox.askyesno(
                    "Veille automatique",
                    "Rendre la veille automatique ACTIVE ?\n\nLes automates allumés pourront alors se lancer tout seuls."
                    "\nTu pourras la remettre en pause à tout moment.", parent=self.app):
                return
        cfg["pause_globale"] = new
        try:
            write_config(cfg)
            self.M.log_event("INFO", "Veille automatique " + ("mise EN PAUSE" if new else "rendue ACTIVE")
                             + " depuis L'Apprenti 2.0")
        except Exception as ex:
            messagebox.showinfo("Veille automatique", f"Impossible d'enregistrer le changement : {ex}", parent=self.app)
        self.refresh_home()

    def toggle_engine(self) -> None:
        running = engine_running()
        try:
            if running:
                if not messagebox.askyesno("Moteur d'arrière-plan",
                                           "Arrêter le moteur d'arrière-plan ?\n\nLes automates ne surveilleront plus rien "
                                           "tant qu'il est arrêté. Tes routines restent utilisables à la main.",
                                           parent=self.app):
                    return
                import padawan_tray as pt  # type: ignore
                pt.stop_facteur()
            else:
                fp = os.path.join(HERE, "facteur1.py")
                subprocess.Popen([pythonw(), fp, "--cache"], cwd=HERE, creationflags=NOWIN,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as ex:
            messagebox.showinfo("Moteur d'arrière-plan", f"Action impossible : {ex}", parent=self.app)
        self.app.after(1800, lambda: self.refresh_home() if self.current == "accueil" else self.refresh_advanced())

    def _refresh_status(self) -> None:
        try:
            if getattr(self.app, "_closing", False):
                return
            if self.current == "accueil":
                cfg = read_config()
                self._nav_state(engine_running(), bool(cfg.get("pause_globale")))
                self._home_live()
            elif self.current == "automates":
                self._refresh_automates_banner()
            else:
                self._nav_state(engine_running(), bool(read_config().get("pause_globale")))
        except Exception:
            pass
        try:
            self.app.after(3000, self._refresh_status)
        except Exception:
            pass

    def _home_live(self) -> None:
        running = engine_running()
        self.lbl_engine.configure(
            text=("🟢 Moteur d'arrière-plan : en marche" if running else "⚪ Moteur d'arrière-plan : arrêté"),
            fg=self.C["OK"] if running else self.C["DIM"])
        self.btn_engine.configure(text="⏹️ Arrêter le moteur" if running else "▶️ Démarrer le moteur")

    # ------------------------------------------------------------ ⚡ Automates
    def _build_automates(self) -> None:
        C, A = self.C, self.A
        p = tk.Frame(self.app, bg=C["BG"])
        self.pages["automates"] = p
        hdr = self.card(p, padx=16, pady=10)
        hdr.pack(fill="x", pady=(0, 8))
        row = tk.Frame(hdr, bg=C["CARD"])
        row.pack(fill="x")
        tk.Label(row, text="⚡ Automates & Déclencheurs", bg=C["CARD"], fg=C["ACC"], font=A.FONT_TITLE).pack(side="left")
        self.btn(row, "➕ Nouvel automate", self.new_automate, style="accent", big=True,
                 tip="Assistant simple : choisis QUAND (heure, fichier, carte Arduino / ESP) et QUOI faire. "
                     "Le nouvel automate est créé ÉTEINT : tu l'allumes quand tu veux.").pack(side="right")
        self.btn(row, "🔄 Rafraîchir", self.refresh_automates, style="ghost").pack(side="right", padx=8)
        tk.Label(hdr, text="Un automate, c'est « QUAND ceci arrive → fais cela ». Chaque automate a son interrupteur. "
                          "Tes anciennes règles de Facteur et les déclencheurs de L'Apprenti sont tous ici.",
                 bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=1100, justify="left").pack(anchor="w", pady=(4, 0))
        self.banner_auto = tk.Label(p, text="", bg="#3d2a08", fg=C["ACC2"], font=A.FONT_BOLD, padx=12, pady=8,
                                    wraplength=1200, justify="left", anchor="w")
        self.auto_wrap = tk.Frame(p, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        self.auto_wrap.pack(fill="both", expand=True)
        self.auto_canvas = tk.Canvas(self.auto_wrap, bg=C["DEEP"], highlightthickness=0)
        sb = ttk.Scrollbar(self.auto_wrap, orient="vertical", command=self.auto_canvas.yview)
        self.auto_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.auto_canvas.pack(side="left", fill="both", expand=True)
        self.auto_inner = tk.Frame(self.auto_canvas, bg=C["DEEP"])
        win = self.auto_canvas.create_window((0, 0), window=self.auto_inner, anchor="nw")
        self.auto_inner.bind("<Configure>", lambda _e: self.auto_canvas.configure(scrollregion=self.auto_canvas.bbox("all")))
        self.auto_canvas.bind("<Configure>", lambda e: self.auto_canvas.itemconfigure(win, width=e.width))
        self.auto_canvas.bind("<MouseWheel>", lambda e: self.auto_canvas.yview_scroll(int(-e.delta / 120), "units"))
        foot = tk.Frame(p, bg=C["BG"])
        foot.pack(fill="x", pady=(8, 0))
        self.lbl_cards = tk.Label(foot, text="", bg=C["BG"], fg=C["DIM"], font=A.FONT_SM, justify="left", anchor="w")
        self.lbl_cards.pack(side="left")
        self.btn(foot, "⏰ Régler le déclencheur d'une routine…", lambda: self.show_routines(self.app.tab_trig),
                 style="ghost", tip="Ouvre l'onglet Déclencheurs de la routine choisie (heure, fichier, carte).").pack(side="right")

    def _refresh_automates_banner(self) -> None:
        cfg = read_config()
        paused = bool(cfg.get("pause_globale"))
        running = engine_running()
        msgs = []
        if paused:
            msgs.append("⏸️ La veille automatique est EN PAUSE : aucun automate ne se lance tout seul, même ceux qui sont allumés.")
        if not running:
            msgs.append("⚪ Le moteur d'arrière-plan est arrêté : les automates attendent qu'il soit démarré (page Accueil).")
        if msgs:
            self.banner_auto.configure(text="\n".join(msgs))
            if not self.banner_auto.winfo_ismapped():
                self.banner_auto.pack(fill="x", pady=(0, 8), before=self.auto_wrap)
        else:
            self.banner_auto.pack_forget()
        self._nav_state(running, paused)

    def refresh_automates(self) -> None:
        C, A, app = self.C, self.A, self.app
        self._refresh_automates_banner()
        for w in self.auto_inner.winfo_children():
            w.destroy()
        cfg = read_config()
        rules = cfg.get("regles") or []
        routines = list(app.store.routines)
        if not rules:
            tk.Label(self.auto_inner, text="Aucun automate pour l'instant. Clique « ➕ Nouvel automate » pour en créer un.",
                     bg=C["DEEP"], fg=C["DIM"], font=A.FONT_BODY, padx=14, pady=14).pack(anchor="w")
        for r in rules:
            on = bool(r.get("actif"))
            c = tk.Frame(self.auto_inner, bg=C["CARD"], highlightthickness=1,
                         highlightbackground="#2f8f5b" if on else C["LINE"], padx=12, pady=8)
            c.pack(fill="x", padx=8, pady=5)
            sw = tk.Button(c, text="● ALLUMÉ" if on else "❙❙ ÉTEINT", width=12,
                           command=lambda rid=r.get("id"): self.toggle_rule(rid),
                           bg="#13502f" if on else "#3a3f4d", fg=C["OK"] if on else C["DIM"],
                           activebackground=C["BTN"], relief="flat", bd=0, font=("Segoe UI", 11, "bold"),
                           pady=10, cursor="hand2")
            sw.pack(side="left", padx=(0, 14))
            A.Tooltip(sw, "Clique pour " + ("éteindre" if on else "allumer") + " cet automate. "
                          "Même allumé, il attend si la veille automatique est en pause.")
            col = tk.Frame(c, bg=C["CARD"])
            col.pack(side="left", fill="x", expand=True)
            rid = str(r.get("id", ""))
            src = "🤖 créé par L'Apprenti" if rid.startswith(("apprenti_", "app2_")) else "⚡ règle de Facteur"
            tk.Label(col, text=f"{r.get('nom') or rid}    ({src})", bg=C["CARD"], fg=C["TEXT"],
                     font=("Segoe UI", 12, "bold"), anchor="w").pack(anchor="w")
            tk.Label(col, text=f"QUAND : {describe_trigger(r)}      →      FAIT : {describe_actions(r, routines)}",
                     bg=C["CARD"], fg=C["DIM"], font=A.FONT_BODY, anchor="w", wraplength=1100,
                     justify="left").pack(anchor="w")
            if r.get("note"):
                tk.Label(col, text=str(r.get("note")), bg=C["CARD"], fg="#7f90b3", font=A.FONT_SM,
                         anchor="w", wraplength=1100, justify="left").pack(anchor="w")
        ids = {str(r.get("id")) for r in rules}
        orphans = [x for x in routines if (x.get("declencheur") or {}).get("type") not in (None, "", "aucun")
                   and f"apprenti_{x.get('id')}" not in ids]
        if orphans:
            tk.Label(self.auto_inner, text="Déclencheurs préparés dans une routine, pas encore reliés :",
                     bg=C["DEEP"], fg=C["ACC2"], font=A.FONT_BOLD, padx=10, pady=6).pack(anchor="w", pady=(10, 0))
            for x in orphans:
                d = x.get("declencheur") or {}
                tk.Label(self.auto_inner, text=f"• {x.get('nom')} — {d.get('type')}",
                         bg=C["DEEP"], fg=C["TEXT"], font=A.FONT_BODY, padx=18).pack(anchor="w")
        a = cfg.get("automates") or {}
        wifi = a.get("wifi") or {}
        dossiers = cfg.get("dossiers") or []
        dtxt = ", ".join(("surveillé" if d.get("actif") else "non surveillé") for d in dossiers)
        self.lbl_cards.configure(
            text=f"📶 Cartes Wi-Fi (MQTT) : boîte aux lettres {wifi.get('hote') or '10.0.0.28'}:{wifi.get('port') or 1883}"
                 f" — liaison {'activée' if wifi.get('actif') else 'désactivée'}   •   🔒 canal protégé : "
                 + ", ".join(protected_topics()) + " (jamais utilisé)"
                 + (f"   •   📁 Dossiers surveillés : {dtxt}" if dtxt else ""))

    def toggle_rule(self, rid: str) -> None:
        cfg = read_config()
        rule = next((r for r in (cfg.get("regles") or []) if r.get("id") == rid), None)
        if rule is None:
            return
        new = not bool(rule.get("actif"))
        if new and bool(cfg.get("pause_globale")):
            if not messagebox.askyesno("Allumer cet automate",
                                       f"Allumer « {rule.get('nom')} » ?\n\nLa veille automatique est EN PAUSE : "
                                       "il restera sagement en attente jusqu'à ce que tu rendes la veille ACTIVE.",
                                       parent=self.app):
                return
        rule["actif"] = new
        try:
            write_config(cfg)
            self.M.log_event("INFO", f"Automate « {rule.get('nom')} » " + ("allumé" if new else "éteint")
                             + " depuis L'Apprenti 2.0")
        except Exception as ex:
            messagebox.showinfo("Automates", f"Impossible d'enregistrer : {ex}", parent=self.app)
        self.refresh_automates()

    def new_automate(self) -> None:
        AutomateWizard(self)

    # ------------------------------------------------------------ 🧠 Assistant IA
    def _build_ai(self) -> None:
        C, A = self.C, self.A
        p = tk.Frame(self.app, bg=C["BG"])
        self.pages["ia"] = p
        box = self.card(p, padx=18, pady=14)
        box.pack(fill="both", expand=True)
        h = tk.Frame(box, bg=C["CARD"])
        h.pack(fill="x")
        tk.Label(h, text="🧠 Assistant IA local", bg=C["CARD"], fg=C["ACC"], font=A.FONT_TITLE).pack(side="left")
        self.btn(h, "🔄 Revérifier", self._refresh_ai_status, style="ghost").pack(side="right")
        self.lbl_ai2_status = tk.Label(box, text="Vérification…", bg="#122638", fg=C["TEXT"], font=A.FONT_BOLD,
                                       padx=10, pady=6, anchor="w")
        self.lbl_ai2_status.pack(fill="x", pady=(8, 10))
        tk.Label(box, text="Dis avec tes mots ce que tu aimerais faire. L'IA te propose une routine : tu la vérifies avant "
                          "de l'ajouter. Rien n'est exécuté et rien n'est envoyé sur internet.",
                 bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=1100, justify="left").pack(anchor="w")
        chips = tk.Frame(box, bg=C["CARD"])
        chips.pack(fill="x", pady=(6, 6))
        for ex in ("Ouvre le Bloc-notes et écris Bonjour !",
                   "Ouvre la Calculatrice à droite et le Bloc-notes à gauche",
                   "Range mes téléchargements par type de fichier",
                   "Ouvre mon dossier Documents"):
            self.btn(chips, f"💡 {ex}", lambda e=ex: self._ai_fill(e), style="ghost").pack(side="left", padx=(0, 6))
        self.txt_ai2 = tk.Text(box, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"], height=3,
                               font=("Segoe UI", 12), relief="flat")
        self.txt_ai2.pack(fill="x", pady=(0, 8))
        r = tk.Frame(box, bg=C["CARD"])
        r.pack(fill="x", pady=(0, 6))
        self.btn_ai2 = self.btn(r, "✨ Proposer une routine (sans exécuter)", self._ai_ask, style="accent", big=True,
                                tip="L'IA locale qwen2.5:7b prépare un plan vérifié. Rien ne se lance sans ton accord.")
        self.btn_ai2.pack(side="left")
        self.lbl_ai2_state = tk.Label(r, text="", bg=C["CARD"], fg=C["ACC2"], font=A.FONT_BODY)
        self.lbl_ai2_state.pack(side="left", padx=8)
        tk.Label(box, text="💡 Pour un automate (« chaque matin à 8 h, ouvre… ») : demande d'abord la routine ici, "
                          "puis relie-la à une heure avec « ➕ Nouvel automate » dans ⚡ Automates & Déclencheurs.",
                 bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM, wraplength=1100, justify="left").pack(anchor="w")
        self.txt_ai2_plan = tk.Text(box, bg=C["DEEP"], fg=C["TEXT"], height=8, font=A.FONT_BODY, relief="flat",
                                    state="disabled")
        self.txt_ai2_plan.pack(fill="both", expand=True, pady=(6, 8))
        self.pending_ai2: Optional[Dict[str, Any]] = None
        self.btn_ai2_keep = self.btn(box, "✅ Ajouter à mes routines (pour vérifier et approuver)", self._ai_keep,
                                     style="ok", big=True)
        self.btn_ai2_keep.pack(anchor="w")
        self.btn_ai2_keep.configure(state="disabled")

    def _refresh_ai_status(self) -> None:
        self._refresh_ollama_summary()

    def _ai_fill(self, text: str) -> None:
        self.txt_ai2.delete("1.0", "end")
        self.txt_ai2.insert("1.0", text)

    def _ai_set(self, text: str) -> None:
        self.txt_ai2_plan.configure(state="normal")
        self.txt_ai2_plan.delete("1.0", "end")
        self.txt_ai2_plan.insert("1.0", text)
        self.txt_ai2_plan.configure(state="disabled")

    def _ai_ask(self) -> None:
        demande = self.txt_ai2.get("1.0", "end-1c").strip()
        if not demande:
            return
        self.btn_ai2.configure(state="disabled")
        self.btn_ai2_keep.configure(state="disabled")
        self.lbl_ai2_state.configure(text="⏳ L'IA locale réfléchit…")
        self._ai_set("Réflexion en cours avec l'IA locale sur ton PC…")

        def work():
            ok, routine, msg = self.M.ask_ollama_plan(demande)

            def done():
                self.btn_ai2.configure(state="normal")
                if ok and routine:
                    self.pending_ai2 = routine
                    lines = [f"📌 {routine['nom']}", f"💬 {msg}", ""]
                    for i, st in enumerate(routine["etapes"], 1):
                        lines.append(f"  {i}. {self.M.describe_step_fr(st)}")
                    lines.append("\n🔒 Rien n'a été exécuté. Ajoute-la, essaie-la sans agir, puis approuve-la si elle te plaît.")
                    self._ai_set("\n".join(lines))
                    self.btn_ai2_keep.configure(state="normal")
                    self.lbl_ai2_state.configure(text="✅ Proposition prête à vérifier !", fg=self.C["OK"])
                else:
                    self.pending_ai2 = None
                    self._ai_set(f"ℹ {msg}")
                    self.lbl_ai2_state.configure(text="Pas de proposition retenue", fg=self.C["WARN"])
            self.app.ui_q.put(done)
        threading.Thread(target=work, daemon=True).start()

    def _ai_keep(self) -> None:
        if not self.pending_ai2:
            return
        r = self.app.store.upsert(self.pending_ai2)
        self.pending_ai2 = None
        self.btn_ai2_keep.configure(state="disabled")
        self.app.current_id = r["id"]
        self.app._refresh_routine_list()
        self.app._select_routine(r["id"])
        self.show_routines(self.app.tab_main)
        try:
            self.app.lbl_prog.configure(text="✨ Routine IA ajoutée ! Essaie-la sans agir, puis approuve-la si elle te plaît.",
                                        fg=self.C["OK"])
        except Exception:
            pass

    # ------------------------------------------------------------ ⚙️ Mode Avancé
    def _build_advanced(self) -> None:
        C, A = self.C, self.A
        p = tk.Frame(self.app, bg=C["BG"])
        self.pages["avance"] = p
        top = self.card(p, padx=16, pady=10)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="⚙️ Mode Avancé", bg=C["CARD"], fg=C["ACC"], font=A.FONT_TITLE).pack(side="left")
        self.btn(top, "🔄 Rafraîchir", self.refresh_advanced, style="ghost").pack(side="right")
        self.btn(top, "📂 Ouvrir le dossier des journaux", self.open_logs, style="ghost",
                 tip="Ouvre le dossier privé où sont rangés les journaux.").pack(side="right", padx=8)
        self.btn(top, "🧰 Ancienne fenêtre de Facteur", self.open_old_facteur, style="ghost",
                 tip="Ouvre l'ancienne fenêtre complète de Facteur (cartes, commandes signées, réglages fins), au besoin.").pack(side="right", padx=8)

        mid = tk.Frame(p, bg=C["BG"])
        mid.pack(fill="x", pady=(0, 8))
        for i in range(3):
            mid.columnconfigure(i, weight=1, uniform="a")
        self.adv_labels: Dict[str, tk.Label] = {}
        for i, (k, t) in enumerate((("moteur", "🛠️ Moteur d'arrière-plan (ancien Facteur)"),
                                    ("file", "📨 Commandes à distance signées (.padawan)"),
                                    ("diag", "🩺 Diagnostic"))):
            c = self.card(mid, padx=14, pady=10)
            c.grid(row=0, column=i, sticky="nsew", padx=5)
            tk.Label(c, text=t, bg=C["CARD"], fg=C["ACC2"], font=A.FONT_BOLD).pack(anchor="w")
            lab = tk.Label(c, text="…", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BODY, justify="left",
                           anchor="nw", wraplength=420)
            lab.pack(anchor="w", fill="both", expand=True, pady=(4, 0))
            self.adv_labels[k] = lab
        rowb = tk.Frame(mid, bg=C["BG"])
        rowb.grid(row=1, column=0, sticky="w", padx=5, pady=(6, 0))
        self.btn_engine2 = self.btn(rowb, "", self.toggle_engine, style="ghost")
        self.btn_engine2.pack(side="left")

        logs = tk.Frame(p, bg=C["BG"])
        logs.pack(fill="both", expand=True)
        logs.columnconfigure(0, weight=1, uniform="l")
        logs.columnconfigure(1, weight=1, uniform="l")
        logs.rowconfigure(1, weight=1)
        self.log_texts: Dict[str, tk.Text] = {}
        for i, (k, t) in enumerate((("apprenti", "📖 Journal de L'Apprenti"), ("facteur", "📖 Journal du moteur (Facteur)"))):
            tk.Label(logs, text=t, bg=C["BG"], fg=C["ACC2"], font=A.FONT_BOLD).grid(row=0, column=i, sticky="w", padx=6)
            tx = tk.Text(logs, bg=C["DEEP"], fg=C["TEXT"], font=("Consolas", 9), relief="flat", wrap="none")
            tx.grid(row=1, column=i, sticky="nsew", padx=6, pady=4)
            self.log_texts[k] = tx

    def refresh_advanced(self) -> None:
        cfg = read_config()
        running = engine_running()
        paused = bool(cfg.get("pause_globale"))
        self.adv_labels["moteur"].configure(
            text=("🟢 En marche" if running else "⚪ Arrêté") + "\n"
                 + ("⏸️ Veille automatique : EN PAUSE" if paused else "▶️ Veille automatique : ACTIVE")
                 + f"\n{len(cfg.get('regles') or [])} automate(s) dans la configuration")
        self.btn_engine2.configure(text="⏹️ Arrêter le moteur" if running else "▶️ Démarrer le moteur")
        _d, n = count_commands()
        rem = cfg.get("remote") or {}
        self.adv_labels["file"].configure(
            text=f"Réception {'activée' if rem.get('actif') else 'désactivée'} • validité {rem.get('expire_sec', '?')} s\n"
                 f"{n} fichier(s) en attente\nSignature HMAC + clé protégée par Windows : inchangées")
        self.adv_labels["diag"].configure(text="Diagnostic en cours…")

        def work():
            try:
                ok_o, _models, _m = self.M.ollama_status(timeout=1.5)
            except Exception:
                ok_o = False
            wifi = (cfg.get("automates") or {}).get("wifi") or {}
            host = wifi.get("hote") or "10.0.0.28"
            port = int(wifi.get("port") or 1883)
            ok_m = probe_tcp(host, port, 1.5)
            flag = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Padawan", "Facteur", "demarrage_desactive.flag")
            txt = (f"IA locale Ollama : {'🟢 répond' if ok_o else '⚪ ne répond pas'}\n"
                   f"Cartes Wi-Fi {host}:{port} : {'🟢 joignable' if ok_m else '⚪ non joignable'}\n"
                   f"Canal protégé : {', '.join(protected_topics())}\n"
                   f"Démarrage auto du moteur désactivé : {'oui' if os.path.isfile(flag) else 'non'}")
            try:
                self.app.ui_q.put(lambda: self.adv_labels["diag"].configure(text=txt))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()
        for k, path in (("apprenti", os.path.join(facteur_dir(), "apprenti", "apprenti.log")),
                        ("facteur", os.path.join(facteur_dir(), "facteur.log"))):
            tx = self.log_texts[k]
            tx.configure(state="normal")
            tx.delete("1.0", "end")
            tx.insert("1.0", "\n".join(tail_text(path, 150)) or "(journal vide)")
            tx.see("end")
            tx.configure(state="disabled")

    def open_logs(self) -> None:
        try:
            os.startfile(facteur_dir())  # type: ignore[attr-defined]
        except Exception:
            pass

    def open_old_facteur(self) -> None:
        try:
            env = dict(os.environ)
            env["FACTEUR_ANCIENNE_FENETRE"] = "1"
            subprocess.Popen([pythonw(), os.path.join(HERE, "facteur1.py")], cwd=HERE, env=env, creationflags=NOWIN)
        except Exception:
            pass


# ================================================================ assistant « ➕ Nouvel automate »
class AutomateWizard(tk.Toplevel):
    def __init__(self, fu: Fusion) -> None:
        super().__init__(fu.app)
        self.fu = fu
        C, A = fu.C, fu.A
        self.C = C
        self.title("➕ Nouvel automate")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        self.geometry("780x660")
        try:
            self.grab_set()
        except Exception:
            pass
        tk.Label(self, text="➕ Nouvel automate", bg=C["BG"], fg=C["ACC"], font=A.FONT_TITLE).pack(anchor="w", padx=18, pady=(14, 2))
        tk.Label(self, text="3 petites questions. Le nouvel automate sera créé ÉTEINT (en pause) : tu l'allumeras quand tu voudras.",
                 bg=C["BG"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=720, justify="left").pack(anchor="w", padx=18)

        tk.Label(self, text="1) QUAND ?", bg=C["BG"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w", padx=18, pady=(12, 4))
        self.v_kind = tk.StringVar(value="heure")
        krow = tk.Frame(self, bg=C["BG"])
        krow.pack(fill="x", padx=18)
        for val, lab in (("heure", "⏰ À une heure"), ("fichier", "📁 Quand un fichier arrive"),
                         ("carte", "📶 Ma carte Arduino / ESP")):
            tk.Radiobutton(krow, text=lab, variable=self.v_kind, value=val, command=self._fields, indicatoron=False,
                           bg=C["CARD"], fg=C["TEXT"], selectcolor=C["SEL"], activebackground=C["BTN"],
                           font=A.FONT_BOLD, relief="flat", padx=14, pady=8, cursor="hand2").pack(side="left", padx=(0, 8))
        self.detail = tk.Frame(self, bg=C["PANEL"], padx=12, pady=10)
        self.detail.pack(fill="x", padx=18, pady=8)
        self.v_heure = tk.StringVar(value="08:00")
        self.v_dossier = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Downloads"))
        self.v_motif = tk.StringVar(value="*.pdf")
        self.v_sujet = tk.StringVar(value="padawan/bureau/bouton")

        tk.Label(self, text="2) QUOI FAIRE ?", bg=C["BG"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w", padx=18, pady=(8, 4))
        self.choices: Dict[str, Tuple[str, Any]] = {}
        vals: List[str] = []
        for r in fu.app.store.routines:
            if fu.M.is_routine_approved(r):
                lab = f"🤖 Lancer la routine : {r.get('nom')}"
                self.choices[lab] = ("routine", r)
                vals.append(lab)
        for lab, t in (("🔔 Afficher un petit avis", "notifier"), ("📝 Écrire dans le journal", "journal"),
                       ("📄 Copier les PDF dans Documents\\PDF", "pdf")):
            self.choices[lab] = (t, None)
            vals.append(lab)
        self._all_vals = vals
        self.v_action = tk.StringVar(value=vals[0] if vals else "")
        self.cb_action = ttk.Combobox(self, textvariable=self.v_action, values=vals, state="readonly", font=A.FONT_BODY)
        self.cb_action.pack(fill="x", padx=18)
        tk.Label(self, text="Seules les routines APPROUVÉES peuvent être lancées par un automate.",
                 bg=C["BG"], fg=C["DIM"], font=A.FONT_SM).pack(anchor="w", padx=18, pady=(2, 0))

        tk.Label(self, text="3) NOM DE L'AUTOMATE (facultatif)", bg=C["BG"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w", padx=18, pady=(10, 4))
        self.v_nom = tk.StringVar(value="")
        tk.Entry(self, textvariable=self.v_nom, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                 relief="flat", font=A.FONT_BODY).pack(fill="x", padx=18, ipady=5)
        self.lbl_msg = tk.Label(self, text="", bg=C["BG"], fg=C["WARN"], font=A.FONT_BODY, wraplength=720, justify="left")
        self.lbl_msg.pack(anchor="w", padx=18, pady=(8, 0))
        row = tk.Frame(self, bg=C["BG"])
        row.pack(fill="x", padx=18, pady=14, side="bottom")
        A.mk_btn(row, "✅ Créer (éteint)", self._create, style="ok", big=True).pack(side="right")
        A.mk_btn(row, "Annuler", self.destroy, style="ghost", big=True).pack(side="right", padx=8)
        self._fields()

    def _entry(self, label: str, var: tk.StringVar, width: int = 40) -> None:
        tk.Label(self.detail, text=label, bg=self.C["PANEL"], fg=self.C["TEXT"], font=self.fu.A.FONT_BOLD).pack(anchor="w")
        tk.Entry(self.detail, textvariable=var, bg=self.C["ENTRY"], fg=self.C["TEXT"], insertbackground=self.C["TEXT"],
                 relief="flat", width=width, font=self.fu.A.FONT_BODY).pack(anchor="w", ipady=4, pady=(2, 6))

    def _fields(self) -> None:
        for w in self.detail.winfo_children():
            w.destroy()
        k = self.v_kind.get()
        vals = [v for v in self._all_vals if "Copier les PDF" not in v or k == "fichier"]
        if k == "heure":
            self._entry("Heure chaque jour (heures:minutes, ex. 08:00) :", self.v_heure, 12)
        elif k == "fichier":
            self._entry("Dossier à surveiller :", self.v_dossier, 60)
            self._entry("Genre de fichier (ex. *.pdf, *.jpg, * pour tous) :", self.v_motif, 20)
        else:
            self._entry("Signal de la carte (canal Wi-Fi MQTT, ex. padawan/bureau/bouton) :", self.v_sujet, 50)
            tk.Label(self.detail, text="🔒 Le canal de la télécommande (buggy/#) est protégé et ne peut pas servir de déclencheur.",
                     bg=self.C["PANEL"], fg=self.C["DIM"], font=self.fu.A.FONT_SM).pack(anchor="w")
        self.cb_action.configure(values=vals)
        if self.v_action.get() not in vals and vals:
            self.v_action.set(vals[0])

    def _create(self) -> None:
        k = self.v_kind.get()
        kind, payload = self.choices.get(self.v_action.get(), ("", None))
        if not kind:
            self.lbl_msg.configure(text="Choisis quoi faire.")
            return
        rule: Dict[str, Any] = {
            "id": "app2_" + uuid.uuid4().hex[:8],
            "nom": "", "actif": False, "dossiers": [], "recursif": False, "masque": "*", "extensions": [],
            "regex": "", "taille_min": 0, "taille_max": 0, "age_min": 0, "age_max": 0, "intervalle": 30,
            "evenementiel": True,
            "horaire": {"actif": False, "debut": "08:00", "fin": "22:00", "jours": [0, 1, 2, 3, 4, 5, 6]},
            "max_par_passe": 50, "actions": [], "confirmer": False,
            "note": "Créé avec L'Apprenti 2.0 (éteint).",
        }
        quand = ""
        if k == "heure":
            h = self.v_heure.get().strip()
            if not re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", h):
                self.lbl_msg.configure(text="Écris l'heure comme ceci : 08:00 ou 17:30.")
                return
            rule["declencheur"] = {"type": "heure", "mode": "heure", "heure": h}
            quand = f"à {h}"
        elif k == "fichier":
            d = self.v_dossier.get().strip()
            if not d or not os.path.isdir(d):
                self.lbl_msg.configure(text="Ce dossier n'existe pas. Vérifie le chemin.")
                return
            rule["dossiers"] = [d]
            rule["masque"] = self.v_motif.get().strip() or "*"
            rule["declencheur"] = {"type": "fichier"}
            quand = f"quand un fichier {rule['masque']} arrive"
        else:
            s = self.v_sujet.get().strip()
            if not s:
                self.lbl_msg.configure(text="Écris le signal de la carte.")
                return
            if topic_is_protected(s):
                self.lbl_msg.configure(text="🔒 Ce canal est protégé (télécommande). Choisis un autre signal, "
                                           "par exemple padawan/bureau/bouton.")
                return
            rule["declencheur"] = {"type": "wifi", "sujet": s, "filtre": ""}
            quand = f"quand la carte envoie « {s} »"
        if kind == "routine":
            r = payload
            rule["actions"] = [{"type": "routine", "routine_id": r["id"]}]
            quoi = f"lancer « {r.get('nom')} »"
        elif kind == "notifier":
            rule["actions"] = [{"type": "notifier", "message": "Automate : {nom_ext}" if k == "fichier" else "Automate déclenché"}]
            quoi = "afficher un avis"
        elif kind == "journal":
            rule["actions"] = [{"type": "journal", "texte": "Automate déclenché"}]
            quoi = "écrire dans le journal"
        else:
            rule["actions"] = [{"type": "copier", "dest": os.path.join(os.path.expanduser("~"), "Documents", "PDF"),
                                "par_type": False}]
            quoi = "copier dans Documents\\PDF"
        rule["nom"] = self.v_nom.get().strip() or f"{quand[:1].upper() + quand[1:]} : {quoi}"
        cfg = read_config()
        if not cfg:
            self.lbl_msg.configure(text="Configuration introuvable.")
            return
        cfg.setdefault("regles", []).append(rule)
        try:
            write_config(cfg)
            self.fu.M.log_event("INFO", f"Nouvel automate créé ÉTEINT : {rule['nom']}")
        except Exception as ex:
            self.lbl_msg.configure(text=f"Impossible d'enregistrer : {ex}")
            return
        self.destroy()
        self.fu.refresh_automates()
