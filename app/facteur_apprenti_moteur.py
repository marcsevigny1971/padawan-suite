# -*- coding: utf-8 -*-
"""
L'Apprenti — moteur local de routines Windows pour Facteur (Padawan Suite).

100 % local, gratuit, sans internet, sans port réseau ouvert.
- Étape 1 (Mains)      : ouvrir, attendre/placer une fenêtre, cliquer par nom (Windows UI Automation),
                         écrire du texte, raccourcis sûrs, pause, rangement sûr de fichiers (aperçu + annulation).
                         Vérification après chaque étape, arrêt après 2 échecs, mode essai, arrêt d'urgence global.
- Étape 2 (Montre-moi) : enregistrement volontaire (Win32 WH_MOUSE_LL + WH_KEYBOARD_LL + UIA) avec indicateur
                         visible, filtrage des mots de passe et fenêtres bancaires/connexion, étapes en français.
- Étape 3 (Déclencheurs): heure, arrivée de fichier, signal Arduino/Facteur — uniquement par identifiant
                         de routine déjà approuvée (hash SHA-256), jamais de commande externe,
                         refus si écran verrouillé, compte à rebours annulable.
- Étape 4 (IA locale)  : Ollama sur 127.0.0.1 uniquement (qwen2.5:7b), plan JSON strict validé par liste
                         blanche, aucune commande CMD/PowerShell, rien ne s'exécute sans approbation.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import fnmatch
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

IS_WIN = sys.platform.startswith("win")
if IS_WIN:
    from ctypes import wintypes

APPRENTI_VER = "1.1"
APP_TITLE = "L'Apprenti — Assistant de routines"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
OLLAMA_MODEL_DEFAULT = "qwen2.5:7b"

# ================================================================ dépendances optionnelles
try:
    import uiautomation as auto  # type: ignore
    UIA_AVAILABLE = True
except Exception:
    auto = None  # type: ignore
    UIA_AVAILABLE = False

try:
    import pyautogui  # type: ignore
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.05
    PYAUTOGUI_AVAILABLE = True
except Exception:
    pyautogui = None  # type: ignore
    PYAUTOGUI_AVAILABLE = False

try:
    import win32gui  # type: ignore
    import win32con  # type: ignore
    import win32api  # type: ignore
    import win32process  # type: ignore
    WIN32_AVAILABLE = True
except Exception:
    win32gui = win32con = win32api = win32process = None  # type: ignore
    WIN32_AVAILABLE = False

# ================================================================ listes blanches & sécurité
ALLOWED_ACTIONS = (
    "ouvrir",
    "attendre_fenetre",
    "placer_fenetre",
    "cliquer_bouton",
    "ecrire_texte",
    "raccourci",
    "pause",
    "ranger_fichiers",
)

ACTION_LABELS_FR = {
    "ouvrir": "📂 Ouvrir un programme, dossier ou fichier",
    "attendre_fenetre": "🪟 Attendre une fenêtre",
    "placer_fenetre": "📐 Placer une fenêtre à l'écran",
    "cliquer_bouton": "👆 Cliquer un bouton par son nom",
    "ecrire_texte": "⌨️ Écrire du texte",
    "raccourci": "⚡ Appuyer sur un raccourci clavier",
    "pause": "⏱️ Faire une pause",
    "ranger_fichiers": "🧹 Ranger des fichiers (sûr, annulable)",
}

ALLOWED_POSITIONS = {
    "gauche": "Moitié gauche",
    "droite": "Moitié droite",
    "plein_ecran": "Plein écran",
    "centre": "Centrée",
    "haut_gauche": "Quart haut-gauche",
    "haut_droite": "Quart haut-droite",
    "bas_gauche": "Quart bas-gauche",
    "bas_droite": "Quart bas-droite",
}

ALLOWED_CONTROL_TYPES = {
    "Tout": None,
    "Bouton": "ButtonControl",
    "Menu": "MenuItemControl",
    "Onglet": "TabItemControl",
    "Case": "CheckBoxControl",
    "Lien": "HyperlinkControl",
    "Champ": "EditControl",
    "Liste": "ListItemControl",
}

# Programmes sympathiques ouvrables par nom simple (sans jamais passer par cmd/powershell)
SAFE_PROGRAMS = {
    "bloc-notes": ("notepad.exe", "Bloc-notes"),
    "notepad": ("notepad.exe", "Bloc-notes"),
    "calculatrice": ("calc.exe", "Calculatrice"),
    "calc": ("calc.exe", "Calculatrice"),
    "paint": ("mspaint.exe", "Paint"),
    "explorateur": ("explorer.exe", "Explorateur Windows"),
    "explorer": ("explorer.exe", "Explorateur Windows"),
    "telechargements": ("__DOWNLOADS__", "Dossier Téléchargements"),
    "téléchargements": ("__DOWNLOADS__", "Dossier Téléchargements"),
    "documents": ("__DOCUMENTS__", "Dossier Documents"),
    "bureau": ("__DESKTOP__", "Dossier Bureau"),
    "images": ("__PICTURES__", "Dossier Images"),
}

# Raccourcis clavier sûrs autorisés
ALLOWED_SHORTCUTS = {
    "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+A", "Ctrl+Z", "Ctrl+Y",
    "Ctrl+S", "Ctrl+N", "Ctrl+O", "Ctrl+P", "Ctrl+F", "Ctrl+H", "Ctrl+W", "Ctrl+T",
    "Entrée", "Tab", "Maj+Tab", "Échap", "Espace", "Retour", "Suppr",
    "Haut", "Bas", "Gauche", "Droite", "Début", "Fin", "PageHaut", "PageBas",
    "F2", "F5", "Alt+F4",
}

# Raccourcis qui demandent confirmation avant d'agir
CONFIRM_SHORTCUTS = {"Suppr", "Alt+F4"}

# Programmes / shells interdits dans l'action « ouvrir » (sécurité IA & routines)
BLOCKED_EXECUTABLES = (
    "cmd.exe", "cmd", "powershell.exe", "powershell", "pwsh.exe", "pwsh",
    "wscript.exe", "cscript.exe", "mshta.exe", "regedit.exe", "reg.exe",
    "net.exe", "netsh.exe", "bcdedit.exe", "diskpart.exe", "format.com",
    "schtasks.exe", "sc.exe", "wmic.exe", "rundll32.exe", "certutil.exe",
    "bitsadmin.exe", "bash.exe", "wsl.exe",
)

# Fenêtres bancaires, gestionnaires de mots de passe et pages de connexion (REFUS FERME)
BLOCKED_WINDOW_PATTERNS = (
    # Banques québécoises / canadiennes / paiement
    "desjardins", "accesd", "accèsd", "banque nationale", "bnc.ca", "rbc", "banque royale",
    "royal bank", "td canada", "easyweb", "bmo", "banque de montréal", "banque de montreal",
    "scotia", "banque scotia", "cibc", "tangerine", "eq bank", "laurentienne",
    "wealthsimple", "questrade", "paypal", "interac", "stripe", "visa", "mastercard",
    "american express", "amex", "impôt", "impot", "revenu québec", "revenu quebec",
    "agence du revenu", "mon dossier", "clicsequr", "clicséqur", "gc.ca",
    # Gestionnaires de mots de passe et sécurité Windows
    "keepass", "bitwarden", "1password", "lastpass", "dashlane", "nordpass", "roboform",
    "contrôle de compte d'utilisateur", "user account control", "sécurité windows",
    "windows security", "gestionnaire d'identification", "credential manager",
    # Pages de connexion / authentification
    "connexion", "se connecter", "sign in", "log in", "login", "authentification",
    "authentication", "mot de passe", "password", "vérification en deux étapes",
    "two-factor", "2fa", "code de sécurité", "security code", "oauth",
)

# Mots-clés dans les noms de champs qui indiquent un champ mot de passe / secret
PASSWORD_FIELD_PATTERNS = (
    "mot de passe", "password", "passwd", "passphrase", "pin", "nip",
    "code secret", "cvv", "cvc", "numéro de carte", "card number", "secret",
)

# Mots-clés dans les noms de boutons qui exigent une confirmation explicite
SENSITIVE_BUTTON_PATTERNS = (
    "supprimer", "effacer", "delete", "remove", "vider", "corbeille", "trash",
    "envoyer", "send", "publier", "publish", "poster", "post", "partager",
    "acheter", "buy", "payer", "pay", "commander", "order", "checkout", "valider le paiement",
    "écraser", "ecraser", "remplacer", "replace", "overwrite", "formater", "format",
    "désinstaller", "desinstaller", "uninstall", "fermer définitivement",
)

# Types de fichiers pour le rangement sûr (même logique simple que Facteur)
FILE_TYPE_MAP = {
    "Images": (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg", ".ico"),
    "PDF": (".pdf",),
    "Documents": (".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".xls", ".xlsx", ".csv", ".ppt", ".pptx"),
    "Vidéos": (".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v"),
    "Audio": (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma"),
    "Archives": (".zip", ".rar", ".7z", ".tar", ".gz"),
    "Installateurs": (".exe", ".msi", ".msix"),
}

ROUTINE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

# ================================================================ chemins privés (hors FTP_HOME)
def apprenti_data_dir() -> str:
    """Dossier privé des routines et journaux (JAMAIS sous FTP_HOME)."""
    env = os.environ.get("APPRENTI_DATA", "").strip()
    if env:
        d = os.path.abspath(env)
    elif os.path.isdir(r"C:\web_private"):
        d = os.path.join(r"C:\web_private", "facteur", "apprenti")
    else:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Padawan", "facteur", "apprenti")
    os.makedirs(d, exist_ok=True)
    return d


def routines_path() -> str:
    return os.path.join(apprenti_data_dir(), "routines.json")


def undo_log_path() -> str:
    return os.path.join(apprenti_data_dir(), "annulations.json")


def history_log_path() -> str:
    return os.path.join(apprenti_data_dir(), "apprenti.log")


def _known_folder_registry(*names: str) -> str:
    """FOR-48 : repli registre HKCU\\...\\Explorer\\User Shell Folders."""
    if not IS_WIN:
        return ""
    try:
        import winreg  # type: ignore
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            for name in names:
                try:
                    val, _t = winreg.QueryValueEx(k, name)
                except OSError:
                    continue
                val = os.path.expandvars(str(val or "")).strip()
                if val and "%" not in val:
                    return val
    except Exception:
        pass
    return ""


def _known_folder_api(guid: Tuple[int, int, int, Tuple[int, ...]]) -> str:
    if not IS_WIN:
        return ""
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
            return val or ""
    except Exception:
        pass
    return ""


def known_folder(kind: str) -> str:
    """FOR-48 : vrais dossiers Windows, quelle que soit la langue (Téléchargements / Downloads)
    et même s'ils ont été déplacés (D:, OneDrive...)."""
    home = os.path.expanduser("~")
    if kind == "__DOWNLOADS__":
        v = _known_folder_api((0x374DE290, 0x123F, 0x4565, (0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B)))
        v = v or _known_folder_registry("{374DE290-123F-4565-9164-39C4925E467B}")
        if v:
            return v
        for n in ("Téléchargements", "Telechargements"):
            if os.path.isdir(os.path.join(home, n)):
                return os.path.join(home, n)
        return os.path.join(home, "Downloads")
    if kind == "__DOCUMENTS__":
        v = _known_folder_api((0xFDD39AD0, 0x238F, 0x46AF, (0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7)))
        v = v or _known_folder_registry("Personal", "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")
        if v:
            return v
        for n in ("Documents", "Mes documents"):
            if os.path.isdir(os.path.join(home, n)):
                return os.path.join(home, n)
        return os.path.join(home, "Documents")
    if kind == "__DESKTOP__":
        od = os.path.join(home, "OneDrive", "Desktop")
        return od if os.path.isdir(od) else os.path.join(home, "Desktop")
    if kind == "__PICTURES__":
        return os.path.join(home, "Pictures")
    return home


def log_event(level: str, msg: str) -> None:
    try:
        ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(history_log_path(), "a", encoding="utf-8") as fh:
            fh.write(f"{ts} [{level}] {msg}\n")
    except Exception:
        pass


