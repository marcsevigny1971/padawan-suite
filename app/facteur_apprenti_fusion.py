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

import copy
import datetime as dt
import ctypes
import fnmatch
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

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
        elif t in ("deplacer", "copier") and a.get("par_date"):
            verbe = "range" if t == "deplacer" else "copie"
            out.append(f"{verbe} chaque fichier dans un sous-dossier année-mois (AAAA-MM)"
                       + (f" sous {a.get('dest')}" if a.get("dest") else ""))
        else:
            txt = labels.get(t, str(t))
            if a.get("dest"):
                txt += f" vers {a.get('dest')}"
            out.append(txt)
    return " puis ".join(out) if out else "(aucune action)"

def is_signed_command_rule(rule: Dict[str, Any]) -> bool:
    return any(isinstance(a, dict) and a.get("type") == "commande_signee" for a in (rule.get("actions") or []))


def _norm_exts(exts: Any) -> List[str]:
    if not exts:
        return []
    if isinstance(exts, str):
        raw = re.split(r"[,;\s]+", exts)
    else:
        raw = [str(x) for x in exts]
    out: List[str] = []
    for x in raw:
        e = x.strip().lower().lstrip(".")
        if e and e not in out:
            out.append(e)
    return out


def resolve_rule_folders(rule: Dict[str, Any], cfg: Dict[str, Any]) -> List[Tuple[str, str, bool]]:
    """Retourne [(chemin, folder_id, actif)] pour une règle de fichiers."""
    g_dossiers = [d for d in (cfg.get("dossiers") or []) if isinstance(d, dict) and d.get("chemin")]
    by_id = {str(d.get("id") or ""): d for d in g_dossiers if d.get("id")}
    rd = rule.get("dossiers") or []
    out: List[Tuple[str, str, bool]] = []
    if rd:
        for item in rd:
            s = str(item).strip()
            if not s:
                continue
            if s in by_id:
                d = by_id[s]
                out.append((str(d["chemin"]), s, bool(d.get("actif"))))
            else:
                # FOR-47 : l'assistant écrit le CHEMIN du dossier ; s'il correspond à un dossier
                # de Facteur, on reprend son vrai état (surveillé / en pause).
                gid, gactif = "", True
                sn = os.path.normcase(os.path.abspath(os.path.expanduser(s))).rstrip("\\/")
                for d in g_dossiers:
                    dn = os.path.normcase(os.path.abspath(os.path.expanduser(str(d["chemin"])))).rstrip("\\/")
                    if dn == sn:
                        gid, gactif = str(d.get("id") or ""), bool(d.get("actif"))
                        break
                out.append((s, gid, gactif))
    else:
        for d in g_dossiers:
            out.append((str(d["chemin"]), str(d.get("id") or ""), bool(d.get("actif"))))
    return out


def match_file_rule(rule: Dict[str, Any], path: str, st: Optional[os.stat_result] = None) -> Tuple[bool, List[str]]:
    """Teste si un fichier correspond aux critères d'une règle (100 % lecture seule)."""
    why: List[str] = []
    ok = True
    name = os.path.basename(path)
    masks = [m.strip() for m in re.split(r"[;|]", rule.get("masque") or "*") if m.strip()] or ["*"]
    if any(fnmatch.fnmatch(name.lower(), m.lower()) for m in masks):
        why.append(f"✓ masque {';'.join(masks)}")
    else:
        why.append(f"✗ masque {';'.join(masks)}")
        ok = False
    exts = _norm_exts(rule.get("extensions"))
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    if exts:
        if ext in exts:
            why.append(f"✓ extension .{ext}")
        else:
            why.append(f"✗ extension .{ext} (attendu : {', '.join(exts)})")
            ok = False
    rx = str(rule.get("regex") or "")
    if rx:
        try:
            if re.search(rx, name, re.IGNORECASE):
                why.append(f"✓ regex {rx}")
            else:
                why.append(f"✗ regex {rx}")
                ok = False
        except re.error as ex:
            why.append(f"✗ regex invalide : {ex}")
            ok = False
    try:
        st = st or os.stat(path)
    except OSError:
        return False, why + ["✗ fichier introuvable"]
    size = st.st_size
    if rule.get("taille_min") and size < int(rule["taille_min"]):
        why.append(f"✗ taille {size} o < min {rule['taille_min']}")
        ok = False
    if rule.get("taille_max") and size > int(rule["taille_max"]):
        why.append(f"✗ taille {size} o > max {rule['taille_max']}")
        ok = False
    age = time.time() - st.st_mtime
    if rule.get("age_min") and age < int(rule["age_min"]):
        why.append(f"✗ âge {int(age)} s < min {rule['age_min']} s")
        ok = False
    if rule.get("age_max") and age > int(rule["age_max"]):
        why.append(f"✗ âge {int(age)} s > max {rule['age_max']} s")
        ok = False
    return ok, why


def preview_destination(rule: Dict[str, Any], path: str) -> str:
    """FOR-49 : destination prévue d'un fichier pour la 1re action copier/déplacer (lecture seule)."""
    for a in rule.get("actions") or []:
        if not isinstance(a, dict) or a.get("type") not in ("copier", "deplacer"):
            continue
        dest_dir = str(a.get("dest") or "")
        try:
            import facteur1 as _f1  # type: ignore
            if a.get("par_type"):
                dest_dir = os.path.join(dest_dir or os.path.dirname(path), _f1.type_folder(os.path.splitext(path)[1]))
        except Exception:
            pass
        if a.get("par_date"):
            try:
                mt = os.path.getmtime(path)
            except OSError:
                mt = time.time()
            dest_dir = os.path.join(dest_dir or os.path.dirname(path), dt.datetime.fromtimestamp(mt).strftime("%Y-%m"))
        if not dest_dir:
            return ""
        verbe = "serait déplacé vers" if a.get("type") == "deplacer" else "serait copié vers"
        return f"{verbe} {os.path.join(dest_dir, os.path.basename(path))}"
    return ""


def dry_run_rule(
    rule: Dict[str, Any],
    cfg: Dict[str, Any],
    routines: List[Dict[str, Any]],
    max_scan: int = 200,
    max_show: int = 25,
) -> Dict[str, Any]:
    """Simulation 100 % sans effet de bord (ne déplace, copie, supprime ni exécute rien)."""
    trig = rule.get("declencheur") if isinstance(rule.get("declencheur"), dict) else {}
    ttype = str(trig.get("type") or "fichier")
    trig_desc = describe_trigger(rule)
    act_desc = describe_actions(rule, routines)
    notes: List[str] = []
    if bool(cfg.get("pause_globale")):
        notes.append("⏸️ La veille automatique est actuellement EN PAUSE.")
    if not bool(rule.get("actif")):
        notes.append("❙❙ Cet automate est actuellement ÉTEINT.")
    if is_signed_command_rule(rule):
        notes.append("🔒 Règle signée : seule une commande .padawan avec signature HMAC valide et non expirée serait acceptée par facteur1.py.")

    if ttype != "fichier":
        prot = ttype == "wifi" and topic_is_protected(str(trig.get("sujet") or ""))
        if prot:
            notes.append("🔒 Attention : ce canal est dans la liste protégée (ex. buggy/#) et ne sera jamais utilisé.")
        return {
            "kind": ttype,
            "trigger_desc": trig_desc,
            "actions_desc": act_desc,
            "protected": prot,
            "folders": [],
            "scanned": 0,
            "match_count": 0,
            "matches": [],
            "truncated": False,
            "notes": notes,
        }

    folders = resolve_rule_folders(rule, cfg)
    if not folders:
        notes.append("Aucun dossier surveillé n'est configuré pour cette règle.")
        return {
            "kind": "fichier",
            "trigger_desc": trig_desc,
            "actions_desc": act_desc,
            "protected": False,
            "folders": [],
            "scanned": 0,
            "match_count": 0,
            "matches": [],
            "truncated": False,
            "notes": notes,
        }

    recursif = bool(rule.get("recursif"))
    scanned = 0
    match_count = 0
    matches: List[Tuple[str, str, int]] = []
    truncated = False
    folder_infos: List[str] = []

    for chemin, _fid, actif in folders:
        st_txt = "" if actif else " (actuellement non surveillé dans Facteur)"
        if not os.path.isdir(chemin):
            folder_infos.append(f"{chemin} (dossier introuvable)")
            continue
        folder_infos.append(f"{chemin}{st_txt}")
        if scanned >= max_scan:
            truncated = True
            continue
        try:
            if recursif:
                for root_d, _dirs, files in os.walk(chemin):
                    for fn in files:
                        if scanned >= max_scan:
                            truncated = True
                            break
                        fp = os.path.join(root_d, fn)
                        scanned += 1
                        try:
                            st = os.stat(fp)
                        except OSError:
                            continue
                        ok, _why = match_file_rule(rule, fp, st)
                        if ok:
                            match_count += 1
                            if len(matches) < max_show:
                                matches.append((fn, fp, st.st_size))
                    if scanned >= max_scan:
                        break
            else:
                with os.scandir(chemin) as it:
                    for entry in it:
                        if scanned >= max_scan:
                            truncated = True
                            break
                        try:
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            st = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        scanned += 1
                        ok, _why = match_file_rule(rule, entry.path, st)
                        if ok:
                            match_count += 1
                            if len(matches) < max_show:
                                matches.append((entry.name, entry.path, st.st_size))
        except OSError as ex:
            notes.append(f"Impossible de lire « {chemin} » : {ex}")

    return {
        "kind": "fichier",
        "trigger_desc": trig_desc,
        "actions_desc": act_desc,
        "protected": False,
        "folders": folder_infos,
        "scanned": scanned,
        "match_count": match_count,
        "matches": matches,
        "truncated": truncated,
        "notes": notes,
    }


def _new_rule_id(existing_ids: set, prefix: str = "") -> str:
    for _ in range(32):
        cand = prefix + uuid.uuid4().hex[:8]
        if cand not in existing_ids:
            return cand
    return prefix + uuid.uuid4().hex[:12]


def duplicate_rule_in_config(cfg: Dict[str, Any], rid: str) -> Tuple[Optional[Dict[str, Any]], str]:
    rules = cfg.setdefault("regles", [])
    idx = next((i for i, r in enumerate(rules) if isinstance(r, dict) and r.get("id") == rid), -1)
    if idx < 0:
        return None, "Règle introuvable."
    orig = rules[idx]
    if is_signed_command_rule(orig):
        return None, (
            "La règle des commandes à distance signées (.padawan) ne peut pas être dupliquée "
            "pour éviter toute confusion de sécurité."
        )
    dup = copy.deepcopy(orig)
    existing = {str(r.get("id") or "") for r in rules if isinstance(r, dict)}
    orig_id = str(orig.get("id") or "")
    prefix = "app2_" if orig_id.startswith("app2_") else ""
    dup["id"] = _new_rule_id(existing, prefix=prefix)
    dup["actif"] = False
    base_name = str(orig.get("nom") or orig_id).strip()
    dup["nom"] = f"{base_name} (copie)"
    rules.insert(idx + 1, dup)
    return dup, ""


def delete_rule_in_config(cfg: Dict[str, Any], rid: str) -> Tuple[Optional[Dict[str, Any]], str]:
    rules = cfg.get("regles")
    if not isinstance(rules, list):
        return None, "Aucune règle dans la configuration."
    idx = next((i for i, r in enumerate(rules) if isinstance(r, dict) and r.get("id") == rid), -1)
    if idx < 0:
        return None, "Règle introuvable."
    removed = rules.pop(idx)
    return removed, ""


def apply_rule_edits(base_rule: Dict[str, Any], updates: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    """Applique des modifications ciblées sur une deepcopy sans perdre les champs non édités."""
    r = copy.deepcopy(base_rule)
    signed = is_signed_command_rule(base_rule)

    if "nom" in updates:
        nom = str(updates["nom"] or "").strip()
        if not nom:
            return None, "Le nom de l'automate ne peut pas être vide."
        r["nom"] = nom
    if "note" in updates:
        r["note"] = str(updates["note"] or "").strip()
    if "actif" in updates:
        r["actif"] = bool(updates["actif"])
    if "dossiers" in updates and isinstance(updates["dossiers"], list):
        r["dossiers"] = [str(x).strip() for x in updates["dossiers"] if str(x).strip()]

    if signed:
        # Garde de sécurité : masque et action commande_signee verrouillés
        r["masque"] = "*.padawan"
        r["extensions"] = []
        r["regex"] = ""
        if not is_signed_command_rule(r):
            r["actions"] = copy.deepcopy(base_rule.get("actions") or [{"type": "commande_signee"}])
    else:
        if "masque" in updates:
            r["masque"] = str(updates["masque"] or "").strip() or "*"
        if "extensions" in updates:
            r["extensions"] = _norm_exts(updates["extensions"])
        if "regex" in updates:
            rx = str(updates["regex"] or "").strip()
            if rx:
                try:
                    re.compile(rx)
                except re.error as ex:
                    return None, f"Filtre regex invalide : {ex}"
            r["regex"] = rx
        if "declencheur" in updates and isinstance(updates["declencheur"], dict):
            nd = copy.deepcopy(updates["declencheur"])
            ttype = nd.get("type")
            if ttype == "heure":
                if nd.get("mode") == "intervalle":
                    try:
                        mins = int(nd.get("minutes") or 0)
                        if mins < 1:
                            raise ValueError()
                        nd["minutes"] = mins
                    except Exception:
                        return None, "L'intervalle en minutes doit être un nombre entier ≥ 1."
                else:
                    h = str(nd.get("heure") or "").strip()
                    if not re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", h):
                        return None, "Écris l'heure comme ceci : 08:00 ou 17:30."
                    nd["heure"] = h
            elif ttype == "wifi":
                s = str(nd.get("sujet") or "").strip()
                if not s:
                    return None, "Écris le signal de la carte Wi-Fi (canal MQTT)."
                if topic_is_protected(s):
                    return None, "🔒 Ce canal est protégé (ex. buggy/#) et ne peut pas servir de déclencheur."
                nd["sujet"] = s
            r["declencheur"] = nd
        if "actions" in updates and isinstance(updates["actions"], list):
            r["actions"] = copy.deepcopy(updates["actions"])

    return r, ""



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
                                    lab.configure(text="  —  Routines, IA & Automates", font=self.A.FONT_SM)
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
        if self.current == "automates":
            self._refresh_automates_banner()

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
        self.btn(row, "✨ Exemples prêts", self.open_exemples, style="normal", big=True,
                 tip="Galerie de 10 exemples concrets et fonctionnels (Jardin intelligent, surchauffe, PDF, vidéos, tri), "
                     "ajoutés ÉTEINTS en 1 clic et testables tout de suite.").pack(side="right", padx=(8, 0))
        self.btn(row, "🔌 Mes cartes", self.open_arduino_studio, style="normal", big=True,
                 tip="Ouvre l'atelier Arduino / ESP : moniteur série COM en direct, simulateur sans carte et croquis prêts à copier.").pack(side="right", padx=(8, 0))
        self.btn(row, "🔄 Rafraîchir", self.refresh_automates, style="ghost").pack(side="right", padx=8)
        self.btn(row, "🧭 Guide 3 clics", self.open_guide_3clics, style="ghost",
                 tip="Mini-guide chaleureux : ton premier automate en 3 étapes simples, avec l'état actuel.").pack(side="right", padx=(0, 4))
        tk.Label(hdr, text="Un automate, c'est « QUAND ceci arrive → fais cela ». Chaque automate a son interrupteur. "
                          "Tes anciennes règles de Facteur et les déclencheurs de L'Apprenti sont tous ici.",
                 bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=1100, justify="left").pack(anchor="w", pady=(4, 0))
        self.banner_auto = tk.Frame(p, bg="#3d2a08", highlightthickness=1, highlightbackground="#6e5516",
                                    padx=12, pady=8)
        self.lbl_banner_auto = tk.Label(self.banner_auto, text="", bg="#3d2a08", fg=C["ACC2"], font=A.FONT_BOLD,
                                        wraplength=880, justify="left", anchor="w")
        self.lbl_banner_auto.pack(side="left", fill="x", expand=True)
        self.btn_banner_pause = self.btn(
            self.banner_auto, "▶️ Activer", self._toggle_pause_from_automates, style="ok",
            tip="Active ou met en pause la veille automatique sans quitter cette page.",
        )
        self.btn_banner_pause.pack(side="right", padx=(12, 0))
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

    def _toggle_pause_from_automates(self) -> None:
        self.toggle_pause()
        self.refresh_automates()

    def _refresh_automates_banner(self) -> None:
        C = self.C
        cfg = read_config()
        paused = bool(cfg.get("pause_globale"))
        running = engine_running()
        msgs = []
        if paused:
            msgs.append("⏸️ La veille automatique est EN PAUSE : aucun automate ne se lance tout seul, même ceux qui sont allumés.")
        if not running:
            msgs.append("⚪ Le moteur d'arrière-plan est arrêté : les automates attendent qu'il soit démarré (page Accueil).")
        if msgs:
            bg, bd, fg = "#3d2a08", "#6e5516", C["ACC2"]
            txt = "\n".join(msgs)
        else:
            bg, bd, fg = "#122b1e", "#256643", C["OK"]
            txt = "▶️ La veille automatique est ACTIVE : les automates allumés surveillent en silence."
        self.banner_auto.configure(bg=bg, highlightbackground=bd)
        self.lbl_banner_auto.configure(text=txt, bg=bg, fg=fg)
        if paused:
            self.btn_banner_pause.configure(
                text="▶️ Activer", bg=C["OK"], fg="#0b1020",
                activebackground="#65e39e", activeforeground="#0b1020",
            )
        else:
            self.btn_banner_pause.configure(
                text="⏸️ Mettre en pause", bg=C["BTN"], fg=C["TEXT"],
                activebackground=C["BTN_H"], activeforeground=C["TEXT"],
            )
        if not self.banner_auto.winfo_ismapped():
            self.banner_auto.pack(fill="x", pady=(0, 8), before=self.auto_wrap)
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
            rid = str(r.get("id", ""))
            act_fr = tk.Frame(c, bg=C["CARD"])
            act_fr.pack(side="right", padx=(12, 0))
            b_edit = self.btn(
                act_fr, "✏️ Modifier", lambda _rid=rid: self.edit_rule(_rid), style="normal",
                tip="Modifier le nom, le déclencheur, les dossiers, l'action ou la note de cet automate.",
            )
            b_edit.pack(side="left", padx=(0, 6))
            b_more = self.btn(
                act_fr, "⋯ Plus", lambda: None, style="ghost",
                tip="Autres actions : Dupliquer, Tester à blanc (sans rien modifier) ou Supprimer.",
            )
            b_more.configure(command=lambda _rid=rid, _btn=b_more: self._open_rule_menu(_rid, _btn))
            b_more.pack(side="left")
            col = tk.Frame(c, bg=C["CARD"])
            col.pack(side="left", fill="x", expand=True)
            src = "🤖 créé par L'Apprenti" if rid.startswith(("apprenti_", "app2_")) else "⚡ règle de Facteur"
            lock_badge = "  🔒" if is_signed_command_rule(r) else ""
            tk.Label(col, text=f"{r.get('nom') or rid}{lock_badge}    ({src})", bg=C["CARD"], fg=C["TEXT"],
                     font=("Segoe UI", 12, "bold"), anchor="w").pack(anchor="w")
            tk.Label(col, text=f"QUAND : {describe_trigger(r)}      →      FAIT : {describe_actions(r, routines)}",
                     bg=C["CARD"], fg=C["DIM"], font=A.FONT_BODY, anchor="w", wraplength=740,
                     justify="left").pack(anchor="w")
            if r.get("note"):
                tk.Label(col, text=str(r.get("note")), bg=C["CARD"], fg="#7f90b3", font=A.FONT_SM,
                         anchor="w", wraplength=740, justify="left").pack(anchor="w")
            if rule_folder_paused(r, cfg):
                paused_names = ", ".join(c for c, _f, a_ in resolve_rule_folders(r, cfg) if not a_)
                bd = tk.Label(col, text=f"⚠ Dossier en pause : {paused_names} n'est pas surveillé — "
                                        "cet automate ne recevra rien tant que ce dossier est en pause.",
                              bg="#3d2a08", fg=C["ACC2"], font=A.FONT_SM, anchor="w", padx=6, pady=1,
                              wraplength=740, justify="left")
                prow = tk.Frame(col, bg=C["CARD"])
                prow.pack(anchor="w", fill="x", pady=(3, 0))
                # (le libellé est créé dans « col » : on le re-parente dans la rangée pour qu'il reste visible)
                bd.pack_forget()
                bd = tk.Label(prow, text=bd.cget("text"), bg="#3d2a08", fg=C["ACC2"], font=A.FONT_SM,
                              anchor="w", padx=6, pady=1, wraplength=740, justify="left")
                bd.configure(wraplength=900)
                bd.pack(side="top", anchor="w")
                A.Tooltip(bd, "Le dossier surveillé est en pause dans Facteur. Clique « ▶ Activer ce dossier » "
                              "quand tu es prêt (rien ne change sans ta confirmation).")
                b_act = self.btn(prow, "▶ Activer ce dossier", lambda _rid=rid: self.activate_rule_folder(_rid),
                                 style="ok",
                                 tip="Active la surveillance du dossier de cet automate (avec confirmation). "
                                     "La veille automatique reste dans son état actuel.")
                b_act.pack(side="top", anchor="w", pady=(4, 0))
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
                 + (f"   •   📁 Dossiers surveillés : {dtxt}" if dtxt else "")
                 + ("   •   ⚠ un dossier Téléchargements configuré est introuvable — ouvre ✏️ Modifier pour le corriger"
                    if downloads_mismatches(cfg) else ""))

    def activate_rule_folder(self, rid: str) -> bool:
        """FOR-49 : active (après confirmation) le(s) dossier(s) en pause dont dépend cet automate.
        Ne touche jamais à pause_globale. Retourne True si quelque chose a été activé."""
        cfg = read_config()
        rule = next((r for r in (cfg.get("regles") or []) if isinstance(r, dict) and r.get("id") == rid), None)
        if rule is None:
            return False
        targets = paused_folder_targets(rule, cfg)
        if not targets:
            messagebox.showinfo("Activer ce dossier", "Le dossier de cet automate est déjà surveillé.", parent=self.app)
            self.refresh_automates()
            return False
        noms = "\n".join(str(d.get("chemin")) for d in targets)
        extra = ""
        if cfg.get("pause_globale"):
            extra = ("\n\nNote : la veille automatique est encore EN PAUSE et le restera. Le dossier sera prêt, "
                     "mais les automates attendront que tu rendes la veille ACTIVE (bouton ▶️ Activer du bandeau).")
        if not messagebox.askyesno("Activer ce dossier",
                                   f"Activer la surveillance de :\n{noms} ?{extra}\n\n"
                                   "Les automates gardent leur interrupteur actuel (rien n'est allumé ici).",
                                   parent=self.app):
            return False
        for d in targets:
            d["actif"] = True
        try:
            write_config(cfg)
            self.M.log_event("INFO", "Surveillance de dossier activée depuis la carte d'automate : "
                             + ", ".join(str(d.get("chemin")) for d in targets))
        except Exception as ex:
            messagebox.showinfo("Activer ce dossier", f"Impossible d'enregistrer : {ex}", parent=self.app)
            return False
        self.refresh_automates()
        return True

    def open_guide_3clics(self) -> "Guide3ClicsDialog":
        return Guide3ClicsDialog(self)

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

    def new_automate(self, prefill: Optional[Dict[str, Any]] = None) -> None:
        AutomateWizard(self, prefill=prefill)

    def open_arduino_studio(self, initial_tab: str = "monitor") -> None:
        ArduinoStudioDialog(self, initial_tab=initial_tab)

    def open_exemples(self) -> "ExemplesDialog":
        return ExemplesDialog(self)

    def edit_rule(self, rid: str) -> None:
        AutomateEditor(self, rid)

    def _open_rule_menu(self, rid: str, btn: tk.Widget) -> None:
        C = self.C
        m = tk.Menu(
            self.app, tearoff=0,
            bg=C["PANEL"], fg=C["TEXT"],
            activebackground=C["SEL"], activeforeground=C["ACC"],
            bd=1, relief="solid", font=self.A.FONT_BODY,
        )
        m.add_command(label="📋 Dupliquer (éteint)", command=lambda: self.duplicate_rule(rid))
        m.add_command(label="🧪 Tester à blanc (sans rien toucher)", command=lambda: self.test_rule_dry_run(rid))
        m.add_separator()
        m.add_command(label="🗑️ Supprimer", command=lambda: self.delete_rule(rid))
        try:
            x = btn.winfo_rootx()
            y = btn.winfo_rooty() + btn.winfo_height() + 2
            m.tk_popup(x, y)
        finally:
            try:
                m.grab_release()
            except Exception:
                pass

    def duplicate_rule(self, rid: str) -> None:
        cfg = read_config()
        dup, err = duplicate_rule_in_config(cfg, rid)
        if err or dup is None:
            messagebox.showinfo("Dupliquer un automate", err or "Action impossible.", parent=self.app)
            return
        try:
            write_config(cfg)
            self.M.log_event("INFO", f"Automate dupliqué (éteint) : {dup.get('nom')} [{dup.get('id')}]")
        except Exception as ex:
            messagebox.showinfo("Dupliquer un automate", f"Impossible d'enregistrer : {ex}", parent=self.app)
            return
        self.refresh_automates()
        try:
            self.refresh_home()
        except Exception:
            pass

    def test_rule_dry_run(self, rid: str) -> None:
        AutomateDryRunDialog(self, rid)

    def delete_rule(self, rid: str) -> None:
        cfg = read_config()
        rule = next((r for r in (cfg.get("regles") or []) if isinstance(r, dict) and r.get("id") == rid), None)
        if rule is None:
            return
        nom = str(rule.get("nom") or rid)
        if is_signed_command_rule(rule):
            msg = (
                f"⚠️ Supprimer la règle protégée « {nom} » ?\n\n"
                "Cette règle gère les commandes à distance signées (.padawan). "
                "Si tu préfères simplement ne pas l'utiliser, laisse-la ÉTEINTE.\n\n"
                "Veux-tu vraiment la supprimer ?"
            )
        else:
            msg = f"Supprimer définitivement l'automate « {nom} » ?\n\nCette action ne touche à aucun de tes fichiers."
        if not messagebox.askyesno("Supprimer cet automate", msg, parent=self.app):
            return
        removed, err = delete_rule_in_config(cfg, rid)
        if err or removed is None:
            messagebox.showinfo("Supprimer un automate", err or "Règle introuvable.", parent=self.app)
            return
        try:
            write_config(cfg)
            self.M.log_event("INFO", f"Automate supprimé depuis L'Apprenti 2.0 : {nom} [{rid}]")
        except Exception as ex:
            messagebox.showinfo("Supprimer un automate", f"Impossible d'enregistrer : {ex}", parent=self.app)
            return
        self.refresh_automates()
        try:
            self.refresh_home()
        except Exception:
            pass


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


