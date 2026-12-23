# -*- coding: utf-8 -*-
"""
L'Apprenti — Assistant local de routines Windows pour Facteur (Padawan Suite).

Convivial pour les débutants : gros boutons souris, français simple, bulles d'aide,
mode essai sans risque, arrêt d'urgence global (Ctrl+Alt+Échap / Pause + bouton STOP),
« Montre-moi » (enregistrement volontaire), déclencheurs (heure, fichier, Arduino/Facteur)
et IA locale facultative (Ollama 127.0.0.1 qwen2.5:7b).

Options CLI :
  --selftest                 vérifications rapides sans interface
  --shot chemin.png          ouvre la fenêtre, capture SA fenêtre seulement et ferme
  --trigger ID [--source S]  lance une routine approuvée par son identifiant (compte à rebours)
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional

IS_WIN = sys.platform.startswith("win")


def _enable_dpi_awareness() -> None:
    """Netteté parfaite à 100 % / 125 % / 150 % avant la création de Tk."""
    if not IS_WIN:
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    for fn in (
        lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2),
        lambda: ctypes.windll.shcore.SetProcessDpiAwareness(1),
        lambda: ctypes.windll.user32.SetProcessDPIAware(),
    ):
        try:
            fn()
            return
        except Exception:
            pass


_enable_dpi_awareness()

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import facteur_apprenti_moteur as M

# Palette Cosmos / Padawan sobre et très lisible
C = {
    "BG": "#0f1724",
    "PANEL": "#16213a",
    "CARD": "#1c2a48",
    "DEEP": "#0a101d",
    "TEXT": "#e8eefc",
    "DIM": "#9fb0d0",
    "ACC": "#3ad1c2",
    "ACC_H": "#58e2d4",
    "ONACC": "#06121f",
    "ACC2": "#ffcc55",
    "BTN": "#24406e",
    "BTNH": "#2f5596",
    "LINE": "#2a3b63",
    "OK": "#55ff99",
    "WARN": "#ffb84d",
    "ERR": "#ff4d6d",
    "ERR_H": "#ff6b85",
    "ENTRY": "#0b1220",
    "SEL": "#2f5597",
}

FONT_TITLE = ("Segoe UI", 16, "bold")
FONT_H2 = ("Segoe UI", 12, "bold")
FONT_BODY = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_SM = ("Segoe UI", 9)
FONT_BIG_BTN = ("Segoe UI", 10, "bold")


# ================================================================ Bulle d'aide (Tooltip)
class Tooltip:
    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget = widget
        self.text = text
        self.tip: Optional[tk.Toplevel] = None
        self._after_id: Optional[str] = None
        widget.bind("<Enter>", self._sched, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _sched(self, _e=None) -> None:
        self._hide()
        self._after_id = self.widget.after(450, self._show)

    def _show(self) -> None:
        if self.tip is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 14
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tw.attributes("-topmost", True)
            lbl = tk.Label(
                tw, text=self.text, bg="#081020", fg=C["TEXT"],
                font=FONT_SM, padx=10, pady=6, wraplength=340, justify="left",
                relief="solid", bd=1,
            )
            lbl.pack()
            self.tip = tw
        except Exception:
            self.tip = None

    def _hide(self, _e=None) -> None:
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None


def mk_btn(parent, text: str, cmd, *, style: str = "normal", tip: str = "", big: bool = False) -> tk.Button:
    bg, fg, abg = C["BTN"], C["TEXT"], C["BTNH"]
    if style == "accent":
        bg, fg, abg = C["ACC"], C["ONACC"], C["ACC_H"]
    elif style == "danger":
        bg, fg, abg = C["ERR"], "#ffffff", C["ERR_H"]
    elif style == "ok":
        bg, fg, abg = "#1e7a4c", "#ffffff", "#269960"
    elif style == "ghost":
        bg, fg, abg = C["CARD"], C["TEXT"], C["BTN"]
    b = tk.Button(
        parent, text=text, command=cmd, bg=bg, fg=fg,
        activebackground=abg, activeforeground=fg,
        relief="flat", bd=0, cursor="hand2",
        font=FONT_BIG_BTN if big else FONT_BOLD,
        padx=14 if big else 10, pady=8 if big else 5,
    )
    if tip:
        Tooltip(b, tip)
    return b


# ================================================================ Bandeau STOP flottant (toujours visible)
class FloatingStopBar(tk.Toplevel):
    """Petit bandeau rouge toujours au-dessus pendant l'enregistrement ou l'exécution."""

    def __init__(self, master: tk.Misc, message: str, on_stop: Callable[[], None]) -> None:
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=C["ERR"])
        fr = tk.Frame(self, bg="#2a0a14", padx=14, pady=8, highlightthickness=2, highlightbackground=C["ERR"])
        fr.pack(fill="both", expand=True)
        self.lbl = tk.Label(fr, text=message, bg="#2a0a14", fg="#ffffff", font=FONT_BIG_BTN)
        self.lbl.pack(side="left", padx=(0, 14))
        b = tk.Button(
            fr, text="🛑 STOP", command=on_stop, bg=C["ERR"], fg="#ffffff",
            activebackground=C["ERR_H"], activeforeground="#ffffff",
            font=("Segoe UI", 12, "bold"), relief="flat", padx=16, pady=4, cursor="hand2",
        )
        b.pack(side="right")
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        w = max(420, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+14")

    def set_text(self, message: str) -> None:
        try:
            self.lbl.configure(text=message)
        except Exception:
            pass


# ================================================================ Compte à rebours annulable (Étape 3)
def show_countdown_dialog(master: Optional[tk.Misc], routine_name: str, source: str, seconds: int = 5) -> bool:
    """Affiche un compte à rebours visible et annulable avant de prendre la souris."""
    own_root = master is None
    win = tk.Tk() if own_root else tk.Toplevel(master)
    win.title("L'Apprenti — Lancement automatique")
    win.configure(bg=C["PANEL"])
    win.attributes("-topmost", True)
    win.resizable(False, False)

    decision = {"go": True, "done": False}
    rem = {"s": max(1, int(seconds))}

    fr = tk.Frame(win, bg=C["PANEL"], padx=22, pady=18)
    fr.pack(fill="both", expand=True)
    tk.Label(fr, text="🤖 Lancement automatique imminent", bg=C["PANEL"], fg=C["ACC2"], font=FONT_H2).pack(anchor="w")
    tk.Label(
        fr,
        text=f"Déclencheur : {source}\nRoutine approuvée : « {routine_name} »",
        bg=C["PANEL"], fg=C["TEXT"], font=FONT_BODY, justify="left",
    ).pack(anchor="w", pady=(6, 10))
    lbl_cnt = tk.Label(fr, text="", bg=C["PANEL"], fg=C["ACC"], font=("Segoe UI", 14, "bold"))
    lbl_cnt.pack(pady=(0, 12))

    def _cancel():
        decision["go"] = False
        decision["done"] = True
        win.destroy()

    def _now():
        decision["go"] = True
        decision["done"] = True
        win.destroy()

    row = tk.Frame(fr, bg=C["PANEL"])
    row.pack(fill="x")
    mk_btn(row, "❌ Annuler", _cancel, style="danger", big=True).pack(side="left", padx=(0, 10))
    mk_btn(row, "▶ Lancer tout de suite", _now, style="accent", big=True).pack(side="right")

    win.protocol("WM_DELETE_WINDOW", _cancel)
    win.bind("<Escape>", lambda _e: _cancel())

    def _tick():
        if decision["done"]:
            return
        if rem["s"] <= 0:
            _now()
            return
        lbl_cnt.configure(text=f"Prise en main dans {rem['s']} seconde(s)…")
        rem["s"] -= 1
        win.after(1000, _tick)

    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = max(440, win.winfo_reqwidth()), win.winfo_reqheight()
    win.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
    _tick()
    if own_root:
        win.mainloop()
    else:
        win.grab_set()
        win.wait_window()
    return bool(decision["go"])


# ================================================================ Éditeur d'une étape (100 % souris)
class StepEditorDialog(tk.Toplevel):
    """Dialogue simple en français pour ajouter ou modifier une étape."""

    def __init__(self, master: tk.Misc, step: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(master)
        self.title("Étape de la routine")
        self.configure(bg=C["PANEL"])
        self.transient(master)
        self.grab_set()
        self.resizable(False, False)
        self.result: Optional[Dict[str, Any]] = None
        self.step = dict(step) if step else {"action": "ouvrir", "cible": "Bloc-notes"}

        wrap = tk.Frame(self, bg=C["PANEL"], padx=18, pady=14)
        wrap.pack(fill="both", expand=True)

        tk.Label(wrap, text="Que doit faire L'Apprenti ?", bg=C["PANEL"], fg=C["ACC"], font=FONT_H2).pack(anchor="w")
        self.v_act = tk.StringVar(value=self.step.get("action") or "ouvrir")
        labels = [M.ACTION_LABELS_FR[k] for k in M.ALLOWED_ACTIONS]
        self._label_to_key = {M.ACTION_LABELS_FR[k]: k for k in M.ALLOWED_ACTIONS}
        self.v_act_label = tk.StringVar(value=M.ACTION_LABELS_FR.get(self.v_act.get(), labels[0]))
        cb = ttk.Combobox(wrap, textvariable=self.v_act_label, values=labels, state="readonly", width=46, font=FONT_BODY)
        cb.pack(fill="x", pady=(6, 12))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_fields())

        self.fields_frame = tk.Frame(wrap, bg=C["CARD"], padx=14, pady=12, highlightthickness=1, highlightbackground=C["LINE"])
        self.fields_frame.pack(fill="x", pady=(0, 12))
        self.vars: Dict[str, Any] = {}
        self._rebuild_fields()

        btns = tk.Frame(wrap, bg=C["PANEL"])
        btns.pack(fill="x")
        mk_btn(btns, "Annuler", self.destroy, style="ghost").pack(side="left")
        mk_btn(btns, "✅ Enregistrer l'étape", self._save, style="accent").pack(side="right")

        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = max(500, self.winfo_reqwidth()), self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    def _add_entry(self, label: str, key: str, default: str = "", hint: str = "") -> tk.Entry:
        tk.Label(self.fields_frame, text=label, bg=C["CARD"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w", pady=(4, 2))
        v = tk.StringVar(value=str(self.step.get(key, default)))
        self.vars[key] = v
        e = tk.Entry(self.fields_frame, textvariable=v, bg=C["ENTRY"], fg=C["TEXT"],
                     insertbackground=C["TEXT"], relief="flat", font=FONT_BODY, width=48)
        e.pack(fill="x", ipady=5)
        if hint:
            tk.Label(self.fields_frame, text=hint, bg=C["CARD"], fg=C["DIM"], font=FONT_SM).pack(anchor="w", pady=(2, 4))
        return e

    def _rebuild_fields(self) -> None:
        for w in self.fields_frame.winfo_children():
            w.destroy()
        self.vars.clear()
        act = self._label_to_key.get(self.v_act_label.get(), "ouvrir")
        self.v_act.set(act)

        if act == "ouvrir":
            self._add_entry("Programme, dossier ou fichier :", "cible", "Bloc-notes",
                            "Exemples : Bloc-notes, Calculatrice, Paint, Téléchargements, Documents, ou un chemin de fichier.")
            row = tk.Frame(self.fields_frame, bg=C["CARD"])
            row.pack(fill="x", pady=(6, 0))
            for quick in ("Bloc-notes", "Calculatrice", "Explorateur", "Téléchargements", "Documents"):
                mk_btn(row, quick, lambda q=quick: self.vars["cible"].set(q), style="ghost").pack(side="left", padx=2)
            mk_btn(row, "📁 Parcourir…", self._pick_file, style="ghost").pack(side="right")
        elif act == "attendre_fenetre":
            self._add_entry("Mot présent dans le titre de la fenêtre :", "titre", "Bloc-notes")
            self._add_entry("Temps d'attente maximum (secondes) :", "delai", "8")
        elif act == "placer_fenetre":
            self._add_entry("Mot présent dans le titre de la fenêtre :", "titre", "Bloc-notes")
            tk.Label(self.fields_frame, text="Position à l'écran :", bg=C["CARD"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w", pady=(6, 2))
            v = tk.StringVar(value=self.step.get("position") or "gauche")
            self.vars["position"] = v
            ttk.Combobox(self.fields_frame, textvariable=v, values=list(M.ALLOWED_POSITIONS.keys()),
                         state="readonly", width=24, font=FONT_BODY).pack(anchor="w")
        elif act == "cliquer_bouton":
            self._add_entry("Fenêtre (un mot du titre) :", "fenetre", "", "Vide = fenêtre active.")
            self._add_entry("Nom exact du bouton ou menu :", "nom", "",
                            "L'Apprenti cherche le bouton par son nom (Windows UI Automation), jamais à l'aveugle.")
            tk.Label(self.fields_frame, text="Genre d'élément :", bg=C["CARD"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w", pady=(6, 2))
            v = tk.StringVar(value=self.step.get("type_controle") or "Bouton")
            self.vars["type_controle"] = v
            ttk.Combobox(self.fields_frame, textvariable=v, values=list(M.ALLOWED_CONTROL_TYPES.keys()),
                         state="readonly", width=20, font=FONT_BODY).pack(anchor="w")
        elif act == "ecrire_texte":
            self._add_entry("Fenêtre (optionnel) :", "fenetre", "")
            self._add_entry("Nom du champ (optionnel) :", "champ", "", "Laisse vide pour écrire là où est le curseur.")
            tk.Label(self.fields_frame, text="Texte à écrire :", bg=C["CARD"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w", pady=(6, 2))
            txt = tk.Text(self.fields_frame, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                          height=4, width=48, font=FONT_BODY, relief="flat")
            txt.insert("1.0", str(self.step.get("texte") or ""))
            txt.pack(fill="x")
            self.vars["_texte_widget"] = txt
        elif act == "raccourci":
            self._add_entry("Fenêtre (optionnel) :", "fenetre", "")
            tk.Label(self.fields_frame, text="Raccourci clavier sûr :", bg=C["CARD"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w", pady=(6, 2))
            v = tk.StringVar(value=self.step.get("touches") or "Ctrl+S")
            self.vars["touches"] = v
            ttk.Combobox(self.fields_frame, textvariable=v, values=sorted(M.ALLOWED_SHORTCUTS),
                         state="readonly", width=20, font=FONT_BODY).pack(anchor="w")
        elif act == "pause":
            self._add_entry("Durée de la pause (secondes, ex. 1 ou 2.5) :", "secondes", "1")
        elif act == "ranger_fichiers":
            self._add_entry("Dossier à ranger :", "dossier", "Téléchargements",
                            "Exemples : Téléchargements, Bureau, Documents, ou un chemin.")
            self._add_entry("Filtre de nom optionnel (ex. *.pdf) :", "motif", "", "Laisse vide pour tous les types.")
            v = tk.BooleanVar(value=bool(self.step.get("apercu_seulement", True)))
            self.vars["apercu_seulement"] = v
            tk.Checkbutton(
                self.fields_frame, text="Aperçu seulement (ne déplace rien encore)",
                variable=v, bg=C["CARD"], fg=C["TEXT"], selectcolor=C["ENTRY"],
                activebackground=C["CARD"], activeforeground=C["TEXT"], font=FONT_BODY,
            ).pack(anchor="w", pady=(6, 0))

    def _pick_file(self) -> None:
        p = filedialog.askopenfilename(parent=self, title="Choisir un fichier")
        if p:
            self.vars["cible"].set(p)

    def _save(self) -> None:
        act = self.v_act.get()
        out: Dict[str, Any] = {"action": act}
        for k, v in self.vars.items():
            if k == "_texte_widget":
                out["texte"] = v.get("1.0", "end-1c")
            elif isinstance(v, tk.BooleanVar):
                out[k] = bool(v.get())
            else:
                val = v.get().strip()
                if k in ("delai", "secondes"):
                    try:
                        out[k] = float(val.replace(",", "."))
                    except Exception:
                        out[k] = val
                elif val or k in ("cible", "titre", "nom", "dossier"):
                    out[k] = val
        ok, err = M.validate_step(out, 1)
        if not ok:
            messagebox.showwarning("Étape invalide", err, parent=self)
            return
        self.result = out
        self.destroy()


# ================================================================ Fenêtre principale : L'Apprenti
class ApprentiApp(tk.Tk):
    def __init__(self, *, shot_path: str = "", shot_small: bool = False, no_activate: bool = False,
                 tour_demo: bool = False, shot_tab: str = "", start_page: str = "") -> None:
        super().__init__()
        self.shot_path = shot_path
        self.shot_small = shot_small
        self.no_activate = no_activate or bool(shot_path)
        self.tour_demo = tour_demo
        self.shot_tab = shot_tab
        self._closing = False
        self._after_ids: List[str] = []
        if self.no_activate and IS_WIN:
            # Fenêtre de test qui ne vole JAMAIS le focus (WS_EX_NOACTIVATE)
            try:
                self.withdraw()
            except Exception:
                pass
        self.title(M.APP_TITLE)
        self.configure(bg=C["BG"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1600, sw - 30)}x{min(940, sh - 60)}+15+15")
        try:
            if IS_WIN and not shot_small:
                self.state("zoomed")
            elif shot_small:
                self.geometry("1280x760+15+15")
        except Exception:
            pass
        for ico in ("facteur1.ico", "padawan_tray.ico"):
            p = os.path.join(HERE, ico)
            if os.path.isfile(p):
                try:
                    self.iconbitmap(p)
                    break
                except Exception:
                    pass

        self.prefs = M.load_prefs()
        self.voice = M.LocalVoice()
        self.voice.enabled = bool(self.prefs.get("voix"))
        self.tour: Optional["GuidedTour"] = None
        self.last_failure: Optional[Dict[str, Any]] = None
        self.last_run_routine: Optional[Dict[str, Any]] = None
        self.step_states: Dict[int, str] = {}
        self.store = M.RoutineStore()
        self.current_id: Optional[str] = self.store.routines[0]["id"] if self.store.routines else None
        self.ui_q: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self.busy = False
        self.stop_bar: Optional[FloatingStopBar] = None
        self.pending_ai_routine: Optional[Dict[str, Any]] = None
        self.v_advanced = tk.BooleanVar(value=False)

        self.emergency = M.EmergencyStop(on_stop=lambda: self.ui_q.put(self._on_emergency_ui))
        self.emergency.start_global_hotkey()
        self.recorder = M.ActionRecorder(
            own_pid=os.getpid(),
            on_step=lambda st, desc: self.ui_q.put(lambda: self._on_recorded_step(st, desc)),
            on_notice=lambda msg: self.ui_q.put(lambda: self._on_rec_notice(msg)),
        )

        self._style_ttk()
        self._build_ui()
        self._refresh_routine_list()
        self._select_routine(self.current_id)
        self._check_deps_banner()
        self._refresh_ollama_status()
        self._install_suite_theme()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(80, self._drain_ui_queue)
        if self.no_activate:
            self._after(120, self._show_without_activation)
        self._refresh_favorites()
        self._refresh_grade(animate=False)
        self._set_robot("repos")
        # L'Apprenti 2.0 : fusion avec Facteur (Accueil, Routines, Automates, IA, Avancé)
        self.fusion = None
        try:
            import facteur_apprenti_fusion as _fu
            _fu.install(self, sys.modules[__name__], start_page=start_page or "accueil")
        except Exception as _ex:
            try:
                M.log_event("ERREUR", f"L'Apprenti 2.0 : fusion non chargée ({_ex})")
            except Exception:
                pass
        if shot_path:
            self._after(1100, self._prepare_shot_view)
        elif not self.prefs.get("visite_faite"):
            self._after(700, lambda: self.start_tour(mark_done=True))

    def _install_suite_theme(self) -> None:
        try:
            import padawan_themes as _pt
            _pt.install(self, "apprenti", C)
        except Exception:
            pass

    def _style_ttk(self) -> None:
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("TNotebook", background=C["BG"], borderwidth=0)
        st.configure("TNotebook.Tab", background=C["PANEL"], foreground=C["DIM"],
                     padding=(14, 8), font=FONT_BOLD)
        st.map("TNotebook.Tab",
               background=[("selected", C["CARD"]), ("active", C["BTN"])],
               foreground=[("selected", C["ACC"]), ("active", C["TEXT"])])
        st.configure("Apprenti.Horizontal.TProgressbar",
                     troughcolor=C["DEEP"], background=C["ACC"], thickness=14, borderwidth=0)

    # ---- construction de l'interface
    def _build_ui(self) -> None:
        # 1. En-tête avec bouton STOP toujours visible
        top = tk.Frame(self, bg=C["PANEL"], padx=16, pady=10)
        top.pack(fill="x")
        left_h = tk.Frame(top, bg=C["PANEL"])
        left_h.pack(side="left")
        tk.Label(left_h, text="🤖 L'Apprenti", bg=C["PANEL"], fg=C["ACC"], font=FONT_TITLE).pack(side="left")
        tk.Label(
            left_h,
            text="  —  100 % local",
            bg=C["PANEL"], fg=C["DIM"], font=FONT_BODY,
        ).pack(side="left")

        right_h = tk.Frame(top, bg=C["PANEL"])
        right_h.pack(side="right")
        mk_btn(
            right_h, "🛑 STOP (Ctrl+Alt+Échap)", self._trigger_stop, style="danger", big=True,
            tip="Arrêt d'urgence immédiat. Fonctionne aussi partout avec Ctrl+Alt+Échap ou la touche Pause.",
        ).pack(side="right", padx=(10, 0))
        mk_btn(
            right_h, "↩️ Annuler", self._undo_files, style="ghost",
            tip="Remet les fichiers à leur place après un rangement de dossier.",
        ).pack(side="right", padx=4)
        mk_btn(
            right_h, "📖 Guide", self._show_guide, style="ghost",
            tip="Guide rapide en 30 secondes + relancer la visite guidée.",
        ).pack(side="right", padx=4)
        self.btn_voice = mk_btn(
            right_h, "", self._toggle_voice, style="ghost",
            tip="Voix locale Windows (éteinte par défaut). Elle ne lit jamais le texte écrit par une routine.",
        )
        self.btn_voice.pack(side="right", padx=4)
        self._refresh_voice_btn()
        self.v_anim = tk.BooleanVar(value=not self.prefs.get("animations_reduites"))
        cb_anim = tk.Checkbutton(
            right_h, text="Animations", variable=self.v_anim, command=self._toggle_anim,
            bg=C["PANEL"], fg=C["DIM"], selectcolor=C["ENTRY"],
            activebackground=C["PANEL"], activeforeground=C["TEXT"], font=FONT_SM,
        )
        cb_anim.pack(side="right", padx=4)
        self.cb_anim = cb_anim
        Tooltip(cb_anim, "Décoche pour réduire les animations (robot immobile, pas de fête de grade).")
        self.cb_adv = tk.Checkbutton(
            right_h, text="Mode avancé", variable=self.v_advanced, command=self._toggle_advanced,
            bg=C["PANEL"], fg=C["DIM"], selectcolor=C["ENTRY"],
            activebackground=C["PANEL"], activeforeground=C["TEXT"], font=FONT_SM,
        ).pack(side="right", padx=8)
        self.col_l = None

        # Bandeau d'alerte dépendances (masqué si tout est là)
        self.dep_banner = tk.Label(self, text="", bg="#3d2a08", fg=C["ACC2"], font=FONT_BOLD, padx=12, pady=6)

        # 2. Corps principal : liste à gauche + onglets à droite
        body = tk.Frame(self, bg=C["BG"])
        body.pack(fill="both", expand=True, padx=12, pady=10)

        # Colonne gauche : Mes routines
        col_l = tk.Frame(body, bg=C["PANEL"], width=470, padx=10, pady=10,

                         highlightthickness=1, highlightbackground=C["LINE"])
        col_l.pack(side="left", fill="y", padx=(0, 10))
        col_l.pack_propagate(False)
        self.left_canvas = tk.Canvas(col_l, bg=C["PANEL"], highlightthickness=0, bd=0)
        self.left_scroll = ttk.Scrollbar(col_l, orient="vertical", command=self.left_canvas.yview)
        self.left_canvas.configure(yscrollcommand=self._left_scroll_set)
        left_inner = tk.Frame(self.left_canvas, bg=C["PANEL"])
        self.left_inner = left_inner
        self._left_win = self.left_canvas.create_window((0, 0), window=left_inner, anchor="nw")
        left_inner.bind("<Configure>", lambda _e: self.left_canvas.configure(scrollregion=self.left_canvas.bbox("all")))
        self.left_canvas.bind("<Configure>", self._on_left_canvas_configure)
        col_l = left_inner
        self.col_l = self.left_canvas.master

        tk.Label(col_l, text="📋 Mes routines", bg=C["PANEL"], fg=C["ACC2"], font=FONT_H2).pack(anchor="w", pady=(0, 8))

        qrow = tk.Frame(col_l, bg=C["PANEL"])
        qrow.pack(fill="x", pady=(0, 8))
        mk_btn(
            qrow, "🔴 Montre-moi", lambda: self.nb.select(self.tab_rec), style="danger",
            tip="Enregistre tes gestes et transforme-les en routine.",
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        mk_btn(
            qrow, "✨ IA locale", lambda: self.nb.select(self.tab_ai), style="accent",
            tip="Explique en français ce que tu veux, l'IA locale propose un plan.",
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        # Favoris : gros boutons de lancement
        self.fav_box = tk.Frame(col_l, bg=C["PANEL"])
        self.fav_box.pack(fill="x", pady=(0, 8))

        # Robot Padawan animé + grade décoratif
        robot_row = tk.Frame(self.col_l, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        # (placement plus bas, après création de brow)
        self.robot = RobotPadawan(robot_row, size=118, bg=C["DEEP"])
        self.robot.pack(side="left", padx=4, pady=4)
        gcol = tk.Frame(robot_row, bg=C["DEEP"])
        gcol.pack(side="left", fill="both", expand=True, padx=(4, 6))
        self.lbl_robot = tk.Label(gcol, text="", bg=C["DEEP"], fg=C["TEXT"], font=FONT_BOLD,
                                  wraplength=250, justify="left", anchor="w")
        self.lbl_robot.pack(fill="x", pady=(8, 2))
        self.lbl_grade = tk.Label(gcol, text="", bg=C["DEEP"], fg=C["ACC2"], font=FONT_BOLD,
                                  wraplength=250, justify="left", anchor="w")
        self.lbl_grade.pack(fill="x")
        self.lbl_grade_next = tk.Label(gcol, text="", bg=C["DEEP"], fg=C["DIM"], font=FONT_SM,
                                       wraplength=250, justify="left", anchor="w")
        self.lbl_grade_next.pack(fill="x", pady=(0, 6))
        Tooltip(robot_row, "Le petit robot Padawan réagit : il se repose, observe, travaille, fête une réussite ou signale un blocage. "
                           "Son grade monte avec les routines réellement réussies (le mode essai ne compte pas). Purement décoratif !")

        # Liste des routines : cartes qui passent à la ligne (aucun nom coupé)
        list_wrap = tk.Frame(col_l, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        list_wrap.pack(fill="both", expand=True, pady=(0, 8))
        self.list_canvas = tk.Canvas(list_wrap, bg=C["DEEP"], highlightthickness=0, bd=0)
        self.list_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.list_canvas.yview)
        self.list_canvas.configure(yscrollcommand=self.list_scroll.set)
        self.list_scroll.pack(side="right", fill="y")
        self.list_canvas.pack(side="left", fill="both", expand=True)
        self.list_inner = tk.Frame(self.list_canvas, bg=C["DEEP"])
        self._list_win = self.list_canvas.create_window((0, 0), window=self.list_inner, anchor="nw")
        self.list_inner.bind("<Configure>", lambda _e: self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all")))
        self.list_canvas.bind("<Configure>", self._on_list_canvas_resize)
        self.list_canvas.bind("<MouseWheel>", lambda e: self.list_canvas.yview_scroll(int(-e.delta / 120), "units"))
        self.routine_cards: Dict[str, tk.Label] = {}

        brow = tk.Frame(self.col_l, bg=C["PANEL"])
        b_new = mk_btn(brow, "➕ Nouveau", self._new_routine, style="ghost", tip="Créer une routine vide.")
        b_dup = mk_btn(brow, "📄 Copier", self._dup_routine, style="ghost", tip="Dupliquer la routine choisie.")
        b_del = mk_btn(brow, "🗑️", self._del_routine, style="ghost", tip="Supprimer la routine choisie.")
        self.btn_fav = mk_btn(brow, "☆ Favori", self._toggle_favorite, style="ghost",
                              tip="Met cette routine en favori : un gros bouton apparaît en haut à gauche.")
        for b in (b_new, b_dup, b_del, self.btn_fav):
            b.configure(padx=6)
        b_new.pack(side="left", fill="x", expand=True, padx=(0, 3))
        b_dup.pack(side="left", fill="x", expand=True, padx=3)
        b_del.pack(side="left", padx=3)
        self.btn_fav.pack(side="left", fill="x", expand=True, padx=(3, 0))
        # Boutons et robot fixés en bas de la colonne (hors zone défilante) : toujours visibles
        brow.pack(side="bottom", fill="x", pady=(6, 0))
        robot_row.pack(side="bottom", fill="x", pady=(8, 0))
        self.left_canvas.pack(side="left", fill="both", expand=True)

        # Colonne droite : 4 onglets simples
        self.nb = ttk.Notebook(body)
        self.nb.pack(side="left", fill="both", expand=True)

        self.tab_main = tk.Frame(self.nb, bg=C["BG"])
        self.tab_rec = tk.Frame(self.nb, bg=C["BG"])
        self.tab_trig = tk.Frame(self.nb, bg=C["BG"])
        self.tab_ai = tk.Frame(self.nb, bg=C["BG"])

        self.nb.add(self.tab_main, text="  🎬 Ma routine  ")
        self.nb.add(self.tab_rec, text="  🔴 Montre-moi  ")
        self.nb.add(self.tab_trig, text="  ⏰ Déclencheurs  ")
        self.nb.add(self.tab_ai, text="  ✨ IA locale  ")
        self.tab_hist = tk.Frame(self.nb, bg=C["BG"])
        self.nb.add(self.tab_hist, text="  🕘 Historique  ")
        self._build_tab_hist()
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._compact = None
        self.bind("<Configure>", self._on_root_configure, add="+")

        self._build_tab_main()
        self._build_tab_rec()
        self._build_tab_trig()
        self._build_tab_ai()

        # Pied de page rassurant
        foot = tk.Frame(self, bg=C["PANEL"], padx=14, pady=6)
        foot.pack(fill="x", side="bottom")
        self.lbl_foot = tk.Label(
            foot,
            text=f"🔒 100 % local • Mots de passe et banques refusés • Données privées : {M.apprenti_data_dir()}",
            bg=C["PANEL"], fg=C["DIM"], font=FONT_SM,
        )
        self.lbl_foot.pack(side="left")

    # ---- ONGLET 1 : Ma routine (étapes, essai, approbation, lancement)
    def _build_tab_main(self) -> None:
        t = self.tab_main
        hdr = tk.Frame(t, bg=C["CARD"], padx=14, pady=12, highlightthickness=1, highlightbackground=C["LINE"])
        hdr.pack(fill="x", padx=8, pady=(8, 6))

        r1 = tk.Frame(hdr, bg=C["CARD"])
        r1.pack(fill="x")
        self.v_nom = tk.StringVar()
        tk.Entry(
            r1, textvariable=self.v_nom, bg=C["ENTRY"], fg=C["TEXT"],
            insertbackground=C["TEXT"], relief="flat", font=("Segoe UI", 13, "bold"),
        ).pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 10))
        self.lbl_badge = tk.Label(r1, text="", bg=C["CARD"], fg=C["WARN"], font=FONT_BOLD, padx=10, pady=4)
        self.lbl_badge.pack(side="right")

        self.txt_desc = tk.Text(
            hdr, bg=C["ENTRY"], fg=C["DIM"], insertbackground=C["TEXT"],
            relief="flat", font=FONT_SM, height=2, wrap="word", padx=6, pady=4,
        )
        self.txt_desc.pack(fill="x", pady=(6, 10))

        # Gros boutons d'action
        abar = tk.Frame(hdr, bg=C["CARD"])
        abar.pack(fill="x")
        self.btn_run = mk_btn(
            abar, "▶ Rejouer maintenant", lambda: self._run_current(dry_run=False),
            style="accent", big=True,
            tip="Exécute les étapes une par une. Tu peux cliquer STOP ou faire Ctrl+Alt+Échap à tout moment.",
        )
        self.btn_run.pack(side="left", padx=(0, 8))
        self.btn_dry = mk_btn(
            abar, "👀 Essayer sans agir", lambda: self._run_current(dry_run=True),
            style="normal", big=True,
            tip="Mode essai : vérifie chaque étape et explique ce qu'il ferait, sans rien cliquer ni déplacer.",
        )
        self.btn_dry.pack(side="left", padx=(0, 8))
        self.btn_approve = mk_btn(
            abar, "✅ Approuver cette routine", self._approve_current,
            style="ok", big=True,
            tip="Marque cette routine comme vérifiée par toi. Obligatoire pour les déclencheurs automatiques.",
        )
        self.btn_approve.pack(side="left", padx=(0, 8))
        self.btn_save = mk_btn(abar, "💾 Sauvegarder", self._save_meta, style="ghost",
                               tip="Enregistre le titre et la description.")
        self.btn_save.pack(side="right")
        self._abar = abar

        # Liste des étapes + boutons souris
        mid = tk.Frame(t, bg=C["BG"])
        mid.pack(fill="both", expand=True, padx=8, pady=4)

        step_bar = tk.Frame(mid, bg=C["BG"])
        step_bar.pack(fill="x", pady=(0, 4))
        tk.Label(step_bar, text="Étapes :", bg=C["BG"], fg=C["ACC2"], font=FONT_H2).pack(side="left")
        mk_btn(step_bar, "🗑️", self._del_step, style="ghost", tip="Supprimer cette étape").pack(side="right", padx=2)
        mk_btn(step_bar, "▼", lambda: self._move_step(1), style="ghost", tip="Descendre cette étape").pack(side="right", padx=2)
        mk_btn(step_bar, "▲", lambda: self._move_step(-1), style="ghost", tip="Monter cette étape").pack(side="right", padx=2)
        mk_btn(step_bar, "✏️ Modifier", self._edit_step, style="ghost").pack(side="right", padx=2)
        mk_btn(step_bar, "➕ Ajouter", self._add_step, style="normal").pack(side="right", padx=4)

        self.lb_steps = tk.Listbox(
            mid, bg=C["DEEP"], fg=C["TEXT"], selectbackground=C["SEL"], selectforeground="#ffffff",
            font=("Segoe UI", 11), relief="flat", bd=0, height=8,
            highlightthickness=1, highlightbackground=C["LINE"], activestyle="none",
        )
        self.lb_steps.pack(fill="both", expand=True)
        self.lb_steps.bind("<Double-Button-1>", lambda _e: self._edit_step())

        # Barre de progression encourageante + journal
        prog_box = tk.Frame(t, bg=C["CARD"], padx=12, pady=8, highlightthickness=1, highlightbackground=C["LINE"])
        prog_box.pack(fill="x", padx=8, pady=(4, 8))
        prow = tk.Frame(prog_box, bg=C["CARD"])
        prow.pack(fill="x")
        self.lbl_prog = tk.Label(prow, text="Prêt ! Choisis un exemple à gauche et clique « 👀 Essayer sans agir ».",
                                 bg=C["CARD"], fg=C["ACC"], font=FONT_BOLD)
        self.lbl_prog.pack(side="left")
        self.pbar = ttk.Progressbar(prog_box, style="Apprenti.Horizontal.TProgressbar", maximum=100, value=0)
        self.pbar.pack(fill="x", pady=(6, 6))

        self.txt_log = tk.Text(
            prog_box, bg=C["DEEP"], fg=C["DIM"], height=5, font=FONT_SM,
            relief="flat", state="disabled", wrap="word",
        )
        self.txt_log.pack(fill="x")

        # Cadre avancé (caché par défaut)
        self.adv_frame = tk.Frame(prog_box, bg=C["CARD"])
        self.lbl_adv = tk.Label(self.adv_frame, text="", bg=C["CARD"], fg=C["DIM"], font=("Consolas", 8), anchor="w")
        self.lbl_adv.pack(fill="x")

    # ---- ONGLET 2 : « Montre-moi » (Étape 2)
    def _build_tab_rec(self) -> None:
        t = self.tab_rec
        box = tk.Frame(t, bg=C["CARD"], padx=18, pady=16, highlightthickness=1, highlightbackground=C["LINE"])
        box.pack(fill="both", expand=True, padx=8, pady=8)

        tk.Label(box, text="🔴 Montre-moi comment faire", bg=C["CARD"], fg=C["ACC"], font=FONT_TITLE).pack(anchor="w")
        tk.Label(
            box,
            text="1. Clique le gros bouton rouge ci-dessous.\n"
                 "2. Fais tes gestes tranquillement (cliquer des boutons, écrire du texte, raccourcis).\n"
                 "3. Clique « 🛑 Arrêter » : L'Apprenti traduit tout en étapes claires que tu peux modifier et rejouer.",
            bg=C["CARD"], fg=C["TEXT"], font=FONT_BODY, justify="left",
        ).pack(anchor="w", pady=(8, 10))
        tk.Label(
            box,
            text="🔒 Sécurité : rien n'est enregistré avant ton clic. Les champs mot de passe, les banques et les pages de connexion sont toujours ignorés. "
                 "Si un élément n'a pas de nom (ex. fenêtres Tkinter dont Padawan, ou dessins personnalisés), L'Apprenti te le dit honnêtement au lieu de deviner des coordonnées.",
            bg="#122638", fg=C["ACC2"], font=FONT_SM, padx=10, pady=8, wraplength=760, justify="left",
        ).pack(fill="x", pady=(0, 14))

        rrow = tk.Frame(box, bg=C["CARD"])
        rrow.pack(fill="x", pady=(0, 12))
        self.btn_rec_start = mk_btn(
            rrow, "🔴 Commencer « Montre-moi »", self._start_recording, style="danger", big=True,
            tip="Démarre l'enregistrement avec un bandeau rouge bien visible en haut de l'écran.",
        )
        self.btn_rec_start.pack(side="left", padx=(0, 10))
        self.btn_rec_stop = mk_btn(
            rrow, "🛑 Arrêter et créer la routine", self._stop_recording, style="accent", big=True,
            tip="Arrête l'enregistrement et transforme tes gestes en routine modifiable.",
        )
        self.btn_rec_stop.pack(side="left")
        self.btn_rec_stop.configure(state="disabled")

        tk.Label(box, text="Gestes repérés en direct :", bg=C["CARD"], fg=C["ACC2"], font=FONT_H2).pack(anchor="w", pady=(4, 4))
        self.txt_rec = tk.Text(box, bg=C["DEEP"], fg=C["TEXT"], font=FONT_BODY, relief="flat", state="disabled")
        self.txt_rec.pack(fill="both", expand=True)

    # ---- ONGLET 3 : Déclencheurs (Étape 3)
    def _build_tab_trig(self) -> None:
        t = self.tab_trig
        box = tk.Frame(t, bg=C["CARD"], padx=18, pady=16, highlightthickness=1, highlightbackground=C["LINE"])
        box.pack(fill="both", expand=True, padx=8, pady=8)

        tk.Label(box, text="⏰ Lancer automatiquement (Déclencheurs)", bg=C["CARD"], fg=C["ACC"], font=FONT_TITLE).pack(anchor="w")
        tk.Label(
            box,
            text="Relie la routine sélectionnée à une heure, à l'arrivée d'un fichier, ou à un signal de ta carte Arduino / ESP dans Facteur.\n"
                 "🔒 Sécurité : un signal ne transporte JAMAIS de commandes — seulement l'identifiant d'une routine déjà approuvée par toi. "
                 "Aucun lancement si l'écran est verrouillé, et toujours un compte à rebours annulable de 5 s.",
            bg="#122638", fg=C["ACC2"], font=FONT_SM, padx=10, pady=8, wraplength=760, justify="left",
        ).pack(fill="x", pady=(8, 12))

        self.v_trig_type = tk.StringVar(value="aucun")
        for val, lab in (
            ("aucun", "✋ Manuel seulement (je clique moi-même sur Rejouer)"),
            ("heure", "⏰ Chaque jour à une heure précise"),
            ("fichier", "📁 Quand un fichier arrive dans un dossier"),
            ("arduino", "🤖 Quand ma carte Arduino / ESP envoie un signal (via Facteur)"),
        ):
            tk.Radiobutton(
                box, text=lab, variable=self.v_trig_type, value=val, command=self._refresh_trig_fields,
                bg=C["CARD"], fg=C["TEXT"], selectcolor=C["ENTRY"],
                activebackground=C["CARD"], activeforeground=C["TEXT"], font=FONT_BODY,
            ).pack(anchor="w", pady=2)

        self.trig_detail = tk.Frame(box, bg=C["PANEL"], padx=14, pady=12)
        self.trig_detail.pack(fill="x", pady=10)
        self.v_trig_heure = tk.StringVar(value="08:30")
        self.v_trig_dossier = tk.StringVar(value="Téléchargements")
        self.v_trig_motif = tk.StringVar(value="*.pdf")
        self.v_trig_sujet = tk.StringVar(value="padawan/bureau/bouton")
        self._refresh_trig_fields()

        row = tk.Frame(box, bg=C["CARD"])
        row.pack(fill="x", pady=(6, 0))
        mk_btn(
            row, "💾 Enregistrer ce déclencheur dans Facteur", self._save_trigger_to_facteur,
            style="accent", big=True,
            tip="Crée ou met à jour une règle Facteur qui lancera cette routine approuvée par son identifiant.",
        ).pack(side="left", padx=(0, 10))
        mk_btn(
            row, "🧪 Simuler le compte à rebours", self._test_countdown_ui,
            style="ghost", big=True,
            tip="Montre à quoi ressemble le compte à rebours annulable de 5 secondes (en mode essai).",
        ).pack(side="left")

        self.lbl_trig_info = tk.Label(box, text="", bg=C["CARD"], fg=C["OK"], font=FONT_BODY, wraplength=760, justify="left")
        self.lbl_trig_info.pack(anchor="w", pady=(10, 0))

    def _refresh_trig_fields(self) -> None:
        for w in self.trig_detail.winfo_children():
            w.destroy()
        kind = self.v_trig_type.get()
        if kind == "aucun":
            tk.Label(self.trig_detail, text="Cette routine ne se lancera que lorsque tu cliques sur « ▶ Rejouer ».",
                     bg=C["PANEL"], fg=C["DIM"], font=FONT_BODY).pack(anchor="w")
        elif kind == "heure":
            tk.Label(self.trig_detail, text="Heure chaque jour (HH:MM) :", bg=C["PANEL"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w")
            tk.Entry(self.trig_detail, textvariable=self.v_trig_heure, bg=C["ENTRY"], fg=C["TEXT"],
                     insertbackground=C["TEXT"], width=12, font=FONT_BODY, relief="flat").pack(anchor="w", ipady=4, pady=4)
        elif kind == "fichier":
            tk.Label(self.trig_detail, text="Dossier surveillé :", bg=C["PANEL"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w")
            tk.Entry(self.trig_detail, textvariable=self.v_trig_dossier, bg=C["ENTRY"], fg=C["TEXT"],
                     insertbackground=C["TEXT"], width=44, font=FONT_BODY, relief="flat").pack(anchor="w", ipady=4, pady=4)
            tk.Label(self.trig_detail, text="Genre de fichier (ex. *.pdf, *.jpg, ou * pour tous) :", bg=C["PANEL"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w")
            tk.Entry(self.trig_detail, textvariable=self.v_trig_motif, bg=C["ENTRY"], fg=C["TEXT"],
                     insertbackground=C["TEXT"], width=24, font=FONT_BODY, relief="flat").pack(anchor="w", ipady=4, pady=4)
        elif kind == "arduino":
            tk.Label(self.trig_detail, text="Canal Wi-Fi (MQTT) ou nom de signal USB (ex. padawan/bureau/bouton) :",
                     bg=C["PANEL"], fg=C["TEXT"], font=FONT_BOLD).pack(anchor="w")
            tk.Entry(self.trig_detail, textvariable=self.v_trig_sujet, bg=C["ENTRY"], fg=C["TEXT"],
                     insertbackground=C["TEXT"], width=44, font=FONT_BODY, relief="flat").pack(anchor="w", ipady=4, pady=4)

    # ---- ONGLET 4 : IA locale (Étape 4)
    def _build_tab_ai(self) -> None:
        t = self.tab_ai
        box = tk.Frame(t, bg=C["CARD"], padx=18, pady=14, highlightthickness=1, highlightbackground=C["LINE"])
        box.pack(fill="both", expand=True, padx=8, pady=8)

        hrow = tk.Frame(box, bg=C["CARD"])
        hrow.pack(fill="x")
        tk.Label(hrow, text="✨ Demander à l'IA locale (facultatif)", bg=C["CARD"], fg=C["ACC"], font=FONT_TITLE).pack(side="left")
        mk_btn(hrow, "🔄 Revérifier Ollama", self._refresh_ollama_status, style="ghost").pack(side="right")

        self.lbl_ollama = tk.Label(box, text="Vérification d'Ollama sur 127.0.0.1…", bg="#122638", fg=C["TEXT"],
                                   font=FONT_BOLD, padx=10, pady=6, anchor="w")
        self.lbl_ollama.pack(fill="x", pady=(8, 10))

        tk.Label(box, text="Écris simplement ce que tu veux faire (clique un exemple ou écris ta demande) :",
                 bg=C["CARD"], fg=C["TEXT"], font=FONT_BODY).pack(anchor="w")

        chips = tk.Frame(box, bg=C["CARD"])
        chips.pack(fill="x", pady=(4, 6))
        for ex in (
            "Ouvre le Bloc-notes à gauche et la Calculatrice à droite",
            "Ouvre le Bloc-notes et écris Bonjour Marc, bonne journée !",
            "Range mes téléchargements par type de fichier",
        ):
            mk_btn(chips, f"💡 {ex[:36]}…", lambda e=ex: self._fill_ai_prompt(e), style="ghost").pack(side="left", padx=(0, 6))

        self.txt_ai_prompt = tk.Text(box, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                                     height=3, font=("Segoe UI", 11), relief="flat")
        self.txt_ai_prompt.pack(fill="x", pady=(0, 8))

        arow = tk.Frame(box, bg=C["CARD"])
        arow.pack(fill="x", pady=(0, 8))
        self.btn_ai_ask = mk_btn(
            arow, "✨ Proposer un plan (sans exécuter)", self._ask_ai, style="accent", big=True,
            tip="Demande à qwen2.5:7b sur ton PC un plan en JSON validé par liste blanche. Rien ne s'exécute sans ton accord.",
        )
        self.btn_ai_ask.pack(side="left", padx=(0, 10))
        self.lbl_ai_state = tk.Label(arow, text="", bg=C["CARD"], fg=C["ACC2"], font=FONT_BODY)
        self.lbl_ai_state.pack(side="left")

        tk.Label(box, text="Plan proposé (toujours vérifié avant exécution) :", bg=C["CARD"], fg=C["ACC2"], font=FONT_H2).pack(anchor="w")
        self.txt_ai_plan = tk.Text(box, bg=C["DEEP"], fg=C["TEXT"], height=7, font=FONT_BODY, relief="flat", state="disabled")
        self.txt_ai_plan.pack(fill="both", expand=True, pady=(4, 8))

        prow = tk.Frame(box, bg=C["CARD"])
        prow.pack(fill="x")
        self.btn_ai_keep = mk_btn(
            prow, "✅ Ajouter à mes routines (pour approuver)", self._keep_ai_plan, style="ok", big=True,
        )
        self.btn_ai_keep.pack(side="left")
        self.btn_ai_keep.configure(state="disabled")

    # ================================================================ logique UI
    def _drain_ui_queue(self) -> None:
        try:
            while True:
                fn = self.ui_q.get_nowait()
                fn()
        except queue.Empty:
            pass
        self.after(80, self._drain_ui_queue)

    def _check_deps_banner(self) -> None:
        missing = []
        if not M.UIA_AVAILABLE:
            missing.append("uiautomation (pour cliquer les boutons par leur nom)")
        if not M.PYAUTOGUI_AVAILABLE:
            missing.append("pyautogui (pour les raccourcis clavier)")
        if missing:
            self.dep_banner.configure(
                text="⚠ Module optionnel manquant : " + ", ".join(missing)
                + " — Installe-le avec : pip install uiautomation"
            )
            self.dep_banner.pack(fill="x", before=self.nb.master)

    def _toggle_advanced(self) -> None:
        if self.v_advanced.get():
            self.adv_frame.pack(fill="x", pady=(6, 0))
            self._update_adv_label()
        else:
            self.adv_frame.pack_forget()

    def _update_adv_label(self) -> None:
        r = self._current_routine()
        if not r:
            return
        h = (r.get("hash_approbation") or "")[:16]
        self.lbl_adv.configure(
            text=f"ID : {r.get('id')}  |  Hash d'approbation : {h or '(non approuvée)'}  |  "
                 f"UIA : {'OK' if M.UIA_AVAILABLE else 'ABSENT'}  |  Modèle IA : {M.OLLAMA_MODEL_DEFAULT}"
        )

    def _current_routine(self) -> Optional[Dict[str, Any]]:
        return self.store.get(self.current_id) if self.current_id else None

    def _on_list_canvas_resize(self, e) -> None:
        self.list_canvas.itemconfigure(self._list_win, width=e.width)
        for lab in self.routine_cards.values():
            lab.configure(wraplength=max(120, e.width - 26))

    def _refresh_routine_list(self) -> None:
        for w in self.list_inner.winfo_children():
            w.destroy()
        self.routine_cards = {}
        if not self.store.routines:
            tk.Label(self.list_inner, text="Aucune routine pour l'instant.\n\nClique « ➕ Nouveau » ou « 🔴 Montre-moi » "
                     "pour créer ta première routine !", bg=C["DEEP"], fg=C["DIM"], font=FONT_BODY,
                     wraplength=340, justify="left", padx=10, pady=14).pack(fill="x")
            return
        width = max(120, self.list_canvas.winfo_width() - 26)
        for r in self.store.routines:
            rid = r.get("id")
            ok = M.is_routine_approved(r)
            star = "⭐ " if M.is_favorite(self.prefs, rid) else ""
            tag = "✅ " if ok else ("🌟 " if r.get("exemple") else "⏳ ")
            sel = rid == self.current_id
            lab = tk.Label(
                self.list_inner, text=f"{star}{tag}{r.get('nom') or rid}",
                bg=C["SEL"] if sel else C["DEEP"], fg="#ffffff" if sel else C["TEXT"],
                font=FONT_BODY, wraplength=width, justify="left", anchor="w", padx=8, pady=6, cursor="hand2",
            )
            lab.pack(fill="x", padx=2, pady=1)
            lab.bind("<Button-1>", lambda _e, i=rid: self._select_routine(i))
            lab.bind("<MouseWheel>", lambda e: self.list_canvas.yview_scroll(int(-e.delta / 120), "units"))
            self.routine_cards[rid] = lab
        self._refresh_favorites()
        self._refresh_fav_btn()

    def _select_routine(self, rid: Optional[str]) -> None:
        if rid != self.current_id or not self.busy:
            if not self.busy:
                self.step_states = {}
        self.current_id = rid
        if hasattr(self, "routine_cards"):
            for k, lab in self.routine_cards.items():
                sel = k == rid
                try:
                    lab.configure(bg=C["SEL"] if sel else C["DEEP"], fg="#ffffff" if sel else C["TEXT"])
                except Exception:
                    pass
        r = self._current_routine()
        self.lb_steps.delete(0, "end")
        if not r:
            self.v_nom.set("")
            self.txt_desc.delete("1.0", "end")
            self.lbl_badge.configure(text="")
            return
        self.v_nom.set(r.get("nom") or "")
        self.txt_desc.delete("1.0", "end"); self.txt_desc.insert("1.0", r.get("description") or "")
        approved = M.is_routine_approved(r)
        if approved:
            self.lbl_badge.configure(text="✅ Approuvée", bg="#133d28", fg=C["OK"])
        else:
            self.lbl_badge.configure(text="⏳ À approuver", bg="#3d2c0e", fg=C["WARN"])
        self._render_steps()
        # Sync onglet déclencheur
        tr = r.get("declencheur") or {"type": "aucun"}
        self.v_trig_type.set(tr.get("type") or "aucun")
        if tr.get("heure"):
            self.v_trig_heure.set(tr["heure"])
        if tr.get("dossier"):
            self.v_trig_dossier.set(tr["dossier"])
        if tr.get("motif"):
            self.v_trig_motif.set(tr["motif"])
        if tr.get("sujet"):
            self.v_trig_sujet.set(tr["sujet"])
        self._refresh_trig_fields()
        self._update_adv_label()
        self._refresh_fav_btn()

    def _append_log(self, text: str) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", text + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _clear_log(self) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")

    # ---- gestion des routines et étapes
    def _new_routine(self) -> None:
        r = {
            "id": "",
            "nom": "Ma nouvelle routine",
            "description": "Décris en une phrase ce que fait cette routine.",
            "exemple": False,
            "etapes": [{"action": "pause", "secondes": 1}],
            "declencheur": {"type": "aucun"},
        }
        r = self.store.upsert(r)
        self.current_id = r["id"]
        self._refresh_routine_list()
        self._select_routine(r["id"])
        self.nb.select(self.tab_main)

    def _dup_routine(self) -> None:
        r = self._current_routine()
        if not r:
            return
        copy = json.loads(json.dumps(r))
        copy["id"] = ""
        copy["nom"] = f"{r.get('nom')} (copie)"
        copy["exemple"] = False
        M.revoke_approval(copy)
        copy = self.store.upsert(copy)
        self.current_id = copy["id"]
        self._refresh_routine_list()
        self._select_routine(copy["id"])

    def _del_routine(self) -> None:
        r = self._current_routine()
        if not r:
            return
        if not messagebox.askyesno("Supprimer", f"Supprimer la routine « {r.get('nom')} » ?", parent=self):
            return
        self.store.delete(r["id"])
        self.current_id = self.store.routines[0]["id"] if self.store.routines else None
        self._refresh_routine_list()
        self._select_routine(self.current_id)

    def _save_meta(self) -> None:
        r = self._current_routine()
        if not r:
            return
        r["nom"] = self.v_nom.get().strip() or "Routine"
        r["description"] = self.txt_desc.get("1.0", "end-1c").strip()
        self.store.upsert(r, keep_approval_if_unchanged=True)
        self._refresh_routine_list()
        self._select_routine(r["id"])

    def _add_step(self) -> None:
        r = self._current_routine()
        if not r:
            return
        dlg = StepEditorDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            r.setdefault("etapes", []).append(dlg.result)
            M.revoke_approval(r)
            self.store.upsert(r, keep_approval_if_unchanged=False)
            self._refresh_routine_list()
            self._select_routine(r["id"])

    def _edit_step(self) -> None:
        r = self._current_routine()
        sel = self.lb_steps.curselection()
        if not r or not sel:
            return
        idx = sel[0]
        dlg = StepEditorDialog(self, r["etapes"][idx])
        self.wait_window(dlg)
        if dlg.result:
            r["etapes"][idx] = dlg.result
            M.revoke_approval(r)
            self.store.upsert(r, keep_approval_if_unchanged=False)
            self._refresh_routine_list()
            self._select_routine(r["id"])

    def _del_step(self) -> None:
        r = self._current_routine()
        sel = self.lb_steps.curselection()
        if not r or not sel:
            return
        if len(r["etapes"]) <= 1:
            messagebox.showinfo("Info", "Une routine doit garder au moins une étape.", parent=self)
            return
        r["etapes"].pop(sel[0])
        M.revoke_approval(r)
        self.store.upsert(r, keep_approval_if_unchanged=False)
        self._refresh_routine_list()
        self._select_routine(r["id"])

    def _move_step(self, delta: int) -> None:
        r = self._current_routine()
        sel = self.lb_steps.curselection()
        if not r or not sel:
            return
        i = sel[0]
        j = i + delta
        if not (0 <= j < len(r["etapes"])):
            return
        r["etapes"][i], r["etapes"][j] = r["etapes"][j], r["etapes"][i]
        M.revoke_approval(r)
        self.store.upsert(r, keep_approval_if_unchanged=False)
        self._refresh_routine_list()
        self._select_routine(r["id"])
        self.lb_steps.selection_set(j)

    def _approve_current(self) -> None:
        r = self._current_routine()
        if not r:
            return
        self._save_meta()
        try:
            M.approve_routine(r)
            self.store.save()
            self._refresh_routine_list()
            self._select_routine(r["id"])
            self.lbl_prog.configure(text=f"✅ Routine « {r['nom']} » approuvée !", fg=C["OK"])
            self._refresh_favorites()
            if self.tour is not None:
                self.tour.on_approved()
        except Exception as ex:
            messagebox.showwarning("Approbation refusée", str(ex), parent=self)

    # ---- Exécution & Arrêt d'urgence (Étape 1)
    def _ask_confirm_threadsafe(self, title: str, question: str) -> bool:
        ev = threading.Event()
        ans = {"ok": False}

        def _ask():
            ans["ok"] = messagebox.askyesno(title, question, parent=self)
            ev.set()

        self.ui_q.put(_ask)
        ev.wait()
        return ans["ok"]

    def _run_current(self, *, dry_run: bool, require_approved: bool = False, start_index: int = 1) -> None:
        if self.busy:
            return
        r = self._current_routine()
        if not r:
            return
        if require_approved and not M.is_routine_approved(r):
            self._lead_to_approval(r)
            return
        self._save_meta()
        r = self._current_routine()
        self.busy = True
        self._clear_log()
        self.pbar["value"] = 0
        self.btn_run.configure(state="disabled")
        self.btn_dry.configure(state="disabled")
        self.step_states = {}
        if start_index > 1:
            for k in range(1, start_index):
                self.step_states[k] = "sautee"
        self._render_steps()
        self.last_failure = None
        self.last_run_routine = r
        mode_lbl = "👀 MODE ESSAI en cours…" if dry_run else f"▶ Exécution : {r['nom']}"
        if start_index > 1:
            mode_lbl = f"↪ Reprise à l'étape {start_index} : {r['nom']}"
        self.lbl_prog.configure(text=mode_lbl, fg=C["ACC"])
        self._set_robot("observe" if dry_run else "travaille")
        self.voice.say("Mode essai : je regarde sans rien toucher." if dry_run else "C'est parti !")
        if not dry_run:
            self._show_stop_bar(f"🤖 L'Apprenti exécute « {r['nom']} »…")
        t0 = time.time()
        total_steps = len(r.get("etapes") or [])

        def _on_prog(idx: int, total: int, status: str, msg: str) -> None:
            def _u():
                col = C["OK"] if status in ("ok", "fini") else (C["ERR"] if status in ("erreur", "stop") else C["ACC"])
                self.lbl_prog.configure(text=msg, fg=col)
                self._append_log(msg)
                if self.stop_bar is not None:
                    self.stop_bar.set_text(f"🤖 {msg[:56]}")
            self.ui_q.put(_u)

        def _on_state(idx: int, total: int, state: str) -> None:
            def _u():
                self.step_states[idx] = state
                done = sum(1 for s in self.step_states.values() if s in ("ok", "sautee"))
                self.pbar["value"] = int(done / max(1, total) * 100)
                self._render_steps()
                if state == "en_cours":
                    st = (r.get("etapes") or [])[idx - 1] if 0 < idx <= total else {}
                    self.voice.say(M.voice_phrase_for_step(st, idx, total))
            self.ui_q.put(_u)

        def _worker():
            ex = M.ActionExecutor(self.emergency, on_progress=_on_prog, on_confirm=self._ask_confirm_threadsafe,
                                  on_step_state=_on_state,
                                  highlight=bool(self.prefs.get("cadre_cible", True)) and not dry_run)
            ok, summary, _ = ex.run_routine(r, dry_run=dry_run, require_approved=require_approved,
                                            start_index=start_index)
            duree = time.time() - t0
            stopped = bool(ex.last_failure and ex.last_failure.get("stopped"))
            if stopped:
                res = "Arrêtée (STOP)"
            elif dry_run:
                res = "Essai réussi" if ok else "Essai bloqué"
            else:
                res = "Réussie" if ok else "Échouée"
            M.add_history_entry(r, res, duree, mode="essai" if dry_run else ("reprise" if start_index > 1 else "exécution"))
            before = M.load_success_count()
            after = M.record_real_success(dry_run=dry_run, ok=ok and not stopped)

            def _done():
                self.busy = False
                self._hide_stop_bar()
                self.btn_run.configure(state="normal")
                self.btn_dry.configure(state="normal")
                self.pbar["value"] = 100 if ok else self.pbar["value"]
                self.lbl_prog.configure(text=summary, fg=C["OK"] if ok else C["ERR"])
                self._render_steps()
                if ok:
                    self._set_robot("reussite")
                    self.voice.say("Bravo, c'est réussi !" if not dry_run else "Essai terminé, rien n'a été modifié.")
                elif stopped:
                    self._set_robot("repos")
                    self.voice.say("Arrêt demandé.")
                else:
                    self._set_robot("bloque")
                    self.voice.say("Oups, je suis bloqué. Je t'explique pourquoi.")
                if after > before:
                    self._refresh_grade(animate=M.grade_for(after)["index"] > M.grade_for(before)["index"])
                if not ok and not dry_run:
                    self.last_failure = ex.last_failure
                    self._show_failure_help(r, ex.last_failure)
                if self.tour is not None:
                    self.tour.on_run_finished(dry_run=dry_run, ok=ok)
            self.ui_q.put(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _trigger_stop(self) -> None:
        self.emergency.trigger("bouton STOP")
        if self.recorder.is_recording():
            self._stop_recording()

    def _on_emergency_ui(self) -> None:
        self._hide_stop_bar()
        self.lbl_prog.configure(text="🛑 Arrêt d'urgence activé ! L'Apprenti s'est arrêté tout de suite.", fg=C["ERR"])
        self._append_log("🛑 Arrêt d'urgence activé.")
        if self.recorder.is_recording():
            self._stop_recording()

    def _show_stop_bar(self, msg: str) -> None:
        self._hide_stop_bar()
        try:
            self.stop_bar = FloatingStopBar(self, msg, self._trigger_stop)
        except Exception:
            self.stop_bar = None

    def _hide_stop_bar(self) -> None:
        if self.stop_bar is not None:
            try:
                self.stop_bar.destroy()
            except Exception:
                pass
            self.stop_bar = None

    # ---- « Montre-moi » (Étape 2)
    def _start_recording(self) -> None:
        if self.busy or self.recorder.is_recording():
            return
        self.txt_rec.configure(state="normal")
        self.txt_rec.delete("1.0", "end")
        self.txt_rec.insert("end", "🔴 Enregistrement démarré ! Montre tes gestes dans l'application voulue…\n")
        self.txt_rec.configure(state="disabled")
        self.btn_rec_start.configure(state="disabled")
        self.btn_rec_stop.configure(state="normal")
        self._show_stop_bar("🔴 ENREGISTREMENT « Montre-moi » en cours — Clique STOP quand tu as fini")
        self.recorder.start()

    def _on_recorded_step(self, _step: Dict[str, Any], desc: str) -> None:
        self.txt_rec.configure(state="normal")
        self.txt_rec.insert("end", f"  ✅ {desc}\n")
        self.txt_rec.see("end")
        self.txt_rec.configure(state="disabled")

    def _on_rec_notice(self, msg: str) -> None:
        self.txt_rec.configure(state="normal")
        self.txt_rec.insert("end", f"  {msg}\n")
        self.txt_rec.see("end")
        self.txt_rec.configure(state="disabled")

    def _stop_recording(self) -> None:
        steps = self.recorder.stop()
        self._hide_stop_bar()
        self.btn_rec_start.configure(state="normal")
        self.btn_rec_stop.configure(state="disabled")
        if not steps:
            self._on_rec_notice("Aucune étape enregistrée (rien à créer).")
            return
        r = {
            "id": "",
            "nom": f"Routine enregistrée ({time.strftime('%H:%M')})",
            "description": "Créée avec « Montre-moi ». Relis les étapes, modifie-les au besoin, puis approuve.",
            "exemple": False,
            "etapes": steps,
            "declencheur": {"type": "aucun"},
        }
        r = self.store.upsert(r)
        self.current_id = r["id"]
        self._refresh_routine_list()
        self._select_routine(r["id"])
        self.nb.select(self.tab_main)
        self.lbl_prog.configure(text=f"🎉 {len(steps)} étape(s) enregistrée(s) ! Vérifie-les puis clique « Approuver ».", fg=C["OK"])

    # ---- Déclencheurs (Étape 3)
    def _save_trigger_to_facteur(self) -> None:
        r = self._current_routine()
        if not r:
            return
        kind = self.v_trig_type.get()
        if kind != "aucun" and not M.is_routine_approved(r):
            messagebox.showwarning(
                "Approbation requise",
                "Par sécurité, approuve d'abord cette routine (bouton vert « ✅ Approuver ») avant de lui mettre un déclencheur automatique.",
                parent=self,
            )
            return
        trig: Dict[str, Any] = {"type": kind}
        if kind == "heure":
            trig["heure"] = self.v_trig_heure.get().strip() or "08:30"
        elif kind == "fichier":
            trig["dossier"] = self.v_trig_dossier.get().strip() or "Téléchargements"
            trig["motif"] = self.v_trig_motif.get().strip() or "*"
        elif kind == "arduino":
            trig["sujet"] = self.v_trig_sujet.get().strip() or "padawan/bureau/bouton"
        r["declencheur"] = trig
        self.store.upsert(r, keep_approval_if_unchanged=True)

        # Synchronise une règle propre dans Facteur (par identifiant de routine uniquement)
        try:
            synced = self._sync_facteur_rule(r, trig)
            self.lbl_trig_info.configure(text=f"✅ {synced}", fg=C["OK"])
        except Exception as ex:
            self.lbl_trig_info.configure(text=f"⚠ Déclencheur sauvegardé dans L'Apprenti, synchro Facteur : {ex}", fg=C["WARN"])

    def _sync_facteur_rule(self, routine: Dict[str, Any], trig: Dict[str, Any]) -> str:
        cfg_path = os.path.join(r"C:\web_private\facteur", "facteur_config.json")
        if not os.path.isfile(cfg_path):
            return "Déclencheur enregistré dans L'Apprenti (Facteur créera sa config à son ouverture)."
        with open(cfg_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        rules = data.setdefault("regles", [])
        rule_id = f"apprenti_{routine['id']}"
        rules[:] = [x for x in rules if x.get("id") != rule_id]
        if trig["type"] == "aucun":
            with open(cfg_path + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            os.replace(cfg_path + ".tmp", cfg_path)
            return "Déclencheur automatique retiré de Facteur."

        f_trig: Dict[str, Any]
        if trig["type"] == "heure":
            f_trig = {"type": "heure", "mode": "heure", "heure": trig["heure"]}
        elif trig["type"] == "arduino":
            f_trig = {"type": "wifi", "sujet": trig["sujet"], "filtre": ""}
        else:
            f_trig = {"type": "fichier"}

        new_rule = {
            "id": rule_id,
            "nom": f"🤖 L'Apprenti : {routine.get('nom')}",
            "actif": True,
            "priorite": 50,
            "dossiers": [],
            "declencheur": f_trig,
            "conditions": {"motifs": [trig.get("motif") or "*"]} if trig["type"] == "fichier" else {},
            "actions": [{"type": "routine", "routine_id": routine["id"]}],
            "continuer": False,
        }
        rules.append(new_rule)
        with open(cfg_path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(cfg_path + ".tmp", cfg_path)
        return f"Règle Facteur synchronisée (identifiant seul : {routine['id']})."

    def _test_countdown_ui(self) -> None:
        r = self._current_routine()
        if not r:
            return
        go = show_countdown_dialog(self, r.get("nom") or "Routine", "Test manuel", 5)
        if go:
            self._run_current(dry_run=True)
        else:
            self.lbl_trig_info.configure(text="❌ Compte à rebours annulé comme prévu !", fg=C["WARN"])

    # ---- IA locale (Étape 4)
    def _refresh_ollama_status(self) -> None:
        def _w():
            ok, models, msg = M.ollama_status(timeout=1.5)
            has_qwen = any("qwen2.5:7b" in m for m in models)
            txt = (f"🟢 {msg} — Modèle prêt : {M.OLLAMA_MODEL_DEFAULT}"
                   if (ok and has_qwen) else (f"🟡 {msg}" if ok else f"⚪ {msg}"))
            col = C["OK"] if (ok and has_qwen) else (C["WARN"] if ok else C["DIM"])
            self.ui_q.put(lambda: self.lbl_ollama.configure(text=txt, fg=col))
        threading.Thread(target=_w, daemon=True).start()

    def _fill_ai_prompt(self, text: str) -> None:
        self.txt_ai_prompt.delete("1.0", "end")
        self.txt_ai_prompt.insert("1.0", text)

    def _ask_ai(self) -> None:
        demande = self.txt_ai_prompt.get("1.0", "end-1c").strip()
        if not demande:
            return
        self.btn_ai_ask.configure(state="disabled")
        self.btn_ai_keep.configure(state="disabled")
        self.lbl_ai_state.configure(text="⏳ L'IA locale réfléchit (127.0.0.1)…", fg=C["ACC2"])
        self._set_ai_plan_text("Réflexion en cours avec qwen2.5:7b sur ton PC…")

        def _w():
            ok, routine, msg = M.ask_ollama_plan(demande)

            def _u():
                self.btn_ai_ask.configure(state="normal")
                if ok and routine:
                    self.pending_ai_routine = routine
                    lines = [f"📌 {routine['nom']}", f"💬 {msg}", ""]
                    for i, st in enumerate(routine["etapes"], 1):
                        lines.append(f"  {i}. {M.describe_step_fr(st)}")
                    lines.append("\n🔒 Rien n'a été exécuté. Clique le bouton vert pour ajouter et relire avant d'approuver.")
                    self._set_ai_plan_text("\n".join(lines))
                    self.btn_ai_keep.configure(state="normal")
                    self.lbl_ai_state.configure(text="✅ Plan prêt à vérifier !", fg=C["OK"])
                else:
                    self.pending_ai_routine = None
                    self._set_ai_plan_text(f"ℹ {msg}")
                    self.lbl_ai_state.configure(text="Plan non retenu", fg=C["WARN"])
            self.ui_q.put(_u)

        threading.Thread(target=_w, daemon=True).start()

    def _set_ai_plan_text(self, text: str) -> None:
        self.txt_ai_plan.configure(state="normal")
        self.txt_ai_plan.delete("1.0", "end")
        self.txt_ai_plan.insert("1.0", text)
        self.txt_ai_plan.configure(state="disabled")

    def _keep_ai_plan(self) -> None:
        if not self.pending_ai_routine:
            return
        r = self.store.upsert(self.pending_ai_routine)
        self.pending_ai_routine = None
        self.btn_ai_keep.configure(state="disabled")
        self.current_id = r["id"]
        self._refresh_routine_list()
        self._select_routine(r["id"])
        self.nb.select(self.tab_main)
        self.lbl_prog.configure(text="✨ Routine IA ajoutée ! Essaie-la sans agir, puis approuve-la si elle te plaît.", fg=C["OK"])

    # ---- utilitaires divers
    def _undo_files(self) -> None:
        ok, msg = M.undo_last_file_organization()
        messagebox.showinfo("Annulation du rangement", msg, parent=self)

    def _show_guide(self) -> None:
        again = messagebox.askyesno(
            "Petit guide de L'Apprenti (30 secondes)",
            "Bienvenue dans L'Apprenti !\n\n"
            "1. Essaie un exemple à gauche (ex. « Dire bonjour dans le Bloc-notes »).\n"
            "2. Clique « 👀 Essayer sans agir » pour voir ce qu'il va faire sans risque.\n"
            "3. Clique « ✅ Approuver cette routine » si tout te convient.\n"
            "4. Clique « ▶ Rejouer maintenant » pour le voir faire tout seul !\n"
            "5. Clique « 🔴 Montre-moi » pour enregistrer tes propres gestes.\n"
            "6. ⭐ Favori : mets tes routines préférées en haut à gauche pour les lancer d'un clic.\n"
            "7. Besoin d'arrêter tout de suite ? Clique 🛑 STOP ou fais Ctrl+Alt+Échap.\n\n"
            "🔒 Sécurité : 100 % local, aucun mot de passe enregistré, banques et connexions refusées, "
            "et aucun fichier n'est jamais écrasé.\n\n"
            "ℹ Limite honnête : le clic par nom (Windows UI Automation) marche sur les applis Windows natives "
            "(Bloc-notes, Calculatrice, Explorateur, Office, navigateur, etc.). Les applis dessinées sur mesure "
            "ou en Tkinter (y compris les fenêtres Padawan) n'exposent pas toujours leurs boutons à Windows : "
            "dans ce cas L'Apprenti ne devine jamais une position au hasard.\n\n"
            "Veux-tu refaire la visite guidée maintenant ?",
            parent=self,
        )
        if again:
            self.start_tour(mark_done=False)

    def _show_guide_old(self) -> None:
        messagebox.showinfo(
            "Petit guide de L'Apprenti (30 secondes)",
            "Bienvenue dans L'Apprenti !\n\n"
            "1. Essaie un exemple à gauche (ex. « Dire bonjour dans le Bloc-notes »).\n"
            "2. Clique « 👀 Essayer sans agir » pour voir ce qu'il va faire sans risque.\n"
            "3. Clique « ▶ Rejouer maintenant » pour le voir faire tout seul !\n"
            "4. Clique « 🔴 Montre-moi » pour enregistrer tes propres gestes.\n"
            "5. Besoin d'arrêter tout de suite ? Clique 🛑 STOP ou fais Ctrl+Alt+Échap.\n\n"
            "🔒 Sécurité : 100 % local, aucun mot de passe enregistré, banques et connexions refusées, "
            "et aucun fichier n'est jamais écrasé.\n\n"
            "ℹ Limite honnête : le clic par nom (Windows UI Automation) marche sur les applis Windows natives "
            "(Bloc-notes, Calculatrice, Explorateur, Office, navigateur, etc.). Les applis dessinées sur mesure "
            "ou en Tkinter (y compris les fenêtres Padawan) n'exposent pas toujours leurs boutons à Windows : "
            "dans ce cas L'Apprenti ne devine jamais une position au hasard.",
            parent=self,
        )

    def _take_own_window_shot(self) -> None:
        """Capture UNIQUEMENT la fenêtre de L'Apprenti (jamais le bureau de Marc)."""
        try:
            from PIL import Image
            self.update()
            hwnd = self.winfo_id()
            top = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
            rect = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(top, ctypes.byref(rect))
            w = max(1, rect.right - rect.left)
            h = max(1, rect.bottom - rect.top)
            if w > 8000 or h > 8000:
                M.log_event("ERREUR", f"Capture fenêtre : taille inattendue {w}x{h} rect=({rect.left},{rect.top},{rect.right},{rect.bottom})")
                w, h = min(w, 8000), min(h, 8000)
            # PrintWindow (PW_RENDERFULLCONTENT=2) capture uniquement notre propre fenêtre
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            user32.GetWindowDC.restype = ctypes.c_void_p
            user32.GetWindowDC.argtypes = [ctypes.c_void_p]
            user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            user32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
            gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
            gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
            gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
            gdi32.SelectObject.restype = ctypes.c_void_p
            gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
            gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
            gdi32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
                                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            hdc_win = user32.GetWindowDC(top)
            hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
            hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
            gdi32.SelectObject(hdc_mem, hbmp)
            user32.PrintWindow(top, hdc_mem, 2)
            # Ajoute les fenêtres secondaires de L'Apprenti (bulle de visite guidée), jamais celles de Marc
            try:
                pid_self = os.getpid()
                extras = []
                @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                def _enum(h, _l):
                    p = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(h, ctypes.byref(p))
                    if p.value == pid_self and h != top and user32.IsWindowVisible(h):
                        extras.append(h)
                    return True
                user32.EnumWindows(_enum, 0)
                for hx in extras:
                    rr = wintypes.RECT()
                    user32.GetWindowRect(hx, ctypes.byref(rr))
                    ew, eh = max(1, rr.right - rr.left), max(1, rr.bottom - rr.top)
                    hdc2 = gdi32.CreateCompatibleDC(hdc_win)
                    hb2 = gdi32.CreateCompatibleBitmap(hdc_win, ew, eh)
                    gdi32.SelectObject(hdc2, hb2)
                    user32.PrintWindow(hx, hdc2, 2)
                    gdi32.BitBlt(hdc_mem, rr.left - rect.left, rr.top - rect.top, ew, eh, hdc2, 0, 0, 0x00CC0020)
                    gdi32.DeleteObject(hb2)
                    gdi32.DeleteDC(hdc2)
            except Exception:
                pass

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [("biSize", ctypes.wintypes.DWORD), ("biWidth", ctypes.wintypes.LONG),
                            ("biHeight", ctypes.wintypes.LONG), ("biPlanes", ctypes.wintypes.WORD),
                            ("biBitCount", ctypes.wintypes.WORD), ("biCompression", ctypes.wintypes.DWORD),
                            ("biSizeImage", ctypes.wintypes.DWORD), ("biXPelsPerMeter", ctypes.wintypes.LONG),
                            ("biYPelsPerMeter", ctypes.wintypes.LONG), ("biClrUsed", ctypes.wintypes.DWORD),
                            ("biClrImportant", ctypes.wintypes.DWORD)]

            bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            buf = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bmi), 0)
            img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
            img.save(self.shot_path)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(top, hdc_win)
        except Exception as ex:
            import traceback
            M.log_event("ERREUR", "Capture fenêtre : " + repr(ex) + " | " + traceback.format_exc().replace("\n", " / "))
        finally:
            self._on_close()

    def _on_close(self) -> None:
        self._closing = True
        for aid in list(self._after_ids):
            try:
                self.after_cancel(aid)
            except Exception:
                pass
        self._after_ids.clear()
        try:
            self.robot.stop()
        except Exception:
            pass
        try:
            if getattr(self, "fusion", None) is not None:
                self.fusion.home_robot.stop()
        except Exception:
            pass
        try:
            if self.tour is not None:
                self.tour.close()
        except Exception:
            pass
        try:
            self.voice.stop()
        except Exception:
            pass
        try:
            self.recorder.stop()
        except Exception:
            pass
        try:
            self.emergency.stop_global_hotkey()
        except Exception:
            pass
        self._hide_stop_bar()
        self.destroy()


    # ================================================================ v1.1
    def _left_scroll_set(self, first, last) -> None:
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.left_scroll.pack_forget()
        else:
            self.left_scroll.pack(side="right", fill="y", before=self.left_canvas)
        self.left_scroll.set(first, last)

    def _on_left_canvas_configure(self, e) -> None:
        self.left_canvas.itemconfigure(self._left_win, width=e.width)
        inner = self.left_inner
        need = inner.winfo_reqheight()
        h = max(e.height, need)
        self.left_canvas.itemconfigure(self._left_win, height=h)
        self.left_canvas.configure(scrollregion=(0, 0, e.width, h))

    def _on_root_configure(self, e) -> None:
        if e.widget is not self:
            return
        try:
            self._apply_compact(self.winfo_width() < 1700, self.winfo_height() < 900)
        except Exception:
            pass

    def _apply_compact(self, narrow: bool, short: bool) -> None:
        key = (narrow, short)
        if key == self._compact:
            return
        self._compact = key
        # Onglets
        tabs = [("  🎬 Ma routine  ", " 🎬 Routine "), ("  🔴 Montre-moi  ", " 🔴 Montre-moi "),
                ("  ⏰ Déclencheurs  ", " ⏰ Déclench. "), ("  ✨ IA locale  ", " ✨ IA "), ("  🕘 Historique  ", " 🕘 Historique ")]
        frames = [self.tab_main, self.tab_rec, self.tab_trig, self.tab_ai, self.tab_hist]
        for fr_, (full, small) in zip(frames, tabs):
            self.nb.tab(fr_, text=small if narrow else full)
        st = ttk.Style(self)
        st.configure("TNotebook.Tab", padding=(8, 6) if narrow else (14, 8))
        # Boutons d'action
        self.btn_run.configure(text="▶ Rejouer" if narrow else "▶ Rejouer maintenant")
        self.btn_dry.configure(text="👀 Essayer sans agir" if narrow else "👀 Essayer sans agir")
        self.btn_approve.configure(text="✅ Approuver" if narrow else "✅ Approuver cette routine")
        self.btn_save.configure(text="💾" if narrow else "💾 Sauvegarder")
        for b in (self.btn_run, self.btn_dry, self.btn_approve):
            b.configure(padx=8 if narrow else 14)
        # En-tête
        self.cb_anim.configure(text="Anim." if narrow else "Animations")
        if narrow:
            self.cb_adv.pack_forget()
        elif not self.cb_adv.winfo_ismapped():
            self.cb_adv.pack(side="right", padx=8, before=self.cb_anim)
        if self.col_l is not None:
            self.col_l.configure(width=440 if narrow else 470)
        self._refresh_voice_btn()
        # Hauteur : journal plus court et robot plus petit si la fenêtre est basse
        self.txt_log.configure(height=3 if short else 5)
        self.robot.set_size(92 if short else 118)

    def _after(self, ms: int, fn) -> Optional[str]:
        if self._closing:
            return None
        aid = self.after(ms, fn)
        self._after_ids.append(aid)
        return aid

    def _show_without_activation(self) -> None:
        """Affiche la fenêtre de test SANS prendre le focus (WS_EX_NOACTIVATE)."""
        try:
            self.update_idletasks()
            u = ctypes.windll.user32
            hwnd = u.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            ex = u.GetWindowLongW(hwnd, -20)
            u.SetWindowLongW(hwnd, -20, ex | 0x08000000 | 0x00000080)  # NOACTIVATE | TOOLWINDOW
            self.deiconify()
            if not self.shot_small:
                self.state("zoomed")
            # SWP_NOACTIVATE|SWP_NOMOVE|SWP_NOSIZE|SWP_SHOWWINDOW, HWND_BOTTOM pour ne pas couvrir Marc
            u.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0010 | 0x0002 | 0x0001 | 0x0040)
        except Exception:
            try:
                self.deiconify()
            except Exception:
                pass

    def _prepare_shot_view(self) -> None:
        if self.shot_tab == "hist":
            self.nb.select(self.tab_hist)
        if self.shot_tab in ("accueil", "automates", "ia", "avance", "routines") and getattr(self, "fusion", None):
            self.fusion.show(self.shot_tab)
        if self.tour_demo:
            self.start_tour(mark_done=False, demo=True)
        self._after(900, self._take_own_window_shot)

    # ---- étapes en direct
    def _render_steps(self) -> None:
        r = self._current_routine()
        sel = self.lb_steps.curselection()
        self.lb_steps.delete(0, "end")
        if not r:
            return
        icons = {"en_cours": "▶", "ok": "✅", "erreur": "❌", "stop": "🛑", "sautee": "↷"}
        colors = {"en_cours": C["ACC2"], "ok": C["OK"], "erreur": C["ERR"], "stop": C["WARN"], "sautee": C["DIM"]}
        for i, st in enumerate(r.get("etapes") or [], 1):
            state = self.step_states.get(i, "")
            ic = icons.get(state, " ")
            suffix = {"sautee": "   (déjà faite avant la reprise)", "en_cours": "   ← en cours"}.get(state, "")
            self.lb_steps.insert("end", f" {ic} {i}.  {M.describe_step_fr(st)}{suffix}")
            if state:
                try:
                    self.lb_steps.itemconfig(i - 1, fg=colors[state])
                    if state == "en_cours":
                        self.lb_steps.itemconfig(i - 1, bg="#2b3d1f")
                except Exception:
                    pass
        for s in sel:
            if s < self.lb_steps.size():
                self.lb_steps.selection_set(s)

    # ---- favoris
    def _refresh_favorites(self) -> None:
        if not hasattr(self, "fav_box"):
            return
        for w in self.fav_box.winfo_children():
            w.destroy()
        favs = [self.store.get(i) for i in (self.prefs.get("favoris") or [])]
        favs = [f for f in favs if f]
        tk.Label(self.fav_box, text="⭐ Mes favoris", bg=C["PANEL"], fg=C["ACC2"], font=FONT_BOLD).pack(anchor="w")
        if not favs:
            tk.Label(self.fav_box, text="Choisis une routine puis clique « ☆ Favori » : un gros bouton apparaîtra ici.",
                     bg=C["PANEL"], fg=C["DIM"], font=FONT_SM, wraplength=380, justify="left").pack(anchor="w")
            return
        for f in favs[:6]:
            ok = M.is_routine_approved(f)
            label = ("▶ " if ok else "🔒 ") + (f.get("nom") or f.get("id"))
            b = mk_btn(self.fav_box, label, lambda rid=f["id"]: self._launch_favorite(rid),
                       style="accent" if ok else "ghost", big=True,
                       tip="Lance cette routine favorite." if ok else
                       "Pas encore approuvée : ce bouton t'amène à l'approbation (rien ne se lance).")
            b.configure(wraplength=370, justify="left", anchor="w")
            b.pack(fill="x", pady=2)

    def _refresh_fav_btn(self) -> None:
        if hasattr(self, "btn_fav") and self.current_id:
            self.btn_fav.configure(text="⭐ Favori" if M.is_favorite(self.prefs, self.current_id) else "☆ Favori")

    def _toggle_favorite(self) -> None:
        if not self.current_id:
            return
        M.toggle_favorite(self.prefs, self.current_id)
        M.save_prefs(self.prefs)
        self._refresh_routine_list()

    def _launch_favorite(self, rid: str) -> None:
        r = self.store.get(rid)
        decision, msg = M.favorite_launch_decision(r)
        self._select_routine(rid)
        self.nb.select(self.tab_main)
        if decision == "lancer":
            self._run_current(dry_run=False, require_approved=True)
        elif decision == "approuver":
            self._lead_to_approval(r, msg)
        else:
            self.prefs["favoris"] = [x for x in self.prefs.get("favoris", []) if x != rid]
            M.save_prefs(self.prefs)
            self._refresh_favorites()

    def _lead_to_approval(self, r: Dict[str, Any], msg: str = "") -> None:
        self.nb.select(self.tab_main)
        self.lbl_prog.configure(text=msg or "Cette routine doit être approuvée avant d'être lancée.", fg=C["WARN"])
        try:
            self.btn_approve.configure(bg="#2fbf6f")
            self._after(1600, lambda: self.btn_approve.configure(bg="#1e7a4c"))
        except Exception:
            pass
        self._set_robot("observe", "Relis puis approuve 🙂")

    # ---- voix
    def _refresh_voice_btn(self) -> None:
        on = bool(self.prefs.get("voix"))
        narrow = bool(self._compact and self._compact[0]) if hasattr(self, "_compact") else False
        if narrow:
            self.btn_voice.configure(text="🔊 Voix" if on else "🔇 Voix")
        else:
            self.btn_voice.configure(text="🔊 Voix : activée" if on else "🔇 Voix : éteinte")

    def _toggle_voice(self) -> None:
        self.prefs["voix"] = not bool(self.prefs.get("voix"))
        M.save_prefs(self.prefs)
        self.voice.enabled = bool(self.prefs["voix"])
        self._refresh_voice_btn()
        if self.voice.enabled:
            self.voice.say("Voix activée. Bonjour !")

    def _toggle_anim(self) -> None:
        self.prefs["animations_reduites"] = not bool(self.v_anim.get())
        M.save_prefs(self.prefs)
        self.robot.set_reduced(bool(self.prefs["animations_reduites"]))

    # ---- robot + grades
    def _set_robot(self, state: str, text: str = "") -> None:
        try:
            self.robot.set_state(state)
            labels = {"repos": "Je me repose. Choisis une routine !", "observe": "J'observe sans rien toucher…",
                      "travaille": "Je travaille pour toi…", "reussite": "Réussi ! 🎉", "bloque": "Je suis bloqué… je t'explique."}
            self.lbl_robot.configure(text=text or labels.get(state, ""))
        except Exception:
            pass

    def _refresh_grade(self, animate: bool = False) -> None:
        g = M.grade_for(M.load_success_count())
        self.lbl_grade.configure(text=f"{g['icone']} Grade : {g['nom']}")
        if g["suivant"]:
            self.lbl_grade_next.configure(text=f"{g['compte']} routine(s) réussie(s) • encore {g['reste']} avant « {g['suivant']} »")
        else:
            self.lbl_grade_next.configure(text=f"{g['compte']} routine(s) réussie(s) • grade maximum !")
        self.robot.set_grade(g["index"])
        if animate:
            self.robot.celebrate_grade(g["nom"])
            self.voice.say(f"Nouveau grade : {g['nom']} !")

    # ---- historique
    def _build_tab_hist(self) -> None:
        box = tk.Frame(self.tab_hist, bg=C["CARD"], padx=16, pady=14, highlightthickness=1, highlightbackground=C["LINE"])
        box.pack(fill="both", expand=True, padx=8, pady=8)
        top = tk.Frame(box, bg=C["CARD"])
        top.pack(fill="x")
        tk.Label(top, text="🕘 Historique des routines", bg=C["CARD"], fg=C["ACC"], font=FONT_TITLE).pack(side="left")
        mk_btn(top, "🧹 Effacer l'historique", self._clear_history_ui, style="ghost",
               tip="Efface seulement cet historique. Ton grade et tes routines restent intacts.").pack(side="right")
        tk.Label(box, text="Date, routine, résultat et durée. Le texte écrit par une routine n'est JAMAIS noté ici. "
                           "100 % local, 200 dernières lignes maximum.",
                 bg=C["CARD"], fg=C["DIM"], font=FONT_SM, anchor="w").pack(fill="x", pady=(4, 8))
        cols = ("date", "routine", "mode", "resultat", "duree")
        sth = ttk.Style(self)
        sth.configure("Hist.Treeview", background=C["DEEP"], fieldbackground=C["DEEP"], foreground=C["TEXT"],
                      rowheight=30, font=FONT_BODY, borderwidth=0)
        sth.configure("Hist.Treeview.Heading", background=C["BTN"], foreground=C["TEXT"], font=FONT_BOLD)
        sth.map("Hist.Treeview", background=[("selected", C["SEL"])])
        self.tree_hist = ttk.Treeview(box, columns=cols, show="headings", height=16, style="Hist.Treeview")
        for c, lab, w in (("date", "Quand", 170), ("routine", "Routine", 380), ("mode", "Mode", 110),
                          ("resultat", "Résultat", 150), ("duree", "Durée", 100)):
            self.tree_hist.heading(c, text=lab)
            self.tree_hist.column(c, width=w, anchor="w")
        self.tree_hist.pack(fill="both", expand=True)
        self.lbl_hist_empty = tk.Label(box, text="", bg=C["CARD"], fg=C["DIM"], font=FONT_BODY)
        self.lbl_hist_empty.pack(anchor="w", pady=(6, 0))

    def _on_tab_changed(self, _e=None) -> None:
        try:
            if self.nb.select() == str(self.tab_hist):
                self._refresh_history()
        except Exception:
            pass

    def _refresh_history(self) -> None:
        self.tree_hist.delete(*self.tree_hist.get_children())
        items = M.load_history()
        for e in reversed(items):
            self.tree_hist.insert("", "end", values=(e.get("date", ""), e.get("routine", ""), e.get("mode", ""),
                                                     e.get("resultat", ""), M.format_duration_fr(e.get("duree_s", 0))))
        self.lbl_hist_empty.configure(text="" if items else "Rien pour l'instant. Lance une routine et elle apparaîtra ici.")

    def _clear_history_ui(self) -> None:
        if messagebox.askyesno("Effacer l'historique", "Effacer l'historique des routines ?\n\n"
                               "Ton grade et tes routines ne changent pas.", parent=self):
            M.clear_history()
            self._refresh_history()

    # ---- aide quand ça bloque + reprise choisie
    def _show_failure_help(self, routine: Dict[str, Any], failure: Optional[Dict[str, Any]]) -> None:
        info = M.explain_failure_fr(failure)
        win = tk.Toplevel(self)
        win.title("L'Apprenti a besoin d'un coup de main")
        win.configure(bg=C["PANEL"])
        win.transient(self)
        fr = tk.Frame(win, bg=C["PANEL"], padx=20, pady=16)
        fr.pack(fill="both", expand=True)
        tk.Label(fr, text=info["titre"], bg=C["PANEL"], fg=C["WARN"], font=FONT_TITLE).pack(anchor="w")
        if info["etape"]:
            tk.Label(fr, text="Étape : " + info["etape"], bg=C["PANEL"], fg=C["DIM"], font=FONT_BODY,
                     wraplength=620, justify="left").pack(anchor="w", pady=(4, 0))
        tk.Label(fr, text="Pourquoi : " + info["cause"], bg=C["PANEL"], fg=C["TEXT"], font=FONT_BOLD,
                 wraplength=620, justify="left").pack(anchor="w", pady=(8, 4))
        for tip in info["conseils"]:
            tk.Label(fr, text="• " + tip, bg=C["PANEL"], fg=C["TEXT"], font=FONT_BODY, wraplength=620,
                     justify="left").pack(anchor="w")
        if info["avertissement"]:
            tk.Label(fr, text=info["avertissement"], bg="#3d2a08", fg=C["ACC2"], font=FONT_BOLD, wraplength=620,
                     justify="left", padx=10, pady=8).pack(fill="x", pady=(8, 4))
        if info["detail"]:
            tk.Label(fr, text="Détail : " + info["detail"], bg=C["PANEL"], fg=C["DIM"], font=FONT_SM,
                     wraplength=620, justify="left").pack(anchor="w", pady=(4, 6))

        etapes = routine.get("etapes") or []
        tk.Label(fr, text="Reprendre à partir de quelle étape ? (rien ne repart tout seul)", bg=C["PANEL"],
                 fg=C["ACC"], font=FONT_BOLD).pack(anchor="w", pady=(8, 2))
        choices = [f"{i}. {M.describe_step_fr(s)}" for i, s in enumerate(etapes, 1)]
        v = tk.StringVar(value=choices[max(0, int((failure or {}).get("index") or 1) - 1)] if choices else "")
        cb = ttk.Combobox(fr, textvariable=v, values=choices, state="readonly", width=70, font=FONT_BODY)
        cb.pack(fill="x", pady=(0, 10))

        row = tk.Frame(fr, bg=C["PANEL"])
        row.pack(fill="x")

        def _resume():
            if not choices:
                return
            idx = choices.index(v.get()) + 1 if v.get() in choices else 1
            win.destroy()
            self._run_current(dry_run=False, start_index=idx)

        def _try():
            win.destroy()
            self._run_current(dry_run=True)

        mk_btn(row, "Fermer", win.destroy, style="ghost", big=True).pack(side="left")
        mk_btn(row, "👀 Essayer sans agir", _try, style="normal", big=True).pack(side="left", padx=8)
        mk_btn(row, "↪ Reprendre à cette étape", _resume, style="accent", big=True,
               tip="Reprend seulement quand TU cliques. Les confirmations de sécurité restent demandées.").pack(side="right")
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h = max(680, win.winfo_reqwidth()), win.winfo_reqheight()
        win.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    # ---- visite guidée
    def start_tour(self, *, mark_done: bool = True, demo: bool = False) -> None:
        try:
            if self.tour is not None:
                self.tour.close()
        except Exception:
            pass
        self.tour = GuidedTour(self, demo=demo)
        if mark_done:
            self.prefs["visite_faite"] = True
            M.save_prefs(self.prefs)


