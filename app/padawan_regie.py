# -*- coding: utf-8 -*-
"""La Régie — studio de montage local de la suite Padawan.

Tout reste sur l'appareil : aucun compte, aucun téléversement, aucune dépendance
payante. ffmpeg (déjà fourni par l'Archiveur) assemble le projet. L'aperçu
réutilise le moteur du lecteur (zone fixe, barre toujours visible).

VERSION lue par le Tableau de bord.
"""
from __future__ import annotations

import argparse
import copy
import json
import logging
import os
import queue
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
    from PIL import Image, ImageDraw, ImageFont, ImageTk  # type: ignore
    HAS_PIL = True
except Exception:
    Image = ImageDraw = ImageFont = ImageTk = None  # type: ignore
    HAS_PIL = False

try:
    import padawan_lecteur as lect
except Exception:  # pragma: no cover
    lect = None  # type: ignore

VERSION = "1.1"
APP_NAME = "La Régie"
APP_SUB = "studio de montage"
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
C_PLAYHEAD = "#f5c842"
FONT_UI = ("Segoe UI", 11, "bold")
FONT_SM = ("Segoe UI", 9)
FONT_TITLE = ("Segoe UI", 16, "bold")
FONT_MONO = ("Consolas", 11, "bold")

VIDEO_EXTS = (".mp4", ".webm", ".mkv", ".mov", ".m4v", ".avi", ".wmv", ".mpg", ".mpeg", ".flv", ".3gp", ".ts")
AUDIO_EXTS = (".mp3", ".m4a", ".opus", ".flac", ".wav", ".ogg", ".aac", ".wma")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")