# ================================================================ ✨ Exemples prêts (FOR-47)
def _base_example_rule() -> Dict[str, Any]:
    return {
        "id": "", "nom": "", "actif": False, "dossiers": [], "recursif": False, "masque": "*",
        "extensions": [], "regex": "", "taille_min": 0, "taille_max": 0, "age_min": 0, "age_max": 0,
        "intervalle": 30, "evenementiel": True,
        "horaire": {"actif": False, "debut": "08:00", "fin": "22:00", "jours": [0, 1, 2, 3, 4, 5, 6]},
        "max_par_passe": 0, "actions": [], "confirmer": False, "note": "",
    }


def _downloads_dir() -> str:
    """FOR-48 : vrai dossier Téléchargements de Windows (langue, dossier déplacé, OneDrive)."""
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import facteur1 as _f1  # type: ignore
        v = _f1.detect_downloads_dir()
        if v:
            return v
    except Exception:
        pass
    return _known_folder_local("downloads")


def _documents_dir() -> str:
    """FOR-48 : vrai dossier Documents de Windows (souvent OneDrive\\Documents)."""
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import facteur1 as _f1  # type: ignore
        v = _f1.detect_documents_dir()
        if v:
            return v
    except Exception:
        pass
    return _known_folder_local("documents")


def _known_folder_local(kind: str) -> str:
    """Repli sûr si facteur1.py ne peut pas être importé : API Windows, registre, puis noms usuels."""
    home = os.path.expanduser("~")
    if kind == "downloads":
        guid = (0x374DE290, 0x123F, 0x4565, (0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        reg_names = ("{374DE290-123F-4565-9164-39C4925E467B}",)
        names = ("Téléchargements", "Telechargements", "Downloads")
    else:
        guid = (0xFDD39AD0, 0x238F, 0x46AF, (0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        reg_names = ("Personal", "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")
        names = ("Documents", "Mes documents")
    if IS_WIN:
        try:
            class GUID(ctypes.Structure):
                _fields_ = [("D1", ctypes.c_uint32), ("D2", ctypes.c_uint16),
                            ("D3", ctypes.c_uint16), ("D4", ctypes.c_ubyte * 8)]
            fid = GUID(guid[0], guid[1], guid[2], (ctypes.c_ubyte * 8)(*guid[3]))
            p = ctypes.c_wchar_p()
            fn = ctypes.windll.shell32.SHGetKnownFolderPath
            fn.argtypes = [ctypes.POINTER(GUID), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
            fn.restype = ctypes.c_long
            if fn(ctypes.byref(fid), 0, None, ctypes.byref(p)) == 0 and p.value:
                val = os.path.expandvars(p.value)
                ctypes.windll.ole32.CoTaskMemFree(p)
                if val:
                    return val
        except Exception:
            pass
        try:
            import winreg  # type: ignore
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                for rn in reg_names:
                    try:
                        val, _t = winreg.QueryValueEx(k, rn)
                    except OSError:
                        continue
                    val = os.path.expandvars(str(val or "")).strip()
                    if val and "%" not in val:
                        return val
        except Exception:
            pass
    cands = [os.path.join(home, n) for n in names]
    for c in cands:
        if os.path.isdir(c):
            return c
    return cands[-1]


def _pdf_dir() -> str:
    return os.path.join(_documents_dir(), "PDF")


_DL_BASENAMES = {"downloads", "téléchargements", "telechargements", "téléchargement", "telechargement"}


def downloads_path_mismatch(path: str) -> Optional[str]:
    """FOR-48 : si « path » ressemble à un dossier Téléchargements mais n'existe pas sur le disque
    alors que le vrai dossier Windows existe, retourne le vrai chemin. Sinon None.
    Ne modifie jamais rien."""
    p = str(path or "").strip()
    if not p:
        return None
    expanded = os.path.abspath(os.path.expandvars(os.path.expanduser(p)))
    base = os.path.basename(expanded.rstrip("\\/")).lower()
    if base not in _DL_BASENAMES:
        return None
    if os.path.isdir(expanded):
        return None
    real = _downloads_dir()
    if not real or not os.path.isdir(real):
        return None
    if os.path.normcase(os.path.abspath(real)).rstrip("\\/") == os.path.normcase(expanded).rstrip("\\/"):
        return None
    return real


def downloads_mismatches(cfg: Dict[str, Any], extra_paths: Optional[List[str]] = None) -> List[Tuple[str, str]]:
    """Liste [(chemin configuré introuvable, vrai dossier Téléchargements)] pour la config (lecture seule)."""
    paths: List[str] = [str(d.get("chemin")) for d in (cfg.get("dossiers") or [])
                        if isinstance(d, dict) and d.get("chemin")]
    for r in cfg.get("regles") or []:
        if isinstance(r, dict):
            for x in r.get("dossiers") or []:
                paths.append(str(x))
    paths.extend(str(x) for x in (extra_paths or []))
    out: List[Tuple[str, str]] = []
    seen = set()
    for p in paths:
        key = os.path.normcase(p)
        if key in seen:
            continue
        seen.add(key)
        real = downloads_path_mismatch(p)
        if real:
            out.append((p, real))
    return out


def fix_downloads_mismatches_in_config(cfg: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Remplace EN MÉMOIRE les chemins Téléchargements introuvables par le vrai dossier Windows.
    L'appelant décide d'enregistrer (jamais automatique)."""
    fixed: List[Tuple[str, str]] = []
    for d in cfg.get("dossiers") or []:
        if isinstance(d, dict) and d.get("chemin"):
            real = downloads_path_mismatch(str(d["chemin"]))
            if real:
                fixed.append((str(d["chemin"]), real))
                d["chemin"] = real
    for r in cfg.get("regles") or []:
        if isinstance(r, dict) and isinstance(r.get("dossiers"), list):
            new = []
            for x in r["dossiers"]:
                real = downloads_path_mismatch(str(x))
                if real:
                    fixed.append((str(x), real))
                    new.append(real)
                else:
                    new.append(x)
            r["dossiers"] = new
    return fixed


def example_catalog() -> List[Dict[str, Any]]:
    """Les 10 exemples prêts à installer. Chaque règle est créée ÉTEINTE (actif: False)."""
    dl = _downloads_dir()
    docs = _documents_dir()
    photos_dir = os.path.join(docs, "Projets et photos")
    trier_dir = os.path.join(dl, "À trier (30+ jours)")
    jardin_actions = [
        {"type": "journal", "texte": "🌱 Jardin : sol sec ({chose} = {valeur} %) — pense à arroser."},
        {"type": "notifier", "message": "🌱 Sol sec : humidité du sol {valeur} % (moins de 35 %). Pense à arroser !"},
    ]
    return [
        {
            "id": "jardin",
            "titre": "🌱 Jardin intelligent",
            "vedette": True,
            "fait": "Surveille l'humidité du sol envoyée par un capteur capacitif branché sur une carte Arduino / ESP "
                    "(USB ou Wi-Fi). Quand humidite_sol est plus petit que 35, il écrit une alerte dans le journal "
                    "et affiche un avis « Sol sec, pense à arroser ». Le croquis peut aussi commander une petite "
                    "pompe 5 V par relais, avec arrêt automatique après 10 secondes (anti-inondation).",
            "tester": "Clique « 🧪 Simuler sol sec (humidite_sol=22) » : le Simulateur s'ouvre et vérifie tout de suite "
                      "que la règle du jardin correspond. Avec « 💧 Sol humide (humidite_sol=68) », elle ne correspond pas. "
                      "Rien n'est déclenché pour de vrai.",
            "materiel": "Facultatif pour essayer (le Simulateur suffit). Pour de vrai : Arduino / ESP, capteur "
                        "d'humidité du sol capacitif (A0), câble USB. Pompe 5 V + module relais (D7) en option.",
            "regles": [
                dict(_base_example_rule(), nom="🌱 Jardin intelligent — sol sec (USB)",
                     declencheur={"type": "usb", "port": "", "vitesse": 9600, "chose": "humidite_sol", "filtre": "<35"},
                     intervalle=60, actions=copy.deepcopy(jardin_actions),
                     note="Exemple prêt : alerte quand humidite_sol < 35 (carte USB). Créé éteint."),
                dict(_base_example_rule(), nom="🌱 Jardin intelligent — sol sec (Wi-Fi)",
                     declencheur={"type": "wifi", "sujet": "padawan/+/humidite_sol", "filtre": "<35"},
                     intervalle=60, actions=copy.deepcopy(jardin_actions),
                     note="Exemple prêt : alerte quand humidite_sol < 35 (carte Wi-Fi MQTT, canal padawan/<carte>/humidite_sol). Créé éteint."),
            ],
        },
        {
            "id": "surchauffe",
            "titre": "🌡️ Alerte surchauffe atelier / serre",
            "fait": "Quand une carte Arduino / ESP envoie temperature (USB ou Wi-Fi) avec une valeur de 32 ou plus, "
                    "il écrit une alerte dans le journal et affiche un avis.",
            "tester": "Clique « 🧪 Simuler temperature=35 » : le Simulateur montre que l'alerte correspond. "
                      "Essaie ensuite temperature=21 : elle ne correspond plus.",
            "materiel": "Facultatif pour essayer. Pour de vrai : une sonde de température (ex. TMP36 sur A0) sur Arduino / ESP. "
                        "Le croquis « 🌡️ Capteur de température » est dans 🔌 Mes cartes.",
            "regles": [
                dict(_base_example_rule(), nom="🌡️ Alerte surchauffe — temperature ≥ 32 (USB)",
                     declencheur={"type": "usb", "port": "", "vitesse": 9600, "chose": "temperature", "filtre": ">=32"},
                     intervalle=60,
                     actions=[{"type": "journal", "texte": "🌡️ Surchauffe : {chose} = {valeur} (32 ou plus)"},
                              {"type": "notifier", "message": "🌡️ Attention : température {valeur} °C (32 ou plus) !"}],
                     note="Exemple prêt : alerte quand temperature >= 32 (USB). Créé éteint."),
                dict(_base_example_rule(), nom="🌡️ Alerte surchauffe — temperature ≥ 32 (Wi-Fi)",
                     declencheur={"type": "wifi", "sujet": "padawan/+/temperature", "filtre": ">=32"},
                     intervalle=60,
                     actions=[{"type": "journal", "texte": "🌡️ Surchauffe : {chose} = {valeur} (32 ou plus)"},
                              {"type": "notifier", "message": "🌡️ Attention : température {valeur} °C (32 ou plus) !"}],
                     note="Exemple prêt : alerte quand temperature >= 32 (Wi-Fi MQTT). Créé éteint."),
            ],
        },
        {
            "id": "pdf",
            "titre": "📄 Classeur automatique de PDF",
            "fait": f"Quand un fichier PDF arrive dans {dl}, il en garde une copie dans {_pdf_dir()} "
                    "(ce dossier est créé automatiquement au besoin).",
            "tester": "Clique « 🧪 Tester à blanc » : tu vois quels PDF seraient copiés, sans rien copier.",
            "materiel": "Aucun matériel : seulement ton dossier Téléchargements.",
            "regles": [
                dict(_base_example_rule(), nom="📄 Classeur automatique de PDF", dossiers=[dl],
                     extensions=["pdf"], intervalle=60,
                     actions=[{"type": "copier", "dest": _pdf_dir()}],
                     note="Exemple prêt : copie les PDF téléchargés vers Documents\\PDF. Créé éteint."),
            ],
        },
        {
            "id": "videos",
            "titre": "🎬 Envoi auto des vidéos vers l'Archiveur",
            "fait": f"Quand une vidéo (.mp4, .mkv, .webm, .mov) arrive dans {dl}, elle est importée dans "
                    "l'Archiveur (une nouvelle fiche est créée avec la vidéo).",
            "tester": "Clique « 🧪 Tester à blanc » : tu vois quelles vidéos seraient envoyées, sans rien importer.",
            "materiel": "L'Archiveur de la suite Padawan (archiveur5.py), déjà installé.",
            "regles": [
                dict(_base_example_rule(), nom="🎬 Envoi auto des vidéos vers l'Archiveur", dossiers=[dl],
                     extensions=["mp4", "mkv", "webm", "mov"], intervalle=120,
                     actions=[{"type": "archiveur"}],
                     note="Exemple prêt : importe les vidéos téléchargées dans l'Archiveur. Créé éteint."),
            ],
        },
        {
            "id": "tri",
            "titre": "🧹 Tri des Téléchargements par type",
            "fait": f"Range chaque fichier de {dl} dans un sous-dossier selon son type : Images, Documents, "
                    "Vidéos, Archives, Audio, Programmes, Web ou Autres.",
            "tester": "Clique « 🧪 Tester à blanc » : tu vois les fichiers qui seraient rangés, sans rien déplacer.",
            "materiel": "Aucun matériel.",
            "regles": [
                dict(_base_example_rule(), nom="🧹 Tri des Téléchargements par type", dossiers=[dl],
                     masque="*", intervalle=300,
                     actions=[{"type": "deplacer", "dest": "", "par_type": True}],
                      note="Exemple prêt : range les téléchargements par type. Créé éteint."),
            ],
        },
        {
            "id": "porte",
            "titre": "🚪 Alerte porte / congélateur ouvert",
            "fait": "Quand un contact magnétique (reed switch) branché sur une carte Arduino / ESP signale "
                    "porte=ouverte (USB) ou publie « ouverte » sur le canal padawan/<carte>/porte (Wi-Fi), "
                    "il écrit une alerte dans le journal et affiche un avis. Pratique pour la porte de l'atelier, "
                    "du cabanon ou du congélateur. Le croquis rappelle la porte toutes les 30 s si elle reste "
                    "ouverte plus de 60 s.",
            "tester": "Clique « 🧪 Simuler porte=ouverte » : le Simulateur montre que l'alerte correspond. "
                      "Essaie ensuite porte=fermee : elle ne correspond plus. Rien n'est déclenché pour de vrai.",
            "materiel": "Facultatif pour essayer (le Simulateur suffit). Pour de vrai : Arduino / ESP, contact "
                        "magnétique de porte (reed switch) sur D2, câble USB. Aucune résistance externe : "
                        "la résistance interne INPUT_PULLUP est utilisée.",
            "sketch": "porte_usb",
            "regles": [
                dict(_base_example_rule(), nom="🚪 Alerte porte ouverte (USB)",
                     declencheur={"type": "usb", "port": "", "vitesse": 9600, "chose": "porte", "filtre": "=ouverte"},
                     intervalle=10,
                     actions=[{"type": "journal", "texte": "🚪 Porte ouverte : {chose} = {valeur} ({carte})"},
                              {"type": "notifier", "message": "🚪 Attention : la porte est ouverte ! Pense à la refermer."}],
                     note="Exemple prêt : alerte quand porte=ouverte (carte USB). Créé éteint."),
                dict(_base_example_rule(), nom="🚪 Alerte porte ouverte (Wi-Fi)",
                     declencheur={"type": "wifi", "sujet": "padawan/+/porte", "filtre": "=ouverte"},
                     intervalle=10,
                     actions=[{"type": "journal", "texte": "🚪 Porte ouverte : {chose} = {valeur} ({carte})"},
                              {"type": "notifier", "message": "🚪 Attention : la porte est ouverte ! Pense à la refermer."}],
                     note="Exemple prêt : alerte quand le canal padawan/<carte>/porte vaut ouverte (Wi-Fi MQTT). Créé éteint."),
            ],
        },
        {
            "id": "lumiere",
            "titre": "💡 Lumière / relais au mouvement ou à la noirceur",
            "fait": "Quand une carte Arduino / ESP signale un mouvement (mouvement=1) ou une faible lumière "
                    "(lumiere plus petit que 30), il écrit l'événement dans le journal, affiche un avis et "
                    "renvoie « lampe=on » à la carte USB pour allumer un relais 5 V ou une LED (D7). "
                    "Le croquis éteint la lampe tout seul après 30 s.",
            "tester": "Clique « 🧪 Simuler mouvement=1 » ou « 🌑 Simuler lumiere=18 » : le Simulateur montre "
                      "que la règle correspond. Essaie lumiere=75 : elle ne correspond plus.",
            "materiel": "Facultatif pour essayer. Pour de vrai : Arduino / ESP, capteur de mouvement PIR (D2), "
                        "photo-résistance LDR (A0) avec une résistance de 10 kΩ, module relais 5 V ou LED (D7).",
            "sketch": "mouvement_usb",
            "regles": [
                dict(_base_example_rule(), nom="💡 Lumière au mouvement (USB)",
                     declencheur={"type": "usb", "port": "", "vitesse": 9600, "chose": "mouvement", "filtre": "=1"},
                     intervalle=5,
                     actions=[{"type": "journal", "texte": "💡 Mouvement détecté ({carte})"},
                              {"type": "notifier", "message": "💡 Mouvement détecté : la lumière s'allume."},
                              {"type": "usb_envoyer", "port": "", "chose": "lampe", "valeur": "on"}],
                     note="Exemple prêt : mouvement=1 → journal + avis + lampe=on vers la carte USB. Créé éteint."),
                dict(_base_example_rule(), nom="🌑 Lumière à la noirceur — lumiere < 30 (USB)",
                     declencheur={"type": "usb", "port": "", "vitesse": 9600, "chose": "lumiere", "filtre": "<30"},
                     intervalle=30,
                     actions=[{"type": "journal", "texte": "🌑 Noirceur : {chose} = {valeur} % ({carte})"},
                              {"type": "notifier", "message": "🌑 Il fait noir (lumière {valeur} %) : la lampe s'allume."},
                              {"type": "usb_envoyer", "port": "", "chose": "lampe", "valeur": "on"}],
                     note="Exemple prêt : lumiere < 30 → journal + avis + lampe=on vers la carte USB. Créé éteint."),
            ],
        },
        {
            "id": "bouton",
            "titre": "🔔 Gros bouton physique de raccourci bureau",
            "fait": "Un vrai gros bouton branché sur une carte Arduino (USB) envoie bouton=1 quand tu appuies. "
                    "L'automate écrit alors « Bouton du bureau appuyé » dans le journal et affiche un avis clair. "
                    "Pour aller plus loin, ouvre ✏️ Modifier : tu peux ajouter l'action « lancer une routine "
                    "approuvée de L'Apprenti » (par exemple une annonce vocale ou une sauvegarde), toujours "
                    "avec le compte à rebours annulable.",
            "tester": "Clique « 🧪 Simuler bouton=1 » : le Simulateur montre que l'automate correspond. "
                      "bouton=0 (relâché) ne correspond pas.",
            "materiel": "Facultatif pour essayer. Pour de vrai : Arduino, gros bouton poussoir entre D2 et GND "
                        "(INPUT_PULLUP intégré), câble USB. Le croquis « 🔘 Bouton » est dans 🔌 Mes cartes.",
            "sketch": "bouton_usb",
            "regles": [
                dict(_base_example_rule(), nom="🔔 Gros bouton du bureau (USB)",
                     declencheur={"type": "usb", "port": "", "vitesse": 9600, "chose": "bouton", "filtre": "=1"},
                     intervalle=2,
                     actions=[{"type": "journal", "texte": "🔔 Bouton du bureau appuyé ({carte})"},
                              {"type": "notifier", "message": "🔔 Bouton du bureau appuyé ! (Tu peux lui associer une routine "
                                                              "de L'Apprenti dans ✏️ Modifier.)"}],
                     note="Exemple prêt : bouton=1 → journal + avis. Associe une routine approuvée si tu veux une action de plus. Créé éteint."),
            ],
        },
        {
            "id": "photos",
            "titre": "🗂️ Classement photos / croquis par année-mois",
            "fait": f"Range les photos (.jpg, .jpeg, .png, .webp) et les croquis Arduino (.ino) de {dl} "
                    f"dans {photos_dir}\\AAAA-MM\\ selon la date de modification de chaque fichier "
                    "(ex. 2026-10, 2026-12). Les sous-dossiers sont créés au besoin et un doublon devient « nom (2) ».",
            "tester": "Clique « 🧪 Tester à blanc » : tu vois quels fichiers seraient rangés et dans quel sous-dossier "
                      "année-mois, sans rien déplacer.",
            "materiel": "Aucun matériel.",
            "regles": [
                dict(_base_example_rule(), nom="🗂️ Classement photos / croquis par année-mois", dossiers=[dl],
                     extensions=["jpg", "jpeg", "png", "webp", "ino"], intervalle=120,
                     actions=[{"type": "deplacer", "dest": photos_dir, "par_type": False, "par_date": True}],
                     note="Exemple prêt : range photos et croquis .ino par année-mois (AAAA-MM). Créé éteint."),
            ],
        },
        {
            "id": "menage",
            "titre": "📦 Ménage doux des Téléchargements (30+ jours)",
            "fait": f"Repère les vieux installateurs et archives (.exe, .msi, .zip, .7z) de {dl} qui n'ont pas "
                    f"été modifiés depuis plus de 30 jours et les DÉPLACE (jamais supprimés !) dans {trier_dir}. "
                    "Tu décides ensuite toi-même quoi garder. Les fichiers récents restent en place. "
                    "Même les fichiers déjà présents avant l'allumage sont revérifiés régulièrement.",
            "tester": "Clique « 🧪 Tester à blanc » : tu vois quels vieux fichiers seraient mis de côté, sans rien déplacer.",
            "materiel": "Aucun matériel. Rien n'est jamais supprimé : tout reste récupérable dans le dossier « À trier ».",
            "regles": [
                dict(_base_example_rule(), nom="📦 Ménage doux des Téléchargements (30+ jours)", dossiers=[dl],
                     extensions=["exe", "msi", "zip", "7z"], age_min=30 * 86400, intervalle=3600, recursif=False,
                     actions=[{"type": "deplacer", "dest": trier_dir, "par_type": False}],
                     note="Exemple prêt : déplace (ne supprime jamais) les .exe/.msi/.zip/.7z de plus de 30 jours vers « À trier (30+ jours) ». Créé éteint."),
            ],
        },
    ]


def install_example_in_config(cfg: Dict[str, Any], example_id: str) -> Tuple[List[Dict[str, Any]], str]:
    """Ajoute les règles d'un exemple dans cfg (en mémoire), toujours ÉTEINTES.
    Retourne (règles ajoutées, message). Ne fait rien si l'exemple est déjà présent."""
    ex = next((e for e in example_catalog() if e["id"] == example_id), None)
    if ex is None:
        return [], "Exemple inconnu."
    rules = cfg.setdefault("regles", [])
    names = {str(r.get("nom") or "") for r in rules if isinstance(r, dict)}
    todo = [r for r in ex["regles"] if r["nom"] not in names]
    if not todo:
        return [], "Cet exemple est déjà dans ta liste (il reste tel quel)."
    ids = {str(r.get("id")) for r in rules if isinstance(r, dict)}
    added = []
    for r in todo:
        nr = copy.deepcopy(r)
        nr["id"] = _new_rule_id(ids, "app2_")
        ids.add(nr["id"])
        nr["actif"] = False
        rules.append(nr)
        added.append(nr)
    return added, ""


def example_rule_ids(cfg: Dict[str, Any], example_id: str) -> List[str]:
    ex = next((e for e in example_catalog() if e["id"] == example_id), None)
    if ex is None:
        return []
    names = {r["nom"] for r in ex["regles"]}
    return [str(r.get("id")) for r in (cfg.get("regles") or []) if isinstance(r, dict) and r.get("nom") in names]


def paused_folder_targets(rule: Dict[str, Any], cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """FOR-49 : dossiers globaux EN PAUSE dont dépend cette règle de fichiers (objets de cfg, en mémoire)."""
    t = rule.get("declencheur")
    if isinstance(t, dict) and t.get("type") and t.get("type") != "fichier":
        return []
    out: List[Dict[str, Any]] = []
    globals_ = [d for d in (cfg.get("dossiers") or []) if isinstance(d, dict) and d.get("chemin")]
    for chemin, fid, actif in resolve_rule_folders(rule, cfg):
        if actif:
            continue
        for d in globals_:
            same_id = bool(fid) and str(d.get("id") or "") == fid
            same_path = os.path.normcase(os.path.abspath(os.path.expanduser(str(d["chemin"])))).rstrip("\\/") == \
                os.path.normcase(os.path.abspath(os.path.expanduser(chemin))).rstrip("\\/")
            if (same_id or same_path) and not d.get("actif") and d not in out:
                out.append(d)
    return out


def folder_state_text(actif: bool) -> str:
    return "surveillé en direct" if actif else "EN PAUSE / non surveillé"


def inherited_folder_lines(cfg: Dict[str, Any]) -> List[str]:
    """Lignes « ↳ [hérité] … » pour une règle dont la liste de dossiers est vide."""
    out = []
    for chemin, _fid, actif in resolve_rule_folders({"dossiers": []}, cfg):
        extra = "" if os.path.isdir(chemin) else " — dossier introuvable"
        out.append(f"↳ [hérité] {chemin} (hérité — {folder_state_text(actif)}{extra})")
    if not out:
        out.append("↳ [hérité] (aucun dossier configuré dans Facteur)")
    return out


def rule_folder_paused(rule: Dict[str, Any], cfg: Dict[str, Any]) -> bool:
    """Vrai si une règle de fichiers dépend d'un dossier global en pause (actif: false)."""
    t = rule.get("declencheur")
    if isinstance(t, dict) and t.get("type") and t.get("type") != "fichier":
        return False
    folders = resolve_rule_folders(rule, cfg)
    return bool(folders) and not any(actif for _c, _f, actif in folders)


def rule_summary_lines(rule: Dict[str, Any], cfg: Dict[str, Any], routines: List[Dict[str, Any]]) -> List[str]:
    """Résumé clair : source effective + état, condition, action, destination."""
    lines: List[str] = []
    t = rule.get("declencheur") if isinstance(rule.get("declencheur"), dict) else {}
    ttype = str(t.get("type") or "fichier")
    if ttype == "fichier":
        folders = resolve_rule_folders(rule, cfg)
        herite = not (rule.get("dossiers") or [])
        if not folders:
            lines.append("📁 Surveille : aucun dossier configuré.")
        for chemin, _fid, actif in folders:
            src = "hérité des dossiers de Facteur" if herite else "choisi pour cette règle"
            miss = "" if os.path.isdir(chemin) else " — dossier introuvable"
            lines.append(f"📁 Surveille : {chemin} ({src} — {folder_state_text(actif)}{miss})")
        exts = _norm_exts(rule.get("extensions"))
        cond = []
        if exts:
            cond.append("extension " + ", ".join("." + e for e in exts))
        m = str(rule.get("masque") or "*")
        if m and m != "*":
            cond.append(f"nom comme {m}")
        if rule.get("regex"):
            cond.append(f"motif {rule.get('regex')}")
        lines.append("🔎 Condition : " + (" ; ".join(cond) if cond else "tous les fichiers"))
    else:
        lines.append(f"⏰ Quand : {describe_trigger(rule)}")
    lines.append(f"⚙️ Fait : {describe_actions(rule, routines)}")
    for a in rule.get("actions") or []:
        if isinstance(a, dict) and a.get("type") in ("copier", "deplacer"):
            dest = str(a.get("dest") or "")
            if a.get("type") == "deplacer" and a.get("par_type"):
                lines.append("📂 Destination : un sous-dossier selon le type (Images, Documents, Vidéos, Archives, Audio…), créé au besoin")
            elif a.get("par_date"):
                verbe = "rangé" if a.get("type") == "deplacer" else "copié"
                base = dest or "(dossier du fichier)"
                lines.append(f"📂 Destination : chaque fichier sera {verbe} dans {base}\\AAAA-MM\\ "
                             "(AAAA-MM = année-mois de la date de modification du fichier, ex. 2026-12 ; "
                             "sous-dossier créé au besoin, doublons renommés « nom (2) »)")
            elif dest:
                if os.path.isdir(dest):
                    lines.append(f"📂 Destination : {dest}")
                else:
                    lines.append(f"📂 Destination : {dest} (n'existe pas encore — sera créé automatiquement au besoin)")
    etat = "ALLUMÉ" if rule.get("actif") else "ÉTEINT"
    if cfg.get("pause_globale"):
        etat += " — et la veille automatique est EN PAUSE"
    lines.append(f"🔘 État : {etat}")
    return lines


# ================================================================ assistant « ➕ Nouvel automate »
class AutomateWizard(tk.Toplevel):
    def __init__(self, fu: Fusion, prefill: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(fu.app)
        self.fu = fu
        self._prefill = dict(prefill) if isinstance(prefill, dict) else {}
        C, A = fu.C, fu.A
        self.C = C
        self.title("➕ Nouvel automate")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        self.geometry("780x700")
        self.resizable(True, True)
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
        self.v_dossier = tk.StringVar(value=_downloads_dir())
        self.v_motif = tk.StringVar(value="*.pdf")
        self.v_sujet = tk.StringVar(value="padawan/bureau/bouton")
        self.v_carte_mode = tk.StringVar(value="wifi")
        self.v_port = tk.StringVar(value="COM3")
        self.v_baud = tk.StringVar(value="9600")
        self.v_chose = tk.StringVar(value="")
        self.v_filtre = tk.StringVar(value="")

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
        self._apply_prefill()
        self._fields()

    def _apply_prefill(self) -> None:
        pf = self._prefill
        if not pf:
            return
        typ = str(pf.get("type") or "").strip().lower()
        if typ == "usb":
            self.v_kind.set("carte")
            self.v_carte_mode.set("usb")
            if pf.get("port"):
                self.v_port.set(str(pf["port"]))
            if pf.get("vitesse"):
                self.v_baud.set(str(pf["vitesse"]))
            if pf.get("chose") is not None:
                self.v_chose.set(str(pf["chose"]))
            if pf.get("filtre") is not None:
                self.v_filtre.set(str(pf["filtre"]))
        elif typ == "wifi":
            self.v_kind.set("carte")
            self.v_carte_mode.set("wifi")
            if pf.get("sujet"):
                self.v_sujet.set(str(pf["sujet"]))
            if pf.get("filtre") is not None:
                self.v_filtre.set(str(pf["filtre"]))
        if pf.get("nom"):
            self.v_nom.set(str(pf["nom"]))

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
            mrow = tk.Frame(self.detail, bg=self.C["PANEL"])
            mrow.pack(fill="x", pady=(0, 8))
            for val, lab in (("usb", "🔌 USB / Port COM"), ("wifi", "📶 Wi-Fi / MQTT")):
                tk.Radiobutton(
                    mrow, text=lab, variable=self.v_carte_mode, value=val, command=self._fields,
                    indicatoron=False, bg=self.C["CARD"], fg=self.C["TEXT"], selectcolor=self.C["SEL"],
                    activebackground=self.C["BTN"], font=self.fu.A.FONT_BOLD, relief="flat",
                    padx=12, pady=5, cursor="hand2",
                ).pack(side="left", padx=(0, 8))
            if self.v_carte_mode.get() == "usb":
                prow = tk.Frame(self.detail, bg=self.C["PANEL"])
                prow.pack(fill="x", pady=(0, 6))
                tk.Label(prow, text="Port COM :", bg=self.C["PANEL"], fg=self.C["TEXT"], font=self.fu.A.FONT_BOLD).pack(side="left")
                ports = [p["port"] for p in list_serial_ports()] or ["COM3"]
                ttk.Combobox(prow, textvariable=self.v_port, values=ports, width=12, font=self.fu.A.FONT_BODY).pack(side="left", padx=(6, 14))
                tk.Label(prow, text="Vitesse :", bg=self.C["PANEL"], fg=self.C["TEXT"], font=self.fu.A.FONT_BOLD).pack(side="left")
                ttk.Combobox(prow, textvariable=self.v_baud, values=BAUD_RATES, width=8, state="readonly", font=self.fu.A.FONT_BODY).pack(side="left", padx=(6, 0))
                self._entry("Nom du signal (ex. temperature, bouton — vide = tout signal) :", self.v_chose, 36)
                self._entry("Condition facultative (ex. >=30, =1, ouverte — vide = toute valeur) :", self.v_filtre, 36)
            else:
                self._entry("Signal de la carte (canal Wi-Fi MQTT, ex. padawan/bureau/bouton) :", self.v_sujet, 50)
                self._entry("Condition facultative (ex. >=30, =1 — vide = toute valeur) :", self.v_filtre, 36)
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
            if self.v_carte_mode.get() == "usb":
                port = self.v_port.get().strip()
                try:
                    baud = int(self.v_baud.get().strip() or "9600")
                except Exception:
                    baud = 9600
                chose = self.v_chose.get().strip().lower()
                filtre = self.v_filtre.get().strip()
                rule["declencheur"] = {
                    "type": "usb",
                    "port": port,
                    "vitesse": baud,
                    "chose": chose,
                    "filtre": filtre,
                }
                quand = f"quand la carte {port or 'USB'} envoie « {chose or 'un signal'} »"
            else:
                s = self.v_sujet.get().strip()
                if not s:
                    self.lbl_msg.configure(text="Écris le signal de la carte.")
                    return
                if topic_is_protected(s):
                    self.lbl_msg.configure(text="🔒 Ce canal est protégé (télécommande). Choisis un autre signal, "
                                               "par exemple padawan/bureau/bouton.")
                    return
                filtre = self.v_filtre.get().strip()
                rule["declencheur"] = {"type": "wifi", "sujet": s, "filtre": filtre}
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
            rule["actions"] = [{"type": "copier", "dest": _pdf_dir(),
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


# ================================================================ éditeur d'automate (« ✏️ Modifier »)
class AutomateEditor(tk.Toplevel):
    def __init__(self, fu: Fusion, rid: str) -> None:
        super().__init__(fu.app)
        self.fu = fu
        self.rid = rid
        C, A = fu.C, fu.A
        self.C = C
        self.A = A
        cfg = read_config()
        rule = next((r for r in (cfg.get("regles") or []) if isinstance(r, dict) and r.get("id") == rid), None)
        if rule is None:
            messagebox.showinfo("Modifier un automate", "Cet automate est introuvable.", parent=fu.app)
            self.destroy()
            return
        self.base_rule = copy.deepcopy(rule)
        self.signed = is_signed_command_rule(self.base_rule)
        self.trig = copy.deepcopy(rule.get("declencheur")) if isinstance(rule.get("declencheur"), dict) else {}
        self.ttype = str(self.trig.get("type") or "fichier")

        self.title(f"✏️ Modifier — {rule.get('nom') or rid}")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1040, sw - 40), max(520, sh - 70)  # FOR-49 : plus haut pour voir la liste des dossiers dès l'ouverture
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+8")
        self.minsize(760, 500)
        self.resizable(True, True)
        self._wrap_labels: List[tk.Label] = []
        try:
            self.grab_set()
        except Exception:
            pass

        # En-tête
        hdr = tk.Frame(self, bg=C["BG"], padx=18, pady=6)
        hdr.pack(fill="x")
        tk.Label(hdr, text="✏️ Modifier cet automate", bg=C["BG"], fg=C["ACC"], font=A.FONT_TITLE).pack(anchor="w")
        tk.Label(hdr, text="Les options avancées que tu ne touches pas sont conservées intactes.",
                 bg=C["BG"], fg=C["DIM"], font=A.FONT_SM).pack(anchor="w")

        # FOR-47 : résumé clair de ce que fait vraiment la règle
        self.sum_fr = tk.Frame(self, bg="#10243f", highlightthickness=1, highlightbackground="#2b4d7a", padx=12, pady=5)
        self.sum_fr.pack(fill="x", padx=18, pady=(0, 8))
        tk.Label(self.sum_fr, text="📋 En résumé, ce que fait cet automate", bg="#10243f", fg=C["ACC"],
                 font=A.FONT_BOLD).pack(anchor="w")
        self._summary_labels: List[tk.Label] = []
        self.sum_btn_fr = tk.Frame(self.sum_fr, bg="#10243f")
        self.sum_btn_fr.pack(fill="x")
        self._refresh_summary()

        # Bandeau de protection pour commande_signee : créé ici, placé plus bas dans la zone défilante
        # (FOR-47 : pour que la liste des dossiers soit visible dès l'ouverture).
        lock_fr = None
        if self.signed:
            lock_fr = tk.Frame(self, bg="#3d2a08", highlightthickness=1, highlightbackground="#6e5516", padx=12, pady=8)
            tk.Label(
                lock_fr,
                text="🔒 Masque (*.padawan) et action (commande_signee) verrouillés pour éviter une fausse manœuvre. "
                     "La vérification HMAC, l'expiration, l'anti-rejeu et la quarantaine sont gérés directement dans le moteur (facteur1.py).",
                bg="#3d2a08", fg=C["ACC2"], font=A.FONT_SM, wraplength=900, justify="left", anchor="w",
            ).pack(anchor="w", fill="x")
            self._wrap_labels.append(lock_fr.winfo_children()[0])

        # Pied de fenêtre (fixe en bas)
        foot = tk.Frame(self, bg=C["BG"], padx=18, pady=4)
        foot.pack(fill="x", side="bottom")
        self.lbl_msg = tk.Label(foot, text="", bg=C["BG"], fg=C["WARN"], font=A.FONT_BODY, wraplength=500, justify="left")
        self.lbl_msg.pack(side="left", fill="x", expand=True)
        A.mk_btn(foot, "💾 Enregistrer", self._save, style="ok", big=True,
                 tip="Enregistre tes modifications dans facteur_config.json.").pack(side="right")
        A.mk_btn(foot, "Annuler", self.destroy, style="ghost", big=True,
                 tip="Ferme sans rien enregistrer.").pack(side="right", padx=8)

        # Zone scrollable principale
        wrap = tk.Frame(self, bg=C["BG"])
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 4))
        cv = tk.Canvas(wrap, bg=C["BG"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        body = tk.Frame(cv, bg=C["BG"])
        win = cv.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        self.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        self._cv = cv
        cv.bind("<Configure>", lambda e: self._apply_wrap(e.width), add="+")

        # --- Section 1 : Identité
        sec1 = tk.Frame(body, bg=C["PANEL"], highlightthickness=1, highlightbackground=C["LINE"], padx=14, pady=6)
        sec1.pack(fill="x", pady=(0, 6))
        tk.Label(sec1, text="1) Nom et état", bg=C["PANEL"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w", pady=(0, 6))
        tk.Label(sec1, text="Nom de l'automate :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
        self.v_nom = tk.StringVar(value=str(rule.get("nom") or ""))
        tk.Entry(sec1, textvariable=self.v_nom, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                 relief="flat", font=A.FONT_BODY).pack(fill="x", ipady=5, pady=(2, 8))
        tk.Label(sec1, text="Note / description (facultatif) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
        self.v_note = tk.StringVar(value=str(rule.get("note") or ""))
        self.txt_note = tk.Text(sec1, height=1, wrap="word", bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                                relief="flat", font=A.FONT_BODY, padx=4, pady=3)
        self.txt_note.insert("1.0", self.v_note.get())
        self.txt_note.pack(fill="x", pady=(2, 8))
        self.v_actif = tk.BooleanVar(value=bool(rule.get("actif")))
        cb_on = tk.Checkbutton(
            sec1, text="Automate ALLUMÉ (il attend tout de même si la veille automatique est en pause)",
            variable=self.v_actif, bg=C["PANEL"], fg=C["TEXT"], selectcolor=C["ENTRY"],
            activebackground=C["PANEL"], activeforeground=C["TEXT"], font=A.FONT_BODY,
        )
        cb_on.pack(anchor="w")

        # --- Section 2 : Déclencheur (QUAND)
        sec2 = tk.Frame(body, bg=C["PANEL"], highlightthickness=1, highlightbackground=C["LINE"], padx=14, pady=10)
        sec2.pack(fill="x", pady=(0, 10))
        tk.Label(sec2, text="2) QUAND (déclencheur)", bg=C["PANEL"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w", pady=(0, 6))

        self._folders: List[str] = [str(x) for x in (rule.get("dossiers") or [])]
        self.v_masque = tk.StringVar(value=str(rule.get("masque") or "*"))
        self.v_exts = tk.StringVar(value=", ".join(_norm_exts(rule.get("extensions"))))
        self.v_regex = tk.StringVar(value=str(rule.get("regex") or ""))
        self.v_heure = tk.StringVar(value=str(self.trig.get("heure") or "08:00"))
        self.v_minutes = tk.StringVar(value=str(self.trig.get("minutes") or "15"))
        self.v_sujet = tk.StringVar(value=str(self.trig.get("sujet") or ""))
        self.v_filtre = tk.StringVar(value=str(self.trig.get("filtre") or ""))
        self.lb_folders: Optional[tk.Listbox] = None

        if self.ttype == "fichier":
            tk.Label(sec2, text="Dossiers surveillés par cette règle :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
            lbl_fh = tk.Label(sec2, text="Si la liste ne contient que des lignes « ↳ [hérité] », la règle surveille tous les "
                                        "dossiers configurés dans Facteur (ex. Téléchargements). Ajoute un dossier seulement "
                                        "si tu veux que cette règle surveille un dossier précis.",
                              bg=C["PANEL"], fg=C["DIM"], font=A.FONT_SM, wraplength=880, justify="left", anchor="w")
            lbl_fh.pack(anchor="w", fill="x", pady=(0, 4))
            self._wrap_labels.append(lbl_fh)
            frow = tk.Frame(sec2, bg=C["PANEL"])
            frow.pack(fill="x", pady=(0, 8))
            self.lb_folders = tk.Listbox(frow, height=3, bg=C["ENTRY"], fg=C["TEXT"], selectbackground=C["SEL"],
                                         relief="flat", font=A.FONT_BODY)
            self.lb_folders.pack(side="left", fill="x", expand=True, ipady=4)
            self._refresh_folder_list()
            self.folder_info = tk.Frame(sec2, bg=C["PANEL"])
            self.folder_info.pack(fill="x", pady=(0, 8))
            self._refresh_folder_info()
            fbtns = tk.Frame(frow, bg=C["PANEL"])
            fbtns.pack(side="right", padx=(8, 0))
            A.mk_btn(fbtns, "➕ Ajouter dossier", self._add_folder, style="normal",
                     tip="Choisir un dossier Windows à surveiller.").pack(fill="x", pady=(0, 4))
            A.mk_btn(fbtns, "➖ Retirer", self._remove_folder, style="ghost",
                     tip="Retirer le dossier sélectionné de cette règle.").pack(fill="x")

            grid = tk.Frame(sec2, bg=C["PANEL"])
            grid.pack(fill="x")
            tk.Label(grid, text="Masque (ex. *, *.pdf) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).grid(row=0, column=0, sticky="w", pady=3)
            e_m = tk.Entry(grid, textvariable=self.v_masque, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                           relief="flat", width=22, font=A.FONT_BODY)
            e_m.grid(row=0, column=1, sticky="w", padx=(8, 16), ipady=4)
            tk.Label(grid, text="Extensions (ex. pdf, mp4) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).grid(row=0, column=2, sticky="w", pady=3)
            e_e = tk.Entry(grid, textvariable=self.v_exts, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                           relief="flat", width=28, font=A.FONT_BODY)
            e_e.grid(row=0, column=3, sticky="w", padx=(8, 0), ipady=4)
            tk.Label(grid, text="Regex (facultatif) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).grid(row=1, column=0, sticky="w", pady=(6, 2))
            e_r = tk.Entry(grid, textvariable=self.v_regex, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                           relief="flat", width=48, font=A.FONT_BODY)
            e_r.grid(row=1, column=1, columnspan=3, sticky="ew", padx=(8, 0), pady=(6, 2), ipady=4)
            if self.signed:
                for w in (e_m, e_e, e_r):
                    w.configure(state="disabled", disabledbackground=C["DEEP"], disabledforeground=C["DIM"])
        elif self.ttype == "heure":
            if self.trig.get("mode") == "intervalle":
                tk.Label(sec2, text="Toutes les X minutes :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
                tk.Entry(sec2, textvariable=self.v_minutes, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                         relief="flat", width=12, font=A.FONT_BODY).pack(anchor="w", ipady=4, pady=(2, 4))
            else:
                tk.Label(sec2, text="Heure chaque jour (heures:minutes, ex. 08:00) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
                tk.Entry(sec2, textvariable=self.v_heure, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                         relief="flat", width=12, font=A.FONT_BODY).pack(anchor="w", ipady=4, pady=(2, 4))
        elif self.ttype == "wifi":
            tk.Label(sec2, text="Signal Wi-Fi MQTT (ex. padawan/bureau/bouton) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
            tk.Entry(sec2, textvariable=self.v_sujet, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                     relief="flat", font=A.FONT_BODY).pack(fill="x", ipady=4, pady=(2, 6))
            tk.Label(sec2, text="Filtre de valeur (facultatif) :", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
            tk.Entry(sec2, textvariable=self.v_filtre, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                     relief="flat", font=A.FONT_BODY).pack(fill="x", ipady=4, pady=(2, 4))
            tk.Label(sec2, text="🔒 Le canal protégé (buggy/#) reste interdit.", bg=C["PANEL"], fg=C["DIM"], font=A.FONT_SM).pack(anchor="w")
        else:
            tk.Label(sec2, text=f"Déclencheur avancé (conservé intact) : {describe_trigger(rule)}",
                     bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=740, justify="left").pack(anchor="w")

        # --- Section 3 : Actions (FAIT)
        sec3 = tk.Frame(body, bg=C["PANEL"], highlightthickness=1, highlightbackground=C["LINE"], padx=14, pady=10)
        sec3.pack(fill="x", pady=(0, 10))
        tk.Label(sec3, text="3) FAIT (actions)", bg=C["PANEL"], fg=C["ACC2"], font=A.FONT_H2).pack(anchor="w", pady=(0, 6))

        self._action_editors: List[Tuple[int, str, Dict[str, Any]]] = []
        actions = rule.get("actions") or []
        if not actions:
            tk.Label(sec3, text="(aucune action configurée)", bg=C["PANEL"], fg=C["DIM"], font=A.FONT_BODY).pack(anchor="w")
        for idx, a in enumerate(actions):
            if not isinstance(a, dict):
                continue
            atype = str(a.get("type") or "")
            card = tk.Frame(sec3, bg=C["CARD"], highlightthickness=1, highlightbackground=C["LINE"], padx=10, pady=8)
            card.pack(fill="x", pady=(0, 6))
            if atype == "commande_signee":
                tk.Label(card, text="🔒 Action verrouillée : exécute une commande à distance signée (commande_signee)",
                         bg=C["CARD"], fg=C["ACC2"], font=A.FONT_BOLD, wraplength=720, justify="left").pack(anchor="w")
            elif atype in ("copier", "deplacer"):
                lbl = "📄 Copier le fichier vers :" if atype == "copier" else "📦 Déplacer / ranger le fichier vers :"
                tk.Label(card, text=lbl, bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
                v_dest = tk.StringVar(value=str(a.get("dest") or ""))
                drow = tk.Frame(card, bg=C["CARD"])
                drow.pack(fill="x", pady=(4, 4))
                tk.Entry(drow, textvariable=v_dest, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                         relief="flat", font=A.FONT_BODY).pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
                A.mk_btn(drow, "📂 Parcourir", lambda v=v_dest: self._pick_dir(v), style="ghost",
                         tip="Choisir le dossier de destination.").pack(side="right")
                ed: Dict[str, Any] = {"dest": v_dest}
                if atype == "deplacer":
                    v_pt = tk.BooleanVar(value=bool(a.get("par_type")))
                    tk.Checkbutton(card, text="Ranger chaque fichier dans un sous-dossier selon son type",
                                   variable=v_pt, bg=C["CARD"], fg=C["TEXT"], selectcolor=C["ENTRY"],
                                   activebackground=C["CARD"], activeforeground=C["TEXT"], font=A.FONT_SM).pack(anchor="w")
                    ed["par_type"] = v_pt
                    v_pd = tk.BooleanVar(value=bool(a.get("par_date")))
                    tk.Checkbutton(card, text="Ranger dans un sous-dossier année-mois (AAAA-MM, selon la date du fichier)",
                                   variable=v_pd, bg=C["CARD"], fg=C["TEXT"], selectcolor=C["ENTRY"],
                                   activebackground=C["CARD"], activeforeground=C["TEXT"], font=A.FONT_SM).pack(anchor="w")
                    ed["par_date"] = v_pd
                self._action_editors.append((idx, atype, ed))
            elif atype == "notifier":
                tk.Label(card, text="🔔 Afficher un avis (message) :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
                v_m = tk.StringVar(value=str(a.get("message") or ""))
                tk.Entry(card, textvariable=v_m, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                         relief="flat", font=A.FONT_BODY).pack(fill="x", ipady=4, pady=(4, 2))
                self._action_editors.append((idx, atype, {"message": v_m}))
            elif atype == "journal":
                tk.Label(card, text="📝 Écrire dans le journal (texte) :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
                v_t = tk.StringVar(value=str(a.get("texte") or ""))
                tk.Entry(card, textvariable=v_t, bg=C["ENTRY"], fg=C["TEXT"], insertbackground=C["TEXT"],
                         relief="flat", font=A.FONT_BODY).pack(fill="x", ipady=4, pady=(4, 2))
                self._action_editors.append((idx, atype, {"texte": v_t}))
            elif atype == "routine":
                tk.Label(card, text="🤖 Lancer une routine :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(anchor="w")
                cur_rid = str(a.get("routine_id") or "")
                rmap: Dict[str, str] = {}
                rvals: List[str] = []
                cur_label = ""
                for rt in fu.app.store.routines:
                    r_id = str(rt.get("id") or "")
                    if fu.M.is_routine_approved(rt) or r_id == cur_rid:
                        lab = f"{rt.get('nom')} ({r_id})"
                        rmap[lab] = r_id
                        rvals.append(lab)
                        if r_id == cur_rid:
                            cur_label = lab
                if not cur_label and cur_rid:
                    cur_label = cur_rid
                    rmap[cur_label] = cur_rid
                    rvals.insert(0, cur_label)
                v_rt = tk.StringVar(value=cur_label)
                ttk.Combobox(card, textvariable=v_rt, values=rvals, state="readonly", font=A.FONT_BODY).pack(fill="x", pady=(4, 2))
                self._action_editors.append((idx, atype, {"routine_var": v_rt, "routine_map": rmap}))
            else:
                desc = describe_actions({"actions": [a]}, list(fu.app.store.routines))
                tk.Label(card, text=f"Action conservée intacte : {desc} (type : {atype})",
                         bg=C["CARD"], fg=C["DIM"], font=A.FONT_BODY, wraplength=720, justify="left").pack(anchor="w")

        if lock_fr is not None:
            lock_fr.pack(in_=body, fill="x", pady=(0, 8))

        # FOR-47 : toujours ouvrir tout en haut (1) Nom, résumé…)
        self.update_idletasks()
        cv.yview_moveto(0)
        self.after(60, lambda: self.winfo_exists() and cv.yview_moveto(0))
        self.after(250, lambda: self.winfo_exists() and cv.yview_moveto(0))

    def _apply_wrap(self, width: int) -> None:
        wl = max(420, int(width) - 70)
        for lb in getattr(self, "_wrap_labels", []):
            try:
                lb.configure(wraplength=wl)
            except Exception:
                pass
        for lb in getattr(self, "_summary_labels", []):
            try:
                lb.configure(wraplength=wl)
            except Exception:
                pass

    def _refresh_summary(self) -> None:
        C, A = self.C, self.A
        for lb in self._summary_labels:
            lb.destroy()
        self._summary_labels = []
        try:
            routines = list(self.fu.app.store.routines)
        except Exception:
            routines = []
        rule = copy.deepcopy(self.base_rule)
        if getattr(self, "lb_folders", None) is not None and self.ttype == "fichier":
            rule["dossiers"] = list(self._folders)
        for line in rule_summary_lines(rule, read_config(), routines):
            lb = tk.Label(self.sum_fr, text=line, bg="#10243f", fg=C["TEXT"], font=A.FONT_BODY,
                          wraplength=880, justify="left", anchor="w")
            lb.pack(anchor="w", fill="x")
            self._summary_labels.append(lb)
        for w in self.sum_btn_fr.winfo_children():
            w.destroy()
        if self.ttype == "fichier" and not (self.base_rule.get("dossiers") or []) and not getattr(self, "_folders", []):
            cfg = read_config()
            globals_ = [d for d in (cfg.get("dossiers") or []) if isinstance(d, dict) and d.get("chemin")]
            if globals_:
                tous = all(bool(d.get("actif")) for d in globals_)
                court = os.path.basename(str(globals_[0]["chemin"]).rstrip("\\/")) or str(globals_[0]["chemin"])
                if court.lower() == "downloads":
                    court = "Téléchargements"
                if tous:
                    b = A.mk_btn(self.sum_btn_fr, f"⏸ Mettre {court} en pause", self._toggle_inherited_folder, style="normal",
                                 tip="Met en pause la surveillance de ce dossier de Facteur (avec confirmation).")
                else:
                    b = A.mk_btn(self.sum_btn_fr, f"▶ Activer surveillance de {court}", self._toggle_inherited_folder, style="ok",
                                 tip="Active la surveillance de ce dossier de Facteur (avec confirmation). "
                                     "La veille automatique doit aussi être ACTIVE pour que les automates agissent.")
                b.pack(side="left", pady=(6, 0))
        self.sum_btn_fr.pack_forget()
        self.sum_btn_fr.pack(fill="x")

    def _refresh_folder_list(self) -> None:
        if self.lb_folders is None:
            return
        C = self.C
        self.lb_folders.delete(0, "end")
        if self._folders:
            for d in self._folders:
                self.lb_folders.insert("end", d)
            self.lb_folders.configure(fg=C["TEXT"])
        else:
            for line in inherited_folder_lines(read_config()):
                self.lb_folders.insert("end", line)
            self.lb_folders.configure(fg="#9fd3ff")

    def _refresh_folder_info(self) -> None:
        C, A = self.C, self.A
        if not hasattr(self, "folder_info"):
            return
        for w in self.folder_info.winfo_children():
            w.destroy()
        cfg = read_config()
        if self._folders:
            txt = "Cette règle surveille seulement le(s) dossier(s) choisi(s) ci-dessus."
            lb = tk.Label(self.folder_info, text=txt, bg=C["PANEL"], fg=C["DIM"], font=A.FONT_SM,
                          wraplength=880, justify="left", anchor="w")
            lb.pack(anchor="w", fill="x")
            self._wrap_labels.append(lb)
            self._show_downloads_mismatch(cfg)
            return
        inherited = resolve_rule_folders({"dossiers": []}, cfg)
        if not inherited:
            return
        box = tk.Frame(self.folder_info, bg="#10243f", highlightthickness=1, highlightbackground="#2b4d7a",
                       padx=10, pady=6)
        box.pack(fill="x")
        noms = ", ".join(c for c, _f, _a in inherited)
        tous_actifs = all(a for _c, _f, a in inherited)
        msg = (f"↳ Cette règle hérite des dossiers de Facteur : {noms} — "
               + ("surveillé en direct." if tous_actifs else "actuellement EN PAUSE / non surveillé. "
                  "Même allumée, elle ne recevra aucun fichier tant que ce dossier est en pause."))
        lb = tk.Label(box, text=msg, bg="#10243f", fg="#9fd3ff" if tous_actifs else C["ACC2"], font=A.FONT_BODY,
                      wraplength=840, justify="left", anchor="w")
        lb.pack(side="left", fill="x", expand=True)
        self._wrap_labels.append(lb)
        globals_ = [d for d in (cfg.get("dossiers") or []) if isinstance(d, dict) and d.get("chemin")]
        if globals_:
            d0 = globals_[0]
            court = os.path.basename(str(d0["chemin"]).rstrip("\\/")) or str(d0["chemin"])
            if court.lower() == "downloads":
                court = "Téléchargements"
            if tous_actifs:
                b = A.mk_btn(box, f"⏸ Mettre {court} en pause", self._toggle_inherited_folder, style="normal",
                             tip="Met en pause la surveillance de ce dossier de Facteur (avec confirmation).")
            else:
                b = A.mk_btn(box, f"▶ Activer surveillance de {court}", self._toggle_inherited_folder, style="ok",
                             tip="Active la surveillance de ce dossier de Facteur (avec confirmation). "
                                 "La veille automatique doit aussi être ACTIVE pour que les automates agissent.")
            # FOR-49 : bouton sous le texte pour ne jamais rogner le texte ni le bouton (150 % DPI)
            lb.pack_forget()
            lb.pack(side="top", fill="x", anchor="w")
            b.pack(side="top", anchor="w", pady=(6, 0))
        self._show_downloads_mismatch(cfg)

    def _show_downloads_mismatch(self, cfg: Dict[str, Any]) -> None:
        """FOR-48 : avertit si un dossier Téléchargements configuré n'existe pas alors que le vrai existe.
        Rien n'est changé sans clic + confirmation."""
        C, A = self.C, self.A
        bad = downloads_mismatches(cfg, list(self._folders))
        if not bad:
            return
        box = tk.Frame(self.folder_info, bg="#3d2a08", highlightthickness=1, highlightbackground=C["ACC2"],
                       padx=10, pady=6)
        box.pack(fill="x", pady=(6, 0))
        lines = [f"⚠ Le dossier « {p} » n'existe pas sur ce PC. Le vrai dossier Téléchargements de Windows est : {real}"
                 for p, real in bad]
        lines.append("Windows en français affiche « Téléchargements » même quand le dossier s'appelle « Downloads » sur le disque.")
        lb = tk.Label(box, text="\n".join(lines), bg="#3d2a08", fg=C["ACC2"], font=A.FONT_BODY,
                      wraplength=760, justify="left", anchor="w")
        lb.pack(side="left", fill="x", expand=True)
        self._wrap_labels.append(lb)
        A.mk_btn(box, "📂 Pointer vers le vrai dossier Téléchargements", self._fix_downloads_mismatch, style="ok",
                 tip="Remplace le dossier introuvable par le vrai dossier Téléchargements de Windows (avec confirmation). "
                     "Rien ne change sans ton accord.").pack(side="right", padx=(10, 0))

    def _fix_downloads_mismatch(self) -> None:
        cfg = read_config()
        bad = downloads_mismatches(cfg, list(self._folders))
        if not bad:
            return
        txt = "\n".join(f"{p}\n   →   {real}" for p, real in bad)
        if not messagebox.askyesno("Vrai dossier Téléchargements",
                                   f"Pointer vers le vrai dossier Téléchargements de Windows ?\n\n{txt}\n\n"
                                   "Les automates restent dans leur état actuel (rien n'est allumé).", parent=self):
            return
        try:
            fix_downloads_mismatches_in_config(cfg)
            write_config(cfg)
            self.fu.M.log_event("INFO", "Dossier Téléchargements corrigé depuis Modifier cet automate : "
                                + "; ".join(f"{p} -> {r}" for p, r in bad))
        except Exception as ex:
            messagebox.showinfo("Vrai dossier Téléchargements", f"Impossible d'enregistrer : {ex}", parent=self)
            return
        new_folders = []
        for x in self._folders:
            real = downloads_path_mismatch(str(x))
            new_folders.append(real if real else x)
        self._folders = new_folders
        self._refresh_folder_list()
        self._refresh_folder_info()
        self._refresh_summary()
        self.fu.refresh_automates()

    def _toggle_inherited_folder(self) -> None:
        cfg = read_config()
        globals_ = [d for d in (cfg.get("dossiers") or []) if isinstance(d, dict) and d.get("chemin")]
        if not globals_:
            return
        turn_on = not all(bool(d.get("actif")) for d in globals_)
        noms = ", ".join(str(d["chemin"]) for d in globals_)
        if turn_on:
            extra = ""
            if cfg.get("pause_globale"):
                extra = ("\n\nNote : la veille automatique est encore EN PAUSE. Le dossier sera prêt, mais les "
                         "automates attendront que tu rendes la veille ACTIVE.")
            q = f"Activer la surveillance de :\n{noms} ?{extra}"
        else:
            q = f"Mettre en pause la surveillance de :\n{noms} ?\n\nLes automates qui en dépendent ne recevront plus de fichiers."
        if not messagebox.askyesno("Surveillance des dossiers", q, parent=self):
            return
        for d in globals_:
            d["actif"] = bool(turn_on)
        try:
            write_config(cfg)
            self.fu.M.log_event("INFO", ("Surveillance activée" if turn_on else "Surveillance en pause")
                                + f" pour {noms} depuis Modifier cet automate")
        except Exception as ex:
            messagebox.showinfo("Surveillance des dossiers", f"Impossible d'enregistrer : {ex}", parent=self)
            return
        self._refresh_folder_list()
        self._refresh_folder_info()
        self._refresh_summary()
        self.fu.refresh_automates()

    def _add_folder(self) -> None:
        d = filedialog.askdirectory(parent=self, title="Choisir un dossier à surveiller")
        if d and d not in self._folders:
            self._folders.append(d)
            self._refresh_folder_list()
            self._refresh_folder_info()
            self._refresh_summary()

    def _remove_folder(self) -> None:
        if self.lb_folders is None:
            return
        if not self._folders:
            messagebox.showinfo("Dossiers surveillés",
                                "Les lignes « ↳ [hérité] » viennent des dossiers de Facteur : elles ne se retirent pas ici.\n\n"
                                "Pour surveiller un dossier précis, clique « ➕ Ajouter dossier ».", parent=self)
            return
        sel = self.lb_folders.curselection()
        if not sel:
            return
        i = int(sel[0])
        if 0 <= i < len(self._folders):
            self._folders.pop(i)
        self._refresh_folder_list()
        self._refresh_folder_info()
        self._refresh_summary()

    def _pick_dir(self, var: tk.StringVar) -> None:
        d = filedialog.askdirectory(parent=self, title="Choisir le dossier de destination", initialdir=var.get() or None)
        if d:
            var.set(d)

    def _save(self) -> None:
        updates: Dict[str, Any] = {
            "nom": self.v_nom.get(),
            "note": self.txt_note.get("1.0", "end-1c").replace("\n", " ").strip(),
            "actif": self.v_actif.get(),
        }
        if self.ttype == "fichier":
            updates["dossiers"] = list(self._folders)
            if not self.signed:
                updates["masque"] = self.v_masque.get()
                updates["extensions"] = self.v_exts.get()
                updates["regex"] = self.v_regex.get()
        elif self.ttype == "heure" and not self.signed:
            nd = copy.deepcopy(self.trig)
            if nd.get("mode") == "intervalle":
                nd["minutes"] = self.v_minutes.get().strip()
            else:
                nd["heure"] = self.v_heure.get().strip()
            updates["declencheur"] = nd
        elif self.ttype == "wifi" and not self.signed:
            nd = copy.deepcopy(self.trig)
            nd["sujet"] = self.v_sujet.get().strip()
            nd["filtre"] = self.v_filtre.get().strip()
            updates["declencheur"] = nd

        if not self.signed and self._action_editors:
            acts = copy.deepcopy(self.base_rule.get("actions") or [])
            for idx, atype, ed in self._action_editors:
                if idx >= len(acts) or not isinstance(acts[idx], dict):
                    continue
                if atype in ("copier", "deplacer"):
                    acts[idx]["dest"] = ed["dest"].get().strip()
                    if "par_type" in ed:
                        acts[idx]["par_type"] = bool(ed["par_type"].get())
                    if "par_date" in ed:
                        acts[idx]["par_date"] = bool(ed["par_date"].get())
                elif atype == "notifier":
                    acts[idx]["message"] = ed["message"].get()
                elif atype == "journal":
                    acts[idx]["texte"] = ed["texte"].get()
                elif atype == "routine":
                    lab = ed["routine_var"].get()
                    acts[idx]["routine_id"] = ed["routine_map"].get(lab, acts[idx].get("routine_id"))
            updates["actions"] = acts

        updated, err = apply_rule_edits(self.base_rule, updates)
        if err or updated is None:
            self.lbl_msg.configure(text=err or "Modification invalide.")
            return

        cfg = read_config()
        rules = cfg.get("regles") or []
        pos = next((i for i, r in enumerate(rules) if isinstance(r, dict) and r.get("id") == self.rid), -1)
        if pos < 0:
            self.lbl_msg.configure(text="Cet automate n'existe plus dans la configuration.")
            return
        rules[pos] = updated
        try:
            write_config(cfg)
            self.fu.M.log_event("INFO", f"Automate modifié depuis L'Apprenti 2.0 : {updated.get('nom')} [{self.rid}]")
        except Exception as ex:
            self.lbl_msg.configure(text=f"Impossible d'enregistrer : {ex}")
            return
        self.destroy()
        self.fu.refresh_automates()
        try:
            self.fu.refresh_home()
        except Exception:
            pass


class Guide3ClicsDialog(tk.Toplevel):
    """FOR-49 : mini-guide « Mon premier automate en 3 clics », avec boutons d'action réels et état actuel."""

    def __init__(self, fu: Fusion) -> None:
        super().__init__(fu.app)
        self.fu = fu
        C, A = fu.C, fu.A
        self.C, self.A = C, A
        self.title("🧭 Mon premier automate en 3 clics")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(980, sw - 40), min(720, sh - 80)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 10)}")
        self.minsize(720, 480)

        hdr = tk.Frame(self, bg=C["BG"], padx=18, pady=12)
        hdr.pack(fill="x")
        tk.Label(hdr, text="🧭 Mon premier automate en 3 clics", bg=C["BG"], fg=C["ACC"], font=A.FONT_TITLE).pack(anchor="w")
        tk.Label(hdr, text="Pas besoin d'être un expert : suis les 3 étapes, à ton rythme. Rien ne se déclenche "
                           "tant que tu n'as pas décidé d'allumer un automate.",
                 bg=C["BG"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=w - 60, justify="left").pack(anchor="w")

        foot = tk.Frame(self, bg=C["BG"], padx=18, pady=10)
        foot.pack(fill="x", side="bottom")
        A.mk_btn(foot, "🔄 Revérifier l'état", self._refresh, style="ghost").pack(side="left")
        A.mk_btn(foot, "Fermer", self.destroy, style="normal", big=True).pack(side="right")

        wrap = tk.Frame(self, bg=C["BG"])
        wrap.pack(fill="both", expand=True, padx=18)
        cv = tk.Canvas(wrap, bg=C["BG"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(cv, bg=C["BG"])
        win = cv.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        self.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        self._guide_w = w
        self._refresh()

    def _step(self, num: str, titre: str, texte: str, etat: str, ok: Optional[bool]) -> tk.Frame:
        C, A = self.C, self.A
        card = tk.Frame(self.body, bg=C["CARD"], highlightthickness=1, highlightbackground=C["LINE"], padx=14, pady=10)
        card.pack(fill="x", pady=(0, 10), padx=(0, 6))
        top = tk.Frame(card, bg=C["CARD"])
        top.pack(fill="x")
        tk.Label(top, text=num, bg="#1f4f7a", fg="#ffffff", font=("Segoe UI", 16, "bold"), width=3, pady=4).pack(side="left", padx=(0, 12))
        tk.Label(top, text=titre, bg=C["CARD"], fg=C["ACC2"], font=("Segoe UI", 13, "bold"), anchor="w").pack(side="left")
        tk.Label(card, text=texte, bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=self._guide_w - 110,
                 justify="left", anchor="w").pack(anchor="w", pady=(6, 4))
        if etat:
            col = C["OK"] if ok else C["ACC2"]
            tk.Label(card, text=etat, bg=C["CARD"], fg=col, font=A.FONT_BOLD, wraplength=self._guide_w - 110,
                     justify="left", anchor="w").pack(anchor="w", pady=(2, 4))
        row = tk.Frame(card, bg=C["CARD"])
        row.pack(fill="x", pady=(4, 0))
        return row

    def _refresh(self) -> None:
        C = self.C
        for wdg in self.body.winfo_children():
            wdg.destroy()
        cfg = read_config()
        rules = [r for r in (cfg.get("regles") or []) if isinstance(r, dict)]
        on = [r for r in rules if r.get("actif")]
        paused = bool(cfg.get("pause_globale"))
        dossiers = [d for d in (cfg.get("dossiers") or []) if isinstance(d, dict)]
        d_on = [d for d in dossiers if d.get("actif")]
        running = engine_running()

        r1 = self._step("1", "Choisir un exemple ou créer un automate",
                        "Ouvre « ✨ Exemples prêts » et ajoute un exemple qui te plaît (il est ajouté ÉTEINT), "
                        "ou crée le tien avec « ➕ Nouvel automate ». Pour une carte Arduino / ESP, l'atelier "
                        "« 🔌 Mes cartes » te donne le croquis, le schéma de branchement et le Simulateur.",
                        f"{'✅' if rules else '⏳'} Tu as {len(rules)} automate(s) dans ta liste, dont {len(on)} allumé(s).",
                        bool(rules))
        self.fu.btn(r1, "✨ Ouvrir les exemples prêts", lambda: self.fu.open_exemples(), style="accent").pack(side="left", padx=(0, 8))
        self.fu.btn(r1, "➕ Nouvel automate", lambda: self.fu.new_automate(), style="normal").pack(side="left", padx=(0, 8))
        self.fu.btn(r1, "🔌 Mes cartes Arduino / ESP", lambda: self.fu.open_arduino_studio("sketches"), style="normal").pack(side="left")

        r2 = self._step("2", "Tester à blanc ou simuler",
                        "Sur la carte d'un automate, clique « ⋯ Plus » puis « 🧪 Tester à blanc » : tu vois ce qu'il "
                        "ferait, sans rien toucher. Pour une carte, le Simulateur envoie un faux signal "
                        "(ex. humidite_sol=22) et montre quels automates correspondraient.",
                        "🧪 Le test à blanc et le Simulateur ne déplacent rien et n'envoient aucune commande.", True)
        self.fu.btn(r2, "🧪 Ouvrir le Simulateur", lambda: self.fu.open_arduino_studio("sim"), style="ok").pack(side="left", padx=(0, 8))
        self.fu.btn(r2, "📈 Voir la courbe en direct", lambda: self.fu.open_arduino_studio("courbe"), style="normal").pack(side="left")

        e_rules = "✅ au moins un automate est allumé" if on else "⏳ aucun automate n'est encore allumé"
        e_d = "✅ au moins un dossier est surveillé" if d_on else "⏳ tous les dossiers sont en pause (bouton « ▶ Activer ce dossier » sur la carte)"
        e_v = "⏳ la veille automatique est EN PAUSE" if paused else "✅ la veille automatique est ACTIVE"
        e_m = "✅ le moteur d'arrière-plan est en marche" if running else "⏳ le moteur d'arrière-plan est arrêté (page Accueil)"
        all_ok = bool(on) and bool(d_on) and not paused and running
        r3 = self._step("3", "Activer le dossier et la veille quand tu es prêt",
                        "Quand le test te plaît : allume l'automate avec son interrupteur « ❙❙ ÉTEINT », active son "
                        "dossier avec « ▶ Activer ce dossier » (sur la carte ou dans ✏️ Modifier), puis rends la "
                        "veille automatique ACTIVE avec le bouton ▶️ Activer du bandeau. Chaque étape te demande confirmation.",
                        "\n".join([e_rules, e_d, e_v, e_m]), all_ok)
        self.fu.btn(r3, "⚡ Voir mes automates", self.destroy, style="normal").pack(side="left")


class ExemplesDialog(tk.Toplevel):
    """Galerie « ✨ Exemples prêts » : 10 exemples concrets, installés ÉTEINTS en 1 clic."""

    def __init__(self, fu: Fusion) -> None:
        super().__init__(fu.app)
        self.fu = fu
        C, A = fu.C, fu.A
        self.C, self.A = C, A
        self.title("✨ Exemples prêts")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1080, sw - 40), min(760, sh - 70)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 10)}")
        self.minsize(760, 480)
        self.resizable(True, True)

        hdr = tk.Frame(self, bg=C["BG"], padx=18, pady=10)
        hdr.pack(fill="x")
        tk.Label(hdr, text="✨ Exemples prêts à installer", bg=C["BG"], fg=C["ACC"], font=A.FONT_TITLE).pack(anchor="w")
        tk.Label(hdr, text="Des automates concrets qui fonctionnent pour de vrai. Ils sont toujours ajoutés ÉTEINTS : "
                          "essaie-les d'abord (simulation ou test à blanc), puis allume-les quand tu veux.",
                 bg=C["BG"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=w - 60, justify="left").pack(anchor="w")

        foot = tk.Frame(self, bg=C["BG"], padx=18, pady=10)
        foot.pack(fill="x", side="bottom")
        self.lbl_msg = tk.Label(foot, text="", bg=C["BG"], fg=C["OK"], font=A.FONT_BODY, wraplength=w - 220,
                                justify="left", anchor="w")
        self.lbl_msg.pack(side="left", fill="x", expand=True)
        A.mk_btn(foot, "Fermer", self.destroy, style="normal", big=True).pack(side="right")

        wrap = tk.Frame(self, bg=C["BG"])
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 4))
        cv = tk.Canvas(wrap, bg=C["BG"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(cv, bg=C["BG"])
        win = cv.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        self.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        self._cv = cv
        self._render()
        self.after_idle(lambda: cv.yview_moveto(0))

    def _render(self) -> None:
        C, A = self.C, self.A
        for wdg in self.body.winfo_children():
            wdg.destroy()
        cfg = read_config()
        wl = 900
        for ex in example_catalog():
            vedette = bool(ex.get("vedette"))
            card = tk.Frame(self.body, bg=C["CARD"], highlightthickness=2 if vedette else 1,
                            highlightbackground="#3fbf72" if vedette else C["LINE"], padx=14, pady=10)
            card.pack(fill="x", pady=(0, 10), padx=(0, 6))
            installed = bool(example_rule_ids(cfg, ex["id"]))
            titre = ex["titre"] + ("   ⭐ vedette" if vedette else "") + ("   ✅ déjà dans ta liste" if installed else "")
            tk.Label(card, text=titre, bg=C["CARD"], fg="#7ee2a0" if vedette else C["ACC2"],
                     font=("Segoe UI", 13, "bold"), anchor="w").pack(anchor="w")
            for lab, key, col in (("Ce que ça fait : ", "fait", C["TEXT"]),
                                  ("Comment le tester tout de suite : ", "tester", C["TEXT"]),
                                  ("Matériel / prérequis : ", "materiel", C["DIM"])):
                tk.Label(card, text=lab + ex[key], bg=C["CARD"], fg=col, font=A.FONT_BODY,
                         wraplength=wl, justify="left", anchor="w").pack(anchor="w", pady=(3, 0))
            brow = tk.Frame(card, bg=C["CARD"])
            brow.pack(fill="x", pady=(8, 0))
            btns: List[tk.Widget] = []
            btns.append(self.fu.btn(brow, "✅ Déjà ajouté (éteint ou non)" if installed else "➕ Ajouter la règle (éteinte)",
                                   lambda eid=ex["id"]: self._install(eid), style="accent" if not installed else "ghost",
                                   tip="Ajoute cet exemple à ta liste d'automates, toujours ÉTEINT. Rien ne se lance tout seul."))
            if ex["id"] == "jardin":
                btns.append(self.fu.btn(brow, "🧪 Simuler sol sec (humidite_sol=22)",
                                       lambda: self._simulate("usb", "COM3", "humidite_sol=22"), style="ok",
                                       tip="Ouvre le Simulateur et vérifie tout de suite que la règle du jardin correspond à un sol sec."))
                btns.append(self.fu.btn(brow, "💧 Sol humide (humidite_sol=68)",
                                       lambda: self._simulate("usb", "COM3", "humidite_sol=68"), style="ghost",
                                       tip="Vérifie qu'un sol humide ne déclenche PAS l'alerte."))
                btns.append(self.fu.btn(brow, "📄 Voir le croquis Arduino", lambda: self._sketch("jardin_usb"), style="normal",
                                       tip="Ouvre le croquis padawan_jardin_intelligent_usb.ino, prêt à copier dans l'IDE Arduino."))
            elif ex["id"] == "porte":
                btns.append(self.fu.btn(brow, "🧪 Simuler porte=ouverte",
                                       lambda: self._simulate("usb", "COM3", "porte=ouverte"), style="ok",
                                       tip="Ouvre le Simulateur avec porte=ouverte et vérifie l'alerte."))
                btns.append(self.fu.btn(brow, "🚪 Porte fermée (porte=fermee)",
                                       lambda: self._simulate("usb", "COM3", "porte=fermee"), style="ghost",
                                       tip="Vérifie qu'une porte fermée ne déclenche PAS l'alerte."))
                btns.append(self.fu.btn(brow, "📄 Voir le croquis Arduino", lambda: self._sketch("porte_usb"), style="normal",
                                       tip="Ouvre le croquis padawan_porte_congelateur_usb.ino et son schéma de branchement."))
            elif ex["id"] == "lumiere":
                btns.append(self.fu.btn(brow, "🧪 Simuler mouvement=1",
                                       lambda: self._simulate("usb", "COM3", "mouvement=1"), style="ok",
                                       tip="Ouvre le Simulateur avec mouvement=1 et vérifie la règle."))
                btns.append(self.fu.btn(brow, "🌑 Simuler lumiere=18",
                                       lambda: self._simulate("usb", "COM3", "lumiere=18"), style="ok",
                                       tip="Ouvre le Simulateur avec lumiere=18 (noirceur) et vérifie la règle."))
                btns.append(self.fu.btn(brow, "☀️ lumiere=75 (jour)",
                                       lambda: self._simulate("usb", "COM3", "lumiere=75"), style="ghost",
                                       tip="Vérifie qu'en plein jour la règle de noirceur ne correspond pas."))
                btns.append(self.fu.btn(brow, "📄 Voir le croquis Arduino", lambda: self._sketch("mouvement_usb"), style="normal",
                                       tip="Ouvre le croquis padawan_mouvement_lumiere_usb.ino et son schéma de branchement."))
            elif ex["id"] == "bouton":
                btns.append(self.fu.btn(brow, "🧪 Simuler bouton=1",
                                       lambda: self._simulate("usb", "COM3", "bouton=1"), style="ok",
                                       tip="Ouvre le Simulateur avec bouton=1 et vérifie l'automate du gros bouton."))
                btns.append(self.fu.btn(brow, "📄 Voir le croquis Arduino", lambda: self._sketch("bouton_usb"), style="normal",
                                       tip="Ouvre le croquis padawan_bouton_usb.ino et son schéma de branchement."))
            elif ex["id"] == "surchauffe":
                btns.append(self.fu.btn(brow, "🧪 Simuler temperature=35",
                                       lambda: self._simulate("usb", "COM3", "temperature=35"), style="ok",
                                       tip="Ouvre le Simulateur avec temperature=35 et vérifie l'alerte."))
                btns.append(self.fu.btn(brow, "📶 Simuler en Wi-Fi (35)",
                                       lambda: self._simulate("wifi", "padawan/serre/temperature", "35"), style="ghost",
                                       tip="Même essai, mais comme si la carte envoyait par Wi-Fi (MQTT)."))
            else:
                btns.append(self.fu.btn(brow, "🧪 Tester à blanc", lambda eid=ex["id"]: self._dry(eid), style="ok",
                                       tip="Ajoute l'exemple s'il n'est pas encore là (éteint), puis montre ce qu'il ferait sans rien toucher."))
            self._flow_buttons(brow, btns)

    def _flow_buttons(self, holder: tk.Frame, btns: List[tk.Widget]) -> None:
        """Place les boutons en grille et passe à la ligne suivante s'il manque de place (150 % DPI)."""
        def arrange(_e=None) -> None:
            try:
                avail = holder.winfo_width()
                if avail <= 1:
                    avail = 980
                row = col = x = 0
                for b in btns:
                    bw = b.winfo_reqwidth() + 8
                    if col > 0 and x + bw > avail:
                        row += 1
                        col = 0
                        x = 0
                    b.grid(row=row, column=col, sticky="w", padx=(0, 8), pady=(0, 6))
                    col += 1
                    x += bw
            except Exception:
                pass
        holder.bind("<Configure>", arrange)
        holder.after_idle(arrange)

    def _install(self, eid: str, quiet: bool = False) -> List[str]:
        cfg = read_config()
        if not cfg:
            self.lbl_msg.configure(text="Configuration introuvable.", fg=self.C["WARN"])
            return []
        added, msg = install_example_in_config(cfg, eid)
        if added:
            try:
                write_config(cfg)
                for r in added:
                    self.fu.M.log_event("INFO", f"Exemple prêt ajouté ÉTEINT : {r['nom']} [{r['id']}]")
            except Exception as ex:
                self.lbl_msg.configure(text=f"Impossible d'enregistrer : {ex}", fg=self.C["WARN"])
                return []
            if not quiet:
                noms = " ; ".join(r["nom"] for r in added)
                self.lbl_msg.configure(text=f"✅ Ajouté ÉTEINT : {noms}. Tu peux l'essayer, puis l'allumer quand tu veux.",
                                       fg=self.C["OK"])
            self.fu.refresh_automates()
            try:
                self.fu.refresh_home()
            except Exception:
                pass
        elif not quiet:
            self.lbl_msg.configure(text=msg, fg=self.C["ACC2"])
        self._render()
        return example_rule_ids(read_config(), eid)

    def _dry(self, eid: str) -> None:
        ids = example_rule_ids(read_config(), eid) or self._install(eid, quiet=True)
        if not ids:
            return
        AutomateDryRunDialog(self.fu, ids[0])

    def _simulate(self, src: str, tgt: str, msg: str) -> Dict[str, Any]:
        dlg = ArduinoStudioDialog(self.fu, initial_tab="sim")
        dlg._sim_preset(src, tgt, msg)
        return dlg.run_simulation()

    def _sketch(self, sid: str) -> None:
        dlg = ArduinoStudioDialog(self.fu, initial_tab="sketches")
        dlg.select_sketch(sid)


# ================================================================ test à blanc (« 🧪 Tester à blanc »)
class AutomateDryRunDialog(tk.Toplevel):
    def __init__(self, fu: Fusion, rid: str) -> None:
        super().__init__(fu.app)
        C, A = fu.C, fu.A
        cfg = read_config()
        rule = next((r for r in (cfg.get("regles") or []) if isinstance(r, dict) and r.get("id") == rid), None)
        if rule is None:
            messagebox.showinfo("Tester à blanc", "Cet automate est introuvable.", parent=fu.app)
            self.destroy()
            return
        routines = list(fu.app.store.routines)
        res = dry_run_rule(rule, cfg, routines)

        nom = str(rule.get("nom") or rid)
        self.title(f"🧪 Tester à blanc — {nom}")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        self.geometry("780x580")
        try:
            self.grab_set()
        except Exception:
            pass

        tk.Label(self, text=f"🧪 Test à blanc : {nom}", bg=C["BG"], fg=C["ACC"], font=A.FONT_TITLE,
                 wraplength=740, justify="left").pack(anchor="w", padx=18, pady=(14, 4))
        ban = tk.Label(
            self,
            text="✅ Simulation sans risque : aucun fichier n'a été déplacé, copié, supprimé ni exécuté.",
            bg="#122b1e", fg=C["OK"], font=A.FONT_BOLD, padx=12, pady=8, anchor="w",
        )
        ban.pack(fill="x", padx=18, pady=(0, 10))

        info = tk.Frame(self, bg=C["PANEL"], highlightthickness=1, highlightbackground=C["LINE"], padx=14, pady=10)
        info.pack(fill="x", padx=18, pady=(0, 10))
        tk.Label(info, text=f"QUAND : {res['trigger_desc']}", bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BOLD,
                 wraplength=720, justify="left").pack(anchor="w")
        tk.Label(info, text=f"FAIT (en réel) : {res['actions_desc']}", bg=C["PANEL"], fg=C["DIM"], font=A.FONT_BODY,
                 wraplength=720, justify="left").pack(anchor="w", pady=(2, 0))
        for n in res.get("notes") or []:
            tk.Label(info, text=n, bg=C["PANEL"], fg=C["ACC2"], font=A.FONT_SM,
                     wraplength=720, justify="left").pack(anchor="w", pady=(3, 0))

        txt = tk.Text(self, bg=C["DEEP"], fg=C["TEXT"], font=A.FONT_BODY, relief="flat", padx=12, pady=10)
        txt.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        lines_out: List[str] = []
        if res["kind"] == "fichier":
            if res["folders"]:
                lines_out.append("Dossiers vérifiés :")
                for fi in res["folders"]:
                    lines_out.append(f"  • {fi}")
                lines_out.append("")
            trunc = " (limite de 200 fichiers atteinte)" if res["truncated"] else ""
            lines_out.append(f"Fichiers analysés : {res['scanned']}{trunc}")
            lines_out.append(f"Fichiers qui correspondraient : {res['match_count']}")
            lines_out.append("")
            if res["matches"]:
                lines_out.append(f"Exemples (jusqu'à {len(res['matches'])} affichés) :")
                for fn, fp, sz in res["matches"]:
                    kb = f"{sz / 1024:.1f} Ko" if sz >= 1024 else f"{sz} o"
                    prev = preview_destination(rule, fp)
                    lines_out.append(f"  • {fn}  ({kb})  —  {os.path.dirname(fp)}" + (f"\n        → {prev}" if prev else ""))
            else:
                lines_out.append("Aucun fichier ne correspond actuellement dans les dossiers vérifiés.")
        else:
            lines_out.append("Cet automate ne surveille pas un dossier : il attend un signal ou une heure.")
            lines_out.append(f"Condition de déclenchement : {res['trigger_desc']}")
            lines_out.append(f"Action qui serait lancée : {res['actions_desc']}")
            lines_out.append("")
            lines_out.append("Aucun message n'a été envoyé et aucune routine n'a été lancée.")

        txt.insert("1.0", "\n".join(lines_out))
        txt.configure(state="disabled")

        foot = tk.Frame(self, bg=C["BG"])
        foot.pack(fill="x", padx=18, pady=(0, 14))
        A.mk_btn(foot, "Fermer", self.destroy, style="normal", big=True).pack(side="right")
# ============================================================= atelier Arduino / ESP (COM & Wi-Fi)
FONT_MONO = ("Consolas", 10)
BAUD_RATES = ("9600", "19200", "38400", "57600", "115200")

_SIGNAL_ICONS = (
    ("temp", "🌡️"),
    ("humid", "💧"),
    ("eau", "💧"),
    ("niveau", "📏"),
    ("bouton", "🔘"),
    ("btn", "🔘"),
    ("porte", "🚪"),
    ("garage", "🚪"),
    ("lampe", "💡"),
    ("relais", "💡"),
    ("led", "💡"),
    ("lum", "💡"),
    ("mouvement", "🏃"),
    ("pir", "🏃"),
    ("alarme", "🚨"),
)


def _signal_icon(chose: str) -> str:
    low = (chose or "").lower()
    for key, ico in _SIGNAL_ICONS:
        if key in low:
            return ico
    return "📡"


def _strip_accents(s: str) -> str:
    import unicodedata
    nk = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in nk if not unicodedata.combining(ch))


def parse_arduino_line(line: str) -> Dict[str, Any]:
    """Interprète une ligne série/MQTT au format chose=valeur (ou chose:valeur), ou texte libre."""
    raw = (line or "").replace("\r", "").replace("\n", "").strip()
    if not raw:
        return {"raw": "", "kind": "empty", "chose": "", "chose_clean": "", "valeur": "", "pretty": ""}
    m = re.match(r"^\s*([^\s=:]{1,40})\s*[=:]\s*(.*)$", raw)
    if m:
        k_raw = m.group(1).strip()
        val = m.group(2).strip()
        k_ascii = _strip_accents(k_raw).lower()
        k_clean = re.sub(r"[^a-z0-9_\-/]", "", k_ascii)
        if k_clean and re.search(r"[a-z0-9]", k_clean):
            ico = _signal_icon(k_clean)
            shown_val = val if val != "" else "(vide)"
            return {
                "raw": raw,
                "kind": "kv",
                "chose": k_raw.lower(),
                "chose_clean": k_clean,
                "valeur": val,
                "pretty": f"{ico} Signal « {k_raw.lower()} » = {shown_val}",
            }
    return {
        "raw": raw,
        "kind": "text",
        "chose": "",
        "chose_clean": "",
        "valeur": raw,
        "pretty": f"💬 Texte libre : {raw}",
    }


def list_serial_ports() -> List[Dict[str, str]]:
    """Liste les ports COM disponibles via pyserial (liste vide si pyserial absent)."""
    out: List[Dict[str, str]] = []
    try:
        from serial.tools import list_ports  # type: ignore
        for p in sorted(list_ports.comports(), key=lambda x: str(x.device or "")):
            dev = str(p.device or "").strip()
            if not dev:
                continue
            desc = str(p.description or "").strip()
            if desc.lower() == dev.lower() or not desc:
                label = dev
            else:
                label = f"{dev} — {desc}"
            out.append({
                "port": dev,
                "desc": desc,
                "hwid": str(p.hwid or ""),
                "label": label,
            })
    except Exception:
        pass
    return out


def simulate_arduino_signal(
    cfg: Dict[str, Any],
    source: str,
    target: str,
    raw_message: str,
) -> Dict[str, Any]:
    """
    Simule la réception d'un message USB (COM) ou Wi-Fi (MQTT) sur les vraies règles
    de facteur_config.json — 100 % à blanc, sans rien déclencher ni enregistrer.
    """
    src = "wifi" if str(source).strip().lower() == "wifi" else "usb"
    tgt = (target or "").strip()
    parsed = parse_arduino_line(raw_message)

    try:
        import facteur_automates as fa  # type: ignore
    except Exception:
        fa = None

    def _clean(s: str) -> str:
        if fa is not None:
            return fa.clean_part(s)
        return re.sub(r"[^a-z0-9_\-]", "", _strip_accents(s).lower())

    def _trigger_of(rule: Dict[str, Any]) -> Dict[str, Any]:
        if fa is not None:
            return fa.trigger_of(rule)
        t = rule.get("declencheur")
        return t if isinstance(t, dict) and t.get("type") else {"type": "fichier"}

    def _topic_matches(sub: str, topic: str) -> bool:
        if fa is not None:
            return fa.topic_matches(sub, topic)
        return sub == "#" or sub == topic

    def _filtre_ok(f: str, msg: str) -> Tuple[bool, str]:
        if fa is not None:
            return fa.filtre_ok(f, msg)
        if not f:
            return True, "✓ toute valeur acceptée"
        return (f.lower() in (msg or "").lower()), f"filtre {f}"

    def _is_prot(topic: str) -> bool:
        prot = list(((cfg.get("automates") or {}).get("sujets_proteges")) or [])
        if "buggy/#" not in prot:
            prot.append("buggy/#")
        if fa is not None:
            return bool(fa.protected(topic, prot))
        return topic.lower().startswith("buggy/") or topic.lower() == "buggy"

    blocked_protected = False
    alerts: List[str] = []
    paused = bool(cfg.get("pause_globale"))

    if src == "usb":
        port = tgt or "COM3"
        ev = {
            "source": "usb",
            "port": port,
            "carte": port,
            "chose": parsed["chose_clean"] or parsed["chose"],
            "message": parsed["valeur"],
            "ligne": parsed["raw"],
        }
        display_target = port
    else:
        topic = tgt or "padawan/atelier/signal"
        if "/" not in topic and parsed["chose_clean"]:
            topic = f"padawan/{_clean(topic) or 'carte'}/{parsed['chose_clean']}"
        carte, chose_t = ("", "")
        if fa is not None:
            carte, chose_t = fa.topic_parts(topic)
        payload = parsed["valeur"] if parsed["kind"] == "kv" else parsed["raw"]
        ev = {
            "source": "wifi",
            "sujet": topic,
            "carte": carte or topic,
            "chose": chose_t or parsed["chose_clean"],
            "message": payload,
            "ligne": parsed["raw"],
        }
        display_target = topic
        if _is_prot(topic):
            blocked_protected = True
            alerts.append(
                f"🔒 Canal protégé ({topic}) : la télécommande buggy/# est bloquée par sécurité. "
                "Aucun automate ne peut réagir à ce canal."
            )

    if paused:
        alerts.append(
            "⏸️ La veille automatique est EN PAUSE : même les automates qui correspondent "
            "n'exécuteraient rien tant que la veille reste en pause."
        )

    rules = [r for r in (cfg.get("regles") or []) if isinstance(r, dict)]
    matched: List[Dict[str, Any]] = []
    unmatched: List[Dict[str, Any]] = []

    for rule in rules:
        t = _trigger_of(rule)
        ttype = str(t.get("type") or "fichier")
        nom = str(rule.get("nom") or rule.get("id") or "Automate")
        rid = str(rule.get("id") or "")
        actif = bool(rule.get("actif"))
        reasons: List[str] = []
        ok = False

        if blocked_protected:
            reasons.append("🔒 Bloqué : canal protégé (buggy/#)")
        elif ttype != ev["source"]:
            labels = {"fichier": "fichier", "heure": "horaire", "usb": "carte USB", "wifi": "carte Wi-Fi"}
            reasons.append(f"✗ autre déclencheur ({labels.get(ttype, ttype)})")
        elif ttype == "wifi":
            sub = str(t.get("sujet") or "#")
            if not _topic_matches(sub, str(ev.get("sujet") or "")):
                reasons.append(f"✗ canal {ev.get('sujet')} ≠ {sub}")
            else:
                reasons.append(f"✓ canal {ev.get('sujet')}")
                f_ok, f_why = _filtre_ok(str(t.get("filtre") or ""), str(ev.get("message") or ""))
                reasons.append(f_why)
                ok = f_ok
        elif ttype == "usb":
            want_port = str(t.get("port") or "").strip()
            got_port = str(ev.get("port") or "").strip()
            if want_port and want_port.upper() != got_port.upper():
                reasons.append(f"✗ port {got_port} ≠ {want_port}")
            else:
                want_chose = _clean(str(t.get("chose") or ""))
                got_chose = _clean(str(ev.get("chose") or ""))
                if want_chose and want_chose != got_chose:
                    reasons.append(
                        f"✗ signal « {got_chose or ev.get('ligne')} » ≠ « {want_chose} »"
                    )
                else:
                    reasons.append(
                        f"✓ port {got_port}" + (f", signal « {want_chose} »" if want_chose else "")
                    )
                    f_ok, f_why = _filtre_ok(str(t.get("filtre") or ""), str(ev.get("message") or ""))
                    reasons.append(f_why)
                    ok = f_ok

        item = {
            "id": rid,
            "nom": nom,
            "actif": actif,
            "trigger_type": ttype,
            "matched": ok,
            "would_fire_now": bool(ok and actif and not paused and not blocked_protected),
            "reasons": reasons,
            "actions_desc": describe_actions(rule, []),
        }
        if ok:
            matched.append(item)
        else:
            unmatched.append(item)

    return {
        "source": src,
        "target": display_target,
        "parsed": parsed,
        "event": ev,
        "paused": paused,
        "blocked_protected": blocked_protected,
        "alerts": alerts,
        "matched": matched,
        "unmatched": unmatched,
        "total_rules": len(rules),
    }


class SerialMonitorWorker:
    """Thread daemon non bloquant pour lire et écrire sur un port série (COM ou loop://)."""

    def __init__(
        self,
        port: str,
        baud: int,
        on_line,
        on_status,
        timeout: float = 0.25,
    ) -> None:
        self.port = str(port or "").strip()
        self.baud = int(baud or 9600)
        self.on_line = on_line
        self.on_status = on_status
        self.timeout = float(timeout)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._ser = None
        self._thread: Optional[threading.Thread] = None

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def start(self) -> Tuple[bool, str]:
        if self.is_running():
            return True, "Déjà en écoute."
        try:
            import serial  # type: ignore
        except Exception:
            msg = "Le module pyserial n'est pas installé sur cet ordinateur."
            self.on_status("error", msg)
            return False, msg
        if not self.port:
            msg = "Choisis d'abord un port COM dans la liste."
            self.on_status("error", msg)
            return False, msg
        try:
            if "://" in self.port:
                ser = serial.serial_for_url(self.port, baudrate=self.baud, timeout=self.timeout)
            else:
                ser = serial.Serial(self.port, baudrate=self.baud, timeout=self.timeout)
        except Exception as ex:
            low = str(ex).lower()
            if "permission" in low or "access" in low or "accès" in low or "busy" in low:
                msg = (
                    f"Le port {self.port} est déjà utilisé par un autre programme "
                    "(par exemple l'IDE Arduino ou Facteur). Ferme l'autre moniteur et réessaie."
                )
            elif "filenotfound" in low or "cannot find" in low or "introuvable" in low:
                msg = f"Le port {self.port} n'est plus branché. Vérifie le câble USB puis clique sur Actualiser."
            else:
                msg = f"Impossible d'ouvrir {self.port} ({ex}). Aucune carte Arduino ne répond sur ce port."
            self.on_status("error", msg)
            return False, msg

        self._ser = ser
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"SerialMon-{self.port}", daemon=True)
        self._thread.start()
        self.on_status("connected", f"En écoute sur {self.port} à {self.baud} bauds.")
        return True, f"En écoute sur {self.port}."

    def _run(self) -> None:
        ser = self._ser
        try:
            while not self._stop.is_set() and ser is not None:
                try:
                    raw = ser.readline()
                except Exception as ex:
                    if not self._stop.is_set():
                        self.on_status("disconnected", f"Carte débranchée sur {self.port} ({ex}).")
                    break
                if not raw:
                    continue
                try:
                    line = raw.decode("utf-8", errors="replace").strip()
                except Exception:
                    line = repr(raw)
                if line:
                    try:
                        self.on_line(line)
                    except Exception:
                        pass
        finally:
            self._close_ser()
            if self._stop.is_set():
                try:
                    self.on_status("stopped", f"Écoute arrêtée sur {self.port}.")
                except Exception:
                    pass

    def send(self, text: str) -> Tuple[bool, str]:
        data = ((text or "").rstrip("\r\n") + "\n").encode("utf-8")
        with self._lock:
            ser = self._ser
            if ser is None or self._stop.is_set():
                return False, "Aucun port connecté."
            try:
                ser.write(data)
                try:
                    ser.flush()
                except Exception:
                    pass
                return True, f"Envoyé : {text.strip()}"
            except Exception as ex:
                return False, f"Échec d'envoi : {ex}"

    def _close_ser(self) -> None:
        with self._lock:
            ser = self._ser
            self._ser = None
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass

    def stop(self, join_timeout: float = 1.0) -> None:
        self._stop.set()
        self._close_ser()
        th = self._thread
        if th is not None and th.is_alive() and th is not threading.current_thread():
            try:
                th.join(timeout=join_timeout)
            except Exception:
                pass


ARDUINO_SKETCHES: List[Dict[str, str]] = [
    {
        "id": "jardin_usb",
        "title": "🌱 Jardin intelligent (humidité du sol + pompe, USB)",
        "filename": "padawan_jardin_intelligent_usb.ino",
        "summary": "Lit un capteur d'humidité du sol capacitif (A0, moyenne lissée), envoie « humidite_sol=XX » toutes les 2 secondes sur USB, et peut commander une pompe 5 V par relais (D7) avec arrêt automatique après 10 s.",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — 🌱 Jardin intelligent (USB, 9600 bauds)\n"
            "//\n"
            "// Ce que fait ce croquis :\n"
            "//   * lit un capteur d'humidité du sol capacitif sur A0 (moyenne lissée de 10 lectures) ;\n"
            "//   * transforme la lecture en pourcentage 0 % (sec) à 100 % (très humide) ;\n"
            "//   * envoie « humidite_sol=XX » au PC toutes les 2 secondes par le câble USB ;\n"
            "//   * peut commander une petite pompe 5 V par un module relais sur D7,\n"
            "//     avec une sécurité anti-inondation : la pompe s'arrête seule après 10 s maximum.\n"
            "//\n"
            "// BRANCHEMENT SIMPLE (Arduino Uno / Nano, ou ESP32 avec A0 = GPIO36) :\n"
            "//   Capteur d'humidité capacitif :  VCC -> 5V (ou 3.3V)   GND -> GND   AOUT -> A0\n"
            "//   Module relais (pompe 5 V)   :  VCC -> 5V   GND -> GND   IN -> D7\n"
            "//                                  la pompe 5 V passe par les bornes COM / NO du relais\n"
            "//                                  (alimentation séparée conseillée pour la pompe).\n"
            "//   LED intégrée (D13)          :  allumée quand la pompe tourne.\n"
            "//\n"
            "// CALIBRATION (à faire une fois) :\n"
            "//   1) capteur dans l'air (sec)  : note la valeur brute affichée -> VALEUR_SEC\n"
            "//   2) capteur dans un verre d'eau (sans dépasser la ligne) -> VALEUR_HUMIDE\n"
            "//   Pour voir la valeur brute, envoie « brut=1 » depuis le Moniteur en direct.\n"
            "//\n"
            "// COMMANDES comprises depuis le PC (Moniteur en direct) :\n"
            "//   pompe=on   -> arrose, arrêt automatique après 10 s maximum\n"
            "//   pompe=off  -> arrête tout de suite\n"
            "//   brut=1     -> affiche aussi la lecture brute (pour calibrer)\n"
            "// ================================================================\n"
            "\n"
            "// ---- Calibration : ajuste ces 2 valeurs à TON capteur ----\n"
            "const int VALEUR_SEC    = 620;   // lecture brute quand le sol est sec\n"
            "const int VALEUR_HUMIDE = 280;   // lecture brute quand le sol est bien humide\n"
            "\n"
            "const int BROCHE_CAPTEUR = A0;\n"
            "const int BROCHE_RELAIS  = 7;    // D7 -> module relais de la pompe\n"
            "const int BROCHE_LED     = 13;   // LED intégrée\n"
            "const bool RELAIS_ACTIF_BAS = false; // mets true si ton module relais s'allume avec LOW\n"
            "\n"
            "const unsigned long DELAI_ENVOI_MS = 2000;   // envoi toutes les 2 secondes\n"
            "const unsigned long POMPE_MAX_MS   = 10000;  // sécurité : 10 secondes maximum d'arrosage\n"
            "const int NB_LECTURES = 10;                  // moyenne lissée\n"
            "\n"
            "unsigned long dernierEnvoi = 0;\n"
            "unsigned long debutPompe = 0;\n"
            "bool pompeEnMarche = false;\n"
            "bool montrerBrut = false;\n"
            "String tampon = \"\";\n"
            "\n"
            "void relais(bool actif) {\n"
            "  bool niveau = RELAIS_ACTIF_BAS ? !actif : actif;\n"
            "  digitalWrite(BROCHE_RELAIS, niveau ? HIGH : LOW);\n"
            "  digitalWrite(BROCHE_LED, actif ? HIGH : LOW);\n"
            "}\n"
            "\n"
            "void demarrerPompe() {\n"
            "  pompeEnMarche = true;\n"
            "  debutPompe = millis();\n"
            "  relais(true);\n"
            "  Serial.println(\"pompe=on\");\n"
            "}\n"
            "\n"
            "void arreterPompe(const char* raison) {\n"
            "  if (pompeEnMarche) {\n"
            "    pompeEnMarche = false;\n"
            "    relais(false);\n"
            "    Serial.print(\"pompe=off \");\n"
            "    Serial.println(raison);\n"
            "  } else {\n"
            "    relais(false);\n"
            "  }\n"
            "}\n"
            "\n"
            "int lireBrutMoyen() {\n"
            "  long somme = 0;\n"
            "  for (int i = 0; i < NB_LECTURES; i++) {\n"
            "    somme += analogRead(BROCHE_CAPTEUR);\n"
            "    delay(5);\n"
            "  }\n"
            "  return (int)(somme / NB_LECTURES);\n"
            "}\n"
            "\n"
            "int enPourcent(int brut) {\n"
            "  long pct = map(brut, VALEUR_SEC, VALEUR_HUMIDE, 0, 100);\n"
            "  if (pct < 0) pct = 0;\n"
            "  if (pct > 100) pct = 100;\n"
            "  return (int)pct;\n"
            "}\n"
            "\n"
            "void appliquerCommande(String ligne) {\n"
            "  ligne.trim();\n"
            "  ligne.toLowerCase();\n"
            "  if (ligne == \"pompe=on\" || ligne == \"pompe=1\") {\n"
            "    demarrerPompe();\n"
            "  } else if (ligne == \"pompe=off\" || ligne == \"pompe=0\") {\n"
            "    arreterPompe(\"(demande du PC)\");\n"
            "  } else if (ligne == \"brut=1\") {\n"
            "    montrerBrut = true;\n"
            "  } else if (ligne == \"brut=0\") {\n"
            "    montrerBrut = false;\n"
            "  } else if (ligne.length() > 0) {\n"
            "    Serial.print(\"inconnu=\");\n"
            "    Serial.println(ligne);\n"
            "  }\n"
            "}\n"
            "\n"
            "void setup() {\n"
            "  pinMode(BROCHE_RELAIS, OUTPUT);\n"
            "  pinMode(BROCHE_LED, OUTPUT);\n"
            "  relais(false);                 // pompe toujours arrêtée au démarrage\n"
            "  Serial.begin(9600);\n"
            "  delay(400);\n"
            "  Serial.println(\"statut=jardin_pret\");\n"
            "}\n"
            "\n"
            "void loop() {\n"
            "  // commandes venant du PC\n"
            "  while (Serial.available() > 0) {\n"
            "    char c = (char)Serial.read();\n"
            "    if (c == '\\n') {\n"
            "      appliquerCommande(tampon);\n"
            "      tampon = \"\";\n"
            "    } else if (c != '\\r') {\n"
            "      tampon += c;\n"
            "    }\n"
            "  }\n"
            "\n"
            "  // sécurité anti-inondation : arrêt automatique après 10 s\n"
            "  if (pompeEnMarche && (millis() - debutPompe >= POMPE_MAX_MS)) {\n"
            "    arreterPompe(\"(securite 10 s)\");\n"
            "  }\n"
            "\n"
            "  unsigned long maintenant = millis();\n"
            "  if (maintenant - dernierEnvoi >= DELAI_ENVOI_MS) {\n"
            "    dernierEnvoi = maintenant;\n"
            "    int brut = lireBrutMoyen();\n"
            "    int pct = enPourcent(brut);\n"
            "    Serial.print(\"humidite_sol=\");\n"
            "    Serial.println(pct);\n"
            "    if (montrerBrut) {\n"
            "      Serial.print(\"brut_sol=\");\n"
            "      Serial.println(brut);\n"
            "    }\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "id": "temp_usb",
        "title": "🌡️ Capteur de température (USB, 9600 bauds)",
        "filename": "padawan_temperature_usb.ino",
        "summary": "Lit une sonde analogique (ex. TMP36 sur A0) et envoie « temperature=23.5 » toutes les 5 secondes sur le port USB.",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — Capteur de température (USB, 9600 bauds)\n"
            "// Branchement simple (TMP36) : +5V, GND, et broche signal sur A0.\n"
            "// Format compris automatiquement : temperature=23.5\n"
            "// ================================================================\n"
            "const int BROCHE_SONDE = A0;\n"
            "const unsigned long DELAI_MS = 5000; // envoi aux 5 secondes\n"
            "unsigned long dernierEnvoi = 0;\n\n"
            "void setup() {\n"
            "  Serial.begin(9600);\n"
            "  delay(400);\n"
            "  Serial.println(\"statut=pret\");\n"
            "}\n\n"
            "void loop() {\n"
            "  unsigned long maintenant = millis();\n"
            "  if (maintenant - dernierEnvoi >= DELAI_MS) {\n"
            "    dernierEnvoi = maintenant;\n"
            "    int brut = analogRead(BROCHE_SONDE);\n"
            "    float volts = brut * (5.0 / 1023.0);\n"
            "    float celsius = (volts - 0.5) * 100.0; // formule TMP36\n"
            "    Serial.print(\"temperature=\");\n"
            "    Serial.println(celsius, 1);\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "id": "bouton_usb",
        "title": "🔘 Bouton poussoir (USB, 9600 bauds)",
        "filename": "padawan_bouton_usb.ino",
        "summary": "Détecte un clic sur un bouton (broche D2 vers GND) avec anti-rebond propre et envoie « bouton=1 » au PC.",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — Bouton poussoir avec anti-rebond (USB)\n"
            "// Branchement : un côté du bouton sur D2, l'autre sur GND.\n"
            "// Pas besoin de résistance externe : on utilise INPUT_PULLUP !\n"
            "// ================================================================\n"
            "const int BROCHE_BOUTON = 2;\n"
            "const unsigned long ANTI_REBOND_MS = 50;\n"
            "int dernierEtat = HIGH;\n"
            "int etatStable = HIGH;\n"
            "unsigned long dernierChangement = 0;\n\n"
            "void setup() {\n"
            "  pinMode(BROCHE_BOUTON, INPUT_PULLUP);\n"
            "  Serial.begin(9600);\n"
            "  delay(400);\n"
            "  Serial.println(\"statut=bouton_pret\");\n"
            "}\n\n"
            "void loop() {\n"
            "  int lecture = digitalRead(BROCHE_BOUTON);\n"
            "  if (lecture != dernierEtat) {\n"
            "    dernierChangement = millis();\n"
            "    dernierEtat = lecture;\n"
            "  }\n"
            "  if ((millis() - dernierChangement) > ANTI_REBOND_MS) {\n"
            "    if (lecture != etatStable) {\n"
            "      etatStable = lecture;\n"
            "      if (etatStable == LOW) {\n"
            "        // Bouton pesé !\n"
            "        Serial.println(\"bouton=1\");\n"
            "      }\n"
            "    }\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "id": "relais_usb",
        "title": "💡 Lampe / Relais commandé par le PC (USB)",
        "filename": "padawan_relais_usb.ino",
        "summary": "Écoute « lampe=on » ou « lampe=off » venant de Padawan, allume/éteint la broche D7 (et la LED) puis renvoie son état.",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — Lampe ou relais commandé par le PC\n"
            "// Branchement : module relais sur D7 (la LED intégrée suit aussi).\n"
            "// Envoie « lampe=on » ou « lampe=off » depuis le Moniteur en direct !\n"
            "// ================================================================\n"
            "const int BROCHE_RELAIS = 7;\n"
            "String tampon = \"\";\n\n"
            "void appliquerCommande(String ligne) {\n"
            "  ligne.trim();\n"
            "  ligne.toLowerCase();\n"
            "  if (ligne == \"lampe=on\" || ligne == \"lampe=1\") {\n"
            "    digitalWrite(BROCHE_RELAIS, HIGH);\n"
            "    digitalWrite(LED_BUILTIN, HIGH);\n"
            "    Serial.println(\"lampe=on\");\n"
            "  } else if (ligne == \"lampe=off\" || ligne == \"lampe=0\") {\n"
            "    digitalWrite(BROCHE_RELAIS, LOW);\n"
            "    digitalWrite(LED_BUILTIN, LOW);\n"
            "    Serial.println(\"lampe=off\");\n"
            "  } else if (ligne.length() > 0) {\n"
            "    Serial.print(\"inconnu=\");\n"
            "    Serial.println(ligne);\n"
            "  }\n"
            "}\n\n"
            "void setup() {\n"
            "  pinMode(BROCHE_RELAIS, OUTPUT);\n"
            "  pinMode(LED_BUILTIN, OUTPUT);\n"
            "  digitalWrite(BROCHE_RELAIS, LOW);\n"
            "  Serial.begin(9600);\n"
            "  delay(400);\n"
            "  Serial.println(\"lampe=off\");\n"
            "}\n\n"
            "void loop() {\n"
            "  while (Serial.available() > 0) {\n"
            "    char c = (char)Serial.read();\n"
            "    if (c == '\\n') {\n"
            "      appliquerCommande(tampon);\n"
            "      tampon = \"\";\n"
            "    } else if (c != '\\r') {\n"
            "      tampon += c;\n"
            "    }\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "id": "wifi_mqtt",
        "title": "📶 Capteur Wi-Fi / MQTT (ESP8266 / ESP32)",
        "filename": "padawan_capteur_wifi_mqtt.ino",
        "summary": "Envoie un signal vers la boîte aux lettres MQTT 10.0.0.28:1883 sur « padawan/atelier/temperature » (sans aucun mot de passe enregistré).",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — Capteur Wi-Fi MQTT (ESP8266 / ESP32)\n"
            "// Bibliothèque requise dans l'IDE Arduino : PubSubClient\n"
            "// IMPORTANT : remplace les 2 lignes Wi-Fi ci-dessous avant de téléverser.\n"
            "// Canal sécuritaire : padawan/... (NE JAMAIS utiliser buggy/# !)\n"
            "// ================================================================\n"
            "#if defined(ESP32)\n"
            "  #include <WiFi.h>\n"
            "#else\n"
            "  #include <ESP8266WiFi.h>\n"
            "#endif\n"
            "#include <PubSubClient.h>\n\n"
            "const char* WIFI_NOM    = \"REMPLACER_PAR_MON_WIFI\";\n"
            "const char* WIFI_MDP    = \"REMPLACER_PAR_MOT_DE_PASSE\";\n"
            "const char* MQTT_HOTE   = \"10.0.0.28\";\n"
            "const int   MQTT_PORT   = 1883;\n"
            "const char* MQTT_CANAL  = \"padawan/atelier/temperature\";\n\n"
            "WiFiClient clientReseau;\n"
            "PubSubClient mqtt(clientReseau);\n"
            "unsigned long dernierEnvoi = 0;\n\n"
            "void assurerConnexion() {\n"
            "  if (WiFi.status() != WL_CONNECTED) {\n"
            "    WiFi.begin(WIFI_NOM, WIFI_MDP);\n"
            "    while (WiFi.status() != WL_CONNECTED) {\n"
            "      delay(500);\n"
            "    }\n"
            "  }\n"
            "  while (!mqtt.connected()) {\n"
            "    if (mqtt.connect(\"padawan_esp_atelier\")) {\n"
            "      mqtt.publish(\"padawan/atelier/statut\", \"en_ligne\");\n"
            "    } else {\n"
            "      delay(2000);\n"
            "    }\n"
            "  }\n"
            "}\n\n"
            "void setup() {\n"
            "  Serial.begin(115200);\n"
            "  mqtt.setServer(MQTT_HOTE, MQTT_PORT);\n"
            "}\n\n"
            "void loop() {\n"
            "  assurerConnexion();\n"
            "  mqtt.loop();\n"
            "  if (millis() - dernierEnvoi >= 10000) { // aux 10 secondes\n"
            "    dernierEnvoi = millis();\n"
            "    float tempExemple = 22.5; // remplace par la lecture de ta sonde\n"
            "    char texte[16];\n"
            "    dtostrf(tempExemple, 4, 1, texte);\n"
            "    mqtt.publish(MQTT_CANAL, texte);\n"
            "    Serial.print(\"temperature=\");\n"
            "    Serial.println(texte);\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "id": "porte_usb",
        "title": "🚪 Porte / congélateur ouvert (USB)",
        "filename": "padawan_porte_congelateur_usb.ino",
        "summary": "Lit un contact magnétique (reed switch) sur D2 avec INPUT_PULLUP, envoie « porte=ouverte » / « porte=fermee » au PC, avec anti-rebond et rappel toutes les 30 s si la porte reste ouverte plus de 60 s. LED D13 allumée quand la porte est ouverte.",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — 🚪 Alerte porte / congélateur ouvert (USB, 9600 bauds)\n"
            "//\n"
            "// Ce que fait ce croquis :\n"
            "//   * lit un contact magnétique de porte (reed switch) sur D2 ;\n"
            "//   * envoie « porte=ouverte » au PC quand la porte s'ouvre, « porte=fermee » quand elle se ferme ;\n"
            "//   * anti-rebond de 80 ms pour éviter les faux signaux ;\n"
            "//   * si la porte reste ouverte plus de 60 secondes, il renvoie « porte=ouverte »\n"
            "//     toutes les 30 secondes (rappel) ;\n"
            "//   * la LED intégrée (D13) est allumée tant que la porte est ouverte.\n"
            "//\n"
            "// BRANCHEMENT SIMPLE (Arduino Uno / Nano) :\n"
            "//   Contact magnétique (reed switch) : un fil -> D2 , l'autre fil -> GND\n"
            "//   Pas de résistance externe : la résistance interne INPUT_PULLUP est utilisée.\n"
            "//   Porte FERMÉE = l'aimant colle au contact = contact fermé = LOW.\n"
            "//   Porte OUVERTE = l'aimant s'éloigne = contact ouvert = HIGH.\n"
            "// ================================================================\n"
            "\n"
            "const int BROCHE_PORTE = 2;     // D2 -> contact magnétique -> GND\n"
            "const int BROCHE_LED   = 13;    // LED intégrée\n"
            "\n"
            "const unsigned long ANTI_REBOND_MS = 80;\n"
            "const unsigned long DELAI_RAPPEL_MS = 60000;   // rappel après 60 s d'ouverture\n"
            "const unsigned long ENTRE_RAPPELS_MS = 30000;  // puis toutes les 30 s\n"
            "\n"
            "int dernierEtat = LOW;\n"
            "int etatStable = LOW;\n"
            "unsigned long dernierChangement = 0;\n"
            "unsigned long debutOuverture = 0;\n"
            "unsigned long dernierRappel = 0;\n"
            "\n"
            "void setup() {\n"
            "  pinMode(BROCHE_PORTE, INPUT_PULLUP);\n"
            "  pinMode(BROCHE_LED, OUTPUT);\n"
            "  digitalWrite(BROCHE_LED, LOW);\n"
            "  Serial.begin(9600);\n"
            "  delay(400);\n"
            "  etatStable = digitalRead(BROCHE_PORTE);\n"
            "  dernierEtat = etatStable;\n"
            "  Serial.println(\"statut=porte_prete\");\n"
            "  Serial.println(etatStable == HIGH ? \"porte=ouverte\" : \"porte=fermee\");\n"
            "}\n"
            "\n"
            "void loop() {\n"
            "  int lecture = digitalRead(BROCHE_PORTE);\n"
            "  if (lecture != dernierEtat) {\n"
            "    dernierChangement = millis();\n"
            "    dernierEtat = lecture;\n"
            "  }\n"
            "  if ((millis() - dernierChangement) > ANTI_REBOND_MS && lecture != etatStable) {\n"
            "    etatStable = lecture;\n"
            "    if (etatStable == HIGH) {\n"
            "      Serial.println(\"porte=ouverte\");\n"
            "      debutOuverture = millis();\n"
            "      dernierRappel = millis();\n"
            "      digitalWrite(BROCHE_LED, HIGH);\n"
            "    } else {\n"
            "      Serial.println(\"porte=fermee\");\n"
            "      digitalWrite(BROCHE_LED, LOW);\n"
            "    }\n"
            "  }\n"
            "\n"
            "  // Rappel si la porte reste ouverte trop longtemps\n"
            "  if (etatStable == HIGH) {\n"
            "    unsigned long maintenant = millis();\n"
            "    if ((maintenant - debutOuverture) >= DELAI_RAPPEL_MS && (maintenant - dernierRappel) >= ENTRE_RAPPELS_MS) {\n"
            "      dernierRappel = maintenant;\n"
            "      Serial.println(\"porte=ouverte\");\n"
            "    }\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "id": "mouvement_usb",
        "title": "💡 Mouvement / noirceur + relais (USB, 9600 bauds)",
        "filename": "padawan_mouvement_lumiere_usb.ino",
        "summary": "Lit un capteur de mouvement PIR (D2) et une photo-résistance LDR (A0), envoie « mouvement=1 » et « lumiere=XX », et allume un relais 5 V ou une LED (D7) quand le PC envoie « lampe=on », avec extinction automatique après 30 s.",
        "code": (
            "// ================================================================\n"
            "// Padawan / L'Apprenti 2.0 — 💡 Lumière au mouvement ou à la noirceur (USB, 9600 bauds)\n"
            "//\n"
            "// Ce que fait ce croquis :\n"
            "//   * lit un capteur de mouvement PIR sur D2 et envoie « mouvement=1 » quand quelqu'un passe ;\n"
            "//   * lit une photo-résistance (LDR) sur A0 et envoie « lumiere=XX » (0 = noir, 100 = plein jour)\n"
            "//     toutes les 2 secondes ;\n"
            "//   * commande un module relais 5 V ou une LED sur D7 quand il reçoit « lampe=on » du PC,\n"
            "//     et l'éteint tout seul après 30 secondes (minuterie) ;\n"
            "//   * « lampe=off » éteint tout de suite.\n"
            "//\n"
            "// BRANCHEMENT SIMPLE (Arduino Uno / Nano) :\n"
            "//   Capteur PIR      : VCC -> 5V    GND -> GND    OUT -> D2\n"
            "//   LDR              : 5V -> LDR -> A0 -> résistance 10 kΩ -> GND (pont diviseur)\n"
            "//   Relais / LED     : VCC -> 5V    GND -> GND    IN -> D7\n"
            "//                      (pour une LED simple : D7 -> résistance 220 Ω -> LED -> GND)\n"
            "// ================================================================\n"
            "\n"
            "const int BROCHE_PIR    = 2;\n"
            "const int BROCHE_LDR    = A0;\n"
            "const int BROCHE_LAMPE  = 7;\n"
            "\n"
            "const bool RELAIS_ACTIF_BAS = false;  // mets true si ton module relais s'allume avec LOW\n"
            "const unsigned long DELAI_ENVOI_MS = 2000;\n"
            "const unsigned long LAMPE_MAX_MS = 30000;  // minuterie : 30 secondes\n"
            "\n"
            "unsigned long dernierEnvoi = 0;\n"
            "unsigned long debutLampe = 0;\n"
            "bool lampeAllumee = false;\n"
            "int dernierMouvement = LOW;\n"
            "String commande = \"\";\n"
            "\n"
            "void reglerLampe(bool allumer) {\n"
            "  lampeAllumee = allumer;\n"
            "  if (allumer) {\n"
            "    debutLampe = millis();\n"
            "  }\n"
            "  bool niveau = RELAIS_ACTIF_BAS ? !allumer : allumer;\n"
            "  digitalWrite(BROCHE_LAMPE, niveau ? HIGH : LOW);\n"
            "  Serial.println(allumer ? \"lampe=on\" : \"lampe=off\");\n"
            "}\n"
            "\n"
            "void traiterCommande(String c) {\n"
            "  c.trim();\n"
            "  c.toLowerCase();\n"
            "  if (c == \"lampe=on\") {\n"
            "    reglerLampe(true);\n"
            "  } else if (c == \"lampe=off\") {\n"
            "    reglerLampe(false);\n"
            "  }\n"
            "}\n"
            "\n"
            "void setup() {\n"
            "  pinMode(BROCHE_PIR, INPUT);\n"
            "  pinMode(BROCHE_LAMPE, OUTPUT);\n"
            "  Serial.begin(9600);\n"
            "  delay(400);\n"
            "  reglerLampe(false);\n"
            "  Serial.println(\"statut=lumiere_prete\");\n"
            "}\n"
            "\n"
            "void loop() {\n"
            "  // Mouvement\n"
            "  int pir = digitalRead(BROCHE_PIR);\n"
            "  if (pir == HIGH && dernierMouvement == LOW) {\n"
            "    Serial.println(\"mouvement=1\");\n"
            "  }\n"
            "  if (pir == LOW && dernierMouvement == HIGH) {\n"
            "    Serial.println(\"mouvement=0\");\n"
            "  }\n"
            "  dernierMouvement = pir;\n"
            "\n"
            "  // Lumière, toutes les 2 secondes\n"
            "  if (millis() - dernierEnvoi >= DELAI_ENVOI_MS) {\n"
            "    dernierEnvoi = millis();\n"
            "    int brut = analogRead(BROCHE_LDR);\n"
            "    int pct = map(brut, 0, 1023, 0, 100);\n"
            "    Serial.print(\"lumiere=\");\n"
            "    Serial.println(pct);\n"
            "  }\n"
            "\n"
            "  // Commandes du PC\n"
            "  while (Serial.available() > 0) {\n"
            "    char ch = (char)Serial.read();\n"
            "    if (ch == '\\n') {\n"
            "      traiterCommande(commande);\n"
            "      commande = \"\";\n"
            "    } else if (ch != '\\r') {\n"
            "      commande += ch;\n"
            "    }\n"
            "  }\n"
            "\n"
            "  // Minuterie : extinction automatique après 30 s\n"
            "  if (lampeAllumee && (millis() - debutLampe) >= LAMPE_MAX_MS) {\n"
            "    reglerLampe(false);\n"
            "  }\n"
            "}\n"
        ),
    },
]



# ================================================================ FOR-49 : schémas de branchement
# Chaque schéma : broches de la carte utilisées, modules à droite, fils colorés, note de sécurité.
_W_ALIM = "#ff5b5b"     # rouge : 5V / 3.3V
_W_GND = "#9aa3b5"      # gris : GND
_W_SIG1 = "#ffd84d"     # jaune : signal
_W_SIG2 = "#3fd6e0"     # cyan : signal
_W_SIG3 = "#5fe08a"     # vert : signal

SKETCH_WIRING: Dict[str, Dict[str, Any]] = {
    "jardin_usb": {
        "carte": "Arduino Uno / Nano",
        "broches": ["5V", "GND", "A0", "D7", "D13"],
        "modules": [
            {"nom": "Capteur d'humidité\ndu sol (capacitif)", "broches": ["VCC", "GND", "AOUT"]},
            {"nom": "Module relais\n+ pompe 5 V", "broches": ["VCC", "GND", "IN"]},
        ],
        "fils": [("5V", 0, "VCC", _W_ALIM), ("GND", 0, "GND", _W_GND), ("A0", 0, "AOUT", _W_SIG1),
                 ("5V", 1, "VCC", _W_ALIM), ("GND", 1, "GND", _W_GND), ("D7", 1, "IN", _W_SIG3)],
        "securite": "Alimentation de la pompe séparée si > 100 mA (la pompe passe par COM / NO du relais). "
                    "LED D13 intégrée : allumée quand la pompe tourne. Arrêt auto après 10 s.",
    },
    "temp_usb": {
        "carte": "Arduino Uno / Nano",
        "broches": ["5V", "GND", "A0"],
        "modules": [{"nom": "Sonde TMP36\n(côté plat vers toi)", "broches": ["+Vs", "GND", "Vout"]}],
        "fils": [("5V", 0, "+Vs", _W_ALIM), ("GND", 0, "GND", _W_GND), ("A0", 0, "Vout", _W_SIG1)],
        "securite": "Ne pas inverser +Vs et GND du TMP36 (il chauffe et peut brûler). "
                    "Température = (tension en mV − 500) / 10.",
    },
    "bouton_usb": {
        "carte": "Arduino Uno / Nano",
        "broches": ["GND", "D2"],
        "modules": [{"nom": "Gros bouton\npoussoir", "broches": ["patte 1", "patte 2"]}],
        "fils": [("D2", 0, "patte 1", _W_SIG1), ("GND", 0, "patte 2", _W_GND)],
        "securite": "INPUT_PULLUP intégré : pas de résistance externe. Le bouton relie D2 à GND quand on appuie.",
    },
    "relais_usb": {
        "carte": "Arduino Uno / Nano",
        "broches": ["5V", "GND", "D7"],
        "modules": [{"nom": "Module relais 5 V\n(lampe / pompe)", "broches": ["VCC", "GND", "IN"]}],
        "fils": [("5V", 0, "VCC", _W_ALIM), ("GND", 0, "GND", _W_GND), ("D7", 0, "IN", _W_SIG3)],
        "securite": "Ne branche JAMAIS le 120 V de la maison toi-même : reste sur du 5 V / 12 V basse tension. "
                    "Charge > 100 mA : alimentation séparée.",
    },
    "wifi_mqtt": {
        "carte": "ESP8266 / ESP32",
        "broches": ["3.3V", "GND", "A0"],
        "modules": [{"nom": "Capteur analogique\n(ex. TMP36, LDR)", "broches": ["VCC", "GND", "OUT"]}],
        "fils": [("3.3V", 0, "VCC", _W_ALIM), ("GND", 0, "GND", _W_GND), ("A0", 0, "OUT", _W_SIG2)],
        "securite": "ESP = 3,3 V : ne mets pas 5 V sur une broche. Le nom et le mot de passe Wi-Fi se règlent "
                    "dans le croquis, jamais dans un fichier partagé. Canal buggy/# protégé.",
    },
    "porte_usb": {
        "carte": "Arduino Uno / Nano",
        "broches": ["GND", "D2", "D13"],
        "modules": [
            {"nom": "Contact magnétique\n(reed switch) + aimant\nsur la porte", "broches": ["fil 1", "fil 2"]},
        ],
        "fils": [("D2", 0, "fil 1", _W_SIG1), ("GND", 0, "fil 2", _W_GND)],
        "securite": "INPUT_PULLUP intégré : pas de résistance externe. Porte fermée = aimant proche = LOW. "
                    "LED D13 intégrée allumée quand la porte est ouverte.",
    },
    "mouvement_usb": {
        "carte": "Arduino Uno / Nano",
        "broches": ["5V", "GND", "A0", "D2", "D7"],
        "modules": [
            {"nom": "Capteur de mouvement\nPIR", "broches": ["VCC", "GND", "OUT"]},
            {"nom": "Photo-résistance LDR\n+ résistance 10 kΩ", "broches": ["5V", "A0", "GND"]},
            {"nom": "Relais 5 V\nou LED", "broches": ["VCC", "GND", "IN"]},
        ],
        "fils": [("5V", 0, "VCC", _W_ALIM), ("GND", 0, "GND", _W_GND), ("D2", 0, "OUT", _W_SIG1),
                 ("5V", 1, "5V", _W_ALIM), ("A0", 1, "A0", _W_SIG2), ("GND", 1, "GND", _W_GND),
                 ("5V", 2, "VCC", _W_ALIM), ("GND", 2, "GND", _W_GND), ("D7", 2, "IN", _W_SIG3)],
        "securite": "Résistance 10 kΩ obligatoire pour la LDR (pont diviseur vers GND). "
                    "LED simple sur D7 : ajoute une résistance de 220 Ω. Relais : charge 5 V seulement.",
    },
}


def draw_wiring(cv: "tk.Canvas", sid: str) -> None:
    """Dessine le schéma de branchement du croquis « sid » : carte à gauche, modules empilés à droite,
    fils dans le couloir central (aucun fil ne traverse un module). Lisible à 150 % DPI."""
    cv.delete("all")
    w = max(cv.winfo_width(), 600)
    h = max(cv.winfo_height(), 260)
    spec = SKETCH_WIRING.get(sid)
    cv.configure(bg="#0b1220")
    if not spec:
        cv.create_text(w / 2, h / 2, text="Schéma non disponible pour ce croquis.", fill="#9aa3b5", font=("Segoe UI", 11))
        return
    fnt = ("Segoe UI", 10, "bold")
    small = ("Segoe UI", 9)
    cv.create_text(14, 15, text=f"🔌 Schéma de branchement — {spec['carte']}", fill="#7cc4ff",
                   font=("Segoe UI", 11, "bold"), anchor="w")
    lx = max(int(w * 0.45), 560)
    for col, lab in ((_W_ALIM, "alimentation 5V / 3.3V"), (_W_GND, "GND"), (_W_SIG1, "signal")):
        cv.create_line(lx, 15, lx + 22, 15, fill=col, width=4)
        cv.create_text(lx + 27, 15, text=lab, fill="#e6ecf7", font=small, anchor="w")
        lx += 27 + len(lab) * 7 + 18

    note_h = 58
    top = 30
    bottom = h - note_h - 6

    bx0, bx1 = 16, 16 + int(w * 0.20)
    by0, by1 = top + 4, bottom - 2
    cv.create_rectangle(bx0, by0, bx1, by1, fill="#123a5c", outline="#3f8fd0", width=2)
    cv.create_text((bx0 + bx1) / 2 + 10, by0 + 15, text=spec["carte"], fill="#ffffff", font=fnt)
    cv.create_rectangle(bx0 - 2, (by0 + by1) / 2 - 14, bx0 + 32, (by0 + by1) / 2 + 14, fill="#9aa3b5", outline="#d0d6e2")
    cv.create_text(bx0 + 15, (by0 + by1) / 2, text="USB", fill="#0b1220", font=("Segoe UI", 8, "bold"))
    pins = spec["broches"]
    pin_y: Dict[str, float] = {}
    for i, pn in enumerate(pins):
        y = by0 + 32 + (by1 - by0 - 40) * (i + 0.5) / max(1, len(pins))
        pin_y[pn] = y
        col = _W_ALIM if pn in ("5V", "3.3V") else (_W_GND if pn == "GND" else "#e6ecf7")
        cv.create_rectangle(bx1 - 7, y - 5, bx1 + 7, y + 5, fill=col, outline="#0b1220")
        cv.create_text(bx1 - 13, y, text=pn, fill=col, font=fnt, anchor="e")

    mods = spec["modules"]
    mx0, mx1 = w - 16 - int(w * 0.27), w - 16
    gap = 8
    mh = (bottom - top - 6 - gap * (len(mods) - 1)) / max(1, len(mods))
    mod_pin: Dict[Tuple[int, str], float] = {}
    for mi, m in enumerate(mods):
        y0 = top + 3 + mi * (mh + gap)
        y1 = y0 + mh
        fill, outl = ("#1d2a1f", "#5fe08a") if mi % 2 == 0 else ("#2a2233", "#c79bff")
        cv.create_rectangle(mx0, y0, mx1, y1, fill=fill, outline=outl, width=2)
        nom = " · ".join(m["nom"].split("\n"))
        cv.create_text((mx0 + mx1) / 2 + 30, (y0 + y1) / 2, text=nom, fill="#ffffff", font=fnt,
                       width=(mx1 - mx0) - 110, anchor="center")
        mp = m["broches"]
        for pi, pn in enumerate(mp):
            y = y0 + 8 + (mh - 16) * (pi + 0.5) / max(1, len(mp))
            mod_pin[(mi, pn)] = y
            cv.create_rectangle(mx0 - 6, y - 5, mx0 + 6, y + 5, fill="#e6ecf7", outline="#0b1220")
            cv.create_text(mx0 + 12, y, text=pn, fill="#e6ecf7", font=("Segoe UI", 9, "bold"), anchor="w")

    wires = [x for x in spec["fils"] if x[0] in pin_y and (x[1], x[2]) in mod_pin]
    nw = len(wires)
    lane0, lane1 = bx1 + 22, mx0 - 22
    for k, (bp, mi, mp, col) in enumerate(wires):
        y1 = pin_y[bp]
        y2 = mod_pin[(mi, mp)]
        midx = lane0 + (lane1 - lane0) * ((k + 0.5) / max(1, nw))
        cv.create_line(bx1 + 7, y1, midx, y1, midx, y2, mx0 - 6, y2, fill=col, width=3,
                       capstyle="round", joinstyle="round")

    ly = h - note_h
    cv.create_rectangle(8, ly, w - 8, h - 5, fill="#2a2108", outline="#c9a23a")
    cv.create_text(16, ly + 6, text="🛡️ Sécurité : " + spec["securite"], fill="#ffd84d", font=("Segoe UI", 9, "bold"),
                   anchor="nw", width=w - 32)


COURBE_MAX = 50
DEMO_JARDIN = [72, 68, 63, 58, 52, 47, 41, 36, 31, 22, 48, 64]


def numeric_measure(parsed: Dict[str, Any], topic_chose: str = "") -> Optional[Tuple[str, float]]:
    """FOR-49 : (signal, valeur) si une ligne interprétée porte une mesure numérique, sinon None."""
    try:
        if parsed.get("kind") == "kv":
            n = _first_number_local(str(parsed.get("valeur") or ""))
            if n is None:
                return None
            return (str(parsed.get("chose_clean") or parsed.get("chose") or "mesure"), n)
        if parsed.get("kind") == "text" and topic_chose:
            txt = str(parsed.get("valeur") or "").strip()
            if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?\s*%?", txt):
                return (topic_chose, float(txt.rstrip("% ").replace(",", ".")))
    except Exception:
        return None
    return None


def _first_number_local(text: str) -> Optional[float]:
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", text or "")
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", "."))
    except ValueError:
        return None


def seuils_pour_signal(cfg: Dict[str, Any], signal: str) -> List[Tuple[float, str, str]]:
    """FOR-49 : seuils numériques [(valeur, opérateur, nom de règle)] des règles USB/Wi-Fi portant sur ce signal."""
    out: List[Tuple[float, str, str]] = []
    sig = re.sub(r"[^a-z0-9_\-]", "", _strip_accents(signal or "").lower())
    for rule in cfg.get("regles") or []:
        if not isinstance(rule, dict):
            continue
        t = rule.get("declencheur")
        if not isinstance(t, dict):
            continue
        tt = str(t.get("type") or "")
        if tt == "usb":
            chose = re.sub(r"[^a-z0-9_\-]", "", _strip_accents(str(t.get("chose") or "")).lower())
        elif tt == "wifi":
            sujet = str(t.get("sujet") or "")
            chose = re.sub(r"[^a-z0-9_\-]", "", _strip_accents(sujet.rstrip("/").split("/")[-1]).lower())
        else:
            continue
        if not sig or chose != sig:
            continue
        f = str(t.get("filtre") or "").strip()
        m = re.match(r"^(<=|>=|<|>)\s*([-+]?\d+(?:[.,]\d+)?)", f)
        if m:
            out.append((float(m.group(2).replace(",", ".")), m.group(1), str(rule.get("nom") or rule.get("id") or "")))
    return out


class ArduinoStudioDialog(tk.Toplevel):
    """Atelier convivial « 🔌 Mes cartes Arduino / ESP (COM & Wi-Fi) »."""

    def __init__(self, fu: Fusion, initial_tab: str = "monitor") -> None:
        super().__init__(fu.app)
        self.fu = fu
        self.C = fu.C
        self.A = fu.A
        C, A = self.C, self.A

        self.title("🔌 Mes cartes Arduino / ESP (COM & Wi-Fi)")
        self.configure(bg=C["BG"])
        self.transient(fu.app)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w_, h_ = min(1240, sw - 30), min(900, sh - 70)
        self.geometry(f"{w_}x{h_}+{max(0, (sw - w_) // 2)}+{max(0, (sh - h_) // 2 - 10)}")
        self.minsize(920, 620)
        self.resizable(True, True)

        self._worker: Optional[SerialMonitorWorker] = None
        self._ports_info: List[Dict[str, str]] = []
        self._log_entries: List[Dict[str, Any]] = []
        self._tab_btns: Dict[str, tk.Button] = {}
        self._tabs: Dict[str, tk.Frame] = {}
        self._current_sketch: Dict[str, str] = ARDUINO_SKETCHES[0]

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # ---- En-tête
        hdr = tk.Frame(self, bg=C["PANEL"], padx=16, pady=10,
                       highlightthickness=1, highlightbackground=C["LINE"])
        hdr.pack(fill="x")
        hrow = tk.Frame(hdr, bg=C["PANEL"])
        hrow.pack(fill="x")
        tk.Label(hrow, text="🔌 Mes cartes Arduino / ESP", bg=C["PANEL"], fg=C["ACC"],
                 font=A.FONT_TITLE).pack(side="left")
        A.mk_btn(hrow, "Fermer", self._on_close, style="ghost",
                 tip="Ferme proprement l'atelier et coupe l'écoute série si elle était ouverte.").pack(side="right")
        tk.Label(
            hdr,
            text="Écoute tes cartes USB en direct, simule un signal sans même brancher de carte, "
                 "ou copie un croquis Arduino prêt à l'emploi.",
            bg=C["PANEL"], fg=C["TEXT"], font=A.FONT_BODY, wraplength=900, justify="left",
        ).pack(anchor="w", pady=(3, 0))

        # ---- Barre des 3 sous-onglets
        tbar = tk.Frame(self, bg=C["DEEP"], padx=12, pady=6)
        tbar.pack(fill="x")
        for key, label, tip in (
            ("monitor", "📡 Moniteur en direct", "Lit en direct les messages de ta carte branchée sur un port COM."),
            ("sim", "🧪 Simulateur (sans carte)", "Teste tes automates avec un faux signal USB ou Wi-Fi sans rien déclencher."),
            ("courbe", "📈 Courbe", "Mini-courbe des 50 dernières mesures numériques reçues (moniteur, simulateur ou démo)."),
            ("sketches", "📄 Croquis prêts à copier", "7 modèles Arduino/ESP commentés en français, avec schéma de branchement."),
        ):
            b = tk.Button(
                tbar, text=label, command=lambda k=key: self.show_tab(k),
                bg=C["DEEP"], fg=C["TEXT"], activebackground=C["SEL"], activeforeground=C["ACC"],
                relief="flat", bd=0, padx=14, pady=7, font=A.FONT_BOLD, cursor="hand2",
            )
            b.pack(side="left", padx=(0, 6))
            A.Tooltip(b, tip)
            self._tab_btns[key] = b

        self._body = tk.Frame(self, bg=C["BG"], padx=14, pady=10)
        self._body.pack(fill="both", expand=True)

        self._build_monitor_tab()
        self._build_sim_tab()
        self._build_curve_tab()
        self._build_sketches_tab()
        self.show_tab(initial_tab if initial_tab in self._tabs else "monitor")

    def show_tab(self, key: str) -> None:
        C = self.C
        for k, fr in self._tabs.items():
            if k == key:
                fr.pack(fill="both", expand=True)
            else:
                fr.pack_forget()
        for k, b in self._tab_btns.items():
            if k == key:
                b.configure(bg=C["SEL"], fg=C["ACC"])
            else:
                b.configure(bg=C["DEEP"], fg=C["TEXT"])

    # ------------------------------------------------- Onglet 1 : Moniteur en direct
    def _build_monitor_tab(self) -> None:
        C, A = self.C, self.A
        f = tk.Frame(self._body, bg=C["BG"])
        self._tabs["monitor"] = f

        # Barre de contrôle COM
        ctrl = tk.Frame(f, bg=C["CARD"], padx=12, pady=10,
                        highlightthickness=1, highlightbackground=C["LINE"])
        ctrl.pack(fill="x", pady=(0, 8))

        r1 = tk.Frame(ctrl, bg=C["CARD"])
        r1.pack(fill="x")
        tk.Label(r1, text="Port USB (COM) :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(side="left")
        self.v_mon_port = tk.StringVar(value="")
        self.cb_mon_port = ttk.Combobox(r1, textvariable=self.v_mon_port, width=34, state="readonly", font=A.FONT_BODY)
        self.cb_mon_port.pack(side="left", padx=(6, 6))
        A.Tooltip(self.cb_mon_port, "Choisis le port USB où ta carte Arduino / ESP est branchée.")

        A.mk_btn(r1, "🔄 Actualiser", self._refresh_ports, style="ghost",
                 tip="Relit la liste des ports COM branchés sur cet ordinateur.").pack(side="left", padx=(0, 8))

        tk.Label(r1, text="Vitesse :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(side="left")
        self.v_mon_baud = tk.StringVar(value="9600")
        cb_baud = ttk.Combobox(r1, textvariable=self.v_mon_baud, values=BAUD_RATES, width=7, state="readonly", font=A.FONT_BODY)
        cb_baud.pack(side="left", padx=(6, 8))
        A.Tooltip(cb_baud, "Vitesse de communication (9600 par défaut pour la plupart des croquis Arduino).")

        self.btn_listen = A.mk_btn(
            r1, "▶️ Écouter ce port", self._toggle_listen, style="ok", big=True,
            tip="Ouvre le port série en direct pour voir passer les signaux de ta carte.",
        )
        self.btn_listen.pack(side="right")

        # Bandeau d'état Wi-Fi / MQTT + rappel canal protégé
        cfg = read_config()
        acfg = cfg.get("automates") or {}
        broker = f"{acfg.get('wifi_hote') or '10.0.0.28'}:{acfg.get('wifi_port') or 1883}"
        wifi_on = bool(acfg.get("wifi_actif"))
        wifi_txt = (
            f"📶 Wi-Fi / MQTT : boîte aux lettres {broker} ("
            + ("liaison activée" if wifi_on else "liaison désactivée")
            + ")  ·  🔒 Canal protégé : buggy/# (jamais utilisé)"
        )
        tk.Label(ctrl, text=wifi_txt, bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM,
                 anchor="w", justify="left").pack(fill="x", pady=(8, 0))

        # Bandeau d'état rassurant
        self.lbl_mon_status = tk.Label(
            f, text="", bg=C["PANEL"], fg=C["ACC2"], font=A.FONT_BODY,
            anchor="w", justify="left", padx=12, pady=7, wraplength=900,
        )
        self.lbl_mon_status.pack(fill="x", pady=(0, 8))

        # Barre du bas (empaquetée en side=bottom avant le journal pour rester toujours visible)
        bot = tk.Frame(f, bg=C["BG"])
        bot.pack(side="bottom", fill="x", pady=(8, 0))

        # Journal horodaté (Listbox sélectionnable)
        log_wrap = tk.Frame(f, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        log_wrap.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(log_wrap, orient="vertical")
        self.lb_mon = tk.Listbox(
            log_wrap, bg=C["DEEP"], fg=C["TEXT"], selectbackground=C["SEL"], selectforeground=C["ACC"],
            font=FONT_MONO, relief="flat", bd=0, activestyle="none", yscrollcommand=sb.set,
        )
        sb.configure(command=self.lb_mon.yview)
        sb.pack(side="right", fill="y")
        self.lb_mon.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        self.lb_mon.bind("<<ListboxSelect>>", lambda _e: self._update_mon_buttons())

        tk.Label(bot, text="Envoyer :", bg=C["BG"], fg=C["DIM"], font=A.FONT_SM).pack(side="left")
        self.v_mon_send = tk.StringVar(value="")
        self.ent_mon_send = tk.Entry(
            bot, textvariable=self.v_mon_send, width=16, bg=C["ENTRY"], fg=C["TEXT"],
            insertbackground=C["TEXT"], relief="flat", font=A.FONT_BODY, state="disabled",
        )
        self.ent_mon_send.pack(side="left", padx=(6, 6), ipady=4)
        self.ent_mon_send.bind("<Return>", lambda _e: self._send_to_card())

        self.btn_mon_send = A.mk_btn(
            bot, "📤 Envoyer", self._send_to_card, style="ghost",
            tip="Envoie une ligne de texte (ex. lampe=on) à la carte USB actuellement écoutée.",
        )
        self.btn_mon_send.configure(state="disabled")
        self.btn_mon_send.pack(side="left", padx=(0, 8))

        self.btn_mon_auto = A.mk_btn(
            bot, "➕ Créer un automate depuis cette ligne", self._create_auto_from_monitor,
            style="accent", big=True,
            tip="Préremplit un nouvel automate (créé ÉTEINT) à partir de la ligne choisie ci-dessus.",
        )
        self.btn_mon_auto.pack(side="right")

        A.mk_btn(bot, "🧹 Effacer", self._clear_monitor, style="ghost",
                 tip="Vide l'affichage du journal en direct.").pack(side="right", padx=(0, 8))

        self._refresh_ports()

    def _selected_port_device(self) -> str:
        lab = self.v_mon_port.get().strip()
        for p in self._ports_info:
            if p["label"] == lab:
                return p["port"]
        return lab.split("—")[0].strip() if lab else ""

    def _refresh_ports(self) -> None:
        self._ports_info = list_serial_ports()
        labels = [p["label"] for p in self._ports_info]
        self.cb_mon_port.configure(values=labels)
        if labels:
            if self.v_mon_port.get() not in labels:
                self.v_mon_port.set(labels[0])
            only_com1 = len(self._ports_info) == 1 and self._ports_info[0]["port"].upper() == "COM1"
            if only_com1:
                self._set_mon_status(
                    "ℹ️ Aucune carte Arduino USB détectée pour l'instant (seul le port système COM1 apparaît). "
                    "Branche ta carte puis clique sur 🔄 Actualiser — ou essaie l'onglet 🧪 Simulateur !",
                    self.C["ACC2"],
                )
            else:
                self._set_mon_status(
                    f"✅ {len(labels)} port(s) COM détecté(s). Choisis ta carte puis clique sur ▶️ Écouter ce port.",
                    self.C["OK"],
                )
        else:
            self.v_mon_port.set("")
            self._set_mon_status(
                "ℹ️ Aucun port COM détecté sur cet ordinateur. Branche une carte Arduino / ESP "
                "puis clique sur 🔄 Actualiser, ou utilise 🧪 Simulateur pour tester sans carte.",
                self.C["ACC2"],
            )

    def _set_mon_status(self, text: str, fg: Optional[str] = None) -> None:
        try:
            self.lbl_mon_status.configure(text=text, fg=fg or self.C["TEXT"])
        except Exception:
            pass

    def _toggle_listen(self) -> None:
        if self._worker and self._worker.is_running():
            self._stop_worker()
            return
        port = self._selected_port_device()
        if not port:
            self._set_mon_status("Choisis d'abord un port COM dans la liste.", self.C["WARN"])
            return
        try:
            baud = int(self.v_mon_baud.get() or "9600")
        except Exception:
            baud = 9600
        self._worker = SerialMonitorWorker(
            port=port,
            baud=baud,
            on_line=lambda line: self._safe_after(lambda l=line: self._append_mon_line(l)),
            on_status=lambda st, msg: self._safe_after(lambda s=st, m=msg: self._on_mon_status(s, m)),
        )
        ok, _ = self._worker.start()
        if not ok:
            self._worker = None

    def _stop_worker(self) -> None:
        w = self._worker
        self._worker = None
        if w is not None:
            w.stop()
        self._set_listening_ui(False)

    def _set_listening_ui(self, listening: bool) -> None:
        C = self.C
        try:
            if listening:
                self.btn_listen.configure(text="⏹️ Arrêter", bg=C["WARN"], fg="#0b1020")
                self.ent_mon_send.configure(state="normal")
                self.btn_mon_send.configure(state="normal")
            else:
                self.btn_listen.configure(text="▶️ Écouter ce port", bg=C["OK"], fg="#0b1020")
                self.ent_mon_send.configure(state="disabled")
                self.btn_mon_send.configure(state="disabled")
        except Exception:
            pass

    def _on_mon_status(self, state: str, msg: str) -> None:
        C = self.C
        if state == "connected":
            self._set_listening_ui(True)
            self._set_mon_status(f"🟢 {msg}", C["OK"])
        elif state == "stopped":
            self._set_listening_ui(False)
            self._set_mon_status(f"⏹️ {msg}", C["DIM"])
        elif state == "disconnected":
            self._set_listening_ui(False)
            self._worker = None
            self._set_mon_status(f"⚠️ {msg}", C["WARN"])
        else:
            self._set_listening_ui(False)
            self._set_mon_status(f"ℹ️ {msg}", C["ACC2"])

    def _append_mon_line(self, raw_line: str) -> None:
        ts = time.strftime("%H:%M:%S")
        parsed = parse_arduino_line(raw_line)
        port = self._selected_port_device() or "COM"
        entry = {"ts": ts, "port": port, "baud": self.v_mon_baud.get(), "raw": raw_line, "parsed": parsed}
        self._log_entries.append(entry)
        if len(self._log_entries) > 500:
            self._log_entries.pop(0)
            self.lb_mon.delete(0)
        display = f"[{ts}]  {parsed['pretty']}"
        if parsed["kind"] == "kv":
            display += f"   ({raw_line})"
        self.lb_mon.insert("end", display)
        self.lb_mon.see("end")
        self._update_mon_buttons()
        self._curve_feed_line(raw_line)

    def _clear_monitor(self) -> None:
        self._log_entries.clear()
        self.lb_mon.delete(0, "end")
        self._update_mon_buttons()

    def _send_to_card(self) -> None:
        if not self._worker or not self._worker.is_running():
            return
        txt = self.v_mon_send.get().strip()
        if not txt:
            return
        ok, msg = self._worker.send(txt)
        if ok:
            ts = time.strftime("%H:%M:%S")
            self._log_entries.append({
                "ts": ts, "port": self._selected_port_device(), "baud": self.v_mon_baud.get(),
                "raw": txt, "parsed": parse_arduino_line(txt),
            })
            self.lb_mon.insert("end", f"[{ts}]  📤 Envoyé → {txt}")
            self.lb_mon.see("end")
            self.v_mon_send.set("")
        else:
            self._set_mon_status(f"⚠️ {msg}", self.C["WARN"])

    def _update_mon_buttons(self) -> None:
        pass

    def _create_auto_from_monitor(self) -> None:
        sel = self.lb_mon.curselection()
        entry = None
        if sel and 0 <= sel[0] < len(self._log_entries):
            entry = self._log_entries[sel[0]]
        elif self._log_entries:
            entry = self._log_entries[-1]
        if entry is None:
            messagebox.showinfo(
                "Créer un automate",
                "Aucune ligne reçue pour l'instant.\n"
                "Écoute une carte branchée (ou passe à l'onglet 🧪 Simulateur pour créer un automate sans carte).",
                parent=self,
            )
            return
        p = entry["parsed"]
        port = entry.get("port") or self._selected_port_device() or "COM3"
        chose = p.get("chose_clean") or p.get("chose") or ""
        nom = f"Signal {chose} ({port})" if chose else f"Message carte ({port})"
        prefill = {
            "type": "usb",
            "port": port,
            "vitesse": int(entry.get("baud") or 9600),
            "chose": chose,
            "filtre": "",
            "nom": nom,
        }
        AutomateWizard(self.fu, prefill=prefill)

    def _safe_after(self, fn) -> None:
        try:
            if self.winfo_exists():
                self.after(0, fn)
        except Exception:
            pass

    # ------------------------------------------------- Onglet 2 : Simulateur
    def _build_sim_tab(self) -> None:
        C, A = self.C, self.A
        f = tk.Frame(self._body, bg=C["BG"])
        self._tabs["sim"] = f

        top = tk.Frame(f, bg=C["CARD"], padx=12, pady=10,
                       highlightthickness=1, highlightbackground=C["LINE"])
        top.pack(fill="x", pady=(0, 8))

        tk.Label(
            top,
            text="🧪 Envoie un faux signal pour voir quels automates réagiraient — 100 % à blanc, sans rien déclencher !",
            bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD, anchor="w", justify="left", wraplength=1020,
        ).pack(fill="x", pady=(0, 8))

        # Boutons rapides
        qrow = tk.Frame(top, bg=C["CARD"])
        qrow.pack(fill="x", pady=(0, 8))
        tk.Label(qrow, text="Exemples :", bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM).pack(side="left", padx=(0, 6))
        for lab, src, tgt, msg in (
            ("🌡️ temperature=35", "usb", "COM3", "temperature=35"),
            ("🔘 bouton=1", "usb", "COM3", "bouton=1"),
            ("🚪 porte=ouverte", "usb", "COM3", "porte=ouverte"),
            ("💧 humidite=82", "usb", "COM3", "humidite=82"),
        ):
            A.mk_btn(
                qrow, lab,
                lambda s=src, t=tgt, m=msg: self._sim_preset(s, t, m),
                style="ghost",
                tip=f"Remplit et simule tout de suite « {msg} » ({src.upper()}).",
            ).pack(side="left", padx=(0, 5))
        qrow2 = tk.Frame(top, bg=C["CARD"])
        qrow2.pack(fill="x", pady=(0, 8))
        tk.Label(qrow2, text="Jardin :", bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM).pack(side="left", padx=(0, 6))
        for lab, src, tgt, msg in (
            ("🌱 Sol sec (humidite_sol=22)", "usb", "COM3", "humidite_sol=22"),
            ("💧 Sol humide (humidite_sol=68)", "usb", "COM3", "humidite_sol=68"),
            ("📶 Wi-Fi bouton", "wifi", "padawan/bureau/bouton", "1"),
        ):
            A.mk_btn(
                qrow2, lab,
                lambda s=src, t=tgt, m=msg: self._sim_preset(s, t, m),
                style="ghost",
                tip=f"Remplit et simule tout de suite « {msg} » ({src.upper()}).",
            ).pack(side="left", padx=(0, 5))

        # Ligne 1 : Source + Port COM / Canal MQTT
        frow = tk.Frame(top, bg=C["CARD"])
        frow.pack(fill="x", pady=(0, 6))
        self.v_sim_src = tk.StringVar(value="usb")
        for val, lab in (("usb", "🔌 USB (Port COM)"), ("wifi", "📶 Wi-Fi (MQTT)")):
            tk.Radiobutton(
                frow, text=lab, variable=self.v_sim_src, value=val, command=self._on_sim_src_change,
                indicatoron=False, bg=C["PANEL"], fg=C["TEXT"], selectcolor=C["SEL"],
                activebackground=C["BTN"], font=A.FONT_BOLD, relief="flat", padx=10, pady=5, cursor="hand2",
            ).pack(side="left", padx=(0, 6))

        self.lbl_sim_tgt = tk.Label(frow, text="Port COM :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD)
        self.lbl_sim_tgt.pack(side="left", padx=(10, 4))
        self.v_sim_tgt = tk.StringVar(value="COM3")
        tk.Entry(
            frow, textvariable=self.v_sim_tgt, width=28, bg=C["ENTRY"], fg=C["TEXT"],
            insertbackground=C["TEXT"], relief="flat", font=A.FONT_BODY,
        ).pack(side="left", ipady=4, fill="x", expand=True)

        # Ligne 2 : Message + Actions
        arow = tk.Frame(top, bg=C["CARD"])
        arow.pack(fill="x")
        tk.Label(arow, text="Message :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(side="left", padx=(0, 6))
        self.v_sim_msg = tk.StringVar(value="temperature=35")
        ent_msg = tk.Entry(
            arow, textvariable=self.v_sim_msg, width=24, bg=C["ENTRY"], fg=C["TEXT"],
            insertbackground=C["TEXT"], relief="flat", font=A.FONT_BODY,
        )
        ent_msg.pack(side="left", ipady=4, padx=(0, 10), fill="x", expand=True)
        ent_msg.bind("<Return>", lambda _e: self.run_simulation())

        A.mk_btn(
            arow, "🧪 Simuler ce signal", self.run_simulation, style="ok", big=True,
            tip="Passe ce faux signal dans tes règles actuelles sans rien déplacer ni exécuter.",
        ).pack(side="left", padx=(0, 8))
        A.mk_btn(
            arow, "➕ Créer un automate", self._create_auto_from_sim, style="accent", big=True,
            tip="Ouvre l'assistant Nouvel automate prérempli avec ce signal (créé ÉTEINT).",
        ).pack(side="right")

        # Zone de résultats colorés
        rwrap = tk.Frame(f, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        rwrap.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(rwrap, orient="vertical")
        self.txt_sim = tk.Text(
            rwrap, bg=C["DEEP"], fg=C["TEXT"], font=A.FONT_BODY, relief="flat", bd=0,
            wrap="word", padx=12, pady=10, yscrollcommand=sb.set, state="disabled",
        )
        sb.configure(command=self.txt_sim.yview)
        sb.pack(side="right", fill="y")
        self.txt_sim.pack(side="left", fill="both", expand=True)

        self.txt_sim.tag_configure("title", foreground=C["ACC"], font=A.FONT_H2)
        self.txt_sim.tag_configure("bold", foreground=C["TEXT"], font=A.FONT_BOLD)
        self.txt_sim.tag_configure("ok", foreground=C["OK"], font=A.FONT_BOLD)
        self.txt_sim.tag_configure("warn", foreground=C["ACC2"], font=A.FONT_BOLD)
        self.txt_sim.tag_configure("err", foreground=C["WARN"], font=A.FONT_BOLD)
        self.txt_sim.tag_configure("dim", foreground=C["DIM"], font=A.FONT_SM)

        self._write_sim_welcome()

    def _write_sim_welcome(self) -> None:
        self.txt_sim.configure(state="normal")
        self.txt_sim.delete("1.0", "end")
        self.txt_sim.insert(
            "end",
            "Clique sur un exemple ci-dessus (ex. 🌡️ temperature=35) ou écris ton propre message, "
            "puis clique sur 🧪 Simuler ce signal.\n\n"
            "Aucun fichier ne sera touché et aucune commande ne sera envoyée.",
            "dim",
        )
        self.txt_sim.configure(state="disabled")

    def _on_sim_src_change(self) -> None:
        if self.v_sim_src.get() == "wifi":
            self.lbl_sim_tgt.configure(text="Canal MQTT :")
            if self.v_sim_tgt.get().upper().startswith("COM"):
                self.v_sim_tgt.set("padawan/atelier/temperature")
        else:
            self.lbl_sim_tgt.configure(text="Port COM :")
            if "/" in self.v_sim_tgt.get():
                self.v_sim_tgt.set("COM3")

    def _sim_preset(self, src: str, tgt: str, msg: str) -> None:
        self.v_sim_src.set(src)
        self._on_sim_src_change()
        self.v_sim_tgt.set(tgt)
        self.v_sim_msg.set(msg)
        self.run_simulation()

    def run_simulation(self) -> Dict[str, Any]:
        cfg = read_config()
        res = simulate_arduino_signal(cfg, self.v_sim_src.get(), self.v_sim_tgt.get(), self.v_sim_msg.get())
        t = self.txt_sim
        t.configure(state="normal")
        t.delete("1.0", "end")

        src_lab = "🔌 USB (Port COM)" if res["source"] == "usb" else "📶 Wi-Fi (MQTT)"
        t.insert("end", f"Simulation {src_lab} — {res['target']}\n", "title")
        pretty = res["parsed"]["pretty"] or "(message vide)"
        t.insert("end", f"Interprétation : {pretty}\n", "bold")
        if res["parsed"]["raw"]:
            t.insert("end", f"Texte brut : {res['parsed']['raw']}\n", "dim")
        t.insert("end", "\n")

        for al in res["alerts"]:
            tag = "err" if al.startswith("🔒") else "warn"
            t.insert("end", f"{al}\n", tag)
        if res["alerts"]:
            t.insert("end", "\n")

        matched = res["matched"]
        unmatched = res["unmatched"]
        if matched:
            t.insert("end", f"✅ {len(matched)} automate(s) correspondent à ce signal :\n", "ok")
            for m in matched:
                if m["would_fire_now"]:
                    etat = "🟢 SE DÉCLENCHERAIT MAINTENANT"
                    etag = "ok"
                elif not m["actif"]:
                    etat = "⏸️ correspond, mais l'automate est ÉTEINT"
                    etag = "warn"
                else:
                    etat = "⏸️ correspond, mais la veille est en pause"
                    etag = "warn"
                t.insert("end", f"  • {m['nom']}  —  ", "bold")
                t.insert("end", f"{etat}\n", etag)
                t.insert("end", f"      Motifs : {' · '.join(m['reasons'])}\n", "dim")
                t.insert("end", f"      Action prévue : {m['actions_desc']}\n", "dim")
        else:
            t.insert("end", "ℹ️ Aucun automate actuel ne correspond à ce signal.\n", "warn")
            t.insert(
                "end",
                "    Astuce : clique sur « ➕ Créer un automate avec ce signal » juste au-dessus "
                "pour en créer un en 1 clic !\n",
                "dim",
            )

        if unmatched:
            t.insert("end", f"\nAutres automates vérifiés ({len(unmatched)}) :\n", "bold")
            for u in unmatched:
                t.insert("end", f"  • {u['nom']} — {' · '.join(u['reasons'])}\n", "dim")

        t.configure(state="disabled")
        self._curve_feed_sim(res)
        return res

    def _create_auto_from_sim(self) -> None:
        src = self.v_sim_src.get()
        tgt = self.v_sim_tgt.get().strip()
        parsed = parse_arduino_line(self.v_sim_msg.get())
        if src == "usb":
            port = tgt or "COM3"
            chose = parsed.get("chose_clean") or parsed.get("chose") or ""
            prefill = {
                "type": "usb",
                "port": port,
                "vitesse": 9600,
                "chose": chose,
                "filtre": "",
                "nom": f"Signal {chose} ({port})" if chose else f"Carte USB ({port})",
            }
        else:
            sujet = tgt or "padawan/atelier/signal"
            if topic_is_protected(sujet):
                messagebox.showinfo(
                    "Canal protégé",
                    "🔒 Le canal buggy/# est réservé à la télécommande et ne peut pas servir d'automate.\n"
                    "Choisis un autre canal, par exemple padawan/atelier/temperature.",
                    parent=self,
                )
                return
            prefill = {
                "type": "wifi",
                "sujet": sujet,
                "filtre": "",
                "nom": f"Signal Wi-Fi ({sujet})",
            }
        AutomateWizard(self.fu, prefill=prefill)

    # ------------------------------------------------- Onglet 3 : Croquis prêts à copier
    def _build_sketches_tab(self) -> None:
        C, A = self.C, self.A
        f = tk.Frame(self._body, bg=C["BG"])
        self._tabs["sketches"] = f

        sel_bar = tk.Frame(f, bg=C["CARD"], padx=10, pady=8,
                           highlightthickness=1, highlightbackground=C["LINE"])
        sel_bar.pack(fill="x", pady=(0, 8))
        tk.Label(sel_bar, text="Choisis un modèle prêt à adapter :", bg=C["CARD"], fg=C["ACC2"],
                 font=A.FONT_BOLD).pack(anchor="w", pady=(0, 6))

        self.v_sketch = tk.StringVar(value=ARDUINO_SKETCHES[0]["id"])
        crow = tk.Frame(sel_bar, bg=C["CARD"])
        crow.pack(fill="x")
        self._sketch_titles = {sk["title"]: sk["id"] for sk in ARDUINO_SKETCHES}
        self.v_sketch_title = tk.StringVar(value=ARDUINO_SKETCHES[0]["title"])
        self.cb_sketch = ttk.Combobox(crow, textvariable=self.v_sketch_title, values=[sk["title"] for sk in ARDUINO_SKETCHES],
                                      state="readonly", font=("Segoe UI", 11, "bold"), width=58)
        self.cb_sketch.pack(side="left", fill="x", expand=True)
        self.cb_sketch.bind("<<ComboboxSelected>>", self._on_sketch_combo)
        tk.Label(crow, text=f"{len(ARDUINO_SKETCHES)} modèles", bg=C["CARD"], fg=C["DIM"], font=A.FONT_SM).pack(side="left", padx=(10, 0))

        self.lbl_sk_desc = tk.Label(
            f, text="", bg=C["BG"], fg=C["TEXT"], font=A.FONT_BODY,
            anchor="w", justify="left", wraplength=920,
        )
        self.lbl_sk_desc.pack(fill="x", pady=(0, 6))

        # FOR-49 : bascule Code / Schéma pour que chacun ait toute la place (150 % DPI)
        view_bar = tk.Frame(f, bg=C["BG"])
        view_bar.pack(fill="x", pady=(0, 6))
        self._sk_view_btns = {}
        for key, lab, tip in (("code", "📄 Code du croquis", "Affiche le code du croquis, prêt à copier."),
                              ("schema", "🔌 Schéma de branchement", "Affiche le schéma de branchement coloré du croquis choisi.")):
            b = tk.Button(view_bar, text=lab, command=lambda k=key: self._show_sketch_view(k),
                          bg=C["PANEL"], fg=C["TEXT"], activebackground=C["SEL"], activeforeground=C["ACC"],
                          relief="flat", bd=0, padx=14, pady=5, font=A.FONT_BOLD, cursor="hand2")
            b.pack(side="left", padx=(0, 6))
            A.Tooltip(b, tip)
            self._sk_view_btns[key] = b
        self._sk_view = "code"

        split = tk.Frame(f, bg=C["BG"])
        split.pack(fill="both", expand=True)
        sch_wrap = tk.Frame(split, bg="#0b1220", highlightthickness=1, highlightbackground=C["LINE"])
        self.sch_wrap = sch_wrap
        self.cv_schema = tk.Canvas(sch_wrap, bg="#0b1220", highlightthickness=0, height=300)
        self.cv_schema.pack(fill="both", expand=True)
        self.cv_schema.bind("<Configure>", lambda _e: draw_wiring(self.cv_schema, self._current_sketch["id"]))

        cwrap = tk.Frame(split, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        cwrap.pack(side="top", fill="both", expand=True)
        self.cwrap_sk = cwrap
        sb_y = ttk.Scrollbar(cwrap, orient="vertical")
        sb_x = ttk.Scrollbar(cwrap, orient="horizontal")
        self.txt_sketch = tk.Text(
            cwrap, bg=C["DEEP"], fg=C["TEXT"], font=FONT_MONO, relief="flat", bd=0,
            wrap="none", padx=12, pady=10, yscrollcommand=sb_y.set, xscrollcommand=sb_x.set,
        )
        sb_y.configure(command=self.txt_sketch.yview)
        sb_x.configure(command=self.txt_sketch.xview)
        sb_y.pack(side="right", fill="y")
        sb_x.pack(side="bottom", fill="x")
        self.txt_sketch.pack(side="left", fill="both", expand=True)

        brow = tk.Frame(f, bg=C["BG"])
        brow.pack(side="bottom", fill="x", pady=(8, 0), before=split)
        self.btn_copy_sk = A.mk_btn(
            brow, "📋 Copier le code", self._copy_sketch, style="ok", big=True,
            tip="Copie tout le croquis dans le presse-papiers pour le coller dans l'IDE Arduino.",
        )
        self.btn_copy_sk.pack(side="left", padx=(0, 8))
        A.mk_btn(
            brow, "💾 Enregistrer (.ino)…", self._save_sketch, style="accent", big=True,
            tip="Enregistre ce croquis en fichier .ino où tu veux sur ton PC.",
        ).pack(side="left", padx=(0, 8))
        A.mk_btn(
            brow, "💻 Ouvrir dans l'éditeur", self._open_sketch_editor, style="ghost", big=True,
            tip="Enregistre une copie dans Documents\\Padawan_Croquis et l'ouvre dans ton éditeur.",
        ).pack(side="left")

        self._select_sketch()
        self._show_sketch_view("code")

    def _on_sketch_combo(self, _e=None) -> None:
        sid = self._sketch_titles.get(self.v_sketch_title.get())
        if sid:
            self.v_sketch.set(sid)
            self._select_sketch()

    def _show_sketch_view(self, key: str) -> None:
        C = self.C
        self._sk_view = key
        if key == "schema":
            self.cwrap_sk.pack_forget()
            self.sch_wrap.pack(fill="both", expand=True)
            self.cv_schema.pack(fill="both", expand=True)
            self.update_idletasks()
            draw_wiring(self.cv_schema, self._current_sketch["id"])
        else:
            self.sch_wrap.pack_forget()
            self.cwrap_sk.pack(side="top", fill="both", expand=True)
        for k, b in self._sk_view_btns.items():
            b.configure(bg=C["SEL"] if k == key else C["PANEL"], fg=C["ACC"] if k == key else C["TEXT"])

    def select_sketch(self, sid: str, view: str = "") -> None:
        if view:
            self.after_idle(lambda: self._show_sketch_view(view))
        if any(sk["id"] == sid for sk in ARDUINO_SKETCHES):
            self.v_sketch.set(sid)
            self._select_sketch()

    def _select_sketch(self) -> None:
        sid = self.v_sketch.get()
        sk = next((s for s in ARDUINO_SKETCHES if s["id"] == sid), ARDUINO_SKETCHES[0])
        self._current_sketch = sk
        if hasattr(self, "v_sketch_title"):
            self.v_sketch_title.set(sk["title"])
        self.lbl_sk_desc.configure(text=sk["summary"])
        self.txt_sketch.configure(state="normal")
        self.txt_sketch.delete("1.0", "end")
        self.txt_sketch.insert("1.0", sk["code"])
        self.txt_sketch.configure(state="disabled")
        if hasattr(self, "cv_schema"):
            draw_wiring(self.cv_schema, sk["id"])

    def _copy_sketch(self) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(self._current_sketch["code"])
            self.btn_copy_sk.configure(text="✅ Copié !")
            self.after(1800, lambda: self.winfo_exists() and self.btn_copy_sk.configure(text="📋 Copier le code"))
        except Exception as ex:
            messagebox.showinfo("Copier le code", f"Impossible de copier : {ex}", parent=self)

    def _save_sketch(self) -> None:
        dest = filedialog.asksaveasfilename(
            parent=self,
            title="Enregistrer le croquis Arduino",
            defaultextension=".ino",
            initialfile=self._current_sketch["filename"],
            filetypes=[("Croquis Arduino (.ino)", "*.ino"), ("Tous les fichiers", "*.*")],
        )
        if not dest:
            return
        try:
            with open(dest, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self._current_sketch["code"])
            messagebox.showinfo("Croquis enregistré", f"Croquis enregistré dans :\n{dest}", parent=self)
        except Exception as ex:
            messagebox.showinfo("Enregistrer le croquis", f"Impossible d'enregistrer : {ex}", parent=self)

    def _open_sketch_editor(self) -> None:
        folder = os.path.join(_documents_dir(), "Padawan_Croquis")
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, self._current_sketch["filename"])
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self._current_sketch["code"])
        except Exception as ex:
            messagebox.showinfo("Ouvrir dans l'éditeur", f"Impossible de préparer le fichier : {ex}", parent=self)
            return
        try:
            if IS_WIN:
                os.startfile(path)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            try:
                subprocess.Popen(["notepad.exe", path], creationflags=NOWIN)
            except Exception as ex:
                messagebox.showinfo("Ouvrir dans l'éditeur", f"Fichier prêt ici :\n{path}\n({ex})", parent=self)


    # ------------------------------------------------- Onglet : 📈 Courbe (FOR-49)
    def _build_curve_tab(self) -> None:
        C, A = self.C, self.A
        self._curve: Dict[str, List[Tuple[float, float]]] = {}
        self._curve_demo = False
        f = tk.Frame(self._body, bg=C["BG"])
        self._tabs["courbe"] = f
        top = tk.Frame(f, bg=C["CARD"], padx=12, pady=10, highlightthickness=1, highlightbackground=C["LINE"])
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="Signal :", bg=C["CARD"], fg=C["TEXT"], font=A.FONT_BOLD).pack(side="left")
        self.v_curve_sig = tk.StringVar(value="")
        self.cb_curve = ttk.Combobox(top, textvariable=self.v_curve_sig, width=24, state="readonly", font=A.FONT_BODY)
        self.cb_curve.pack(side="left", padx=(6, 10))
        self.cb_curve.bind("<<ComboboxSelected>>", lambda _e: self._draw_curve())
        A.mk_btn(top, "🧪 Démo Jardin (12 points)", self._curve_demo_jardin, style="ok",
                 tip="Affiche une démo : le sol sèche de 72 % à 22 %, puis l'arrosage le remonte à 64 %. "
                     "Aucun signal n'est envoyé et rien n'est déclenché.").pack(side="left", padx=(0, 8))
        A.mk_btn(top, "🧹 Effacer", self._curve_clear, style="ghost",
                 tip="Vide les mesures gardées en mémoire pour la courbe.").pack(side="left")
        self.lbl_curve = tk.Label(f, text="", bg=C["PANEL"], fg=C["ACC2"], font=A.FONT_BODY, anchor="w",
                                  justify="left", padx=12, pady=6, wraplength=1000)
        self.lbl_curve.pack(fill="x", pady=(0, 8))
        self.cv_curve = tk.Canvas(f, bg="#0b1220", highlightthickness=1, highlightbackground=C["LINE"])
        self.cv_curve.pack(fill="both", expand=True)
        self.cv_curve.bind("<Configure>", lambda _e: self._draw_curve())
        self._draw_curve()

    def curve_add(self, signal: str, value: float, demo: bool = False) -> None:
        sig = (signal or "mesure").strip().lower()
        pts = self._curve.setdefault(sig, [])
        pts.append((time.time(), float(value)))
        if len(pts) > COURBE_MAX:
            del pts[:len(pts) - COURBE_MAX]
        if not demo:
            self._curve_demo = False
        vals = list(self.cb_curve.cget("values") or [])
        if sig not in vals:
            vals.append(sig)
            self.cb_curve.configure(values=vals)
        if not self.v_curve_sig.get() or not demo:
            if not self.v_curve_sig.get() or sig != self.v_curve_sig.get():
                if not demo or not self.v_curve_sig.get():
                    self.v_curve_sig.set(sig)
        if self._tabs.get("courbe") is not None and self._tabs["courbe"].winfo_ismapped():
            self._draw_curve()

    def _curve_feed_line(self, raw_line: str) -> None:
        try:
            m = numeric_measure(parse_arduino_line(raw_line))
            if m:
                self.curve_add(m[0], m[1])
        except Exception:
            pass

    def _curve_feed_sim(self, res: Dict[str, Any]) -> None:
        try:
            ev = res.get("event") or {}
            topic_chose = str(ev.get("chose") or "") if res.get("source") == "wifi" else ""
            parsed = dict(res.get("parsed") or {})
            m = numeric_measure(parsed, topic_chose)
            if m is None and parsed.get("kind") == "kv" and topic_chose:
                m = numeric_measure(parsed)
            if m:
                sig = m[0]
                if res.get("source") == "wifi" and topic_chose and parsed.get("kind") == "kv" \
                        and sig == str(parsed.get("chose_clean") or ""):
                    sig = topic_chose if topic_chose not in ("+", "#") else sig
                self.curve_add(sig, m[1])
        except Exception:
            pass

    def _curve_demo_jardin(self) -> None:
        self._curve["humidite_sol"] = []
        self._curve_demo = True
        base = time.time() - 11 * 60
        for i, v in enumerate(DEMO_JARDIN):
            self._curve["humidite_sol"].append((base + i * 60, float(v)))
        vals = list(self.cb_curve.cget("values") or [])
        if "humidite_sol" not in vals:
            vals.append("humidite_sol")
            self.cb_curve.configure(values=vals)
        self.v_curve_sig.set("humidite_sol")
        self._draw_curve()

    def _curve_clear(self) -> None:
        self._curve.clear()
        self._curve_demo = False
        self.cb_curve.configure(values=[])
        self.v_curve_sig.set("")
        self._draw_curve()

    def _draw_curve(self) -> None:
        cv = self.cv_curve
        cv.delete("all")
        w = max(cv.winfo_width(), 400)
        h = max(cv.winfo_height(), 240)
        sig = self.v_curve_sig.get()
        pts = self._curve.get(sig) or []
        if not pts:
            self.lbl_curve.configure(text="📈 Aucune mesure pour l'instant. Branche une carte et écoute-la dans le Moniteur, "
                                         "simule un signal, ou clique « 🧪 Démo Jardin (12 points) ».")
            cv.create_text(w / 2, h / 2, text="La courbe apparaîtra ici", fill="#6f7d99", font=("Segoe UI", 14))
            return
        seuils = seuils_pour_signal(read_config(), sig)
        seuil_exemple = False
        if not seuils and self._curve_demo:
            # démo : aucune règle configurée pour ce signal -> montrer le seuil de l'exemple prêt (Jardin < 35)
            for ex in example_catalog():
                for rr in ex["regles"]:
                    for sv, op, _n in seuils_pour_signal({"regles": [rr]}, sig):
                        if (sv, op) not in [(a, b) for a, b, _c in seuils]:
                            seuils.append((sv, op, "exemple " + ex["titre"] + " — pas encore ajouté"))
            seuil_exemple = bool(seuils)
        vals = [v for _t, v in pts]
        lo = min(vals + [sv for sv, _o, _n in seuils])
        hi = max(vals + [sv for sv, _o, _n in seuils])
        if hi - lo < 1e-9:
            lo -= 1
            hi += 1
        marge = (hi - lo) * 0.12
        lo -= marge
        hi += marge
        left, right, top, bottom = 64, w - 24, 22, h - 40
        for i in range(5):
            y = top + (bottom - top) * i / 4
            val = hi - (hi - lo) * i / 4
            cv.create_line(left, y, right, y, fill="#1d2a40")
            cv.create_text(left - 8, y, text=f"{val:.0f}", fill="#8fa0bf", font=("Segoe UI", 9), anchor="e")
        n = len(pts)
        t0 = pts[0][0]
        t1 = pts[-1][0]

        def X(i: int) -> float:
            return left + (right - left) * (i / max(1, n - 1))

        def Y(v: float) -> float:
            return bottom - (bottom - top) * (v - lo) / (hi - lo)

        for i in range(0, n, max(1, n // 6)):
            dtm = pts[i][0] - t1
            lab = "maintenant" if abs(dtm) < 1 else (f"−{int(round(-dtm / 60))} min" if abs(dtm) >= 60 else f"−{int(round(-dtm))} s")
            cv.create_text(X(i), bottom + 16, text=lab, fill="#8fa0bf", font=("Segoe UI", 9))
        for sv, op, nom in seuils:
            y = Y(sv)
            cv.create_line(left, y, right, y, fill="#ff9f2e", width=2, dash=(6, 4))
            cv.create_text(right - 4, y - 10, text=f"seuil {op} {sv:g}", fill="#ff9f2e", font=("Segoe UI", 9, "bold"), anchor="e")
        coords: List[float] = []
        for i, (_t, v) in enumerate(pts):
            coords.extend([X(i), Y(v)])
        if len(coords) >= 4:
            cv.create_line(*coords, fill="#3fe0c8", width=3, smooth=True)
        for i, (_t, v) in enumerate(pts):
            cv.create_oval(X(i) - 4, Y(v) - 4, X(i) + 4, Y(v) + 4, fill="#b8fff2", outline="#3fe0c8")
        cv.create_text(left, 10, text=f"{_signal_icon(sig)} {sig} — {n} mesure(s)", fill="#7cc4ff",
                       font=("Segoe UI", 10, "bold"), anchor="w")
        seuil_txt = ""
        if seuils:
            seuil_txt = "   ·   seuil : " + ", ".join(f"{op} {sv:g} ({nom})" for sv, op, nom in seuils)
        demo_txt = "   ·   démo (aucun signal envoyé)" if self._curve_demo and sig == "humidite_sol" else ""
        self.lbl_curve.configure(
            text=f"📈 {sig} : min {min(vals):g}   ·   max {max(vals):g}   ·   dernière {vals[-1]:g}"
                 f"   ·   {n} / {COURBE_MAX} mesures gardées{seuil_txt}{demo_txt}")

    def _on_close(self) -> None:
        self._stop_worker()
        try:
            self.destroy()
        except Exception:
            pass