# ================================================================ Petit robot Padawan animé (dessin original, Canvas)
class RobotPadawan:
    """Robot dessiné sur Canvas : tête, antenne, yeux, petite tresse de Padawan sur le côté.

    États : repos, observe, travaille, reussite, bloque. Léger (≈ 8 images/s), s'arrête à la fermeture.
    """

    def __init__(self, parent: tk.Misc, size: int = 118, bg: str = "#0a101d") -> None:
        self.c = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
        self.size = size
        self.state = "repos"
        self.grade = 0
        self.reduced = False
        self.tick = 0
        self._after_id: Optional[str] = None
        self._banner = ""
        self._banner_until = 0
        self._closed = False
        self._schedule()

    def pack(self, **kw) -> None:
        self.c.pack(**kw)

    def set_state(self, state: str) -> None:
        self.state = state
        self._draw()

    def set_size(self, size: int) -> None:
        if size != self.size:
            self.size = size
            self.c.configure(width=size, height=size)
            self._draw()

    def set_grade(self, idx: int) -> None:
        self.grade = max(0, min(4, int(idx)))
        self._draw()

    def set_reduced(self, reduced: bool) -> None:
        self.reduced = bool(reduced)
        self._draw()

    def celebrate_grade(self, name: str) -> None:
        self._banner = f"Nouveau grade !"
        self._banner_until = self.tick + (8 if self.reduced else 28)
        self.state = "reussite"
        self._draw()

    def _schedule(self) -> None:
        if self._closed:
            return
        self.tick += 1
        if self._banner and self.tick > self._banner_until:
            self._banner = ""
        if not self.reduced or self.tick % 4 == 0:
            self._draw()
        try:
            self._after_id = self.c.after(125, self._schedule)
        except Exception:
            self._after_id = None

    def stop(self) -> None:
        self._closed = True
        if self._after_id:
            try:
                self.c.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _draw(self) -> None:
        import math
        c = self.c
        try:
            c.delete("all")
        except Exception:
            return
        s = self.size / 118.0
        t = 0 if self.reduced else self.tick
        bob = 0
        if not self.reduced:
            if self.state == "repos":
                bob = math.sin(t / 5.0) * 1.5
            elif self.state == "travaille":
                bob = math.sin(t / 1.5) * 1.2
            elif self.state == "reussite":
                bob = -abs(math.sin(t / 2.0)) * 5
        oy = bob * s

        def R(x0, y0, x1, y1, **kw):
            return c.create_rectangle(x0 * s, (y0 + bob) * s, x1 * s, (y1 + bob) * s, **kw)

        def O(x0, y0, x1, y1, **kw):
            return c.create_oval(x0 * s, (y0 + bob) * s, x1 * s, (y1 + bob) * s, **kw)

        body_col = "#3a5a8c"
        accent = "#3ad1c2"
        # corps
        R(36, 70, 82, 104, fill=body_col, outline="#6f8fc4", width=2)
        R(46, 78, 72, 92, fill="#0f1724", outline=accent)
        # bras
        arm = 0
        if self.state == "reussite" and not self.reduced:
            arm = -10
        elif self.state == "travaille" and not self.reduced:
            arm = math.sin(t / 1.5) * 4
        c.create_line(36 * s, 78 * s + oy, 22 * s, (88 + arm) * s + oy, fill="#6f8fc4", width=int(5 * s), capstyle="round")
        c.create_line(82 * s, 78 * s + oy, 96 * s, (88 - arm) * s + oy, fill="#6f8fc4", width=int(5 * s), capstyle="round")
        # tête
        R(30, 26, 88, 66, fill="#dfe8f7", outline="#8aa4cf", width=2)
        R(36, 34, 82, 56, fill="#0b1a2e", outline="#1f3458")
        # antenne
        c.create_line(59 * s, 26 * s + oy, 59 * s, 14 * s + oy, fill="#8aa4cf", width=int(2 * s))
        lamp = {"repos": "#6f8fc4", "observe": "#ffcc55", "travaille": "#3ad1c2", "reussite": "#55ff99", "bloque": "#ff4d6d"}[self.state]
        if self.state == "travaille" and not self.reduced and t % 4 < 2:
            lamp = "#1f7f77"
        O(54, 6, 64, 16, fill=lamp, outline="")
        # yeux
        blink = (not self.reduced) and self.state == "repos" and (t % 32 in (0, 1))
        look = 0
        if self.state == "observe":
            look = (math.sin(t / 4.0) * 3) if not self.reduced else 0
        if self.state == "bloque":
            for ex in (47, 71):
                c.create_line((ex - 5) * s, 40 * s + oy, (ex + 5) * s, 50 * s + oy, fill="#ff7a90", width=int(3 * s))
                c.create_line((ex - 5) * s, 50 * s + oy, (ex + 5) * s, 40 * s + oy, fill="#ff7a90", width=int(3 * s))
        elif blink:
            for ex in (47, 71):
                c.create_line((ex - 5) * s, 45 * s + oy, (ex + 5) * s, 45 * s + oy, fill=accent, width=int(3 * s))
        elif self.state == "reussite":
            for ex in (47, 71):
                c.create_arc((ex - 6) * s, 40 * s + oy, (ex + 6) * s, 52 * s + oy, start=20, extent=140,
                             style="arc", outline="#55ff99", width=int(3 * s))
        else:
            for ex in (47, 71):
                O(ex - 4 + look, 40, ex + 4 + look, 50, fill=accent, outline="")
        # bouche
        if self.state == "bloque":
            c.create_line(50 * s, 61 * s + oy, 68 * s, 59 * s + oy, fill="#5a6f95", width=int(2 * s))
        elif self.state in ("reussite",):
            c.create_arc(48 * s, 52 * s + oy, 70 * s, 64 * s + oy, start=200, extent=140, style="arc", outline="#3a5a8c", width=int(2 * s))
        else:
            c.create_line(52 * s, 60 * s + oy, 66 * s, 60 * s + oy, fill="#5a6f95", width=int(2 * s))
        # petite tresse de Padawan sur le côté droit de la tête (3 perles tressées)
        sway = math.sin(t / 3.0) * 2 if not self.reduced else 0
        braid_col = "#c9a15a"
        bead_cols = ["#c9a15a", "#e0bd78", "#b08a45"]
        pts = [(88, 36), (93 + sway * 0.4, 46), (95 + sway * 0.7, 57), (94 + sway, 68)]
        for k in range(len(pts) - 1):
            x0, y0 = pts[k]
            x1, y1 = pts[k + 1]
            c.create_line(x0 * s, y0 * s + oy, x1 * s, y1 * s + oy, fill=braid_col, width=int(3 * s))
        for k, (x, y) in enumerate(pts[1:]):
            O(x - 4, y - 3.5, x + 4, y + 3.5, fill=bead_cols[k], outline="#7a5d2a")
        # petite attache + perle de grade au bout
        grade_cols = ["#9fb0d0", "#3ad1c2", "#ffcc55", "#ff9f43", "#c792ff"]
        xb, yb = pts[-1]
        O(xb - 3.5, yb + 3, xb + 3.5, yb + 10, fill=grade_cols[self.grade], outline="#ffffff")
        # étincelles de réussite / changement de grade
        if self.state == "reussite" and not self.reduced:
            for k, (sx, sy) in enumerate(((16, 22), (102, 20), (12, 60), (106, 58))):
                if (t + k) % 3 != 0:
                    rr = 3
                    c.create_line((sx - rr) * s, sy * s, (sx + rr) * s, sy * s, fill="#ffcc55", width=2)
                    c.create_line(sx * s, (sy - rr) * s, sx * s, (sy + rr) * s, fill="#ffcc55", width=2)
        if self._banner:
            c.create_rectangle(2, 2, self.size - 2, 18 * s, fill="#3d2c0e", outline="#ffcc55")
            c.create_text(self.size / 2, 9 * s, text=self._banner, fill="#ffcc55", font=("Segoe UI", 8, "bold"))