RATIOS = [
    ("16:9", "YouTube / écran", 16, 9, 1920, 1080),
    ("9:16", "Reels / TikTok", 9, 16, 1080, 1920),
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
        "tracks": {"texte": [], "video": [], "son": [], "musique": []},
        "muted": {"texte": False, "video": False, "son": False, "musique": False},
        "locked": {"texte": False, "video": False, "son": False, "musique": False},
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


class Composer:
    """Construit et lance la commande ffmpeg d'un projet (export ou aperçu)."""

    def __init__(self, proj: Dict[str, Any]):
        self.proj = proj

    def _inputs(self, clips: List[Dict[str, Any]]) -> Tuple[List[str], Dict[str, int]]:
        args: List[str] = []
        index: Dict[str, int] = {}
        i = 0
        for c in clips:
            if c.get("kind") == "text" or not c.get("path"):
                continue
            p = _ff_path(c["path"])
            key = p + ("#img" if c.get("kind") == "image" else "")
            if key in index:
                continue
            if c.get("kind") == "image":
                dur = max(clip_media_dur(c) + 1.0, 6.0)
                args += ["-loop", "1", "-t", f"{dur:.3f}", "-i", p]
            else:
                args += ["-i", p]
            index[key] = i
            i += 1
        return args, index

    def _all_clips(self) -> List[Dict[str, Any]]:
        out = []
        for tr in ("video", "son", "musique", "texte"):
            out.extend(self.proj["tracks"].get(tr) or [])
        return out

    def _video_chain(self, w: int, h: int, fps: int, start_from: float = 0.0) -> Tuple[str, str, List[str], Dict[str, int]]:
        """Retourne (filter_complex, vlabel, input_args, index)."""
        clips = self._all_clips()
        in_args, index = self._inputs(clips)
        bg = (self.proj.get("bg") or "#000000").lstrip("#")
        if len(bg) != 6:
            bg = "000000"
        dur = max(0.2, project_duration(self.proj) - start_from)
        fc: List[str] = [f"color=c=0x{bg}:s={w}x{h}:d={dur:.3f}:r={fps}[base]"]
        overlays = []
        n = 0
        muted = self.proj.get("muted") or {}
        for c in self.proj["tracks"].get("video") or []:
            if c.get("kind") not in ("video", "image"):
                continue
            p = _ff_path(c.get("path") or "")
            key = p + ("#img" if c.get("kind") == "image" else "")
            if key not in index:
                continue
            inp = index[key]
            t0, t1 = float(c["start"]), clip_end(c)
            if t1 <= start_from:
                continue
            src_in = float(c.get("src_in") or 0)
            if t0 < start_from:
                src_in += (start_from - t0) * (float(c.get("speed") or 1) or 1)
                t0 = start_from
            enable_s, enable_e = t0 - start_from, t1 - start_from
            lab = f"v{n}"
            n += 1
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
            chain.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=bilinear")
            chain.append(f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x{bg}")
            chain.append(f"fps={fps},format=rgba,setsar=1")
            fi, fo = float(c.get("fade_in") or 0), float(c.get("fade_out") or 0)
            td = enable_e - enable_s
            if fi > 0:
                chain.append(f"fade=t=in:st=0:d={min(fi, td / 2):.3f}:alpha=1")
            if fo > 0:
                chain.append(f"fade=t=out:st={max(0, td - fo):.3f}:d={min(fo, td / 2):.3f}:alpha=1")
            fc.append(",".join(chain) + f"[{lab}]")
            overlays.append((lab, enable_s, enable_e))
        cur = "base"
        for i, (lab, a, b) in enumerate(overlays):
            nxt = f"o{i}"
            fc.append(f"[{cur}][{lab}]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[{nxt}]")
            cur = nxt
        # titres
        font = _font_file()
        for c in self.proj["tracks"].get("texte") or []:
            if muted.get("texte"):
                continue
            t0, t1 = float(c["start"]), clip_end(c)
            if t1 <= start_from:
                continue
            a, b = max(0, t0 - start_from), t1 - start_from
            txt = _ff_text(c.get("text") or "")
            if not txt:
                continue
            col = (c.get("color") or "#ffffff").lstrip("#")
            size = int(c.get("font_size") or 52)
            pos = c.get("position") or "bas"
            if pos == "haut":
                y = "h*0.08"
            elif pos == "centre":
                y = "(h-text_h)/2"
            else:
                y = "h*0.82"
            nxt = cur + "t"
            font_opt = f":fontfile='{font}'" if font else ""
            fc.append(
                f"[{cur}]drawtext=text='{txt}':fontsize={size}:fontcolor=0x{col}"
                f"{font_opt}:x=(w-text_w)/2:y={y}:borderw=3:bordercolor=0x000000@0.7"
                f":enable='between(t,{a:.3f},{b:.3f})'[{nxt}]"
            )
            cur = nxt
        return ";".join(fc), cur, in_args, index

    def _audio_chain(self, index: Dict[str, int], start_from: float = 0.0) -> Tuple[str, Optional[str]]:
        muted = self.proj.get("muted") or {}
        parts: List[str] = []
        labels: List[str] = []
        n = 0
        groups = []
        if not muted.get("video"):
            groups.append(("video", 1.0))
        if not muted.get("son"):
            groups.append(("son", 1.0))
        if not muted.get("musique"):
            groups.append(("musique", 1.0))
        for track, _g in groups:
            for c in self.proj["tracks"].get(track) or []:
                if c.get("kind") in ("text", "image"):
                    continue
                if not c.get("path"):
                    continue
                if c.get("kind") == "video" and not c.get("has_audio"):
                    continue
                p = _ff_path(c.get("path") or "")
                key = p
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
                vol = float(c.get("volume") if c.get("volume") is not None else 1)
                if abs(vol - 1) > 0.01:
                    chain.append(f"volume={vol:.3f}")
                if delay_ms > 0:
                    chain.append(f"adelay={delay_ms}|{delay_ms}")
                parts.append(",".join(chain) + f"[{lab}]")
                labels.append(f"[{lab}]")
        if not labels:
            return "", None
        if len(labels) == 1:
            parts.append(f"{labels[0]}anull[aout]")
        else:
            parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[aout]")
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
        w, h = canvas_size(self.proj, "gif" if preset == "gif" else ("mp4_720" if preset == "mp4_720" else "mp4"))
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
        vfilt, vlab, in_args, _ = self._video_chain(w, h, 15, start_from=max(0.0, at))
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




# --------------------------------------------------------------------------- UI helpers
class Tip:
    def __init__(self, widget, text: str):
        self.widget, self.text = widget, text or ""
        if not self.text or widget is None:
            return
        self.tip = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def _show(self, e=None):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 16
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        try:
            tw.attributes("-topmost", True)
        except Exception:
            pass
        tk.Label(
            tw, text=self.text, justify="left", wraplength=420,
            bg="#102038", fg=C_FG, font=FONT_SM, relief="solid", bd=1, padx=8, pady=6,
        ).pack()

    def _hide(self, e=None):
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None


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
class Timeline(tk.Canvas):
    TRACKS = (("texte", "Texte", C_TXT), ("video", "Vidéo", C_VID), ("son", "Son", C_SON), ("musique", "Musique", C_MUS))
    ROW = 42
    HEAD = 78
    PAD_Y = 6

    def __init__(self, master, app: "RegieApp"):
        super().__init__(master, bg="#050814", highlightthickness=0, height=200, cursor="arrow")
        self.app = app
        self.px = 80.0  # pixels / second
        self.scroll_x = 0.0
        self._drag = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._down)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._up)
        self.bind("<Double-Button-1>", self._dbl)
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
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 180)
        proj = self.app.proj
        dur = max(project_duration(proj), 8.0)
        # rules
        self.create_rectangle(0, 0, w, 22, fill="#0a1220", outline="")
        step = 1
        if self.px < 30:
            step = 5
        if self.px < 12:
            step = 10
        t = 0
        while t <= dur + 1:
            x = self.x_at(t)
            if 0 <= x <= w:
                self.create_line(x, 22, x, h, fill="#122036")
                self.create_text(x + 3, 11, text=fmt_ts(t), fill=C_DIM, font=FONT_SM, anchor="w")
            t += step
        y = 22
        for key, label, col in self.TRACKS:
            y1, y2 = y, y + self.ROW
            self.create_rectangle(0, y1, w, y2, fill="#0a1424", outline="#122036")
            self.create_rectangle(0, y1, self.HEAD, y2, fill="#102038", outline=C_LINE)
            self.create_text(8, (y1 + y2) / 2, text=label, fill=C_FG, font=FONT_SM, anchor="w")
            muted = (proj.get("muted") or {}).get(key)
            locked = (proj.get("locked") or {}).get(key)
            self.create_text(self.HEAD - 8, (y1 + y2) / 2, text=("🔇" if muted else "🔊") + (" 🔒" if locked else ""),
                             fill=C_DIM, font=FONT_SM, anchor="e", tags=("tog", f"mute-{key}"))
            for c in proj["tracks"].get(key) or []:
                x1, x2 = self.x_at(float(c["start"])), self.x_at(clip_end(c))
                if x2 < self.HEAD or x1 > w:
                    continue
                x1, x2 = max(x1, self.HEAD), min(x2, w)
                sel = c.get("id") == self.app.selected_id
                fill = col if not sel else C_HI
                self.create_rectangle(x1 + 1, y1 + 5, x2 - 1, y2 - 5, fill=fill, outline="#fff" if sel else "#000",
                                      width=2 if sel else 1, tags=("clip", c["id"]))
                name = c.get("text") or os.path.basename(c.get("path") or "clip")
                if x2 - x1 > 40:
                    self.create_text(x1 + 6, (y1 + y2) / 2, text=name[:40], fill="#fff", font=FONT_SM, anchor="w",
                                     tags=("clip", c["id"]))
            y = y2
        # playhead
        px = self.x_at(self.app.playhead)
        self.create_line(px, 0, px, h, fill=C_PLAYHEAD, width=2, tags="playhead")
        self.create_polygon(px - 6, 2, px + 6, 2, px, 14, fill=C_PLAYHEAD, outline="", tags="playhead")

    def _track_at(self, y: int) -> Optional[str]:
        y0 = 22
        for key, _, _ in self.TRACKS:
            if y0 <= y < y0 + self.ROW:
                return key
            y0 += self.ROW
        return None

    def _clip_id_at(self, x, y) -> Optional[str]:
        for it in self.find_overlapping(x, y, x, y):
            tags = self.gettags(it)
            if "clip" in tags:
                for t in tags:
                    if t not in ("clip", "current"):
                        return t
        return None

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
                self._drag = ("clip", cid, t - float(c["start"]), e.x)
            else:
                self._drag = None
        else:
            self.app.seek(t)
            self._drag = ("head", None, 0, e.x)
        self.redraw()

    def _move(self, e):
        if not self._drag:
            return
        kind, cid, off, _ = self._drag
        if kind == "head":
            self.app.seek(self.time_at(e.x), still=True)
        elif kind == "clip" and cid:
            st = max(0.0, self.time_at(e.x) - off)
            self.app.move_clip(cid, st, push_undo=False)
        self.redraw()

    def _up(self, e):
        if self._drag and self._drag[0] == "clip":
            self.app.push_undo()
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
        # keep playhead stable
        ph = self.app.playhead
        self.scroll_x = max(0, ph * self.px - (ph * old - self.scroll_x))
        self.redraw()
        self.app.zoom_label()


