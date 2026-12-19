# -*- coding: utf-8 -*-
"""La Régie — studio de création local de la suite Padawan (2.1).

Montage, calques par-dessus (image, vidéo, webcam), textes placés à la souris,
enregistrement en direct (micro / webcam), boîte à outils de créateur et
« Mes sources » (Grimoire, fichiers, liens). Aucune IA, rien n'est envoyé.

Tout reste sur l'appareil : aucun compte, aucun téléversement, aucune dépendance
payante. ffmpeg (déjà fourni par l'Archiveur) assemble le projet. L'aperçu
réutilise le moteur du lecteur (zone fixe, barre toujours visible).

VERSION lue par le Tableau de bord.
"""
from __future__ import annotations

import argparse
import atexit
import ctypes
import copy
import hashlib
import html
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
except Exception:  # pragma: no cover
    tk = None  # type: ignore
    filedialog = messagebox = simpledialog = ttk = None  # type: ignore

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
    HAS_PIL = True
except Exception:
    Image = ImageDraw = ImageFont = None  # type: ignore
    HAS_PIL = False
try:
    from PIL import ImageTk  # type: ignore
except Exception:
    ImageTk = None  # type: ignore

try:
    import padawan_lecteur as lect
except Exception:  # pragma: no cover
    lect = None  # type: ignore

VERSION = "2.1"
VERSION_LABEL = "Régie 2.1"
APP_NAME = "La Régie"
APP_SUB = "studio de création"
HERE = os.path.dirname(os.path.abspath(__file__))
IS_WIN = sys.platform.startswith("win")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
logger = logging.getLogger("padawan_regie")

# Thème sombre, convivial, dans l'esprit Padawan
C_BG = "#070b14"
C_PANEL = "#0b1a2e"
C_BAR = "#0b1a33"
C_LINE = "#2a5f8f"
C_FG = "#eaf4ff"
C_DIM = "#8aa0b8"
C_HI = "#72d8ff"
C_BTN = "#163454"
C_BTN_FG = "#eaf4ff"
C_GOLD = "#f5c842"
C_GOLD_FG = "#031018"
C_GOLD_ACT = "#ffe078"
C_ACCENT = "#1e90c8"
C_ACCENT_FG = "#031018"
C_ACCENT_ACT = "#3eb4e8"
C_OK = "#6ee7a8"
C_WARN = "#ffb14a"
C_VID = "#1e4a7a"
C_SON = "#1a5c45"
C_MUS = "#7a4a16"
C_TXT = "#4a1a5c"
C_DES = "#1f6f78"
C_FX = "#7a1a3a"
C_REC = "#d93a3a"
C_REC_ACT = "#ff5a5a"
C_HANDLE = "#f5c842"
C_PLAYHEAD = "#f5c842"
FONT_UI = ("Segoe UI", 11, "bold")
FONT_SM = ("Segoe UI", 9)
FONT_TITLE = ("Segoe UI", 16, "bold")
FONT_MONO = ("Consolas", 11, "bold")

VIDEO_EXTS = (".mp4", ".webm", ".mkv", ".mov", ".m4v", ".avi", ".wmv", ".mpg", ".mpeg", ".flv", ".3gp", ".ts")
AUDIO_EXTS = (".mp3", ".m4a", ".opus", ".flac", ".wav", ".ogg", ".aac", ".wma")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")

# Pistes (ordre d'affichage). « dessus » = calques par-dessus l'image, « effets » = interjections.
TRACK_KEYS = ("texte", "dessus", "video", "son", "musique", "effets")

# Polices (clé, libellé, fichiers Windows, repli)
FONTS = [
    ("segoe", "Segoe UI", ["segoeui.ttf"]),
    ("segoe_b", "Segoe UI gras", ["segoeuib.ttf", "segoeui.ttf"]),
    ("impact", "Impact (gros titre)", ["impact.ttf", "arialbd.ttf"]),
    ("comic", "Comic (bulle)", ["comicbd.ttf", "comic.ttf"]),
    ("georgia", "Georgia (élégant)", ["georgiab.ttf", "georgia.ttf"]),
    ("arial", "Arial", ["arialbd.ttf", "arial.ttf"]),
    ("mono", "Consolas (code)", ["consolab.ttf", "consola.ttf"]),
]
_FONT_FALLBACK = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]

# Styles de texte prêts à l'emploi (positions = centre du texte, en fraction du cadre)
TEXT_STYLES = [
    ("titre", "🅰 Gros titre", dict(font="impact", font_size=120, color="#ffffff", outline=6, outline_color="#000000", box=False, tx=0.5, ty=0.2, placeholder="TON TITRE")),
    ("sous", "💬 Sous-titre", dict(font="segoe_b", font_size=50, color="#ffffff", outline=0, box=True, box_color="#000000", box_alpha=0.6, tx=0.5, ty=0.87, placeholder="Ce que je dis ici")),
    ("bulle", "🗨 Bulle", dict(font="comic", font_size=56, color="#111111", outline=0, box=True, box_color="#ffffff", box_alpha=0.95, tx=0.7, ty=0.28, placeholder="Regarde ça !")),
    ("fleche", "➜ Flèche", dict(font="segoe_b", font_size=76, color="#f5c842", outline=5, outline_color="#000000", box=False, tx=0.35, ty=0.5, prefix="→ ", placeholder="ici !")),
    ("source", "🔗 Encadré Source", dict(font="segoe", font_size=34, color="#ffffff", outline=0, box=True, box_color="#0b1a33", box_alpha=0.88, tx=0.3, ty=0.9, placeholder="Source : …")),
    ("pop", "💥 Texte pop", dict(font="impact", font_size=104, color="#f5c842", outline=6, outline_color="#000000", box=False, tx=0.5, ty=0.45, pop=True, placeholder="WOW !")),
    ("bandeau", "📺 Présentateur", dict(font="segoe_b", font_size=46, color="#ffffff", outline=0, box=True, box_color="#0b1a33", box_alpha=0.92, accent_color="#f5c842", tx=0.28, ty=0.84, fade_in=0.25, fade_out=0.25, placeholder="Marc Sévigny | Tutoriel Arduino")),
    ("chapitre", "📖 Chapitre", dict(font="segoe_b", font_size=70, color="#ffffff", outline=0, box=True, box_color="#0b1a33", box_alpha=0.88, accent_color="#72d8ff", tx=0.5, ty=0.5, fade_in=0.45, fade_out=0.45, placeholder="Partie 1 | Les bases")),
]
TEXT_COLORS = ["#ffffff", "#000000", "#f5c842", "#ff4d4d", "#6ee7a8", "#72d8ff", "#ff8ad8", "#ffb14a"]

# Interjections (piste Effets)
FX_KINDS = [
    ("zoom", "🔍 Zoom sur un détail", 2.0, "Approche la caméra sur un détail, puis revient. Déplace le cercle dans l'aperçu."),
    ("flash", "⚡ Flash", 0.45, "Un éclair blanc, parfait pour une surprise."),
    ("secousse", "〰 Secousse", 0.7, "L'image tremble un court instant."),
]

# Petits sons générés sur place par ffmpeg (libres de droits, aucun téléchargement)
SOUNDS = [
    ("bip", "🔔 Bip", "sine=frequency=1000:sample_rate=48000:duration=0.22,volume=0.45,afade=t=out:st=0.16:d=0.06"),
    ("whoosh", "💨 Whoosh", "anoisesrc=duration=0.8:color=pink:sample_rate=48000:amplitude=0.6,bandpass=f=900:width_type=o:w=1.6,afade=t=in:d=0.4:curve=qsin,afade=t=out:st=0.4:d=0.4:curve=qsin,volume=1.8"),
    ("ding", "🛎 Ding", "aevalsrc='0.5*sin(2*PI*1318*t)*exp(-3.5*t)+0.25*sin(2*PI*2637*t)*exp(-5*t)':sample_rate=48000:duration=1.4"),
    ("pop", "🎈 Pop", "aevalsrc='0.7*sin(2*PI*(260+1400*t)*t)*exp(-22*t)':sample_rate=48000:duration=0.3"),
]

REC_TEST_MIC = "Essai : son de test"
REC_TEST_CAM = "Essai : mire de test"
REC_NONE_MIC = "(pas de micro)"
REC_NONE_CAM = "(pas de caméra)"

RATIOS = [
    ("16:9", "YouTube", 16, 9, 1920, 1080),
    ("9:16", "TikTok", 9, 16, 1080, 1920),
    ("1:1", "Carré", 1, 1, 1080, 1080),
    ("4:5", "Instagram", 4, 5, 1080, 1350),
    ("4:3", "Classique", 4, 3, 1440, 1080),
    ("21:9", "Cinéma", 21, 9, 2560, 1080),
]
FILTERS = [
    ("aucun", "Aucun (couleurs d'origine)"),
    ("nb", "Noir et blanc"),
    ("sepia", "Sépia"),
    ("vif", "Couleurs vives"),
    ("doux", "Doux (légèrement atténué)"),
    ("froid", "Froid (un peu bleu)"),
    ("chaud", "Chaud (un peu doré)"),
]
TRANSITIONS = [
    ("coupe", "Coupe franche"),
    ("fondu", "Fondu enchaîné"),
    ("noir", "Fondu au noir"),
    ("blanc", "Fondu au blanc"),
]
PRESETS = [
    ("mp4", "Vidéo MP4 (recommandé)", ".mp4"),
    ("mp4_720", "Vidéo MP4 plus légère (720p)", ".mp4"),
    ("webm", "Vidéo WebM", ".webm"),
    ("gif", "GIF animé (extrait court)", ".gif"),
    ("mp3", "Son seulement (MP3)", ".mp3"),
]
PRESET_APERCU = "apercu"
ENCOURAGE = [
    "On prépare le plateau…",
    "On coupe les plans avec soin…",
    "On assemble l'image…",
    "On mélange le son…",
    "Les titres se mettent en place…",
    "Ça prend forme, bravo !",
    "On polit les derniers détails…",
    "Presque terminé, un instant…",
    "Et voilà, ça sent la première !",
]


def _private_dir() -> str:
    try:
        import padawan_commun as pc
        return pc.private_dir("Regie")
    except Exception:
        d = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Padawan", "Regie")
        os.makedirs(d, exist_ok=True)
        return d


def _projects_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), "Documents", "Padawan", "Regie")
    os.makedirs(os.path.join(d, "exports"), exist_ok=True)
    os.makedirs(os.path.join(d, "captures"), exist_ok=True)
    os.makedirs(os.path.join(d, "projets"), exist_ok=True)
    return d


def _hidden_kwargs() -> Dict[str, Any]:
    if lect is not None:
        return lect._hidden_kwargs()
    kw: Dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "close_fds": True}
    if IS_WIN:
        kw["creationflags"] = CREATE_NO_WINDOW
        try:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0
            kw["startupinfo"] = si
        except Exception:
            pass
    return kw


def find_ffmpeg() -> Optional[str]:
    return lect.find_ffmpeg() if lect else shutil.which("ffmpeg")


def find_ffprobe() -> Optional[str]:
    return lect.find_ffprobe() if lect else shutil.which("ffprobe")


# ----- arrêt fiable du son / de l'aperçu (Pause / Arrêter) -----
_AUDIO_PROCS: List[Any] = []


def _track_audio_proc(p):
    """Garde la trace de chaque ffplay / ffmpeg d'aperçu lancé par La Régie."""
    if p is not None and p not in _AUDIO_PROCS:
        _AUDIO_PROCS.append(p)
    return p


def _proc_children_map() -> Dict[int, List[Tuple[int, str]]]:
    """pid parent -> [(pid enfant, nom exe)] via l'API Windows (sans psutil)."""
    out: Dict[int, List[Tuple[int, str]]] = {}
    if not IS_WIN:
        return out
    try:
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260),
            ]

        k32 = ctypes.windll.kernel32
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)
        if snap in (0, -1):
            return out
        try:
            e = PROCESSENTRY32W()
            e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                out.setdefault(int(e.th32ParentProcessID), []).append((int(e.th32ProcessID), str(e.szExeFile).lower()))
                ok = k32.Process32NextW(snap, ctypes.byref(e))
        finally:
            k32.CloseHandle(snap)
    except Exception:
        pass
    return out


def own_media_children() -> List[Tuple[int, str]]:
    """ffplay / ffmpeg lancés PAR ce processus La Régie (jamais ceux d'une autre appli)."""
    if not IS_WIN:
        return []
    kids = _proc_children_map()
    me = os.getpid()
    found, stack = [], [me]
    while stack:
        cur = stack.pop()
        for pid, name in kids.get(cur, []):
            stack.append(pid)
            if name in ("ffplay.exe", "ffmpeg.exe"):
                found.append((pid, name))
    return found


def _kill_pid_tree(pid: int) -> None:
    if not pid or pid == os.getpid():
        return
    if IS_WIN:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(int(pid))],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=CREATE_NO_WINDOW, timeout=5)
            return
        except Exception:
            pass
    try:
        os.kill(pid, 9)
    except Exception:
        pass


def _alive(p) -> bool:
    try:
        return p.poll() is None
    except Exception:
        return False


def kill_all_regie_audio(include_export: bool = False) -> int:
    """Coupe net tout son / aperçu lancé par La Régie. Retourne le nombre de ffplay encore vivants après coup."""
    for p in list(_AUDIO_PROCS):
        try:
            if p.poll() is None:
                try:
                    p.kill()
                except Exception:
                    pass
                _kill_pid_tree(p.pid)
        except Exception:
            pass
    _AUDIO_PROCS[:] = [p for p in _AUDIO_PROCS if _alive(p)]
    # filet de sécurité : ffplay enfants de La Régie (le son), même s'ils ont été perdus de vue
    for pid, name in own_media_children():
        if name == "ffplay.exe" or include_export:
            _kill_pid_tree(pid)
    return len([1 for _pid, name in own_media_children() if name == "ffplay.exe"])


atexit.register(kill_all_regie_audio)



def find_ffplay() -> Optional[str]:
    return lect.find_ffplay() if lect else shutil.which("ffplay")


def fmt_ts(sec: Any) -> str:
    if lect is not None:
        return lect.fmt_ts(sec)
    try:
        s = max(0, int(float(sec)))
    except Exception:
        return "0:00"
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def probe(path: str) -> Dict[str, Any]:
    if lect is not None:
        c = lect.probe_codecs(path)
    else:
        c = {"duration": None, "width": None, "height": None, "vcodec": "", "acodec": ""}
    ext = os.path.splitext(path or "")[1].lower()
    if ext in IMAGE_EXTS:
        c["kind"] = "image"
        if HAS_PIL:
            try:
                with Image.open(path) as im:
                    c["width"], c["height"] = im.size
            except Exception:
                pass
        c["duration"] = 5.0
    elif ext in AUDIO_EXTS:
        c["kind"] = "audio"
    else:
        c["kind"] = "video"
    return c


def kind_of(path: str) -> str:
    ext = os.path.splitext(path or "")[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in AUDIO_EXTS:
        return "audio"
    return "video"


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def default_clip(path: str = "", kind: str = "video", text: str = "") -> Dict[str, Any]:
    info = probe(path) if path else {}
    dur = float(info.get("duration") or 5.0)
    if kind == "image":
        dur = 5.0
    if kind == "text":
        dur = 4.0
    return {
        "id": new_id(),
        "kind": kind,
        "path": path,
        "text": text,
        "start": 0.0,
        "src_in": 0.0,
        "src_out": dur,
        "speed": 1.0,
        "rotate": 0,
        "flip_h": False,
        "flip_v": False,
        "crop": None,
        "filter": "aucun",
        "brightness": 0.0,
        "contrast": 1.0,
        "saturation": 1.0,
        "fade_in": 0.0,
        "fade_out": 0.0,
        "volume": 1.0,
        "locked": False,
        "font_size": 52,
        "color": "#ffffff",
        "position": "bas",
        "src_w": int(info.get("width") or 0),
        "src_h": int(info.get("height") or 0),
        "src_dur": float(info.get("duration") or dur),
        "has_audio": bool(info.get("acodec")) if path else False,
    }


def font_path(key: Optional[str]) -> str:
    """Chemin réel d'une police (pour ffmpeg et la mesure dans l'aperçu)."""
    names: List[str] = []
    for k, _lab, files in FONTS:
        if k == (key or "segoe"):
            names = list(files)
            break
    if not names:
        names = ["segoeui.ttf"]
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for n in names + ["segoeui.ttf", "arial.ttf"]:
        p = os.path.join(windir, "Fonts", n)
        if os.path.isfile(p):
            return p
    bold = key in ("segoe_b", "impact", "comic", "arial", "georgia", "mono")
    for p in (_FONT_FALLBACK if bold else list(reversed(_FONT_FALLBACK))):
        if os.path.isfile(p):
            return p
    return ""


def _ff_escape_path(p: str) -> str:
    return (p or "").replace("\\", "/").replace(":", "\\:").replace("'", "")


def _hex(col: Any, default: str = "ffffff") -> str:
    c = str(col or "").strip().lstrip("#")
    return c.lower() if re.fullmatch(r"[0-9a-fA-F]{6}", c) else default


def new_text_clip(text: str, style: str = "", start: float = 0.0, dur: float = 4.0, tx: Optional[float] = None, ty: Optional[float] = None) -> Dict[str, Any]:
    """Texte placé (2.0) : position libre, police, contour, fond, style."""
    c = default_clip(kind="text", text=text)
    c["start"] = float(start)
    c["src_out"] = float(dur)
    st = dict(next((d for k, _l, d in TEXT_STYLES if k == style), {}))
    c.update({
        "style": style or "",
        "font": st.get("font", "segoe_b"),
        "font_size": int(st.get("font_size", 64)),
        "color": st.get("color", "#ffffff"),
        "outline": int(st.get("outline", 4)),
        "outline_color": st.get("outline_color", "#000000"),
        "box": bool(st.get("box", False)),
        "box_color": st.get("box_color", "#000000"),
        "box_alpha": float(st.get("box_alpha", 0.6)),
        "pop": bool(st.get("pop", False)),
        "accent_color": st.get("accent_color", ""),
        "fade_in": float(st.get("fade_in", 0.0)),
        "fade_out": float(st.get("fade_out", 0.0)),
        "tx": float(st.get("tx", 0.5) if tx is None else tx),
        "ty": float(st.get("ty", 0.5) if ty is None else ty),
    })
    if style == "fleche" and not text.startswith("→"):
        c["text"] = "→ " + text
    return c


def new_overlay_clip(path: str, start: float = 0.0, proj: Optional[Dict[str, Any]] = None, shape: str = "rond") -> Dict[str, Any]:
    """Calque par-dessus : image, vidéo ou prise webcam."""
    kind = kind_of(path)
    c = default_clip(path, "image" if kind == "image" else "video")
    c["start"] = float(start)
    W = int((proj or {}).get("width") or 1920)
    H = int((proj or {}).get("height") or 1080)
    ow = 0.26 if W >= H else 0.42
    c.update({"ov_shape": shape, "ov_border": True, "ov_w": ow, "ov_x": 0.0, "ov_y": 0.0, "volume": 1.0})
    w_px = ow * W
    h_px = w_px if shape == "rond" else w_px * (float(c.get("src_h") or 9) / max(1.0, float(c.get("src_w") or 16)))
    c["ov_x"] = max(0.0, 1.0 - ow - 0.03)
    c["ov_y"] = max(0.0, (H - h_px) / H - 0.05)
    return c


def new_fx_clip(fx: str, start: float = 0.0) -> Dict[str, Any]:
    dur = next((d for k, _l, d, _t in FX_KINDS if k == fx), 1.0)
    c = default_clip(kind="fx", text="")
    c.update({"fx": fx, "start": float(start), "src_out": float(dur), "zx": 0.5, "zy": 0.5, "zf": 2.0, "intensity": 1.0})
    c["text"] = next((l for k, l, _d, _t in FX_KINDS if k == fx), fx)
    return c


def normalize_project(proj: Dict[str, Any]) -> Dict[str, Any]:
    """Complète un projet ancien (1.x) : nouvelles pistes, ducking, sources. Rien n'est retiré."""
    proj = proj if isinstance(proj, dict) else empty_project()
    proj.setdefault("name", "Sans titre")
    proj.setdefault("ratio", "16:9")
    proj.setdefault("width", 1920)
    proj.setdefault("height", 1080)
    proj.setdefault("bg", "#000000")
    proj.setdefault("fps", 30)
    tr = proj.setdefault("tracks", {})
    for k in TRACK_KEYS:
        if not isinstance(tr.get(k), list):
            tr[k] = []
    for key in ("muted", "locked"):
        d = proj.setdefault(key, {})
        for k in TRACK_KEYS:
            d.setdefault(k, False)
    proj.setdefault("duck", False)
    proj.setdefault("clean_audio", False)
    proj.setdefault("trim_silence", False)
    if not isinstance(proj.get("sources"), list):
        proj["sources"] = []
    proj["v"] = max(int(proj.get("v") or 1), 2)
    return proj


def clip_media_dur(c: Dict[str, Any]) -> float:
    a, b = float(c.get("src_in") or 0), float(c.get("src_out") or 0)
    if b <= a:
        b = a + 0.2
    return max(0.2, b - a)


def clip_timeline_dur(c: Dict[str, Any]) -> float:
    sp = float(c.get("speed") or 1) or 1.0
    return clip_media_dur(c) / sp


def clip_end(c: Dict[str, Any]) -> float:
    return float(c.get("start") or 0) + clip_timeline_dur(c)


def empty_project(name: str = "Sans titre") -> Dict[str, Any]:
    return {
        "v": 1,
        "name": name,
        "ratio": "16:9",
        "width": 1920,
        "height": 1080,
        "bg": "#000000",
        "fps": 30,
        "tracks": {k: [] for k in TRACK_KEYS},
        "muted": {k: False for k in TRACK_KEYS},
        "locked": {k: False for k in TRACK_KEYS},
        "duck": False,
        "clean_audio": False,
        "trim_silence": False,
        "sources": [],
    }


def project_duration(proj: Dict[str, Any]) -> float:
    m = 0.0
    for clips in (proj.get("tracks") or {}).values():
        for c in clips:
            m = max(m, clip_end(c))
    return max(m, 0.1)


def find_at(proj: Dict[str, Any], track: str, t: float) -> Optional[Dict[str, Any]]:
    for c in proj["tracks"].get(track) or []:
        if float(c["start"]) - 1e-3 <= t < clip_end(c) - 1e-6:
            return c
    return None


def split_clip(c: Dict[str, Any], t: float) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Coupe un clip à l'instant t (temps de la timeline)."""
    if c.get("locked"):
        return None
    start = float(c["start"])
    end = clip_end(c)
    if t <= start + 0.05 or t >= end - 0.05:
        return None
    sp = float(c.get("speed") or 1) or 1.0
    offset = (t - start) * sp
    left = copy.deepcopy(c)
    right = copy.deepcopy(c)
    right["id"] = new_id()
    left["src_out"] = float(c["src_in"]) + offset
    right["src_in"] = left["src_out"]
    right["start"] = t
    left["fade_out"] = 0.0
    right["fade_in"] = 0.0
    return left, right


# --------------------------------------------------------------------------- ffmpeg
def _ff_path(p: str) -> str:
    return os.path.abspath(p)


def _ff_text(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace("%", "%%")


def _font_file() -> str:
    cands = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in cands:
        if os.path.isfile(p):
            return p.replace("\\", "/").replace(":", "\\:")
    return ""


def _vf_color(c: Dict[str, Any]) -> str:
    parts = []
    name = c.get("filter") or "aucun"
    if name == "nb":
        parts.append("hue=s=0")
    elif name == "sepia":
        parts.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131")
    elif name == "vif":
        parts.append("eq=saturation=1.35:contrast=1.08")
    elif name == "doux":
        parts.append("eq=saturation=0.85:contrast=0.95:brightness=0.02")
    elif name == "froid":
        parts.append("eq=gamma_b=1.12:gamma_r=0.92")
    elif name == "chaud":
        parts.append("eq=gamma_r=1.12:gamma_b=0.92")
    b, k, s = float(c.get("brightness") or 0), float(c.get("contrast") or 1), float(c.get("saturation") or 1)
    if abs(b) > 0.01 or abs(k - 1) > 0.01 or abs(s - 1) > 0.01:
        parts.append(f"eq=brightness={b:.3f}:contrast={k:.3f}:saturation={s:.3f}")
    return ",".join(parts)


def _even(n: int) -> int:
    n = max(2, int(n))
    return n if n % 2 == 0 else n + 1


def canvas_size(proj: Dict[str, Any], preset: str = "mp4") -> Tuple[int, int]:
    w, h = int(proj.get("width") or 1920), int(proj.get("height") or 1080)
    if preset == "mp4_720":
        scale = 720 / max(w, h) if max(w, h) > 720 else 1.0
        if h >= w:
            h, w = 720, _even(int(w * 720 / max(h, 1)))
        else:
            w, h = 1280, _even(int(h * 1280 / max(w, 1)))
            if h > 720:
                w, h = _even(int(w * 720 / h)), 720
        return _even(w), _even(h)
    if preset == "gif":
        scale = 480 / max(w, h)
        return _even(max(2, int(w * scale))), _even(max(2, int(h * scale)))
    if preset == PRESET_APERCU:
        scale = min(1.0, 640 / max(w, h))
        return _even(max(2, int(w * scale))), _even(max(2, int(h * scale)))
    return _even(w), _even(h)


def _atempo_chain(speed: float) -> str:
    """ffmpeg atempo accepte 0.5–2.0 : on enchaîne si besoin."""
    sp = float(speed or 1) or 1.0
    if abs(sp - 1) < 0.02:
        return ""
    parts = []
    rest = sp
    while rest > 2.0 + 1e-6:
        parts.append("atempo=2.0")
        rest /= 2.0
    while rest < 0.5 - 1e-6:
        parts.append("atempo=0.5")
        rest /= 0.5
    parts.append(f"atempo={rest:.4f}")
    return ",".join(parts)


def _text_file(text: str) -> str:
    """Écrit le texte dans un petit fichier (drawtext textfile) : apostrophes, deux-points, % sans souci."""
    d = os.path.join(tempfile.gettempdir(), "padawan_regie_txt")
    os.makedirs(d, exist_ok=True)
    h = hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:16]
    p = os.path.join(d, h + ".txt")
    if not os.path.isfile(p):
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text or "")
    return _ff_escape_path(p)


def _clamp(v: float, a: float, b: float) -> float:
    return max(a, min(b, v))

def enable_dpi_awareness() -> None:
    """Active la netteté Windows (DPI-aware 100 % / 125 % / 150 %+) avant la création de Tk."""
    if not IS_WIN:
        return
    try:
        import ctypes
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
                continue
    except Exception:
        pass


def thumbnails_dir() -> str:
    d = os.path.join(_private_dir(), "vignettes")
    os.makedirs(d, exist_ok=True)
    return d


def slideshows_dir() -> str:
    d = os.path.join(_private_dir(), "diaporamas")
    os.makedirs(d, exist_ok=True)
    return d


def _parse_hex_rgba(col: Any, alpha: float = 1.0, default: str = "ffffff") -> Tuple[int, int, int, int]:
    h = _hex(col, default)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    a = int(round(_clamp(alpha, 0.0, 1.0) * 255))
    return (r, g, b, a)


def _split_two_lines(raw: str) -> Tuple[str, str]:
    """Découpe un texte de Bandeau / Chapitre sur '|' ou saut de ligne."""
    txt = (raw or "").strip()
    if "|" in txt:
        a, b = txt.split("|", 1)
        return a.strip(), b.strip()
    lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    if len(lines) >= 2:
        return lines[0], " ".join(lines[1:])
    return txt, ""


def _graphic_text_style(c: Dict[str, Any]) -> str:
    st = (c.get("style") or "").lower()
    if HAS_PIL and c.get("tx") is not None and c.get("ty") is not None and st in ("bulle", "bandeau", "chapitre"):
        return st
    return ""


def _wrap_pil_lines(draw, text: str, font, max_w: int) -> List[str]:
    out: List[str] = []
    for para in (text or "").splitlines() or [""]:
        words = para.split()
        if not words:
            out.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            test = cur + " " + w
            bb = draw.textbbox((0, 0), test, font=font)
            if (bb[2] - bb[0]) <= max_w:
                cur = test
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out or [""]


def render_graphic_text_png(c: Dict[str, Any], W: int, H: int) -> Tuple[str, int, int, int, int]:
    """Rend une Bulle à pointe, un Bandeau Présentateur ou un Carton Chapitre en PNG RGBA net (2x supersampling).
    Retourne (png_path, img_w, img_h, x_pos, y_pos) sur le cadre W×H."""
    st = (c.get("style") or "bulle").lower()
    raw = (c.get("text") or "").strip() or " "
    tx = _clamp(float(c.get("tx") if c.get("tx") is not None else 0.5), 0.0, 1.0)
    ty = _clamp(float(c.get("ty") if c.get("ty") is not None else 0.5), 0.0, 1.0)
    sc = min(W, H) / 1080.0
    size = fit_text_size(c, W, H)
    fp = font_path(c.get("font"))
    fg = _parse_hex_rgba(c.get("color"), 1.0, "111111" if st == "bulle" else "ffffff")
    bg_def = "ffffff" if st == "bulle" else "0b1a33"
    ba = float(c.get("box_alpha") if c.get("box_alpha") is not None else (0.95 if st == "bulle" else 0.90))
    bg = _parse_hex_rgba(c.get("box_color"), ba, bg_def)
    acc_def = "f5c842" if st == "bandeau" else "72d8ff"
    acc = _parse_hex_rgba(c.get("accent_color"), 1.0, acc_def)
    ol = int(c.get("outline") or 0)
    ol_col = _parse_hex_rgba(c.get("outline_color"), 0.9, "1a2b40")

    key_data = f"v21|{st}|{raw}|{fp}|{size}|{fg}|{bg}|{acc}|{ol}|{ol_col}|{tx:.2f}|{W}x{H}"
    hsh = hashlib.md5(key_data.encode("utf-8")).hexdigest()[:14]
    out_path = os.path.join(tempfile.gettempdir(), f"regie_gfx_{st}_{hsh}.png")

    S = 2  # supersampling 2x pour des bords et pointes impeccables
    tmp_im = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp_im)

    if st == "bulle":
        fnt = pil_font(fp, max(10, size * S))
        max_tw = int(W * 0.72 * S)
        lines = _wrap_pil_lines(tdraw, raw, fnt, max_tw)
        lsp = max(4, int(size * S * 0.18))
        line_dims = []
        for ln in lines:
            bb = tdraw.textbbox((0, 0), ln or "Ag", font=fnt)
            line_dims.append((bb[2] - bb[0], bb[3] - bb[1]))
        tw = max(d[0] for d in line_dims)
        th = sum(d[1] for d in line_dims) + lsp * max(0, len(lines) - 1)
        pad_x = max(24, int(round(32 * sc * S)))
        pad_y = max(16, int(round(22 * sc * S)))
        bw = tw + 2 * pad_x
        bh = th + 2 * pad_y
        tail_h = max(18, int(round(28 * sc * S)))
        tail_w = max(18, int(round(28 * sc * S)))
        sh = max(6, int(round(8 * sc * S)))
        m = max(8, int(round(10 * sc * S)))
        iw = bw + 2 * m + sh
        ih = bh + tail_h + 2 * m + sh
        im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        rad = min(bh // 2 - 2, max(16, int(round(26 * sc * S))))
        border_w = max(3, int(round(max(3, ol) * sc * S)))
        border_col = ol_col if ol > 0 else (26, 43, 64, 220)
        # pointe orientée vers le centre de la scène
        if tx >= 0.42:
            tx1 = m + max(rad + 8, int(bw * 0.22))
            tx2 = tx1 + tail_w
            tip = (max(m + 6, tx1 - int(tail_w * 0.35)), m + bh + tail_h)
        else:
            tx2 = m + bw - max(rad + 8, int(bw * 0.22))
            tx1 = tx2 - tail_w
            tip = (min(m + bw - 6, tx2 + int(tail_w * 0.35)), m + bh + tail_h)
        tail_pts = [(tx1, m + bh - border_w - 2), (tx2, m + bh - border_w - 2), tip]
        # ombre douce
        sh_col = (0, 0, 0, 85)
        dr.rounded_rectangle([m + sh, m + sh, m + bw + sh, m + bh + sh], radius=rad, fill=sh_col)
        dr.polygon([(p[0] + sh, p[1] + sh) for p in tail_pts], fill=sh_col)
        # corps + contour + pointe fusionnée sans trait interne
        dr.rounded_rectangle([m, m, m + bw, m + bh], radius=rad, fill=bg, outline=border_col, width=border_w)
        dr.polygon(tail_pts, fill=bg)
        dr.line([tail_pts[0], tail_pts[2], tail_pts[1]], fill=border_col, width=border_w, joint="curve")
        # masque la ligne de bordure entre le corps et la pointe
        dr.line([(tx1 + border_w, m + bh - border_w), (tx2 - border_w, m + bh - border_w)], fill=bg, width=border_w + 4)
        # texte centré
        yy = m + pad_y
        for ln, (lw, lh) in zip(lines, line_dims):
            bb = dr.textbbox((0, 0), ln or "Ag", font=fnt)
            xx = m + (bw - lw) // 2 - bb[0]
            dr.text((xx, yy - bb[1]), ln, font=fnt, fill=fg)
            yy += lh + lsp

    elif st == "bandeau":
        l1, l2 = _split_two_lines(raw)
        f1 = pil_font(fp, max(12, size * S))
        f2 = pil_font(font_path("segoe"), max(10, int(size * 0.72 * S)))
        b1 = tdraw.textbbox((0, 0), l1 or "Ag", font=f1)
        w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
        if l2:
            b2 = tdraw.textbbox((0, 0), l2, font=f2)
            w2, h2 = b2[2] - b2[0], b2[3] - b2[1]
        else:
            b2 = (0, 0, 0, 0)
            w2, h2 = 0, 0
        bar_w = max(10, int(round(14 * sc * S)))
        pad_l = max(18, int(round(24 * sc * S)))
        pad_r = max(28, int(round(36 * sc * S)))
        pad_y = max(14, int(round(18 * sc * S)))
        gap = max(6, int(round(10 * sc * S))) if l2 else 0
        bw = min(int(W * 0.82 * S), bar_w + pad_l + max(w1, w2) + pad_r)
        bh = pad_y * 2 + h1 + gap + h2
        sh = max(6, int(round(8 * sc * S)))
        m = max(6, int(round(8 * sc * S)))
        iw, ih = bw + 2 * m + sh, bh + 2 * m + sh
        im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        rad = max(8, int(round(12 * sc * S)))
        # ombre
        dr.rounded_rectangle([m + sh, m + sh, m + bw + sh, m + bh + sh], radius=rad, fill=(0, 0, 0, 95))
        # fond principal
        dr.rounded_rectangle([m, m, m + bw, m + bh], radius=rad, fill=bg, outline=(114, 216, 255, 110), width=max(2, int(round(2 * sc * S))))
        # barre d'accent verticale à gauche
        dr.rounded_rectangle([m, m, m + bar_w + rad // 2, m + bh], radius=rad // 2, fill=acc)
        dr.rectangle([m + bar_w, m, m + bar_w + rad // 2, m + bh], fill=bg)
        # texte ligne 1 + ligne 2
        tx_x = m + bar_w + pad_l
        dr.text((tx_x - b1[0], m + pad_y - b1[1]), l1, font=f1, fill=fg)
        if l2:
            sub_col = (186, 224, 255, 245)
            dr.text((tx_x - b2[0], m + pad_y + h1 + gap - b2[1]), l2, font=f2, fill=sub_col)

    else:  # chapitre
        l1, l2 = _split_two_lines(raw)
        if l2:
            kicker, title = l1.upper(), l2
            fk = pil_font(font_path("segoe_b"), max(10, int(size * 0.46 * S)))
            ft = pil_font(fp, max(14, size * S))
            bk = tdraw.textbbox((0, 0), kicker, font=fk)
            kw, kh = bk[2] - bk[0], bk[3] - bk[1]
        else:
            kicker, title = "", l1
            fk = None
            ft = pil_font(fp, max(14, size * S))
            bk = (0, 0, 0, 0)
            kw, kh = 0, 0
        max_tw = int(W * 0.78 * S)
        tlines = _wrap_pil_lines(tdraw, title, ft, max_tw)
        lsp = max(6, int(size * S * 0.16))
        tdims = []
        for ln in tlines:
            bb = tdraw.textbbox((0, 0), ln or "Ag", font=ft)
            tdims.append((bb[2] - bb[0], bb[3] - bb[1]))
        tw = max(max(d[0] for d in tdims), kw)
        th = sum(d[1] for d in tdims) + lsp * max(0, len(tlines) - 1)
        pad_x = max(44, int(round(64 * sc * S)))
        pad_y = max(28, int(round(38 * sc * S)))
        gap = max(10, int(round(14 * sc * S))) if kicker else 0
        bw = min(int(W * 0.90 * S), max(int(W * 0.46 * S), tw + 2 * pad_x))
        bh = pad_y * 2 + kh + gap + th
        sh = max(8, int(round(10 * sc * S)))
        m = max(8, int(round(10 * sc * S)))
        iw, ih = bw + 2 * m + sh, bh + 2 * m + sh
        im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        rad = max(14, int(round(20 * sc * S)))
        dr.rounded_rectangle([m + sh, m + sh, m + bw + sh, m + bh + sh], radius=rad, fill=(0, 0, 0, 105))
        dr.rounded_rectangle([m, m, m + bw, m + bh], radius=rad, fill=bg, outline=(acc[0], acc[1], acc[2], 170), width=max(2, int(round(3 * sc * S))))
        # filets d'accent discrets en haut et en bas
        lw_rule = max(40, int(bw * 0.28))
        rx1 = m + (bw - lw_rule) // 2
        rule_h = max(4, int(round(5 * sc * S)))
        dr.rounded_rectangle([rx1, m + int(pad_y * 0.42), rx1 + lw_rule, m + int(pad_y * 0.42) + rule_h], radius=rule_h // 2, fill=acc)
        dr.rounded_rectangle([rx1, m + bh - int(pad_y * 0.42) - rule_h, rx1 + lw_rule, m + bh - int(pad_y * 0.42)], radius=rule_h // 2, fill=(245, 200, 66, 220))
        yy = m + pad_y
        if kicker and fk is not None:
            dr.text((m + (bw - kw) // 2 - bk[0], yy - bk[1]), kicker, font=fk, fill=(245, 200, 66, 255))
            yy += kh + gap
        for ln, (lw, lh) in zip(tlines, tdims):
            bb = dr.textbbox((0, 0), ln or "Ag", font=ft)
            dr.text((m + (bw - lw) // 2 - bb[0], yy - bb[1]), ln, font=ft, fill=fg)
            yy += lh + lsp

    final_w, final_h = max(4, iw // S), max(4, ih // S)
    im = im.resize((final_w, final_h), Image.LANCZOS)
    if not os.path.isfile(out_path):
        im.save(out_path, "PNG")
    bx = int(round(_clamp(tx * W - final_w / 2.0, 0, max(0, W - final_w))))
    by = int(round(_clamp(ty * H - final_h / 2.0, 0, max(0, H - final_h))))
    return out_path, final_w, final_h, bx, by


def build_slideshow(
    photos: List[str],
    dest: str,
    dur_per_photo: float = 3.5,
    ken_burns: bool = True,
    crossfade: float = 0.6,
    music_path: str = "",
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> str:
    """Crée une vidéo diaporama MP4 propre (zoom doux + fondus enchaînés + musique optionnelle)."""
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("ffmpeg est introuvable.")
    valid = [p for p in photos if p and os.path.isfile(p)]
    if not valid:
        raise RuntimeError("Ajoute au moins une photo pour créer le diaporama.")
    w, h = _even(max(320, int(width))), _even(max(180, int(height)))
    fps = max(15, min(60, int(fps)))
    d = max(1.0, float(dur_per_photo))
    cf = 0.0 if len(valid) < 2 else _clamp(float(crossfade), 0.0, d * 0.42)
    frames = max(15, int(round(d * fps)))
    cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-progress", "pipe:1"]
    for p in valid:
        if ken_burns:
            cmd += ["-i", _ff_path(p)]
        else:
            cmd += ["-loop", "1", "-t", f"{d + 0.25:.3f}", "-i", _ff_path(p)]
    has_mus = bool(music_path and os.path.isfile(music_path))
    mus_idx = len(valid)
    if has_mus:
        cmd += ["-stream_loop", "-1", "-i", _ff_path(music_path)]
    fc: List[str] = []
    for i in range(len(valid)):
        if ken_burns:
            # zoom doux et centré (1.0 -> 1.10) sans tremblement
            kb_w, kb_h = _even(int(w * 1.25)), _even(int(h * 1.25))
            fc.append(
                f"[{i}:v]scale={kb_w}:{kb_h}:force_original_aspect_ratio=increase,crop={kb_w}:{kb_h},setsar=1,"
                f"zoompan=z='min(zoom+0.0007,1.10)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
                f"settb=1/{fps},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{i}]"
            )
        else:
            fc.append(
                f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,"
                f"trim=duration={d:.3f},settb=1/{fps},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{i}]"
            )
    cur = "v0"
    total_dur = d
    for i in range(1, len(valid)):
        nxt = f"xf{i}"
        if cf > 0.05:
            off = max(0.05, total_dur - cf)
            fc.append(f"[{cur}][v{i}]xfade=transition=fade:duration={cf:.3f}:offset={off:.3f}[{nxt}]")
            total_dur = off + d
        else:
            fc.append(f"[{cur}][v{i}]concat=n=2:v=1:a=0[{nxt}]")
            total_dur += d
        cur = nxt
    if has_mus:
        fout_st = max(0.0, total_dur - min(1.5, total_dur * 0.25))
        fc.append(
            f"[{mus_idx}:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fout_st:.3f}:d={max(0.2, total_dur - fout_st):.3f},"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[aout]"
        )
    cmd += ["-filter_complex", ";".join(fc), "-map", f"[{cur}]"]
    if has_mus:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-t", f"{total_dur:.3f}", dest]
    run_ffmpeg_progress(cmd, total_dur, on_progress=on_progress)
    return dest


THUMB_STYLES = [
    ("impact", "⚡ Éclair YouTube"),
    ("bandeau", "🎬 Bandeau Padawan"),
    ("cinema", "✨ Cinéma doré"),
    ("pop", "🔥 Affiche vive"),
]


def render_thumbnail(
    bg_image: Any,
    title: str,
    subtitle: str = "",
    badge: str = "",
    style: str = "impact",
    out_path: str = "",
) -> Any:
    """Fabrique une vignette nette 1280×720 (PNG ou JPG) avec titre accrocheur, sous-titre et badge."""
    if not HAS_PIL:
        raise RuntimeError("Pillow est requis pour créer une vignette.")
    W, H = 1280, 720
    if isinstance(bg_image, str) and bg_image and os.path.isfile(bg_image):
        src = Image.open(bg_image).convert("RGB")
        sw, sh = src.size
        scale = max(W / max(1, sw), H / max(1, sh))
        nw, nh = max(W, int(round(sw * scale))), max(H, int(round(sh * scale)))
        src = src.resize((nw, nh), Image.LANCZOS)
        left, top = (nw - W) // 2, (nh - H) // 2
        base = src.crop((left, top, left + W, top + H)).convert("RGBA")
    elif HAS_PIL and isinstance(bg_image, Image.Image):
        src = bg_image.convert("RGB").resize((W, H), Image.LANCZOS)
        base = src.convert("RGBA")
    else:
        # Dégradé sombre Padawan si aucune image de fond
        base = Image.new("RGBA", (W, H), (11, 26, 46, 255))
        dr0 = ImageDraw.Draw(base)
        for y in range(H):
            k = y / H
            r = int(7 + 16 * k)
            g = int(14 + 34 * k)
            b = int(32 + 54 * k)
            dr0.line([(0, y), (W, y)], fill=(r, g, b, 255))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    title_txt = (title or "").strip() or "MON TITRE"
    sub_txt = (subtitle or "").strip()
    badge_txt = (badge or "").strip().upper()

    if style == "bandeau":
        # Bandeau Padawan en bas
        bh = 245 if sub_txt else 195
        dr.rectangle([0, H - bh, W, H], fill=(11, 26, 51, 228))
        dr.rectangle([0, H - bh, W, H - bh + 8], fill=(114, 216, 255, 255))
        dr.rectangle([0, H - bh, 18, H], fill=(245, 200, 66, 255))
        t_col, s_col, ol_col, ol_w = (255, 255, 255, 255), (186, 224, 255, 255), (0, 0, 0, 180), 3
        f_title = pil_font(font_path("segoe_b"), 82)
        f_sub = pil_font(font_path("segoe"), 40)
        lines = _wrap_pil_lines(dr, title_txt, f_title, W - 120)[:2]
        if len(lines) > 1:
            f_title = pil_font(font_path("segoe_b"), 66)
            lines = _wrap_pil_lines(dr, title_txt, f_title, W - 120)[:2]
        yy = H - bh + 28
        for ln in lines:
            dr.text((54, yy), ln, font=f_title, fill=t_col, stroke_width=ol_w, stroke_fill=ol_col)
            bb = dr.textbbox((0, 0), ln, font=f_title)
            yy += (bb[3] - bb[1]) + 14
        if sub_txt:
            dr.text((54, min(H - 58, yy + 6)), sub_txt[:72], font=f_sub, fill=s_col)

    elif style == "cinema":
        # Voile cinéma centré + titre doré
        dr.rectangle([0, 0, W, H], fill=(6, 12, 24, 130))
        dr.rectangle([80, 150, W - 80, 156], fill=(245, 200, 66, 210))
        dr.rectangle([80, H - 156, W - 80, H - 150], fill=(245, 200, 66, 210))
        f_title = pil_font(font_path("georgia"), 94)
        lines = _wrap_pil_lines(dr, title_txt, f_title, W - 200)[:3]
        if len(lines) >= 3:
            f_title = pil_font(font_path("georgia"), 74)
            lines = _wrap_pil_lines(dr, title_txt, f_title, W - 200)[:3]
        f_sub = pil_font(font_path("segoe"), 42)
        tot_h = sum((dr.textbbox((0, 0), ln, font=f_title)[3] - dr.textbbox((0, 0), ln, font=f_title)[1]) + 14 for ln in lines)
        if sub_txt:
            tot_h += 64
        yy = (H - tot_h) // 2
        for ln in lines:
            bb = dr.textbbox((0, 0), ln, font=f_title)
            lw = bb[2] - bb[0]
            dr.text(((W - lw) // 2, yy), ln, font=f_title, fill=(245, 200, 66, 255), stroke_width=5, stroke_fill=(0, 0, 0, 230))
            yy += (bb[3] - bb[1]) + 14
        if sub_txt:
            bb = dr.textbbox((0, 0), sub_txt[:68], font=f_sub)
            dr.text(((W - (bb[2] - bb[0])) // 2, yy + 14), sub_txt[:68], font=f_sub, fill=(240, 248, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 200))

    elif style == "pop":
        # Affiche vive : bande latérale lumineuse + gros titre jaune
        dr.polygon([(0, 0), (int(W * 0.62), 0), (int(W * 0.50), H), (0, H)], fill=(10, 22, 44, 210))
        dr.polygon([(int(W * 0.62), 0), (int(W * 0.64), 0), (int(W * 0.52), H), (int(W * 0.50), H)], fill=(245, 200, 66, 255))
        f_title = pil_font(font_path("impact"), 102)
        lines = _wrap_pil_lines(dr, title_txt.upper(), f_title, int(W * 0.50))[:3]
        if len(lines) >= 3:
            f_title = pil_font(font_path("impact"), 82)
            lines = _wrap_pil_lines(dr, title_txt.upper(), f_title, int(W * 0.50))[:3]
        f_sub = pil_font(font_path("segoe_b"), 38)
        yy = 175
        for ln in lines:
            dr.text((52, yy), ln, font=f_title, fill=(245, 200, 66, 255), stroke_width=7, stroke_fill=(0, 0, 0, 255))
            bb = dr.textbbox((0, 0), ln, font=f_title)
            yy += (bb[3] - bb[1]) + 16
        if sub_txt:
            dr.text((54, min(H - 85, yy + 18)), sub_txt[:46], font=f_sub, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 220))

    else:  # impact (Éclair YouTube)
        # Dégradé sombre sur le bas
        for y in range(H // 3, H):
            a = int(215 * ((y - H // 3) / (H - H // 3)) ** 1.3)
            dr.line([(0, y), (W, y)], fill=(5, 10, 20, a))
        f_title = pil_font(font_path("impact"), 112)
        lines = _wrap_pil_lines(dr, title_txt.upper(), f_title, W - 120)[:2]
        if len(lines) > 1:
            f_title = pil_font(font_path("impact"), 92)
            lines = _wrap_pil_lines(dr, title_txt.upper(), f_title, W - 120)[:2]
        f_sub = pil_font(font_path("segoe_b"), 42)
        tot_h = sum((dr.textbbox((0, 0), ln, font=f_title)[3] - dr.textbbox((0, 0), ln, font=f_title)[1]) + 12 for ln in lines)
        if sub_txt:
            tot_h += 58
        yy = H - tot_h - 46
        dr.rounded_rectangle([54, yy - 18, 220, yy - 8], radius=4, fill=(245, 200, 66, 255))
        for ln in lines:
            dr.text((54, yy), ln, font=f_title, fill=(255, 255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0, 255))
            bb = dr.textbbox((0, 0), ln, font=f_title)
            yy += (bb[3] - bb[1]) + 12
        if sub_txt:
            dr.text((56, yy + 6), sub_txt[:68], font=f_sub, fill=(114, 216, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 230))

    # Badge accrocheur
    if badge_txt:
        fb = pil_font(font_path("segoe_b"), 36)
        bb = dr.textbbox((0, 0), badge_txt, font=fb)
        bw, bh = (bb[2] - bb[0]) + 42, (bb[3] - bb[1]) + 22
        bx = (W - bw - 44) if style == "pop" else ((W - bw) // 2 if style == "cinema" else 48)
        by = 44
        b_fill = (217, 58, 58, 245) if style == "impact" else (245, 200, 66, 245)
        b_fg = (255, 255, 255, 255) if style == "impact" else (7, 15, 28, 255)
        dr.rounded_rectangle([bx + 4, by + 4, bx + bw + 4, by + bh + 4], radius=12, fill=(0, 0, 0, 120))
        dr.rounded_rectangle([bx, by, bx + bw, by + bh], radius=12, fill=b_fill)
        dr.text((bx + 21 - bb[0], by + 11 - bb[1]), badge_txt, font=fb, fill=b_fg)

    out = Image.alpha_composite(base, ov).convert("RGB")
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        if out_path.lower().endswith((".jpg", ".jpeg")):
            out.save(out_path, "JPEG", quality=92, optimize=True)
        else:
            out.save(out_path, "PNG")
    return out


# ----- Voix de narration locale (Windows WinRT OneCore + SAPI, 100 % hors-ligne)
_TTS_CACHE: Optional[List[Dict[str, str]]] = None


def list_tts_voices(force: bool = False) -> List[Dict[str, str]]:
    """Liste les voix locales installées (fr-CA en priorité, puis fr-FR, puis autres)."""
    global _TTS_CACHE
    if _TTS_CACHE is not None and not force:
        return list(_TTS_CACHE)
    voices: List[Dict[str, str]] = []
    seen = set()
    if IS_WIN:
        ps = (
            "$out = @()\n"
            "try {\n"
            "  [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime] | Out-Null\n"
            "  foreach ($v in [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices) {\n"
            "    $out += ('winrt|' + $v.Language + '|' + $v.DisplayName + '|' + $v.Gender)\n"
            "  }\n"
            "} catch {}\n"
            "try {\n"
            "  Add-Type -AssemblyName System.Speech\n"
            "  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
            "  foreach ($v in $s.GetInstalledVoices()) {\n"
            "    if ($v.Enabled) { $i = $v.VoiceInfo; $out += ('sapi|' + $i.Culture.Name + '|' + $i.Name + '|' + $i.Gender) }\n"
            "  }\n"
            "  $s.Dispose()\n"
            "} catch {}\n"
            "$out -join \"`n\"\n"
        )
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                **_hidden_kwargs(), timeout=12
            )
            txt = (r.stdout or b"").decode("utf-8", "replace")
            for ln in txt.splitlines():
                parts = ln.strip().split("|")
                if len(parts) < 3:
                    continue
                eng, lang, name = parts[0], parts[1], parts[2]
                gender = parts[3] if len(parts) > 3 else ""
                k = (eng, name.lower())
                if k in seen or not name:
                    continue
                seen.add(k)
                star = " ★" if lang.lower().startswith("fr-ca") else (" · FR" if lang.lower().startswith("fr") else "")
                voices.append({
                    "engine": eng, "lang": lang, "name": name, "gender": gender,
                    "label": f"{name} ({lang}){star}",
                })
        except Exception:
            pass
    else:
        for exe in ("espeak-ng", "espeak"):
            if shutil.which(exe):
                voices.append({"engine": exe, "lang": "fr", "name": "fr", "gender": "", "label": f"Voix Linux ({exe}, fr)"})
                break

    def _rank(v: Dict[str, str]) -> Tuple[int, int, str]:
        lg = (v.get("lang") or "").lower()
        r_lang = 0 if lg.startswith("fr-ca") else (1 if lg.startswith("fr") else 2)
        r_eng = 0 if v.get("engine") == "winrt" else 1
        return (r_lang, r_eng, (v.get("name") or "").lower())

    voices.sort(key=_rank)
    _TTS_CACHE = voices
    return list(voices)


def synthesize_tts(
    text: str,
    dest_wav: str,
    voice_name: str = "",
    engine: str = "auto",
    speed: str = "normal",
) -> str:
    """Génère un WAV de narration local (hors-ligne, gratuit) à partir d'un texte."""
    clean = (text or "").strip()
    if not clean:
        raise RuntimeError("Écris d'abord le texte à faire lire.")
    os.makedirs(os.path.dirname(os.path.abspath(dest_wav)), exist_ok=True)
    speed_k = (speed or "normal").lower()
    winrt_rate = {"lent": 0.85, "normal": 1.0, "vif": 1.18}.get(speed_k, 1.0)
    sapi_rate = {"lent": -2, "normal": 0, "vif": 2}.get(speed_k, 0)

    if IS_WIN:
        voices = list_tts_voices()
        chosen = None
        if voice_name:
            for v in voices:
                if v["name"] == voice_name or v["label"] == voice_name:
                    chosen = v
                    break
        if chosen is None and voices:
            chosen = voices[0]
        use_eng = engine if engine in ("winrt", "sapi") else (chosen["engine"] if chosen else "sapi")
        vname = chosen["name"] if chosen else voice_name
        tf = os.path.join(tempfile.gettempdir(), f"regie_tts_{uuid.uuid4().hex[:8]}.txt")
        ps_file = os.path.join(tempfile.gettempdir(), f"regie_tts_{uuid.uuid4().hex[:8]}.ps1")
        raw_wav = os.path.join(tempfile.gettempdir(), f"regie_tts_{uuid.uuid4().hex[:8]}_raw.wav")
        try:
            with open(tf, "w", encoding="utf-8") as f:
                f.write(clean)
            if use_eng == "winrt":
                ps_code = (
                    "param($TxtPath, $OutPath, $VoiceName, [double]$Rate)\n"
                    "Add-Type -AssemblyName System.Runtime.WindowsRuntime\n"
                    "[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime] | Out-Null\n"
                    "$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]\n"
                    "function Await($op, $t) { $tk = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $tk.Wait(-1) | Out-Null; return $tk.Result }\n"
                    "$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer\n"
                    "$all = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices\n"
                    "$v = $null\n"
                    "if ($VoiceName) { $v = $all | Where-Object { $_.DisplayName -eq $VoiceName } | Select-Object -First 1 }\n"
                    "if (-not $v) { $v = $all | Where-Object { $_.Language -like 'fr-CA*' } | Select-Object -First 1 }\n"
                    "if (-not $v) { $v = $all | Where-Object { $_.Language -like 'fr*' } | Select-Object -First 1 }\n"
                    "if ($v) { $synth.Voice = $v }\n"
                    "try { $synth.Options.SpeakingRate = $Rate } catch {}\n"
                    "$txt = [System.IO.File]::ReadAllText($TxtPath, [System.Text.Encoding]::UTF8)\n"
                    "$st = Await ($synth.SynthesizeTextToStreamAsync($txt)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])\n"
                    "$inS = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($st)\n"
                    "$fs = [System.IO.File]::Create($OutPath)\n"
                    "$inS.CopyTo($fs)\n"
                    "$fs.Close(); $inS.Close(); $st.Dispose(); $synth.Dispose()\n"
                )
                args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_file,
                        tf, raw_wav, vname or "", f"{winrt_rate:.2f}"]
            else:
                ps_code = (
                    "param($TxtPath, $OutPath, $VoiceName, [int]$Rate)\n"
                    "Add-Type -AssemblyName System.Speech\n"
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
                    "if ($VoiceName) { try { $s.SelectVoice($VoiceName) } catch {} }\n"
                    "$s.Rate = $Rate\n"
                    "$s.SetOutputToWaveFile($OutPath)\n"
                    "$txt = [System.IO.File]::ReadAllText($TxtPath, [System.Text.Encoding]::UTF8)\n"
                    "$s.Speak($txt)\n"
                    "$s.Dispose()\n"
                )
                args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_file,
                        tf, raw_wav, vname or "", str(sapi_rate)]
            with open(ps_file, "w", encoding="utf-8") as f:
                f.write(ps_code)
            r = subprocess.run(args, **_hidden_kwargs(), timeout=90)
            if r.returncode != 0 or not os.path.isfile(raw_wav) or os.path.getsize(raw_wav) < 100:
                if use_eng == "winrt":
                    return synthesize_tts(clean, dest_wav, voice_name="", engine="sapi", speed=speed_k)
                err = (r.stderr or b"").decode("utf-8", "replace")[-300:]
                raise RuntimeError(err or "Impossible de créer la voix Windows.")
            # Conversion propre en WAV 48 kHz stéréo pour un mixage fluide dans ffmpeg
            ff = find_ffmpeg()
            if ff:
                r2 = subprocess.run(
                    [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", raw_wav,
                     "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", dest_wav],
                    **_hidden_kwargs(), timeout=60
                )
                if r2.returncode == 0 and os.path.isfile(dest_wav):
                    return dest_wav
            shutil.copy2(raw_wav, dest_wav)
            return dest_wav
        finally:
            for tmp in (tf, ps_file, raw_wav):
                try:
                    if os.path.isfile(tmp):
                        os.remove(tmp)
                except Exception:
                    pass

    # Hors Windows (ex. Linux) : espeak-ng / espeak si disponible, sinon message clair
    for exe in ("espeak-ng", "espeak"):
        if shutil.which(exe):
            wpm = {"lent": "130", "normal": "165", "vif": "205"}.get(speed_k, "165")
            r = subprocess.run([exe, "-v", "fr", "-s", wpm, "-w", dest_wav, clean], **_hidden_kwargs(), timeout=60)
            if r.returncode == 0 and os.path.isfile(dest_wav):
                return dest_wav
    raise RuntimeError("La voix écrite locale utilise la synthèse Windows (intégrée à Windows 10/11), absente sur ce système.")



class Composer:
    """Construit et lance la commande ffmpeg d'un projet (export ou aperçu)."""

    def __init__(self, proj: Dict[str, Any]):
        self.proj = normalize_project(proj)

    def _inputs(self, clips: List[Dict[str, Any]]) -> Tuple[List[str], Dict[str, int]]:
        args: List[str] = []
        index: Dict[str, int] = {}
        i = 0
        for c in clips:
            if c.get("kind") in ("text", "fx") or not c.get("path"):
                continue
            p = _ff_path(c["path"])
            key = p + ("#img" if c.get("kind") == "image" else "")
            if key in index:
                continue
            if c.get("kind") == "image":
                need = 6.0
                for o in clips:
                    if o.get("kind") == "image" and _ff_path(o.get("path") or "") == p:
                        need = max(need, clip_end(o) + 1.0)
                args += ["-loop", "1", "-t", f"{need:.3f}", "-i", p]
            else:
                args += ["-i", p]
            index[key] = i
            i += 1
        return args, index

    def _all_clips(self) -> List[Dict[str, Any]]:
        out = []
        for tr in ("video", "dessus", "son", "musique", "texte"):
            out.extend(self.proj["tracks"].get(tr) or [])
        return out

    @staticmethod
    def _base_vchain(c: Dict[str, Any], inp: int, start_from: float) -> Optional[Tuple[List[str], float, float]]:
        """Découpe, vitesse, rotation, miroir, recadrage, couleur. Retourne (chaîne, début, fin) relatifs."""
        t0, t1 = float(c["start"]), clip_end(c)
        if t1 <= start_from:
            return None
        src_in = float(c.get("src_in") or 0)
        if t0 < start_from:
            src_in += (start_from - t0) * (float(c.get("speed") or 1) or 1)
            t0 = start_from
        chain = [f"[{inp}:v]setpts=PTS-STARTPTS"]
        if c.get("kind") != "image":
            chain.append(f"trim=start={src_in:.3f}:end={float(c.get('src_out') or src_in + 0.2):.3f}")
            chain.append("setpts=PTS-STARTPTS")
        sp = float(c.get("speed") or 1) or 1.0
        if abs(sp - 1) > 0.02:
            chain.append(f"setpts=PTS/{sp:.4f}")
        rot = int(c.get("rotate") or 0) % 360
        if rot == 90:
            chain.append("transpose=1")
        elif rot == 180:
            chain.append("transpose=1,transpose=1")
        elif rot == 270:
            chain.append("transpose=2")
        if c.get("flip_h"):
            chain.append("hflip")
        if c.get("flip_v"):
            chain.append("vflip")
        crop = c.get("crop")
        if crop and len(crop) == 4:
            cw = max(0.05, min(1.0, float(crop[2])))
            ch = max(0.05, min(1.0, float(crop[3])))
            cx = max(0.0, min(1.0 - cw, float(crop[0])))
            cy = max(0.0, min(1.0 - ch, float(crop[1])))
            chain.append(f"crop=iw*{cw:.4f}:ih*{ch:.4f}:iw*{cx:.4f}:ih*{cy:.4f}")
        col = _vf_color(c)
        if col:
            chain.append(col)
        return chain, t0 - start_from, t1 - start_from

    @staticmethod
    def _fades(c: Dict[str, Any], td: float, skip: float = 0.0) -> List[str]:
        """Fondus du plan ; skip = partie du plan déjà passée (aperçu au milieu d'un plan)."""
        out = []
        fi, fo = float(c.get("fade_in") or 0), float(c.get("fade_out") or 0)
        if skip >= fi - 0.02:
            fi = 0.0
        else:
            fi = fi - skip
        if fi > 0:
            out.append(f"fade=t=in:st=0:d={min(fi, td / 2):.3f}:alpha=1")
        if fo > 0:
            out.append(f"fade=t=out:st={max(0, td - fo):.3f}:d={min(fo, td / 2):.3f}:alpha=1")
        return out

    @staticmethod
    def overlay_size(c: Dict[str, Any], W: int, H: int) -> Tuple[int, int, int]:
        """Taille en pixels d'un calque par-dessus (largeur, hauteur, bordure) pour un cadre W×H."""
        ow = _even(max(8, int(W * _clamp(float(c.get("ov_w") or 0.3), 0.03, 1.0))))
        bw = max(2, int(round(min(W, H) * 0.006))) if c.get("ov_border", True) else 0
        if (c.get("ov_shape") or "rond") == "rond":
            oh = ow
        else:
            sw, sh = float(c.get("src_w") or 16), float(c.get("src_h") or 9)
            rot = int(c.get("rotate") or 0) % 180
            if rot == 90:
                sw, sh = sh, sw
            crop = c.get("crop")
            if crop and len(crop) == 4:
                sw, sh = sw * float(crop[2]), sh * float(crop[3])
            oh = _even(max(8, int(ow * sh / max(1.0, sw))))
        return ow, oh, bw

    def _video_chain(self, w: int, h: int, fps: int, start_from: float = 0.0, animate: bool = True) -> Tuple[str, str, List[str], Dict[str, int]]:
        """Retourne (filter_complex, vlabel, input_args, index)."""
        clips = self._all_clips()
        in_args, index = self._inputs(clips)
        bg = _hex(self.proj.get("bg"), "000000")
        dur = max(0.2, project_duration(self.proj) - start_from)
        sc = min(w, h) / 1080.0  # tailles relatives (texte, bordures) : même rendu en aperçu et à l'export
        fc: List[str] = [f"color=c=0x{bg}:s={w}x{h}:d={dur:.3f}:r={fps}[base]"]
        muted = self.proj.get("muted") or {}
        tracks = self.proj["tracks"]
        cur = "base"
        n = 0
        # 1) piste Vidéo : plein cadre, placée à son instant sur la timeline
        for c in tracks.get("video") or []:
            if c.get("kind") not in ("video", "image"):
                continue
            p = _ff_path(c.get("path") or "")
            key = p + ("#img" if c.get("kind") == "image" else "")
            if key not in index:
                continue
            got = self._base_vchain(c, index[key], start_from)
            if not got:
                continue
            chain, a, b = got
            chain.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=bicubic")
            chain.append(f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x{bg}")
            chain.append(f"fps={fps},format=rgba,setsar=1")
            chain += self._fades(c, b - a, max(0.0, start_from - float(c["start"])))
            chain.append(f"setpts=PTS+{a:.3f}/TB")
            lab = f"v{n}"
            fc.append(",".join(chain) + f"[{lab}]")
            nxt = f"o{n}"
            fc.append(f"[{cur}][{lab}]overlay=0:0:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[{nxt}]")
            cur = nxt
            n += 1
        # 2) interjection « zoom sur un détail » (agit sur l'image de fond)
        fx = [c for c in (tracks.get("effets") or []) if not muted.get("effets") and clip_end(c) > start_from]
        zooms = [c for c in fx if c.get("fx") == "zoom"]
        if zooms:
            z, x, y = "1", "0", "0"
            for c in zooms:
                a0 = float(c["start"]) - start_from  # peut être négatif (aperçu au milieu de l'effet)
                a = max(0.0, a0)
                b = clip_end(c) - start_from
                ramp = max(0.08, min(0.4, (b - a0) / 3))
                f = _clamp(float(c.get("zf") or 2.0) * (0.5 + 0.5 * float(c.get("intensity") or 1)), 1.1, 5.0)
                zx, zy = _clamp(float(c.get("zx", 0.5)), 0, 1), _clamp(float(c.get("zy", 0.5)), 0, 1)
                k = f"min(1,max(0,(it-({a0:.3f}))/{ramp:.3f}))*min(1,max(0,({b:.3f}-it)/{ramp:.3f}))"
                z = f"if(between(it,{a:.3f},{b:.3f}),1+{f - 1:.3f}*{k},{z})"
                x = f"if(between(it,{a:.3f},{b:.3f}),max(0,min(iw-iw/zoom,{zx:.4f}*iw-iw/zoom/2)),{x})"
                y = f"if(between(it,{a:.3f},{b:.3f}),max(0,min(ih-ih/zoom,{zy:.4f}*ih-ih/zoom/2)),{y})"
            fc.append(f"[{cur}]zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps={fps}[zm]")
            cur = "zm"
        # 3) calques par-dessus (image, vidéo, webcam) : position, taille, cadre rond ou carré
        if not muted.get("dessus"):
            for c in tracks.get("dessus") or []:
                if c.get("kind") not in ("video", "image"):
                    continue
                p = _ff_path(c.get("path") or "")
                key = p + ("#img" if c.get("kind") == "image" else "")
                if key not in index:
                    continue
                got = self._base_vchain(c, index[key], start_from)
                if not got:
                    continue
                chain, a, b = got
                td = b - a
                ow, oh, bw = self.overlay_size(c, w, h)
                lab = f"d{n}"
                chain.append(f"fps={fps}")
                if (c.get("ov_shape") or "rond") == "rond":
                    chain.append("crop='min(iw,ih)':'min(iw,ih)'")
                    chain.append(f"scale={ow}:{ow}:flags=bicubic,format=rgba,setsar=1")
                    fc.append(",".join(chain) + f"[{lab}s]")
                    fc.append(f"color=c=black:s={ow}x{ow}:d={td + 0.5:.3f}:r={fps},format=gray,"
                              f"geq=lum='if(lte((X-W/2+0.5)*(X-W/2+0.5)+(Y-H/2+0.5)*(Y-H/2+0.5),(W/2-1)*(W/2-1)),255,0)'[{lab}m]")
                    fc.append(f"[{lab}s][{lab}m]alphamerge[{lab}a]")
                    src = f"{lab}a"
                    if bw:
                        S = ow + 2 * bw
                        fc.append(f"color=c=white:s={S}x{S}:d={td + 0.5:.3f}:r={fps},format=rgba,"
                                  f"geq=r=255:g=255:b=255:a='if(lte((X-W/2+0.5)*(X-W/2+0.5)+(Y-H/2+0.5)*(Y-H/2+0.5),(W/2-1)*(W/2-1)),255,0)'[{lab}r]")
                        fc.append(f"[{lab}r][{src}]overlay={bw}:{bw}:shortest=1[{lab}b]")
                        src = f"{lab}b"
                    post = [f"[{src}]null"]
                else:
                    chain.append(f"scale={ow}:{oh}:flags=bicubic,format=rgba,setsar=1")
                    if bw:
                        chain.append(f"pad=iw+{2 * bw}:ih+{2 * bw}:{bw}:{bw}:color=white")
                    fc.append(",".join(chain) + f"[{lab}s]")
                    post = [f"[{lab}s]null"]
                post += self._fades(c, td, max(0.0, start_from - float(c["start"])))
                post.append(f"setpts=PTS+{a:.3f}/TB")
                fc.append(",".join(post) + f"[{lab}]")
                ox = int(round(float(c.get("ov_x") or 0) * w))
                oy = int(round(float(c.get("ov_y") or 0) * h))
                nxt = f"o{n}"
                fc.append(f"[{cur}][{lab}]overlay=x={ox}:y={oy}:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[{nxt}]")
                cur = nxt
                n += 1
        # 4) textes (titres anciens + textes placés 2.0 + bulle à pointe / bandeau présentateur / carton chapitre 2.1)
        legacy_font = _font_file()
        next_inp = len(index)
        for c in tracks.get("texte") or []:
            if muted.get("texte"):
                continue
            t0, t1 = float(c["start"]), clip_end(c)
            if t1 <= start_from:
                continue
            a, b = max(0, t0 - start_from), t1 - start_from
            raw = c.get("text") or ""
            if not raw.strip():
                continue
            gst = _graphic_text_style(c)
            if gst:
                png_path, gw, gh, bx, by = render_graphic_text_png(c, w, h)
                td = max(0.2, b - a)
                in_args += ["-loop", "1", "-t", f"{td + 0.5:.3f}", "-i", _ff_path(png_path)]
                gin = next_inp
                next_inp += 1
                glab = f"g{n}"
                nxt = f"t{n}"
                n += 1
                gchain = [f"[{gin}:v]fps={fps},format=rgba"]
                fi = float(c.get("fade_in") or (0.25 if gst == "bandeau" else (0.45 if gst == "chapitre" else 0.22)))
                fo = float(c.get("fade_out") or (0.25 if gst == "bandeau" else (0.45 if gst == "chapitre" else 0.20)))
                if animate:
                    skip = max(0.0, start_from - t0)
                    if fi > 0 and skip < fi:
                        gchain.append(f"fade=t=in:st=0:d={max(0.05, fi - skip):.3f}:alpha=1")
                    if fo > 0 and td > 0.15:
                        dfo = min(fo, td * 0.45)
                        gchain.append(f"fade=t=out:st={max(0.0, td - dfo):.3f}:d={dfo:.3f}:alpha=1")
                gchain.append(f"setpts=PTS+{a:.3f}/TB")
                fc.append(",".join(gchain) + f"[{glab}]")
                ox_expr, oy_expr = str(bx), str(by)
                if animate:
                    if gst == "bandeau":
                        # glisse en douceur depuis la gauche (0,38 s, décélération)
                        dist = max(40, int(gw + bx + 20))
                        ox_expr = f"'if(lt(t-{a:.3f},0.38),{bx}-{dist}*pow(1-(t-{a:.3f})/0.38,2),{bx})'"
                    elif gst == "chapitre":
                        # léger glissement vers le haut (0,45 s)
                        dy = max(8, int(round(18 * sc)))
                        oy_expr = f"'if(lt(t-{a:.3f},0.45),{by}+{dy}*pow(1-(t-{a:.3f})/0.45,2),{by})'"
                    elif gst == "bulle":
                        # apparition douce vers le haut (0,24 s)
                        dy = max(6, int(round(14 * sc)))
                        oy_expr = f"'if(lt(t-{a:.3f},0.24),{by}+{dy}*pow(1-(t-{a:.3f})/0.24,2),{by})'"
                fc.append(f"[{cur}][{glab}]overlay=x={ox_expr}:y={oy_expr}:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[{nxt}]")
                cur = nxt
                continue
            tf = _text_file(raw)
            col = _hex(c.get("color"), "ffffff")
            size = max(6, int(round(int(c.get("font_size") or 52) * sc)))
            nxt = f"t{n}"
            n += 1
            if c.get("tx") is None or c.get("ty") is None:
                # titre 1.x : centré horizontalement, en haut / au centre / en bas
                pos = c.get("position") or "bas"
                y = "h*0.08" if pos == "haut" else ("(h-text_h)/2" if pos == "centre" else "h*0.82")
                font_opt = f":fontfile='{legacy_font}'" if legacy_font else ""
                fc.append(
                    f"[{cur}]drawtext=textfile='{tf}':expansion=none:fontsize={size}:fontcolor=0x{col}"
                    f"{font_opt}:x=(w-text_w)/2:y={y}:borderw={max(1, int(round(3 * sc)))}:bordercolor=0x000000@0.7"
                    f":enable='between(t,{a:.3f},{b:.3f})'[{nxt}]"
                )
                cur = nxt
                continue
            fp = _ff_escape_path(font_path(c.get("font")))
            tx, ty = _clamp(float(c["tx"]), 0, 1), _clamp(float(c["ty"]), 0, 1)
            size = fit_text_size(c, w, h)
            opts = [f"textfile='{tf}'", "expansion=none"]
            if fp:
                opts.append(f"fontfile='{fp}'")
            if c.get("pop"):
                k = f"min(1,max(0,(t-{a:.3f})/0.28))"
                opts.append(f"fontsize='{size}*(0.35+0.65*{k}+0.3*sin({k}*PI))'")
            else:
                opts.append(f"fontsize={size}")
            opts.append(f"fontcolor=0x{col}")
            opts.append(f"line_spacing={max(0, int(size * 0.15))}")
            opts.append(f"x='max(0,min(w-text_w,{tx:.4f}*w-text_w/2))'")
            opts.append(f"y='max(0,min(h-text_h,{ty:.4f}*h-text_h/2))'")
            ol = int(c.get("outline") or 0)
            if ol > 0:
                opts.append(f"borderw={max(1, int(round(ol * sc)))}:bordercolor=0x{_hex(c.get('outline_color'), '000000')}")
            if c.get("box"):
                ba = _clamp(float(c.get("box_alpha") if c.get("box_alpha") is not None else 0.6), 0.05, 1.0)
                opts.append(f"box=1:boxcolor=0x{_hex(c.get('box_color'), '000000')}@{ba:.2f}:boxborderw={max(2, int(round(18 * sc)))}")
            fi, fo = float(c.get("fade_in") or 0), float(c.get("fade_out") or 0)
            if fi > 0 or fo > 0:
                ea = f"min(1,(t-{a:.3f})/{max(0.05, fi):.3f})" if fi > 0 else "1"
                eb = f"min(1,({b:.3f}-t)/{max(0.05, fo):.3f})" if fo > 0 else "1"
                opts.append(f"alpha='max(0,min({ea},{eb}))'")
            opts.append(f"enable='between(t,{a:.3f},{b:.3f})'")
            fc.append(f"[{cur}]drawtext=" + ":".join(opts) + f"[{nxt}]")
            cur = nxt
        # 5) secousse puis flash (sur l'image finale)
        shakes = [c for c in fx if c.get("fx") == "secousse"]
        if shakes:
            A = max(2, int(min(w, h) * 0.022))
            dx, dy = [], []
            for i, c in enumerate(shakes):
                a = max(0.0, float(c["start"]) - start_from)
                b = clip_end(c) - start_from
                amp = A * _clamp(float(c.get("intensity") or 1), 0.2, 1.0)
                dx.append(f"if(between(t,{a:.3f},{b:.3f}),{amp:.1f}*sin(t*57+{i}),0)")
                dy.append(f"if(between(t,{a:.3f},{b:.3f}),{amp:.1f}*cos(t*43+{i}),0)")
            fc.append(f"[{cur}]pad=iw+{2 * A}:ih+{2 * A}:{A}:{A}:color=0x{bg},"
                      f"crop={w}:{h}:x='{A}+{'+'.join(dx)}':y='{A}+{'+'.join(dy)}'[sk]")
            cur = "sk"
        flashes = [c for c in fx if c.get("fx") == "flash"]
        if flashes:
            terms = []
            for c in flashes:
                a0 = float(c["start"]) - start_from
                a = max(0.0, a0)
                b = clip_end(c) - start_from
                d = max(0.05, b - a0)
                amp = 0.75 * _clamp(float(c.get("intensity") or 1), 0.2, 1.0)
                terms.append(f"if(between(t,{a:.3f},{b:.3f}),{amp:.2f}*(1-(t-({a0:.3f}))/{d:.3f}),0)")
            fc.append(f"[{cur}]format=yuv420p,eq=brightness='{'+'.join(terms)}':eval=frame[fl]")
            cur = "fl"
        return ";".join(fc), cur, in_args, index

    def _audio_chain(self, index: Dict[str, int], start_from: float = 0.0) -> Tuple[str, Optional[str]]:
        muted = self.proj.get("muted") or {}
        parts: List[str] = []
        voice: List[str] = []
        music: List[str] = []
        other: List[str] = []
        voice_ranges: List[Tuple[float, float]] = []
        clean_audio = bool(self.proj.get("clean_audio"))
        trim_silence = bool(self.proj.get("trim_silence"))
        has_son_voice = (not muted.get("son")) and any(
            c.get("path") and c.get("kind") not in ("text", "image", "fx") and not c.get("sfx")
            for c in (self.proj["tracks"].get("son") or [])
        )
        n = 0
        for track in ("video", "dessus", "son", "musique"):
            if muted.get(track):
                continue
            for c in self.proj["tracks"].get(track) or []:
                if c.get("kind") in ("text", "image", "fx"):
                    continue
                if not c.get("path"):
                    continue
                if c.get("kind") == "video" and not c.get("has_audio"):
                    continue
                key = _ff_path(c.get("path") or "")
                if key not in index:
                    continue
                inp = index[key]
                t0, t1 = float(c["start"]), clip_end(c)
                if t1 <= start_from:
                    continue
                src_in = float(c.get("src_in") or 0)
                src_out = float(c.get("src_out") or src_in + 0.2)
                if t0 < start_from:
                    src_in += (start_from - t0) * (float(c.get("speed") or 1) or 1)
                    t0 = start_from
                delay_ms = int(max(0, (t0 - start_from) * 1000))
                lab = f"a{n}"
                n += 1
                chain = [f"[{inp}:a]atrim=start={src_in:.3f}:end={src_out:.3f},asetpts=PTS-STARTPTS"]
                at = _atempo_chain(float(c.get("speed") or 1))
                if at:
                    chain.append(at)
                is_voice = (track == "son" and not c.get("sfx"))
                if trim_silence and is_voice:
                    # retire les blancs > 0,65 s sous -38 dB sans manger les mots
                    chain.append("silenceremove=stop_periods=-1:stop_duration=0.65:stop_threshold=-38dB")
                if clean_audio and (is_voice or (track == "video" and not has_son_voice)):
                    # nettoyage doux + volume équilibré (EBU R128)
                    chain.append("highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11")
                vol = float(c.get("volume") if c.get("volume") is not None else 1)
                if abs(vol - 1) > 0.01:
                    chain.append(f"volume={vol:.3f}")
                chain.append("aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo")
                if delay_ms > 0:
                    chain.append(f"adelay={delay_ms}|{delay_ms}")
                parts.append(",".join(chain) + f"[{lab}]")
                if track == "son" and not c.get("sfx"):
                    voice.append(f"[{lab}]")
                    voice_ranges.append((t0 - start_from, t1 - start_from))
                elif track == "musique":
                    music.append(f"[{lab}]")
                else:
                    other.append(f"[{lab}]")

        def mix(labels: List[str], out: str) -> None:
            if len(labels) == 1:
                parts.append(f"{labels[0]}anull[{out}]")
            else:
                parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[{out}]")

        if not (voice or music or other):
            return "", None
        if self.proj.get("duck") and voice and music and voice_ranges:
            # la musique baisse toute seule (≈ -12 dB) pendant que la voix parle, avec une rampe douce
            mix(voice, "vo")
            mix(music, "mu")
            ramps = [f"min(1,max(0,(t-{a - 0.3:.3f})/0.3))*min(1,max(0,({b + 0.3:.3f}-t)/0.3))" for a, b in voice_ranges[:40]]
            env = ramps[0]
            for r in ramps[1:]:
                env = f"max({env},{r})"
            depth = _clamp(float(self.proj.get("duck_depth") or 0.75), 0.2, 0.95)
            parts.append(f"[mu]volume='1-{depth:.2f}*{env}':eval=frame[mud]")
            mix(["[vo]", "[mud]"] + other, "aout")
        else:
            mix(voice + music + other, "aout")
        return ";".join(parts), "aout"

    def build_cmd(
        self,
        dest: str,
        preset: str = "mp4",
        start_from: float = 0.0,
        until: Optional[float] = None,
        preview_raw: Optional[Tuple[int, int, float]] = None,
    ) -> Tuple[List[str], float]:
        ff = find_ffmpeg()
        if not ff:
            raise RuntimeError("ffmpeg est introuvable. Ouvre l'Archiveur une fois pour l'installer, ou installe ffmpeg.")
        w, h = canvas_size(self.proj, preset if preset in ("gif", "mp4_720", PRESET_APERCU) else "mp4")
        fps = int(self.proj.get("fps") or 30)
        if preview_raw:
            w, h, fps = int(preview_raw[0]), int(preview_raw[1]), float(preview_raw[2])
            w, h = _even(w), _even(h)
        total = project_duration(self.proj)
        if until is not None:
            total = min(total, float(until))
        dur = max(0.2, total - start_from)
        vfilt, vlab, in_args, index = self._video_chain(w, h, int(fps), start_from)
        afilt, alab = self._audio_chain(index, start_from)
        fc = vfilt
        if afilt and preset != "gif":
            fc = vfilt + ";" + afilt
        cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-progress", "pipe:1"]
        cmd += in_args
        cmd += ["-filter_complex", fc, "-map", f"[{vlab}]"]
        if alab and preset not in ("gif",) and not preview_raw:
            cmd += ["-map", f"[{alab}]"]
        elif preview_raw and alab:
            cmd += ["-map", f"[{alab}]"]
        if preview_raw:
            cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error"]
            cmd += in_args
            cmd += ["-filter_complex", vfilt, "-map", f"[{vlab}]", "-t", f"{dur:.3f}",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
            return cmd, dur
        cmd += ["-t", f"{dur:.3f}"]
        if preset == "mp3":
            cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-progress", "pipe:1"]
            cmd += in_args
            if not afilt:
                raise RuntimeError("Il n'y a pas de son à extraire dans ce projet.")
            cmd += ["-filter_complex", afilt, "-map", f"[{alab}]", "-t", f"{dur:.3f}",
                    "-vn", "-c:a", "libmp3lame", "-q:a", "2", dest]
            return cmd, dur
        if preset == "gif":
            pal = vlab + "p"
            fc2 = vfilt + f";[{vlab}]split[g0][g1];[g0]palettegen=stats_mode=single[{pal}];[g1][{pal}]paletteuse=dither=bayer"
            cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-progress", "pipe:1"]
            cmd += in_args
            cmd += ["-filter_complex", fc2, "-t", f"{min(dur, 12):.3f}", "-loop", "0", dest]
            return cmd, min(dur, 12)
        if preset == "webm":
            cmd += ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-pix_fmt", "yuv420p"]
            if alab:
                cmd += ["-c:a", "libopus", "-b:a", "96k"]
        elif preset == PRESET_APERCU:
            cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p"]
            if alab:
                cmd += ["-c:a", "aac", "-b:a", "96k"]
        else:
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
            if alab:
                cmd += ["-c:a", "aac", "-b:a", "192k"]
        cmd.append(dest)
        return cmd, dur

    def still_cmd(self, at: float, w: int, h: int) -> List[str]:
        ff = find_ffmpeg()
        if not ff:
            raise RuntimeError("ffmpeg introuvable")
        w, h = _even(max(160, w)), _even(max(90, h))
        vfilt, vlab, in_args, _ = self._video_chain(w, h, 15, start_from=max(0.0, at), animate=False)
        cmd = [ff, "-hide_banner", "-nostdin", "-loglevel", "error"]
        cmd += in_args
        cmd += ["-filter_complex", vfilt, "-map", f"[{vlab}]", "-frames:v", "1",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
        return cmd


def extract_audio(src: str, dest: str) -> None:
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("ffmpeg introuvable")
    cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", src, "-vn", "-c:a", "libmp3lame", "-q:a", "2", dest]
    r = subprocess.run(cmd, **_hidden_kwargs(), timeout=600)
    if r.returncode != 0:
        err = (r.stderr or b"").decode("utf-8", "replace")[-400:]
        raise RuntimeError(err or "extraction impossible")


def run_ffmpeg_progress(cmd: List[str], duration: float, on_progress: Optional[Callable[[float, str], None]] = None) -> None:
    kw = _hidden_kwargs()
    kw["stdout"] = subprocess.PIPE
    kw["stderr"] = subprocess.PIPE
    p = subprocess.Popen(cmd, **kw)
    err_box = []
    def _drain():
        try:
            if p.stderr:
                err_box.append(p.stderr.read() or b"")
        except Exception:
            pass
    threading.Thread(target=_drain, daemon=True).start()
    buf = b""
    last = 0.0
    try:
        while True:
            ch = p.stdout.read(256) if p.stdout else b""
            if not ch:
                break
            buf += ch
            for ln in buf.split(b"\n"):
                if ln.startswith(b"out_time_ms=") or ln.startswith(b"out_time_us="):
                    try:
                        val = int(ln.split(b"=", 1)[1])
                        # out_time_ms is microseconds on recent ffmpeg when key is out_time_ms historically mixed
                        sec = val / (1_000_000 if val > 100_000 else 1_000)
                        if "out_time_us=" in ln.decode("ascii", "ignore"):
                            sec = val / 1_000_000
                        elif val > 10_000_000:
                            sec = val / 1_000_000
                        else:
                            sec = val / 1_000
                        last = max(0.0, sec)
                    except Exception:
                        pass
                elif ln.startswith(b"out_time="):
                    try:
                        ts = ln.split(b"=", 1)[1].decode("ascii", "ignore").strip()
                        hh, mm, ss = ts.split(":")
                        last = int(hh) * 3600 + int(mm) * 60 + float(ss)
                    except Exception:
                        pass
            buf = buf[buf.rfind(b"\n") + 1:] if b"\n" in buf else buf
            if on_progress and duration:
                pct = min(0.99, last / max(duration, 0.01))
                msg = ENCOURAGE[min(len(ENCOURAGE) - 1, int(pct * (len(ENCOURAGE) - 1)))]
                on_progress(pct, msg)
        p.wait(timeout=30)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass
        raise
    if p.returncode != 0:
        err = (b"".join(err_box) or b"").decode("utf-8", "replace")[-800:]
        raise RuntimeError(err or f"ffmpeg a renvoyé le code {p.returncode}")
    if on_progress:
        on_progress(1.0, ENCOURAGE[-1])




# --------------------------------------------------------------------------- créateur : sons, appareils, liens
_FONT_CACHE: Dict[Tuple[str, int], Any] = {}


def pil_font(path: str, size: int):
    if not HAS_PIL:
        return None
    key = (path or "", int(size))
    f = _FONT_CACHE.get(key)
    if f is None:
        try:
            f = ImageFont.truetype(path, max(4, int(size))) if path else ImageFont.load_default()
        except Exception:
            f = ImageFont.load_default()
        if len(_FONT_CACHE) > 200:
            _FONT_CACHE.clear()
        _FONT_CACHE[key] = f
    return f


def measure_text(text: str, font_key: Optional[str], size: int) -> Tuple[int, int]:
    """Largeur / hauteur approximatives d'un texte (multi-lignes) en pixels."""
    if not HAS_PIL:
        lines = (text or " ").split("\n")
        return int(max(len(l) for l in lines) * size * 0.55), int(len(lines) * size * 1.2)
    f = pil_font(font_path(font_key), size)
    try:
        d = ImageDraw.Draw(Image.new("L", (4, 4)))
        bb = d.multiline_textbbox((0, 0), text or " ", font=f, spacing=max(0, int(size * 0.15)))
        return max(1, bb[2] - bb[0]), max(1, bb[3] - bb[1])
    except Exception:
        return int(len(text or " ") * size * 0.55), int(size * 1.2)


def fit_text_size(c: Dict[str, Any], w: int, h: int) -> int:
    """Taille du texte pour un cadre w×h ; réduite si le texte dépasse la largeur."""
    sc = min(w, h) / 1080.0
    size = max(6, int(round(int(c.get("font_size") or 52) * sc)))
    if c.get("tx") is None:
        return size
    tw, _th = measure_text(c.get("text") or "", c.get("font"), size)
    pad = 2 * max(2, int(round(18 * sc))) if c.get("box") else 0
    maxw = w * 0.96 - pad
    if tw > maxw > 10:
        size = max(6, int(size * maxw / tw))
    return size


def sounds_dir() -> str:
    d = os.path.join(_projects_dir(), "sons")
    os.makedirs(d, exist_ok=True)
    return d


def make_sound(key: str) -> str:
    """Fabrique un petit son (bip, whoosh, ding, pop) avec ffmpeg. Aucun téléchargement."""
    graph = next((g for k, _l, g in SOUNDS if k == key), None)
    if not graph:
        raise RuntimeError("son inconnu")
    dest = os.path.join(sounds_dir(), f"{key}.wav")
    if os.path.isfile(dest) and os.path.getsize(dest) > 1000:
        return dest
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("ffmpeg introuvable")
    cmd = [ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", graph,
           "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", dest]
    r = subprocess.run(cmd, **_hidden_kwargs(), timeout=30)
    if r.returncode != 0 or not os.path.isfile(dest):
        raise RuntimeError((r.stderr or b"").decode("utf-8", "replace")[-300:] or "son impossible")
    return dest


def parse_dshow_devices(txt: str) -> Tuple[List[str], List[str]]:
    """Lit la liste d'appareils de « ffmpeg -list_devices true -f dshow » (anciens et nouveaux formats)."""
    vids: List[str] = []
    auds: List[str] = []
    section = ""
    for ln in (txt or "").splitlines():
        low = ln.lower()
        if "alternative name" in low:
            continue
        if "directshow video devices" in low:
            section = "v"
            continue
        if "directshow audio devices" in low:
            section = "a"
            continue
        if '"' not in ln:
            continue
        name = ln.split('"')[1].strip()
        if not name or name.startswith("@device"):
            continue
        tail = low.rsplit('"', 1)[-1]
        is_v = "video" in tail
        is_a = "audio" in tail
        if not is_v and not is_a:
            is_v, is_a = section == "v", section == "a"
        if is_v and name not in vids:
            vids.append(name)
        if is_a and name not in auds:
            auds.append(name)
    return vids, auds


def list_devices() -> Tuple[List[str], List[str]]:
    ff = find_ffmpeg()
    if not ff or not IS_WIN:
        return [], []
    try:
        r = subprocess.run([ff, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                           **_hidden_kwargs(), timeout=20)
        return parse_dshow_devices((r.stderr or b"").decode("utf-8", "replace") + (r.stdout or b"").decode("utf-8", "replace"))
    except Exception:
        return [], []


def rec_command(ff: str, kind: str, device: str, dest: str) -> List[str]:
    """Commande d'enregistrement en direct : micro (WAV) ou caméra (MP4). Les sources « Essai » sont des mires ffmpeg."""
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error"]
    if kind == "mic":
        if device == REC_TEST_MIC:
            cmd += ["-re", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000"]
        else:
            cmd += ["-f", "dshow", "-audio_buffer_size", "50", "-i", f"audio={device}"]
        cmd += ["-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", dest]
    else:
        if device == REC_TEST_CAM:
            cmd += ["-re", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=30"]
        else:
            cmd += ["-f", "dshow", "-rtbufsize", "256M", "-i", f"video={device}"]
        cmd += ["-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p", dest]
    return cmd


# --------------------------------------------------------------------------- cartes de lien (2.1)
# identification honnête de l'outil (certains sites publics, ex. Wikipédia, refusent les faux navigateurs)
LINK_UA = "PadawanLaRegie/2.1 (outil local de montage video; python-urllib)"
LINK_BLOCKED_MSG = ("Ce site bloque l'aperçu automatique : tu peux remplir les champs "
                    "ou coller une capture d'écran ci-dessous.")
LINK_OFFLINE_MSG = ("Impossible de joindre ce site pour l'instant (pas d'internet, adresse fausse ou site trop lent) : "
                    "tu peux remplir les champs ou coller une capture d'écran ci-dessous.")
LINK_SITES = {
    "youtube": ("YouTube", "#ff0033"),
    "x": ("X", "#111111"),
    "odysee": ("Odysee", "#e8436f"),
    "facebook": ("Facebook", "#1877f2"),
    "wikipedia": ("Wikipédia", "#3b4a5a"),
    "instagram": ("Instagram", "#c13584"),
    "tiktok": ("TikTok", "#111111"),
    "vimeo": ("Vimeo", "#1ab7ea"),
    "article": ("Article", "#1e90c8"),
}


def cartes_dir() -> str:
    d = os.path.join(_projects_dir(), "cartes")
    os.makedirs(d, exist_ok=True)
    return d


def normalize_url(url: str) -> str:
    u = (url or "").strip().strip("<>\"'")
    if u and not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u


def looks_like_url(s: str) -> bool:
    s = (s or "").strip()
    if not s or " " in s or "\n" in s or len(s) > 2000:
        return False
    if re.match(r"^https?://", s, re.I):
        return "." in s
    return bool(re.match(r"^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", s, re.I))


def link_domain(url: str) -> str:
    try:
        import urllib.parse
        host = urllib.parse.urlparse(normalize_url(url)).netloc.lower()
    except Exception:
        host = ""
    host = host.split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def detect_link_site(url: str) -> str:
    d = link_domain(url)
    if d == "youtu.be" or d.endswith("youtube.com") or d.endswith("youtube-nocookie.com"):
        return "youtube"
    if d in ("x.com", "twitter.com") or d.endswith((".x.com", ".twitter.com")):
        return "x"
    if d.endswith("odysee.com") or d.endswith("lbry.tv"):
        return "odysee"
    if d.endswith("facebook.com") or d == "fb.watch" or d.endswith("fb.com"):
        return "facebook"
    if d.endswith("wikipedia.org"):
        return "wikipedia"
    if d.endswith("instagram.com"):
        return "instagram"
    if d.endswith("tiktok.com"):
        return "tiktok"
    if d.endswith("vimeo.com"):
        return "vimeo"
    return "article"


def youtube_video_id(url: str) -> str:
    u = normalize_url(url)
    m = (re.search(r"youtu\.be/([A-Za-z0-9_-]{6,})", u) or re.search(r"[?&]v=([A-Za-z0-9_-]{6,})", u)
         or re.search(r"/(?:shorts|embed|live|v)/([A-Za-z0-9_-]{6,})", u))
    return m.group(1) if m else ""


def parse_open_graph(txt: str, base_url: str = "") -> Dict[str, str]:
    """Lit les balises publiques Open Graph / Twitter Card d'une page HTML (hors-ligne)."""
    import urllib.parse
    out: Dict[str, str] = {}
    meta_re = re.compile(r"<meta\b([^>]*)>", re.I)
    attr_re = re.compile(r"""([a-zA-Z:_-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
    for m in meta_re.finditer(txt or ""):
        attrs: Dict[str, str] = {}
        for a in attr_re.finditer(m.group(1)):
            val = a.group(2) if a.group(2) is not None else (a.group(3) if a.group(3) is not None else (a.group(4) or ""))
            attrs[a.group(1).lower()] = val
        key = (attrs.get("property") or attrs.get("name") or "").strip().lower()
        if key and "content" in attrs and key not in out:
            out[key] = html.unescape(attrs["content"]).strip()
    title = out.get("og:title") or out.get("twitter:title") or ""
    if not title:
        t = re.search(r"<title[^>]*>(.*?)</title>", txt or "", re.I | re.S)
        if t:
            title = html.unescape(re.sub(r"\s+", " ", t.group(1))).strip()
    desc = out.get("og:description") or out.get("twitter:description") or out.get("description") or ""
    img = out.get("og:image:secure_url") or out.get("og:image") or out.get("og:image:url") or out.get("twitter:image") or out.get("twitter:image:src") or ""
    if img and base_url:
        img = urllib.parse.urljoin(base_url, img)
    clean = lambda s: re.sub(r"\s+", " ", s or "").strip()
    return {"title": clean(title), "description": clean(desc), "image": img.strip(),
            "site_name": clean(out.get("og:site_name") or ""), "author": clean(out.get("author") or out.get("article:author") or "")}


def _http_get(url: str, timeout: float = 8.0, max_bytes: int = 1_500_000) -> Tuple[bytes, str, str]:
    import urllib.request
    req = urllib.request.Request(url, headers={
        "User-Agent": LINK_UA, "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,image/*;q=0.8,*/*;q=0.7"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(max_bytes)
        ctype = (r.headers.get("Content-Type") or "").lower()
        final = r.geturl() or url
        cs = None
        try:
            cs = r.headers.get_content_charset()
        except Exception:
            cs = None
    return data, ctype + (f"; charset={cs}" if cs else ""), final


def _decode_html(data: bytes, ctype: str) -> str:
    cs = ""
    m = re.search(r"charset=([\w-]+)", ctype or "")
    if m:
        cs = m.group(1)
    if not cs:
        m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", data[:4000], re.I)
        if m:
            cs = m.group(1).decode("ascii", "ignore")
    try:
        return data.decode(cs or "utf-8", "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


def _svg_to_png(data: bytes) -> bytes:
    """Logo SVG (ex. Wikipédia) → PNG via ffmpeg, si possible."""
    ff = find_ffmpeg()
    if not ff:
        return b""
    src = os.path.join(tempfile.gettempdir(), f"regie_svg_{os.getpid()}_{new_id()[:4]}.svg")
    dst = src[:-4] + ".png"
    try:
        with open(src, "wb") as f:
            f.write(data)
        subprocess.run([ff, "-y", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", src, "-vf", "scale=800:-1", dst],
                       **_hidden_kwargs(), timeout=15)
        if os.path.isfile(dst):
            with open(dst, "rb") as f:
                return f.read()
    except Exception:
        pass
    finally:
        for p in (src, dst):
            try:
                os.remove(p)
            except Exception:
                pass
    return b""


def _save_preview_image(data: bytes, stem: str) -> str:
    if not HAS_PIL or not data:
        return ""
    import io
    try:
        if data[:200].lstrip().lower().startswith(b"<svg") or b"<svg" in data[:300].lower():
            data = _svg_to_png(data)
            if not data:
                return ""
        im = Image.open(io.BytesIO(data))
        im.load()
        if getattr(im, "is_animated", False):
            im.seek(0)
        im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
        if im.width < 40 or im.height < 40:
            return ""
        im.thumbnail((1600, 1600))
        path = os.path.join(cartes_dir(), f"apercu_{stem}_{time.strftime('%Y%m%d_%H%M%S')}_{new_id()[:4]}.png")
        im.save(path, "PNG")
        return path
    except Exception:
        return ""


def _download_image(url: str, stem: str, timeout: float = 8.0) -> str:
    if not url or not re.match(r"^https?://", url, re.I):
        return ""
    try:
        data, ctype, _f = _http_get(url, timeout=timeout, max_bytes=12_000_000)
        if "html" in ctype:
            return ""
        return _save_preview_image(data, stem)
    except Exception:
        return ""


def _oembed(endpoint: str, url: str, timeout: float) -> Dict[str, Any]:
    import urllib.parse
    data, _ct, _f = _http_get(endpoint + "?format=json&url=" + urllib.parse.quote(url, safe=""), timeout=timeout, max_bytes=400_000)
    return json.loads(data.decode("utf-8", "replace"))


def _wikipedia_summary(u: str, timeout: float) -> Dict[str, str]:
    """Résumé public d'un article Wikipédia (API REST publique, lecture seule)."""
    import urllib.parse
    pu = urllib.parse.urlparse(u)
    parts = [p for p in pu.path.split("/") if p]
    if len(parts) < 2 or parts[0] != "wiki":
        return {}
    lang = pu.netloc.split(".")[0]
    api = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(urllib.parse.unquote(parts[1]), safe="")
    data, _ct, _f = _http_get(api, timeout=timeout, max_bytes=400_000)
    j = json.loads(data.decode("utf-8", "replace"))
    img = ((j.get("originalimage") or {}).get("source") if int((j.get("originalimage") or {}).get("width") or 0) <= 2400 else "") \
        or (j.get("thumbnail") or {}).get("source") or ""
    return {"title": str(j.get("title") or ""), "excerpt": str(j.get("extract") or ""), "image": img}


def fetch_link_preview(url: str, timeout: float = 8.0) -> Dict[str, Any]:
    """Récupère un aperçu PUBLIC d'un lien (oEmbed public ou balises Open Graph).

    Ne contourne aucune connexion, aucun paywall ni DRM : si le site bloque, on le dit simplement.
    Retourne {ok, url, site, badge, title, excerpt, author, image, domain, message}."""
    import urllib.error
    u = normalize_url(url)
    site = detect_link_site(u)
    label = LINK_SITES.get(site, LINK_SITES["article"])[0]
    dom = link_domain(u)
    res: Dict[str, Any] = {"ok": False, "url": u, "site": site, "badge": label, "title": "", "excerpt": "",
                           "author": dom, "image": "", "domain": dom, "message": ""}
    if not dom or "." not in dom:
        res["message"] = "Cette adresse ne ressemble pas à un lien web. Vérifie-la, ou remplis les champs à la main."
        return res
    blocked = False
    try:
        if site == "youtube":
            try:
                j = _oembed("https://www.youtube.com/oembed", u, timeout)
                res["title"] = str(j.get("title") or "")
                res["author"] = str(j.get("author_name") or "") or dom
                res["excerpt"] = ("Vidéo YouTube de " + res["author"]) if j.get("author_name") else ""
                img = str(j.get("thumbnail_url") or "")
            except Exception:
                img = ""
            vid = youtube_video_id(u)
            cands = ([f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg", f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"] if vid else [])
            if img:
                cands.append(img)
            for cu in cands:
                p = _download_image(cu, "youtube", timeout)
                if p:
                    res["image"] = p
                    break
            res["ok"] = bool(res["title"] or res["image"])
            if not res["ok"]:
                blocked = True
        elif site == "wikipedia":
            try:
                w = _wikipedia_summary(u, timeout)
            except Exception:
                w = {}
            if w.get("title"):
                res["title"] = w["title"]
                res["excerpt"] = w.get("excerpt") or ""
                if w.get("image"):
                    res["image"] = _download_image(w["image"], "wikipedia", timeout)
                res["ok"] = True
        elif site == "x":
            try:
                j = _oembed("https://publish.twitter.com/oembed", u, timeout)
                frag = str(j.get("html") or "")
                pm = re.search(r"<p[^>]*>(.*?)</p>", frag, re.I | re.S)
                txt = pm.group(1) if pm else frag
                txt = re.sub(r"<br\s*/?>", " ", txt, flags=re.I)
                txt = html.unescape(re.sub(r"<[^>]+>", "", txt))
                res["excerpt"] = re.sub(r"\s+", " ", txt).strip()
                au = str(j.get("author_name") or "")
                handle = re.sub(r"^https?://(www\.)?(x|twitter)\.com/", "@", str(j.get("author_url") or ""), flags=re.I).strip("/")
                res["author"] = (au + (" (" + handle + ")" if handle.startswith("@") else "")).strip() or dom
                res["title"] = ("Publication de " + au) if au else "Publication sur X"
                res["ok"] = bool(res["excerpt"] or au)
            except Exception:
                res["ok"] = False
        if site not in ("youtube",) and not res["ok"]:
            data, ctype, final = _http_get(u, timeout=timeout, max_bytes=3_000_000)
            if "html" in ctype or not ctype or data[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
                og = parse_open_graph(_decode_html(data, ctype), final)
                res["title"] = res["title"] or og["title"]
                res["excerpt"] = res["excerpt"] or og["description"]
                if og["site_name"] and site == "article":
                    res["badge"] = og["site_name"][:24]
                if res["author"] in ("", dom):
                    res["author"] = og["author"] or dom
                if og["image"]:
                    res["image"] = _download_image(og["image"], site, timeout)
                res["ok"] = bool(res["title"] or res["excerpt"] or res["image"])
                if site == "x" and (res["title"] or "").strip().lower() in ("x", "twitter", ""):
                    # page générique de X (le post n'est pas lisible sans connexion)
                    res["ok"] = False
                    res["title"] = res["excerpt"] = ""
                    blocked = True
                if not res["ok"]:
                    blocked = True
            elif ctype.startswith("image/"):
                res["image"] = _save_preview_image(data, site)
                res["title"] = os.path.basename(link_domain(u))
                res["ok"] = bool(res["image"])
    except urllib.error.HTTPError as e:
        blocked = True
        if e.code in (401, 402, 403, 429, 451) or e.code >= 500:
            blocked = True
    except Exception:
        res["message"] = LINK_OFFLINE_MSG
    if not res["ok"] and not res["message"]:
        res["message"] = LINK_BLOCKED_MSG if blocked or site == "facebook" else LINK_OFFLINE_MSG
    if res["ok"]:
        res["message"] = "Aperçu récupéré ! Tu peux modifier chaque champ avant d'ajouter la carte."
        if not res["image"]:
            res["message"] = "Aperçu récupéré (sans image) : tu peux coller une capture d'écran ou choisir une image."
    if len(res["excerpt"]) > 280:
        res["excerpt"] = res["excerpt"][:279].rstrip() + "…"
    if len(res["title"]) > 160:
        res["title"] = res["title"][:159].rstrip() + "…"
    return res


def _fit_cover(im, w: int, h: int):
    sw, sh = im.size
    sc = max(w / max(1, sw), h / max(1, sh))
    nw, nh = max(w, int(round(sw * sc))), max(h, int(round(sh * sc)))
    im = im.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    return im.crop((left, top, left + w, top + h))


def _ellipsize(draw, text: str, font, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    t = text
    while t and draw.textlength(t.rstrip() + "…", font=font) > max_w:
        t = t[:-1]
    return t.rstrip() + "…"


def render_link_card(badge: str, title: str, excerpt: str, author: str, domain: str, image_path: str = "",
                     theme: str = "sombre", site: str = "article", width: int = 1280):
    """Carte de lien moderne (Pillow) : fond transparent autour, coins arrondis, ombre douce. Retourne une image RGBA."""
    if not HAS_PIL:
        raise RuntimeError("Pillow est nécessaire pour fabriquer une carte de lien.")
    from PIL import ImageFilter
    S = 2  # suréchantillonnage : bords et texte bien nets
    W = int(width) * S
    dark = (theme or "sombre") != "clair"
    bg = (17, 27, 46, 255) if dark else (250, 251, 253, 255)
    fg = (240, 246, 255, 255) if dark else (18, 28, 45, 255)
    sub = (176, 196, 220, 255) if dark else (70, 86, 110, 255)
    line = (60, 90, 130, 255) if dark else (214, 222, 232, 255)
    badge_col = LINK_SITES.get(site or "article", LINK_SITES["article"])[1]
    br, bgr, bb_ = int(badge_col[1:3], 16), int(badge_col[3:5], 16), int(badge_col[5:7], 16)
    if dark and (br + bgr + bb_) < 90:
        badge_col_rgba = (235, 240, 248, 255)
        badge_fg = (15, 20, 30, 255)
    else:
        badge_col_rgba = (br, bgr, bb_, 255)
        lum = 0.299 * br + 0.587 * bgr + 0.114 * bb_
        badge_fg = (10, 16, 26, 255) if lum > 170 else (255, 255, 255, 255)

    m = 34 * S  # marge pour l'ombre
    pad = 44 * S
    has_img = bool(image_path) and os.path.isfile(image_path)
    img_w = int(W * 0.40) if has_img else 0
    tx0 = m + (img_w if has_img else 0) + pad
    tx1 = W - m - pad
    text_w = tx1 - tx0

    f_badge = pil_font(font_path("segoe_b"), 30 * S)
    f_title = pil_font(font_path("segoe_b"), 58 * S)
    f_exc = pil_font(font_path("segoe"), 38 * S)
    f_foot = pil_font(font_path("segoe"), 30 * S)
    f_foot_b = pil_font(font_path("segoe_b"), 30 * S)

    tmp = Image.new("RGBA", (10, 10))
    d0 = ImageDraw.Draw(tmp)
    title = re.sub(r"\s+", " ", (title or "").strip()) or "Titre du lien"
    excerpt = (excerpt or "").strip()
    t_lines = _wrap_pil_lines(d0, title, f_title, text_w)
    if len(t_lines) > 3:
        t_lines = t_lines[:3]
        t_lines[-1] = _ellipsize(d0, t_lines[-1] + " …", f_title, text_w)
    e_lines = [l for l in _wrap_pil_lines(d0, excerpt, f_exc, text_w) if l.strip()] if excerpt else []
    max_e = 4 if len(t_lines) <= 2 else 3
    if len(e_lines) > max_e:
        e_lines = e_lines[:max_e]
        e_lines[-1] = _ellipsize(d0, e_lines[-1] + " …", f_exc, text_w)

    badge_txt = (badge or "Lien").strip().upper()[:26]
    bh = 50 * S
    lh_t, lh_e = 70 * S, 50 * S
    content_h = bh + 26 * S + len(t_lines) * lh_t + (18 * S + len(e_lines) * lh_e if e_lines else 0) + 30 * S + 44 * S
    card_h = max(content_h + 2 * pad, (int(img_w * 0.62) if has_img else 0))
    H = card_h + 2 * m
    card_w = W - 2 * m

    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    radius = 34 * S
    # ombre douce
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((m, m + 10 * S, m + card_w, m + card_h + 10 * S), radius=radius, fill=(0, 0, 0, 150 if dark else 110))
    sh = sh.filter(ImageFilter.GaussianBlur(16 * S))
    out.alpha_composite(sh)
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((m, m, m + card_w, m + card_h), radius=radius, fill=255)
    body = Image.new("RGBA", (W, H), bg)
    card.paste(body, (0, 0), mask)

    if has_img:
        try:
            im = Image.open(image_path)
            im.load()
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                flat = Image.new("RGBA", im.size, (255, 255, 255, 255))
                flat.alpha_composite(im)
                im = flat.convert("RGB")
            else:
                im = im.convert("RGB")
            thumb = _fit_cover(im, img_w, card_h).convert("RGBA")
            card.paste(thumb, (m, m))
            # petit dégradé de liaison entre la miniature et le texte
            grad = Image.new("RGBA", (26 * S, card_h), (0, 0, 0, 0))
            gd = ImageDraw.Draw(grad)
            for i in range(26 * S):
                a = int(120 * (1 - i / (26 * S)))
                gd.line((i, 0, i, card_h), fill=(0, 0, 0, a))
            card.alpha_composite(grad, (m + img_w - 26 * S, m))
        except Exception:
            has_img = False
    card.putalpha(Image.composite(card.getchannel("A"), Image.new("L", (W, H), 0), mask))
    out.alpha_composite(card)
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((m, m, m + card_w - 1, m + card_h - 1), radius=radius, outline=line, width=2 * S)

    # contenu centré verticalement
    y = m + (card_h - content_h) // 2
    bw = int(d.textlength(badge_txt, font=f_badge)) + 40 * S
    d.rounded_rectangle((tx0, y, tx0 + bw, y + bh), radius=bh // 2, fill=badge_col_rgba)
    bb = d.textbbox((0, 0), badge_txt, font=f_badge)
    d.text((tx0 + 20 * S, y + (bh - (bb[3] - bb[1])) // 2 - bb[1]), badge_txt, font=f_badge, fill=badge_fg)
    y += bh + 26 * S
    for ln in t_lines:
        d.text((tx0, y), ln, font=f_title, fill=fg)
        y += lh_t
    if e_lines:
        y += 18 * S
        for ln in e_lines:
            d.text((tx0, y), ln, font=f_exc, fill=sub)
            y += lh_e
    y += 30 * S
    d.line((tx0, y, tx1, y), fill=line, width=2 * S)
    y += 12 * S
    foot_l = (author or "").strip()
    foot_r = (domain or "").strip()
    if foot_r:
        rw = d.textlength(foot_r, font=f_foot_b)
        d.text((tx1 - rw, y), foot_r, font=f_foot_b, fill=sub)
    else:
        rw = 0
    if foot_l and foot_l.lower() != foot_r.lower():
        d.text((tx0, y), _ellipsize(d, foot_l, f_foot, text_w - rw - 30 * S), font=f_foot, fill=sub)
    return out.resize((W // S, H // S), Image.LANCZOS)


def clipboard_image_or_url(widget=None) -> Tuple[Optional[Any], str]:
    """Lit le presse-papiers : (image PIL ou None, url ou '')."""
    img = None
    try:
        from PIL import ImageGrab  # type: ignore
        got = ImageGrab.grabclipboard()
        if isinstance(got, list):
            for p in got:
                if os.path.isfile(p) and os.path.splitext(p)[1].lower() in IMAGE_EXTS:
                    try:
                        img = Image.open(p)
                        img.load()
                        break
                    except Exception:
                        img = None
        elif got is not None and hasattr(got, "save"):
            img = got
    except Exception:
        img = None
    url = ""
    if widget is not None:
        try:
            txt = (widget.clipboard_get() or "").strip()
            if looks_like_url(txt):
                url = txt
        except Exception:
            url = ""
    return img, url


def save_clipboard_image(img, prefix: str = "capture") -> str:
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    path = os.path.join(cartes_dir(), f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}_{new_id()[:4]}.png")
    img.save(path, "PNG")
    return path


def fetch_link_title(url: str, timeout: float = 6.0) -> Tuple[str, str]:
    """Titre d'une page (balise <title> ou og:title). Ne télécharge aucun média. Repli : le nom du site."""
    import urllib.parse
    import urllib.request
    u = (url or "").strip()
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    host = urllib.parse.urlparse(u).netloc or u
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Padawan La Regie)", "Accept-Language": "fr,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and ctype:
                return u, host
            data = r.read(400_000)
            cs = r.headers.get_content_charset() or "utf-8"
        txt = data.decode(cs, "replace")
        m = (re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', txt, re.I)
             or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title', txt, re.I)
             or re.search(r"<title[^>]*>(.*?)</title>", txt, re.I | re.S))
        if m:
            t = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
            if t:
                return u, t[:140]
    except Exception:
        pass
    return u, host


def short_url(u: str, n: int = 60) -> str:
    s2 = re.sub(r"^https?://(www\.)?", "", (u or "").strip(), flags=re.I).rstrip("/")
    return s2 if len(s2) <= n else s2[: n - 1] + "…"


def source_text(title: str, url: str = "") -> str:
    try:
        import urllib.parse
        url = urllib.parse.unquote(url or "")
    except Exception:
        pass
    t = (title or "").strip() or "Source"
    if not t.lower().startswith("source"):
        t = "Source : " + t
    if len(t) > 70:
        t = t[:69] + "…"
    return t + ("\n" + short_url(url) if url else "")


def grimoire_db_path() -> str:
    try:
        from archiveur_parties.a02_pont_grimoire import gr_db_path  # type: ignore
        return gr_db_path()
    except Exception:
        return os.path.join(r"C:\web\FTP_HOME", "GRIMOIRE", "grimoire.db")


def grimoire_data_dir() -> str:
    try:
        from archiveur_parties.a02_pont_grimoire import gr_data_dir  # type: ignore
        return gr_data_dir()
    except Exception:
        return os.path.dirname(grimoire_db_path())


def grimoire_search(q: str = "", limit: int = 80) -> List[Dict[str, Any]]:
    """Lecture SEULE du Grimoire (fiches, médias, notes) pour « Mes sources »."""
    import sqlite3
    db = grimoire_db_path()
    if not os.path.isfile(db):
        return []
    uri = "file:" + db.replace("\\", "/") + "?mode=ro"
    out: List[Dict[str, Any]] = []
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        con.row_factory = sqlite3.Row
        like = f"%{(q or '').strip()}%"
        rows = con.execute(
            "SELECT i.id, i.type, i.title, i.url, i.file, substr(COALESCE(i.body_text,''),1,400) AS body, s.name AS subject "
            "FROM items i LEFT JOIN subjects s ON s.id = i.subject_id "
            "WHERE (i.deleted IS NULL OR i.deleted = 0) AND (i.title LIKE ? OR COALESCE(i.body_text,'') LIKE ? OR COALESCE(i.url,'') LIKE ?) "
            "ORDER BY COALESCE(i.updated, i.created) DESC LIMIT ?",
            (like, like, like, int(limit)),
        ).fetchall()
        base = grimoire_data_dir()
        for r in rows:
            d = dict(r)
            f = d.get("file") or ""
            d["abs"] = os.path.join(base, f.replace("/", os.sep)) if f else ""
            d["kind"] = "grimoire"
            out.append(d)
    finally:
        con.close()
    return out


# --------------------------------------------------------------------------- UI helpers
class Tip:
    def __init__(self, widget, text: str):
        self.widget, self.text = widget, text or ""
        if not self.text or widget is None:
            return
        self.tip = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _show(self, e=None):
        if self.tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 16
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self.tip = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            try:
                tw.attributes("-topmost", True)
            except Exception:
                pass
            tk.Label(
                tw, text=self.text, justify="left", wraplength=340,
                bg="#102038", fg=C_FG, font=FONT_SM, relief="solid", bd=1, padx=8, pady=6,
            ).pack()
            tw.update_idletasks()
            # toujours entièrement à l'écran (bord droit, bas)
            tw_w, tw_h = tw.winfo_reqwidth(), tw.winfo_reqheight()
            sw, sh = self.widget.winfo_screenwidth(), self.widget.winfo_screenheight()
            x = max(0, min(x, sw - tw_w - 4))
            if y + tw_h > sh - 4:
                y = max(0, self.widget.winfo_rooty() - tw_h - 6)
            tw.wm_geometry(f"+{x}+{y}")
        except Exception:
            self.tip = None

    def _hide(self, e=None):
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None


class ScrollFrame(tk.Frame if tk is not None else object):  # type: ignore[misc]
    """Panneau qui défile (molette) : rien n'est coupé, même à 1024 × 600."""

    def __init__(self, master, bg=C_PANEL):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))

    def scroll(self, units: int) -> None:
        try:
            top, bot = self.canvas.yview()
            if top <= 0 and bot >= 1:
                return
            self.canvas.yview_scroll(units, "units")
        except Exception:
            pass

    def top(self) -> None:
        try:
            self.canvas.yview_moveto(0)
        except Exception:
            pass


class StageView(tk.Canvas if tk is not None else object):  # type: ignore[misc]
    """Zone d'aperçu : image du film + poignées des calques (déplacer, redimensionner, placer un texte).

    Compatible avec le moteur du lecteur (configure(image=…, text=…))."""

    def __init__(self, master, app: "RegieApp"):
        super().__init__(master, bg="#000", highlightthickness=0, bd=0, cursor="arrow")
        self.app = app
        self._img = None
        self.rect = (0, 0, 1, 1)  # x0, y0, largeur, hauteur de l'image affichée
        self.bind("<Configure>", lambda e: self._relayout())

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        img = kw.pop("image", None)
        txt = kw.pop("text", None)
        if img is not None:
            self.set_image(img)
        if txt is not None and txt != "":
            self.set_message(txt)
        if cnf or kw:
            return super().configure(cnf, **kw)
        return None

    config = configure  # type: ignore[assignment]

    def set_message(self, txt: str) -> None:
        self.delete("msg")
        if txt:
            self.create_text(max(10, self.winfo_width() // 2), max(10, self.winfo_height() // 2), text=txt,
                             fill=C_HI, font=FONT_UI, justify="center", tags="msg")

    def set_image(self, img) -> None:
        self._img = img
        self.delete("msg")
        self._relayout()

    def _relayout(self) -> None:
        self.delete("img")
        if self._img is None:
            m = self.find_withtag("msg")
            if m:
                self.coords(m[0], self.winfo_width() // 2, self.winfo_height() // 2)
            return
        cw, ch = max(2, self.winfo_width()), max(2, self.winfo_height())
        iw, ih = self._img.width(), self._img.height()
        x0, y0 = (cw - iw) // 2, (ch - ih) // 2
        self.rect = (x0, y0, iw, ih)
        self.create_image(x0, y0, image=self._img, anchor="nw", tags="img")
        self.tag_lower("img")
        try:
            self.app.draw_handles()
        except Exception:
            pass


# Ordre et couleurs des pistes de la timeline
TRACK_DEFS = (
    ("texte", "Texte", C_TXT),
    ("dessus", "Par-dessus", C_DES),
    ("video", "Vidéo", C_VID),
    ("son", "Son", C_SON),
    ("musique", "Musique", C_MUS),
    ("effets", "Effets", C_FX),
)


def big_btn(parent, text, cmd, tip="", gold=False, accent=False, side=None, fill=None, pady=3, padx=4, **pack):
    bg, fg, act = C_BTN, C_BTN_FG, C_ACCENT
    if gold:
        bg, fg, act = C_GOLD, C_GOLD_FG, C_GOLD_ACT
    elif accent:
        bg, fg, act = C_ACCENT, C_ACCENT_FG, C_ACCENT_ACT
    b = tk.Button(
        parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=act,
        activeforeground=fg, font=FONT_UI, relief="raised", bd=1, padx=10, pady=5,
        cursor="hand2", takefocus=0, highlightthickness=0,
    )
    if side or fill or pack:
        kw = dict(pack)
        if side:
            kw["side"] = side
        if fill:
            kw["fill"] = fill
        if "padx" not in kw:
            kw["padx"] = padx
        if "pady" not in kw:
            kw["pady"] = pady
        b.pack(**kw)
    if tip:
        Tip(b, tip)
    return b


class UndoStack:
    def __init__(self, limit: int = 60):
        self.limit = limit
        self._u: List[str] = []
        self._r: List[str] = []

    def push(self, proj: Dict[str, Any]) -> None:
        self._u.append(json.dumps(proj, ensure_ascii=False))
        if len(self._u) > self.limit:
            self._u.pop(0)
        self._r.clear()

    def undo(self, current: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self._u:
            return None
        self._r.append(json.dumps(current, ensure_ascii=False))
        return json.loads(self._u.pop())

    def redo(self, current: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self._r:
            return None
        self._u.append(json.dumps(current, ensure_ascii=False))
        return json.loads(self._r.pop())


# --------------------------------------------------------------------------- Timeline
class Timeline(tk.Canvas if tk is not None else object):  # type: ignore[misc]
    TRACKS = TRACK_DEFS
    ROW = 42
    HEAD = 100
    PAD_Y = 6
    EDGE = 7

    def __init__(self, master, app: "RegieApp"):
        super().__init__(master, bg="#050814", highlightthickness=0, height=200, cursor="arrow")
        self.app = app
        self.px = 80.0  # pixels / second
        self.scroll_x = 0.0
        self.row = self.ROW
        self._drag = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._down)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._up)
        self.bind("<Double-Button-1>", self._dbl)
        self.bind("<Motion>", self._hover)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Button-4>", lambda e: self._wheel_dir(1))
        self.bind("<Button-5>", lambda e: self._wheel_dir(-1))
        self.bind("<Control-MouseWheel>", self._zoom_wheel)

    def time_at(self, x: int) -> float:
        return max(0.0, (x - self.HEAD + self.scroll_x) / max(10.0, self.px))

    def x_at(self, t: float) -> float:
        return self.HEAD + t * self.px - self.scroll_x

    def redraw(self) -> None:
        self.delete("all")
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 120)
        # hauteur des pistes adaptée à la place disponible (1024 × 600 → plein écran)
        self.row = max(18, min(self.ROW, (h - 24) // len(self.TRACKS)))
        proj = self.app.proj
        dur = max(project_duration(proj), 8.0)
        self.create_rectangle(0, 0, w, 22, fill="#0a1220", outline="")
        step = 1
        if self.px < 30:
            step = 5
        if self.px < 12:
            step = 10
        t = 0
        while t <= dur + 1:
            x = self.x_at(t)
            if self.HEAD <= x <= w:
                self.create_line(x, 22, x, h, fill="#122036")
                self.create_text(x + 3, 11, text=fmt_ts(t), fill=C_DIM, font=FONT_SM, anchor="w")
            t += step
        y = 22
        small = self.row < 26
        for key, label, col in self.TRACKS:
            y1, y2 = y, y + self.row
            self.create_rectangle(0, y1, w, y2, fill="#0a1424", outline="#122036")
            self.create_rectangle(0, y1, self.HEAD, y2, fill="#102038", outline=C_LINE)
            self.create_text(6, (y1 + y2) / 2, text=label, fill=C_FG, font=FONT_SM, anchor="w")
            muted = (proj.get("muted") or {}).get(key)
            locked = (proj.get("locked") or {}).get(key)
            self.create_text(self.HEAD - 4, (y1 + y2) / 2, text=("🔇" if muted else "🔊") + (" 🔒" if locked else ""),
                             fill=C_DIM, font=FONT_SM, anchor="e", tags=("tog", f"mute-{key}"))
            inset = 2 if small else 5
            # plans qui se chevauchent sur la même piste : sous-lignes
            clips_sorted = sorted(proj["tracks"].get(key) or [], key=lambda q: float(q["start"]))
            lane_end: List[float] = []
            lane_of: Dict[str, int] = {}
            for q in clips_sorted:
                st = float(q["start"])
                for li, le in enumerate(lane_end):
                    if st >= le - 1e-3:
                        lane_end[li] = clip_end(q)
                        lane_of[q["id"]] = li
                        break
                else:
                    lane_end.append(clip_end(q))
                    lane_of[q["id"]] = len(lane_end) - 1
            nl = max(1, min(3, len(lane_end)))
            lh = (y2 - y1) / nl
            for c in proj["tracks"].get(key) or []:
                x1, x2 = self.x_at(float(c["start"])), self.x_at(clip_end(c))
                if x2 < self.HEAD or x1 > w:
                    continue
                x1, x2 = max(x1, self.HEAD), min(x2, w)
                li = min(nl - 1, lane_of.get(c["id"], 0))
                y1c, y2c = y1 + li * lh, y1 + (li + 1) * lh
                ins = inset if nl == 1 else 1
                sel = c.get("id") == self.app.selected_id
                fill = col if not sel else C_HI
                self.create_rectangle(x1 + 1, y1c + ins, x2 - 1, y2c - ins, fill=fill, outline="#fff" if sel else "#000",
                                      width=2 if sel else 1, tags=("clip", c["id"]))
                # poignée de durée (bord droit)
                self.create_rectangle(x2 - 5, y1c + ins + 1, x2 - 2, y2c - ins - 1, fill="#ffffff" if sel else "#9fb6cc",
                                      outline="", tags=("clip", c["id"]))
                name = c.get("text") or os.path.basename(c.get("path") or "clip")
                name = name.replace("\n", " · ")
                if x2 - x1 > 40 and (y2c - y1c) >= 11:
                    self.create_text(x1 + 6, (y1c + y2c) / 2, text=name[:40], fill="#fff" if not sel else "#031018",
                                     font=FONT_SM if (y2c - y1c) >= 16 else ("Segoe UI", 7), anchor="w", tags=("clip", c["id"]))
            y = y2
        if getattr(self.app, "_live", None):
            t0 = float(self.app._live.get("t0") or 0)
            xa, xb = self.x_at(t0), self.x_at(self.app.playhead)
            self.create_rectangle(max(self.HEAD, xa), 22, max(self.HEAD, xb), h, fill="", outline=C_REC, width=2, dash=(4, 2))
        px = self.x_at(self.app.playhead)
        if px >= self.HEAD - 1:
            self.create_line(px, 0, px, h, fill=C_PLAYHEAD, width=2, tags="playhead")
            self.create_polygon(px - 6, 2, px + 6, 2, px, 14, fill=C_PLAYHEAD, outline="", tags="playhead")

    def _track_at(self, y: int) -> Optional[str]:
        y0 = 22
        for key, _, _ in self.TRACKS:
            if y0 <= y < y0 + self.row:
                return key
            y0 += self.row
        return None

    def _clip_id_at(self, x, y) -> Optional[str]:
        for it in reversed(self.find_overlapping(x, y, x, y)):
            tags = self.gettags(it)
            if "clip" in tags:
                for t in tags:
                    if t not in ("clip", "current"):
                        return t
        return None

    def _near_edge(self, cid: Optional[str], x: int) -> bool:
        c = self.app.clip_by_id(cid)
        return bool(c) and abs(self.x_at(clip_end(c)) - x) <= self.EDGE

    def _hover(self, e):
        cid = self._clip_id_at(e.x, e.y) if e.x > self.HEAD else None
        cur = "sb_h_double_arrow" if cid and self._near_edge(cid, e.x) else ("fleur" if cid else "arrow")
        try:
            if str(self.cget("cursor")) != cur:
                self.configure(cursor=cur)
        except Exception:
            pass

    def _down(self, e):
        self.focus_set()
        if e.x < self.HEAD:
            tr = self._track_at(e.y)
            if tr and e.x > self.HEAD - 36:
                self.app.toggle_mute(tr)
            return
        cid = self._clip_id_at(e.x, e.y)
        t = self.time_at(e.x)
        if cid:
            self.app.select_clip(cid)
            c = self.app.clip_by_id(cid)
            if c and not c.get("locked") and not (self.app.proj.get("locked") or {}).get(self.app.track_of(cid) or ""):
                if self._near_edge(cid, e.x):
                    self._drag = ("edge", cid, 0.0, e.x, False)
                else:
                    self._drag = ("clip", cid, t - float(c["start"]), e.x, False)
            else:
                self._drag = None
        else:
            self.app.seek(t)
            self._drag = ("head", None, 0, e.x, False)
        self.redraw()

    def _move(self, e):
        if not self._drag:
            return
        kind, cid, off, x0, pushed = self._drag
        if kind == "head":
            self.app.seek(self.time_at(e.x), still=True)
        elif kind in ("clip", "edge") and cid:
            if not pushed and abs(e.x - x0) > 2:
                self.app.push_undo()
                self._drag = (kind, cid, off, x0, True)
            if not self._drag[4]:
                return
            if kind == "clip":
                st = max(0.0, self.time_at(e.x) - off)
                self.app.move_clip(cid, st, push_undo=False)
            else:
                self.app.resize_clip(cid, self.time_at(e.x))
        self.redraw()

    def _up(self, e):
        if self._drag and self._drag[0] in ("clip", "edge") and self._drag[4]:
            self.app.dirty = True
            self.app._refresh_times()
            self.app.refresh_inspector()
            self.app.show_still()
        self._drag = None

    def _dbl(self, e):
        cid = self._clip_id_at(e.x, e.y)
        if cid:
            self.app.select_clip(cid)
            self.app.focus_inspector()

    def _wheel(self, e):
        delta = 1 if e.delta > 0 else -1
        if e.state & 0x4:  # Control
            self._zoom(delta)
        else:
            self.scroll_x = max(0, self.scroll_x - delta * 40)
            self.redraw()

    def _wheel_dir(self, d):
        self.scroll_x = max(0, self.scroll_x - d * 40)
        self.redraw()

    def _zoom_wheel(self, e):
        self._zoom(1 if e.delta > 0 else -1)

    def _zoom(self, d: int):
        old = self.px
        self.px = min(400, max(8, self.px * (1.15 if d > 0 else 1 / 1.15)))
        ph = self.app.playhead
        self.scroll_x = max(0, ph * self.px - (ph * old - self.scroll_x))
        self.redraw()
        self.app.zoom_label()


class RegieApp(tk.Tk if tk is not None else object):  # type: ignore[misc]
    def __init__(self, media: Optional[List[str]] = None, project: Optional[str] = None, auto: Optional[Dict[str, Any]] = None,
                 geometry: str = "", rec_test: bool = False):
        enable_dpi_awareness()
        super().__init__()
        try:
            self._dpi_scale = _clamp(float(self.winfo_fpixels("1i")) / 96.0, 1.0, 2.0)
        except Exception:
            self._dpi_scale = 1.0
        self._snap_guides: Tuple[bool, bool] = (False, False)
        self._say_flash_job = None
        self.proj = empty_project()
        self.project_path = project or ""
        self.undo = UndoStack()
        self.selected_id: Optional[str] = None
        self.playhead = 0.0
        self.playing = False
        self.dirty = False
        self.volume = 80
        self.muted_prev = False
        self.auto = auto or {}
        self._photo = None
        self._tick_job = None
        self._player = None
        self._scene_active = False
        self._scene_job = None
        self._pv = self._pa = None
        self._stop_evt = threading.Event()
        self._full = False
        self._tab = "media"
        self._still_job = None
        self._export_proc = None
        self._live: Optional[Dict[str, Any]] = None
        self._rec_test = bool(rec_test or os.environ.get("REGIE_REC_TEST"))
        self._devices: Tuple[List[str], List[str]] = ([], [])
        self._stage_drag: Optional[Dict[str, Any]] = None
        self._inline: Optional[Any] = None
        self._text_style = "titre"
        self._job_busy = False
        self._src_items: List[Dict[str, Any]] = []
        self._narrow: Optional[bool] = None
        self._right_user: Optional[bool] = None
        self._tl_h = 0
        self._preview_clip: Optional[Dict[str, Any]] = None
        self._suspend_text_apply = False
        self.title(f"{APP_NAME} — {APP_SUB} · {VERSION_LABEL}")
        self.configure(bg=C_BG)
        try:
            ico = os.path.join(HERE, "padawan_regie.ico")
            if os.path.isfile(ico):
                self.iconbitmap(ico)
        except Exception:
            pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.minsize(min(900, max(640, sw - 40)), min(540, max(480, sh - 60)))
        if geometry:
            m = re.fullmatch(r"(\d+)x(\d+)", geometry.strip())
            if m:
                gw, gh = int(m.group(1)), int(m.group(2))
                geometry += f"+{max(0, (sw - gw) // 2)}+{max(0, (sh - gh - 48) // 2)}"
            self.geometry(geometry)
        else:
            w, h = min(1400, sw - 40), min(900, sh - 80)
            self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 4)}")
            self._want_zoomed = True
            self._zoom_user_changed = False
            self.bind("<Unmap>", self._zoom_on_unmap, add="+")
            self._maximize_window()
        self._build()
        if getattr(self, "_want_zoomed", False):
            # Windows peut ignorer « zoomed » avant l'affichage : on le redemande après le rendu initial
            try:
                self.update_idletasks()
            except Exception:
                pass
            self._maximize_window()
            for delay in (80, 250, 700):
                self.after(delay, self._maximize_window)
        self._setup_dnd()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(80, lambda: self._boot(media or [], project))
        self.after(1500, self.refresh_devices)
        if self.auto:
            self.after(500, self._run_auto)

    # ----- construction
    def _build(self):
        self._topbar()
        self._status()      # en bas d'abord : jamais coupé
        self._timeline()
        self._tools()
        body = tk.Frame(self, bg=C_BG)
        body.pack(fill="both", expand=True)
        self._body = body
        self._left(body)
        self._right(body)
        self._center(body)
        self._binds()
        self.bind("<Configure>", self._on_root_configure, add="+")
        self.bind_all("<MouseWheel>", self._global_wheel, add="+")

    def _topbar(self):
        bar = tk.Frame(self, bg=C_BAR, pady=4, padx=6)
        bar.pack(fill="x", side="top")
        big_btn(bar, "⬆ Exporter", self.export_dialog, "Exporter le film (Ctrl+E) : MP4 16:9 ou 9:16, WebM, GIF ou MP3. Rien n'est envoyé ailleurs.", gold=True, side="right", padx=4)
        big_btn(bar, "📚 Grimoire", self.send_grimoire, "Envoyer ton dernier export au Grimoire (crée une fiche).", side="right", padx=2)
        big_btn(bar, "💾 Sauver", self.save_project, "Enregistrer le projet (Ctrl+S). Calques, textes et sources compris.", side="right", padx=2)
        big_btn(bar, "📂 Ouvrir", self.open_project, "Ouvrir un projet déjà sauvé (Ctrl+O). Les anciens projets s'ouvrent aussi.", side="right", padx=2)
        self.b_rec_top = tk.Button(
            bar, text="⏺ Enregistrer", command=self.rec_toggle, bg=C_REC, fg="#ffffff", activebackground=C_REC_ACT,
            activeforeground="#ffffff", font=FONT_UI, relief="raised", bd=1, padx=12, pady=5, cursor="hand2",
            takefocus=0, highlightthickness=0,
        )
        self.b_rec_top.pack(side="right", padx=10)
        Tip(self.b_rec_top, "Le film joue, tu parles au micro et/ou tu te filmes. Décompte 3-2-1, puis action ! "
                            "Reclique (ou touche R) pour arrêter : la prise se place toute seule sur la timeline.")
        tk.Label(bar, text=f"🎬 {APP_NAME}", bg=C_BAR, fg=C_HI, font=FONT_TITLE).pack(side="left", padx=(4, 8))
        self.lbl_name = tk.Label(bar, text="Sans titre", bg=C_BAR, fg=C_FG, font=FONT_UI, anchor="w")
        self.lbl_name.pack(side="left")
        self.lbl_tag = tk.Label(bar, text=f"  ·  {VERSION_LABEL} · tout reste sur ton PC", bg=C_BAR, fg=C_DIM, font=FONT_SM)
        self.lbl_tag.pack(side="left", padx=6)

    def _left(self, body):
        lw = int(round(252 * min(getattr(self, "_dpi_scale", 1.0), 1.15)))
        wrap = tk.Frame(body, bg=C_PANEL, width=lw)
        wrap.pack(side="left", fill="y")
        wrap.pack_propagate(False)
        self._left_wrap = wrap
        grid = tk.Frame(wrap, bg=C_BAR)
        grid.pack(side="top", fill="x")
        self._tab_btns = {}
        tabs = (
            ("media", "🎞", "Média", "Ajouter tes vidéos, sons et images (ou glisse-les ici)."),
            ("sources", "📚", "Sources", "Mes sources : le Grimoire, tes fichiers, ou un lien qui devient une carte « Source »."),
            ("rec", "⏺", "Enreg.", "Enregistrer ta voix et/ou ta webcam pendant que le film joue."),
            ("texte", "T", "Texte", "Textes placés à la souris : gros titre, sous-titre, bulle, flèche, source…"),
            ("outils", "✨", "Outils", "Boîte à outils : zoom, flash, secousse, texte pop, petits sons, image par-dessus."),
            ("audio", "🎵", "Audio", "Volume, extraction du son, musique qui baisse sous la voix."),
            ("trans", "🌫", "Fondus", "Fondus à l'entrée et à la sortie du plan choisi."),
            ("fx", "🎨", "Effets", "Filtres couleur, vitesse, rotation, recadrage du plan choisi."),
        )
        for i, (key, icon, label, tip) in enumerate(tabs):
            b = tk.Button(
                grid, text=f"{icon}\n{label}", command=lambda k=key: self.show_tab(k),
                bg=C_BAR, fg=C_FG, activebackground=C_ACCENT, font=FONT_SM,
                relief="flat", bd=0, cursor="hand2", takefocus=0, height=2,
            )
            b.grid(row=i // 4, column=i % 4, sticky="nsew", padx=1, pady=1)
            Tip(b, tip)
            self._tab_btns[key] = b
        for col in range(4):
            grid.columnconfigure(col, weight=1)
        self._tab_scroll = ScrollFrame(wrap)
        self._tab_scroll.pack(side="top", fill="both", expand=True)
        self.tab_body = self._tab_scroll.inner
        self._tabs = {}
        self._build_tab_media()
        self._build_tab_sources()
        self._build_tab_rec()
        self._build_tab_texte()
        self._build_tab_outils()
        self._build_tab_audio()
        self._build_tab_trans()
        self._build_tab_fx()
        self.show_tab("media")

    def _clear_tab(self, parent):
        for w in parent.winfo_children():
            w.destroy()

    def _titled(self, parent, title, blurb):
        tk.Label(parent, text=title, bg=C_PANEL, fg=C_HI, font=FONT_UI, anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(parent, text=blurb, bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=205, justify="left", anchor="w").pack(fill="x", padx=10, pady=(0, 6))

    def _section(self, parent, title):
        tk.Label(parent, text=title, bg=C_PANEL, fg=C_GOLD, font=FONT_SM, anchor="w").pack(fill="x", padx=10, pady=(10, 2))

    def _build_tab_media(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["media"] = fr
        self._titled(fr, "Média", "Ajoute tes fichiers. Ils restent sur ton appareil, rien n'est envoyé ailleurs.")
        big_btn(fr, "➕  Ajouter…", self.add_media, "Ouvrir l'explorateur (Ctrl+I). Vidéo, son ou image.", accent=True, fill="x", padx=10)
        big_btn(fr, "🖼  Par-dessus…", self.add_overlay_file, "Une image ou une vidéo qui s'affiche PAR-DESSUS le film (rond ou carré). Déplace-la à la souris dans l'aperçu.", fill="x", padx=10)
        big_btn(fr, "🎞  Diaporama", self.open_slideshow_dialog, "Choisis plusieurs photos, règle la durée, le zoom doux, les fondus et une musique : La Régie crée la vidéo et la charge tout de suite.", fill="x", padx=10)
        big_btn(fr, "🔗  Carte de lien", lambda: self.open_link_card_dialog(), "Transforme un lien (YouTube, X, Wikipédia, article…) en jolie carte posée par-dessus ta vidéo.", fill="x", padx=10)
        big_btn(fr, "📋  Coller capture", self.paste_smart, "Colle une capture d'écran (Ctrl+V) par-dessus la vidéo, ou ouvre la Carte de lien si tu as copié un lien.", fill="x", padx=10)
        big_btn(fr, "🖼  Vignette", self.open_thumbnail_dialog, "Fabrique une miniature 1280×720 prête pour YouTube ou tes partages, à partir de la scène ou d'une photo.", fill="x", padx=10)
        filt = tk.Frame(fr, bg=C_PANEL)
        filt.pack(fill="x", padx=8, pady=4)
        self.media_filter = tk.StringVar(value="Tout")
        for i, lab in enumerate(("Tout", "Vidéo", "Audio", "Images")):
            tk.Radiobutton(
                filt, text=lab, value=lab, variable=self.media_filter, command=self.refresh_bin,
                bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w",
            ).grid(row=i // 2, column=i % 2, sticky="w")
        self.drop = tk.Label(
            fr, text="Clique ici ou dépose un fichier", bg="#0a1424", fg=C_DIM,
            font=FONT_SM, relief="groove", bd=2, pady=10,
        )
        self.drop.pack(fill="x", padx=10, pady=6)
        self.drop.bind("<Button-1>", lambda e: self.add_media())
        Tip(self.drop, "Clique pour choisir un fichier, ou glisse-le ici (ou directement sur l'aperçu) depuis l'Explorateur.")
        self.bin_fr = tk.Frame(fr, bg=C_PANEL)
        self.bin_fr.pack(fill="x", padx=8, pady=4)
        self._bin_canvas = None

    def _build_tab_sources(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["sources"] = fr
        self._titled(fr, "Mes sources", "Pioche dans le Grimoire, dans tes fichiers, ou colle un lien : il devient une carte « Source » (titre + adresse).")
        row = tk.Frame(fr, bg=C_PANEL)
        row.pack(fill="x", padx=10, pady=2)
        self.var_src_q = tk.StringVar()
        e = tk.Entry(row, textvariable=self.var_src_q, font=FONT_SM, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat")
        e.pack(side="left", fill="x", expand=True, ipady=4)
        e.bind("<Return>", lambda ev: (self.refresh_sources(), "break")[1])
        Tip(e, "Cherche une fiche du Grimoire (titre, texte ou adresse). Entrée pour chercher.")
        big_btn(row, "🔎", self.refresh_sources, "Chercher dans le Grimoire (lecture seule).", side="left", padx=2)
        lbfr = tk.Frame(fr, bg=C_PANEL)
        lbfr.pack(fill="x", padx=10, pady=4)
        self.lb_src = tk.Listbox(lbfr, height=8, bg="#0a1424", fg=C_FG, selectbackground=C_ACCENT, selectforeground=C_ACCENT_FG,
                                 font=FONT_SM, relief="flat", activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(lbfr, orient="vertical", command=self.lb_src.yview)
        self.lb_src.configure(yscrollcommand=sb.set)
        self.lb_src.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.lb_src.bind("<<ListboxSelect>>", lambda ev: self._src_selected())
        self.lb_src.bind("<Double-Button-1>", lambda ev: self.src_use("auto"))
        self.lbl_src = tk.Label(fr, text="Choisis une fiche ou une carte.", bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=205, justify="left", anchor="w")
        self.lbl_src.pack(fill="x", padx=10, pady=2)
        big_btn(fr, "🔗  Encadré Source", lambda: self.src_use("source"), "Place un encadré « Source : titre + adresse » à la tête de lecture. Glisse-le dans l'aperçu.", accent=True, fill="x", padx=10)
        big_btn(fr, "🎞  Média sur la timeline", lambda: self.src_use("media"), "Ajoute la vidéo, le son ou l'image de la fiche (fichier déjà sur ton PC).", fill="x", padx=10)
        big_btn(fr, "🖼  Média par-dessus", lambda: self.src_use("dessus"), "La vidéo ou l'image de la fiche, en petit par-dessus le film.", fill="x", padx=10)
        big_btn(fr, "🗨  Note en bulle", lambda: self.src_use("bulle"), "Le début du texte de la fiche, dans une bulle.", fill="x", padx=10)
        self._section(fr, "Un lien du web")
        self.var_link = tk.StringVar()
        le = tk.Entry(fr, textvariable=self.var_link, font=FONT_SM, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat")
        le.pack(fill="x", padx=10, pady=2, ipady=4)
        le.bind("<Return>", lambda ev: (self.add_link_card(), "break")[1])
        Tip(le, "Colle une adresse (Ctrl+V). La Régie lit seulement le titre de la page : aucun téléchargement de vidéo.")
        big_btn(fr, "➕  Créer la carte", self.add_link_card, "Crée une carte Source (titre + adresse), gardée dans le projet.", fill="x", padx=10)
        big_btn(fr, "🔗  Créer carte visuelle", self.src_link_card_visual, "Fabrique une carte visuelle du lien (titre, extrait, image) et la pose par-dessus ta vidéo.", accent=True, fill="x", padx=10)
        self._section(fr, "Un fichier")
        big_btn(fr, "📁  Choisir un fichier…", self.add_media, "Ajouter un fichier de ton PC.", fill="x", padx=10)
        self._src_loaded = False

    def _build_tab_rec(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["rec"] = fr
        self._titled(fr, "Enregistrer", "Le film joue, tu parles (et/ou tu te filmes). La prise se place toute seule à la tête de lecture : ta voix sur « Son », ta webcam « Par-dessus ».")
        tk.Label(fr, text="🎙 Micro", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10)
        self.var_mic = tk.StringVar(value=REC_NONE_MIC)
        self.cb_mic = ttk.Combobox(fr, textvariable=self.var_mic, state="readonly", values=[REC_NONE_MIC], font=FONT_SM)
        self.cb_mic.pack(fill="x", padx=10, pady=2)
        Tip(self.cb_mic, "Le micro qui enregistre ta voix. Choisis « pas de micro » pour filmer sans son.")
        tk.Label(fr, text="📷 Caméra", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(4, 0))
        self.var_cam = tk.StringVar(value=REC_NONE_CAM)
        self.cb_cam = ttk.Combobox(fr, textvariable=self.var_cam, state="readonly", values=[REC_NONE_CAM], font=FONT_SM)
        self.cb_cam.pack(fill="x", padx=10, pady=2)
        Tip(self.cb_cam, "Ta webcam. La vidéo arrive en petit rond par-dessus le film (tu pourras la déplacer).")
        big_btn(fr, "🔄  Chercher mes appareils", self.refresh_devices, "Relire la liste des micros et caméras branchés.", fill="x", padx=10)
        self.var_rec_play = tk.BooleanVar(value=True)
        tk.Checkbutton(fr, text="Faire jouer le film pendant que je parle", variable=self.var_rec_play, bg=C_PANEL, fg=C_FG,
                       selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w", wraplength=210, justify="left").pack(fill="x", padx=8, pady=(6, 0))
        self.var_duck = tk.BooleanVar(value=False)
        cbd = tk.Checkbutton(fr, text="Baisser la musique sous ma voix", variable=self.var_duck, command=self._apply_duck, bg=C_PANEL, fg=C_FG,
                             selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w", wraplength=210, justify="left")
        cbd.pack(fill="x", padx=8)
        Tip(cbd, "Pendant que ta voix parle (piste Son), la musique baisse toute seule, puis remonte.")
        self.b_rec_tab = tk.Button(fr, text="⏺  Enregistrer  (R)", command=self.rec_toggle, bg=C_REC, fg="#ffffff",
                                   activebackground=C_REC_ACT, activeforeground="#ffffff", font=("Segoe UI", 13, "bold"),
                                   relief="raised", bd=1, pady=8, cursor="hand2", takefocus=0)
        self.b_rec_tab.pack(fill="x", padx=10, pady=8)
        Tip(self.b_rec_tab, "Décompte 3-2-1, puis le film joue et tu enregistres. Reclique pour arrêter.")
        big_btn(fr, "🗣  Voix écrite (sans micro)…", self.open_tts_dialog,
                "Écris ton texte et laisse la voix locale Windows le lire (hors-ligne, gratuit, sans micro). S'ajoute directement sur la piste Son.", accent=True, fill="x", padx=10, pady=2)
        self.lbl_rec = tk.Label(fr, text="Astuce : mets des écouteurs, pour que le micro n'entende pas le film.",
                                bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=205, justify="left")
        self.lbl_rec.pack(fill="x", padx=10, pady=4)
        self._section(fr, "Autres captures")
        big_btn(fr, "🖥  Écran (arrêt manuel)", lambda: self.capture("screen"),
                "Enregistre tout l'écran. Clique à nouveau pour arrêter. Le fichier arrive dans Média.", fill="x", padx=10)
        big_btn(fr, "🎙  Ouvrir CaptureScreen", self.open_capturescreen,
                "L'outil d'enregistrement complet de la suite : écran, micro, webcam, dessin…", fill="x", padx=10)
        self._rec_proc = None
        self._rec_path = ""

    def _build_tab_texte(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["texte"] = fr
        self._titled(fr, "Texte", "Choisis un style, puis clique dans l'aperçu pour placer le texte. Glisse-le pour le déplacer, molette pour la taille.")
        self.txt_in = tk.Text(fr, height=2, font=FONT_UI, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat", wrap="word")
        self.txt_in.pack(fill="x", padx=10, pady=4)
        self.txt_in.bind("<KeyRelease>", lambda e: self._text_prop_changed("text"))
        Tip(self.txt_in, "Le texte affiché. Entrée = nouvelle ligne. Il se met à jour sur le texte choisi.")
        self.var_text = tk.StringVar()  # compat 1.x
        grid = tk.Frame(fr, bg=C_PANEL)
        grid.pack(fill="x", padx=8, pady=2)
        self._style_btns = {}
        for i, (key, lab, _d) in enumerate(TEXT_STYLES):
            b = tk.Button(grid, text=lab, command=lambda k=key: self.add_styled_text(k), bg=C_BTN, fg=C_FG,
                          activebackground=C_ACCENT, font=FONT_SM, relief="raised", bd=1, cursor="hand2", takefocus=0, pady=4)
            b.grid(row=i // 2, column=i % 2, sticky="nsew", padx=2, pady=2)
            Tip(b, f"Ajoute un texte « {lab[2:].strip()} » à la tête de lecture (ou choisis ce style puis clique dans l'aperçu).")
            self._style_btns[key] = b
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        big_btn(fr, "🖱  Placer en cliquant", self.arm_place_text, "Puis clique dans l'aperçu à l'endroit voulu et tape ton texte (Entrée pour valider).", accent=True, fill="x", padx=10)
        self._section(fr, "Apparence du texte choisi")
        tk.Label(fr, text="Police", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10)
        self.var_font = tk.StringVar(value=FONTS[1][1])
        cbf = ttk.Combobox(fr, textvariable=self.var_font, values=[l for _k, l, _f in FONTS], state="readonly", font=FONT_SM)
        cbf.pack(fill="x", padx=10, pady=2)
        cbf.bind("<<ComboboxSelected>>", lambda e: self._text_prop_changed("font"))
        tk.Label(fr, text="Taille", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10)
        self.var_tsize = tk.IntVar(value=64)
        ttk.Scale(fr, from_=16, to=220, variable=self.var_tsize, command=lambda v: self._text_prop_changed("size")).pack(fill="x", padx=10)
        tk.Label(fr, text="Couleur", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(4, 0))
        pal = tk.Frame(fr, bg=C_PANEL)
        pal.pack(fill="x", padx=10, pady=2)
        self.var_tcolor = tk.StringVar(value="#ffffff")
        for i, col in enumerate(TEXT_COLORS):
            b = tk.Button(pal, text=" ", bg=col, activebackground=col, width=2, relief="ridge", bd=1, cursor="hand2",
                          command=lambda c=col: (self.var_tcolor.set(c), self._text_prop_changed("color")))
            b.grid(row=0, column=i, padx=1)
        b = tk.Button(pal, text="…", bg=C_BTN, fg=C_FG, width=2, relief="ridge", bd=1, cursor="hand2", command=self._pick_text_color)
        b.grid(row=0, column=len(TEXT_COLORS), padx=1)
        Tip(b, "Choisir une autre couleur.")
        tk.Label(fr, text="Contour", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(4, 0))
        self.var_toutline = tk.IntVar(value=4)
        ttk.Scale(fr, from_=0, to=14, variable=self.var_toutline, command=lambda v: self._text_prop_changed("outline")).pack(fill="x", padx=10)
        self.var_tbox = tk.BooleanVar(value=False)
        tk.Checkbutton(fr, text="Fond derrière le texte", variable=self.var_tbox, command=lambda: self._text_prop_changed("box"),
                       bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w").pack(fill="x", padx=8)
        drow = tk.Frame(fr, bg=C_PANEL)
        drow.pack(fill="x", padx=10, pady=4)
        tk.Label(drow, text="Durée (s)", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(side="left")
        self.var_tdur = tk.DoubleVar(value=4.0)
        sp = tk.Spinbox(drow, from_=0.5, to=600, increment=0.5, textvariable=self.var_tdur, width=6, font=FONT_SM,
                        command=lambda: self._text_prop_changed("dur"))
        sp.pack(side="left", padx=6)
        sp.bind("<Return>", lambda e: self._text_prop_changed("dur"))
        Tip(sp, "Combien de temps le texte reste à l'écran. Tu peux aussi tirer le bord droit du bloc dans la piste Texte.")
        prow = tk.Frame(fr, bg=C_PANEL)
        prow.pack(fill="x", padx=8, pady=2)
        for lab, ty in (("⬆ Haut", 0.12), ("◼ Centre", 0.5), ("⬇ Bas", 0.87)):
            big_btn(prow, lab, lambda v=ty: self._text_quick_pos(v), "Placement rapide du texte choisi.", side="left", padx=2)
        self.var_tpos = tk.StringVar(value="bas")  # compat 1.x
        big_btn(fr, "➕  Ajouter à la tête", self.add_title, "Ajoute le texte écrit ci-dessus, dans le style choisi.", fill="x", padx=10, pady=6)

    def _build_tab_outils(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["outils"] = fr
        self._titled(fr, "Boîte à outils", "En un clic, à la tête de lecture. Tire le bord du bloc dans la timeline pour la durée.")
        self._section(fr, "Interjections")
        for key, lab, _d, tip in FX_KINDS:
            big_btn(fr, lab, lambda k=key: self.add_fx(k), tip, fill="x", padx=10, pady=2)
        big_btn(fr, "💥 Texte pop", lambda: self.add_styled_text("pop"), "Un mot qui surgit en grossissant (WOW !, Quoi ?!).", fill="x", padx=10, pady=2)
        self._section(fr, "Petits sons (faits sur place, libres)")
        grid = tk.Frame(fr, bg=C_PANEL)
        grid.pack(fill="x", padx=8)
        for i, (key, lab, _g) in enumerate(SOUNDS):
            b = tk.Button(grid, text=lab, command=lambda k=key: self.add_sound(k), bg=C_BTN, fg=C_FG, activebackground=C_ACCENT,
                          font=FONT_SM, relief="raised", bd=1, cursor="hand2", takefocus=0, pady=4)
            b.grid(row=i // 2, column=i % 2, sticky="nsew", padx=2, pady=2)
            Tip(b, "Fabriqué par ffmpeg sur ton PC (aucun téléchargement, libre de droits). Se place sur la piste Son.")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        self._section(fr, "Par-dessus")
        big_btn(fr, "🖼  Image ou vidéo par-dessus…", self.add_overlay_file, "Un calque en petit, rond ou carré, par-dessus le film.", fill="x", padx=10, pady=2)
        big_btn(fr, "📷  Me filmer (webcam)", lambda: self.show_tab("rec"), "Va à l'enregistrement : ta webcam se place par-dessus le film.", fill="x", padx=10, pady=2)

    def _build_tab_audio(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["audio"] = fr
        self._titled(fr, "Audio", "Volume du clip choisi, extraction du son, musique sous la voix.")
        tk.Label(fr, text="Volume du clip", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10)
        self.var_cvol = tk.DoubleVar(value=100)
        sc = ttk.Scale(fr, from_=0, to=200, variable=self.var_cvol, command=lambda v: self._apply_clip_volume())
        sc.pack(fill="x", padx=10, pady=4)
        Tip(sc, "0 = silence, 100 = normal, 200 = plus fort. S'applique au clip sélectionné.")
        self.lbl_cvol = tk.Label(fr, text="100 %", bg=C_PANEL, fg=C_HI, font=FONT_SM)
        self.lbl_cvol.pack(anchor="w", padx=10)
        cbd = tk.Checkbutton(fr, text="Baisser la musique sous ma voix", variable=self.var_duck, command=self._apply_duck, bg=C_PANEL, fg=C_FG,
                             selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w", wraplength=210, justify="left")
        cbd.pack(fill="x", padx=8, pady=4)
        Tip(cbd, "La musique baisse (environ de moitié et plus) pendant ta voix sur la piste Son, puis remonte doucement.")
        self.var_clean_audio = tk.BooleanVar(value=False)
        cbc = tk.Checkbutton(fr, text="✨ Son propre (voix claire et volume équilibré)", variable=self.var_clean_audio,
                             command=self._apply_audio_opts, bg=C_PANEL, fg=C_FG,
                             selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w", wraplength=210, justify="left")
        cbc.pack(fill="x", padx=8, pady=2)
        Tip(cbc, "Nettoie doucement les bruits de fond et équilibre le volume de ta voix (ou de la piste principale) à l'export.")
        self.var_trim_silence = tk.BooleanVar(value=False)
        cbs = tk.Checkbutton(fr, text="✂ Couper les longs silences de la voix", variable=self.var_trim_silence,
                             command=self._apply_audio_opts, bg=C_PANEL, fg=C_FG,
                             selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w", wraplength=210, justify="left")
        cbs.pack(fill="x", padx=8, pady=2)
        Tip(cbs, "Retire les blancs trop longs dans ta narration (piste Son) avant le mixage, sans manger tes mots.")
        big_btn(fr, "🗣  Voix écrite (sans micro)…", self.open_tts_dialog,
                "Fais lire un texte écrit par une voix locale (hors-ligne, gratuit) et ajoute-le sur la piste Son.", accent=True, fill="x", padx=10, pady=4)
        big_btn(fr, "🎼  Extraire le son (MP3)", self.extract_selected,
                "Crée un MP3 du son de la timeline, en arrière-plan (la fenêtre reste libre).", fill="x", padx=10, pady=6)
        tk.Label(fr, text="Pistes muettes : clique 🔊 dans la timeline, à gauche du nom de la piste.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=205, justify="left").pack(padx=10, pady=6)

    def _build_tab_trans(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["trans"] = fr
        self._titled(fr, "Fondus", "Un fondu au début ou à la fin du plan choisi (vidéo, calque ou texte). 0 seconde = coupe nette.")
        self.var_fin = tk.DoubleVar(value=0)
        self.var_fout = tk.DoubleVar(value=0)
        for lab, var in (("Fondu à l'entrée (s)", self.var_fin), ("Fondu à la sortie (s)", self.var_fout)):
            tk.Label(fr, text=lab, bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(6, 0))
            ttk.Scale(fr, from_=0, to=2.5, variable=var, command=lambda v: self._apply_fades()).pack(fill="x", padx=10)
        tk.Label(fr, text="Astuce : 0,5 s donne un joli fondu.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=205, justify="left").pack(padx=10, pady=10)

    def _build_tab_fx(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["fx"] = fr
        self._titled(fr, "Effets", "Filtres de couleur, vitesse, rotation et recadrage du plan choisi.")
        self.var_filter = tk.StringVar(value="aucun")
        for key, lab in FILTERS:
            tk.Radiobutton(
                fr, text=lab, value=key, variable=self.var_filter, command=self._apply_filter,
                bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w",
            ).pack(anchor="w", padx=10)
        tk.Label(fr, text="Vitesse", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(10, 0))
        self.var_speed = tk.DoubleVar(value=1.0)
        ttk.Scale(fr, from_=0.25, to=4.0, variable=self.var_speed, command=lambda v: self._apply_speed()).pack(fill="x", padx=10)
        self.lbl_speed = tk.Label(fr, text="1,00 ×", bg=C_PANEL, fg=C_HI, font=FONT_SM)
        self.lbl_speed.pack(anchor="w", padx=10)
        row = tk.Frame(fr, bg=C_PANEL)
        row.pack(fill="x", padx=8, pady=8)
        for lab, ang in (("↺ 90°", 90), ("180°", 180), ("↻ 90°", 270)):
            big_btn(row, lab, lambda a=ang: self.rotate(a), f"Pivoter de {ang}°.", side="left", padx=2)
        big_btn(fr, "↔  Miroir horizontal", lambda: self.flip("h"), fill="x", padx=10)
        big_btn(fr, "↕  Miroir vertical", lambda: self.flip("v"), fill="x", padx=10)
        self.adv = tk.Frame(fr, bg=C_PANEL)
        self._adv_shown = tk.BooleanVar(value=False)
        big_btn(fr, "⚙  Mode avancé…", self.toggle_adv, "Réglages plus techniques (luminosité, contraste, recadrage).", fill="x", padx=10, pady=8)
        tk.Label(self.adv, text="Luminosité / contraste / saturation", bg=C_PANEL, fg=C_DIM, font=FONT_SM).pack(anchor="w", padx=10)
        self.var_bri = tk.DoubleVar(value=0)
        self.var_con = tk.DoubleVar(value=1)
        self.var_sat = tk.DoubleVar(value=1)
        for lab, var, a, b in (("Luminosité", self.var_bri, -0.4, 0.4), ("Contraste", self.var_con, 0.5, 1.6), ("Saturation", self.var_sat, 0.0, 2.0)):
            tk.Label(self.adv, text=lab, bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10)
            ttk.Scale(self.adv, from_=a, to=b, variable=var, command=lambda v: self._apply_eq()).pack(fill="x", padx=10)
        big_btn(self.adv, "✂  Recadrer (centre 80 %)", lambda: self.set_crop(0.1, 0.1, 0.8, 0.8), "Garde le centre, enlève les bords.", fill="x", padx=10, pady=4)
        big_btn(self.adv, "✖  Annuler le recadrage", lambda: self.set_crop(None), fill="x", padx=10)

    def toggle_adv(self):
        if self.adv.winfo_ismapped():
            self.adv.pack_forget()
        else:
            self.adv.pack(fill="x", pady=4)

    def show_tab(self, key: str):
        self._tab = key
        for k, fr in self._tabs.items():
            if k == key:
                fr.pack(fill="both", expand=True)
            else:
                fr.pack_forget()
        for k, b in self._tab_btns.items():
            b.configure(bg=C_ACCENT if k == key else C_BAR, fg=C_ACCENT_FG if k == key else C_FG)
        try:
            self._tab_scroll.top()
        except Exception:
            pass
        if key == "sources" and not getattr(self, "_src_loaded", False):
            self.after(50, self.refresh_sources)
        if key == "rec" and not any(self._devices):
            self.after(50, self.refresh_devices)

    def _center(self, body):
        mid = tk.Frame(body, bg=C_BG)
        mid.pack(side="left", fill="both", expand=True)
        self.prev_bar = tk.Frame(mid, bg=C_BAR)
        self.prev_bar.pack(side="bottom", fill="x")
        self.stage = tk.Frame(mid, bg="#000", highlightthickness=0)
        self.stage.pack(fill="both", expand=True, padx=3, pady=3)
        self.stage.pack_propagate(False)
        self.video = StageView(self.stage, self)
        self.video.pack(fill="both", expand=True)
        self.video.set_message("Ajoute un média pour commencer\n(ou glisse un fichier ici)")
        self.stage.bind("<Configure>", lambda e: self._maybe_still())
        self.video.bind("<Button-1>", self._stage_down)
        self.video.bind("<B1-Motion>", self._stage_move)
        self.video.bind("<ButtonRelease-1>", self._stage_up)
        self.video.bind("<Double-Button-1>", self._stage_dbl)
        self.video.bind("<Motion>", self._stage_hover)
        self.video.bind("<MouseWheel>", self._stage_wheel)
        self.video.bind("<Control-MouseWheel>", self._stage_wheel)
        self.pos_var = tk.DoubleVar(value=0)
        self.pos_scale = ttk.Scale(self.prev_bar, from_=0, to=1, variable=self.pos_var, orient="horizontal",
                                   command=lambda v: self._on_scrub())
        self.pos_scale.pack(fill="x", padx=10, pady=(6, 2))
        self.pos_scale.bind("<ButtonPress-1>", lambda e: setattr(self, "_scrub", True))
        self.pos_scale.bind("<ButtonRelease-1>", lambda e: self._end_scrub())
        Tip(self.pos_scale, "Clique ou glisse pour te déplacer. ← / → = une petite avance, Maj+flèches = 5 s.")
        row = tk.Frame(self.prev_bar, bg=C_BAR)
        row.pack(fill="x", padx=6, pady=(0, 6))
        # droite d'abord (jamais coupée)
        big_btn(row, "⛶", self.toggle_full, "Plein écran (F11). Échap pour revenir.", side="right", padx=2)
        self.lbl_vol = tk.Label(row, text="80%", bg=C_BAR, fg=C_FG, font=FONT_SM, width=4, anchor="w")
        self.lbl_vol.pack(side="right")
        self.vol_var = tk.DoubleVar(value=80)
        vs = ttk.Scale(row, from_=0, to=100, variable=self.vol_var, orient="horizontal", length=80,
                       command=lambda v: self.lbl_vol.configure(text=f"{int(float(v))}%"))
        vs.pack(side="right", padx=2)
        vs.bind("<ButtonRelease-1>", lambda e: self._apply_master_vol())
        Tip(vs, "Volume de l'aperçu. N'affecte pas l'export.")
        self.b_mute = big_btn(row, "🔊", self.toggle_master_mute, "Couper / remettre le son de l'aperçu (M).", side="right", padx=2)
        self.b_play = big_btn(row, "▶ Lire", self.toggle_play, "Lecture / pause (Espace) du plan sous la tête de lecture (rapide, sans calques).", accent=True, side="left", padx=2)
        self.b_stop = big_btn(row, "⏹ Arrêter", self.stop_playback, "Arrêter la lecture et revenir au début (Maj+Espace).", side="left", padx=2)
        big_btn(row, "✨▶", self.play_full_preview, "Aperçu complet de 10 s avec calques, textes et effets (P). Fabriqué en petit, en arrière-plan.", side="left", padx=2)
        b1 = big_btn(row, "⏮", lambda: self.skip_clip(-1), "Plan précédent.", side="left", padx=1)
        b2 = big_btn(row, "⏭", lambda: self.skip_clip(1), "Plan suivant.", side="left", padx=1)
        b3 = big_btn(row, "⏪", lambda: self.seek(self.playhead - 5), "Reculer de 5 secondes (Maj+←).", side="left", padx=1)
        b4 = big_btn(row, "⏩", lambda: self.seek(self.playhead + 5), "Avancer de 5 secondes (Maj+→).", side="left", padx=1)
        self.lbl_time = tk.Label(row, text="0:00 / 0:00", bg=C_BAR, fg=C_HI, font=FONT_MONO, padx=6)
        self.lbl_time.pack(side="left")
        self.lbl_ratio = tk.Label(row, text="16:9", bg=C_BAR, fg=C_DIM, font=FONT_SM, padx=4)
        self.lbl_ratio.pack(side="left")
        # barre étroite : on cache d'abord ⏪ ⏩, puis le format, puis ⏮ ⏭ (raccourcis clavier toujours là)
        self._pb_row = row
        self._pb_left = [(b1, 1), (b2, 1), (b3, 1), (b4, 1), (self.lbl_time, 0), (self.lbl_ratio, 0)]
        self._pb_drop = [[], [b3, b4], [b3, b4, self.lbl_ratio], [b3, b4, self.lbl_ratio, b1, b2]]
        self._pb_level = 0
        self._pb_info = {str(x): {k: v for k, v in x.pack_info().items() if k != "in"} for x, _ in self._pb_left}
        row.bind("<Configure>", lambda e: self._fit_prev_bar())

    def _fit_prev_bar(self):
        row = getattr(self, "_pb_row", None)
        if row is None:
            return
        w = row.winfo_width()
        if w < 50:
            return
        lv_lbl = getattr(self, "lbl_vol", None)
        others = [ch for ch in row.winfo_children()
                  if ch not in [x for x, _ in self._pb_left] and ch is not lv_lbl and ch.winfo_manager()]
        fixed = sum(ch.winfo_reqwidth() + 4 for ch in others)
        if lv_lbl is not None:
            # barre étroite : cacher d'abord le pourcentage de volume pour garder « 0:00 / 0:12 » entier
            need_all = fixed + lv_lbl.winfo_reqwidth() + 4 + sum(x.winfo_reqwidth() + 2 * p + 2 for x, p in self._pb_left
                                                                  if x not in self._pb_drop[-1])
            if need_all > w and lv_lbl.winfo_manager():
                lv_lbl.pack_forget()
            elif need_all <= w and not lv_lbl.winfo_manager():
                anchor = getattr(self, "b_mute", None)
                if anchor is not None and anchor.winfo_manager():
                    lv_lbl.pack(side="right", padx=2, after=anchor)
                else:
                    lv_lbl.pack(side="right", padx=2)
            if lv_lbl.winfo_manager():
                fixed += lv_lbl.winfo_reqwidth() + 4
        level = len(self._pb_drop) - 1
        for lv, drop in enumerate(self._pb_drop):
            need = fixed + sum(x.winfo_reqwidth() + 2 * p + 2 for x, p in self._pb_left if x not in drop)
            if need <= w:
                level = lv
                break
        if level == self._pb_level:
            return
        self._pb_level = level
        drop = self._pb_drop[level]
        for x, _p in self._pb_left:
            x.pack_forget()
        for x, _p in self._pb_left:
            if x not in drop:
                x.pack(**self._pb_info.get(str(x), {"side": "left"}))

    def _right(self, body):
        # largeur suivie du DPI (comme le panneau gauche) : à 150 % les boutons du panneau droit
        # (« ➕ », « Modifier le texte », « Supprimer ce calque »…) restaient coupés à droite.
        rw = int(round(236 * getattr(self, "_dpi_scale", 1.0)))
        wrap = tk.Frame(body, bg=C_PANEL, width=rw)
        wrap.pack(side="right", fill="y")
        wrap.pack_propagate(False)
        self._right_wrap = wrap
        sf = ScrollFrame(wrap)
        sf.pack(fill="both", expand=True)
        self._right_scroll = sf
        inner = sf.inner
        tk.Label(inner, text="Calque choisi", bg=C_PANEL, fg=C_HI, font=FONT_UI, anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        self.insp = tk.Frame(inner, bg=C_PANEL)
        self.insp.pack(fill="x")
        tk.Frame(inner, bg=C_LINE, height=1).pack(fill="x", padx=8, pady=8)
        tk.Label(inner, text="Scène", bg=C_PANEL, fg=C_HI, font=FONT_UI, anchor="w").pack(fill="x", padx=10, pady=(2, 2))
        tk.Label(inner, text="Le cadre du film. Les calques et textes gardent leur place relative.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=195, justify="left").pack(fill="x", padx=10, pady=(0, 4))
        self.var_ratio = tk.StringVar(value="16:9")
        for key, lab, *_rest in RATIOS:
            tk.Radiobutton(
                inner, text=f"{key} · {lab}", value=key, variable=self.var_ratio, command=self._apply_ratio,
                bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w",
            ).pack(anchor="w", padx=10)
        big_btn(inner, "📐 Taille perso…", self.custom_ratio, "Choisir une largeur et une hauteur en pixels.", fill="x", padx=10, pady=4)
        tk.Label(inner, text="Arrière-plan", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(6, 0))
        brow = tk.Frame(inner, bg=C_PANEL)
        brow.pack(fill="x", padx=10, pady=4)
        for col, name in (("#000000", "Noir"), ("#ffffff", "Blanc"), ("#0b1a2e", "Nuit"), ("#1a0a00", "Sépia")):
            b = tk.Button(brow, text="  ", bg=col, command=lambda c=col: self.set_bg(c), width=3, relief="ridge", bd=1, cursor="hand2")
            b.pack(side="left", padx=2)
            Tip(b, f"Fond {name.lower()} autour de l'image (si le ratio du film est différent).")
        self.lbl_canvas = tk.Label(inner, text="1920 × 1080", bg=C_PANEL, fg=C_HI, font=FONT_SM)
        self.lbl_canvas.pack(anchor="w", padx=10, pady=6)
        self.refresh_inspector()

    def _tools(self):
        bar = tk.Frame(self, bg=C_BAR, pady=3)
        bar.pack(fill="x", side="bottom")
        big_btn(bar, "✂ Couper", self.cut_at_playhead, "Coupe le plan sous la tête de lecture en deux (S ou C).", accent=True, side="left", padx=4)
        big_btn(bar, "🗑 Suppr.", self.delete_selected, "Enlève le plan ou calque choisi (Suppr).", side="left", padx=2)
        big_btn(bar, "↩", self.do_undo, "Annuler (Ctrl+Z).", side="left", padx=2)
        big_btn(bar, "↪", self.do_redo, "Rétablir (Ctrl+Y).", side="left", padx=2)
        self.b_left_tog = big_btn(bar, "◧ Outils", self.toggle_left, "Cacher / montrer le panneau d'outils de gauche (F2).", side="left", padx=(12, 2))
        self.b_right_tog = big_btn(bar, "Réglages ◨", self.toggle_right, "Cacher / montrer le panneau Réglages de droite (F3).", side="left", padx=2)
        self._b_dia = big_btn(bar, "🎞 Diaporama", self.open_slideshow_dialog, "Mode Diaporama express : assemble plusieurs photos avec zoom doux, fondus et musique.", side="left", padx=(12, 2))
        self._b_vig = big_btn(bar, "🖼 Vignette", self.open_thumbnail_dialog, "Créateur de vignette 1280×720 à partir de la scène courante ou d'une image.", side="left", padx=2)
        self._b_tts = big_btn(bar, "🗣 Voix écrite", self.open_tts_dialog, "Faire lire un texte par une voix locale (hors-ligne, sans micro) et l'ajouter au montage.", side="left", padx=2)
        self.lbl_zoom = tk.Label(bar, text="Zoom", bg=C_BAR, fg=C_DIM, font=FONT_SM)
        self.lbl_zoom.pack(side="right", padx=6)
        big_btn(bar, "＋", lambda: self.timeline._zoom(1), "Rapprocher la timeline (Ctrl + molette).", side="right", padx=1)
        big_btn(bar, "－", lambda: self.timeline._zoom(-1), "Éloigner la timeline.", side="right", padx=1)
        big_btn(bar, "↔ Ajuster", self.fit_timeline, "Montrer tout le projet dans la timeline.", side="right", padx=4)

    def _timeline(self):
        fr = tk.Frame(self, bg=C_BG, height=200)
        fr.pack(fill="x", side="bottom")
        fr.pack_propagate(False)
        self._tl_fr = fr
        self.timeline = Timeline(fr, self)
        self.timeline.pack(fill="both", expand=True, padx=4, pady=(0, 3))

    def _status(self):
        bar = tk.Frame(self, bg="#050814")
        bar.pack(fill="x", side="bottom")
        self.job_bar = ttk.Progressbar(bar, mode="determinate", maximum=100, length=160)
        self.status = tk.Label(bar, text="Prêt. Ajoute un média, place tes calques, exporte quand ça te plaît.",
                               bg="#050814", fg=C_DIM, font=FONT_SM, anchor="w", padx=10, pady=2)
        self.status.pack(fill="x", side="left", expand=True)

    def _binds(self):
        pairs = [
            ("<space>", self.toggle_play),
            ("<Shift-space>", self.stop_playback), ("<Shift-Key-space>", self.stop_playback),
            ("s", self.cut_at_playhead), ("S", self.cut_at_playhead), ("c", self.cut_at_playhead), ("C", self.cut_at_playhead),
            ("r", self.rec_toggle), ("R", self.rec_toggle),
            ("p", self.play_full_preview), ("P", self.play_full_preview),
            ("t", self.arm_place_text), ("T", self.arm_place_text),
            ("<Delete>", self.delete_selected), ("<BackSpace>", self.delete_selected),
            ("<Control-z>", self.do_undo), ("<Control-Z>", self.do_undo),
            ("<Control-y>", self.do_redo), ("<Control-Y>", self.do_redo),
            ("<Control-e>", self.export_dialog), ("<Control-E>", self.export_dialog),
            ("<Control-s>", self.save_project), ("<Control-S>", self.save_project),
            ("<Control-o>", self.open_project), ("<Control-O>", self.open_project),
            ("<Control-i>", self.add_media), ("<Control-I>", self.add_media),
        ]
        for seq, fn in pairs:
            self.bind(seq, lambda e, f=fn: self._key(e, f))
        self.bind_all("<Control-v>", self.paste_smart, add="+")
        self.bind_all("<Control-V>", self.paste_smart, add="+")
        pairs = [
            ("<F11>", self.toggle_full), ("<Escape>", self._escape),
            ("<F2>", self.toggle_left), ("<F3>", self.toggle_right),
            ("m", self.toggle_master_mute), ("M", self.toggle_master_mute),
            ("<Left>", lambda: self.seek(self.playhead - 1)),
            ("<Right>", lambda: self.seek(self.playhead + 1)),
            ("<Shift-Left>", lambda: self.seek(self.playhead - 5)),
            ("<Shift-Right>", lambda: self.seek(self.playhead + 5)),
            ("<Home>", lambda: self.seek(0)),
            ("<End>", lambda: self.seek(project_duration(self.proj))),
        ]
        for seq, fn in pairs:
            self.bind(seq, lambda e, f=fn: self._key(e, f))

    def _key(self, e, fn):
        # pas de raccourci pendant la saisie d'un texte
        w = getattr(e, "widget", None)
        if isinstance(w, (tk.Entry, tk.Text, tk.Spinbox, ttk.Combobox)) and not str(e.keysym).startswith(("F", "Escape")) and not (e.state & 0x4):
            return None
        fn()
        return "break"

    def _on_root_configure(self, e):
        if e.widget is not self:
            return
        w, h = int(e.width), int(e.height)
        th = max(132, min(270, int(h * 0.28)))
        if abs(th - self._tl_h) > 3:
            self._tl_h = th
            self._tl_fr.configure(height=th)
        narrow = w < 1180
        if narrow != self._narrow:
            self._narrow = narrow
            if self._right_user is None:
                self._set_right(not narrow)
            try:
                if w < 1260:
                    self.lbl_tag.pack_forget()
                for _qb in (getattr(self, "_b_dia", None), getattr(self, "_b_vig", None), getattr(self, "_b_tts", None)):
                    if _qb is None:
                        continue
                    if w < 1220 and _qb.winfo_ismapped():
                        _qb.pack_forget()
                    elif w >= 1220 and not _qb.winfo_ismapped():
                        _qb.pack(side="left", padx=2)
                else:
                    self.lbl_tag.pack(side="left", padx=6)
            except Exception:
                pass

    def _right_shown(self) -> bool:
        return bool(self._right_wrap.winfo_manager())

    def _set_right(self, show: bool):
        if show and not self._right_shown():
            self._right_wrap.pack(side="right", fill="y", before=self._center_frame())
        elif not show and self._right_shown():
            self._right_wrap.pack_forget()
        self._schedule_still()

    def _center_frame(self):
        return self.stage.master

    def toggle_right(self):
        show = not self._right_shown()
        self._right_user = show
        self._set_right(show)

    def toggle_left(self):
        if self._left_wrap.winfo_manager():
            self._left_wrap.pack_forget()
        else:
            self._left_wrap.pack(side="left", fill="y", before=self._center_frame())
        self._schedule_still()

    def _global_wheel(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return
        node = w
        while node is not None:
            if isinstance(node, (Timeline, StageView, tk.Listbox, ttk.Combobox)):
                return
            if isinstance(node, ScrollFrame):
                node.scroll(-1 if e.delta > 0 else 1)
                return
            node = getattr(node, "master", None)

    def say(self, msg: str, ok: bool = False):
        txt = f"✓ {msg}" if (ok and not msg.startswith(("✓", "✔", "✨", "🎉"))) else msg
        self.status.configure(text=txt, fg=C_OK if ok else C_DIM, bg="#0d2b22" if ok else "#050814")
        if self._say_flash_job:
            try:
                self.after_cancel(self._say_flash_job)
            except Exception:
                pass
            self._say_flash_job = None
        if ok:
            self._say_flash_job = self.after(1100, lambda: self.status.configure(bg="#050814"))

    # ----- project ops
    def push_undo(self):
        self.undo.push(self.proj)
        self.dirty = True

    def clip_by_id(self, cid: Optional[str]) -> Optional[Dict[str, Any]]:
        if not cid:
            return None
        for clips in self.proj["tracks"].values():
            for c in clips:
                if c.get("id") == cid:
                    return c
        return None

    def track_of(self, cid: str) -> Optional[str]:
        for k, clips in self.proj["tracks"].items():
            if any(c.get("id") == cid for c in clips):
                return k
        return None

    def select_clip(self, cid: Optional[str]):
        self.selected_id = cid
        c = self.clip_by_id(cid)
        if c:
            try:
                self.var_cvol.set(float(c.get("volume") if c.get("volume") is not None else 1) * 100)
                self.lbl_cvol.configure(text=f"{int(self.var_cvol.get())} %")
                self.var_filter.set(c.get("filter") or "aucun")
                self.var_speed.set(float(c.get("speed") or 1))
                self.lbl_speed.configure(text=f"{float(c.get('speed') or 1):.2f} ×".replace(".", ","))
                self.var_fin.set(float(c.get("fade_in") or 0))
                self.var_fout.set(float(c.get("fade_out") or 0))
                self.var_bri.set(float(c.get("brightness") or 0))
                self.var_con.set(float(c.get("contrast") or 1))
                self.var_sat.set(float(c.get("saturation") or 1))
                if c.get("kind") == "text":
                    self._load_text_controls(c)
            except Exception:
                logger.exception("select")
        self.refresh_inspector()
        self.timeline.redraw()
        self.draw_handles()

    def _load_text_controls(self, c: Dict[str, Any]) -> None:
        self._suspend_text_apply = True
        try:
            self.var_text.set(c.get("text") or "")
            self.txt_in.delete("1.0", "end")
            self.txt_in.insert("1.0", c.get("text") or "")
            self.var_tpos.set(c.get("position") or "bas")
            self.var_tsize.set(int(c.get("font_size") or 52))
            fk = c.get("font") or "segoe_b"
            self.var_font.set(next((l for k, l, _f in FONTS if k == fk), FONTS[1][1]))
            self.var_tcolor.set(c.get("color") or "#ffffff")
            self.var_toutline.set(int(c.get("outline") if c.get("outline") is not None else 3))
            self.var_tbox.set(bool(c.get("box")))
            self.var_tdur.set(round(clip_timeline_dur(c), 2))
        finally:
            self._suspend_text_apply = False

    def focus_inspector(self):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        tr = self.track_of(c["id"])
        if c.get("kind") == "text":
            self.show_tab("texte")
        elif tr in ("dessus", "effets"):
            if not self._right_shown():
                self._right_user = True
                self._set_right(True)
        elif c.get("kind") == "audio":
            self.show_tab("audio")
        else:
            self.show_tab("fx")

    def _zoom_on_unmap(self, e):
        # l'utilisateur réduit la fenêtre : on ne la re-maximise pas de force
        if e.widget is self:
            self._zoom_user_changed = True

    def _maximize_window(self):
        """Fenêtre agrandie (maximisée fenêtrée : barre de titre + barre des tâches visibles)."""
        if not getattr(self, "_want_zoomed", False) or getattr(self, "_zoom_user_changed", False):
            return
        try:
            st = str(self.state())
        except Exception:
            st = ""
        if st in ("zoomed", "iconic"):
            if st == "iconic":
                self._zoom_user_changed = True
            return
        try:
            self.state("zoomed")
        except Exception:
            try:
                self.attributes("-zoomed", True)
            except Exception:
                pass

    def _boot(self, media: List[str], project: Optional[str]):
        self.proj = normalize_project(self.proj)
        if project and os.path.isfile(project):
            self._load_project(project)
        for p in media:
            if p and os.path.isfile(p):
                self._add_path(p, push=False)
        self.refresh_bin()
        self.fit_timeline()
        self._refresh_times()
        self.show_still()
        if media:
            self.say(f"{len(media)} fichier(s) prêt(s) dans la timeline.", ok=True)

    def _add_path(self, path: str, push: bool = True, start: Optional[float] = None) -> Optional[str]:
        path = os.path.abspath(path)
        kind = kind_of(path)
        if push:
            self.push_undo()
        c = default_clip(path, kind)
        track = "video" if kind in ("video", "image") else ("musique" if kind == "audio" and self.proj["tracks"]["son"] else "son")
        if kind == "audio" and not self.proj["tracks"]["son"]:
            track = "son"
        if start is None:
            existing = self.proj["tracks"][track]
            start = max((clip_end(x) for x in existing), default=0.0)
        c["start"] = float(start)
        self.proj["tracks"][track].append(c)
        self.selected_id = c["id"]
        self.dirty = True
        self.proj["name"] = self.proj.get("name") if self.proj.get("name") not in (None, "", "Sans titre") else os.path.splitext(os.path.basename(path))[0]
        self.lbl_name.configure(text=self.proj["name"])
        return c["id"]

    def _add_clip(self, track: str, c: Dict[str, Any], push: bool = True, msg: str = "") -> str:
        if (self.proj.get("locked") or {}).get(track):
            self.say("Cette piste est verrouillée.")
            return ""
        if push:
            self.push_undo()
        self.proj["tracks"].setdefault(track, []).append(c)
        self.selected_id = c["id"]
        self.dirty = True
        self.refresh_bin()
        self._refresh_times()
        self.refresh_inspector()
        self.timeline.redraw()
        self.show_still()
        if msg:
            self.say(msg, ok=True)
        return c["id"]

    def _setup_dnd(self):
        """Glisser-déposer de fichiers dans la zone Média ou sur l'aperçu (tkinterdnd2, déjà dans la suite)."""
        self._dnd_ok = False
        try:
            import tkinterdnd2  # type: ignore
            from tkinterdnd2 import DND_FILES  # type: ignore
            req = getattr(tkinterdnd2.TkinterDnD, "_require", None) or getattr(tkinterdnd2.TkinterDnD, "require", None)
            req(self)
            targets = [self.drop]
            for name in ("bin_fr", "video"):
                if getattr(self, name, None) is not None:
                    targets.append(getattr(self, name))
            for w in targets:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop_media)
            self._dnd_ok = True
        except Exception:
            self._dnd_ok = False

    def _on_drop_media(self, event):
        data = getattr(event, "data", "") or ""
        try:
            parts = list(self.tk.splitlist(data))
        except Exception:
            parts = [data]
        exts = set(VIDEO_EXTS + AUDIO_EXTS + IMAGE_EXTS)
        added = []
        for raw in parts:
            path = (raw or "").strip().strip("{}")
            if not path or not os.path.isfile(path):
                continue
            if os.path.splitext(path)[1].lower() not in exts:
                continue
            self._add_path(path)
            added.append(os.path.basename(path))
        if added:
            self.refresh_bin()
            self._refresh_times()
            self.timeline.redraw()
            self.show_still()
            self.say("Déposé : " + ", ".join(added), ok=True)
        else:
            self.say("Dépose une vidéo, un son ou une image.")
        return getattr(event, "action", "copy")

    def add_media(self):
        types = [
            ("Médias", " ".join("*" + e for e in VIDEO_EXTS + AUDIO_EXTS + IMAGE_EXTS)),
            ("Vidéos", " ".join("*" + e for e in VIDEO_EXTS)),
            ("Audio", " ".join("*" + e for e in AUDIO_EXTS)),
            ("Images", " ".join("*" + e for e in IMAGE_EXTS)),
            ("Tous", "*.*"),
        ]
        paths = filedialog.askopenfilenames(parent=self, title="Ajouter un média — La Régie", filetypes=types)
        if not paths:
            return
        for p in paths:
            self._add_path(p)
        self.refresh_bin()
        self._refresh_times()
        self.timeline.redraw()
        self.show_still()
        self.say(f"Ajouté : {', '.join(os.path.basename(p) for p in paths)}", ok=True)

    def refresh_bin(self):
        for w in self.bin_fr.winfo_children():
            w.destroy()
        want = self.media_filter.get()
        seen = []
        icons = {"video": "🎞", "audio": "🎵", "image": "🖼"}
        for tr, clips in self.proj["tracks"].items():
            for c in clips:
                p = c.get("path") or ""
                if not p or p in seen:
                    continue
                k = c.get("kind")
                if want == "Vidéo" and k != "video":
                    continue
                if want == "Audio" and k != "audio":
                    continue
                if want == "Images" and k != "image":
                    continue
                seen.append(p)
                lab = os.path.basename(p)
                b = tk.Button(
                    self.bin_fr, text=f" {icons.get(k, '•')} " + lab[:28], anchor="w", bg=C_BTN, fg=C_FG, font=FONT_SM,
                    relief="flat", command=lambda cid=c["id"]: (self.select_clip(cid), self.seek(float(self.clip_by_id(cid)["start"]))),
                    cursor="hand2",
                )
                b.pack(fill="x", pady=1, padx=2)
                Tip(b, p)
        if not seen:
            tk.Label(self.bin_fr, text="(rien encore)", bg=C_PANEL, fg=C_DIM, font=FONT_SM).pack(anchor="w", padx=4)

    def move_clip(self, cid: str, start: float, push_undo: bool = True):
        c = self.clip_by_id(cid)
        if not c or c.get("locked"):
            return
        if push_undo:
            self.push_undo()
        c["start"] = max(0.0, float(start))
        self.dirty = True
        self._refresh_times()

    def resize_clip(self, cid: str, t_end: float):
        """Durée d'un plan en tirant son bord droit (textes, images, calques, effets ; vidéo/son = fin du découpage)."""
        c = self.clip_by_id(cid)
        if not c or c.get("locked"):
            return
        sp = float(c.get("speed") or 1) or 1.0
        st = float(c.get("start") or 0)
        new_media = max(0.3, (t_end - st) * sp)
        src_in = float(c.get("src_in") or 0)
        out = src_in + new_media
        if c.get("kind") in ("video", "audio") and c.get("path"):
            out = min(out, float(c.get("src_dur") or out))
        c["src_out"] = max(src_in + 0.3, out)
        self.dirty = True
        self._refresh_times()

    def cut_at_playhead(self):
        t = self.playhead
        target = self.clip_by_id(self.selected_id)
        if not target:
            for tr in ("video", "dessus", "son", "musique", "texte", "effets"):
                target = find_at(self.proj, tr, t)
                if target:
                    break
        if not target:
            self.say("Place la tête de lecture au milieu d'un plan, puis Couper.")
            return
        tr = self.track_of(target["id"])
        if not tr or (self.proj.get("locked") or {}).get(tr):
            self.say("Cette piste est verrouillée.")
            return
        parts = split_clip(target, t)
        if not parts:
            self.say("La tête de lecture n'est pas assez au milieu du plan.")
            return
        self.push_undo()
        clips = self.proj["tracks"][tr]
        i = next(i for i, c in enumerate(clips) if c["id"] == target["id"])
        clips[i] = parts[0]
        clips.insert(i + 1, parts[1])
        self.selected_id = parts[1]["id"]
        self.dirty = True
        self.timeline.redraw()
        self.say("Plan coupé en deux.", ok=True)

    def delete_selected(self):
        c = self.clip_by_id(self.selected_id)
        if not c:
            self.say("Choisis d'abord un plan (clic dans la timeline).")
            return
        tr = self.track_of(c["id"])
        if c.get("locked") or (self.proj.get("locked") or {}).get(tr or ""):
            self.say("Ce plan ou cette piste est verrouillé.")
            return
        self.push_undo()
        self.proj["tracks"][tr] = [x for x in self.proj["tracks"][tr] if x["id"] != c["id"]]
        self.selected_id = None
        self.refresh_inspector()
        self.dirty = True
        self.refresh_bin()
        self._refresh_times()
        self.timeline.redraw()
        self.show_still()
        self.say("Plan retiré.")

    def do_undo(self):
        nxt = self.undo.undo(self.proj)
        if not nxt:
            self.say("Rien à annuler.")
            return
        self.proj = normalize_project(nxt)
        self.selected_id = None
        self.refresh_inspector()
        self.refresh_bin()
        self._refresh_times()
        self.timeline.redraw()
        self.show_still()
        self.say("Annulé.", ok=True)

    def do_redo(self):
        nxt = self.undo.redo(self.proj)
        if not nxt:
            self.say("Rien à rétablir.")
            return
        self.proj = normalize_project(nxt)
        if not self.clip_by_id(self.selected_id):
            self.selected_id = None
        self.refresh_inspector()
        self.refresh_bin()
        self._refresh_times()
        self.timeline.redraw()
        self.show_still()
        self.say("Rétabli.", ok=True)

    def toggle_mute(self, track: str):
        self.push_undo()
        m = self.proj.setdefault("muted", {})
        m[track] = not bool(m.get(track))
        self.dirty = True
        self.timeline.redraw()
        self.say(("Piste muette." if m[track] else "Son de la piste rétabli."), ok=True)

    def _apply_clip(self, fn):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        if c.get("locked"):
            self.say("Ce plan est verrouillé.")
            return
        self.push_undo()
        fn(c)
        self.dirty = True
        self.timeline.redraw()
        self.show_still()

    def _apply_clip_volume(self):
        v = max(0, min(200, float(self.var_cvol.get())))
        self.lbl_cvol.configure(text=f"{int(v)} %")
        c = self.clip_by_id(self.selected_id)
        if c:
            c["volume"] = v / 100.0
            self.dirty = True

    def _apply_filter(self):
        self._apply_clip(lambda c: c.__setitem__("filter", self.var_filter.get()))

    def _apply_speed(self):
        sp = max(0.25, min(4.0, float(self.var_speed.get())))
        self.lbl_speed.configure(text=f"{sp:.2f} ×".replace(".", ","))
        c = self.clip_by_id(self.selected_id)
        if c and abs(float(c.get("speed") or 1) - sp) > 0.02:
            c["speed"] = sp
            self.dirty = True
            self._refresh_times()
            self.timeline.redraw()

    def _apply_fades(self):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        c["fade_in"] = float(self.var_fin.get())
        c["fade_out"] = float(self.var_fout.get())
        self.dirty = True

    def _apply_eq(self):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        c["brightness"] = float(self.var_bri.get())
        c["contrast"] = float(self.var_con.get())
        c["saturation"] = float(self.var_sat.get())
        self.dirty = True
        self._schedule_still()

    def rotate(self, add: int):
        self._apply_clip(lambda c: c.__setitem__("rotate", (int(c.get("rotate") or 0) + add) % 360))

    def flip(self, which: str):
        key = "flip_h" if which == "h" else "flip_v"
        self._apply_clip(lambda c: c.__setitem__(key, not c.get(key)))

    def set_crop(self, *args):
        if args and args[0] is None:
            self._apply_clip(lambda c: c.__setitem__("crop", None))
        elif len(args) == 4:
            self._apply_clip(lambda c: c.__setitem__("crop", [float(x) for x in args]))

    # ----- textes placés (2.0)
    def _current_text_input(self) -> str:
        try:
            return self.txt_in.get("1.0", "end-1c").strip()
        except Exception:
            return (self.var_text.get() or "").strip()

    def add_title(self):
        txt = self._current_text_input()
        if not txt:
            self.say("Écris d'abord le texte (en haut de l'onglet Texte), ou choisis un style.")
            self.show_tab("texte")
            return
        self.add_styled_text(self._text_style or "titre", text=txt)

    def apply_title(self):
        c = self.clip_by_id(self.selected_id)
        if not c or c.get("kind") != "text":
            self.say("Choisis un texte dans la piste Texte ou dans l'aperçu.")
            return
        self._text_prop_changed("all")

    def add_styled_text(self, style: str, text: Optional[str] = None, tx: Optional[float] = None, ty: Optional[float] = None,
                        start: Optional[float] = None) -> str:
        self._text_style = style
        for k, b in getattr(self, "_style_btns", {}).items():
            b.configure(bg=C_ACCENT if k == style else C_BTN, fg=C_ACCENT_FG if k == style else C_FG)
        st = next((d for k, _l, d in TEXT_STYLES if k == style), {})
        sel = self.clip_by_id(self.selected_id)
        if text is None:
            text = self._current_text_input()
            if sel is not None and sel.get("kind") == "text" and text == (sel.get("text") or "").strip():
                text = ""  # ne pas dupliquer le texte déjà choisi
            text = text or st.get("placeholder") or "Texte"
        dur = 2.0 if style == "pop" else 4.0
        c = new_text_clip(text, style, self.playhead if start is None else start, dur, tx, ty)
        cid = self._add_clip("texte", c, msg=f"Texte « {text[:30]} » ajouté. Glisse-le dans l'aperçu pour le placer.")
        if cid:
            self._load_text_controls(c)
        return cid

    def arm_place_text(self):
        self._place_armed = True
        self.show_tab("texte")
        try:
            self.video.configure(cursor="crosshair")
        except Exception:
            pass
        self.say("Clique dans l'aperçu à l'endroit du texte, puis tape-le (Entrée pour valider, Échap pour annuler).")

    def _text_prop_changed(self, what: str):
        if self._suspend_text_apply:
            return
        c = self.clip_by_id(self.selected_id)
        if not c or c.get("kind") != "text":
            return
        if c.get("locked"):
            return
        if getattr(self, "_undo_armed", None) != (c["id"], what):
            self.push_undo()
            self._undo_armed = (c["id"], what)
        if c.get("tx") is None:  # ancien titre 1.x : on le convertit en texte placé
            pos = c.get("position") or "bas"
            c["tx"], c["ty"] = 0.5, {"haut": 0.12, "centre": 0.5}.get(pos, 0.87)
            c.setdefault("font", "segoe_b")
            c.setdefault("outline", 3)
        if what in ("text", "all"):
            t = self.txt_in.get("1.0", "end-1c")
            if t.strip():
                c["text"] = t
        if what in ("font", "all"):
            lab = self.var_font.get()
            c["font"] = next((k for k, l, _f in FONTS if l == lab), c.get("font") or "segoe_b")
        if what in ("size", "all"):
            c["font_size"] = int(float(self.var_tsize.get()))
        if what in ("color", "all"):
            c["color"] = self.var_tcolor.get()
        if what in ("outline", "all"):
            c["outline"] = int(float(self.var_toutline.get()))
        if what in ("box", "all"):
            c["box"] = bool(self.var_tbox.get())
        if what in ("dur", "all"):
            try:
                d = max(0.3, float(self.var_tdur.get()))
                c["src_in"] = 0.0
                c["src_out"] = d
            except Exception:
                pass
        self.dirty = True
        self._refresh_times()
        self.timeline.redraw()
        self.draw_handles()
        self._schedule_still(220)

    def _pick_text_color(self):
        try:
            from tkinter import colorchooser
            col = colorchooser.askcolor(color=self.var_tcolor.get(), parent=self, title="Couleur du texte")[1]
        except Exception:
            col = None
        if col:
            self.var_tcolor.set(col)
            self._text_prop_changed("color")

    def _text_quick_pos(self, ty: float):
        c = self.clip_by_id(self.selected_id)
        if not c or c.get("kind") != "text":
            self.say("Choisis d'abord un texte.")
            return
        self.push_undo()
        c["tx"], c["ty"] = 0.5, float(ty)
        c.setdefault("font", "segoe_b")
        self.dirty = True
        self.show_still()

    # ----- boîte à outils
    def add_fx(self, fx: str):
        c = new_fx_clip(fx, self.playhead)
        if fx == "zoom":
            # centre sur le calque ou le texte choisi s'il y en a un, sinon au milieu
            sel = self.clip_by_id(self.selected_id)
            if sel is not None and sel.get("kind") == "text" and sel.get("tx") is not None:
                c["zx"], c["zy"] = float(sel["tx"]), float(sel["ty"])
        lab = next((l for k, l, _d, _t in FX_KINDS if k == fx), fx)
        self._add_clip("effets", c, msg=f"{lab} ajouté à {fmt_ts(self.playhead)}." + (" Déplace le cercle doré sur le détail." if fx == "zoom" else ""))
        if fx == "zoom" and not self._right_shown():
            self._right_user = True
            self._set_right(True)

    def add_sound(self, key: str):
        try:
            p = make_sound(key)
        except Exception as e:
            self.say(f"Son impossible : {e}")
            return
        c = default_clip(p, "audio")
        c["start"] = self.playhead
        c["sfx"] = True
        c["text"] = next((l for k, l, _g in SOUNDS if k == key), key)
        self._add_clip("son", c, msg=f"{c['text']} ajouté à {fmt_ts(self.playhead)}.")
        if not self.auto:
            self._play_sound_file(p)

    def _play_sound_file(self, p: str):
        fp = find_ffplay()
        if not fp:
            return
        try:
            _track_audio_proc(subprocess.Popen([fp, "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(int(self.vol_var.get())), p], **_hidden_kwargs()))
        except Exception:
            pass

    def add_overlay_file(self, path: str = ""):
        if not path:
            types = [("Images et vidéos", " ".join("*" + e for e in IMAGE_EXTS + VIDEO_EXTS)), ("Tous", "*.*")]
            path = filedialog.askopenfilename(parent=self, title="Image ou vidéo par-dessus — La Régie", filetypes=types)
        if not path:
            return ""
        c = new_overlay_clip(os.path.abspath(path), self.playhead, self.proj, "rond" if kind_of(path) == "video" else "carre")
        if c.get("kind") == "video":
            c["src_out"] = min(float(c.get("src_out") or 5), max(1.0, project_duration(self.proj) - self.playhead) if project_duration(self.proj) > 1 else float(c.get("src_out") or 5))
        cid = self._add_clip("dessus", c, msg="Calque par-dessus ajouté. Glisse-le dans l'aperçu, coin ◢ pour la taille.")
        if cid and not self._right_shown():
            self._right_user = True
            self._set_right(True)
        return cid

    # ----- inspecteur (panneau de droite)
    def refresh_inspector(self):
        fr = getattr(self, "insp", None)
        if fr is None:
            return
        for w in fr.winfo_children():
            w.destroy()
        c = self.clip_by_id(self.selected_id)
        tr = self.track_of(c["id"]) if c else None

        def lab(t, fg=C_FG):
            tk.Label(fr, text=t, bg=C_PANEL, fg=fg, font=FONT_SM, anchor="w", wraplength=200, justify="left").pack(fill="x", padx=10, pady=(4, 0))

        if not c:
            lab("Clique un calque dans l'aperçu ou un bloc dans la timeline.", C_DIM)
            return
        name = (c.get("text") or os.path.basename(c.get("path") or "") or "plan").replace("\n", " · ")
        lab(f"{name[:60]}", C_GOLD)
        lab(f"Début {fmt_ts(c.get('start'))} · durée {clip_timeline_dur(c):.1f} s", C_DIM)
        if tr == "dessus":
            v_shape = tk.StringVar(value=c.get("ov_shape") or "rond")
            row = tk.Frame(fr, bg=C_PANEL)
            row.pack(fill="x", padx=8, pady=4)
            for val, txt in (("rond", "⚪ Rond"), ("carre", "⬜ Carré")):
                tk.Radiobutton(row, text=txt, value=val, variable=v_shape, bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL,
                               font=FONT_SM, command=lambda: self._set_clip_prop("ov_shape", v_shape.get())).pack(side="left", padx=2)
            v_b = tk.BooleanVar(value=bool(c.get("ov_border", True)))
            tk.Checkbutton(fr, text="Bordure blanche", variable=v_b, bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL,
                           font=FONT_SM, anchor="w", command=lambda: self._set_clip_prop("ov_border", bool(v_b.get()))).pack(fill="x", padx=8)
            lab("Taille")
            v_w = tk.DoubleVar(value=float(c.get("ov_w") or 0.3))
            ttk.Scale(fr, from_=0.06, to=0.9, variable=v_w, command=lambda v: self._set_clip_prop("ov_w", round(float(v), 3), still=False)).pack(fill="x", padx=10)
            lab("Glisse le calque dans l'aperçu pour le déplacer ; coin ◢ ou molette pour la taille.", C_DIM)
            row2 = tk.Frame(fr, bg=C_PANEL)
            row2.pack(fill="x", padx=8, pady=4)
            for t, pos in (("↖", (0.03, 0.05)), ("↗", (None, 0.05)), ("↙", (0.03, None)), ("↘", (None, None))):
                big_btn(row2, t, lambda p=pos: self._overlay_corner(p), "Placer dans ce coin.", side="left", padx=1)
        elif tr == "effets":
            fx = c.get("fx")
            if fx == "zoom":
                lab("Force du zoom")
                v_z = tk.DoubleVar(value=float(c.get("zf") or 2.0))
                ttk.Scale(fr, from_=1.2, to=4.0, variable=v_z, command=lambda v: self._set_clip_prop("zf", round(float(v), 2), still=False)).pack(fill="x", padx=10)
                lab("Déplace le cercle doré dans l'aperçu sur le détail à montrer.", C_DIM)
            else:
                lab("Intensité")
                v_i = tk.DoubleVar(value=float(c.get("intensity") or 1.0))
                ttk.Scale(fr, from_=0.2, to=1.0, variable=v_i, command=lambda v: self._set_clip_prop("intensity", round(float(v), 2), still=False)).pack(fill="x", padx=10)
        elif c.get("kind") == "text":
            lab("Glisse le texte dans l'aperçu. Police, taille, couleur et contour : onglet Texte.", C_DIM)
            big_btn(fr, "T  Modifier le texte", lambda: self.show_tab("texte"), "Ouvre l'onglet Texte.", fill="x", padx=10, pady=4)
        else:
            lab("Plan de la piste " + (dict((k, l) for k, l, _c in TRACK_DEFS).get(tr or "", "") or "?") + ".", C_DIM)
        if self._layer_editable(c):
            self._inspector_layer_tools(fr, tr, c)
        elif c.get("kind") in ("video", "image") or tr in ("dessus", "effets") or c.get("kind") == "text":
            drow = tk.Frame(fr, bg=C_PANEL)
            drow.pack(fill="x", padx=10, pady=4)
            tk.Label(drow, text="Durée (s)", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(side="left")
            v_d = tk.DoubleVar(value=round(clip_timeline_dur(c), 2))
            sp = tk.Spinbox(drow, from_=0.3, to=3600, increment=0.5, textvariable=v_d, width=6, font=FONT_SM,
                            command=lambda: self._set_clip_dur(v_d))
            sp.pack(side="left", padx=6)
            sp.bind("<Return>", lambda e: self._set_clip_dur(v_d))

    def _set_clip_prop(self, key: str, val: Any, still: bool = True):
        c = self.clip_by_id(self.selected_id)
        if not c or c.get("locked"):
            return
        if getattr(self, "_undo_armed", None) != (c["id"], key):
            self.push_undo()
            self._undo_armed = (c["id"], key)
        c[key] = val
        self.dirty = True
        self.draw_handles()
        if still:
            self.show_still()
        else:
            self._schedule_still(250)

    def _set_clip_dur(self, var):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        try:
            d = max(0.3, float(var.get()))
        except Exception:
            return
        self.push_undo()
        self.resize_clip(c["id"], float(c["start"]) + d)
        self.timeline.redraw()
        self.show_still()

    def _overlay_corner(self, pos):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        W, H = int(self.proj["width"]), int(self.proj["height"])
        ow, oh, bw = Composer.overlay_size(c, W, H)
        fw, fh = (ow + 2 * bw) / W, (oh + 2 * bw) / H
        x = pos[0] if pos[0] is not None else max(0.0, 1 - fw - 0.03)
        y = pos[1] if pos[1] is not None else max(0.0, 1 - fh - 0.05)
        self.push_undo()
        c["ov_x"], c["ov_y"] = round(x, 4), round(y, 4)
        self.dirty = True
        self.show_still()

    # ----- vernis édition : taille, centrage, début (t635u)
    LAYER_SIZE_MIN_FONT = 16
    LAYER_SIZE_MAX_FONT = 220
    LAYER_SIZE_MIN_OV = 0.08
    LAYER_SIZE_MAX_OV = 0.95

    def _layer_editable(self, c) -> Optional[str]:
        if not c:
            return None
        tr = self.track_of(c["id"])
        if tr == "dessus" or (tr == "texte" and c.get("kind") == "text"):
            return tr
        return None

    def _layer_size_label(self, tr: str, c: Dict[str, Any]) -> str:
        if tr == "dessus":
            return f"{int(round(float(c.get('ov_w') or 0.3) * 100))} %"
        return f"{int(c.get('font_size') or 52)} px"

    def _apply_layer_scale(self, c: Dict[str, Any], tr: str, k: float, orig: Optional[Dict[str, Any]] = None) -> None:
        o = orig or c
        if tr == "dessus":
            c["ov_w"] = round(_clamp(float(o.get("ov_w") or 0.3) * k, self.LAYER_SIZE_MIN_OV, self.LAYER_SIZE_MAX_OV), 4)
        elif tr == "texte":
            c["font_size"] = int(round(_clamp(float(o.get("font_size") or 52) * k, self.LAYER_SIZE_MIN_FONT, self.LAYER_SIZE_MAX_FONT)))

    def _after_layer_edit(self, c: Dict[str, Any], tr: str, refresh: bool = True) -> None:
        self.dirty = True
        if tr == "texte":
            try:
                self._load_text_controls(c)
            except Exception:
                pass
        if refresh:
            self.refresh_inspector()
        self.timeline.redraw()
        self.show_still()
        self.draw_handles()

    def layer_size_step(self, direction: int) -> None:
        """Boutons ➖ Plus petit / ➕ Plus grand du panneau « Calque choisi »."""
        c = self.clip_by_id(self.selected_id)
        tr = self._layer_editable(c)
        if not tr:
            self.say("Choisis d'abord un texte ou un élément par-dessus.")
            return
        if c.get("locked") or (self.proj.get("locked") or {}).get(tr):
            self.say("Ce calque ou cette piste est verrouillé.")
            return
        k = 1.10 if direction > 0 else 1 / 1.10
        before = self._layer_size_label(tr, c)
        self.push_undo()
        if tr == "texte":
            fs = int(c.get("font_size") or 52)
            new = int(round(fs * k))
            if new == fs:
                new = fs + (1 if direction > 0 else -1)
            c["font_size"] = int(_clamp(new, self.LAYER_SIZE_MIN_FONT, self.LAYER_SIZE_MAX_FONT))
        else:
            self._apply_layer_scale(c, tr, k)
        self._after_layer_edit(c, tr)
        after = self._layer_size_label(tr, c)
        if before == after:
            self.say(f"Taille {'maximale' if direction > 0 else 'minimale'} atteinte ({after}).")
        else:
            self.say(f"Taille du calque : {after}", ok=True)

    def layer_center(self) -> None:
        """Bouton 🎯 Centrer : place l'élément au centre de l'image."""
        c = self.clip_by_id(self.selected_id)
        tr = self._layer_editable(c)
        if not tr:
            return
        if c.get("locked") or (self.proj.get("locked") or {}).get(tr):
            self.say("Ce calque ou cette piste est verrouillé.")
            return
        self.push_undo()
        if tr == "dessus":
            W, H = int(self.proj["width"]), int(self.proj["height"])
            ow, oh, bw = Composer.overlay_size(c, W, H)
            c["ov_x"] = round(max(0.0, (W - ow - 2 * bw) / (2.0 * W)), 4)
            c["ov_y"] = round(max(0.0, (H - oh - 2 * bw) / (2.0 * H)), 4)
        else:
            c["tx"], c["ty"] = 0.5, 0.5
        self._after_layer_edit(c, tr)
        self.say("Calque centré dans l'image.", ok=True)

    def _set_clip_start(self, var) -> None:
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        try:
            st = max(0.0, float(str(var.get()).replace(",", ".")))
        except Exception:
            return
        if abs(st - float(c.get("start") or 0)) < 1e-6:
            return
        self.push_undo()
        c["start"] = round(st, 3)
        self.dirty = True
        self._refresh_times()
        self.timeline.redraw()
        self.show_still()

    def _stage_wheel(self, e):
        """Molette sur la scène : au-dessus du calque choisi (ou Ctrl+molette), agrandit / rétrécit en douceur."""
        if self.playing:
            return None
        c = self.clip_by_id(self.selected_id)
        tr = self._layer_editable(c)
        if not tr or not e.delta:
            return None
        bb = self._layer_box(tr, c)
        if not bb:
            return None
        ctrl = bool(getattr(e, "state", 0) & 0x4)
        m = 14
        if not ctrl and not (bb[0] - m <= e.x <= bb[2] + m and bb[1] - m <= e.y <= bb[3] + m):
            return None
        if c.get("locked") or (self.proj.get("locked") or {}).get(tr):
            return "break"
        steps = e.delta / 120.0
        k = 1.05 ** steps
        if getattr(self, "_wheel_undo_id", None) != c["id"] or time.monotonic() - getattr(self, "_wheel_undo_t", 0) > 1.2:
            self.push_undo()
            self._wheel_undo_id = c["id"]
        self._wheel_undo_t = time.monotonic()
        self._apply_layer_scale(c, tr, k)
        self.dirty = True
        if tr == "texte":
            try:
                self._load_text_controls(c)
            except Exception:
                pass
        self.draw_handles()
        self._schedule_still(140)
        self.say(f"Taille du calque : {self._layer_size_label(tr, c)} (molette)")
        if getattr(self, "_wheel_insp_job", None):
            try:
                self.after_cancel(self._wheel_insp_job)
            except Exception:
                pass
        self._wheel_insp_job = self.after(700, self.refresh_inspector)
        return "break"

    def _inspector_layer_tools(self, fr, tr: str, c: Dict[str, Any]) -> None:
        """Panneau « Calque choisi » : taille −/+, centrer, début, durée, supprimer."""
        tk.Label(fr, text="Taille", bg=C_PANEL, fg=C_FG, font=FONT_SM, anchor="w").pack(fill="x", padx=10, pady=(8, 0))
        row = tk.Frame(fr, bg=C_PANEL)
        row.pack(fill="x", padx=8, pady=2)
        b1 = tk.Button(row, text="➖", command=lambda: self.layer_size_step(-1), bg=C_BTN, fg=C_BTN_FG, activebackground=C_ACCENT,
                       font=("Segoe UI", 14, "bold"), relief="raised", bd=1, width=3, cursor="hand2", takefocus=0)
        b1.pack(side="left", padx=2)
        Tip(b1, "Plus petit : rétrécit ce calque.")
        tk.Label(row, text=self._layer_size_label(tr, c), bg="#102038", fg=C_GOLD, font=("Segoe UI", 12, "bold"),
                 width=7, pady=3).pack(side="left", padx=2, fill="x", expand=True)
        b2 = tk.Button(row, text="➕", command=lambda: self.layer_size_step(1), bg=C_BTN, fg=C_BTN_FG, activebackground=C_ACCENT,
                       font=("Segoe UI", 14, "bold"), relief="raised", bd=1, width=3, cursor="hand2", takefocus=0)
        b2.pack(side="left", padx=2)
        Tip(b2, "Plus grand : agrandit ce calque.")
        tk.Label(fr, text="Sur l'aperçu : glisse le calque pour le déplacer, tire le coin doré ◢ ou tourne la molette pour la taille.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, anchor="w", wraplength=200, justify="left").pack(fill="x", padx=10)
        big_btn(fr, "🎯  Centrer", self.layer_center, "Place ce calque pile au centre de l'image.", fill="x", padx=10, pady=3)
        trow = tk.Frame(fr, bg=C_PANEL)
        trow.pack(fill="x", padx=10, pady=(6, 2))
        tk.Label(trow, text="Début (s)", bg=C_PANEL, fg=C_FG, font=FONT_SM, width=9, anchor="w").grid(row=0, column=0, sticky="w", pady=1)
        v_s = tk.DoubleVar(value=round(float(c.get("start") or 0), 2))
        sps = tk.Spinbox(trow, from_=0.0, to=36000, increment=0.5, textvariable=v_s, width=6, font=FONT_SM,
                         command=lambda: self._set_clip_start(v_s))
        sps.grid(row=0, column=1, sticky="w", padx=4)
        sps.bind("<Return>", lambda e: self._set_clip_start(v_s))
        sps.bind("<FocusOut>", lambda e: self._set_clip_start(v_s))
        tk.Label(trow, text="Durée (s)", bg=C_PANEL, fg=C_FG, font=FONT_SM, width=9, anchor="w").grid(row=1, column=0, sticky="w", pady=1)
        v_d = tk.DoubleVar(value=round(clip_timeline_dur(c), 2))
        spd = tk.Spinbox(trow, from_=0.3, to=3600, increment=0.5, textvariable=v_d, width=6, font=FONT_SM,
                         command=lambda: self._set_clip_dur(v_d))
        spd.grid(row=1, column=1, sticky="w", padx=4)
        spd.bind("<Return>", lambda e: self._set_clip_dur(v_d))
        big_btn(fr, "🗑  Supprimer ce calque", self.delete_selected, "Enlève ce calque de la vidéo (Ctrl+Z pour annuler).", fill="x", padx=10, pady=3)

    # ----- aperçu interactif : poignées, déplacer, redimensionner, placer un texte
    def _active_layers(self) -> List[Tuple[str, Dict[str, Any]]]:
        t = self.playhead
        out: List[Tuple[str, Dict[str, Any]]] = []
        for tr in ("dessus", "texte"):
            for c in self.proj["tracks"].get(tr) or []:
                if float(c["start"]) - 1e-3 <= t < clip_end(c) - 1e-6:
                    out.append((tr, c))
        sel = self.clip_by_id(self.selected_id)
        if sel is not None and sel.get("fx") == "zoom":
            out.append(("effets", sel))
        return out

    def _layer_box(self, tr: str, c: Dict[str, Any]) -> Optional[Tuple[float, float, float, float]]:
        """Rectangle (écran) du calque dans l'aperçu."""
        x0, y0, pw, ph = self.video.rect
        if pw < 4 or ph < 4:
            return None
        W, H = int(self.proj["width"]), int(self.proj["height"])
        if tr == "dessus":
            ow, oh, bw = Composer.overlay_size(c, pw, ph)
            ox = x0 + float(c.get("ov_x") or 0) * pw
            oy = y0 + float(c.get("ov_y") or 0) * ph
            return ox, oy, ox + ow + 2 * bw, oy + oh + 2 * bw
        if tr == "effets":
            cx, cy = x0 + float(c.get("zx", 0.5)) * pw, y0 + float(c.get("zy", 0.5)) * ph
            r = max(14, min(pw, ph) / (2 * max(1.2, float(c.get("zf") or 2))))
            return cx - r, cy - r, cx + r, cy + r
        text = c.get("text") or ""
        if c.get("tx") is None:
            size = max(6, int(round(int(c.get("font_size") or 52) * min(pw, ph) / 1080.0)))
            tw, th = measure_text(text, "segoe", size)
            pos = c.get("position") or "bas"
            ty = ph * 0.08 if pos == "haut" else ((ph - th) / 2 if pos == "centre" else ph * 0.82)
            return x0 + (pw - tw) / 2, y0 + ty, x0 + (pw + tw) / 2, y0 + ty + th
        if _graphic_text_style(c):
            try:
                _p, gw, gh, bx, by = render_graphic_text_png(c, max(160, int(pw)), max(90, int(ph)))
                return x0 + bx, y0 + by, x0 + bx + gw, y0 + by + gh
            except Exception:
                pass
        size = fit_text_size(c, pw, ph)
        tw, th = measure_text(text, c.get("font"), size)
        x = _clamp(float(c["tx"]) * pw - tw / 2, 0, max(0, pw - tw))
        y = _clamp(float(c["ty"]) * ph - th / 2, 0, max(0, ph - th))
        pad = max(2, int(round(18 * min(pw, ph) / 1080.0))) if c.get("box") else 2
        return x0 + x - pad, y0 + y - pad, x0 + x + tw + pad, y0 + y + th + pad

    def draw_handles(self):
        v = getattr(self, "video", None)
        if v is None:
            return
        v.delete("ui")
        if self.playing or self._live:
            return
        for tr, c in self._active_layers():
            bb = self._layer_box(tr, c)
            if not bb:
                continue
            sel = c.get("id") == self.selected_id
            col = C_HANDLE if sel else "#9fb6cc"
            if tr == "effets":
                v.create_oval(*bb, outline=C_HANDLE, width=2, dash=(5, 3), tags="ui")
                v.create_text((bb[0] + bb[2]) / 2, bb[1] - 8, text="🔍 zoom", fill=C_HANDLE, font=FONT_SM, tags="ui")
                continue
            if sel:
                # cadre de sélection accentué : halo bleu clair + pointillé doré
                v.create_rectangle(bb[0] - 2, bb[1] - 2, bb[2] + 2, bb[3] + 2, outline=C_HI, width=4, tags="ui")
                v.create_rectangle(*bb, outline=C_HANDLE, width=2, dash=(6, 3), tags="ui")
                x2, y2 = bb[2], bb[3]
                g = max(8, int(round(9 * min(getattr(self, "_dpi_scale", 1.0), 1.5))))
                v.create_rectangle(x2 - g, y2 - g, x2 + g, y2 + g, fill=C_HANDLE, outline="#ffffff", width=2, tags=("ui", "grip"))
                v.create_line(x2 - g + 4, y2 + g - 4, x2 + g - 4, y2 - g + 4, fill="#031018", width=2, tags="ui")
                v.create_line(x2 + 1, y2 + g - 4, x2 + g - 4, y2 + 1, fill="#031018", width=2, tags="ui")
            else:
                v.create_rectangle(*bb, outline=col, width=1, dash=(5, 3), tags="ui")

    def _hit_layer(self, x: int, y: int) -> Tuple[Optional[str], Optional[Dict[str, Any]], str]:
        sel = self.clip_by_id(self.selected_id)
        layers = self._active_layers()
        # la poignée de taille du calque choisi en priorité
        if sel is not None:
            for tr, c in layers:
                if c is sel and tr != "effets":
                    bb = self._layer_box(tr, c)
                    # petite poignée sur un petit calque : le centre reste pour déplacer
                    tol = min(13.0, max(5.0, (bb[2] - bb[0]) / 3), max(5.0, (bb[3] - bb[1]) / 3)) if bb else 0
                    if bb and abs(x - bb[2]) <= tol and abs(y - bb[3]) <= tol:
                        return tr, c, "resize"
        for tr, c in reversed(layers):
            bb = self._layer_box(tr, c)
            if bb and bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]:
                return tr, c, "move"
        return None, None, ""

    def _stage_hover(self, e):
        if self.playing or self._stage_drag:
            return
        tr, c, mode = self._hit_layer(e.x, e.y)
        cur = "crosshair" if getattr(self, "_place_armed", False) else (("size_nw_se" if IS_WIN else "bottom_right_corner") if mode == "resize" else ("fleur" if mode == "move" else "arrow"))
        try:
            if str(self.video.cget("cursor")) != cur:
                self.video.configure(cursor=cur)
        except Exception:
            pass

    def _to_norm(self, x: float, y: float) -> Tuple[float, float]:
        x0, y0, pw, ph = self.video.rect
        return (x - x0) / max(1, pw), (y - y0) / max(1, ph)

    def _stage_down(self, e):
        self._commit_inline()
        if self.playing:
            self.pause_preview()
            return
        if getattr(self, "_place_armed", False):
            self._place_armed = False
            self._stage_place_text(e.x, e.y)
            return
        tr, c, mode = self._hit_layer(e.x, e.y)
        if not c:
            if self.selected_id and self.track_of(self.selected_id) in ("dessus", "texte", "effets"):
                self.select_clip(None)
            return
        if c.get("id") != self.selected_id:
            self.select_clip(c["id"])
            if c.get("kind") == "text":
                self.show_tab("texte")
        bb = self._layer_box(tr, c)
        self._stage_drag = {"tr": tr, "id": c["id"], "mode": mode, "x": e.x, "y": e.y, "bb": bb, "pushed": False,
                            "orig": {k: c.get(k) for k in ("ov_x", "ov_y", "ov_w", "tx", "ty", "font_size", "zx", "zy")}}

    def _stage_move(self, e):
        d = self._stage_drag
        if not d:
            return
        c = self.clip_by_id(d["id"])
        if not c or c.get("locked"):
            return
        dx, dy = e.x - d["x"], e.y - d["y"]
        if not d["pushed"]:
            if abs(dx) + abs(dy) < 3:
                return
            self.push_undo()
            d["pushed"] = True
        x0, y0, pw, ph = self.video.rect
        o = d["orig"]
        sx, sy = False, False
        if d["mode"] == "move":
            if d["tr"] == "dessus":
                nx = _clamp(float(o["ov_x"] or 0) + dx / pw, -0.5, 1.0)
                ny = _clamp(float(o["ov_y"] or 0) + dy / ph, -0.5, 1.0)
                ow, oh, bw = Composer.overlay_size(c, pw, ph)
                cx = nx + (ow + 2 * bw) / (2.0 * max(1, pw))
                cy = ny + (oh + 2 * bw) / (2.0 * max(1, ph))
                if abs(cx - 0.5) < 0.018:
                    nx = 0.5 - (ow + 2 * bw) / (2.0 * max(1, pw))
                    sx = True
                if abs(cy - 0.5) < 0.018:
                    ny = 0.5 - (oh + 2 * bw) / (2.0 * max(1, ph))
                    sy = True
                c["ov_x"], c["ov_y"] = round(nx, 4), round(ny, 4)
            elif d["tr"] == "effets":
                nx = _clamp(float(o["zx"] if o["zx"] is not None else 0.5) + dx / pw, 0, 1)
                ny = _clamp(float(o["zy"] if o["zy"] is not None else 0.5) + dy / ph, 0, 1)
                if abs(nx - 0.5) < 0.018:
                    nx, sx = 0.5, True
                if abs(ny - 0.5) < 0.018:
                    ny, sy = 0.5, True
                c["zx"], c["zy"] = round(nx, 4), round(ny, 4)
            else:
                if o["tx"] is None:
                    bb = d["bb"]
                    o["tx"], o["ty"] = ((bb[0] + bb[2]) / 2 - x0) / pw, ((bb[1] + bb[3]) / 2 - y0) / ph
                    c.setdefault("font", "segoe")
                    c.setdefault("outline", 3)
                nx = _clamp(float(o["tx"]) + dx / pw, 0, 1)
                ny = _clamp(float(o["ty"]) + dy / ph, 0, 1)
                if abs(nx - 0.5) < 0.018:
                    nx, sx = 0.5, True
                if abs(ny - 0.5) < 0.018:
                    ny, sy = 0.5, True
                c["tx"], c["ty"] = round(nx, 4), round(ny, 4)
            self._snap_guides = (sx, sy)
        else:  # taille
            bb = d["bb"]
            w0 = max(8.0, bb[2] - bb[0])
            h0 = max(8.0, bb[3] - bb[1])
            # diagonale du coin : tirer vers le bas-droite agrandit, vers le haut-gauche rétrécit
            k = max(0.1, 1.0 + (dx / w0 + dy / h0) / 2.0)
            if d["tr"] in ("dessus", "texte"):
                self._apply_layer_scale(c, d["tr"], k, o)
        self.draw_handles()
        self._live_ghost(d["tr"], c)
        if d["mode"] != "move" and d["tr"] in ("dessus", "texte"):
            self._schedule_still(110)  # taille visible en temps réel pendant le glisser

    def _live_ghost(self, tr: str, c: Dict[str, Any]):
        """Pendant le glisser : un aperçu léger (cadre + texte) suit la souris, l'image complète vient au relâchement."""
        bb = self._layer_box(tr, c)
        if not bb:
            return
        v = self.video
        x0, y0, pw, ph = v.rect
        sx, sy = getattr(self, "_snap_guides", (False, False))
        if sx:
            v.create_line(x0 + pw / 2, y0, x0 + pw / 2, y0 + ph, fill=C_HI, width=1, dash=(6, 4), tags="ui")
        if sy:
            v.create_line(x0, y0 + ph / 2, x0 + pw, y0 + ph / 2, fill=C_HI, width=1, dash=(6, 4), tags="ui")
        if tr == "texte":
            x0, y0, pw, ph = v.rect
            size = max(6, fit_text_size(c, pw, ph) if c.get("tx") is not None else 12)
            v.create_text((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2, text=c.get("text") or "", fill=c.get("color") or "#fff",
                          font=("Segoe UI", -max(6, int(size)), "bold"), justify="center", tags="ui")
        elif tr == "dessus":
            if (c.get("ov_shape") or "rond") == "rond":
                v.create_oval(*bb, outline="#ffffff", width=2, tags="ui")

    def _stage_up(self, e):
        d = self._stage_drag
        self._stage_drag = None
        self._snap_guides = (False, False)
        if d and d["pushed"]:
            self.dirty = True
            self.refresh_inspector()
            if d["tr"] == "texte":
                c = self.clip_by_id(d["id"])
                if c:
                    self._load_text_controls(c)
            self.show_still()

    def _stage_dbl(self, e):
        tr, c, _mode = self._hit_layer(e.x, e.y)
        if c is not None and tr == "texte":
            self._inline_edit(c)
        elif c is None:
            self._stage_place_text(e.x, e.y)

    def _stage_place_text(self, x: int, y: int):
        x0, y0, pw, ph = self.video.rect
        if not (x0 <= x <= x0 + pw and y0 <= y <= y0 + ph):
            self.say("Clique à l'intérieur de l'image pour placer le texte.")
            return
        nx, ny = self._to_norm(x, y)
        self._inline_new = (round(nx, 4), round(ny, 4))
        self._open_inline(x, y, "")

    def _open_inline(self, x: int, y: int, text: str, cid: Optional[str] = None):
        self._commit_inline()
        e = tk.Entry(self.video, font=("Segoe UI", 16, "bold"), bg="#102038", fg="#ffffff", insertbackground="#ffffff",
                     relief="solid", bd=1, width=24, justify="center")
        e.insert(0, text)
        wid = self.video.create_window(x, y, window=e, tags="inline")
        self._inline = (e, wid, cid)
        e.focus_set()
        e.select_range(0, "end")
        e.bind("<Return>", lambda ev: (self._commit_inline(), "break")[1])
        e.bind("<Escape>", lambda ev: (self._cancel_inline(), "break")[1])
        try:
            self.video.configure(cursor="arrow")
        except Exception:
            pass
        self.say("Tape ton texte puis Entrée. (Échap pour annuler)")

    def _inline_edit(self, c: Dict[str, Any]):
        bb = self._layer_box("texte", c)
        if not bb:
            return
        self._inline_new = None
        self._open_inline(int((bb[0] + bb[2]) / 2), int((bb[1] + bb[3]) / 2), (c.get("text") or "").replace("\n", " / "), c["id"])

    def _cancel_inline(self):
        if self._inline:
            e, wid, _cid = self._inline
            self._inline = None
            try:
                self.video.delete(wid)
                e.destroy()
            except Exception:
                pass
        self.say("Texte annulé.")

    def _commit_inline(self):
        if not self._inline:
            return
        e, wid, cid = self._inline
        self._inline = None
        try:
            txt = e.get().strip().replace(" / ", "\n")
            self.video.delete(wid)
            e.destroy()
        except Exception:
            return
        if not txt:
            return
        if cid:
            c = self.clip_by_id(cid)
            if c:
                self.push_undo()
                c["text"] = txt
                self.dirty = True
                self._load_text_controls(c)
                self.show_still()
            return
        pos = getattr(self, "_inline_new", None) or (0.5, 0.5)
        self.add_styled_text(self._text_style or "titre", text=txt, tx=pos[0], ty=pos[1])
        self._inline_new = None

    # ----- cartes de lien et collage intelligent (2.1)
    def open_link_card_dialog(self, url: str = "", auto_fetch: bool = False):
        """Dialogue « Carte de lien » : aperçu public du lien → carte visuelle → piste Par-dessus."""
        old = getattr(self, "_link_dlg", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.lift()
                    if url:
                        old._lc_set_url(url, auto_fetch)
                    return old
            except Exception:
                pass
        win = tk.Toplevel(self)
        win.title("🔗 Carte de lien — La Régie")
        win.configure(bg=C_PANEL)
        win.transient(self)
        self._link_dlg = win
        self._active_dialog = win
        st: Dict[str, Any] = {"image": "", "busy": False, "q": queue.Queue(), "photo": None, "job": None, "site": "article", "anim": None}

        tk.Label(win, text="🔗  Carte de lien", bg=C_PANEL, fg=C_HI, font=FONT_TITLE, anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        tk.Label(win, text="Colle un lien (YouTube, X, Odysee, Wikipédia, article…) : La Régie lit seulement l'aperçu public de la page "
                           "et fabrique une jolie carte que tu poses par-dessus ta vidéo.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=900, justify="left", anchor="w").pack(fill="x", padx=16, pady=(0, 6))

        top = tk.Frame(win, bg=C_PANEL)
        top.pack(fill="x", padx=16)
        tk.Label(top, text="Lien :", bg=C_PANEL, fg=C_FG, font=FONT_UI).pack(side="left", padx=(0, 6))
        v_url = tk.StringVar(value=url or "")
        e_url = tk.Entry(top, textvariable=v_url, font=("Segoe UI", 11), bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat")
        e_url.pack(side="left", fill="x", expand=True, ipady=5)
        b_fetch = big_btn(top, "🔎 Récupérer l'aperçu", lambda: _fetch(), "Lit l'aperçu public de la page (titre, texte, image). Rien n'est envoyé d'autre.", accent=True, side="left", padx=(8, 0))
        e_url.bind("<Return>", lambda ev: (_fetch(), "break")[1])

        pbar = ttk.Progressbar(win, mode="indeterminate")
        lbl_msg = tk.Label(win, text="Colle un lien puis clique « 🔎 Récupérer l'aperçu ».", bg=C_PANEL, fg=C_DIM, font=FONT_SM,
                           wraplength=900, justify="left", anchor="w")
        lbl_msg.pack(fill="x", padx=16, pady=(4, 2))

        body = tk.Frame(win, bg=C_PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(4, 4))
        left = tk.Frame(body, bg=C_PANEL)
        left.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="Aperçu de la carte (mis à jour en direct)", bg=C_PANEL, fg=C_DIM, font=FONT_SM, anchor="w").pack(fill="x")
        prev = tk.Label(left, bg="#040812", fg=C_DIM, text="La carte apparaîtra ici")
        prev.pack(fill="both", expand=True, pady=(2, 4))

        right = tk.Frame(body, bg=C_BAR, padx=12, pady=8)
        right.pack(side="right", fill="y", padx=(12, 0))

        def lab(text):
            tk.Label(right, text=text, bg=C_BAR, fg=C_GOLD, font=FONT_SM, anchor="w").pack(fill="x", pady=(6, 1))

        def entry(var):
            e = tk.Entry(right, textvariable=var, font=FONT_SM, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat", width=40)
            e.pack(fill="x", ipady=3)
            return e

        lab("Site / badge")
        v_badge = tk.StringVar(value="")
        entry(v_badge)
        lab("Titre")
        t_title = tk.Text(right, height=2, font=FONT_SM, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat", wrap="word", width=40)
        t_title.pack(fill="x")
        lab("Extrait / citation")
        t_exc = tk.Text(right, height=4, font=FONT_SM, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat", wrap="word", width=40)
        t_exc.pack(fill="x")
        lab("Auteur / domaine")
        v_author = tk.StringVar(value="")
        entry(v_author)
        lab("Image d'aperçu")
        lbl_img = tk.Label(right, text="(aucune image)", bg=C_BAR, fg=C_DIM, font=FONT_SM, anchor="w")
        lbl_img.pack(fill="x")
        ri = tk.Frame(right, bg=C_BAR)
        ri.pack(fill="x", pady=2)
        big_btn(ri, "📋 Coller une capture", lambda: _paste_img(), "Prend l'image du presse-papiers (capture d'écran) comme miniature.", side="left", padx=2)
        big_btn(ri, "🖼 Choisir image", lambda: _pick_img(), "Choisir une image sur ton PC.", side="left", padx=2)
        big_btn(ri, "✕", lambda: _set_img(""), "Retirer l'image.", side="left", padx=2)
        lab("Style de la carte")
        v_theme = tk.StringVar(value="sombre")
        rt = tk.Frame(right, bg=C_BAR)
        rt.pack(fill="x")
        for val, txt in (("sombre", "🌙 Fond sombre"), ("clair", "☀ Fond clair")):
            tk.Radiobutton(rt, text=txt, value=val, variable=v_theme, command=lambda: _schedule(), bg=C_BAR, fg=C_FG,
                           selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM).pack(side="left", padx=(0, 8))
        ro = tk.Frame(right, bg=C_BAR)
        ro.pack(fill="x", pady=(8, 2))
        tk.Label(ro, text="Durée (s) :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left")
        v_dur = tk.StringVar(value="5")
        tk.Spinbox(ro, from_=0.5, to=600.0, increment=0.5, textvariable=v_dur, width=5, font=FONT_SM).pack(side="left", padx=(4, 10))
        tk.Label(ro, text="Moment (s) :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left")
        v_at = tk.StringVar(value=f"{self.playhead:.1f}")
        tk.Spinbox(ro, from_=0.0, to=36000.0, increment=0.5, textvariable=v_at, width=6, font=FONT_SM).pack(side="left", padx=4)
        v_src = tk.BooleanVar(value=True)
        tk.Checkbutton(right, text="Ajouter aussi l'Encadré Source", variable=v_src, bg=C_BAR, fg=C_FG, selectcolor=C_BTN,
                       activebackground=C_BAR, font=FONT_SM, anchor="w").pack(fill="x", pady=(2, 0))

        bot = tk.Frame(win, bg=C_PANEL)
        bot.pack(fill="x", padx=16, pady=(4, 12))
        big_btn(bot, "✕ Annuler", lambda: _close(), "Fermer sans ajouter.", side="right", padx=4)
        b_add = big_btn(bot, "➕ Ajouter dans ma vidéo", lambda: _add(), "Enregistre la carte (Documents\\Padawan\\Regie\\cartes) et la pose sur la piste Par-dessus.", gold=True, side="right", padx=4)

        # ----- logique
        def _fields():
            return dict(badge=v_badge.get().strip(), title=t_title.get("1.0", "end").strip(), excerpt=t_exc.get("1.0", "end").strip(),
                        author=v_author.get().strip(), image=st["image"], theme=v_theme.get(), site=st["site"],
                        domain=link_domain(v_url.get()) if v_url.get().strip() else "")

        def _render():
            f = _fields()
            return render_link_card(f["badge"], f["title"], f["excerpt"], f["author"], f["domain"], f["image"], f["theme"], f["site"])

        def _schedule(*_a):
            if st["job"]:
                try:
                    win.after_cancel(st["job"])
                except Exception:
                    pass
            st["job"] = win.after(180, _update_preview)

        def _update_preview():
            st["job"] = None
            if not win.winfo_exists() or not HAS_PIL or ImageTk is None:
                return
            try:
                im = _render()
            except Exception as e:
                prev.configure(text=f"Aperçu impossible : {e}", image="")
                return
            win.update_idletasks()
            aw = max(260, prev.winfo_width() - 16)
            ah = max(160, prev.winfo_height() - 16)
            sc = min(aw / im.width, ah / im.height, 1.0)
            show = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.LANCZOS)
            bgim = Image.new("RGBA", show.size, (4, 8, 18, 255))
            bgim.alpha_composite(show)
            st["photo"] = ImageTk.PhotoImage(bgim.convert("RGB"))
            prev.configure(image=st["photo"], text="")

        def _set_img(path: str):
            st["image"] = path or ""
            lbl_img.configure(text=os.path.basename(path) if path else "(aucune image)", fg=C_FG if path else C_DIM)
            _schedule()

        def _paste_img():
            img, _u = clipboard_image_or_url(None)
            if img is None:
                lbl_msg.configure(text="Le presse-papiers ne contient pas d'image. Fais une capture (touche Impr. écran ou Win+Maj+S), puis réessaie.", fg=C_WARN)
                return
            try:
                _set_img(save_clipboard_image(img, "capture_carte"))
                lbl_msg.configure(text="✓ Capture collée comme image d'aperçu.", fg=C_OK)
            except Exception as e:
                lbl_msg.configure(text=f"Impossible d'utiliser cette image : {e}", fg=C_WARN)

        def _pick_img():
            p = filedialog.askopenfilename(parent=win, title="Image d'aperçu — Carte de lien",
                                           filetypes=[("Images", " ".join("*" + e for e in IMAGE_EXTS)), ("Tous", "*.*")])
            if p:
                _set_img(os.path.abspath(p))

        def _fetch():
            u = v_url.get().strip()
            if not u or st["busy"]:
                if not u:
                    lbl_msg.configure(text="Colle d'abord un lien (https://…).", fg=C_WARN)
                return
            st["busy"] = True
            site = detect_link_site(u)
            st["site"] = site
            if not v_badge.get().strip() or v_badge.get().strip() in [v[0] for v in LINK_SITES.values()] + ["Lien"]:
                v_badge.set(LINK_SITES.get(site, LINK_SITES["article"])[0])
            lbl_msg.configure(text="Je lis l'aperçu public de la page…", fg=C_HI)
            pbar.pack(fill="x", padx=16, pady=(0, 2), before=lbl_msg)
            pbar.start(12)
            b_fetch.configure(state="disabled")

            def work():
                try:
                    r = fetch_link_preview(u, timeout=8.0)
                except Exception as e:
                    r = {"ok": False, "message": LINK_OFFLINE_MSG + f" ({e})", "site": site}
                st["q"].put(r)

            threading.Thread(target=work, daemon=True).start()
            win.after(80, _poll)

        def _poll():
            if not win.winfo_exists():
                return
            try:
                r = st["q"].get_nowait()
            except queue.Empty:
                win.after(80, _poll)
                return
            st["busy"] = False
            pbar.stop()
            pbar.pack_forget()
            b_fetch.configure(state="normal")
            st["site"] = r.get("site") or st["site"]
            if r.get("badge"):
                v_badge.set(r["badge"])
            if r.get("ok"):
                if r.get("title"):
                    t_title.delete("1.0", "end")
                    t_title.insert("1.0", r["title"])
                if r.get("excerpt"):
                    t_exc.delete("1.0", "end")
                    t_exc.insert("1.0", r["excerpt"])
                if r.get("author"):
                    v_author.set(r["author"])
                if r.get("image"):
                    _set_img(r["image"])
                lbl_msg.configure(text="✓ " + (r.get("message") or "Aperçu récupéré !"), fg=C_OK)
            else:
                if not v_author.get().strip():
                    v_author.set(r.get("domain") or link_domain(v_url.get()))
                lbl_msg.configure(text=r.get("message") or LINK_BLOCKED_MSG, fg=C_WARN)
            _schedule()

        def _add():
            if not HAS_PIL:
                lbl_msg.configure(text="Pillow est nécessaire pour fabriquer la carte.", fg=C_WARN)
                return
            try:
                dur = max(0.5, float(str(v_dur.get()).replace(",", ".")))
            except Exception:
                dur = 5.0
            try:
                at = max(0.0, float(str(v_at.get()).replace(",", ".")))
            except Exception:
                at = float(self.playhead)
            f = _fields()
            try:
                im = _render()
                stem = re.sub(r"[^\w\-]+", "_", (f["title"] or "carte"))[:40].strip("_") or "carte"
                path = os.path.join(cartes_dir(), f"carte_lien_{stem}_{time.strftime('%Y%m%d_%H%M%S')}.png")
                im.save(path, "PNG")
            except Exception as e:
                lbl_msg.configure(text=f"Impossible de fabriquer la carte : {e}", fg=C_WARN)
                return
            cid = self.add_link_card_overlay(path, at, dur, title=f["title"], url=v_url.get().strip(), with_source=bool(v_src.get()),
                                             author=f["author"])
            _close()
            if cid:
                self.say("Carte de lien ajoutée par-dessus ta vidéo. Glisse-la ou redimensionne-la à la souris.", ok=True)

        def _close():
            try:
                pbar.stop()
            except Exception:
                pass
            self._link_dlg = None
            try:
                win.destroy()
            except Exception:
                pass

        def _set_url(u, fetch=False):
            v_url.set(u or "")
            if fetch and u:
                win.after(150, _fetch)

        win._lc_set_url = _set_url
        win._lc_state = st
        win._lc_paste_img = _paste_img
        win.protocol("WM_DELETE_WINDOW", _close)
        for w in (v_badge, v_author):
            w.trace_add("write", _schedule)
        t_title.bind("<KeyRelease>", _schedule)
        t_exc.bind("<KeyRelease>", _schedule)
        v_url.trace_add("write", _schedule)
        prev.bind("<Configure>", _schedule)
        self._fit_dialog(win, 1040, 680)
        win.after(250, _update_preview)
        e_url.focus_set()
        if url and auto_fetch:
            win.after(300, _fetch)
        return win

    def add_link_card_overlay(self, path: str, at: float, dur: float = 5.0, title: str = "", url: str = "",
                              with_source: bool = False, author: str = "") -> str:
        """Pose une carte (PNG transparent) sur la piste Par-dessus, centrée, sans cadre ni découpe ronde."""
        c = new_overlay_clip(os.path.abspath(path), float(at), self.proj, "carre")
        W, H = int(self.proj.get("width") or 1920), int(self.proj.get("height") or 1080)
        ow = 0.62 if W >= H else 0.86
        c.update({"ov_shape": "carre", "ov_border": False, "ov_w": ow, "src_in": 0.0, "src_out": float(dur),
                  "fade_in": 0.3, "fade_out": 0.3, "link_card": True, "text": "🔗 " + ((title or "Carte de lien")[:40])})
        sw, sh = float(c.get("src_w") or 1280), float(c.get("src_h") or 560)
        h_frac = (ow * W) * sh / max(1.0, sw) / H
        if h_frac > 0.8:  # carte trop haute (format vertical) : on réduit
            ow = ow * 0.8 / h_frac
            c["ov_w"] = ow
            h_frac = 0.8
        c["ov_x"] = round((1.0 - ow) / 2, 4)
        c["ov_y"] = round(max(0.0, (1.0 - h_frac) / 2), 4)
        locked = self.proj.get("locked") or {}
        if locked.get("dessus"):
            self.say("La piste Par-dessus est verrouillée.")
            return ""
        self.push_undo()
        self.proj["tracks"].setdefault("dessus", []).append(c)
        if with_source and not locked.get("texte"):
            t = new_text_clip(source_text(title or author or "Source", url), "source", float(at), float(dur), 0.3, 0.9)
            self.proj["tracks"]["texte"].append(t)
        self.selected_id = c["id"]
        self.dirty = True
        if self.playing:
            self.pause_preview()
        self.seek(float(at))
        self.refresh_bin()
        self._refresh_times()
        self.refresh_inspector()
        self.timeline.redraw()
        self.show_still()
        return c["id"]

    def src_link_card_visual(self):
        """Bouton « Créer carte visuelle » du tiroir Mes sources."""
        u = (self.var_link.get() or "").strip()
        if not u:
            it = self._src_current()
            if it and it.get("url"):
                u = str(it["url"])
        if not u:
            _img, cu = clipboard_image_or_url(self)
            u = cu
        self.open_link_card_dialog(u, auto_fetch=bool(u))

    def paste_smart(self, event=None):
        """Ctrl+V intelligent : image → Par-dessus ; lien → dialogue Carte de lien. Dans un champ texte : collage normal."""
        w = None
        try:
            w = self.focus_get()
        except Exception:
            w = None
        if event is not None and isinstance(getattr(event, "widget", None), (tk.Entry, tk.Text, tk.Spinbox)):
            return None
        if isinstance(w, (tk.Entry, tk.Text, tk.Spinbox, ttk.Combobox)):
            return None
        dlg = getattr(self, "_link_dlg", None)
        img, url = clipboard_image_or_url(self)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    if img is not None:
                        dlg._lc_paste_img()
                    elif url:
                        dlg._lc_set_url(url, True)
                    return "break"
            except Exception:
                pass
        if img is not None:
            try:
                path = save_clipboard_image(img, "capture")
            except Exception as e:
                self.say(f"Impossible d'enregistrer la capture : {e}")
                return "break"
            c = new_overlay_clip(path, self.playhead, self.proj, "carre")
            W, H = int(self.proj.get("width") or 1920), int(self.proj.get("height") or 1080)
            sw, sh = float(c.get("src_w") or 16), float(c.get("src_h") or 9)
            ow = 0.5 if W >= H else 0.8
            hf = ow * W * sh / max(1.0, sw) / H
            if hf > 0.8:
                ow *= 0.8 / hf
                hf = 0.8
            c.update({"ov_border": False, "ov_w": ow, "ov_x": round((1 - ow) / 2, 4), "ov_y": round(max(0.0, (1 - hf) / 2), 4)})
            cid = self._add_clip("dessus", c, msg="Capture collée et posée par-dessus ta vidéo. Glisse-la ou redimensionne-la à la souris.")
            return "break" if cid or True else "break"
        if url:
            self.open_link_card_dialog(url, auto_fetch=True)
            return "break"
        self.say("Rien à coller : copie une capture d'écran ou un lien (https://…), puis Ctrl+V.")
        return "break"

    # ----- Mes sources
    def refresh_sources(self):
        q = (self.var_src_q.get() or "").strip()
        items: List[Dict[str, Any]] = []
        for i, card in enumerate(self.proj.get("sources") or []):
            items.append({"kind": "card", "title": card.get("title") or card.get("url") or "Lien", "url": card.get("url") or "", "idx": i})
        try:
            items += grimoire_search(q)
            self._src_loaded = True
        except Exception as e:
            logger.warning("grimoire: %s", e)
            self.say("Grimoire inaccessible pour l'instant (lecture seule).")
        self._src_items = items
        self.lb_src.delete(0, "end")
        icons = {"video": "🎞", "audio": "🎵", "note": "📝", "quote": "❝", "link": "🔗", "image": "🖼"}
        for it in items:
            if it["kind"] == "card":
                self.lb_src.insert("end", f"🔗 {it['title'][:40]}")
            else:
                self.lb_src.insert("end", f"{icons.get(it.get('type') or '', '📄')} {(it.get('title') or 'Sans titre')[:40]}")
        self.lbl_src.configure(text=f"{len(items)} source(s). Double-clic = utiliser.")

    def _src_current(self) -> Optional[Dict[str, Any]]:
        sel = self.lb_src.curselection()
        if not sel:
            return None
        i = int(sel[0])
        return self._src_items[i] if 0 <= i < len(self._src_items) else None

    def _src_selected(self):
        it = self._src_current()
        if not it:
            return
        if it["kind"] == "card":
            self.lbl_src.configure(text=f"Carte : {it['title']}\n{short_url(it['url'])}")
            return
        bits = [it.get("title") or "Sans titre"]
        if it.get("subject"):
            bits.append(f"Sujet : {it['subject']}")
        if it.get("abs") and os.path.isfile(it["abs"]):
            bits.append("Média : " + os.path.basename(it["abs"]))
        if it.get("url"):
            bits.append(short_url(it["url"], 44))
        self.lbl_src.configure(text="\n".join(bits))

    def src_use(self, how: str):
        it = self._src_current()
        if not it:
            self.say("Choisis d'abord une fiche ou une carte dans la liste.")
            return
        has_media = bool(it.get("abs")) and os.path.isfile(it.get("abs") or "") and os.path.splitext(it["abs"])[1].lower() in VIDEO_EXTS + AUDIO_EXTS + IMAGE_EXTS
        if how == "auto":
            how = "media" if has_media else "source"
        if how in ("media", "dessus"):
            if not has_media:
                self.say("Cette fiche n'a pas de média sur ton PC. Essaie « Encadré Source ».")
                return
            if how == "dessus":
                if kind_of(it["abs"]) == "audio":
                    self.say("Un son ne peut pas aller par-dessus : utilise « Média sur la timeline ».")
                    return
                self.add_overlay_file(it["abs"])
            else:
                self._add_path(it["abs"])
                self.refresh_bin()
                self._refresh_times()
                self.fit_timeline()
                self.show_still()
                self.say(f"Ajouté depuis le Grimoire : {it.get('title')}", ok=True)
            return
        if how == "bulle":
            body = (it.get("body") or it.get("title") or "").strip().replace("\r", " ")
            body = re.sub(r"\s+", " ", body)
            if len(body) > 90:
                body = body[:89] + "…"
            self.add_styled_text("bulle", text=body or "Note")
            return
        url = it.get("url") or ""
        self.add_styled_text("source", text=source_text(it.get("title") or "", url))

    def add_link_card(self):
        url = (self.var_link.get() or "").strip()
        if not url:
            try:
                url = (self.clipboard_get() or "").strip()
            except Exception:
                url = ""
        if not url or " " in url or "." not in url:
            self.say("Colle une adresse web (https://…) dans la case, puis « Créer la carte ».")
            return
        self.say("Je lis le titre de la page…")

        def work():
            u, title = fetch_link_title(url)
            self.after(0, lambda: self._link_card_done(u, title))

        threading.Thread(target=work, daemon=True).start()

    def _link_card_done(self, url: str, title: str):
        title = simpledialog.askstring(APP_NAME, "Titre de la carte Source :", initialvalue=title, parent=self) if not self.auto else title
        if title is None:
            return
        self.push_undo()
        self.proj.setdefault("sources", []).append({"title": title.strip() or url, "url": url, "added": time.strftime("%Y-%m-%d %H:%M")})
        self.dirty = True
        self.var_link.set("")
        self.refresh_sources()
        try:
            self.lb_src.selection_clear(0, "end")
            self.lb_src.selection_set(len(self.proj["sources"]) - 1)
            self._src_selected()
        except Exception:
            pass
        self.say("Carte créée. Clique « Encadré Source » pour la mettre dans le film.", ok=True)

    # ----- enregistrement en direct (micro / webcam)
    def refresh_devices(self):
        def work():
            vids, auds = list_devices()
            self.after(0, lambda: self._devices_done(vids, auds))

        threading.Thread(target=work, daemon=True).start()

    def _devices_done(self, vids: List[str], auds: List[str]):
        self._devices = (vids, auds)
        mics = [REC_NONE_MIC] + auds + ([REC_TEST_MIC] if self._rec_test else [])
        cams = [REC_NONE_CAM] + vids + ([REC_TEST_CAM] if self._rec_test else [])
        self.cb_mic.configure(values=mics)
        self.cb_cam.configure(values=cams)
        if self.var_mic.get() not in mics:
            self.var_mic.set(REC_NONE_MIC)
        if self.var_cam.get() not in cams:
            self.var_cam.set(REC_NONE_CAM)
        if self.var_mic.get() == REC_NONE_MIC and auds:
            self.var_mic.set(auds[0])
        msg = f"{len(auds)} micro(s), {len(vids)} caméra(s) trouvé(s)."
        if not auds and not vids:
            msg = "Aucun micro ni caméra vu par Windows (ffmpeg). Branche-les puis « Chercher mes appareils »."
        if self._tab == "rec":
            self.lbl_rec.configure(text=msg, fg=C_DIM)

    def rec_toggle(self):
        if self._live:
            self.rec_stop()
            return
        if getattr(self, "_countdown_on", False):
            return
        mic = self.var_mic.get()
        cam = self.var_cam.get()
        use_mic = mic not in ("", REC_NONE_MIC)
        use_cam = cam not in ("", REC_NONE_CAM)
        if not use_mic and not use_cam:
            self.show_tab("rec")
            self.say("Choisis un micro et/ou une caméra dans l'onglet Enreg., puis Enregistrer.")
            self.lbl_rec.configure(text="Choisis d'abord un micro et/ou une caméra ci-dessus.", fg=C_WARN)
            return
        if not find_ffmpeg():
            self.say("ffmpeg est introuvable.")
            return
        self.pause_preview()
        self._countdown_on = True
        self._countdown(3, lambda: self._rec_start(mic if use_mic else "", cam if use_cam else ""))

    def _countdown(self, n: int, then: Callable[[], None]):
        """Décompte animé 3-2-1 sur l'aperçu."""
        v = self.video
        frames = 12

        def step(k: int, i: int):
            v.delete("cd")
            if k <= 0:
                v.create_text(v.winfo_width() // 2, v.winfo_height() // 2, text="🎬 Action !", fill=C_REC,
                              font=("Segoe UI", 40, "bold"), tags="cd")
                self.after(350, lambda: (v.delete("cd"), self._end_countdown(then)))
                return
            f = i / frames
            size = int(60 + 90 * (1 - f))
            cx, cy = v.winfo_width() // 2, v.winfo_height() // 2
            r = int(70 + 30 * f)
            v.create_oval(cx - r, cy - r, cx + r, cy + r, outline=C_REC, width=4, tags="cd")
            v.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-360 * f, style="arc", outline=C_GOLD, width=6, tags="cd")
            v.create_text(cx, cy, text=str(k), fill="#ffffff", font=("Segoe UI", -size, "bold"), tags="cd")
            if i < frames:
                self.after(1000 // frames, lambda: step(k, i + 1))
            else:
                self.after(10, lambda: step(k - 1, 0))

        self.say("Prépare-toi…")
        step(n, 0)

    def _end_countdown(self, then):
        self._countdown_on = False
        then()

    def _rec_start(self, mic: str, cam: str):
        ff = find_ffmpeg()
        dest_dir = os.path.join(_projects_dir(), "captures")
        os.makedirs(dest_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        jobs = []
        if mic:
            jobs.append(("mic", mic, os.path.join(dest_dir, f"voix_{stamp}.wav")))
        if cam:
            jobs.append(("cam", cam, os.path.join(dest_dir, f"webcam_{stamp}.mp4")))
        procs = []
        for kind, dev, dest in jobs:
            kw = _hidden_kwargs()
            kw["stdin"] = subprocess.PIPE
            try:
                procs.append((kind, subprocess.Popen(rec_command(ff, kind, dev, dest), **kw), dest))
            except Exception as e:
                self.say(f"Enregistrement impossible ({kind}) : {e}")
        if not procs:
            return
        self._live = {"t0": self.playhead, "procs": procs, "t_start": time.monotonic()}
        for b in (self.b_rec_top, self.b_rec_tab):
            b.configure(text="⏹ Arrêter", bg="#8a1010")
        self.lbl_rec.configure(text="⏺ Ça tourne ! Reclique pour arrêter.", fg=C_REC)
        if self.var_rec_play.get() and any(self.proj["tracks"].values()):
            self.after(60, lambda: self.play_preview(keep_live=True))
        self._rec_tick()

    def _rec_tick(self):
        if not self._live:
            return
        el = time.monotonic() - self._live["t_start"]
        blink = int(el * 2) % 2 == 0
        for b in (self.b_rec_top, self.b_rec_tab):
            b.configure(text=f"{'⏺' if blink else '⏹'} Arrêter  {fmt_ts(el)}")
        if not self.playing:
            self.playhead = float(self._live["t0"]) + el
            self.pos_var.set(min(self.playhead, project_duration(self.proj)))
            self._refresh_times()
        self.timeline.redraw()
        for kind, p, _dest in self._live["procs"]:
            if p.poll() is not None and el > 1.0:
                err = (p.stderr.read() if p.stderr else b"").decode("utf-8", "replace")[-200:]
                self.say(f"L'appareil s'est arrêté ({kind}). {err}")
                self.rec_stop()
                return
        self.after(250, self._rec_tick)

    def rec_stop(self):
        live = self._live
        if not live:
            return
        self._live = None
        el = time.monotonic() - live["t_start"]
        if self.playing:
            self.pause_preview()
        for b, txt in ((self.b_rec_top, "⏺ Enregistrer"), (self.b_rec_tab, "⏺  Enregistrer  (R)")):
            b.configure(text=txt, bg=C_REC)
        self.lbl_rec.configure(text="On range la prise…", fg=C_HI)
        self.say("On range la prise…")

        def work():
            for _kind, p, _dest in live["procs"]:
                try:
                    if p.stdin:
                        p.stdin.write(b"q")
                        p.stdin.flush()
                        p.stdin.close()
                except Exception:
                    pass
            for _kind, p, _dest in live["procs"]:
                try:
                    p.wait(timeout=8)
                except Exception:
                    try:
                        p.terminate()
                        p.wait(timeout=4)
                    except Exception:
                        pass
            self.after(0, lambda: self._rec_finish(live, el))

        threading.Thread(target=work, daemon=True).start()

    def _rec_finish(self, live: Dict[str, Any], el: float):
        t0 = float(live["t0"])
        added = []
        self.push_undo()
        for kind, _p, dest in live["procs"]:
            if not (os.path.isfile(dest) and os.path.getsize(dest) > 1000):
                continue
            if kind == "mic":
                c = default_clip(dest, "audio")
                c["start"] = t0
                c["text"] = "🎙 Ma voix " + time.strftime("%H:%M")
                self.proj["tracks"]["son"].append(c)
                added.append(("son", c))
            else:
                c = new_overlay_clip(dest, t0, self.proj, "rond")
                c["text"] = "📷 Webcam " + time.strftime("%H:%M")
                self.proj["tracks"]["dessus"].append(c)
                added.append(("dessus", c))
        self.dirty = True
        if added:
            self.selected_id = added[-1][1]["id"]
        self.refresh_bin()
        self._refresh_times()
        self.refresh_inspector()
        self.seek(t0)
        self._last_rec = {"t0": t0, "elapsed": el, "clips": [(tr, c.get("path"), c.get("start"), clip_timeline_dur(c)) for tr, c in added]}
        if added:
            what = " + ".join("ta voix (Son)" if tr == "son" else "ta webcam (Par-dessus)" for tr, _c in added)
            self.lbl_rec.configure(text=f"Bravo ! {what} à {fmt_ts(t0)}.", fg=C_OK)
            self.say(f"Bravo ! Prise de {el:.1f} s placée à {fmt_ts(t0)} : {what}.", ok=True)
        else:
            self.lbl_rec.configure(text="Rien n'a été enregistré (appareil occupé ?).", fg=C_WARN)
            self.say("Rien n'a été enregistré.")

    def _apply_duck(self):
        self.proj["duck"] = bool(self.var_duck.get())
        self.dirty = True
        self.say("La musique baissera sous ta voix." if self.proj["duck"] else "Musique à volume normal.", ok=True)
    def _apply_audio_opts(self):
        self.proj["clean_audio"] = bool(self.var_clean_audio.get())
        self.proj["trim_silence"] = bool(self.var_trim_silence.get())
        self.dirty = True
        msgs = []
        if self.proj["clean_audio"]:
            msgs.append("Son propre activé")
        if self.proj["trim_silence"]:
            msgs.append("coupe des longs silences activée")
        self.say(" · ".join(msgs) if msgs else "Options audio désactivées (son d'origine).", ok=bool(msgs))

    # ----- Diaporama express (v2.1)
    def _fit_dialog(self, win, base_w: int, base_h: int):
        win.update_idletasks()
        sc = float(getattr(self, "_dpi_scale", 1.0))
        rw = max(int(base_w * sc), win.winfo_reqwidth() + 28)
        rh = max(int(base_h * sc), win.winfo_reqheight() + 28)
        mw = max(640, win.winfo_screenwidth() - 60)
        mh = max(480, win.winfo_screenheight() - 80)
        win.geometry(f"{min(rw, mw)}x{min(rh, mh)}")

    def open_slideshow_dialog(self, initial_photos: Optional[List[str]] = None):
        win = tk.Toplevel(self)
        win.title("🎞 Diaporama express — La Régie")
        win.configure(bg=C_PANEL)
        win.transient(self)
        self._active_dialog = win

        tk.Label(win, text="🎞  Diaporama express", bg=C_PANEL, fg=C_HI, font=FONT_TITLE, anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        tk.Label(win, text="Choisis tes photos, mets-les dans l'ordre, ajoute une musique si tu veux : La Régie crée la vidéo et la charge dans ton montage.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=580, justify="left", anchor="w").pack(fill="x", padx=16, pady=(0, 8))

        photos: List[str] = list(initial_photos or [])
        mid = tk.Frame(win, bg=C_PANEL)
        mid.pack(fill="both", expand=True, padx=16, pady=4)
        lb = tk.Listbox(mid, bg="#0a1424", fg=C_FG, selectbackground=C_ACCENT, selectforeground=C_ACCENT_FG,
                        font=FONT_SM, relief="flat", activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(mid, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        side_b = tk.Frame(mid, bg=C_PANEL)
        side_b.pack(side="right", fill="y", padx=(8, 0))

        def _refresh_list(sel_idx: Optional[int] = None):
            lb.delete(0, "end")
            for i, p in enumerate(photos, 1):
                lb.insert("end", f"{i}. {os.path.basename(p)}")
            if sel_idx is not None and 0 <= sel_idx < len(photos):
                lb.selection_set(sel_idx)

        def _add_photos():
            exts = " ".join("*" + e for e in IMAGE_EXTS)
            paths = filedialog.askopenfilenames(parent=win, title="Choisir des photos", filetypes=[("Images", exts), ("Tous", "*.*")])
            if paths:
                photos.extend(paths)
                _refresh_list(len(photos) - 1)

        def _move(delta: int):
            sel = lb.curselection()
            if not sel:
                return
            i = int(sel[0])
            j = i + delta
            if 0 <= j < len(photos):
                photos[i], photos[j] = photos[j], photos[i]
                _refresh_list(j)

        def _remove():
            sel = lb.curselection()
            if not sel:
                return
            i = int(sel[0])
            photos.pop(i)
            _refresh_list(min(i, len(photos) - 1) if photos else None)

        big_btn(side_b, "➕ Photos…", _add_photos, "Ajouter une ou plusieurs photos.", accent=True, fill="x", pady=3)
        big_btn(side_b, "⬆ Monter", lambda: _move(-1), "Faire passer la photo plus tôt.", fill="x", pady=3)
        big_btn(side_b, "⬇ Descendre", lambda: _move(1), "Faire passer la photo plus tard.", fill="x", pady=3)
        big_btn(side_b, "✕ Retirer", _remove, "Enlever la photo de la liste.", fill="x", pady=3)
        _refresh_list()

        opts = tk.Frame(win, bg=C_BAR, padx=12, pady=8)
        opts.pack(fill="x", padx=16, pady=6)
        r1 = tk.Frame(opts, bg=C_BAR)
        r1.pack(fill="x", pady=2)
        tk.Label(r1, text="Durée par photo (secondes) :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left")
        v_dur = tk.DoubleVar(value=3.5)
        tk.Spinbox(r1, from_=1.0, to=20.0, increment=0.5, textvariable=v_dur, width=6, font=FONT_SM).pack(side="left", padx=8)
        v_kb = tk.BooleanVar(value=True)
        tk.Checkbutton(opts, text="Zoom doux (mouvement lent sur chaque photo)", variable=v_kb, bg=C_BAR, fg=C_FG,
                       selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM, anchor="w").pack(fill="x", pady=2)
        v_xf = tk.BooleanVar(value=True)
        tk.Checkbutton(opts, text="Fondus enchaînés entre les photos (0,6 s)", variable=v_xf, bg=C_BAR, fg=C_FG,
                       selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM, anchor="w").pack(fill="x", pady=2)

        r2 = tk.Frame(opts, bg=C_BAR)
        r2.pack(fill="x", pady=(4, 0))
        v_mus = tk.StringVar(value="")
        lbl_mus = tk.Label(r2, text="Musique : (aucune)", bg=C_BAR, fg=C_DIM, font=FONT_SM, anchor="w")
        lbl_mus.pack(side="left", fill="x", expand=True)

        def _pick_mus():
            exts = " ".join("*" + e for e in AUDIO_EXTS)
            p = filedialog.askopenfilename(parent=win, title="Choisir une musique (optionnel)", filetypes=[("Audio", exts), ("Tous", "*.*")])
            if p:
                v_mus.set(p)
                lbl_mus.configure(text=f"🎵 {os.path.basename(p)}", fg=C_HI)

        def _clear_mus():
            v_mus.set("")
            lbl_mus.configure(text="Musique : (aucune)", fg=C_DIM)

        big_btn(r2, "🎵 Musique…", _pick_mus, "Choisir une musique de fond (optionnel).", side="left", padx=2)
        big_btn(r2, "✕", _clear_mus, "Retirer la musique.", side="left", padx=2)

        pbar = ttk.Progressbar(win, mode="determinate", maximum=100)
        pbar.pack(fill="x", padx=16, pady=(4, 2))
        lbl_st = tk.Label(win, text="Ajoute tes photos puis clique sur Créer.", bg=C_PANEL, fg=C_DIM, font=FONT_SM, anchor="w")
        lbl_st.pack(fill="x", padx=16)

        bot = tk.Frame(win, bg=C_PANEL)
        bot.pack(fill="x", padx=16, pady=(6, 12))
        b_go = big_btn(bot, "✨ Créer le diaporama et l'ouvrir", lambda: _go(),
                       "Fabrique la vidéo et la charge comme clip principal dans La Régie.", gold=True, side="right", padx=4)
        big_btn(bot, "Fermer", win.destroy, "Fermer cette fenêtre.", side="right", padx=4)

        def _go():
            if not photos:
                messagebox.showinfo(APP_NAME, "Ajoute au moins une photo d'abord.", parent=win)
                return
            b_go.configure(state="disabled")
            dest = os.path.join(slideshows_dir(), f"diaporama_{time.strftime('%Y%m%d_%H%M%S')}.mp4")
            dur_p = float(v_dur.get() or 3.5)
            kb = bool(v_kb.get())
            cf = 0.6 if v_xf.get() else 0.0
            mus = v_mus.get()
            w, h = int(self.proj.get("width") or 1920), int(self.proj.get("height") or 1080)
            fps = int(self.proj.get("fps") or 30)

            def _cb(pct, msg):
                try:
                    self.after(0, lambda p=pct, m=msg: (pbar.configure(value=p * 100), lbl_st.configure(text=m, fg=C_HI)))
                except Exception:
                    pass

            def _work():
                try:
                    build_slideshow(photos, dest, dur_per_photo=dur_p, ken_burns=kb, crossfade=cf,
                                    music_path=mus, width=w, height=h, fps=fps, on_progress=_cb)
                    self.after(0, lambda: _done(dest, ""))
                except Exception as e:
                    self.after(0, lambda er=str(e): _done("", er))

            def _done(outp, err):
                try:
                    b_go.configure(state="normal")
                except Exception:
                    pass
                if err:
                    lbl_st.configure(text=f"Erreur : {err}", fg=C_WARN)
                    messagebox.showerror(APP_NAME, f"Diaporama impossible :\n{err}", parent=win)
                    return
                self._add_path(outp, push=True, start=0.0)
                self.seek(0.0)
                self.say(f"Diaporama prêt et chargé ({os.path.basename(outp)}) !", ok=True)
                try:
                    win.destroy()
                except Exception:
                    pass

            threading.Thread(target=_work, daemon=True).start()
        return win

    # ----- Créateur de vignette 1280×720 (v2.1)
    def open_thumbnail_dialog(self, initial_bg: str = ""):
        if not HAS_PIL:
            messagebox.showerror(APP_NAME, "Pillow est nécessaire pour créer une vignette.", parent=self)
            return None
        win = tk.Toplevel(self)
        win.title("🖼 Créateur de vignette (1280×720) — La Régie")
        win.configure(bg=C_PANEL)
        win.transient(self)
        self._active_dialog = win

        tk.Label(win, text="🖼  Créateur de vignette (1280 × 720)", bg=C_PANEL, fg=C_HI, font=FONT_TITLE, anchor="w").pack(fill="x", padx=16, pady=(10, 2))
        tk.Label(win, text="Part de la scène courante (ou d'une photo de ton choix) pour fabriquer une miniature claire et accrocheuse en un clic.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, anchor="w").pack(fill="x", padx=16, pady=(0, 8))

        state: Dict[str, Any] = {"bg": None, "photo": None}
        # Capture de la scène courante en fond de départ
        if initial_bg and os.path.isfile(initial_bg):
            state["bg"] = initial_bg
        elif find_ffmpeg() and any(self.proj["tracks"].values()):
            try:
                cmd = Composer(self.proj).still_cmd(self.playhead, 1280, 720)
                r = subprocess.run(cmd, **_hidden_kwargs(), timeout=15)
                if r.stdout and len(r.stdout) >= 1280 * 720 * 3:
                    state["bg"] = Image.frombuffer("RGB", (1280, 720), r.stdout[: 1280 * 720 * 3], "raw", "RGB", 0, 1).copy()
            except Exception:
                state["bg"] = None

        body = tk.Frame(win, bg=C_PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=4)

        left = tk.Frame(body, bg=C_PANEL)
        left.pack(side="left", fill="both", expand=True)
        prev = tk.Label(left, bg="#040812", width=520, height=292, text="Aperçu 1280×720", fg=C_DIM)
        prev.pack(fill="both", expand=True, pady=(0, 6))
        pbar = ttk.Progressbar(left, mode="indeterminate", length=180)
        lbl_st = tk.Label(left, text="Modifie le titre, le badge ou le style : l'aperçu se met à jour en direct.",
                          bg=C_PANEL, fg=C_DIM, font=FONT_SM, anchor="w")
        lbl_st.pack(fill="x")

        right = tk.Frame(body, bg=C_BAR, width=290, padx=12, pady=10)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)

        v_title = tk.StringVar(value=(self.proj.get("name") or "MON TITRE") if self.proj.get("name") != "Sans titre" else "MON SUPER SUJET")
        v_sub = tk.StringVar(value="Expliqué simplement, étape par étape")
        v_badge = tk.StringVar(value="NOUVEAU")
        v_style = tk.StringVar(value="impact")
        v_fmt = tk.StringVar(value="PNG")

        def _update_preview(*_a):
            try:
                im = render_thumbnail(state["bg"], v_title.get(), v_sub.get(), v_badge.get(), v_style.get())
                im_s = im.resize((520, 292), Image.LANCZOS)
                state["photo"] = ImageTk.PhotoImage(im_s)
                prev.configure(image=state["photo"], text="")
            except Exception as e:
                lbl_st.configure(text=f"Aperçu : {e}", fg=C_WARN)

        tk.Label(right, text="Gros titre", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(anchor="w")
        et = tk.Entry(right, textvariable=v_title, font=FONT_UI, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat")
        et.pack(fill="x", ipady=4, pady=(2, 6))
        et.bind("<KeyRelease>", _update_preview)

        tk.Label(right, text="Sous-titre (optionnel)", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(anchor="w")
        es = tk.Entry(right, textvariable=v_sub, font=FONT_SM, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat")
        es.pack(fill="x", ipady=4, pady=(2, 6))
        es.bind("<KeyRelease>", _update_preview)

        tk.Label(right, text="Badge (ou vide)", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(anchor="w")
        cb_b = ttk.Combobox(right, textvariable=v_badge, values=["", "NOUVEAU", "TUTO", "ASTUCE", "DÉMO", "COURS"], font=FONT_SM)
        cb_b.pack(fill="x", pady=(2, 6))
        cb_b.bind("<<ComboboxSelected>>", _update_preview)
        cb_b.bind("<KeyRelease>", _update_preview)

        tk.Label(right, text="Style prêt à l'emploi", bg=C_BAR, fg=C_GOLD, font=FONT_SM).pack(anchor="w", pady=(4, 2))
        for k, lab in THUMB_STYLES:
            tk.Radiobutton(right, text=lab, value=k, variable=v_style, command=_update_preview,
                           bg=C_BAR, fg=C_FG, selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM, anchor="w").pack(fill="x")

        frow = tk.Frame(right, bg=C_BAR)
        frow.pack(fill="x", pady=(8, 4))
        tk.Label(frow, text="Format :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left")
        for fm in ("PNG", "JPG"):
            tk.Radiobutton(frow, text=fm, value=fm, variable=v_fmt, bg=C_BAR, fg=C_FG,
                           selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM).pack(side="left", padx=6)

        def _pick_img():
            exts = " ".join("*" + e for e in IMAGE_EXTS)
            p = filedialog.askopenfilename(parent=win, title="Choisir une image de fond", filetypes=[("Images", exts), ("Tous", "*.*")])
            if p:
                state["bg"] = p
                _update_preview()

        big_btn(right, "🖼 Choisir une autre image…", _pick_img, "Utiliser une photo de ton PC au lieu de la scène courante.", fill="x", pady=4)

        def _open_folder():
            d = thumbnails_dir()
            try:
                if IS_WIN:
                    os.startfile(d)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen(["xdg-open", d])
            except Exception:
                pass

        def _save_thumb():
            ext = ".jpg" if v_fmt.get() == "JPG" else ".png"
            dest = os.path.join(thumbnails_dir(), f"vignette_{time.strftime('%Y%m%d_%H%M%S')}{ext}")
            pbar.pack(fill="x", pady=(0, 4))
            pbar.start(12)
            try:
                render_thumbnail(state["bg"], v_title.get(), v_sub.get(), v_badge.get(), v_style.get(), out_path=dest)
                pbar.stop()
                pbar.pack_forget()
                lbl_st.configure(text=f"✓ Vignette enregistrée : {os.path.basename(dest)}", fg=C_OK)
                self.say(f"Vignette 1280×720 enregistrée ({os.path.basename(dest)}) !", ok=True)
            except Exception as e:
                pbar.stop()
                pbar.pack_forget()
                lbl_st.configure(text=f"Erreur : {e}", fg=C_WARN)

        big_btn(right, "💾 Enregistrer la vignette", _save_thumb, "Enregistre en 1280×720 dans Documents\\Padawan\\Regie\\vignettes.", gold=True, fill="x", pady=4)
        big_btn(right, "📁 Ouvrir le dossier", _open_folder, "Ouvre le dossier des vignettes.", fill="x", pady=2)
        _update_preview()
        self._fit_dialog(win, 860, 560)
        return win

    # ----- Voix écrite locale (hors-ligne, sans micro, v2.1)
    def open_tts_dialog(self):
        win = tk.Toplevel(self)
        win.title("🗣 Voix écrite (hors-ligne, sans micro) — La Régie")
        win.configure(bg=C_PANEL)
        win.transient(self)
        self._active_dialog = win

        tk.Label(win, text="🗣  Faire lire un texte (voix locale)", bg=C_PANEL, fg=C_HI, font=FONT_TITLE, anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        tk.Label(win, text="100 % sur ton PC, gratuit et sans micro. Choisis ta voix, écoute l'essai, puis ajoute-la directement sur la piste Son.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=560, justify="left", anchor="w").pack(fill="x", padx=16, pady=(0, 8))

        txt = tk.Text(win, height=7, font=FONT_UI, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat", wrap="word", padx=8, pady=6)
        txt.pack(fill="both", expand=True, padx=16, pady=4)
        txt.insert("1.0", "Bonjour ! Dans cette courte vidéo, on découvre comment ça fonctionne, étape par étape.")

        opts = tk.Frame(win, bg=C_BAR, padx=12, pady=8)
        opts.pack(fill="x", padx=16, pady=6)

        voices = list_tts_voices()
        vlabels = [v["label"] for v in voices] if voices else ["(aucune voix locale détectée)"]
        r1 = tk.Frame(opts, bg=C_BAR)
        r1.pack(fill="x", pady=2)
        tk.Label(r1, text="Voix :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left")
        v_voice = tk.StringVar(value=vlabels[0])
        cb_v = ttk.Combobox(r1, textvariable=v_voice, values=vlabels, state="readonly", font=FONT_SM, width=36)
        cb_v.pack(side="left", padx=8, fill="x", expand=True)

        r2 = tk.Frame(opts, bg=C_BAR)
        r2.pack(fill="x", pady=4)
        tk.Label(r2, text="Vitesse :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left")
        v_spd = tk.StringVar(value="normal")
        for k, lab in (("lent", "🐢 Lent"), ("normal", "🙂 Normal"), ("vif", "⚡ Vif")):
            tk.Radiobutton(r2, text=lab, value=k, variable=v_spd, bg=C_BAR, fg=C_FG,
                           selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM).pack(side="left", padx=6)
        tk.Label(r2, text="Placer à (s) :", bg=C_BAR, fg=C_FG, font=FONT_SM).pack(side="left", padx=(12, 4))
        v_at = tk.DoubleVar(value=round(self.playhead, 1))
        tk.Spinbox(r2, from_=0.0, to=3600.0, increment=0.5, textvariable=v_at, width=6, font=FONT_SM).pack(side="left")

        v_duck_tts = tk.BooleanVar(value=True)
        tk.Checkbutton(opts, text="Baisser automatiquement la musique sous cette voix", variable=v_duck_tts,
                       bg=C_BAR, fg=C_FG, selectcolor=C_BTN, activebackground=C_BAR, font=FONT_SM, anchor="w").pack(fill="x", pady=(2, 0))

        pbar = ttk.Progressbar(win, mode="indeterminate")
        lbl_st = tk.Label(win, text=f"{len(voices)} voix locale(s) prête(s)." if voices else "Synthèse vocale Windows non disponible sur ce système.",
                          bg=C_PANEL, fg=C_OK if voices else C_WARN, font=FONT_SM, anchor="w")
        lbl_st.pack(fill="x", padx=16, pady=(2, 4))

        bot = tk.Frame(win, bg=C_PANEL)
        bot.pack(fill="x", padx=16, pady=(4, 12))

        def _selected_voice() -> Tuple[str, str]:
            sel = v_voice.get()
            for v in voices:
                if v["label"] == sel:
                    return v["name"], v["engine"]
            return "", "auto"

        def _run_tts(add_to_timeline: bool):
            text_val = txt.get("1.0", "end").strip()
            if not text_val:
                messagebox.showinfo(APP_NAME, "Écris d'abord le texte à faire lire.", parent=win)
                return
            vname, eng = _selected_voice()
            spd = v_spd.get()
            if add_to_timeline:
                cap_dir = os.path.join(_private_dir(), "captures")
                os.makedirs(cap_dir, exist_ok=True)
                dest = os.path.join(cap_dir, f"voix_ecrite_{time.strftime('%Y%m%d_%H%M%S')}.wav")
            else:
                dest = os.path.join(tempfile.gettempdir(), f"regie_tts_prev_{uuid.uuid4().hex[:6]}.wav")
            b_listen.configure(state="disabled")
            b_add.configure(state="disabled")
            pbar.pack(fill="x", padx=16, pady=(0, 4))
            pbar.start(12)
            lbl_st.configure(text="Préparation de la voix…", fg=C_HI)

            def _work():
                try:
                    synthesize_tts(text_val, dest, voice_name=vname, engine=eng, speed=spd)
                    self.after(0, lambda: _done(dest, ""))
                except Exception as e:
                    self.after(0, lambda er=str(e): _done("", er))

            def _done(outp, err):
                try:
                    pbar.stop()
                    pbar.pack_forget()
                    b_listen.configure(state="normal")
                    b_add.configure(state="normal")
                except Exception:
                    pass
                if err:
                    lbl_st.configure(text=f"Erreur : {err}", fg=C_WARN)
                    return
                if not add_to_timeline:
                    lbl_st.configure(text="✓ Lecture de l'essai…", fg=C_OK)
                    self._play_sound_file(outp)
                else:
                    info = probe(outp)
                    c = default_clip(outp, "audio")
                    c["duration"] = info["duration"]
                    c["src_out"] = info["duration"]
                    c["has_audio"] = True
                    c["start"] = max(0.0, float(v_at.get() or 0.0))
                    if v_duck_tts.get():
                        self.proj["duck"] = True
                        self.var_duck.set(True)
                    self._add_clip("son", c, push=True, msg=f"Voix écrite ajoutée ({info['duration']:.1f} s) !")
                    self.refresh_bin()
                    self.say(f"Voix écrite ajoutée à la piste Son ({info['duration']:.1f} s) !", ok=True)
                    try:
                        win.destroy()
                    except Exception:
                        pass

            threading.Thread(target=_work, daemon=True).start()

        b_add = big_btn(bot, "➕ Ajouter au montage", lambda: _run_tts(True),
                        "Génère la voix et l'ajoute sur la piste Son au temps choisi.", gold=True, side="right", padx=4)
        b_listen = big_btn(bot, "🔊 Écouter", lambda: _run_tts(False),
                           "Écoute le texte avant de l'ajouter au montage.", accent=True, side="right", padx=4)
        big_btn(bot, "Fermer", win.destroy, "Fermer cette fenêtre.", side="right", padx=4)
        self._fit_dialog(win, 620, 480)
        return win


    # ----- tâches en arrière-plan (barre de progression en bas)
    def run_job(self, label: str, cmd: List[str], dur: float, on_ok: Callable[[], None], on_err: Optional[Callable[[str], None]] = None):
        if self._job_busy:
            self.say("Une fabrication est déjà en cours, un instant…")
            return
        self._job_busy = True
        self.job_bar.configure(value=0)
        self.job_bar.pack(side="right", padx=8, pady=2)
        self.say(label)

        def cb(pct, text):
            self.after(0, lambda: (self.job_bar.configure(value=int(pct * 100)), self.say(f"{label} {int(pct * 100)} % — {text}")))

        def work():
            try:
                run_ffmpeg_progress(cmd, dur, cb)
                self.after(0, lambda: self._job_end(on_ok, None, ""))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: self._job_end(None, on_err, msg))

        threading.Thread(target=work, daemon=True).start()

    def _job_end(self, on_ok, on_err, err: str):
        self._job_busy = False
        try:
            self.job_bar.pack_forget()
        except Exception:
            pass
        if on_ok:
            on_ok()
        elif on_err:
            on_err(err)
        else:
            self.say("Échec : " + err[-200:])

    def play_full_preview(self):
        """Aperçu complet (calques, textes, effets) de 10 s, fabriqué en petit en arrière-plan puis lu dans l'aperçu."""
        if not any(self.proj["tracks"].values()):
            self.say("Ajoute d'abord un média.")
            return
        self.pause_preview()
        t0 = self.playhead
        if t0 >= project_duration(self.proj) - 0.3:
            t0 = 0.0
        dest = os.path.join(tempfile.gettempdir(), f"regie_apercu_{os.getpid()}.mp4")
        try:
            cmd, dur = Composer(copy.deepcopy(self.proj)).build_cmd(dest, PRESET_APERCU, start_from=t0, until=t0 + 10.0)
        except Exception as e:
            self.say(f"Aperçu impossible : {e}")
            return

        def ok():
            if not os.path.isfile(dest):
                return
            self._preview_clip = {"id": "_apercu", "path": dest, "start": t0, "src_in": 0.0, "src_out": dur, "speed": 1.0}
            self.playhead = t0
            self.play_preview()

        self.run_job("✨ Aperçu complet…", cmd, dur, ok, lambda err: self.say("Aperçu impossible : " + err[-160:]))

    def _apply_ratio(self):
        key = self.var_ratio.get()
        for k, _lab, _a, _b, w, h in RATIOS:
            if k == key:
                self.proj["ratio"], self.proj["width"], self.proj["height"] = k, w, h
                break
        self.lbl_ratio.configure(text=self.proj["ratio"])
        self.lbl_canvas.configure(text=f"{self.proj['width']} × {self.proj['height']}")
        self.dirty = True
        self.show_still()

    def custom_ratio(self):
        w = simpledialog.askinteger("Largeur", "Largeur en pixels :", parent=self, minvalue=64, maxvalue=7680, initialvalue=self.proj["width"])
        if not w:
            return
        h = simpledialog.askinteger("Hauteur", "Hauteur en pixels :", parent=self, minvalue=64, maxvalue=4320, initialvalue=self.proj["height"])
        if not h:
            return
        self.push_undo()
        self.proj["ratio"] = "perso"
        self.proj["width"], self.proj["height"] = int(w), int(h)
        self.var_ratio.set("16:9")  # leave radios; canvas label shows custom
        self.lbl_ratio.configure(text=f"{w}×{h}")
        self.lbl_canvas.configure(text=f"{w} × {h}")
        self.dirty = True
        self.show_still()

    def set_bg(self, col: str):
        self.push_undo()
        self.proj["bg"] = col
        self.dirty = True
        self.show_still()

    # ----- preview
    def _box(self) -> Tuple[int, int]:
        self.update_idletasks()
        return max(160, int(self.stage.winfo_width())), max(90, int(self.stage.winfo_height()))

    def _refresh_times(self):
        d = project_duration(self.proj)
        self.pos_scale.configure(to=max(1.0, d))
        self.lbl_time.configure(text=f"{fmt_ts(self.playhead)} / {fmt_ts(d)}")

    def zoom_label(self):
        self.lbl_zoom.configure(text=f"Zoom {self.timeline.px:.0f} px/s")

    def fit_timeline(self):
        d = max(project_duration(self.proj), 4.0)
        w = max(200, self.timeline.winfo_width() - Timeline.HEAD - 20)
        self.timeline.px = max(8, min(200, w / d))
        self.timeline.scroll_x = 0
        self.timeline.redraw()
        self.zoom_label()

    def seek(self, t: float, still: bool = True):
        self.pause_preview()
        self.playhead = max(0.0, min(float(t), project_duration(self.proj)))
        self.pos_var.set(self.playhead)
        self._refresh_times()
        self.timeline.redraw()
        if still:
            self._schedule_still()

    def _on_scrub(self):
        if not getattr(self, "_scrub", False):
            return
        self.playhead = float(self.pos_var.get() or 0)
        self._refresh_times()
        self.timeline.redraw()
        self._schedule_still()

    def _end_scrub(self):
        self._scrub = False
        self.seek(float(self.pos_var.get() or 0))

    def _schedule_still(self, delay: int = 120):
        if self._still_job:
            try:
                self.after_cancel(self._still_job)
            except Exception:
                pass
        self._still_job = self.after(int(delay), self.show_still)

    def _maybe_still(self):
        if not self.playing and not self._live:
            self._schedule_still(180)

    def _inside_fade_in(self, t: float) -> bool:
        for tr in ("video", "dessus"):
            for c in self.proj["tracks"].get(tr) or []:
                fi = float(c.get("fade_in") or 0)
                st = float(c.get("start") or 0)
                if fi > 0 and st - 1e-3 <= t < st + fi:
                    return True
        return False

    def show_still(self):
        self._still_job = None
        if not find_ffmpeg() or not HAS_PIL:
            return
        if not any(self.proj["tracks"].values()):
            self.draw_handles()
            return
        if self.playing:
            return
        w, h = self._box()
        # scale-to-fit inside stage, keep project ratio
        rw, rh = int(self.proj["width"]), int(self.proj["height"])
        scale = min(w / rw, h / rh, 1.5)
        pw, ph = _even(max(160, int(rw * scale))), _even(max(90, int(rh * scale)))
        try:
            still_proj = self.proj
            if self._inside_fade_in(self.playhead):
                # début en fondu : l'image fixe montre quand même le clip et ses calques (pas un écran noir)
                still_proj = copy.deepcopy(self.proj)
                for tr in ("video", "dessus"):
                    for c in still_proj["tracks"].get(tr) or []:
                        c["fade_in"] = 0.0
            cmd = Composer(still_proj).still_cmd(self.playhead, pw, ph)
            r = subprocess.run(cmd, **_hidden_kwargs(), timeout=20)
            data = r.stdout or b""
            if len(data) >= pw * ph * 3:
                im = Image.frombuffer("RGB", (pw, ph), data[: pw * ph * 3], "raw", "RGB", 0, 1)
                self._photo = ImageTk.PhotoImage(im)
                self.video.configure(image=self._photo, text="")
        except Exception as e:
            logger.exception("aperçu")
            self.say(f"Aperçu : {e}")
        self.draw_handles()

    def toggle_play(self):
        if self.playing:
            self.pause_preview()
        else:
            self.play_preview()

    def _set_play_button(self, playing: bool):
        if playing:
            self.b_play.configure(text="⏸ Pause", bg=C_GOLD, fg=C_GOLD_FG, activebackground=C_GOLD_ACT, activeforeground=C_GOLD_FG)
        else:
            self.b_play.configure(text="▶ Lire", bg=C_ACCENT, fg=C_ACCENT_FG, activebackground=C_ACCENT_ACT, activeforeground=C_ACCENT_FG)

    def _kill_preview(self):
        self._stop_evt.set()
        for p in (self._pv, self._pa):
            if p is not None:
                try:
                    p.kill()
                except Exception:
                    pass
                _track_audio_proc(p)
        self._pv = self._pa = None
        if self._tick_job:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None

    def _stop_player_hard(self):
        """Arrête le lecteur (ffmpeg images + ffplay son) puis vérifie qu'aucun ffplay de La Régie ne reste."""
        pl = getattr(self, "_player", None)
        if pl is not None:
            for p in (getattr(pl, "_pv", None), getattr(pl, "_pa", None)):
                _track_audio_proc(p)
            try:
                pl.pause()
            except Exception:
                pass
            for p in (getattr(pl, "_pv", None), getattr(pl, "_pa", None)):
                if p is not None:
                    _track_audio_proc(p)
                    try:
                        if p.poll() is None:
                            p.kill()
                    except Exception:
                        pass
        self._kill_preview()
        kill_all_regie_audio()

    def pause_preview(self):
        was = bool(self.playing)
        self.playing = False
        self._preview_clip = None
        self._play_clip = None
        self._stop_scene_playback()
        self._stop_player_hard()
        self._set_play_button(False)
        self.show_still()
        if was:
            self.say(f"⏸ En pause à {fmt_ts(self.playhead)} — Espace ou ▶ Lire pour reprendre, ⏹ Arrêter pour revenir au début.")

    def stop_playback(self):
        """Arrêter : coupe net vidéo + son et ramène la tête de lecture au début."""
        self.playing = False
        self._preview_clip = None
        self._play_clip = None
        self._stop_scene_playback()
        self._stop_player_hard()
        self._set_play_button(False)
        self.playhead = 0.0
        try:
            self.pos_var.set(0.0)
        except Exception:
            pass
        self._refresh_times()
        self.timeline.redraw()
        self.show_still()
        self.say("⏹ Lecture arrêtée — retour au début (0:00).", ok=True)

    def play_preview(self, keep_live: bool = False):
        """Lit le montage sous la tête de lecture, AVEC ses calques (textes, bulles, bandeaux, par-dessus).

        Si un aperçu complet vient d'être fabriqué (✨▶), c'est lui qui est lu (calques + effets compris)."""
        if self._preview_clip is not None and self._preview_clip.get("id") == "_apercu":
            return self._play_apercu_clip()
        if not any(self.proj["tracks"].values()):
            self.say("Rien à lire ici. Ajoute un média, ou place la tête sur un plan.")
            return
        if lect is None or not find_ffmpeg():
            self.say("Lecteur indisponible (ffmpeg introuvable).")
            return
        total = project_duration(self.proj)
        if self.playhead >= total - 0.15:
            # fin du montage : on rejoue depuis le début, tout de suite
            self.playhead = 0.0
            self.pos_var.set(0.0)
        self._stop_scene_playback()
        self._stop_player_hard()
        self._scene_start(float(self.playhead))

    def _play_apercu_clip(self):
        c = self._preview_clip
        if not c or not c.get("path") or not os.path.isfile(c["path"]):
            self._preview_clip = None
            return self.play_preview()
        self._stop_scene_playback()
        self._kill_preview()
        self.video.delete("ui")
        w, h = self._box()
        if self._player is None:
            self._player = lect.LightPlayer(self, self.video, self._on_player)
        vol = 0 if self.auto else int(self.vol_var.get())
        self._player.volume = vol
        self._player.muted = vol <= 0 or self.muted_prev
        if not self._player.load(c["path"]):
            self.say("Impossible de lire ce fichier.")
            return
        local = float(c.get("src_in") or 0) + (self.playhead - float(c["start"])) * (float(c.get("speed") or 1) or 1)
        self._play_clip = c
        self.playing = True
        self._player.play(w, h, at=local)
        _track_audio_proc(getattr(self._player, "_pv", None))
        _track_audio_proc(getattr(self._player, "_pa", None))
        self._set_play_button(True)
        self.say("✨ Aperçu complet (calques, textes, effets). Espace = pause.")

    # ----- lecture composée : la vidéo ET les calques, en direct dans la scène -----
    def _preview_dims(self) -> Tuple[int, int]:
        w, h = self._box()
        rw, rh = int(self.proj["width"]), int(self.proj["height"])
        scale = min(w / rw, h / rh, 1.5)
        return _even(max(160, int(rw * scale))), _even(max(90, int(rh * scale)))

    def _scene_audio_cmd(self, start: float, dest: str) -> Optional[List[str]]:
        comp = Composer(self.proj)
        try:
            cmd, _dur = comp.build_cmd(dest, "mp3", start_from=start)
        except Exception:
            return None
        # WAV PCM : ffplay démarre tout de suite, sans décodage
        i = cmd.index("-c:a")
        cmd[i:i + 4] = ["-c:a", "pcm_s16le"]
        return cmd

    def _scene_start(self, start: float):
        pw, ph = self._preview_dims()
        fps = 20.0
        try:
            vcmd, dur = Composer(self.proj).build_cmd("", "mp4", start_from=start, preview_raw=(pw, ph, fps))
        except Exception as e:
            self.say(f"Lecture impossible : {e}")
            return
        self._scene_gen = getattr(self, "_scene_gen", 0) + 1
        gen = self._scene_gen
        self._scene_active = True
        self._scene_start_t = float(start)
        self._scene_total = project_duration(self.proj)
        self._scene_fps = fps
        self._scene_size = (pw, ph)
        self._scene_q: "queue.Queue[Any]" = queue.Queue(maxsize=8)
        self._scene_stop = threading.Event()
        self._scene_done = False
        self._scene_audio_ready = False
        self._scene_audio_proc = None
        self._scene_t0 = None
        self._scene_shown = -1
        self._scene_photo = None
        kw = _hidden_kwargs()
        kw["stdout"] = subprocess.PIPE
        kw["stderr"] = subprocess.DEVNULL
        kw["bufsize"] = pw * ph * 3 * 2
        try:
            self._scene_vproc = subprocess.Popen(vcmd, **kw)
        except Exception as e:
            self._scene_active = False
            self.say(f"Lecture impossible : {e}")
            return
        _track_audio_proc(self._scene_vproc)
        threading.Thread(target=self._scene_reader, args=(self._scene_vproc, pw * ph * 3, self._scene_q, self._scene_stop),
                         daemon=True).start()
        # son mixé du montage (vidéo + son + musique + effets), préparé en arrière-plan
        wav = os.path.join(tempfile.gettempdir(), f"regie_lecture_{os.getpid()}_{gen}.wav")
        self._scene_wav = wav
        acmd = None if self.auto else self._scene_audio_cmd(start, wav)
        if acmd is None:
            self._scene_audio_ready = True
        else:
            def prep():
                try:
                    subprocess.run(acmd, **_hidden_kwargs(), timeout=60)
                except Exception:
                    pass
                self._scene_audio_ready = True
            threading.Thread(target=prep, daemon=True).start()
        self.playing = True
        self._play_clip = {"id": "_scene"}
        self.video.delete("ui")
        self._set_play_button(True)
        self.say("Lecture du montage avec ses calques (textes, bulles, par-dessus). Espace = pause.")
        self._scene_wait_t0 = time.monotonic()
        self._scene_tick()

    @staticmethod
    def _scene_reader(proc, nbytes: int, q, stop_evt) -> None:
        idx = 0
        try:
            while not stop_evt.is_set():
                data = proc.stdout.read(nbytes)
                if not data or len(data) < nbytes:
                    break
                while not stop_evt.is_set():
                    try:
                        q.put((idx, data), timeout=0.2)
                        break
                    except queue.Full:
                        continue
                idx += 1
        except Exception:
            pass
        finally:
            try:
                q.put(None, timeout=1)
            except Exception:
                pass

    def _scene_tick(self):
        self._scene_job = None
        if not getattr(self, "_scene_active", False) or not self.playing:
            return
        now = time.monotonic()
        if self._scene_t0 is None:
            # attendre le son mixé (court) et la première image avant de lancer l'horloge
            first_ready = not self._scene_q.empty()
            waited = now - self._scene_wait_t0
            if (self._scene_audio_ready and first_ready) or waited > 6.0:
                self._scene_begin_clock()
            else:
                self._scene_job = self.after(20, self._scene_tick)
                return
        t = now - self._scene_t0
        fps = self._scene_fps
        target = int(t * fps)
        frame = None
        fidx = -1
        pend = getattr(self, "_scene_pending", None)
        if pend is not None:
            if pend[0] <= target + 1:
                frame, fidx = pend[1], pend[0]
                self._scene_pending = None
            else:
                pend = pend  # encore en avance
        if getattr(self, "_scene_pending", None) is None:
            while True:
                try:
                    item = self._scene_q.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    self._scene_done = True
                    break
                idx, data = item
                if idx <= target + 1:
                    frame, fidx = data, idx
                else:
                    # image en avance : on la garde pour le prochain tick
                    self._scene_pending = (idx, data)
                    break
        if frame is not None and fidx != self._scene_shown:
            self._scene_show(frame)
            self._scene_shown = fidx
        cur = min(self._scene_total, self._scene_start_t + t)
        self.playhead = cur
        self.pos_var.set(cur)
        self._refresh_times()
        self.timeline.redraw()
        audio_done = self._scene_audio_proc is None or self._scene_audio_proc.poll() is not None
        if (self._scene_done and (audio_done or cur >= self._scene_total - 0.1)) or cur >= self._scene_total - 0.02 and self._scene_done:
            self._scene_finish()
            return
        if cur >= self._scene_total + 0.5:
            self._scene_finish()
            return
        self._scene_job = self.after(15, self._scene_tick)

    def _scene_begin_clock(self):
        wav = getattr(self, "_scene_wav", "")
        vol = 0 if self.auto else int(self.vol_var.get())
        fp = find_ffplay()
        if fp and vol > 0 and not self.muted_prev and wav and os.path.isfile(wav) and os.path.getsize(wav) > 1000:
            kw = _hidden_kwargs()
            kw["stdout"] = subprocess.DEVNULL
            kw["stderr"] = subprocess.DEVNULL
            try:
                self._scene_audio_proc = subprocess.Popen(
                    [fp, "-hide_banner", "-nodisp", "-vn", "-sn", "-autoexit", "-loglevel", "error",
                     "-volume", str(vol), wav], **kw)
                _track_audio_proc(self._scene_audio_proc)
            except Exception:
                self._scene_audio_proc = None
        self._scene_t0 = time.monotonic()

    def _scene_show(self, data: bytes):
        pw, ph = self._scene_size
        try:
            im = Image.frombuffer("RGB", (pw, ph), data, "raw", "RGB", 0, 1)
            ph_img = self._scene_photo
            if ph_img is None or (ph_img.width(), ph_img.height()) != (pw, ph):
                self._scene_photo = ImageTk.PhotoImage(im)
                self.video.set_image(self._scene_photo)
            else:
                ph_img.paste(im)
        except Exception:
            logger.exception("image lecture")

    def _scene_finish(self):
        """Fin naturelle : son coupé, bouton ▶ Lire, dernière image propre ; ▶ Lire rejoue depuis 0:00."""
        total = project_duration(self.proj)
        self.playing = False
        self._stop_scene_playback()
        self._stop_player_hard()
        self._preview_clip = None
        self._play_clip = None
        self.playhead = total
        self.pos_var.set(total)
        self._refresh_times()
        self.timeline.redraw()
        self._set_play_button(False)
        # image propre : dernière image visible du montage (pas d'écran noir après la fin du clip)
        self._show_still_at(max(0.0, total - 0.08))
        self.draw_handles()
        self.say("⏹ Fin du montage — ▶ Lire (ou Espace) pour rejouer depuis le début.", ok=True)

    def _show_still_at(self, at: float):
        keep = self.playhead
        try:
            self.playhead = float(at)
            was = self.playing
            self.playing = False
            self.show_still()
            self.playing = was
        finally:
            self.playhead = keep

    def _stop_scene_playback(self):
        self._scene_active = False
        job = getattr(self, "_scene_job", None)
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._scene_job = None
        evt = getattr(self, "_scene_stop", None)
        if evt is not None:
            evt.set()
        for attr in ("_scene_vproc", "_scene_audio_proc"):
            p = getattr(self, attr, None)
            if p is not None:
                _track_audio_proc(p)
                try:
                    if p.poll() is None:
                        p.kill()
                except Exception:
                    pass
                setattr(self, attr, None)
        self._scene_pending = None
        self._scene_gen = getattr(self, "_scene_gen", 0) + 1

    def _on_player(self, pos, dur, state):
        c = getattr(self, "_play_clip", None)
        if not c or not self.playing:
            return
        t = float(c["start"]) + (pos - float(c.get("src_in") or 0)) / (float(c.get("speed") or 1) or 1)
        self.playhead = max(float(c["start"]), min(t, clip_end(c)))
        self.pos_var.set(self.playhead)
        self._refresh_times()
        self.timeline.redraw()
        if state in ("end", "stop") or self.playhead >= clip_end(c) - 0.05:
            if c.get("id") == "_apercu":
                ended = self.playhead >= project_duration(self.proj) - 0.15
                self.pause_preview()
                if ended:
                    self._scene_finish()
                return
            # enchaîner le plan suivant ?
            nxt = None
            for cand in self.proj["tracks"].get("video") or []:
                if float(cand["start"]) >= clip_end(c) - 0.05:
                    nxt = cand
                    break
            if nxt and self.playing:
                self.playhead = float(nxt["start"])
                self.after(30, self.play_preview)
            else:
                self.pause_preview()

    def skip_clip(self, direction: int):
        clips = sorted(self.proj["tracks"].get("video") or [], key=lambda c: float(c["start"]))
        if not clips:
            return
        if direction > 0:
            for c in clips:
                if float(c["start"]) > self.playhead + 0.05:
                    self.seek(float(c["start"]))
                    return
            self.seek(float(clips[-1]["start"]))
        else:
            prev = clips[0]
            for c in clips:
                if float(c["start"]) < self.playhead - 0.05:
                    prev = c
                else:
                    break
            self.seek(float(prev["start"]))

    def toggle_full(self):
        self._full = not self._full
        try:
            self.attributes("-fullscreen", self._full)
        except Exception:
            pass
        self.after(200, self.show_still)

    def _escape(self):
        if self._live:
            self.rec_stop()
        elif self._inline:
            self._cancel_inline()
        elif getattr(self, "_place_armed", False):
            self._place_armed = False
            self.video.configure(cursor="arrow")
            self.say("Placement annulé.")
        elif self._full:
            self.toggle_full()
        elif self.playing:
            self.pause_preview()

    def toggle_master_mute(self):
        self.muted_prev = not self.muted_prev
        self.b_mute.configure(text="🔇" if self.muted_prev else "🔊")
        if self._player and self.playing:
            self._player.set_volume(int(self.vol_var.get()), self.muted_prev)
            _track_audio_proc(getattr(self._player, "_pa", None))

    def _apply_master_vol(self):
        if self._player and self.playing:
            self._player.set_volume(int(self.vol_var.get()), self.muted_prev)
            _track_audio_proc(getattr(self._player, "_pa", None))

    # ----- capture / extract / export / io
    def open_capturescreen(self):
        try:
            import padawan_commun as pc
            if pc.launch("capture"):
                self.say("CaptureScreen s'ouvre…", ok=True)
                return
        except Exception:
            pass
        p = os.path.join(HERE, "capturescreen1.py")
        if os.path.isfile(p):
            subprocess.Popen([sys.executable, p], cwd=HERE, creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
            self.say("CaptureScreen s'ouvre…", ok=True)
        else:
            self.say("CaptureScreen est introuvable dans le dossier de la suite.")

    def capture(self, kind: str):
        ff = find_ffmpeg()
        if not ff:
            self.say("ffmpeg est introuvable.")
            return
        if self._rec_proc and self._rec_proc.poll() is None:
            try:
                self._rec_proc.terminate()
            except Exception:
                pass
            self.lbl_rec.configure(text="Arrêt…")
            self.after(600, self._finish_capture)
            return
        dest_dir = os.path.join(_projects_dir(), "captures")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, time.strftime("prise_%Y%m%d_%H%M%S.mp4"))
        if kind == "screen":
            if not IS_WIN:
                self.say("La capture d'écran rapide est prévue pour Windows (ffmpeg gdigrab).")
                return
            cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "gdigrab", "-framerate", "12", "-i", "desktop",
                   "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", dest]
        else:
            # webcam dshow — first device
            dev = self._first_dshow_video(ff)
            if not dev:
                self.say("Aucune webcam vue par ffmpeg. Essaie CaptureScreen.")
                return
            cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "dshow", "-i", f"video={dev}",
                   "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", dest]
        kw = _hidden_kwargs()
        kw["stdin"] = subprocess.PIPE
        try:
            self._rec_proc = subprocess.Popen(cmd, **kw)
        except Exception as e:
            self.say(f"Enregistrement impossible : {e}")
            return
        self._rec_path = dest
        self.lbl_rec.configure(text="⏺  Enregistrement en cours…\nClique à nouveau sur le bouton pour arrêter.")
        self.say("Enregistrement lancé. Reclique le bouton pour arrêter.")

    def _first_dshow_video(self, ff: str) -> Optional[str]:
        try:
            r = subprocess.run([ff, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                               **_hidden_kwargs(), timeout=15)
            txt = (r.stderr or b"").decode("utf-8", "replace")
            for ln in txt.splitlines():
                if "video" in ln.lower() and '"' in ln:
                    return ln.split('"')[1]
        except Exception:
            return None
        return None

    def _finish_capture(self):
        p = self._rec_path
        self._rec_proc = None
        self.lbl_rec.configure(text="")
        if p and os.path.isfile(p) and os.path.getsize(p) > 1000:
            self._add_path(p)
            self.refresh_bin()
            self.timeline.redraw()
            self.show_still()
            self.say(f"Prise ajoutée : {os.path.basename(p)}", ok=True)
        else:
            self.say("Aucune prise enregistrée.")

    def extract_selected(self):
        """Extrait le son des plans de la timeline (découpes, vitesse, volume), en arrière-plan avec barre de progression."""
        if project_duration(self.proj) < 0.15 or not any(
            (self.proj.get("tracks") or {}).get(tr) for tr in ("video", "dessus", "son", "musique")
        ):
            self.say("Ajoute au moins un plan sur la timeline avant d'extraire le son.")
            return
        name = self.proj.get("name") or "son"
        dest = os.path.join(_projects_dir(), "exports", name + ".mp3")
        try:
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            cmd, dur = Composer(copy.deepcopy(self.proj)).build_cmd(dest, "mp3")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Extraction impossible :\n{e}", parent=self)
            return

        def ok():
            if not os.path.isfile(dest) or os.path.getsize(dest) < 200:
                messagebox.showerror(APP_NAME, "Extraction impossible : le fichier MP3 est vide.", parent=self)
                return
            self.last_extract = dest
            info = probe(dest)
            got = float(info.get("duration") or 0)
            self.say(f"Son extrait ({got:.1f} s) : {dest}", ok=True)
            if not self.auto:
                messagebox.showinfo(APP_NAME, f"Le son est prêt ({got:.1f} s) :\n{dest}", parent=self)

        def err(e):
            if not self.auto:
                messagebox.showerror(APP_NAME, f"Extraction impossible :\n{e[-400:]}", parent=self)
            self.say("Extraction impossible.")

        self.run_job("🎼 Extraction du son…", cmd, dur, ok, err)

    def export_dialog(self):
        if project_duration(self.proj) < 0.15 or not any(self.proj["tracks"].values()):
            self.say("Ajoute au moins un plan avant d'exporter.")
            return
        win = tk.Toplevel(self)
        win.title("Exporter — La Régie")
        win.configure(bg=C_PANEL)
        win.transient(self)
        win.geometry("540x500")
        try:
            win.minsize(480, 420)
        except Exception:
            pass
        tk.Label(win, text="Exporter ton film", bg=C_PANEL, fg=C_HI, font=FONT_TITLE).pack(anchor="w", padx=16, pady=(14, 4))
        tk.Label(win, text="Tout se fabrique ici, sur ton PC. Rien n'est envoyé ailleurs.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM).pack(anchor="w", padx=16)
        var = tk.StringVar(value="mp4")
        for key, lab, _ext in PRESETS:
            tk.Radiobutton(win, text=lab, value=key, variable=var, bg=C_PANEL, fg=C_FG,
                           selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_UI, anchor="w").pack(anchor="w", padx=24, pady=1)
        frow = tk.Frame(win, bg=C_PANEL)
        frow.pack(fill="x", padx=16, pady=(6, 0))
        tk.Label(frow, text="Cadre :", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(side="left")
        cur_ratio = self.proj.get("ratio") or "16:9"
        frames = [f"Comme le projet ({cur_ratio})"] + [f"{k} · {l}" for k, l, *_r in RATIOS if k != cur_ratio]
        var_frame = tk.StringVar(value=frames[0])
        cbx = ttk.Combobox(frow, textvariable=var_frame, values=frames, state="readonly", width=28, font=FONT_SM)
        cbx.pack(side="left", padx=6)
        Tip(cbx, "Exporter aussi en 9:16 (Reels, TikTok) ou en carré : les textes et calques gardent leur place relative.")
        dest0 = os.path.join(_projects_dir(), "exports", (self.proj.get("name") or "film") + ".mp4")
        var_path = tk.StringVar(value=dest0)
        row = tk.Frame(win, bg=C_PANEL)
        row.pack(fill="x", padx=16, pady=8)
        tk.Entry(row, textvariable=var_path, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat").pack(side="left", fill="x", expand=True, ipady=4)
        def _browse():
            ext = dict((k, e) for k, _l, e in PRESETS)[var.get()]
            p = filedialog.asksaveasfilename(parent=win, title="Enregistrer l'export", defaultextension=ext,
                                             initialfile=os.path.basename(var_path.get()),
                                             filetypes=[(ext, "*" + ext), ("Tous", "*.*")])
            if p:
                var_path.set(p)
        big_btn(row, "Choisir…", _browse, side="left", padx=6)
        prog = ttk.Progressbar(win, mode="determinate", maximum=100)
        prog.pack(fill="x", padx=16, pady=(10, 4))
        msg = tk.Label(win, text="Quand tu es prêt, lance l'export. La barre t'encourage jusqu'au bout.",
                       bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=480, justify="left")
        msg.pack(fill="x", padx=16)
        btns = tk.Frame(win, bg=C_PANEL)
        btns.pack(fill="x", padx=16, pady=12)

        def go():
            dest = var_path.get().strip()
            preset = var.get()
            ext = dict((k, e) for k, _l, e in PRESETS)[preset]
            if not dest.lower().endswith(ext):
                dest = os.path.splitext(dest)[0] + ext
                var_path.set(dest)
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            pr = copy.deepcopy(self.proj)
            fsel = var_frame.get()
            if not fsel.startswith("Comme"):
                key = fsel.split(" ")[0]
                for k, _l, _a, _b, rw, rh in RATIOS:
                    if k == key:
                        pr["ratio"], pr["width"], pr["height"] = k, rw, rh
                        if key not in os.path.basename(dest):
                            dest = os.path.splitext(dest)[0] + "_" + key.replace(":", "x") + ext
                            var_path.set(dest)
            try:
                cmd, dur = Composer(pr).build_cmd(dest, preset)
            except Exception as e:
                messagebox.showerror(APP_NAME, str(e), parent=win)
                return

            def work():
                try:
                    def cb(pct, text):
                        self.after(0, lambda: (prog.configure(value=int(pct * 100)), msg.configure(text=f"{int(pct * 100)} % — {text}", fg=C_HI)))
                    run_ffmpeg_progress(cmd, dur, cb)
                    self.after(0, lambda: self._export_done(win, dest, True, ""))
                except Exception as e:
                    self.after(0, lambda: self._export_done(win, dest, False, str(e)))

            big_btn(btns, "…", lambda: None)
            threading.Thread(target=work, daemon=True).start()

        big_btn(btns, "⬆  Lancer l'export", go, gold=True, side="right")
        big_btn(btns, "Annuler", win.destroy, side="right")
        try:
            win.grab_set()
        except Exception:
            pass

    def _export_done(self, win, dest, ok, err):
        if ok and os.path.isfile(dest):
            self.last_export = dest
            try:
                win.destroy()
            except Exception:
                pass
            self.say(f"Export terminé : {os.path.basename(dest)}", ok=True)
            if not self.auto and messagebox.askyesno(APP_NAME, f"C'est prêt !\n\n{dest}\n\nTu veux l'ouvrir maintenant ?", parent=self):
                try:
                    if lect is not None:
                        lect.open_media_player(self, dest, title="Régie — " + os.path.basename(dest), volume=int(self.vol_var.get()))
                    else:
                        os.startfile(dest)  # type: ignore[attr-defined]
                except Exception:
                    pass
        else:
            messagebox.showerror(APP_NAME, "L'export n'a pas abouti.\n\n" + (err or "Essaie un extrait plus court, ou un autre format."), parent=win or self)

    def send_grimoire(self):
        src = getattr(self, "last_export", "") or ""
        if not src or not os.path.isfile(src):
            if messagebox.askyesno(APP_NAME, "Il faut d'abord exporter le film.\n\nLancer l'export maintenant ?", parent=self):
                self.export_dialog()
            return
        try:
            from archiveur_parties.a02_pont_grimoire import (
                gr_add_subject, gr_connect, gr_path, gr_subjects,
            )
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Le pont vers le Grimoire est introuvable :\n{e}", parent=self)
            return
        # simple subject picker
        win = tk.Toplevel(self)
        win.title("Envoyer au Grimoire")
        win.configure(bg=C_PANEL)
        win.geometry("520x480")
        win.transient(self)
        tk.Label(win, text="📚 Dans quel sujet du Grimoire ?", bg=C_PANEL, fg=C_HI, font=FONT_TITLE).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(win, text=os.path.basename(src), bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=12)
        try:
            c = gr_connect()
            subs = gr_subjects(c)
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Grimoire inaccessible :\n{e}", parent=self)
            win.destroy()
            return
        fr = tk.Frame(win, bg=C_PANEL)
        fr.pack(fill="both", expand=True, padx=12, pady=8)
        tv = ttk.Treeview(fr, show="tree", selectmode="browse")
        tv.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        sb.pack(side="right", fill="y")
        tv.configure(yscrollcommand=sb.set)
        kids: Dict[Any, list] = {}
        for s in subs:
            kids.setdefault(s.get("parent_id"), []).append(s)

        def walk(pid, node):
            for s in kids.get(pid, []):
                tv.insert(node, "end", iid=str(s["id"]), text=f"{s.get('icon') or '📁'}  {s['name']}", open=True)
                walk(s["id"], str(s["id"]))
        walk(None, "")
        target = next((s["id"] for s in subs if s["name"] == "À classer"), None)
        if target and tv.exists(str(target)):
            tv.selection_set(str(target))
            tv.see(str(target))

        def ok():
            sel = tv.selection()
            if not sel:
                messagebox.showinfo(APP_NAME, "Choisis un sujet.", parent=win)
                return
            sid = int(sel[0])
            try:
                iid = gr_add_local_media(c, sid, src, title=self.proj.get("name") or os.path.basename(src),
                                         note="Exporté depuis La Régie (studio de montage).")
            except Exception as e:
                messagebox.showerror(APP_NAME, f"Envoi impossible :\n{e}", parent=win)
                return
            try:
                c.close()
            except Exception:
                pass
            win.destroy()
            self.say(f"Fiche créée dans le Grimoire (n° {iid}).", ok=True)
            messagebox.showinfo(APP_NAME, "C'est dans le Grimoire !\nOuvre le Grimoire pour voir la fiche.", parent=self)

        bar = tk.Frame(win, bg=C_PANEL)
        bar.pack(fill="x", padx=12, pady=8)
        big_btn(bar, "📚  Envoyer", ok, gold=True, side="right")
        big_btn(bar, "Annuler", lambda: (c.close(), win.destroy()), side="right")

    def save_project(self, path: Optional[str] = None):
        path = path or self.project_path
        if not path:
            path = filedialog.asksaveasfilename(
                parent=self, title="Sauver le projet", defaultextension=".regie.json",
                initialdir=os.path.join(_projects_dir(), "projets"),
                filetypes=[("Projet Régie", "*.regie.json"), ("JSON", "*.json")],
            )
            if not path:
                return
        self.project_path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.proj, f, ensure_ascii=False, indent=2)
        self.dirty = False
        self.lbl_name.configure(text=self.proj.get("name") or os.path.basename(path))
        self.say(f"Projet enregistré : {os.path.basename(path)}", ok=True)

    def open_project(self):
        path = filedialog.askopenfilename(
            parent=self, title="Ouvrir un projet",
            initialdir=os.path.join(_projects_dir(), "projets"),
            filetypes=[("Projet Régie", "*.regie.json"), ("JSON", "*.json")],
        )
        if path:
            self._load_project(path)

    def _load_project(self, path: str):
        try:
            self.playing = False
            self._stop_scene_playback()
            self._stop_player_hard()
            self._set_play_button(False)
        except Exception:
            pass
        with open(path, encoding="utf-8") as f:
            self.proj = normalize_project(json.load(f))
        self.project_path = path
        self.selected_id = None
        try:
            self.var_duck.set(bool(self.proj.get("duck")))
            if hasattr(self, "var_clean_audio"):
                self.var_clean_audio.set(bool(self.proj.get("clean_audio")))
            if hasattr(self, "var_trim_silence"):
                self.var_trim_silence.set(bool(self.proj.get("trim_silence")))
            self.refresh_inspector()
            if self._tab == "sources":
                self.refresh_sources()
        except Exception:
            pass
        self.dirty = False
        self.lbl_name.configure(text=self.proj.get("name") or os.path.basename(path))
        self.var_ratio.set(self.proj.get("ratio") or "16:9")
        self.lbl_ratio.configure(text=self.proj.get("ratio") or "16:9")
        self.lbl_canvas.configure(text=f"{self.proj.get('width')} × {self.proj.get('height')}")
        self.refresh_bin()
        self.playhead = 0.0
        self._preview_clip = None
        try:
            self.pos_var.set(0.0)
        except Exception:
            pass
        self._refresh_times()
        self.fit_timeline()
        self.timeline.redraw()
        self.show_still()
        self.say("Projet ouvert.", ok=True)

    def on_close(self):
        if self._live:
            live = self._live
            self._live = None
            for _k, p, _d in live.get("procs") or []:
                try:
                    p.stdin.write(b"q")
                    p.stdin.flush()
                    p.wait(timeout=3)
                except Exception:
                    try:
                        p.terminate()
                    except Exception:
                        pass
        self.playing = False
        self._stop_player_hard()
        kill_all_regie_audio()
        if self._rec_proc and self._rec_proc.poll() is None:
            try:
                self._rec_proc.terminate()
            except Exception:
                pass
        if self.dirty and not self.auto:
            r = messagebox.askyesnocancel(APP_NAME, "Le projet a changé. Tu veux le sauver avant de fermer ?", parent=self)
            if r is None:
                return
            if r:
                self.save_project()
        self.destroy()

    # ----- automated test (GUI, no leftover window)
    def _run_auto(self):
        cfg = self.auto
        if cfg.get("mode") == "shot":
            self.after(int(cfg.get("wait") or 2500), self._auto_shot_only)
            return
        shot = cfg.get("screenshot") or ""
        out = cfg.get("out") or ""
        try:
            if not self.proj["tracks"]["video"]:
                raise RuntimeError("aucun média chargé")
            c = self.proj["tracks"]["video"][0]
            # short project: 8 seconds from 0:30 if long enough, else from start
            src_dur = float(c.get("src_dur") or clip_media_dur(c))
            if src_dur > 45:
                c["src_in"], c["src_out"] = 30.0, 42.0
            else:
                c["src_in"], c["src_out"] = 0.0, min(8.0, src_dur)
            c["start"] = 0.0
            c["fade_in"], c["fade_out"] = 0.4, 0.4
            # title
            t = default_clip(kind="text", text="La Régie — essai")
            t["start"] = 0.5
            t["src_out"] = 4.0
            t["position"] = "bas"
            self.proj["tracks"]["texte"].append(t)
            self.proj["name"] = "essai-regie"
            self._refresh_times()
            self.fit_timeline()
            self.playhead = 1.0
            self.show_still()
            self.update_idletasks()
            if shot and HAS_PIL:
                self.after(400, lambda: self._auto_shot_and_export(shot, out))
            else:
                self.after(200, lambda: self._auto_export(out))
        except Exception as e:
            self._auto_result = {"ok": False, "error": str(e)}
            self.after(200, self.destroy)

    def _grab(self, path: str, target=None) -> bool:
        try:
            from PIL import ImageGrab
            wd = target or self
            wd.update()
            x, y = max(0, wd.winfo_rootx()), max(0, wd.winfo_rooty())
            w, h = wd.winfo_width(), wd.winfo_height()
            full = ImageGrab.grab()
            # écran mis à l'échelle (ex. 150 %) : Pillow capture en pixels réels
            sx = full.width / max(1, self.winfo_screenwidth())
            sy = full.height / max(1, self.winfo_screenheight())
            im = full.crop((int(x * sx), int(y * sy), int(min(full.width, (x + w) * sx)), int(min(full.height, (y + h) * sy))))
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            im.save(path)
            return True
        except Exception:
            logger.exception("grab")
            return False

    def _layout_report(self) -> Dict[str, Any]:
        """Vérifie qu'aucun bouton important n'est coupé par le bord de la fenêtre."""
        self.update_idletasks()
        wx, wy = self.winfo_rootx(), self.winfo_rooty()
        ww, wh = self.winfo_width(), self.winfo_height()
        cut, seen = [], 0

        def walk(wd):
            nonlocal seen
            for ch in wd.winfo_children():
                if isinstance(ch, tk.Toplevel):
                    continue
                if isinstance(ch, (tk.Button, ttk.Combobox)) and ch.winfo_ismapped():
                    # seulement les zones fixes (barres) : les panneaux défilants peuvent dépasser
                    node, in_scroll = ch, False
                    while node is not None:
                        if isinstance(node, ScrollFrame):
                            in_scroll = True
                            break
                        node = node.master
                    if not in_scroll:
                        seen += 1
                        x1, y1 = ch.winfo_rootx() - wx, ch.winfo_rooty() - wy
                        x2, y2 = x1 + ch.winfo_width(), y1 + ch.winfo_height()
                        if x1 < -1 or y1 < -1 or x2 > ww + 1 or y2 > wh + 1 or ch.winfo_width() < 12:
                            cut.append(str(ch.cget("text"))[:20])
                walk(ch)

        walk(self)
        return {"window": [ww, wh], "state": str(self.state()), "buttons_checked": seen, "buttons_cut": cut,
                "left_panel": bool(self._left_wrap.winfo_manager()), "right_panel": self._right_shown(),
                "stage": [self.stage.winfo_width(), self.stage.winfo_height()], "timeline_h": self.timeline.winfo_height(),
                "timeline_row": self.timeline.row}

    def _auto_shot_only(self):
        cfg = self.auto
        log: Dict[str, Any] = {"ok": False}
        try:
            if cfg.get("at") is not None:
                self.seek(float(cfg["at"]))
            if cfg.get("tab"):
                self.show_tab(cfg["tab"])
            sel = cfg.get("select") or ""
            if ":" in sel:
                tr, idx = sel.split(":", 1)
                clips = self.proj["tracks"].get(tr) or []
                if clips:
                    self.select_clip(clips[min(int(idx), len(clips) - 1)]["id"])
            self.show_still()
            self.update()
            log["layout"] = self._layout_report()
            dlg_kind = cfg.get("dialog") or ""
            dlg_win = None
            if dlg_kind == "diaporama":
                dlg_win = self.open_slideshow_dialog()
            elif dlg_kind == "vignette":
                dlg_win = self.open_thumbnail_dialog()
            elif dlg_kind == "voix":
                dlg_win = self.open_tts_dialog()
            elif dlg_kind == "carte":
                dlg_win = self.open_link_card_dialog(str(cfg.get("url") or ""))
            if dlg_win is not None:
                dlg_win.update()
                time.sleep(0.35)
                dlg_win.update()
            shot = cfg.get("screenshot") or ""
            if shot:
                log["shot"] = shot if self._grab(shot, target=dlg_win or self) else ""
            if dlg_win is not None:
                try:
                    dlg_win.destroy()
                except Exception:
                    pass
            log["ok"] = True
        except Exception as e:
            log["error"] = str(e)
            logger.exception("auto shot")
        self._auto_result = log
        if cfg.get("rec_demo"):
            self.after(200, lambda: self._auto_rec_demo(float(cfg["rec_demo"])))
            return
        self._auto_write_log(log)
        self.after(300, self.destroy)

    def _auto_rec_demo(self, secs: float):
        """Démo d'enregistrement avec les mires ffmpeg (aucun vrai micro ni caméra)."""
        log = self._auto_result
        self._rec_test = True
        self._devices_done(*self._devices)
        self.var_mic.set(REC_TEST_MIC)
        self.var_cam.set(REC_TEST_CAM)
        self.seek(float(self.auto.get("rec_at") or 2.0))
        log["rec_start_playhead"] = self.playhead
        self.rec_toggle()
        shot2 = (self.auto.get("screenshot") or "").replace(".png", "_countdown.png")

        def mid_countdown():
            if shot2:
                self._grab(shot2)
        self.after(1300, mid_countdown)

        def during():
            log["recording"] = bool(self._live)
            if shot2:
                self._grab(shot2.replace("_countdown.png", "_recording.png"))
        self.after(int(3600 + secs * 500), during)
        self.after(int(3600 + secs * 1000), self.rec_stop)

        def check(n=0):
            if getattr(self, "_last_rec", None) or n > 60:
                log["rec"] = getattr(self, "_last_rec", None)
                if shot2:
                    self._grab(shot2.replace("_countdown.png", "_after.png"))
                self._auto_write_log(log)
                self.after(300, self.destroy)
                return
            self.after(250, lambda: check(n + 1))
        self.after(int(3800 + secs * 1000), check)

    def _auto_write_log(self, log):
        path = (self.auto or {}).get("log") or os.path.join(tempfile.gettempdir(), "regie_auto.json")
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=2, default=str)
        except Exception:
            pass

    def _auto_shot_and_export(self, shot, out):
        try:
            self.update()
            x, y = self.winfo_rootx(), self.winfo_rooty()
            w, h = self.winfo_width(), self.winfo_height()
            # grab window via ffmpeg gdigrab offset if windows, else pillow of stage
            if HAS_PIL:
                try:
                    import ctypes
                    from ctypes import wintypes
                    # stage screenshot only is safer (no extra deps)
                    self.video.update()
                    if self._photo is not None:
                        # also try ImageGrab
                        try:
                            from PIL import ImageGrab
                            im = ImageGrab.grab(bbox=(x, y, x + w, y + h))
                            os.makedirs(os.path.dirname(shot) or ".", exist_ok=True)
                            im.save(shot)
                        except Exception:
                            ImageTk.getimage(self._photo).save(shot) if hasattr(ImageTk, "getimage") else None
                except Exception:
                    pass
        except Exception:
            logger.exception("screenshot")
        self._auto_export(out)

    def _auto_export(self, out):
        dest = out or os.path.join(tempfile.gettempdir(), "regie_essai.mp4")
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        log = {"ok": False, "dest": dest}
        try:
            cmd, dur = Composer(self.proj).build_cmd(dest, "mp4")
            run_ffmpeg_progress(cmd, dur, None)
            log["ok"] = os.path.isfile(dest) and os.path.getsize(dest) > 1000
            log["size"] = os.path.getsize(dest) if os.path.isfile(dest) else 0
            log["duration_cmd"] = dur
            if log["ok"]:
                info = probe(dest)
                log["out_duration"] = info.get("duration")
                log["out_wh"] = (info.get("width"), info.get("height"))
            # MP3 = son de la timeline (extrait / plans), pas le fichier source entier
            mp3 = os.path.splitext(dest)[0] + ".mp3"
            try:
                acmd, adur = Composer(self.proj).build_cmd(mp3, "mp3")
                run_ffmpeg_progress(acmd, adur, None)
                log["mp3"] = mp3
                log["mp3_ok"] = os.path.isfile(mp3) and os.path.getsize(mp3) > 500
            except Exception as e:
                log["mp3_error"] = str(e)
        except Exception as e:
            log["error"] = str(e)
            logger.exception("auto export")
        self._auto_result = log
        path = (self.auto or {}).get("log") or os.path.join(tempfile.gettempdir(), "regie_auto.json")
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        self.after(200, self.destroy)


def gr_add_local_media(conn, sid: int, path: str, title: str = "", note: str = "") -> int:
    """Crée une fiche Grimoire à partir d'un fichier local (export de La Régie)."""
    from archiveur_parties.a02_pont_grimoire import (
        gr_copy_file, gr_data_dir, gr_now, gr_unique_path, _gr_is_audio,
    )
    dest_dir = os.path.join(gr_data_dir(), "medias", str(sid))
    os.makedirs(dest_dir, exist_ok=True)
    dest = gr_unique_path(dest_dir, os.path.basename(path))
    gr_copy_file(path, dest)
    rel = f"medias/{sid}/{os.path.basename(dest)}"
    typ = "audio" if _gr_is_audio(os.path.basename(dest)) else "video"
    title = (title or os.path.splitext(os.path.basename(path))[0])[:300]
    body_note = note or "Fichier ajouté depuis La Régie."
    body = json.dumps({"v": 1, "runs": [[body_note, []]]}, ensure_ascii=False, separators=(",", ":"))
    meta = {"filename": os.path.basename(dest), "size": os.path.getsize(dest), "source_regie": True, "fetched": gr_now()}
    now = gr_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        srt = conn.execute("SELECT COALESCE(MAX(sort),0)+1 FROM items WHERE subject_id=?", (sid,)).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO items(subject_id,type,title,body,body_text,url,file,source,author,tags,extracted,meta,sort,created,updated) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, typ, title, body, body_note, "", rel, "Régie", "", "", "", json.dumps(meta, ensure_ascii=False), srt, now, now),
        )
        iid = int(cur.lastrowid)
        try:
            conn.execute("INSERT INTO fts(rowid,title,body,extracted,tags,source,url) VALUES(?,?,?,?,?,?,?)",
                         (iid, title, body_note, "", "", "Régie", ""))
        except Exception:
            pass
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return iid


def launch_self(*args: str) -> bool:
    try:
        import padawan_commun as pc
        return bool(pc.launch("regie", *args))
    except Exception:
        script = os.path.join(HERE, "padawan_regie.py")
        kw: Dict[str, Any] = {"cwd": HERE}
        if IS_WIN:
            kw["creationflags"] = CREATE_NO_WINDOW
        subprocess.Popen([sys.executable, script, *[str(a) for a in args]], **kw)
        return True


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=f"La Régie — studio de création Padawan ({VERSION_LABEL})")
    p.add_argument("--media", action="append", default=[], help="Fichier à charger")
    p.add_argument("--project", default="", help="Projet .regie.json")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--auto-test", default="", help="Média pour un essai automatique (ferme la fenêtre à la fin)")
    p.add_argument("--out", default="")
    p.add_argument("--screenshot", default="")
    p.add_argument("--log", default="")
    p.add_argument("--geometry", default="", help="Taille de fenêtre, ex. 1024x600 (sinon : plein écran)")
    p.add_argument("--rec-test", action="store_true", help="Ajoute des sources d'essai (mires ffmpeg) au lieu d'un vrai micro/caméra")
    p.add_argument("--shot", default="", help="Capture de la fenêtre puis fermeture (tests)")
    p.add_argument("--shot-select", default="", help="piste:index à sélectionner avant la capture")
    p.add_argument("--shot-tab", default="")
    p.add_argument("--shot-at", type=float, default=None)
    p.add_argument("--shot-wait", type=int, default=2500)
    p.add_argument("--shot-dialog", default="", help="Ouvre un dialogue (diaporama|vignette|voix) avant la capture")
    p.add_argument("--rec-demo", type=float, default=0.0, help="Démo d'enregistrement (secondes) avec les mires d'essai")
    p.add_argument("--rec-at", type=float, default=2.0)
    args = p.parse_args(argv)
    if args.selftest:
        return _selftest()
    if tk is None:
        print("tkinter est requis.", file=sys.stderr)
        return 2
    media = list(args.media)
    auto = None
    if args.auto_test:
        media = [args.auto_test] + media
        auto = {"screenshot": args.screenshot, "out": args.out, "log": args.log}
        # silence preview
    elif args.shot or args.rec_demo:
        auto = {"mode": "shot", "screenshot": args.shot, "log": args.log, "select": args.shot_select, "tab": args.shot_tab,
                "at": args.shot_at, "wait": args.shot_wait, "rec_demo": args.rec_demo, "rec_at": args.rec_at, "dialog": args.shot_dialog}
    enable_dpi_awareness()
    logging.basicConfig(level=logging.WARNING)
    app = RegieApp(media=media, project=args.project or None, auto=auto, geometry=args.geometry,
                   rec_test=bool(args.rec_test or args.rec_demo))
    app.mainloop()
    if auto:
        res = getattr(app, "_auto_result", {"ok": False, "error": "pas de résultat"})
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    return 0


def _selftest() -> int:
    proj = empty_project("test")
    c = default_clip(kind="text", text="Bonjour")
    c["start"] = 0
    c["src_out"] = 3
    proj["tracks"]["texte"].append(c)
    assert project_duration(proj) >= 3
    left, right = split_clip(c, 1.5)
    assert abs(clip_timeline_dur(left) - 1.5) < 0.05
    # composer without media should still build a color+drawtext command
    try:
        cmd, dur = Composer(proj).build_cmd(os.path.join(tempfile.gettempdir(), "t.mp4"), "mp4")
        assert find_ffmpeg() is None or cmd[0]
        assert dur >= 1
    except RuntimeError as e:
        if "ffmpeg" not in str(e).lower():
            raise
    # 2.0 : calques, textes placés, effets, ducking, ancien projet
    old = {"v": 1, "name": "ancien", "ratio": "16:9", "width": 1920, "height": 1080, "bg": "#000000", "fps": 30,
           "tracks": {"texte": [dict(c)], "video": [], "son": [], "musique": []},
           "muted": {"texte": False, "video": False, "son": False, "musique": False},
           "locked": {"texte": False, "video": False, "son": False, "musique": False}}
    n = normalize_project(json.loads(json.dumps(old)))
    assert all(k in n["tracks"] for k in TRACK_KEYS) and n["tracks"]["texte"][0]["text"] == "Bonjour"
    p2 = empty_project("t2")
    p2["tracks"]["texte"].append(new_text_clip("C'est 100% : top", "titre", 0, 3))
    p2["tracks"]["texte"].append(new_text_clip(source_text("Wikipédia", "https://fr.wikipedia.org/wiki/Test"), "source", 1, 3))
    p2["tracks"]["effets"] += [new_fx_clip("zoom", 0.5), new_fx_clip("flash", 1.0), new_fx_clip("secousse", 2.0)]
    try:
        vf, lab, _ia, _ix = Composer(p2)._video_chain(640, 360, 15, 0.0)
        assert "zoompan" in vf and "drawtext=textfile" in vf and "eq=brightness" in vf and "crop=640:360" in vf
    except RuntimeError:
        pass
    v, a = parse_dshow_devices('[dshow @ 0] "Integrated Camera" (video)\n[dshow @ 0]   Alternative name "@device_pnp_x"\n'
                               '[dshow @ 0] "Microphone (Realtek)" (audio)\n')
    assert v == ["Integrated Camera"] and a == ["Microphone (Realtek)"], (v, a)
    v, a = parse_dshow_devices('[dshow @ 0] DirectShow video devices\n[dshow @ 0]  "Cam X"\n[dshow @ 0] DirectShow audio devices\n[dshow @ 0]  "Mic Y"\n')
    assert v == ["Cam X"] and a == ["Mic Y"], (v, a)
    cmd = rec_command("ffmpeg", "mic", REC_TEST_MIC, "x.wav")
    assert "lavfi" in cmd and "dshow" not in cmd
    cmd = rec_command("ffmpeg", "cam", "Integrated Camera", "x.mp4")
    assert "dshow" in cmd and "video=Integrated Camera" in cmd
    assert source_text("Titre", "https://www.exemple.org/page").endswith("exemple.org/page")
    # 2.1 : bulle à pointe, bandeau présentateur, carton chapitre, son propre, coupe des silences, vignette, diaporama
    assert "proto" not in VERSION_LABEL.lower() and VERSION == "2.1"
    p21 = empty_project("t21")
    p21["clean_audio"] = True
    p21["trim_silence"] = True
    p21["tracks"]["texte"].append(new_text_clip("Salut les créateurs !", "bulle", 0, 3))
    p21["tracks"]["texte"].append(new_text_clip("Marc Sévigny | Tutoriel Arduino", "bandeau", 0.5, 3))
    p21["tracks"]["texte"].append(new_text_clip("Partie 1 | Les bases", "chapitre", 1.0, 2.5))
    if HAS_PIL:
        for tc in p21["tracks"]["texte"]:
            gp, gw, gh, bx, by = render_graphic_text_png(tc, 640, 360)
            assert os.path.isfile(gp) and gw > 20 and gh > 20
        th_out = os.path.join(tempfile.gettempdir(), "regie_selftest_thumb.png")
        im_th = render_thumbnail(None, "Mon super sujet", "Expliqué simplement", "TUTO", "impact", out_path=th_out)
        assert im_th.size == (1280, 720) and os.path.isfile(th_out)
        os.remove(th_out)
    try:
        vf21, _lab21, ia21, _ix21 = Composer(p21)._video_chain(640, 360, 15, 0.0, animate=True)
        assert "overlay=" in vf21 and "fade=t=in" in vf21 and len(ia21) >= 6
        # test son propre + coupe des silences dans _audio_chain
        dummy_wav = os.path.join(tempfile.gettempdir(), "regie_selftest_voix.wav")
        if find_ffmpeg():
            subprocess.run([find_ffmpeg(), "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
                            "-f", "lavfi", "-i", "sine=f=440:d=1.2", dummy_wav], **_hidden_kwargs(), timeout=15)
            ac = default_clip(dummy_wav, "audio")
            ac["src_out"] = 1.2
            ac["has_audio"] = True
            p21["tracks"]["son"].append(ac)
            _vf, _vl, _ia, ix_a = Composer(p21)._video_chain(640, 360, 15, 0.0)
            af, alab = Composer(p21)._audio_chain(ix_a, 0.0)
            assert alab == "aout" and "highpass=f=80" in af and "afftdn=" in af and "loudnorm=" in af and "silenceremove=" in af
            # test diaporama express (2 photos générées via Pillow)
            if HAS_PIL:
                img1 = os.path.join(tempfile.gettempdir(), "regie_st_p1.png")
                img2 = os.path.join(tempfile.gettempdir(), "regie_st_p2.png")
                sl_out = os.path.join(tempfile.gettempdir(), "regie_st_slide.mp4")
                Image.new("RGB", (640, 360), (20, 60, 120)).save(img1)
                Image.new("RGB", (640, 360), (120, 50, 30)).save(img2)
                build_slideshow([img1, img2], sl_out, dur_per_photo=1.5, ken_burns=True, crossfade=0.4, width=640, height=360, fps=15)
                assert os.path.isfile(sl_out) and os.path.getsize(sl_out) > 2000
                for tmp in (img1, img2, sl_out):
                    os.remove(tmp)
            os.remove(dummy_wav)
    except RuntimeError as e:
        if "ffmpeg" not in str(e).lower():
            raise
    # 2.1 : cartes de lien (Open Graph hors-ligne, génération Pillow, ajout Par-dessus)
    og_html = ('<html><head><title>Titre &amp; repli</title>'
               '<meta content="Titre OG" property="og:title">'
               "<meta name='twitter:description' content='Un extrait public'>"
               '<meta property="og:image" content="/img/photo.jpg">'
               '<meta property="og:site_name" content="Mon Journal"></head><body></body></html>')
    og = parse_open_graph(og_html, "https://exemple.org/article/1")
    assert og["title"] == "Titre OG" and og["description"] == "Un extrait public", og
    assert og["image"] == "https://exemple.org/img/photo.jpg" and og["site_name"] == "Mon Journal", og
    assert parse_open_graph("<title>Titre &amp; repli</title>")["title"] == "Titre & repli"
    assert detect_link_site("https://youtu.be/dQw4w9WgXcQ") == "youtube" and youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert detect_link_site("https://x.com/a/status/1") == "x" and detect_link_site("https://fr.wikipedia.org/wiki/Lumière") == "wikipedia"
    assert looks_like_url("https://fr.wikipedia.org/wiki/A") and not looks_like_url("bonjour tout le monde")
    if HAS_PIL:
        card_png = os.path.join(tempfile.gettempdir(), "regie_selftest_carte.png")
        cim = render_link_card("Wikipédia", "La lumière", "Rayonnement électromagnétique visible par l'œil humain.", "Wikipédia", "fr.wikipedia.org", "", "sombre", "wikipedia")
        cim.save(card_png, "PNG")
        assert cim.mode == "RGBA" and cim.getpixel((0, 0))[3] == 0 and os.path.isfile(card_png)
        pc = empty_project("carte")
        oc = new_overlay_clip(card_png, 1.0, pc, "carre")
        oc.update({"ov_border": False, "src_out": 5.0})
        pc["tracks"]["dessus"].append(oc)
        assert pc["tracks"]["dessus"][0]["ov_shape"] == "carre" and abs(clip_timeline_dur(oc) - 5.0) < 0.01
        try:
            vfc, _l, _ia, _ix = Composer(pc)._video_chain(640, 360, 15, 0.0)
            assert "overlay=" in vfc
        except RuntimeError as e:
            if "ffmpeg" not in str(e).lower():
                raise
        os.remove(card_png)
    print("selftest OK", VERSION, VERSION_LABEL)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