# ================================================================ Visite guidée (passable, relançable)
class GuidedTour:
    STEPS = [
        ("lb_card", "1️⃣ Choisis un exemple", "Clique sur « Dire bonjour dans le Bloc-notes » dans la liste de gauche."),
        ("btn_dry", "2️⃣ Essaie sans agir", "Clique « 👀 Essayer sans agir » : L'Apprenti vérifie chaque étape sans rien toucher."),
        ("btn_approve", "3️⃣ Approuve", "Si les étapes te conviennent, clique « ✅ Approuver cette routine »."),
        ("btn_run", "4️⃣ Rejoue", "Clique « ▶ Rejouer maintenant » et regarde L'Apprenti faire tout seul. 🛑 STOP l'arrête à tout moment."),
    ]

    def __init__(self, app: "ApprentiApp", demo: bool = False) -> None:
        self.app = app
        self.i = 0
        self.demo = demo
        self.win = tk.Toplevel(app)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        if app.no_activate and IS_WIN:
            try:
                self.win.withdraw()
            except Exception:
                pass
        fr = tk.Frame(self.win, bg="#10243a", padx=16, pady=12, highlightthickness=2, highlightbackground=C["ACC"])
        fr.pack()
        self.lbl_t = tk.Label(fr, text="", bg="#10243a", fg=C["ACC2"], font=FONT_H2, anchor="w")
        self.lbl_t.pack(fill="x")
        self.lbl_b = tk.Label(fr, text="", bg="#10243a", fg=C["TEXT"], font=FONT_BODY, wraplength=380, justify="left")
        self.lbl_b.pack(fill="x", pady=(4, 8))
        row = tk.Frame(fr, bg="#10243a")
        row.pack(fill="x")
        mk_btn(row, "Passer la visite", self.finish, style="ghost").pack(side="left")
        self.btn_next = mk_btn(row, "Suivant ▶", self.next, style="accent")
        self.btn_next.pack(side="right")
        self._hl_target = None
        self._hl_saved = None
        self._show()
        if app.no_activate and IS_WIN:
            try:
                self.win.update_idletasks()
                u = ctypes.windll.user32
                h = u.GetAncestor(self.win.winfo_id(), 2) or self.win.winfo_id()
                u.SetWindowLongW(h, -20, u.GetWindowLongW(h, -20) | 0x08000000 | 0x00000080)
                self.win.deiconify()
                u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0010 | 0x0002 | 0x0001 | 0x0040)
            except Exception:
                pass

    def _target(self, key: str):
        a = self.app
        if key == "lb_card":
            return a.routine_cards.get("exemple_bloc_notes") or a.list_canvas
        return getattr(a, key, None)

    def _clear_hl(self) -> None:
        if self._hl_target is not None and self._hl_saved is not None:
            try:
                self._hl_target.configure(**self._hl_saved)
            except Exception:
                pass
        self._hl_target = None
        self._hl_saved = None

    def _show(self) -> None:
        self._clear_hl()
        if self.i >= len(self.STEPS):
            self.finish()
            return
        key, title, body = self.STEPS[self.i]
        fu = getattr(self.app, "fusion", None)
        if fu is not None and fu.current != "routines":
            try:
                fu.show("routines")
                self.app.update_idletasks()
            except Exception:
                pass
        self.lbl_t.configure(text=f"{title}   ({self.i + 1}/{len(self.STEPS)})")
        self.lbl_b.configure(text=body)
        self.btn_next.configure(text="Terminer ✔" if self.i == len(self.STEPS) - 1 else "Suivant ▶")
        tgt = self._target(key)
        if key == "lb_card":
            try:
                self.app.nb.select(self.app.tab_main)
            except Exception:
                pass
        if tgt is not None:
            try:
                if key == "lb_card":
                    self._hl_saved = {"highlightthickness": 0}
                    tgt.configure(highlightthickness=3, highlightbackground=C["ACC2"])
                    tgt.configure(highlightbackground=C["ACC2"])
                else:
                    self._hl_saved = {"highlightthickness": tgt.cget("highlightthickness")}
                    tgt.configure(highlightthickness=3, highlightbackground=C["ACC2"])
                self._hl_target = tgt
            except Exception:
                pass
        self._place(tgt)

    def _place(self, tgt) -> None:
        try:
            self.win.update_idletasks()
            w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
            if tgt is not None:
                x = tgt.winfo_rootx() + tgt.winfo_width() + 12
                y = tgt.winfo_rooty()
                if x + w > self.app.winfo_screenwidth() - 10:
                    x = max(10, tgt.winfo_rootx() - w - 12)
                y = min(max(10, y), self.app.winfo_screenheight() - h - 60)
            else:
                x, y = 200, 200
            self.win.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def next(self) -> None:
        self.i += 1
        self._show()

    def on_run_finished(self, *, dry_run: bool, ok: bool) -> None:
        if dry_run and self.i == 1:
            self.i = 2
            self._show()
        elif not dry_run and self.i >= 3:
            self.finish()

    def on_approved(self) -> None:
        if self.i == 2:
            self.i = 3
            self._show()

    def finish(self) -> None:
        self.close()
        self.app.tour = None

    def close(self) -> None:
        self._clear_hl()
        try:
            self.win.destroy()
        except Exception:
            pass