# --------------------------------------------------------------------------- Main app
class RegieApp(tk.Tk if tk is not None else object):  # type: ignore[misc]
    def __init__(self, media: Optional[List[str]] = None, project: Optional[str] = None, auto: Optional[Dict[str, Any]] = None):
        super().__init__()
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
        self._pv = self._pa = None
        self._stop_evt = threading.Event()
        self._full = False
        self._tab = "media"
        self._still_job = None
        self._export_proc = None
        self.title(f"{APP_NAME} — {APP_SUB}")
        self.configure(bg=C_BG)
        try:
            ico = os.path.join(HERE, "padawan_regie.ico")
            if os.path.isfile(ico):
                self.iconbitmap(ico)
        except Exception:
            pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1400, sw - 40), min(900, sh - 60)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 4)}")
        self.minsize(980, 640)
        self._build()
        self._setup_dnd()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(80, lambda: self._boot(media or [], project))
        if self.auto:
            self.after(500, self._run_auto)

    # ----- construction
    def _build(self):
        self._topbar()
        body = tk.Frame(self, bg=C_BG)
        body.pack(fill="both", expand=True)
        self._left(body)
        self._center(body)
        self._right(body)
        self._tools()
        self._timeline()
        self._status()
        self._binds()

    def _topbar(self):
        bar = tk.Frame(self, bg=C_BAR, pady=6, padx=8)
        bar.pack(fill="x")
        tk.Label(bar, text=f"🎬  {APP_NAME}", bg=C_BAR, fg=C_HI, font=FONT_TITLE).pack(side="left", padx=(4, 10))
        self.lbl_name = tk.Label(bar, text="Sans titre", bg=C_BAR, fg=C_FG, font=FONT_UI)
        self.lbl_name.pack(side="left")
        tk.Label(bar, text="  ·  tout reste sur ton appareil", bg=C_BAR, fg=C_DIM, font=FONT_SM).pack(side="left", padx=8)
        big_btn(bar, "⬆  Exporter", self.export_dialog, "Exporter le film (Ctrl+E) — MP4, WebM, GIF ou MP3. Rien n'est envoyé ailleurs.", gold=True, side="right", padx=6)
        big_btn(bar, "📚  Envoyer au Grimoire", self.send_grimoire, "Enregistre d'abord un export, puis crée une fiche dans le Grimoire.", side="right")
        big_btn(bar, "💾  Sauver", self.save_project, "Enregistrer le projet (Ctrl+S). Le projet est un fichier sur ton PC.", side="right")
        big_btn(bar, "📂  Ouvrir", self.open_project, "Ouvrir un projet déjà sauvé (Ctrl+O).", side="right")

    def _left(self, body):
        wrap = tk.Frame(body, bg=C_PANEL, width=280)
        wrap.pack(side="left", fill="y")
        wrap.pack_propagate(False)
        tabs = tk.Frame(wrap, bg=C_BAR)
        tabs.pack(side="left", fill="y")
        self._tab_btns = {}
        for key, label, tip in (
            ("media", "🎞\nMédia", "Ajouter tes vidéos, sons et images."),
            ("rec", "⏺\nEnreg.", "Capturer l'écran ou la webcam (ffmpeg, sans extra)."),
            ("audio", "🎵\nAudio", "Volume, extraction du son, muet."),
            ("texte", "T\nTexte", "Titres et sous-titres sur la piste Texte."),
            ("trans", "🌫\nTrans.", "Fondus et coupes entre les plans."),
            ("fx", "✨\nEffets", "Filtres couleur, vitesse, rotation, recadrage."),
        ):
            b = tk.Button(
                tabs, text=label, command=lambda k=key: self.show_tab(k),
                bg=C_BAR, fg=C_FG, activebackground=C_ACCENT, font=FONT_SM,
                width=7, height=3, relief="flat", bd=0, cursor="hand2", takefocus=0,
            )
            b.pack(fill="x", pady=1)
            Tip(b, tip)
            self._tab_btns[key] = b
        self.tab_body = tk.Frame(wrap, bg=C_PANEL)
        self.tab_body.pack(side="left", fill="both", expand=True)
        self._tabs = {}
        self._build_tab_media()
        self._build_tab_rec()
        self._build_tab_audio()
        self._build_tab_texte()
        self._build_tab_trans()
        self._build_tab_fx()
        self.show_tab("media")

    def _clear_tab(self, parent):
        for w in parent.winfo_children():
            w.destroy()

    def _titled(self, parent, title, blurb):
        tk.Label(parent, text=title, bg=C_PANEL, fg=C_HI, font=FONT_UI, anchor="w").pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(parent, text=blurb, bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=190, justify="left", anchor="w").pack(fill="x", padx=10, pady=(0, 8))

    def _build_tab_media(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["media"] = fr
        self._titled(fr, "Média", "Ajoute tes fichiers. Ils restent sur ton appareil, rien n'est envoyé ailleurs.")
        big_btn(fr, "➕  Ajouter…", self.add_media, "Ouvrir l'explorateur (Ctrl+I). Vidéo, son ou image.", accent=True, fill="x", padx=10)
        filt = tk.Frame(fr, bg=C_PANEL)
        filt.pack(fill="x", padx=8, pady=4)
        self.media_filter = tk.StringVar(value="Tout")
        for lab in ("Tout", "Vidéo", "Audio", "Images"):
            tk.Radiobutton(
                filt, text=lab, value=lab, variable=self.media_filter, command=self.refresh_bin,
                bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w",
            ).pack(anchor="w")
        self.drop = tk.Label(
            fr, text="Clique ici\nou dépose\nun fichier", bg="#0a1424", fg=C_DIM,
            font=FONT_SM, relief="groove", bd=2, pady=18,
        )
        self.drop.pack(fill="x", padx=10, pady=6)
        self.drop.bind("<Button-1>", lambda e: self.add_media())
        Tip(self.drop, "Clique pour choisir un fichier, ou glisse-le ici depuis l'Explorateur.")
        canvas = tk.Canvas(fr, bg=C_PANEL, highlightthickness=0, height=240)
        sb = ttk.Scrollbar(fr, orient="vertical", command=canvas.yview)
        self.bin_fr = tk.Frame(canvas, bg=C_PANEL)
        self.bin_fr.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.bin_fr, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=4)
        sb.pack(side="right", fill="y", pady=4)
        self._bin_canvas = canvas

    def _build_tab_rec(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["rec"] = fr
        self._titled(fr, "Enregistrer", "Capture simple avec ffmpeg (déjà sur ton PC). Pour un cours plus complet, ouvre CaptureScreen.")
        big_btn(fr, "🖥  Écran (arrêt manuel)", lambda: self.capture("screen"),
                "Enregistre tout l'écran. Clique Arrêter quand tu as fini. Le fichier arrive dans Média.", fill="x", padx=10, accent=True)
        big_btn(fr, "📷  Webcam", lambda: self.capture("webcam"),
                "Enregistre la webcam si Windows la voit (ffmpeg). Sinon, ouvre CaptureScreen.", fill="x", padx=10)
        big_btn(fr, "🎙  Ouvrir CaptureScreen", self.open_capturescreen,
                "L'outil d'enregistrement de la suite : écran, micro, webcam, dessin…", fill="x", padx=10)
        self.lbl_rec = tk.Label(fr, text="", bg=C_PANEL, fg=C_WARN, font=FONT_SM, wraplength=190, justify="left")
        self.lbl_rec.pack(fill="x", padx=10, pady=8)
        self._rec_proc = None
        self._rec_path = ""

    def _build_tab_audio(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["audio"] = fr
        self._titled(fr, "Audio", "Volume du clip choisi, extraction du son d'une vidéo, pistes muettes.")
        tk.Label(fr, text="Volume du clip", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10)
        self.var_cvol = tk.DoubleVar(value=100)
        sc = ttk.Scale(fr, from_=0, to=200, variable=self.var_cvol, command=lambda v: self._apply_clip_volume())
        sc.pack(fill="x", padx=10, pady=4)
        Tip(sc, "0 = silence, 100 = normal, 200 = plus fort. S'applique au clip sélectionné.")
        self.lbl_cvol = tk.Label(fr, text="100 %", bg=C_PANEL, fg=C_HI, font=FONT_SM)
        self.lbl_cvol.pack(anchor="w", padx=10)
        big_btn(fr, "🎼  Extraire le son (MP3)", self.extract_selected,
                "Crée un MP3 à partir du clip vidéo ou du projet, dans tes exports.", fill="x", padx=10, pady=10)
        tk.Label(fr, text="Pistes muettes : clique 🔊 dans la timeline, à gauche du nom de la piste.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=190, justify="left").pack(padx=10, pady=8)

    def _build_tab_texte(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["texte"] = fr
        self._titled(fr, "Texte", "Titre ou sous-titre : il apparaît sur la piste Texte, au moment de la tête de lecture.")
        self.var_text = tk.StringVar()
        e = tk.Entry(fr, textvariable=self.var_text, font=FONT_UI, bg="#102038", fg=C_FG, insertbackground=C_FG, relief="flat")
        e.pack(fill="x", padx=10, pady=4)
        Tip(e, "Le texte qui s'affiche sur l'image (titre, sous-titre, carton).")
        tk.Label(fr, text="Position", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(8, 0))
        self.var_tpos = tk.StringVar(value="bas")
        for lab, val in (("En haut", "haut"), ("Au centre", "centre"), ("En bas", "bas")):
            tk.Radiobutton(fr, text=lab, value=val, variable=self.var_tpos, bg=C_PANEL, fg=C_FG,
                           selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w").pack(anchor="w", padx=16)
        tk.Label(fr, text="Taille", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(8, 0))
        self.var_tsize = tk.IntVar(value=52)
        ttk.Scale(fr, from_=24, to=120, variable=self.var_tsize).pack(fill="x", padx=10)
        big_btn(fr, "➕  Ajouter le titre", self.add_title, "Place le texte sur la timeline, à la tête de lecture.", accent=True, fill="x", padx=10, pady=8)
        big_btn(fr, "✏  Appliquer au titre choisi", self.apply_title, "Met à jour le titre sélectionné.", fill="x", padx=10)

    def _build_tab_trans(self):
        fr = tk.Frame(self.tab_body, bg=C_PANEL)
        self._tabs["trans"] = fr
        self._titled(fr, "Transitions", "Un fondu au début ou à la fin du plan choisi. La coupe franche, c'est simplement 0 seconde.")
        self.var_fin = tk.DoubleVar(value=0)
        self.var_fout = tk.DoubleVar(value=0)
        for lab, var in (("Fondu à l'entrée (s)", self.var_fin), ("Fondu à la sortie (s)", self.var_fout)):
            tk.Label(fr, text=lab, bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(6, 0))
            ttk.Scale(fr, from_=0, to=2.5, variable=var, command=lambda v: self._apply_fades()).pack(fill="x", padx=10)
        tk.Label(fr, text="Astuce : 0,5 s donne un joli fondu. 0 s = coupe nette.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=190, justify="left").pack(padx=10, pady=10)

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
        big_btn(self.adv, "✂  Recadrer (centre 80 %)", lambda: self.set_crop(0.1, 0.1, 0.8, 0.8), "Garde le centre, enlève les bords. Annuler : bouton ci-dessous.", fill="x", padx=10, pady=4)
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

    def _center(self, body):
        mid = tk.Frame(body, bg=C_BG)
        mid.pack(side="left", fill="both", expand=True)
        # barre d'abord, zone fixe ensuite (même règle que le lecteur v1.8.3)
        self.prev_bar = tk.Frame(mid, bg=C_BAR)
        self.prev_bar.pack(side="bottom", fill="x")
        self.stage = tk.Frame(mid, bg="#000", highlightthickness=0)
        self.stage.pack(fill="both", expand=True, padx=4, pady=4)
        self.stage.pack_propagate(False)
        self.video = tk.Label(self.stage, bg="#000", fg=C_HI, text="Ajoute un média pour commencer", font=FONT_UI, borderwidth=0)
        self.video.place(relx=0.5, rely=0.5, anchor="center")
        self.pos_var = tk.DoubleVar(value=0)
        self.pos_scale = ttk.Scale(self.prev_bar, from_=0, to=1, variable=self.pos_var, orient="horizontal",
                                   command=lambda v: self._on_scrub())
        self.pos_scale.pack(fill="x", padx=12, pady=(8, 4))
        self.pos_scale.bind("<ButtonPress-1>", lambda e: setattr(self, "_scrub", True))
        self.pos_scale.bind("<ButtonRelease-1>", lambda e: self._end_scrub())
        Tip(self.pos_scale, "Clique ou glisse pour te déplacer. ← / → = une petite avance, Maj+flèches = 5 s.")
        row = tk.Frame(self.prev_bar, bg=C_BAR)
        row.pack(fill="x", padx=8, pady=(0, 8))
        self.b_play = big_btn(row, "▶  Lecture", self.toggle_play, "Lecture / pause (Espace). Lit le plan sous la tête de lecture.", accent=True, side="left")
        big_btn(row, "⏮", lambda: self.skip_clip(-1), "Plan précédent.", side="left")
        big_btn(row, "⏭", lambda: self.skip_clip(1), "Plan suivant.", side="left")
        big_btn(row, "⏪ 5 s", lambda: self.seek(self.playhead - 5), "Reculer de 5 secondes (Maj+←).", side="left")
        big_btn(row, "5 s ⏩", lambda: self.seek(self.playhead + 5), "Avancer de 5 secondes (Maj+→).", side="left")
        self.lbl_time = tk.Label(row, text="0:00 / 0:00", bg=C_BAR, fg=C_HI, font=FONT_MONO, padx=8)
        self.lbl_time.pack(side="left")
        self.lbl_ratio = tk.Label(row, text="16:9", bg=C_BAR, fg=C_DIM, font=FONT_SM, padx=8)
        self.lbl_ratio.pack(side="left")
        big_btn(row, "⛶  Plein écran", self.toggle_full, "Plein écran de la fenêtre (F11). Échap pour revenir.", side="right")
        self.lbl_vol = tk.Label(row, text="80 %", bg=C_BAR, fg=C_FG, font=FONT_SM, width=5, anchor="w")
        self.lbl_vol.pack(side="right")
        self.vol_var = tk.DoubleVar(value=80)
        vs = ttk.Scale(row, from_=0, to=100, variable=self.vol_var, orient="horizontal", length=110,
                       command=lambda v: self.lbl_vol.configure(text=f"{int(float(v))}%"))
        vs.pack(side="right", padx=4)
        vs.bind("<ButtonRelease-1>", lambda e: self._apply_master_vol())
        Tip(vs, "Volume de l'aperçu (↑ / ↓). N'affecte pas l'export : le volume de chaque piste se règle à gauche.")
        self.b_mute = big_btn(row, "🔊", self.toggle_master_mute, "Couper / remettre le son de l'aperçu (M).", side="right")

    def _right(self, body):
        wrap = tk.Frame(body, bg=C_PANEL, width=230)
        wrap.pack(side="right", fill="y")
        wrap.pack_propagate(False)
        tk.Label(wrap, text="Scène", bg=C_PANEL, fg=C_HI, font=FONT_UI, anchor="w").pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(wrap, text="Le cadre du film (l'image s'inscrit dedans, sans être écrasée).",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM, wraplength=200, justify="left").pack(fill="x", padx=10, pady=(0, 6))
        self.var_ratio = tk.StringVar(value="16:9")
        for key, lab, *_rest in RATIOS:
            tk.Radiobutton(
                wrap, text=f"{key}  ·  {lab}", value=key, variable=self.var_ratio, command=self._apply_ratio,
                bg=C_PANEL, fg=C_FG, selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_SM, anchor="w",
            ).pack(anchor="w", padx=10)
        big_btn(wrap, "Perso. L × H…", self.custom_ratio, "Choisir une largeur et une hauteur en pixels.", fill="x", padx=10, pady=6)
        tk.Label(wrap, text="Arrière-plan", bg=C_PANEL, fg=C_FG, font=FONT_SM).pack(anchor="w", padx=10, pady=(8, 0))
        brow = tk.Frame(wrap, bg=C_PANEL)
        brow.pack(fill="x", padx=10, pady=4)
        for col, name in (("#000000", "Noir"), ("#ffffff", "Blanc"), ("#0b1a2e", "Nuit"), ("#1a0a00", "Sépia")):
            b = tk.Button(brow, text="  ", bg=col, command=lambda c=col: self.set_bg(c), width=3, relief="ridge", bd=1, cursor="hand2")
            b.pack(side="left", padx=2)
            Tip(b, f"Fond {name.lower()} autour de l'image (si le ratio du film est différent).")
        self.lbl_canvas = tk.Label(wrap, text="1920 × 1080", bg=C_PANEL, fg=C_HI, font=FONT_SM)
        self.lbl_canvas.pack(anchor="w", padx=10, pady=8)

    def _tools(self):
        bar = tk.Frame(self, bg=C_BAR, pady=4)
        bar.pack(fill="x")
        big_btn(bar, "✂  Couper", self.cut_at_playhead, "Coupe le plan sous la tête de lecture en deux (S ou C).", accent=True, side="left", padx=5)
        big_btn(bar, "🗑  Supprimer", self.delete_selected, "Enlève le plan choisi (Suppr). La piste elle-même reste.", side="left")
        big_btn(bar, "↩  Annuler", self.do_undo, "Annuler (Ctrl+Z).", side="left")
        big_btn(bar, "↪  Rétablir", self.do_redo, "Rétablir (Ctrl+Y).", side="left")
        self.lbl_zoom = tk.Label(bar, text="Zoom timeline", bg=C_BAR, fg=C_DIM, font=FONT_SM)
        self.lbl_zoom.pack(side="right", padx=8)
        big_btn(bar, "＋", lambda: self.timeline._zoom(1), "Rapprocher la timeline (Ctrl + molette).", side="right")
        big_btn(bar, "－", lambda: self.timeline._zoom(-1), "Éloigner la timeline.", side="right")
        big_btn(bar, "↔  Ajuster", self.fit_timeline, "Montrer tout le projet dans la timeline.", side="right", padx=8)

    def _timeline(self):
        fr = tk.Frame(self, bg=C_BG, height=210)
        fr.pack(fill="x")
        fr.pack_propagate(False)
        self.timeline = Timeline(fr, self)
        self.timeline.pack(fill="both", expand=True, padx=4, pady=(0, 4))

    def _status(self):
        self.status = tk.Label(self, text="Prêt. Ajoute un média, place-le, exporte quand ça te plaît.",
                               bg="#050814", fg=C_DIM, font=FONT_SM, anchor="w", padx=10, pady=3)
        self.status.pack(fill="x", side="bottom")

    def _binds(self):
        pairs = [
            ("<space>", self.toggle_play),
            ("s", self.cut_at_playhead), ("S", self.cut_at_playhead), ("c", self.cut_at_playhead), ("C", self.cut_at_playhead),
            ("<Delete>", self.delete_selected), ("<BackSpace>", self.delete_selected),
            ("<Control-z>", self.do_undo), ("<Control-Z>", self.do_undo),
            ("<Control-y>", self.do_redo), ("<Control-Y>", self.do_redo),
            ("<Control-e>", self.export_dialog), ("<Control-E>", self.export_dialog),
            ("<Control-s>", self.save_project), ("<Control-S>", self.save_project),
            ("<Control-o>", self.open_project), ("<Control-O>", self.open_project),
            ("<Control-i>", self.add_media), ("<Control-I>", self.add_media),
            ("<F11>", self.toggle_full), ("<Escape>", self._escape),
            ("m", self.toggle_master_mute), ("M", self.toggle_master_mute),
            ("<Left>", lambda: self.seek(self.playhead - 1)),
            ("<Right>", lambda: self.seek(self.playhead + 1)),
            ("<Shift-Left>", lambda: self.seek(self.playhead - 5)),
            ("<Shift-Right>", lambda: self.seek(self.playhead + 5)),
            ("<Home>", lambda: self.seek(0)),
            ("<End>", lambda: self.seek(project_duration(self.proj))),
        ]
        for seq, fn in pairs:
            self.bind(seq, lambda e, f=fn: (f(), "break")[1])
        self.bind("<Configure>", lambda e: self._maybe_still())

    def say(self, msg: str, ok: bool = False):
        self.status.configure(text=msg, fg=C_OK if ok else C_DIM)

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
                self.var_cvol.set(float(c.get("volume") or 1) * 100)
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
                    self.var_text.set(c.get("text") or "")
                    self.var_tpos.set(c.get("position") or "bas")
                    self.var_tsize.set(int(c.get("font_size") or 52))
            except Exception:
                pass
        self.timeline.redraw()

    def focus_inspector(self):
        c = self.clip_by_id(self.selected_id)
        if not c:
            return
        if c.get("kind") == "text":
            self.show_tab("texte")
        elif c.get("kind") == "audio":
            self.show_tab("audio")
        else:
            self.show_tab("fx")

    def _boot(self, media: List[str], project: Optional[str]):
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
        self.proj["name"] = self.proj.get("name") or os.path.splitext(os.path.basename(path))[0]
        self.lbl_name.configure(text=self.proj["name"])
        return c["id"]


    def _setup_dnd(self):
        """Glisser-déposer de fichiers dans la zone Média (tkinterdnd2, déjà dans la suite)."""
        self._dnd_ok = False
        try:
            import tkinterdnd2  # type: ignore
            from tkinterdnd2 import DND_FILES  # type: ignore
            req = getattr(tkinterdnd2.TkinterDnD, "_require", None) or getattr(tkinterdnd2.TkinterDnD, "require", None)
            req(self)
            targets = [self.drop]
            if getattr(self, "bin_fr", None) is not None:
                targets.append(self.bin_fr)
            if getattr(self, "_bin_canvas", None) is not None:
                targets.append(self._bin_canvas)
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
                    self.bin_fr, text="  " + lab[:32], anchor="w", bg=C_BTN, fg=C_FG, font=FONT_SM,
                    relief="flat", command=lambda cid=c["id"]: (self.select_clip(cid), self.seek(float(self.clip_by_id(cid)["start"]))),
                    cursor="hand2",
                )
                b.pack(fill="x", pady=1, padx=2)
                Tip(b, p)

    def move_clip(self, cid: str, start: float, push_undo: bool = True):
        c = self.clip_by_id(cid)
        if not c or c.get("locked"):
            return
        if push_undo:
            self.push_undo()
        c["start"] = max(0.0, float(start))
        self.dirty = True
        self._refresh_times()

    def cut_at_playhead(self):
        t = self.playhead
        target = self.clip_by_id(self.selected_id) or find_at(self.proj, "video", t) or find_at(self.proj, "son", t) or find_at(self.proj, "musique", t) or find_at(self.proj, "texte", t)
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
        self.proj = nxt
        self.selected_id = None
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
        self.proj = nxt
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

    def add_title(self):
        txt = (self.var_text.get() or "").strip()
        if not txt:
            self.say("Écris d'abord le texte du titre.")
            return
        self.push_undo()
        c = default_clip(kind="text", text=txt)
        c["start"] = self.playhead
        c["position"] = self.var_tpos.get()
        c["font_size"] = int(self.var_tsize.get())
        self.proj["tracks"]["texte"].append(c)
        self.selected_id = c["id"]
        self.dirty = True
        self.timeline.redraw()
        self.show_still()
        self.say("Titre ajouté sur la piste Texte.", ok=True)

    def apply_title(self):
        c = self.clip_by_id(self.selected_id)
        if not c or c.get("kind") != "text":
            self.say("Choisis un titre dans la piste Texte.")
            return
        self.push_undo()
        c["text"] = self.var_text.get()
        c["position"] = self.var_tpos.get()
        c["font_size"] = int(self.var_tsize.get())
        self.dirty = True
        self.timeline.redraw()
        self.show_still()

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

    def _schedule_still(self):
        if self._still_job:
            try:
                self.after_cancel(self._still_job)
            except Exception:
                pass
        self._still_job = self.after(120, self.show_still)

    def _maybe_still(self):
        if not self.playing:
            self._schedule_still()

    def show_still(self):
        self._still_job = None
        if not find_ffmpeg() or not HAS_PIL:
            return
        if not any(self.proj["tracks"].values()):
            return
        w, h = self._box()
        # scale-to-fit inside stage, keep project ratio
        rw, rh = int(self.proj["width"]), int(self.proj["height"])
        scale = min(w / rw, h / rh, 1.5)
        pw, ph = _even(max(160, int(rw * scale))), _even(max(90, int(rh * scale)))
        try:
            cmd = Composer(self.proj).still_cmd(self.playhead, pw, ph)
            r = subprocess.run(cmd, **_hidden_kwargs(), timeout=20)
            data = r.stdout or b""
            if len(data) >= pw * ph * 3:
                im = Image.frombuffer("RGB", (pw, ph), data[: pw * ph * 3], "raw", "RGB", 0, 1)
                self._photo = ImageTk.PhotoImage(im)
                self.video.configure(image=self._photo, text="")
        except Exception as e:
            logger.exception("aperçu")
            self.say(f"Aperçu : {e}")

    def toggle_play(self):
        if self.playing:
            self.pause_preview()
        else:
            self.play_preview()

    def pause_preview(self):
        self.playing = False
        self._kill_preview()
        self.b_play.configure(text="▶  Lecture")
        self.show_still()

    def _kill_preview(self):
        self._stop_evt.set()
        for p in (self._pv, self._pa):
            if p is not None:
                try:
                    p.kill()
                except Exception:
                    pass
        self._pv = self._pa = None
        if self._tick_job:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None

    def play_preview(self):
        """Lit le plan vidéo/son sous la tête, avec le moteur du lecteur (zone fixe)."""
        c = find_at(self.proj, "video", self.playhead)
        if not c or not c.get("path"):
            c = find_at(self.proj, "son", self.playhead) or find_at(self.proj, "musique", self.playhead)
        if not c or not c.get("path"):
            self.say("Rien à lire ici. Ajoute un média, ou place la tête sur un plan.")
            return
        if lect is None:
            self.say("Lecteur indisponible.")
            return
        self._kill_preview()
        w, h = self._box()
        if self._player is None:
            self._player = lect.LightPlayer(self, self.video, self._on_player)
        # volume 0 in auto tests
        vol = 0 if self.auto else int(self.vol_var.get())
        self._player.volume = vol
        self._player.muted = vol <= 0 or self.muted_prev
        if not self._player.load(c["path"]):
            self.say("Impossible de lire ce fichier.")
            return
        local = float(c.get("src_in") or 0) + (self.playhead - float(c["start"])) * (float(c.get("speed") or 1) or 1)
        self._play_clip = c
        self.playing = True
        self.b_play.configure(text="⏸  Pause")
        self._player.play(w, h, at=local)
        self.say(f"Lecture : {os.path.basename(c['path'])}")

    def _on_player(self, pos, dur, state):
        c = getattr(self, "_play_clip", None)
        if not c:
            return
        t = float(c["start"]) + (pos - float(c.get("src_in") or 0)) / (float(c.get("speed") or 1) or 1)
        self.playhead = max(float(c["start"]), min(t, clip_end(c)))
        self.pos_var.set(self.playhead)
        self._refresh_times()
        self.timeline.redraw()
        if state in ("end", "stop") or self.playhead >= clip_end(c) - 0.05:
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
        if self._full:
            self.toggle_full()
        elif self.playing:
            self.pause_preview()

    def toggle_master_mute(self):
        self.muted_prev = not self.muted_prev
        self.b_mute.configure(text="🔇" if self.muted_prev else "🔊")
        if self._player and self.playing:
            self._player.set_volume(int(self.vol_var.get()), self.muted_prev)

    def _apply_master_vol(self):
        if self._player and self.playing:
            self._player.set_volume(int(self.vol_var.get()), self.muted_prev)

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
        """Extrait le son des plans de la timeline (découpes, vitesse, volume), pas du fichier source entier."""
        if project_duration(self.proj) < 0.15 or not any(
            (self.proj.get("tracks") or {}).get(tr) for tr in ("video", "son", "musique")
        ):
            self.say("Ajoute au moins un plan sur la timeline avant d'extraire le son.")
            return
        name = self.proj.get("name") or "son"
        dest = os.path.join(_projects_dir(), "exports", name + ".mp3")
        try:
            cmd, dur = Composer(self.proj).build_cmd(dest, "mp3")
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            run_ffmpeg_progress(cmd, dur, None)
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Extraction impossible :\n{e}", parent=self)
            return
        if not os.path.isfile(dest) or os.path.getsize(dest) < 200:
            messagebox.showerror(APP_NAME, "Extraction impossible : le fichier MP3 est vide.", parent=self)
            return
        self._add_path(dest)
        self.refresh_bin()
        info = probe(dest)
        got = float(info.get("duration") or 0)
        self.say(f"Son extrait ({got:.1f} s) : {os.path.basename(dest)}", ok=True)
        messagebox.showinfo(APP_NAME, f"Le son est prêt ({got:.1f} s) :\n{dest}", parent=self)

    def export_dialog(self):
        if project_duration(self.proj) < 0.15 or not any(self.proj["tracks"].values()):
            self.say("Ajoute au moins un plan avant d'exporter.")
            return
        win = tk.Toplevel(self)
        win.title("Exporter — La Régie")
        win.configure(bg=C_PANEL)
        win.transient(self)
        win.geometry("520x460")
        tk.Label(win, text="Exporter ton film", bg=C_PANEL, fg=C_HI, font=FONT_TITLE).pack(anchor="w", padx=16, pady=(14, 4))
        tk.Label(win, text="Tout se fabrique ici, sur ton PC. Rien n'est envoyé ailleurs.",
                 bg=C_PANEL, fg=C_DIM, font=FONT_SM).pack(anchor="w", padx=16)
        var = tk.StringVar(value="mp4")
        for key, lab, _ext in PRESETS:
            tk.Radiobutton(win, text=lab, value=key, variable=var, bg=C_PANEL, fg=C_FG,
                           selectcolor=C_BTN, activebackground=C_PANEL, font=FONT_UI, anchor="w").pack(anchor="w", padx=24, pady=2)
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
            try:
                cmd, dur = Composer(self.proj).build_cmd(dest, preset)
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
        with open(path, encoding="utf-8") as f:
            self.proj = json.load(f)
        self.project_path = path
        self.dirty = False
        self.lbl_name.configure(text=self.proj.get("name") or os.path.basename(path))
        self.var_ratio.set(self.proj.get("ratio") or "16:9")
        self.lbl_ratio.configure(text=self.proj.get("ratio") or "16:9")
        self.lbl_canvas.configure(text=f"{self.proj.get('width')} × {self.proj.get('height')}")
        self.refresh_bin()
        self._refresh_times()
        self.fit_timeline()
        self.show_still()
        self.say("Projet ouvert.", ok=True)

    def on_close(self):
        self.pause_preview()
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
    p = argparse.ArgumentParser(description="La Régie — studio de montage Padawan")
    p.add_argument("--media", action="append", default=[], help="Fichier à charger")
    p.add_argument("--project", default="", help="Projet .regie.json")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--auto-test", default="", help="Média pour un essai automatique (ferme la fenêtre à la fin)")
    p.add_argument("--out", default="")
    p.add_argument("--screenshot", default="")
    p.add_argument("--log", default="")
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
    logging.basicConfig(level=logging.WARNING)
    app = RegieApp(media=media, project=args.project or None, auto=auto)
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
    print("selftest OK", VERSION)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