# ================================================================ fonctions de sécurité
def is_blocked_window(title: str, proc_name: str = "") -> Tuple[bool, str]:
    """Refuse les fenêtres bancaires, de connexion et de mots de passe."""
    hay = f"{title or ''} {proc_name or ''}".lower()
    for pat in BLOCKED_WINDOW_PATTERNS:
        if pat in hay:
            return True, f"Fenêtre protégée refusée pour ta sécurité (« {pat} » détecté)."
    return False, ""


def is_password_control_info(name: str = "", control_type: str = "", is_password: bool = False,
                             automation_id: str = "") -> Tuple[bool, str]:
    if is_password:
        return True, "Champ mot de passe détecté (ignoré pour ta sécurité)."
    hay = f"{name or ''} {automation_id or ''}".lower()
    for pat in PASSWORD_FIELD_PATTERNS:
        if pat in hay:
            return True, f"Champ sensible (« {pat} ») ignoré pour ta sécurité."
    return False, ""


def is_sensitive_button(name: str) -> Tuple[bool, str]:
    low = (name or "").lower()
    for pat in SENSITIVE_BUTTON_PATTERNS:
        if pat in low:
            return True, pat
    return False, ""


def is_blocked_target(target: str) -> Tuple[bool, str]:
    raw = (target or "").strip().strip('"')
    if not raw:
        return True, "Cible vide."
    # Refuse toute tentative d'injection shell
    for bad in ("|", "&", ";", "`", "$(", "\n", "\r"):
        if bad in raw:
            return True, f"Caractère interdit dans la cible (« {bad} »)."
    base = os.path.basename(raw.replace("/", "\\")).lower()
    stem, ext = os.path.splitext(base)
    blocked_exts = {
        ".ps1", ".psm1", ".psd1", ".bat", ".cmd", ".vbs", ".vbe",
        ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi", ".msp",
        ".scr", ".reg", ".com", ".pif", ".cpl",
    }
    if base in BLOCKED_EXECUTABLES or (stem + ".exe") in BLOCKED_EXECUTABLES or ext in blocked_exts:
        return True, f"L'ouverture de « {base} » est bloquée pour ta sécurité."
    return False, ""


def is_screen_locked() -> bool:
    """Retourne True si la session Windows est verrouillée (pas de lancement auto)."""
    if not IS_WIN:
        return False
    try:
        user32 = ctypes.windll.user32
        h = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
        if not h:
            return True
        user32.CloseDesktop(h)
        return False
    except Exception:
        return True


def user_idle_seconds() -> float:
    """Nombre de secondes depuis la dernière action souris/clavier de l'utilisateur."""
    if not IS_WIN:
        return 999.0
    try:
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint32)]
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick = ctypes.windll.kernel32.GetTickCount()
            diff = (tick - lii.dwTime) & 0xFFFFFFFF
            return diff / 1000.0
    except Exception:
        pass
    return 0.0