def main() -> int:
    ap = argparse.ArgumentParser(description="L'Apprenti — Assistant local de routines Windows")
    ap.add_argument("--selftest", action="store_true", help="Vérifications rapides sans interface")
    ap.add_argument("--shot", default="", help="Capture uniquement la fenêtre de L'Apprenti puis quitte")
    ap.add_argument("--shot-small", action="store_true", help="Avec --shot : fenêtre plus petite (non agrandie)")
    ap.add_argument("--shot-tab", default="", help="Avec --shot : onglet à montrer (hist, ...)")
    ap.add_argument("--tour-demo", action="store_true", help="Avec --shot : montrer la visite guidée")
    ap.add_argument("--onglet", default="", choices=["", "accueil", "routines", "automates", "ia", "avance"],
                    help="Page d'ouverture de L'Apprenti 2.0")
    ap.add_argument("--trigger", default="", help="Lance une routine approuvée par son identifiant")
    ap.add_argument("--source", default="Facteur", help="Nom du déclencheur")
    ap.add_argument("--dry-run", action="store_true", help="Mode essai (avec --trigger)")
    args = ap.parse_args()

    if args.selftest:
        st = M.RoutineStore()
        print(f"L'Apprenti {M.APPRENTI_VER} — {len(st.routines)} routine(s), UIA={M.UIA_AVAILABLE}, PyAutoGUI={M.PYAUTOGUI_AVAILABLE}")
        return 0

    if args.trigger:
        ok, msg = M.trigger_approved_routine_by_id(
            args.trigger,
            source=args.source,
            dry_run=args.dry_run,
            countdown_fn=lambda nom, src, sec: show_countdown_dialog(None, nom, src, sec),
            confirm_fn=lambda t, q: messagebox.askyesno(t, q),
        )
        print(("OK: " if ok else "REFUS: ") + msg)
        return 0 if ok else 1

    app = ApprentiApp(shot_path=args.shot, shot_small=args.shot_small, tour_demo=args.tour_demo,
                      shot_tab=args.shot_tab, start_page=args.onglet or args.shot_tab)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