# ================================================================ validation & approbation
def compute_steps_hash(etapes: List[Dict[str, Any]]) -> str:
    canon = json.dumps(etapes, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def is_routine_approved(routine: Dict[str, Any]) -> bool:
    if not isinstance(routine, dict):
        return False
    if not routine.get("approuvee"):
        return False
    etapes = routine.get("etapes")
    if not isinstance(etapes, list) or not etapes:
        return False
    expected = compute_steps_hash(etapes)
    return bool(routine.get("hash_approbation")) and routine.get("hash_approbation") == expected


def approve_routine(routine: Dict[str, Any]) -> Dict[str, Any]:
    ok, errs = validate_plan(routine.get("etapes") or [])
    if not ok:
        raise ValueError("Impossible d'approuver : " + "; ".join(errs))
    routine["approuvee"] = True
    routine["hash_approbation"] = compute_steps_hash(routine["etapes"])
    routine["approuvee_le"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return routine


def revoke_approval(routine: Dict[str, Any]) -> Dict[str, Any]:
    routine["approuvee"] = False
    routine["hash_approbation"] = ""
    return routine


def validate_step(step: Any, idx: int = 1) -> Tuple[bool, str]:
    if not isinstance(step, dict):
        return False, f"Étape {idx} : format invalide."
    act = step.get("action")
    if act not in ALLOWED_ACTIONS:
        return False, f"Étape {idx} : action « {act} » non autorisée (hors liste blanche)."
    if act == "ouvrir":
        cible = str(step.get("cible") or "").strip()
        blocked, why = is_blocked_target(cible)
        if blocked:
            return False, f"Étape {idx} (ouvrir) : {why}"
    elif act == "attendre_fenetre":
        titre = str(step.get("titre") or "").strip()
        if not titre:
            return False, f"Étape {idx} (attendre_fenetre) : titre de fenêtre manquant."
        blk, why = is_blocked_window(titre)
        if blk:
            return False, f"Étape {idx} : {why}"
        try:
            d = float(step.get("delai", 10))
            if not (0.5 <= d <= 60):
                return False, f"Étape {idx} : délai doit être entre 0,5 et 60 secondes."
        except Exception:
            return False, f"Étape {idx} : délai invalide."
    elif act == "placer_fenetre":
        titre = str(step.get("titre") or "").strip()
        pos = str(step.get("position") or "").strip()
        if not titre:
            return False, f"Étape {idx} (placer_fenetre) : titre manquant."
        blk, why = is_blocked_window(titre)
        if blk:
            return False, f"Étape {idx} : {why}"
        if pos not in ALLOWED_POSITIONS:
            return False, f"Étape {idx} : position « {pos} » inconnue."
    elif act == "cliquer_bouton":
        nom = str(step.get("nom") or "").strip()
        fen = str(step.get("fenetre") or "").strip()
        if not nom:
            return False, f"Étape {idx} (cliquer_bouton) : nom du bouton manquant (on ne devine pas par coordonnées)."
        if fen:
            blk, why = is_blocked_window(fen)
            if blk:
                return False, f"Étape {idx} : {why}"
        is_pw, why = is_password_control_info(name=nom)
        if is_pw:
            return False, f"Étape {idx} : {why}"
        tc = str(step.get("type_controle") or "Tout")
        if tc not in ALLOWED_CONTROL_TYPES:
            return False, f"Étape {idx} : type de contrôle « {tc} » inconnu."
    elif act == "ecrire_texte":
        texte = str(step.get("texte") or "")
        if not texte:
            return False, f"Étape {idx} (ecrire_texte) : texte vide."
        if len(texte) > 4000:
            return False, f"Étape {idx} : texte trop long (max 4000 caractères)."
        fen = str(step.get("fenetre") or "").strip()
        if fen:
            blk, why = is_blocked_window(fen)
            if blk:
                return False, f"Étape {idx} : {why}"
        champ = str(step.get("champ") or "").strip()
        if champ:
            is_pw, why = is_password_control_info(name=champ)
            if is_pw:
                return False, f"Étape {idx} : {why}"
    elif act == "raccourci":
        touches = str(step.get("touches") or "").strip()
        if touches not in ALLOWED_SHORTCUTS:
            return False, f"Étape {idx} : raccourci « {touches} » non autorisé."
        fen = str(step.get("fenetre") or "").strip()
        if fen:
            blk, why = is_blocked_window(fen)
            if blk:
                return False, f"Étape {idx} : {why}"
    elif act == "pause":
        try:
            sec = float(step.get("secondes", 1))
            if not (0.1 <= sec <= 60):
                return False, f"Étape {idx} : pause doit être entre 0,1 et 60 secondes."
        except Exception:
            return False, f"Étape {idx} : durée de pause invalide."
    elif act == "ranger_fichiers":
        dossier = str(step.get("dossier") or "").strip()
        if not dossier:
            return False, f"Étape {idx} (ranger_fichiers) : dossier manquant."
        # Refuse les dossiers système sensibles
        low = dossier.lower().replace("/", "\\")
        for forbidden in ("c:\\windows", "c:\\program files", "c:\\web_private", "c:\\programdata"):
            if low.startswith(forbidden):
                return False, f"Étape {idx} : rangement refusé dans le dossier protégé « {dossier} »."
    return True, ""


def validate_plan(etapes: Any) -> Tuple[bool, List[str]]:
    if not isinstance(etapes, list) or not etapes:
        return False, ["Le plan ne contient aucune étape."]
    if len(etapes) > 50:
        return False, ["Trop d'étapes (maximum 50 par routine)."]
    errs = []
    for i, st in enumerate(etapes, 1):
        ok, msg = validate_step(st, i)
        if not ok:
            errs.append(msg)
    return (len(errs) == 0), errs


def describe_step_fr(step: Dict[str, Any]) -> str:
    """Description claire en français simple pour un débutant."""
    act = step.get("action") or ""
    if act == "ouvrir":
        c = step.get("cible") or "?"
        low = c.lower()
        if low in SAFE_PROGRAMS:
            return f"Ouvrir {SAFE_PROGRAMS[low][1]}"
        return f"Ouvrir « {c} »"
    if act == "attendre_fenetre":
        return f"Attendre la fenêtre « {step.get('titre') or '?'} » (max {step.get('delai', 10)} s)"
    if act == "placer_fenetre":
        pos_fr = ALLOWED_POSITIONS.get(step.get("position") or "", step.get("position") or "?")
        return f"Placer « {step.get('titre') or '?'} » → {pos_fr}"
    if act == "cliquer_bouton":
        fen = step.get("fenetre") or ""
        tc = step.get("type_controle") or "Tout"
        where = f" dans « {fen} »" if fen else ""
        kind = f" ({tc.lower()})" if tc != "Tout" else ""
        return f"Cliquer sur « {step.get('nom') or '?'} »{kind}{where}"
    if act == "ecrire_texte":
        t = str(step.get("texte") or "")
        extrait = (t[:40] + "…") if len(t) > 40 else t
        extrait = extrait.replace("\n", " ↵ ")
        champ = f" dans le champ « {step.get('champ')} »" if step.get("champ") else ""
        return f"Écrire « {extrait} »{champ}"
    if act == "raccourci":
        return f"Appuyer sur {step.get('touches') or '?'}"
    if act == "pause":
        return f"Attendre {step.get('secondes', 1)} seconde(s)"
    if act == "ranger_fichiers":
        mode = " (aperçu seulement)" if step.get("apercu_seulement") else ""
        motif = f" [{step.get('motif')}]" if step.get("motif") else ""
        return f"Ranger les fichiers de « {step.get('dossier') or 'Téléchargements'} » par type{motif}{mode}"
    return f"Action : {act}"


# ================================================================ exemples prêts à essayer
def sample_routines() -> List[Dict[str, Any]]:
    samples = [
        {
            "id": "exemple_bloc_notes",
            "nom": "📝 Dire bonjour dans le Bloc-notes",
            "description": "Un premier essai tout doux : ouvre le Bloc-notes et écrit un petit mot sympathique. N'enregistre rien, ne touche à aucun fichier.",
            "exemple": True,
            "etapes": [
                {"action": "ouvrir", "cible": "Bloc-notes"},
                {"action": "attendre_fenetre", "titre": "Bloc-notes", "delai": 8},
                {"action": "pause", "secondes": 0.4},
                {"action": "ecrire_texte", "fenetre": "Bloc-notes",
                 "texte": "Bonjour Marc !\nL'Apprenti fonctionne super bien sur ton PC, 100 % local."},
            ],
            "declencheur": {"type": "aucun"},
        },
        {
            "id": "exemple_cote_a_cote",
            "nom": "🪟 Deux fenêtres côte à côte",
            "description": "Ouvre le Bloc-notes à gauche et la Calculatrice à droite, bien alignés à l'écran.",
            "exemple": True,
            "etapes": [
                {"action": "ouvrir", "cible": "Bloc-notes"},
                {"action": "attendre_fenetre", "titre": "Bloc-notes", "delai": 8},
                {"action": "placer_fenetre", "titre": "Bloc-notes", "position": "gauche"},
                {"action": "ouvrir", "cible": "Calculatrice"},
                {"action": "attendre_fenetre", "titre": "Calculatrice", "delai": 8},
                {"action": "placer_fenetre", "titre": "Calculatrice", "position": "droite"},
            ],
            "declencheur": {"type": "aucun"},
        },
        {
            "id": "exemple_apercu_telechargements",
            "nom": "🧹 Aperçu du rangement de Téléchargements",
            "description": "Regarde ce qu'il y a dans Téléchargements et montre comment les ranger par type (Images, PDF, Documents…) sans rien déplacer.",
            "exemple": True,
            "etapes": [
                {"action": "ranger_fichiers", "dossier": "Téléchargements", "apercu_seulement": True},
            ],
            "declencheur": {"type": "aucun"},
        },
        {
            "id": "exemple_espace_travail",
            "nom": "🗂 Ouvrir mon espace de travail",
            "description": "Ouvre ton dossier Documents à gauche et un Bloc-notes à droite pour prendre des notes.",
            "exemple": True,
            "etapes": [
                {"action": "ouvrir", "cible": "Documents"},
                {"action": "attendre_fenetre", "titre": "Documents", "delai": 8},
                {"action": "placer_fenetre", "titre": "Documents", "position": "gauche"},
                {"action": "ouvrir", "cible": "Bloc-notes"},
                {"action": "attendre_fenetre", "titre": "Bloc-notes", "delai": 8},
                {"action": "placer_fenetre", "titre": "Bloc-notes", "position": "droite"},
            ],
            "declencheur": {"type": "aucun"},
        },
    ]
    for r in samples:
        r["approuvee"] = False
        r["hash_approbation"] = ""
        r["creee_le"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return samples


class RoutineStore:
    """Stockage JSON privé des routines (C:\\web_private\\facteur\\apprenti\\routines.json)."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or routines_path()
        self.routines: List[Dict[str, Any]] = []
        self.meta: Dict[str, Any] = {}
        self.load()

    def load(self) -> List[Dict[str, Any]]:
        if os.path.isfile(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and isinstance(data.get("routines"), list):
                    self.routines = data["routines"]
                    self.meta = {k: v for k, v in data.items() if k not in ("version", "routines")}
                    self._deliver_new_examples()
                    return self.routines
            except Exception as e:
                log_event("ERREUR", f"Lecture routines.json : {e}")
        self.routines = sample_routines()
        self.meta = {"exemples_livres": [r["id"] for r in self.routines]}
        self.save()
        return self.routines

    def _deliver_new_examples(self) -> None:
        """Ajoute UNE SEULE FOIS les nouveaux exemples de la v1.1 (livrés « À approuver »).

        Ne modifie, ne duplique et n'écrase jamais les routines existantes (ni leurs approbations).
        Un exemple supprimé par Marc ne revient pas (mémorisé dans « exemples_livres »).
        """
        try:
            delivered = set(self.meta.get("exemples_livres") or [])
            existing_ids = {r.get("id") for r in self.routines if isinstance(r, dict)}
            delivered |= {i for i in existing_ids if isinstance(i, str) and i.startswith("exemple_")}
            added = []
            for s in extra_sample_routines_v11():
                if s["id"] in delivered or s["id"] in existing_ids:
                    continue
                self.routines.append(s)
                added.append(s["id"])
            new_delivered = sorted(delivered | {s["id"] for s in extra_sample_routines_v11()}
                                   | {s["id"] for s in sample_routines()})
            if added or list(self.meta.get("exemples_livres") or []) != new_delivered:
                self.meta["exemples_livres"] = new_delivered
                self.save()
                if added:
                    log_event("INFO", f"Nouveaux exemples ajoutés (à approuver) : {', '.join(added)}")
        except Exception as e:
            log_event("ERREUR", f"Ajout des nouveaux exemples : {e}")

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        data: Dict[str, Any] = {"version": 1, "routines": self.routines}
        for k, v in (self.meta or {}).items():
            if k not in ("version", "routines"):
                data[k] = v
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def get(self, routine_id: str) -> Optional[Dict[str, Any]]:
        if not routine_id or not ROUTINE_ID_RE.match(routine_id):
            return None
        for r in self.routines:
            if r.get("id") == routine_id:
                return r
        return None

    def upsert(self, routine: Dict[str, Any], keep_approval_if_unchanged: bool = True) -> Dict[str, Any]:
        rid = str(routine.get("id") or "").strip()
        if not rid or not ROUTINE_ID_RE.match(rid):
            rid = "r_" + uuid.uuid4().hex[:8]
            routine["id"] = rid
        existing = self.get(rid)
        if existing is not None:
            if keep_approval_if_unchanged and is_routine_approved(existing):
                if compute_steps_hash(routine.get("etapes") or []) != existing.get("hash_approbation"):
                    revoke_approval(routine)
            else:
                if not is_routine_approved(routine):
                    revoke_approval(routine)
            idx = self.routines.index(existing)
            self.routines[idx] = routine
        else:
            if not is_routine_approved(routine):
                revoke_approval(routine)
            routine.setdefault("creee_le", dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            self.routines.append(routine)
        self.save()
        return routine

    def delete(self, routine_id: str) -> bool:
        r = self.get(routine_id)
        if r is None:
            return False
        self.routines.remove(r)
        self.save()
        return True


# ================================================================ arrêt d'urgence global (Win32)
class EmergencyStop:
    """Touche d'arrêt d'urgence globale (Ctrl+Alt+Échap et Pause) + bouton STOP."""

    def __init__(self, on_stop: Optional[Callable[[], None]] = None) -> None:
        self.ev = threading.Event()
        self.on_stop = on_stop
        self._thread: Optional[threading.Thread] = None
        self._stop_thread = threading.Event()
        self._tid: Optional[int] = None

    def reset(self) -> None:
        self.ev.clear()

    def trigger(self, reason: str = "bouton STOP") -> None:
        if not self.ev.is_set():
            self.ev.set()
            log_event("STOP", f"Arrêt d'urgence déclenché ({reason}).")
            if self.on_stop:
                try:
                    self.on_stop()
                except Exception:
                    pass

    def is_triggered(self) -> bool:
        return self.ev.is_set()

    def start_global_hotkey(self) -> None:
        if not IS_WIN or (self._thread and self._thread.is_alive()):
            return
        self._stop_thread.clear()
        self._thread = threading.Thread(target=self._run_hotkey_loop, name="ApprentiStopHotkey", daemon=True)
        self._thread.start()

    def stop_global_hotkey(self) -> None:
        self._stop_thread.set()
        if IS_WIN and self._tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass

    def _run_hotkey_loop(self) -> None:
        user32 = ctypes.windll.user32
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        # ID 1: Ctrl+Alt+Escape (MOD_ALT=1 | MOD_CONTROL=2, VK_ESCAPE=0x1B)
        # ID 2: Pause/Break (VK_PAUSE=0x13)
        r1 = user32.RegisterHotKey(None, 1, 0x0001 | 0x0002, 0x1B)
        r2 = user32.RegisterHotKey(None, 2, 0x0000, 0x13)
        msg = wintypes.MSG()
        try:
            while not self._stop_thread.is_set():
                res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if res <= 0:
                    break
                if msg.message == 0x0312:  # WM_HOTKEY
                    self.trigger("raccourci d'urgence Ctrl+Alt+Échap / Pause")
        finally:
            if r1:
                user32.UnregisterHotKey(None, 1)
            if r2:
                user32.UnregisterHotKey(None, 2)


# ================================================================ utilitaires fenêtres & fichiers
def _work_area() -> Tuple[int, int, int, int]:
    """Zone de travail utile de l'écran principal (sans la barre des tâches, DPI réel)."""
    if IS_WIN:
        try:
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, 1920, 1040


def find_windows_by_title(substr: str) -> List[Tuple[int, str]]:
    """Trouve les fenêtres visibles dont le titre contient substr (insensible à la casse)."""
    if not (IS_WIN and WIN32_AVAILABLE):
        return []
    want = (substr or "").strip().lower()
    if not want:
        return []
    out: List[Tuple[int, str]] = []

    def _cb(hwnd, _):
        try:
            if win32gui.IsWindowVisible(hwnd):
                t = win32gui.GetWindowText(hwnd) or ""
                if t and want in t.lower():
                    out.append((hwnd, t))
        except Exception:
            pass
        return True

    win32gui.EnumWindows(_cb, None)
    return out


def _proc_name_of_hwnd(hwnd: int) -> str:
    if not (IS_WIN and WIN32_AVAILABLE):
        return ""
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            try:
                buf = ctypes.create_unicode_buffer(260)
                sz = wintypes.DWORD(260)
                if ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
                    return os.path.basename(buf.value)
            finally:
                ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        pass
    return ""


def _unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while True:
        cand = f"{base}_{i}{ext}"
        if not os.path.exists(cand):
            return cand
        i += 1


def _folder_for_ext(ext: str) -> str:
    low = (ext or "").lower()
    for cat, exts in FILE_TYPE_MAP.items():
        if low in exts:
            return cat
    return "Autres"


def resolve_folder_alias(dossier: str) -> str:
    low = (dossier or "").strip().lower()
    if low in SAFE_PROGRAMS and SAFE_PROGRAMS[low][0].startswith("__"):
        return known_folder(SAFE_PROGRAMS[low][0])
    return os.path.abspath(os.path.expanduser(dossier))


def plan_file_organization(dossier: str, motif: str = "") -> Tuple[str, List[Tuple[str, str]]]:
    """Calcule l'aperçu des déplacements sans rien toucher (jamais d'écrasement)."""
    root = resolve_folder_alias(dossier)
    if not os.path.isdir(root):
        raise FileNotFoundError(f"Le dossier « {root} » n'existe pas.")
    moves: List[Tuple[str, str]] = []
    reserved = set()
    for entry in sorted(os.listdir(root)):
        src = os.path.join(root, entry)
        if not os.path.isfile(src):
            continue
        if entry.startswith(".") or entry.lower().endswith((".crdownload", ".part", ".tmp", ".partial")):
            continue
        if motif and not fnmatch.fnmatch(entry.lower(), motif.lower()):
            continue
        cat = _folder_for_ext(os.path.splitext(entry)[1])
        dest_dir = os.path.join(root, cat)
        dest = _unique_path(os.path.join(dest_dir, entry))
        while dest.lower() in reserved:
            base, ext = os.path.splitext(dest)
            dest = f"{base}_1{ext}"
        reserved.add(dest.lower())
        moves.append((src, dest))
    return root, moves


def save_undo_batch(moves: List[Tuple[str, str]], label: str = "") -> None:
    p = undo_log_path()
    batches = []
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                batches = json.load(fh)
        except Exception:
            batches = []
    batches.append({
        "id": uuid.uuid4().hex[:8],
        "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "label": label,
        "moves": [[s, d] for s, d in moves],
    })
    batches = batches[-20:]
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(batches, fh, ensure_ascii=False, indent=2)


def undo_last_file_organization() -> Tuple[bool, str]:
    """Annule le dernier rangement de fichiers (remet les fichiers à leur place, sans écraser)."""
    p = undo_log_path()
    if not os.path.isfile(p):
        return False, "Aucun rangement récent à annuler."
    try:
        with open(p, "r", encoding="utf-8") as fh:
            batches = json.load(fh)
    except Exception:
        return False, "Journal d'annulation illisible."
    if not batches:
        return False, "Aucun rangement récent à annuler."
    last = batches.pop()
    restored = 0
    skipped = 0
    for src, dest in reversed(last.get("moves") or []):
        if os.path.isfile(dest):
            target = _unique_path(src)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(dest, target)
            restored += 1
        else:
            skipped += 1
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(batches, fh, ensure_ascii=False, indent=2)
    msg = f"Annulation terminée : {restored} fichier(s) remis en place."
    if skipped:
        msg += f" ({skipped} introuvable(s) ou déjà déplacé(s))."
    log_event("UNDO", msg)
    return True, msg


# ================================================================ ÉTAPE 1 : EXÉCUTEUR (MAINS)
class ExecutionAborted(Exception):
    pass


class NonRetryableStepError(RuntimeError):
    """Erreur après envoi d'une action non-idempotente : ne JAMAIS réessayer automatiquement."""
    pass


class ActionExecutor:
    """Exécute une routine étape par étape avec vérification, 2 essais max, mode essai et arrêt d'urgence."""

    def __init__(
        self,
        emergency: EmergencyStop,
        *,
        on_progress: Optional[Callable[[int, int, str, str], None]] = None,
        on_confirm: Optional[Callable[[str, str], bool]] = None,
        check_inactivity: bool = False,
        on_step_state: Optional[Callable[[int, int, str], None]] = None,
        highlight: bool = False,
    ) -> None:
        self.emergency = emergency
        self.on_progress = on_progress
        self.on_confirm = on_confirm
        self.check_inactivity = check_inactivity
        self.on_step_state = on_step_state
        self.highlight = highlight
        # Détails du dernier échec (pour l'aide « quand ça bloque »)
        self.last_failure: Optional[Dict[str, Any]] = None

    def _state(self, idx: int, total: int, state: str) -> None:
        if self.on_step_state:
            try:
                self.on_step_state(idx, total, state)
            except Exception:
                pass

    def _emit(self, idx: int, total: int, status: str, msg: str) -> None:
        if self.on_progress:
            try:
                self.on_progress(idx, total, status, msg)
            except Exception:
                pass

    def _check_stop(self) -> None:
        if self.emergency.is_triggered():
            raise ExecutionAborted("Arrêt d'urgence activé.")

    def _confirm(self, title: str, question: str, dry_run: bool) -> bool:
        if dry_run:
            return True
        if self.on_confirm is None:
            return False  # Par sécurité, sans confirmation possible, on refuse
        return bool(self.on_confirm(title, question))

    def _sleep_cancelable(self, seconds: float) -> None:
        end = time.time() + max(0.0, seconds)
        while time.time() < end:
            self._check_stop()
            time.sleep(min(0.05, max(0.0, end - time.time())))

    def run_routine(self, routine: Dict[str, Any], *, dry_run: bool = False,
                    require_approved: bool = False, start_index: int = 1) -> Tuple[bool, str, List[str]]:
        """Lance une routine complète. Retourne (succès, résumé, journal_des_étapes).

        start_index (1 = début) : reprise demandée EXPLICITEMENT par l'utilisateur à une étape choisie.
        """
        self.emergency.reset()
        self.last_failure = None
        nom = routine.get("nom") or "Routine"
        etapes = routine.get("etapes") or []
        ok, errs = validate_plan(etapes)
        if not ok:
            msg = "Routine refusée par la validation : " + "; ".join(errs)
            log_event("REFUS", f"{nom} : {msg}")
            return False, msg, [msg]
        if require_approved and not is_routine_approved(routine):
            msg = f"La routine « {nom} » n'est pas approuvée (ou a été modifiée depuis). Approuve-la d'abord."
            log_event("REFUS", msg)
            return False, msg, [msg]

        mode_txt = "MODE ESSAI (sans rien toucher)" if dry_run else "EXÉCUTION"
        log_event("DEBUT", f"{mode_txt} — {nom} ({len(etapes)} étapes)")
        logs: List[str] = []
        total = len(etapes)
        com_inited = False
        if IS_WIN and UIA_AVAILABLE:
            try:
                auto.UIAutomationInitializerInThread()
                com_inited = True
            except Exception:
                pass

        start_index = max(1, min(int(start_index or 1), max(1, total)))
        try:
            if start_index > 1:
                logs.append(f"↪ Reprise à l'étape {start_index}/{total} (choisie par toi).")
                for k in range(1, start_index):
                    self._state(k, total, "sautee")
            for i, step in enumerate(etapes, 1):
                if i < start_index:
                    continue
                self._check_stop()
                desc = describe_step_fr(step)
                self._emit(i, total, "en_cours", f"Étape {i}/{total} : {desc}")
                self._state(i, total, "en_cours")
                last_err = ""
                uncertain = False
                succeeded = False
                for attempt in (1, 2):
                    self._check_stop()
                    try:
                        res = self._exec_one(step, dry_run=dry_run)
                        logs.append(f"✅ Étape {i}/{total} : {res}")
                        self._emit(i, total, "ok", res)
                        self._state(i, total, "ok")
                        succeeded = True
                        break
                    except ExecutionAborted:
                        self._state(i, total, "stop")
                        raise
                    except NonRetryableStepError as ex:
                        last_err = str(ex)
                        uncertain = True
                        break
                    except Exception as ex:
                        last_err = str(ex)
                        if attempt == 1 and not dry_run:
                            self._emit(i, total, "essai", f"Étape {i} à réessayer ({last_err})…")
                            self._sleep_cancelable(0.6)
                if not succeeded:
                    msg = f"Arrêt à l'étape {i}/{total} : {last_err}"
                    self._state(i, total, "erreur")
                    self.last_failure = {"index": i, "total": total, "error": last_err,
                                         "uncertain": uncertain, "step": dict(step), "dry_run": dry_run}
                    logs.append(f"❌ {msg}")
                    self._emit(i, total, "erreur", msg)
                    log_event("ECHEC", f"{nom} — {msg}")
                    return False, msg, logs

            done = ("Essai terminé sans problème ! Rien n'a été modifié."
                    if dry_run else f"Bravo ! Routine « {nom} » terminée ({total}/{total} étapes).")
            self._emit(total, total, "fini", done)
            log_event("OK", f"{mode_txt} — {nom}")
            return True, done, logs
        except ExecutionAborted as ab:
            msg = str(ab)
            self.last_failure = {"index": 0, "total": total, "error": msg, "uncertain": False,
                                 "stopped": True, "dry_run": dry_run}
            logs.append(f"🛑 {msg}")
            self._emit(0, total, "stop", msg)
            return False, msg, logs

    # ---- exécution d'une étape + vérification
    def _exec_one(self, step: Dict[str, Any], *, dry_run: bool) -> str:
        act = step["action"]
        if act == "ouvrir":
            return self._do_ouvrir(step, dry_run)
        if act == "attendre_fenetre":
            return self._do_attendre_fenetre(step, dry_run)
        if act == "placer_fenetre":
            return self._do_placer_fenetre(step, dry_run)
        if act == "cliquer_bouton":
            return self._do_cliquer_bouton(step, dry_run)
        if act == "ecrire_texte":
            return self._do_ecrire_texte(step, dry_run)
        if act == "raccourci":
            return self._do_raccourci(step, dry_run)
        if act == "pause":
            sec = float(step.get("secondes", 1))
            if dry_run:
                return f"[Essai] Attendrait {sec} s."
            self._sleep_cancelable(sec)
            return f"Pause de {sec} s effectuée."
        if act == "ranger_fichiers":
            return self._do_ranger_fichiers(step, dry_run)
        raise RuntimeError(f"Action inconnue : {act}")

    def _do_ouvrir(self, step: Dict[str, Any], dry_run: bool) -> str:
        cible = str(step.get("cible") or "").strip()
        low = cible.lower()
        if low in SAFE_PROGRAMS:
            exe, label = SAFE_PROGRAMS[low]
            if exe.startswith("__"):
                folder = known_folder(exe)
                if dry_run:
                    return f"[Essai] Ouvrirait {label} ({folder})."
                if IS_WIN:
                    os.startfile(folder)  # type: ignore[attr-defined]
                return f"{label} ouvert."
            if dry_run:
                return f"[Essai] Ouvrirait {label} ({exe})."
            subprocess.Popen([exe], shell=False)
            return f"{label} lancé."
        # Fichier ou dossier local existant
        path = os.path.abspath(os.path.expanduser(cible))
        if not os.path.exists(path):
            raise RuntimeError(f"Je ne trouve pas « {cible} » sur ton PC.")
        if dry_run:
            return f"[Essai] Ouvrirait « {path} »."
        if IS_WIN:
            os.startfile(path)  # type: ignore[attr-defined]
        return f"Ouvert : {os.path.basename(path)}."

    def _do_attendre_fenetre(self, step: Dict[str, Any], dry_run: bool) -> str:
        titre = str(step.get("titre") or "").strip()
        delai = float(step.get("delai", 10))
        if dry_run:
            hits = find_windows_by_title(titre)
            if hits:
                return f"[Essai] Fenêtre « {hits[0][1]} » déjà présente."
            return f"[Essai] Attendrait l'ouverture d'une fenêtre contenant « {titre} » (max {delai} s)."
        deadline = time.time() + delai
        while time.time() <= deadline:
            self._check_stop()
            hits = find_windows_by_title(titre)
            if hits:
                hwnd, real_title = hits[0]
                blk, why = is_blocked_window(real_title, _proc_name_of_hwnd(hwnd))
                if blk:
                    raise RuntimeError(why)
                try:
                    if win32gui.IsIconic(hwnd):
                        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    pass
                return f"Fenêtre « {real_title} » prête au premier plan."
            self._sleep_cancelable(0.25)
        raise RuntimeError(f"La fenêtre « {titre} » n'est pas apparue après {delai} s.")

    def _do_placer_fenetre(self, step: Dict[str, Any], dry_run: bool) -> str:
        titre = str(step.get("titre") or "").strip()
        pos = str(step.get("position") or "gauche")
        pos_fr = ALLOWED_POSITIONS.get(pos, pos)
        if dry_run:
            return f"[Essai] Placerait « {titre} » en position « {pos_fr} »."
        hits = find_windows_by_title(titre)
        if not hits:
            raise RuntimeError(f"Je ne trouve pas de fenêtre ouverte contenant « {titre} ».")
        hwnd, real_title = hits[0]
        blk, why = is_blocked_window(real_title, _proc_name_of_hwnd(hwnd))
        if blk:
            raise RuntimeError(why)
        l, t, r, b = _work_area()
        w, h = r - l, b - t
        if pos == "plein_ecran":
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            return f"Fenêtre « {real_title} » mise en plein écran."
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        rects = {
            "gauche": (l, t, w // 2, h),
            "droite": (l + w // 2, t, w - w // 2, h),
            "centre": (l + int(w * 0.15), t + int(h * 0.1), int(w * 0.7), int(h * 0.8)),
            "haut_gauche": (l, t, w // 2, h // 2),
            "haut_droite": (l + w // 2, t, w - w // 2, h // 2),
            "bas_gauche": (l, t + h // 2, w // 2, h - h // 2),
            "bas_droite": (l + w // 2, t + h // 2, w - w // 2, h - h // 2),
        }
        x, y, rw, rh = rects[pos]
        win32gui.MoveWindow(hwnd, x, y, rw, rh, True)
        # Vérification après déplacement
        nl, nt, nr, nb = win32gui.GetWindowRect(hwnd)
        if abs(nl - x) > 80 and abs(nt - y) > 80:
            raise RuntimeError(f"Windows n'a pas laissé déplacer « {real_title} ».")
        return f"Fenêtre « {real_title} » placée ({pos_fr})."

    def _find_uia_control(self, fenetre: str, nom: str, type_controle: str = "Tout"):
        if not UIA_AVAILABLE:
            raise RuntimeError("Le module UI Automation (uiautomation) est absent. Installe-le avec : pip install uiautomation")
        root = auto.GetRootControl()
        scope = root
        if fenetre:
            hits = find_windows_by_title(fenetre)
            if not hits:
                raise RuntimeError(f"Fenêtre « {fenetre} » introuvable.")
            hwnd, real_title = hits[0]
            blk, why = is_blocked_window(real_title, _proc_name_of_hwnd(hwnd))
            if blk:
                raise RuntimeError(why)
            scope = auto.ControlFromHandle(hwnd)
        else:
            # Vérifie la fenêtre active
            fg = win32gui.GetForegroundWindow() if WIN32_AVAILABLE else 0
            if fg:
                rt = win32gui.GetWindowText(fg) or ""
                blk, why = is_blocked_window(rt, _proc_name_of_hwnd(fg))
                if blk:
                    raise RuntimeError(why)
                scope = auto.ControlFromHandle(fg)

        ctrl_cls = ALLOWED_CONTROL_TYPES.get(type_controle)
        kwargs: Dict[str, Any] = {"Name": nom, "searchDepth": 10}
        if ctrl_cls:
            kwargs["ControlType"] = getattr(auto.ControlType, ctrl_cls)
        ctrl = scope.Control(**kwargs)
        if ctrl.Exists(2.0, 0.2):
            return ctrl
        # Repli insensible à la casse / sous-chaîne sur Name
        kwargs_sub: Dict[str, Any] = {"SubName": nom, "searchDepth": 10}
        if ctrl_cls:
            kwargs_sub["ControlType"] = getattr(auto.ControlType, ctrl_cls)
        ctrl2 = scope.Control(**kwargs_sub)
        if ctrl2.Exists(1.5, 0.2):
            return ctrl2
        raise RuntimeError(f"Je n'ai pas trouvé l'élément nommé « {nom} »" + (f" dans « {fenetre} »." if fenetre else "."))

    def _do_cliquer_bouton(self, step: Dict[str, Any], dry_run: bool) -> str:
        nom = str(step.get("nom") or "").strip()
        fen = str(step.get("fenetre") or "").strip()
        tc = str(step.get("type_controle") or "Tout")
        sens, word = is_sensitive_button(nom)
        if sens and not dry_run:
            if not self._confirm(
                "Confirmation de sécurité",
                f"L'Apprenti s'apprête à cliquer sur « {nom} » (mot sensible : {word}).\n\nVeux-tu continuer ?",
                dry_run=False,
            ):
                raise ExecutionAborted(f"Clic sur « {nom} » annulé par toi.")
        ctrl = self._find_uia_control(fen, nom, tc)
        is_pw, why = is_password_control_info(
            name=getattr(ctrl, "Name", ""),
            is_password=bool(getattr(ctrl, "IsPassword", False)),
            automation_id=getattr(ctrl, "AutomationId", ""),
        )
        if is_pw:
            raise RuntimeError(why)
        ctrl_name = getattr(ctrl, "Name", None) or nom
        ctrl_type = getattr(ctrl, "ControlTypeName", "")
        if dry_run:
            return f"[Essai] Élément « {ctrl_name} » ({ctrl_type}) trouvé et prêt à être cliqué."
        if self.highlight:
            try:
                r = ctrl.BoundingRectangle
                flash_highlight_rect(int(r.left), int(r.top), int(r.right), int(r.bottom))
            except Exception:
                pass

        def _window_closed_after_click() -> bool:
            try:
                if fen and not find_windows_by_title(fen):
                    return True
            except Exception:
                pass
            try:
                return not ctrl.Exists(0.15, 0.05)
            except Exception:
                return True

        # Préférer InvokePattern / TogglePattern / SelectionItemPattern (sans coordonnées).
        # Une fois le clic envoyé, on ne retombe JAMAIS sur un 2e clic ni un réessai auto (risque de double action).
        inv = None
        try:
            inv = ctrl.GetInvokePattern()
        except Exception:
            inv = None
        if inv is not None:
            try:
                inv.Invoke()
                return f"Cliqué sur « {ctrl_name} » (via Windows UI Automation)."
            except Exception as ex:
                if _window_closed_after_click():
                    return f"Cliqué sur « {ctrl_name} » (la fenêtre s'est fermée après le clic)."
                raise NonRetryableStepError(f"Clic sur « {ctrl_name} » au résultat incertain (non réessayé pour éviter un double clic) : {ex}")

        tog = None
        try:
            tog = ctrl.GetTogglePattern()
        except Exception:
            tog = None
        if tog is not None:
            try:
                tog.Toggle()
                return f"Case « {ctrl_name} » basculée."
            except Exception as ex:
                if _window_closed_after_click():
                    return f"Case « {ctrl_name} » basculée (la fenêtre s'est fermée)."
                raise NonRetryableStepError(f"Bascule sur « {ctrl_name} » incertaine (non réessayée) : {ex}")

        sel = None
        try:
            sel = ctrl.GetSelectionItemPattern()
        except Exception:
            sel = None
        if sel is not None:
            try:
                sel.Select()
                return f"Élément « {ctrl_name} » sélectionné."
            except Exception as ex:
                if _window_closed_after_click():
                    return f"Élément « {ctrl_name} » sélectionné (la fenêtre s'est fermée)."
                raise NonRetryableStepError(f"Sélection de « {ctrl_name} » incertaine (non réessayée) : {ex}")

        # Dernier recours : clic au centre du rectangle vérifié de l'élément nommé (une seule fois)
        try:
            ctrl.Click(simulateMove=False)
            return f"Cliqué sur « {ctrl_name} »."
        except Exception as ex:
            if _window_closed_after_click():
                return f"Cliqué sur « {ctrl_name} » (la fenêtre s'est fermée après le clic)."
            raise NonRetryableStepError(f"Clic sur « {ctrl_name} » incertain (non réessayé) : {ex}")

    def _do_ecrire_texte(self, step: Dict[str, Any], dry_run: bool) -> str:
        texte = str(step.get("texte") or "")
        fen = str(step.get("fenetre") or "").strip()
        champ = str(step.get("champ") or "").strip()
        if dry_run:
            return f"[Essai] Écrirait {len(texte)} caractère(s)" + (f" dans « {fen} »." if fen else ".")
        if fen:
            hits = find_windows_by_title(fen)
            if not hits:
                raise RuntimeError(f"Fenêtre « {fen} » introuvable pour écrire.")
            hwnd, real_title = hits[0]
            blk, why = is_blocked_window(real_title, _proc_name_of_hwnd(hwnd))
            if blk:
                raise RuntimeError(why)
            try:
                if win32gui.IsIconic(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                win32gui.SetForegroundWindow(hwnd)
                self._sleep_cancelable(0.2)
            except Exception:
                pass
        else:
            fg = win32gui.GetForegroundWindow() if WIN32_AVAILABLE else 0
            if fg:
                rt = win32gui.GetWindowText(fg) or ""
                blk, why = is_blocked_window(rt, _proc_name_of_hwnd(fg))
                if blk:
                    raise RuntimeError(why)

        # Vérifie qu'on n'écrit jamais dans un champ mot de passe
        if UIA_AVAILABLE:
            try:
                target_ctrl = self._find_uia_control(fen, champ, "Champ") if champ else auto.GetFocusedControl()
                if target_ctrl is not None:
                    is_pw, why = is_password_control_info(
                        name=getattr(target_ctrl, "Name", ""),
                        is_password=bool(getattr(target_ctrl, "IsPassword", False)),
                        automation_id=getattr(target_ctrl, "AutomationId", ""),
                    )
                    if is_pw:
                        raise RuntimeError(why)
                    if champ:
                        try:
                            target_ctrl.SetFocus()
                        except Exception:
                            pass
            except RuntimeError:
                raise
            except Exception:
                pass

        # Envoi Unicode natif Win32 (gère parfaitement les accents français éèêàçœ !)
        self._send_unicode_text(texte)
        return f"Texte écrit ({len(texte)} caractères)."

    def _send_unicode_text(self, text: str) -> None:
        if not IS_WIN:
            return
        # Utilise SendInput avec KEYEVENTF_UNICODE (0x0004) — fiable avec accents et échelle 150 %
        PUL = ctypes.POINTER(ctypes.c_ulong)
        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", PUL)]
        class _INPUTunion(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_ubyte * 32)]
        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]
        SendInput = ctypes.windll.user32.SendInput
        for ch in text:
            self._check_stop()
            if ch == "\n":
                # Touche Entrée (VK_RETURN = 0x0D)
                arr = (INPUT * 2)()
                arr[0].type = 1; arr[0].u.ki.wVk = 0x0D; arr[0].u.ki.dwFlags = 0
                arr[1].type = 1; arr[1].u.ki.wVk = 0x0D; arr[1].u.ki.dwFlags = 0x0002
                SendInput(2, ctypes.byref(arr), ctypes.sizeof(INPUT))
                time.sleep(0.015)
                continue
            if ch == "\r":
                continue
            code = ord(ch)
            arr = (INPUT * 2)()
            arr[0].type = 1; arr[0].u.ki.wVk = 0; arr[0].u.ki.wScan = code; arr[0].u.ki.dwFlags = 0x0004
            arr[1].type = 1; arr[1].u.ki.wVk = 0; arr[1].u.ki.wScan = code; arr[1].u.ki.dwFlags = 0x0004 | 0x0002
            SendInput(2, ctypes.byref(arr), ctypes.sizeof(INPUT))
            time.sleep(0.008)

    def _do_raccourci(self, step: Dict[str, Any], dry_run: bool) -> str:
        touches = str(step.get("touches") or "").strip()
        if touches in CONFIRM_SHORTCUTS and not dry_run:
            if not self._confirm(
                "Confirmation de sécurité",
                f"L'Apprenti va appuyer sur « {touches} ».\n\nVeux-tu continuer ?",
                dry_run=False,
            ):
                raise ExecutionAborted(f"Raccourci « {touches} » annulé par toi.")
        if dry_run:
            return f"[Essai] Appuierait sur {touches}."
        if not PYAUTOGUI_AVAILABLE:
            raise RuntimeError("pyautogui est absent.")
        key_map = {
            "Ctrl": "ctrl", "Alt": "alt", "Maj": "shift",
            "Entrée": "enter", "Tab": "tab", "Échap": "esc", "Espace": "space",
            "Retour": "backspace", "Suppr": "delete",
            "Haut": "up", "Bas": "down", "Gauche": "left", "Droite": "right",
            "Début": "home", "Fin": "end", "PageHaut": "pageup", "PageBas": "pagedown",
            "F2": "f2", "F5": "f5", "F4": "f4",
        }
        parts = [key_map.get(p, p.lower()) for p in touches.split("+")]
        if len(parts) == 1:
            pyautogui.press(parts[0])
        else:
            pyautogui.hotkey(*parts)
        return f"Raccourci {touches} envoyé."

    def _do_ranger_fichiers(self, step: Dict[str, Any], dry_run: bool) -> str:
        dossier = str(step.get("dossier") or "Téléchargements")
        motif = str(step.get("motif") or "")
        apercu = bool(step.get("apercu_seulement")) or dry_run
        root, moves = plan_file_organization(dossier, motif)
        if not moves:
            return f"Rien à ranger dans « {root} » (aucun fichier correspondant)."
        by_cat: Dict[str, int] = {}
        for _, d in moves:
            cat = os.path.basename(os.path.dirname(d))
            by_cat[cat] = by_cat.get(cat, 0) + 1
        summary = ", ".join(f"{n} {c}" for c, n in sorted(by_cat.items()))
        if apercu:
            return f"[Aperçu] {len(moves)} fichier(s) prêts à ranger dans « {root} » : {summary}. (Rien n'a été déplacé.)"
        if not self._confirm(
            "Confirmer le rangement",
            f"Déplacer {len(moves)} fichier(s) dans « {root} » ?\n\nRépartition : {summary}\n\n"
            "Aucun fichier ne sera écrasé, et tu pourras annuler en un clic.",
            dry_run=False,
        ):
            raise ExecutionAborted("Rangement annulé par toi.")
        done: List[Tuple[str, str]] = []
        for src, dest in moves:
            self._check_stop()
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            real_dest = _unique_path(dest)
            shutil.move(src, real_dest)
            done.append((src, real_dest))
        save_undo_batch(done, label=f"Rangement de {root}")
        return f"{len(done)} fichier(s) rangés dans « {root} » ({summary}). Annulation disponible."


# ================================================================ ÉTAPE 2 : « MONTRE-MOI » (ENREGISTREUR)
class ActionRecorder:
    """
    Enregistre les gestes volontaires de Marc (clics nommés via UIA + texte + raccourcis)
    via hooks Win32 WH_MOUSE_LL et WH_KEYBOARD_LL (zéro dépendance pip supplémentaire).
    Ne démarre QUE sur clic explicite ; ignore les mots de passe, fenêtres bancaires et
    les fenêtres propres à L'Apprenti.
    """

    def __init__(
        self,
        *,
        own_pid: int = 0,
        on_step: Optional[Callable[[Dict[str, Any], str], None]] = None,
        on_notice: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.own_pid = own_pid or os.getpid()
        self.on_step = on_step
        self.on_notice = on_notice
        self.steps: List[Dict[str, Any]] = []
        self._running = threading.Event()
        self._hook_thread: Optional[threading.Thread] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._tid: Optional[int] = None
        self._ev_q: "queue.Queue[Tuple[str, Any]]" = queue.Queue(maxsize=500)
        self._text_buf: List[str] = []
        self._text_win: str = ""
        self._text_field: str = ""
        self._last_win: str = ""

    def is_recording(self) -> bool:
        return self._running.is_set()

    def start(self) -> None:
        if self._running.is_set():
            return
        self.steps = []
        self._text_buf = []
        self._text_win = ""
        self._last_win = ""
        self._running.set()
        self._worker_thread = threading.Thread(target=self._process_events, name="ApprentiRecWorker", daemon=True)
        self._worker_thread.start()
        if IS_WIN:
            self._hook_thread = threading.Thread(target=self._run_hooks, name="ApprentiRecHooks", daemon=True)
            self._hook_thread.start()
        log_event("REC", "Enregistrement « Montre-moi » démarré.")

    def stop(self) -> List[Dict[str, Any]]:
        if not self._running.is_set():
            return list(self.steps)
        self._running.clear()
        if IS_WIN and self._tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)
            except Exception:
                pass
        try:
            self._ev_q.put_nowait(("flush", None))
        except Exception:
            pass
        if self._worker_thread:
            self._worker_thread.join(timeout=2.0)
        log_event("REC", f"Enregistrement arrêté ({len(self.steps)} étapes).")
        return list(self.steps)

    def _notice(self, msg: str) -> None:
        if self.on_notice:
            try:
                self.on_notice(msg)
            except Exception:
                pass

    def _add_step(self, step: Dict[str, Any]) -> None:
        self.steps.append(step)
        if self.on_step:
            try:
                self.on_step(step, describe_step_fr(step))
            except Exception:
                pass

    def _flush_text(self) -> None:
        if not self._text_buf:
            return
        txt = "".join(self._text_buf)
        win = self._text_win
        fld = self._text_field
        self._text_buf.clear()
        self._text_win = ""
        self._text_field = ""
        if txt.strip() or txt:
            step: Dict[str, Any] = {"action": "ecrire_texte", "fenetre": win, "texte": txt}
            if fld:
                step["champ"] = fld
            self._add_step(step)

    def _run_hooks(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        self._tid = kernel32.GetCurrentThreadId()

        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]

        def _mouse_cb(nCode, wParam, lParam):
            if nCode >= 0 and wParam == 0x0201 and self._running.is_set():  # WM_LBUTTONDOWN
                st = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                try:
                    self._ev_q.put_nowait(("click", (int(st.pt.x), int(st.pt.y))))
                except Exception:
                    pass
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        def _kbd_cb(nCode, wParam, lParam):
            if nCode >= 0 and wParam in (0x0100, 0x0104) and self._running.is_set():  # WM_KEYDOWN / WM_SYSKEYDOWN
                st = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = int(st.vkCode)
                ctrl = bool(user32.GetAsyncKeyState(0x11) & 0x8000)
                alt = bool(user32.GetAsyncKeyState(0x12) & 0x8000)
                shift = bool(user32.GetAsyncKeyState(0x10) & 0x8000)
                try:
                    self._ev_q.put_nowait(("key", (vk, int(st.scanCode), ctrl, alt, shift)))
                except Exception:
                    pass
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        m_proc = HOOKPROC(_mouse_cb)
        k_proc = HOOKPROC(_kbd_cb)
        hm = user32.SetWindowsHookExW(14, m_proc, None, 0)  # WH_MOUSE_LL
        hk = user32.SetWindowsHookExW(13, k_proc, None, 0)  # WH_KEYBOARD_LL
        msg = wintypes.MSG()
        try:
            while self._running.is_set():
                res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if res <= 0:
                    break
        finally:
            if hm:
                user32.UnhookWindowsHookEx(hm)
            if hk:
                user32.UnhookWindowsHookEx(hk)

    def _process_events(self) -> None:
        if IS_WIN and UIA_AVAILABLE:
            try:
                auto.UIAutomationInitializerInThread()
            except Exception:
                pass
        while True:
            try:
                kind, payload = self._ev_q.get(timeout=0.2)
            except queue.Empty:
                if not self._running.is_set():
                    break
                continue
            if kind == "flush":
                self._flush_text()
                if not self._running.is_set():
                    break
                continue
            if kind == "click":
                self._handle_click(*payload)
            elif kind == "key":
                self._handle_key(*payload)

    def _handle_click(self, x: int, y: int) -> None:
        if not (IS_WIN and WIN32_AVAILABLE):
            return
        self._flush_text()
        hwnd = win32gui.WindowFromPoint((x, y))
        if not hwnd:
            return
        top = win32gui.GetAncestor(hwnd, 2) or hwnd  # GA_ROOT
        _, pid = win32process.GetWindowThreadProcessId(top)
        if pid == self.own_pid:
            return  # Ignore les clics sur L'Apprenti lui-même
        title = (win32gui.GetWindowText(top) or "").strip()
        proc = _proc_name_of_hwnd(top)
        blk, why = is_blocked_window(title, proc)
        if blk:
            self._notice(f"🔒 {why}")
            return
        if not UIA_AVAILABLE:
            self._notice("⚠ UI Automation absent : impossible de lire le nom de l'élément cliqué.")
            return
        try:
            ctrl = auto.ControlFromPoint(x, y)
        except Exception:
            self._notice("⚠ Impossible d'identifier l'élément cliqué (ignoré).")
            return
        if ctrl is None:
            return
        cname = (getattr(ctrl, "Name", "") or "").strip()
        ctype = getattr(ctrl, "ControlTypeName", "") or ""
        is_pw, why_pw = is_password_control_info(
            name=cname,
            is_password=bool(getattr(ctrl, "IsPassword", False)),
            automation_id=getattr(ctrl, "AutomationId", ""),
        )
        if is_pw:
            self._notice(f"🔒 {why_pw}")
            return
        # Convertit ControlTypeName vers nos libellés français
        inv_types = {v: k for k, v in ALLOWED_CONTROL_TYPES.items() if v}
        tc_fr = inv_types.get(ctype, "Tout")
        short_win = title.split(" - ")[-1].strip() if " - " in title else title
        if short_win and short_win != self._last_win:
            self._last_win = short_win
            self._add_step({"action": "attendre_fenetre", "titre": short_win, "delai": 8})
        if not cname:
            self._notice(f"ℹ Élément sans nom cliqué dans « {short_win or '?'} » ({ctype}) : "
                         "L'Apprenti ne devine pas par coordonnées pour éviter de cliquer au mauvais endroit.")
            return
        if ctype in ("EditControl", "DocumentControl"):
            # Clic dans un champ de texte : on attend juste ce que l'utilisateur va taper
            self._text_win = short_win
            return
        self._add_step({
            "action": "cliquer_bouton",
            "fenetre": short_win,
            "nom": cname,
            "type_controle": tc_fr,
        })

    def _handle_key(self, vk: int, scan: int, ctrl: bool, alt: bool, shift: bool) -> None:
        if not (IS_WIN and WIN32_AVAILABLE):
            return
        # Ignore touches modificatrices seules
        if vk in (0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C):
            return
        fg = win32gui.GetForegroundWindow()
        if not fg:
            return
        _, pid = win32process.GetWindowThreadProcessId(fg)
        if pid == self.own_pid:
            return
        title = (win32gui.GetWindowText(fg) or "").strip()
        blk, why = is_blocked_window(title, _proc_name_of_hwnd(fg))
        if blk:
            self._text_buf.clear()
            self._notice(f"🔒 {why}")
            return
        # Vérifie si le champ focalisé est un champ mot de passe (et mémorise son nom si sûr)
        focused_name = ""
        if UIA_AVAILABLE:
            try:
                fc = auto.GetFocusedControl()
                if fc is not None:
                    focused_name = (getattr(fc, "Name", "") or "").strip()
                    is_pw, why_pw = is_password_control_info(
                        name=focused_name,
                        is_password=bool(getattr(fc, "IsPassword", False)),
                        automation_id=getattr(fc, "AutomationId", ""),
                    )
                    if is_pw:
                        self._text_buf.clear()
                        self._text_field = ""
                        self._notice(f"🔒 {why_pw}")
                        return
            except Exception:
                pass

        short_win = title.split(" - ")[-1].strip() if " - " in title else title
        # Raccourcis Ctrl+... ou touches spéciales
        special_vk = {
            0x0D: "Entrée", 0x09: "Tab", 0x1B: "Échap", 0x2E: "Suppr",
            0x26: "Haut", 0x28: "Bas", 0x25: "Gauche", 0x27: "Droite",
            0x71: "F2", 0x74: "F5",
        }
        if ctrl and not alt and 0x41 <= vk <= 0x5A:
            combo = f"Ctrl+{chr(vk)}"
            if combo in ALLOWED_SHORTCUTS:
                self._flush_text()
                self._add_step({"action": "raccourci", "fenetre": short_win, "touches": combo})
            return
        if alt and vk == 0x73:  # Alt+F4
            self._flush_text()
            self._add_step({"action": "raccourci", "fenetre": short_win, "touches": "Alt+F4"})
            return
        if vk == 0x08:  # Backspace
            if self._text_buf:
                self._text_buf.pop()
            return
        if vk in special_vk and not ctrl and not alt:
            if vk == 0x0D and self._text_buf:
                self._text_buf.append("\n")
                return
            self._flush_text()
            self._add_step({"action": "raccourci", "fenetre": short_win, "touches": special_vk[vk]})
            return
        # Traduit le caractère tapé avec le clavier courant (FR-CA inclus)
        if not ctrl and not alt:
            ch = self._vk_to_char(vk, scan, shift)
            if ch:
                if self._text_win and (self._text_win != short_win or (focused_name and self._text_field and self._text_field != focused_name)):
                    self._flush_text()
                self._text_win = short_win
                if focused_name and not self._text_field:
                    self._text_field = focused_name
                self._text_buf.append(ch)

    @staticmethod
    def _vk_to_char(vk: int, scan: int, shift: bool) -> str:
        try:
            user32 = ctypes.windll.user32
            user32.GetKeyboardLayout.argtypes = [ctypes.c_uint32]
            user32.GetKeyboardLayout.restype = ctypes.c_void_p
            user32.ToUnicodeEx.argtypes = [
                ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_ubyte),
                ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p,
            ]
            user32.ToUnicodeEx.restype = ctypes.c_int
            state = (ctypes.c_ubyte * 256)()
            if shift:
                state[0x10] = 0x80
            buf = ctypes.create_unicode_buffer(8)
            hkl = user32.GetKeyboardLayout(0)
            n = user32.ToUnicodeEx(vk, scan, state, buf, 8, 0, hkl)
            if n > 0:
                ch = buf.value[:n]
                if ch and ch.isprintable():
                    return ch
        except Exception:
            pass
        return ""


# ================================================================ ÉTAPE 3 : DÉCLENCHEURS SÉCURISÉS
def validate_trigger_signal(routine_id: Any, extra_payload: Any = None) -> Tuple[bool, str]:
    """
    Règle de sécurité stricte : un déclencheur (Arduino, fichier, heure) peut SEULEMENT
    transporter un identifiant de routine déjà approuvée — jamais des étapes, du texte
    ou des commandes.
    """
    if extra_payload is not None and extra_payload != {}:
        if isinstance(extra_payload, dict):
            forbidden = {"etapes", "steps", "action", "actions", "texte", "command", "commande", "cmd", "powershell"}
            found = forbidden.intersection({str(k).lower() for k in extra_payload.keys()})
            if found:
                return False, f"Signal refusé : tentative de transport de données interdites ({', '.join(sorted(found))})."
    if not isinstance(routine_id, str) or not ROUTINE_ID_RE.match(routine_id):
        return False, "Signal refusé : identifiant de routine invalide."
    return True, ""


def trigger_approved_routine_by_id(
    routine_id: str,
    *,
    source: str = "Facteur",
    store: Optional[RoutineStore] = None,
    extra_payload: Any = None,
    dry_run: bool = False,
    countdown_fn: Optional[Callable[[str, str, int], bool]] = None,
    confirm_fn: Optional[Callable[[str, str], bool]] = None,
    ignore_lock_check: bool = False,
) -> Tuple[bool, str]:
    """
    Point d'entrée unique appelé par Facteur (heure, fichier, Arduino USB/Wi-Fi).
    Vérifie : identifiant propre, aucun payload piégé, routine approuvée (hash intact),
    écran déverrouillé, puis compte à rebours annulable avant d'agir.
    """
    ok_sig, why_sig = validate_trigger_signal(routine_id, extra_payload=extra_payload)
    if not ok_sig:
        log_event("REFUS", f"Déclencheur ({source}) : {why_sig}")
        return False, why_sig

    st = store or RoutineStore()
    routine = st.get(routine_id)
    if routine is None:
        msg = f"Routine « {routine_id} » introuvable."
        log_event("REFUS", f"Déclencheur ({source}) : {msg}")
        return False, msg

    if not is_routine_approved(routine):
        msg = f"Routine « {routine.get('nom') or routine_id} » non approuvée (ou modifiée depuis). Lancement refusé."
        log_event("REFUS", f"Déclencheur ({source}) : {msg}")
        return False, msg

    if not ignore_lock_check and not dry_run and is_screen_locked():
        msg = f"Écran verrouillé : lancement automatique de « {routine.get('nom')} » annulé pour ta sécurité."
        log_event("VERROU", msg)
        return False, msg

    if not dry_run and countdown_fn is not None:
        if not countdown_fn(routine.get("nom") or routine_id, source, 5):
            msg = f"Lancement automatique de « {routine.get('nom')} » annulé pendant le compte à rebours."
            log_event("ANNULE", msg)
            return False, msg

    em = EmergencyStop()
    em.start_global_hotkey()
    try:
        ex = ActionExecutor(em, on_confirm=confirm_fn)
        ok, summary, _ = ex.run_routine(routine, dry_run=dry_run, require_approved=True)
        return ok, summary
    finally:
        em.stop_global_hotkey()


# ================================================================ ÉTAPE 4 : IA LOCALE (OLLAMA 127.0.0.1)
AI_SYSTEM_PROMPT = """Tu es L'Apprenti, un assistant Windows local qui crée des plans simples en JSON strict.
Tu ne réponds QUE par un objet JSON valide, sans texte autour.
Format EXACT attendu :
{
  "nom": "Titre court en français",
  "explication": "Une phrase simple pour expliquer le plan",
  "etapes": [ ... ]
}

Actions AUTORISÉES uniquement (liste blanche stricte, AUCUNE autre action, JAMAIS de CMD ni PowerShell) :
1. {"action": "ouvrir", "cible": "Bloc-notes" | "Calculatrice" | "Paint" | "Explorateur" | "Téléchargements" | "Documents" | "Bureau" | "Images" | "<chemin existant>"}
2. {"action": "attendre_fenetre", "titre": "<mot du titre>", "delai": 8}
3. {"action": "placer_fenetre", "titre": "<mot du titre>", "position": "gauche" | "droite" | "plein_ecran" | "centre" | "haut_gauche" | "haut_droite" | "bas_gauche" | "bas_droite"}
4. {"action": "cliquer_bouton", "fenetre": "<mot du titre>", "nom": "<nom exact du bouton>", "type_controle": "Bouton" | "Menu" | "Onglet" | "Case" | "Lien" | "Champ" | "Tout"}
5. {"action": "ecrire_texte", "fenetre": "<mot du titre>", "texte": "<texte à écrire>"}
6. {"action": "raccourci", "fenetre": "<mot du titre>", "touches": "Ctrl+C" | "Ctrl+V" | "Ctrl+S" | "Ctrl+A" | "Ctrl+Z" | "Ctrl+N" | "Entrée" | "Tab" | "Échap"}
7. {"action": "pause", "secondes": 1}
8. {"action": "ranger_fichiers", "dossier": "Téléchargements" | "Bureau" | "Documents", "apercu_seulement": true}

Règles de sécurité :
- Pour ranger des fichiers, mets toujours "apercu_seulement": true d'abord pour que l'utilisateur voie l'aperçu.
- Ne propose JAMAIS de mot de passe, banque, paiement, connexion, cmd, powershell ou suppression.
- Si la demande est dangereuse ou impossible avec ces 8 actions, réponds {"nom": "Refusé", "explication": "<raison simple>", "etapes": []}.
"""


def ollama_status(timeout: float = 1.5) -> Tuple[bool, List[str], str]:
    """Vérifie si Ollama tourne sur 127.0.0.1 uniquement (sans rien télécharger)."""
    try:
        req = urllib.request.Request(OLLAMA_TAGS_URL, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name") or "" for m in (data.get("models") or []) if m.get("name")]
        return True, models, "Ollama prêt (100 % local)"
    except Exception:
        return False, [], "Ollama est fermé — tout le reste de L'Apprenti fonctionne normalement sans l'IA."


def ask_ollama_plan(
    demande: str,
    *,
    model: str = OLLAMA_MODEL_DEFAULT,
    timeout: float = 60.0,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """
    Demande un plan en JSON strict à Ollama (127.0.0.1 uniquement).
    Valide le plan contre la liste blanche avant de le retourner.
    Ne télécharge JAMAIS de modèle et n'exécute RIEN.
    """
    demande = (demande or "").strip()
    if not demande:
        return False, None, "Écris d'abord ce que tu aimerais que L'Apprenti fasse."

    running, models, status_msg = ollama_status(timeout=2.0)
    if not running:
        return False, None, status_msg
    if models and model not in models and not any(m.startswith(model.split(":")[0]) for m in models):
        return False, None, (f"Le modèle « {model} » n'est pas installé dans Ollama. "
                             f"Modèles présents : {', '.join(models[:5])}. Aucun téléchargement automatique.")

    payload = json.dumps({
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.1},
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": demande},
        ],
    }).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError:
        return False, None, "Ollama ne répond pas sur 127.0.0.1. Tout le reste de L'Apprenti fonctionne sans l'IA."
    except Exception as ex:
        return False, None, f"Erreur en parlant à Ollama : {ex}"

    content = ((raw.get("message") or {}).get("content") or "").strip()
    if not content:
        return False, None, "L'IA n'a rien répondu. Essaie de reformuler simplement."
    try:
        plan = json.loads(content)
    except Exception:
        # Tente d'extraire le premier bloc JSON si l'IA a ajouté du texte
        m = re.search(r"\{[\s\S]*\}", content)
        if not m:
            return False, None, "La réponse de l'IA n'était pas un plan valide."
        try:
            plan = json.loads(m.group(0))
        except Exception:
            return False, None, "Impossible de lire le plan JSON proposé par l'IA."

    if not isinstance(plan, dict):
        return False, None, "Plan IA invalide."
    etapes = plan.get("etapes")
    if not etapes:
        expl = str(plan.get("explication") or "L'IA n'a pas pu proposer un plan sûr pour cette demande.")
        return False, None, expl
    ok, errs = validate_plan(etapes)
    if not ok:
        return False, None, "Plan IA bloqué par la sécurité : " + " ; ".join(errs)

    routine = {
        "id": "ia_" + uuid.uuid4().hex[:8],
        "nom": str(plan.get("nom") or "Routine proposée par l'IA")[:80],
        "description": str(plan.get("explication") or f"Créée depuis la demande : {demande}")[:300],
        "etapes": etapes,
        "approuvee": False,
        "hash_approbation": "",
        "exemple": False,
        "declencheur": {"type": "aucun"},
    }
    return True, routine, str(plan.get("explication") or "Plan prêt ! Relis-le et approuve-le avant de le lancer.")


# ================================================================ v1.1 : nouveaux exemples inoffensifs
def extra_sample_routines_v11() -> List[Dict[str, Any]]:
    """Nouveaux exemples livrés « À approuver » (ajoutés une seule fois, sans toucher aux routines existantes)."""
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    samples = [
        {
            "id": "exemple_calculatrice",
            "nom": "🧮 Ouvrir la Calculatrice",
            "description": "Le plus simple : ouvre juste la Calculatrice. Idéal pour voir L'Apprenti travailler sans risque.",
            "exemple": True,
            "etapes": [
                {"action": "ouvrir", "cible": "Calculatrice"},
                {"action": "attendre_fenetre", "titre": "Calculatrice", "delai": 8},
            ],
            "declencheur": {"type": "aucun"},
        },
        {
            "id": "exemple_dossier_telechargements",
            "nom": "📥 Ouvrir le dossier Téléchargements",
            "description": "Ouvre ton dossier Téléchargements dans l'Explorateur, en grand. Ne déplace et ne supprime rien.",
            "exemple": True,
            "etapes": [
                {"action": "ouvrir", "cible": "Téléchargements"},
                {"action": "attendre_fenetre", "titre": "Téléchargements", "delai": 8},
                {"action": "placer_fenetre", "titre": "Téléchargements", "position": "plein_ecran"},
            ],
            "declencheur": {"type": "aucun"},
        },
        {
            "id": "exemple_pause_cafe",
            "nom": "☕ Petite pause (compte à rebours)",
            "description": "Attend 3 secondes puis ouvre le Bloc-notes pour noter une idée. Montre l'étape « pause ».",
            "exemple": True,
            "etapes": [
                {"action": "pause", "secondes": 3},
                {"action": "ouvrir", "cible": "Bloc-notes"},
                {"action": "attendre_fenetre", "titre": "Bloc-notes", "delai": 8},
            ],
            "declencheur": {"type": "aucun"},
        },
        {
            "id": "exemple_photos_documents",
            "nom": "🖼️ Photos à gauche, Documents à droite",
            "description": "Ouvre tes Images à gauche et tes Documents à droite pour comparer ou ranger à la main.",
            "exemple": True,
            "etapes": [
                {"action": "ouvrir", "cible": "Images"},
                {"action": "attendre_fenetre", "titre": "Images", "delai": 8},
                {"action": "placer_fenetre", "titre": "Images", "position": "gauche"},
                {"action": "ouvrir", "cible": "Documents"},
                {"action": "attendre_fenetre", "titre": "Documents", "delai": 8},
                {"action": "placer_fenetre", "titre": "Documents", "position": "droite"},
            ],
            "declencheur": {"type": "aucun"},
        },
    ]
    for r in samples:
        r["approuvee"] = False
        r["hash_approbation"] = ""
        r["creee_le"] = now
    return samples


# ================================================================ v1.1 : préférences (privées, hors FTP_HOME)
PREFS_DEFAULTS: Dict[str, Any] = {
    "visite_faite": False,       # visite guidée vue (ou passée)
    "voix": False,               # voix locale : ÉTEINTE par défaut
    "animations_reduites": False,
    "favoris": [],               # identifiants des routines favorites
    "cadre_cible": True,         # cadre lumineux bref autour du bouton cible
}


def prefs_path() -> str:
    return os.path.join(apprenti_data_dir(), "preferences.json")


def load_prefs(path: Optional[str] = None) -> Dict[str, Any]:
    p = path or prefs_path()
    out = dict(PREFS_DEFAULTS)
    out["favoris"] = []
    try:
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                for k in PREFS_DEFAULTS:
                    if k in data:
                        out[k] = data[k]
    except Exception:
        pass
    if not isinstance(out.get("favoris"), list):
        out["favoris"] = []
    out["favoris"] = [str(x) for x in out["favoris"] if isinstance(x, str) and ROUTINE_ID_RE.match(x)]
    for k in ("visite_faite", "voix", "animations_reduites", "cadre_cible"):
        out[k] = bool(out.get(k))
    return out


def save_prefs(prefs: Dict[str, Any], path: Optional[str] = None) -> None:
    p = path or prefs_path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({k: prefs.get(k, PREFS_DEFAULTS[k]) for k in PREFS_DEFAULTS}, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
    except Exception as e:
        log_event("ERREUR", f"Écriture préférences : {e}")


# ================================================================ v1.1 : favoris
def is_favorite(prefs: Dict[str, Any], rid: str) -> bool:
    return bool(rid) and rid in (prefs.get("favoris") or [])


def toggle_favorite(prefs: Dict[str, Any], rid: str) -> bool:
    """Ajoute/retire un favori. Retourne True si la routine est maintenant favorite."""
    favs = list(prefs.get("favoris") or [])
    if rid in favs:
        favs.remove(rid)
        prefs["favoris"] = favs
        return False
    favs.append(rid)
    prefs["favoris"] = favs
    return True


def favorite_launch_decision(routine: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    """Un favori non approuvé ne part JAMAIS : il mène à l'écran d'approbation."""
    if routine is None:
        return "introuvable", "Cette routine favorite n'existe plus."
    if not is_routine_approved(routine):
        return "approuver", (f"« {routine.get('nom')} » n'est pas encore approuvée (ou a été modifiée). "
                             "Relis les étapes puis clique « ✅ Approuver cette routine ».")
    return "lancer", ""


# ================================================================ v1.1 : historique simple (sans texte tapé)
HIST_MAX_ENTRIES = 200


def history_runs_path() -> str:
    return os.path.join(apprenti_data_dir(), "historique.json")


def add_history_entry(routine: Dict[str, Any], resultat: str, duree_s: float, *, mode: str = "exécution",
                      path: Optional[str] = None) -> None:
    """Ajoute une ligne : date, nom de routine, résultat, durée. JAMAIS le texte écrit ni les étapes."""
    p = path or history_runs_path()
    try:
        items = load_history(p)
        items.append({
            "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "routine": str(routine.get("nom") or routine.get("id") or "Routine")[:120],
            "id": str(routine.get("id") or "")[:64],
            "resultat": str(resultat)[:60],
            "mode": str(mode)[:30],
            "duree_s": round(max(0.0, float(duree_s)), 1),
        })
        items = items[-HIST_MAX_ENTRIES:]
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "entrees": items}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception as e:
        log_event("ERREUR", f"Historique : {e}")


def load_history(path: Optional[str] = None) -> List[Dict[str, Any]]:
    p = path or history_runs_path()
    try:
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and isinstance(data.get("entrees"), list):
                return [x for x in data["entrees"] if isinstance(x, dict)][-HIST_MAX_ENTRIES:]
    except Exception:
        pass
    return []


def clear_history(path: Optional[str] = None) -> None:
    p = path or history_runs_path()
    try:
        if os.path.isfile(p):
            os.remove(p)
    except Exception as e:
        log_event("ERREUR", f"Effacer historique : {e}")


def format_duration_fr(sec: float) -> str:
    sec = max(0.0, float(sec))
    if sec < 60:
        return f"{sec:.1f} s".replace(".", ",")
    m, s = divmod(int(round(sec)), 60)
    return f"{m} min {s:02d} s"


# ================================================================ v1.1 : aide quand ça bloque
def explain_failure_fr(failure: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Explique en français simple pourquoi une routine s'est arrêtée et quoi essayer."""
    f = failure or {}
    err = str(f.get("error") or "")
    low = err.lower()
    step = f.get("step") or {}
    idx = int(f.get("index") or 0)
    cause = "L'Apprenti s'est arrêté parce qu'une étape n'a pas pu se faire."
    tips: List[str] = []
    if f.get("stopped") or "arrêt d'urgence" in low:
        cause = "Tu as appuyé sur STOP : L'Apprenti s'est arrêté tout de suite, comme prévu."
        tips = ["Quand tu es prêt, tu peux reprendre à l'étape de ton choix ci-dessous."]
    elif "introuvable" in low and "fenêtre" in low:
        cause = "La fenêtre demandée n'est pas ouverte (ou son titre a changé)."
        tips = ["Ouvre l'application concernée, ou vérifie le nom de la fenêtre dans l'étape.",
                "Ajoute une étape « Attendre la fenêtre » juste avant, avec un délai plus long."]
    elif "je n'ai pas trouvé l'élément" in low:
        cause = "Le bouton (ou l'élément) demandé n'a pas été trouvé par son nom."
        tips = ["Vérifie l'orthographe exacte du bouton dans l'étape « Cliquer ».",
                "Certaines applis (Tkinter, dont les fenêtres Padawan, ou dessins sur mesure) ne donnent pas "
                "le nom de leurs boutons à Windows : utilise plutôt un raccourci clavier sûr (ex. Ctrl+S).",
                "Assure-toi que la bonne fenêtre est ouverte et visible."]
    elif "je ne trouve pas" in low:
        cause = "Le programme, dossier ou fichier à ouvrir n'existe pas à cet endroit."
        tips = ["Modifie l'étape « Ouvrir » et choisis le bon fichier avec « Parcourir »."]
    elif "protégée" in low or "mot de passe" in low or "sensible" in low:
        cause = "Par sécurité, L'Apprenti refuse d'agir dans une fenêtre protégée (banque, connexion, mot de passe)."
        tips = ["C'est voulu : fais cette partie toi-même, puis reprends à l'étape suivante."]
    elif "incertain" in low:
        cause = "Le clic a été envoyé mais Windows n'a pas confirmé le résultat."
        tips = ["Regarde l'écran : le clic a peut-être déjà réussi."]
    elif "uiautomation" in low or "ui automation" in low:
        cause = "Le module qui lit les noms de boutons (UI Automation) n'est pas disponible."
        tips = ["Les autres étapes (ouvrir, placer, écrire, raccourcis) fonctionnent quand même."]
    elif "annulé par toi" in low or "annulé" in low:
        cause = "L'action a été annulée à la demande de confirmation."
        tips = ["Rien n'a été fait pour cette étape."]
    else:
        tips = ["Réessaie : parfois la fenêtre était simplement lente à s'ouvrir.",
                "Essaie « 👀 Essayer sans agir » pour voir où ça bloque."]
    incertain = bool(f.get("uncertain"))
    warn = ""
    if incertain:
        warn = ("⚠ Attention : ce clic a peut-être DÉJÀ réussi. Regarde l'écran avant de reprendre, "
                "sinon l'action pourrait se faire deux fois.")
    return {"titre": f"😕 Bloqué à l'étape {idx}" if idx else "🛑 Arrêté",
            "cause": cause, "conseils": tips, "avertissement": warn, "detail": err,
            "etape": describe_step_fr(step) if step else ""}


# ================================================================ v1.1 : cadre lumineux autour du bouton cible
def flash_highlight_rect(left: int, top: int, right: int, bottom: int, duration_ms: int = 700) -> None:
    """Dessine un cadre lumineux bref autour d'un rectangle écran.

    Fenêtres « click-through » (WS_EX_TRANSPARENT), jamais actives (WS_EX_NOACTIVATE), sans focus :
    elles ne prennent ni la souris ni le clavier et ne changent pas la cible. Best-effort : en cas
    d'erreur, on ne fait rien (le clic se fait quand même normalement).
    """
    if not IS_WIN or right <= left or bottom <= top:
        return

    def _run() -> None:
        try:
            import tkinter as _tk
            pad = 6
            th = 4
            x0, y0, x1, y1 = left - pad, top - pad, right + pad, bottom + pad
            w, h = x1 - x0, y1 - y0
            root = _tk.Tk()
            root.withdraw()
            parts = []
            specs = [
                (x0, y0, w, th), (x0, y1 - th, w, th),
                (x0, y0, th, h), (x1 - th, y0, th, h),
            ]
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            flags = 0x00080000 | 0x00000020 | 0x08000000 | 0x00000080 | 0x00000008  # LAYERED|TRANSPARENT|NOACTIVATE|TOOLWINDOW|TOPMOST
            for (x, y, ww, hh) in specs:
                tw = _tk.Toplevel(root)
                tw.overrideredirect(True)
                tw.attributes("-topmost", True)
                tw.configure(bg="#ffd23f")
                tw.geometry(f"{max(1, ww)}x{max(1, hh)}+{x}+{y}")
                tw.update_idletasks()
                hwnd = user32.GetAncestor(tw.winfo_id(), 2) or tw.winfo_id()
                ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | flags)
                # SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_NOMOVE | SWP_NOSIZE
                user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0010 | 0x0040 | 0x0002 | 0x0001)
                parts.append(tw)
            root.after(max(150, int(duration_ms)), root.destroy)
            root.mainloop()
        except Exception:
            pass

    try:
        th_ = threading.Thread(target=_run, daemon=True)
        th_.start()
        th_.join(timeout=(duration_ms / 1000.0) + 0.4)
    except Exception:
        pass


# ================================================================ v1.1 : voix locale Windows (SAPI), éteinte par défaut
class LocalVoice:
    """Lit de courtes phrases avec une voix Windows française (Caroline / Claude fr-CA si présentes).

    - Éteinte par défaut ; ne parle que si activée.
    - Tourne dans son propre fil (jamais dans le fil de l'interface).
    - Silencieuse si aucune voix ou si SAPI est absent (aucune erreur affichée).
    - Ne lit JAMAIS le texte qu'une routine écrit.
    """

    def __init__(self) -> None:
        self.enabled = False
        self._q: "queue.Queue[Optional[str]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self.voice_name = ""
        self.available: Optional[bool] = None

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._worker, daemon=True)
            self._thread.start()

    def say(self, text: str) -> None:
        if not self.enabled or not text:
            return
        self.start()
        try:
            while self._q.qsize() > 2:
                self._q.get_nowait()
        except Exception:
            pass
        self._q.put(str(text)[:200])

    def stop(self) -> None:
        try:
            self._q.put(None)
        except Exception:
            pass

    @staticmethod
    def pick_french_voice(voice, tokens_desc: List[Tuple[Any, str]]) -> Optional[Any]:
        best = None
        best_score = -1
        for tok, desc in tokens_desc:
            d = (desc or "").lower()
            score = 0
            if "caroline" in d:
                score = 5
            elif "claude" in d:
                score = 4
            elif "hortense" in d or "julie" in d or "paul" in d or "french" in d or "français" in d:
                score = 2
            try:
                lang = str(tok.GetAttribute("Language")).lower()
                if lang.startswith("c0c") or lang in ("40c", "80c", "100c", "140c", "180c"):
                    score = max(score, 1)
            except Exception:
                pass
            if score > best_score and score > 0:
                best, best_score = tok, score
        return best

    def _worker(self) -> None:
        voice = None
        try:
            import pythoncom  # type: ignore
            import win32com.client  # type: ignore
            pythoncom.CoInitialize()
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            desc = []
            # Voix « OneCore » (Caroline / Claude / Nathalie fr-CA) puis voix SAPI classiques
            try:
                cat = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
                cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
                toks = cat.EnumerateTokens()
                for i in range(toks.Count):
                    tk_ = toks.Item(i)
                    try:
                        desc.append((tk_, tk_.GetDescription()))
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                toks = voice.GetVoices()
                for i in range(toks.Count):
                    tk_ = toks.Item(i)
                    try:
                        desc.append((tk_, tk_.GetDescription()))
                    except Exception:
                        pass
            except Exception:
                pass
            chosen = self.pick_french_voice(voice, desc)
            if chosen is not None:
                voice.Voice = chosen
                try:
                    self.voice_name = chosen.GetDescription()
                except Exception:
                    self.voice_name = ""
                self.available = True
            else:
                # Aucune voix française : on reste silencieux (pas de voix anglaise à la place)
                voice = None
                self.available = False
        except Exception:
            self.available = False
            voice = None
        while True:
            item = self._q.get()
            if item is None:
                break
            if voice is None or not self.enabled:
                continue
            try:
                voice.Speak(item, 1 | 2)  # SVSFlagsAsync | SVSFPurgeBeforeSpeak
            except Exception:
                pass
        try:
            if voice is not None:
                voice.Speak("", 2)
        except Exception:
            pass


def voice_phrase_for_step(step: Dict[str, Any], idx: int, total: int) -> str:
    """Phrase parlée pour une étape — ne contient JAMAIS le texte à écrire."""
    act = step.get("action")
    if act == "ecrire_texte":
        return f"Étape {idx} sur {total} : j'écris le texte prévu."
    if act == "ouvrir":
        return f"Étape {idx} sur {total} : j'ouvre {step.get('cible') or ''}."
    if act == "cliquer_bouton":
        return f"Étape {idx} sur {total} : je clique sur {step.get('nom') or ''}."
    if act == "ranger_fichiers":
        return f"Étape {idx} sur {total} : je regarde le rangement du dossier."
    return f"Étape {idx} sur {total}."


# ================================================================ v1.1 : grades décoratifs du petit robot Padawan
# Purement décoratif : n'allège JAMAIS une approbation, une confirmation ou un garde-fou.
GRADES: List[Tuple[int, str, str]] = [
    (0, "Novice", "🌱"),
    (3, "Apprenti", "🤖"),
    (10, "Apprenti doué", "✨"),
    (25, "Bras droit", "🤝"),
    (50, "Maître des routines", "🏆"),
]


def progression_path() -> str:
    return os.path.join(apprenti_data_dir(), "progression.json")


def load_success_count(path: Optional[str] = None) -> int:
    p = path or progression_path()
    try:
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return max(0, int(data.get("reussites_reelles", 0)))
    except Exception:
        pass
    return 0


def record_real_success(*, dry_run: bool, ok: bool, path: Optional[str] = None) -> int:
    """Compte UNIQUEMENT les routines réellement réussies (mode essai et échecs exclus)."""
    n = load_success_count(path)
    if dry_run or not ok:
        return n
    n += 1
    p = path or progression_path()
    try:
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"reussites_reelles": n}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception as e:
        log_event("ERREUR", f"Progression : {e}")
    return n


def grade_for(count: int) -> Dict[str, Any]:
    count = max(0, int(count))
    idx = 0
    for i, (seuil, _nom, _ic) in enumerate(GRADES):
        if count >= seuil:
            idx = i
    seuil, nom, ic = GRADES[idx]
    nxt = GRADES[idx + 1] if idx + 1 < len(GRADES) else None
    return {"index": idx, "nom": nom, "icone": ic, "compte": count,
            "suivant": nxt[1] if nxt else "", "reste": (nxt[0] - count) if nxt else 0,
            "prochain_seuil": nxt[0] if nxt else None}
