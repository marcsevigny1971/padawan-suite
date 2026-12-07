# -*- coding: utf-8 -*-
"""Lecteur intégré de la suite Padawan (Grande fenêtre de l'Archiveur).

ffmpeg décode les images, ffplay joue le son sans fenêtre visible (-nodisp +
CREATE_NO_WINDOW). Contrôles : lecture/pause, arrêt, ±10 s, barre de position,
temps, volume, muet, plein écran, fermer. Clavier : Espace, F, flèches, M, Échap.

Utilisé par l'Archiveur et le Grimoire. Aucune dépendance payante.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

try:
    import tkinter as tk
    from tkinter import ttk
except Exception:  # pragma: no cover
    tk = None  # type: ignore
    ttk = None  # type: ignore

try:
    from PIL import Image, ImageTk  # type: ignore
    HAS_PIL = True
except Exception:
    Image = ImageTk = None  # type: ignore
    HAS_PIL = False

logger = logging.getLogger("padawan_lecteur")

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IS_WIN = sys.platform.startswith("win")

VIDEO_EXTS = (
    ".mp4", ".webm", ".mkv", ".mov", ".m4v", ".avi", ".wmv", ".mpg", ".mpeg",
    ".flv", ".3gp", ".ts",
)
AUDIO_EXTS = (".mp3", ".m4a", ".opus", ".flac", ".wav", ".ogg", ".aac", ".wma")

# Barre de contrôles : lisible, gros boutons, sans jargon
C_BG = "#000000"
C_BAR = "#0b1a33"
C_FG = "#eaf4ff"
C_HI = "#72d8ff"
C_DIM = "#8aa0b8"
C_BTN = "#163454"
C_BTN_FG = "#eaf4ff"
C_ACCENT = "#1e90c8"
C_ACCENT_FG = "#031018"
C_ACCENT_ACT = "#3eb4e8"
FONT_UI = ("Segoe UI", 12, "bold")
FONT_SM = ("Segoe UI", 10)
FONT_MONO = ("Consolas", 12, "bold")

_FF_CACHE: Dict[str, Optional[str]] = {}


def _hidden_kwargs() -> Dict[str, Any]:
    """Lance ffmpeg/ffplay sans console Windows (la fenêtre Tk reste visible)."""
    kw: Dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "close_fds": True,
    }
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


def _ffmpeg_candidates() -> list:
    cands = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        cands.append(os.path.join(local, r"Microsoft\WinGet\Links\ffmpeg.exe"))
        cands += glob.glob(
            os.path.join(local, r"Microsoft\WinGet\Packages", "Gyan.FFmpeg*", "**", "bin", "ffmpeg.exe"),
            recursive=True,
        )
        cands += [
            os.path.join(local, r"Archiveur\ffmpeg\bin\ffmpeg.exe"),
            os.path.join(local, r"Archiveur\ffmpeg\ffmpeg.exe"),
            os.path.join(local, r"Padawan\ffmpeg\bin\ffmpeg.exe"),
        ]
    cands += [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        os.path.expandvars(r"%ProgramFiles%\ffmpeg\bin\ffmpeg.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\ffmpeg\bin\ffmpeg.exe"),
        os.path.expandvars(r"%ProgramFiles%\Gyan\FFmpeg\bin\ffmpeg.exe"),
    ]
    return cands


def find_ffmpeg() -> Optional[str]:
    if "ffmpeg" in _FF_CACHE:
        return _FF_CACHE["ffmpeg"]
    res = None
    w = shutil.which("ffmpeg")
    if w and os.path.isfile(w):
        res = os.path.abspath(w)
    else:
        for c in _ffmpeg_candidates():
            if c and os.path.isfile(c):
                res = os.path.abspath(c)
                break
    _FF_CACHE["ffmpeg"] = res
    return res


def find_ff_tool(name: str) -> Optional[str]:
    if name in _FF_CACHE:
        return _FF_CACHE[name]
    res = None
    ff = find_ffmpeg()
    exe = name + (".exe" if IS_WIN else "")
    if ff:
        c = os.path.join(os.path.dirname(ff), exe)
        if os.path.isfile(c):
            res = c
    if not res:
        w = shutil.which(name)
        res = os.path.abspath(w) if w else None
    _FF_CACHE[name] = res
    return res


def find_ffplay() -> Optional[str]:
    return find_ff_tool("ffplay")


def find_ffprobe() -> Optional[str]:
    return find_ff_tool("ffprobe")


def probe_codecs(path: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "vcodec": "", "acodec": "", "pix_fmt": "", "duration": None, "width": None, "height": None,
    }
    fp = find_ffprobe()
    try:
        if fp:
            r = subprocess.run(
                [fp, "-v", "error", "-show_entries",
                 "stream=codec_type,codec_name,pix_fmt,width,height:format=duration",
                 "-of", "json", path],
                **_hidden_kwargs(), timeout=30,
            )
            data = json.loads((r.stdout or b"{}").decode("utf-8", errors="replace") or "{}")
            for st in data.get("streams") or []:
                if st.get("codec_type") == "video" and not out["vcodec"] and st.get("codec_name") not in ("mjpeg", "png", "webp"):
                    out["vcodec"] = str(st.get("codec_name") or "")
                    out["pix_fmt"] = str(st.get("pix_fmt") or "")
                    out["width"], out["height"] = st.get("width"), st.get("height")
                elif st.get("codec_type") == "audio" and not out["acodec"]:
                    out["acodec"] = str(st.get("codec_name") or "")
            try:
                out["duration"] = float((data.get("format") or {}).get("duration") or 0) or None
            except (TypeError, ValueError):
                pass
            return out
        ff = find_ffmpeg()
        if ff:
            r = subprocess.run([ff, "-hide_banner", "-i", path], **_hidden_kwargs(), timeout=30)
            err = (r.stderr or b"").decode("utf-8", errors="replace")
            m = re.search(r"Video:\s*([a-z0-9_]+)", err, re.I)
            if m:
                out["vcodec"] = m.group(1)
            m = re.search(r"Audio:\s*([a-z0-9_]+)", err, re.I)
            if m:
                out["acodec"] = m.group(1)
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
            if m:
                out["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        logger.exception("probe_codecs %s", path)
    return out


def fmt_ts(sec: Any) -> str:
    try:
        s = max(0, int(float(sec)))
    except Exception:
        return "0:00"
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def is_audio_file(path: str) -> bool:
    return os.path.splitext(path or "")[1].lower() in AUDIO_EXTS


def is_video_file(path: str) -> bool:
    return os.path.splitext(path or "")[1].lower() in VIDEO_EXTS


def player_available(path: str = "") -> Tuple[bool, str]:
    """True si le lecteur intégré peut jouer ce fichier (ou un média en général)."""
    if path and not os.path.isfile(path):
        return False, "Le fichier est introuvable."
    if path and is_video_file(path):
        if not HAS_PIL:
            return False, "Pillow n'est pas installé (nécessaire pour afficher la vidéo)."
        if not find_ffmpeg():
            return False, "ffmpeg n'est pas installé."
        return True, ""
    if not find_ffplay() and not find_ffmpeg():
        return False, "ffplay / ffmpeg n'est pas installé."
    return True, ""


class _Tip:
    """Info-bulle simple, sans dépendance à l'application hôte."""

    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.win = None
        self._job = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")

    def _enter(self, _e=None):
        self._cancel()
        self._job = self.widget.after(450, self._show)

    def _leave(self, _e=None):
        self._cancel()
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None

    def _cancel(self):
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def _show(self):
        self._job = None
        if not self.text or self.win is not None:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self.win = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tw.attributes("-topmost", True)
            tk.Label(
                tw, text=self.text, bg="#fff8d0", fg="#1a1a1a",
                font=FONT_SM, justify="left", relief="solid", bd=1,
                padx=8, pady=5, wraplength=360,
            ).pack()
        except Exception:
            self.win = None


class LightPlayer:
    """ffmpeg → images Tk ; ffplay -nodisp → son (console cachée). Même moteur que l'Archiveur."""

    FPS_MAX = 25.0
    MAX_PIX = 960 * 540

    def __init__(self, app, surface, on_update: Callable[[float, float, str], None]):
        self.app = app
        self.surface = surface
        self.on_update = on_update
        self.path = ""
        self.duration = 0.0
        self.has_video = False
        self.src_w, self.src_h, self.src_fps = 0, 0, 25.0
        self.pos = 0.0
        self.state = "stop"
        self.volume = 80
        self.muted = False
        self._pv = None
        self._pa = None
        self._q: "queue.Queue[Optional[bytes]]" = queue.Queue(maxsize=6)
        self._stop_evt = threading.Event()
        self._gen = 0
        self._t0 = 0.0
        self._aclock: Optional[Tuple[float, float]] = None
        self._size = (0, 0)
        self._frame_idx = 0
        self._photo = None
        self._tick_job = None
        self._reader_done = False
        self.last_error = ""
        self._fps = 25.0

    def load(self, path: str, info: Optional[Dict[str, Any]] = None) -> bool:
        self.stop()
        self.path = path
        self.pos = 0.0
        self.state = "stop"
        self.last_error = ""
        c = probe_codecs(path)
        self.duration = float(c.get("duration") or (info or {}).get("duration") or 0)
        ext = os.path.splitext(path)[1].lower()
        self.has_video = bool(c.get("vcodec")) and ext not in AUDIO_EXTS
        if ext in VIDEO_EXTS and HAS_PIL:
            self.has_video = True if c.get("vcodec") or not c.get("acodec") else self.has_video
        self.src_w, self.src_h = int(c.get("width") or 0), int(c.get("height") or 0)
        self.src_fps = self._probe_fps(path) or 25.0
        return bool(self.path)

    @staticmethod
    def _probe_fps(path: str) -> float:
        fp = find_ffprobe()
        if not fp:
            return 0.0
        try:
            r = subprocess.run(
                [fp, "-v", "error", "-select_streams", "v:0", "-show_entries",
                 "stream=avg_frame_rate", "-of", "default=nw=1:nk=1", path],
                **_hidden_kwargs(), timeout=20,
            )
            txt = (r.stdout or b"").decode("ascii", "ignore").strip()
            if "/" in txt:
                a, b = txt.split("/", 1)
                return float(a) / float(b) if float(b) else 0.0
            return float(txt or 0)
        except Exception:
            return 0.0

    def _target_size(self, max_w: int, max_h: int) -> Tuple[int, int]:
        sw, sh = self.src_w or 640, self.src_h or 360
        scale = min(max_w / sw, max_h / sh, 2.0)
        w = max(160, int(sw * scale)) // 2 * 2
        h = max(90, int(sh * scale)) // 2 * 2
        mp = self.MAX_PIX
        if w * h > mp:
            f = (mp / float(w * h)) ** 0.5
            w, h = int(w * f) // 2 * 2, int(h * f) // 2 * 2
        return w, h

    def current(self) -> float:
        if self.state != "play":
            return self.pos
        now = time.monotonic()
        if self._aclock and now - self._aclock[1] < 0.6:
            return min(self.duration or 1e9, self._aclock[0] + (now - self._aclock[1]))
        return min(self.duration or 1e9, self.pos + (now - self._t0))

    def play(self, max_w: int, max_h: int, at: Optional[float] = None) -> None:
        if not self.path:
            return
        if at is not None:
            self.pos = max(0.0, min(float(at), max(0.0, self.duration - 0.2) if self.duration else float(at)))
        elif self.state == "end":
            self.pos = 0.0
        self._kill()
        self._gen += 1
        gen = self._gen
        self._stop_evt = threading.Event()
        self._q = queue.Queue(maxsize=6)
        self._aclock = None
        self._frame_idx = 0
        self._reader_done = not self.has_video
        ff = find_ffmpeg()
        fps = min(self.FPS_MAX, self.src_fps or 25.0)
        self._fps = fps
        if self.has_video and ff and HAS_PIL:
            w, h = self._target_size(max_w, max_h)
            self._size = (w, h)
            cmd = [
                ff, "-hide_banner", "-nostdin", "-loglevel", "error",
                "-ss", f"{self.pos:.3f}", "-i", self.path,
                "-an", "-sn", "-vf", f"fps={fps:.3f},scale={w}:{h}:flags=bilinear",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
            ]
            kw = _hidden_kwargs()
            kw["stderr"] = subprocess.DEVNULL
            kw["bufsize"] = w * h * 3 * 2
            try:
                self._pv = subprocess.Popen(cmd, **kw)
                threading.Thread(
                    target=self._reader, args=(self._pv, w * h * 3, self._q, self._stop_evt),
                    daemon=True,
                ).start()
            except Exception as e:
                self.last_error = f"vidéo : {e}"
                self._reader_done = True
        self._start_audio(gen)
        self._t0 = time.monotonic()
        self.state = "play"
        self._schedule()

    def _start_audio(self, gen: int) -> None:
        fpl = find_ffplay()
        if not fpl or self.muted or self.volume <= 0:
            self._pa = None
            return
        cmd = [
            fpl, "-hide_banner", "-nodisp", "-vn", "-sn", "-autoexit",
            "-loglevel", "error", "-stats", "-volume", str(int(self.volume)),
        ]
        if self.pos > 0.05:
            cmd += ["-ss", f"{self.pos:.3f}", "-af", f"atrim=start={self.pos:.3f}"]
        cmd.append(self.path)
        kw = _hidden_kwargs()
        kw["stdout"] = subprocess.DEVNULL
        try:
            self._pa = subprocess.Popen(cmd, **kw)
            threading.Thread(target=self._audio_clock, args=(self._pa, gen), daemon=True).start()
        except Exception as e:
            self._pa = None
            self.last_error = f"son : {e}"

    def _audio_clock(self, proc, gen: int) -> None:
        buf = b""
        rx = re.compile(rb"^\s*(-?\d+\.\d+)\s+M-A")
        try:
            while True:
                ch = proc.stderr.read(64)
                if not ch:
                    break
                buf += ch
                parts = re.split(rb"[\r\n]", buf)
                buf = parts[-1]
                for ln in parts[:-1]:
                    m = rx.match(ln)
                    if m and gen == self._gen:
                        v = float(m.group(1))
                        if v >= 0:
                            self._aclock = (v, time.monotonic())
        except Exception:
            pass

    @staticmethod
    def _reader(proc, nbytes: int, q, stop_evt) -> None:
        try:
            while not stop_evt.is_set():
                data = proc.stdout.read(nbytes)
                if not data or len(data) < nbytes:
                    break
                while not stop_evt.is_set():
                    try:
                        q.put(data, timeout=0.2)
                        break
                    except queue.Full:
                        continue
        except Exception:
            pass
        finally:
            try:
                q.put(None, timeout=1)
            except Exception:
                pass

    def _schedule(self) -> None:
        if self._tick_job is None:
            self._tick_job = self.app.after(15, self._tick)

    def _tick(self) -> None:
        self._tick_job = None
        if self.state != "play":
            return
        cur = self.current()
        if self.has_video and not self._reader_done:
            target = int((cur - self.pos) * self._fps)
            frame = None
            while self._frame_idx <= target:
                try:
                    item = self._q.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    self._reader_done = True
                    break
                frame = item
                self._frame_idx += 1
            if frame is not None:
                self._show_frame(frame)
        ended = self.duration and cur >= self.duration - 0.05
        audio_dead = self._pa is None or self._pa.poll() is not None
        if ended or (self._reader_done and audio_dead and (not self.has_video or cur >= self.duration - 0.5)):
            self.pos = self.duration if self.duration else cur
            self._kill()
            self.state = "end"
            self.on_update(self.pos, self.duration, self.state)
            return
        self.on_update(cur, self.duration, self.state)
        self._tick_job = self.app.after(15, self._tick)

    def _show_frame(self, data: bytes) -> None:
        if not HAS_PIL:
            return
        w, h = self._size
        try:
            im = Image.frombuffer("RGB", (w, h), data, "raw", "RGB", 0, 1)
            if self._photo is None or (self._photo.width(), self._photo.height()) != (w, h):
                self._photo = ImageTk.PhotoImage(im)
                self.surface.configure(image=self._photo, text="")
            else:
                self._photo.paste(im)
        except Exception:
            logger.exception("image lecteur")

    def show_still(self, max_w: int, max_h: int, at: float) -> None:
        ff = find_ffmpeg()
        if not (self.has_video and ff and HAS_PIL):
            return
        w, h = self._target_size(max_w, max_h)
        try:
            r = subprocess.run(
                [ff, "-hide_banner", "-nostdin", "-loglevel", "error",
                 "-ss", f"{max(0.0, at):.3f}", "-i", self.path,
                 "-frames:v", "1", "-an", "-sn", "-vf", f"scale={w}:{h}",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                **_hidden_kwargs(), timeout=20,
            )
            data = r.stdout or b""
            if len(data) >= w * h * 3:
                self._size = (w, h)
                self._show_frame(data[:w * h * 3])
        except Exception:
            logger.exception("image fixe")

    def pause(self) -> None:
        if self.state == "play":
            self.pos = self.current()
            self._kill()
            self.state = "pause"
            self.on_update(self.pos, self.duration, self.state)

    def seek(self, t: float, max_w: int, max_h: int) -> None:
        t = max(0.0, min(float(t), self.duration or float(t)))
        if self.state == "play":
            self.play(max_w, max_h, at=t)
        else:
            self.pos = t
            if self.state in ("end", "stop"):
                self.state = "pause"
            self.show_still(max_w, max_h, t)
            self.on_update(self.pos, self.duration, self.state)

    def set_volume(self, vol: int, muted: Optional[bool] = None) -> None:
        self.volume = max(0, min(100, int(vol)))
        if muted is not None:
            self.muted = bool(muted)
        if self.state == "play":
            cur = self.current()
            if self._pa is not None:
                try:
                    self._pa.kill()
                except Exception:
                    pass
            self._pa = None
            self._aclock = None
            self._frame_idx = int((cur - self.pos) * self._fps)
            self._t0 = time.monotonic() - (cur - self.pos)
            saved = self.pos
            self.pos = cur
            self._start_audio(self._gen)
            self.pos = saved

    def stop(self) -> None:
        self._kill()
        self.state = "stop"
        self.pos = 0.0
        self._photo = None

    def _kill(self) -> None:
        if self._tick_job is not None:
            try:
                self.app.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None
        self._stop_evt.set()
        for p in (self._pv, self._pa):
            if p is not None:
                try:
                    p.kill()
                except Exception:
                    pass
                try:
                    p.wait(timeout=2)
                except Exception:
                    pass
        self._pv = self._pa = None
        self._aclock = None


def _ensure_style(root) -> None:
    if ttk is None:
        return
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "Padawan.Horizontal.TScale",
        background=C_ACCENT, troughcolor="#163454", bordercolor="#2a5f8f",
        lightcolor=C_ACCENT, darkcolor="#0b1a33", sliderthickness=18,
    )
    style.map("Padawan.Horizontal.TScale", background=[("active", C_ACCENT_ACT)])


class BigPlayerWindow(tk.Toplevel if tk is not None else object):  # type: ignore[misc]
    """Grande fenêtre avec contrôles (même usage que dans l'Archiveur)."""

    def __init__(self, master, path: str, info: Optional[Dict[str, Any]], at: float, title: str,
                 on_close: Optional[Callable[[float], None]] = None, volume: int = 80):
        super().__init__(master)
        self.app = master
        self._on_close = on_close
        self.title(title)
        self.configure(bg=C_BG)
        try:
            self.attributes("-topmost", True)
            self.after(400, lambda: self.attributes("-topmost", False))
        except Exception:
            pass
        _ensure_style(self)
        audio_only = is_audio_file(path)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if audio_only:
            w, h = min(820, int(sw * 0.6)), 280
        else:
            w = min(1280, int(sw * 0.7))
            h = int(w * 9 / 16) + 110
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(560, 240 if audio_only else 320)
        self._full = False
        self._drag = False
        self._hide_job = None
        self._resize_job = None
        self._last_size = (0, 0)
        hint = "♪  " + (title.split("—", 1)[-1].strip() if "—" in title else os.path.basename(path))
        # Barre d'abord (espace réservé), puis zone vidéo fixe : l'image s'y inscrit
        # (ratio conservé, pas de recadrage) sans jamais pousser la barre hors de la fenêtre.
        self.bar = tk.Frame(self, bg=C_BAR, bd=0)
        self.bar.pack(side="bottom", fill="x")
        self.stage = tk.Frame(self, bg=C_BG, highlightthickness=0, bd=0)
        self.stage.pack(fill="both", expand=True)
        self.stage.pack_propagate(False)
        self.video = tk.Label(
            self.stage, bg=C_BG, fg=C_HI,
            text=("Chargement…" if not audio_only else hint),
            font=FONT_UI, cursor="hand2", borderwidth=0, highlightthickness=0,
        )
        self.video.place(relx=0.5, rely=0.5, anchor="center")
        self.pos_var = tk.DoubleVar(value=float(at or 0))
        self.pos_scale = ttk.Scale(
            self.bar, from_=0, to=1, variable=self.pos_var, orient="horizontal",
            style="Padawan.Horizontal.TScale", command=lambda v: self._on_drag(), takefocus=0,
        )
        self.pos_scale.pack(fill="x", padx=12, pady=(8, 4))
        self.pos_scale.bind("<ButtonPress-1>", self._seek_press)
        self.pos_scale.bind("<ButtonRelease-1>", self._seek_release)
        _Tip(self.pos_scale, "Clique ou glisse pour te déplacer (← / → = ±5 s)")
        row = tk.Frame(self.bar, bg=C_BAR)
        row.pack(fill="x", padx=8, pady=(0, 8))
        B = lambda t, c, tip, hi=False, side="left": self._b(row, t, c, tip, hi, side)
        self.b_play = B("▶  Lecture", self.toggle, "Lecture / pause (Espace, ou clic sur l'image)", True)
        B("⏹  Arrêt", self.stop_play, "Arrêter et revenir au début")
        B("⏪  10 s", lambda: self.skip(-10), "Reculer de 10 secondes (Maj+←)")
        B("10 s  ⏩", lambda: self.skip(10), "Avancer de 10 secondes (Maj+→)")
        self.lbl_time = tk.Label(row, text="0:00 / 0:00", bg=C_BAR, fg=C_HI, font=FONT_MONO, padx=10)
        self.lbl_time.pack(side="left")
        B("✖  Fermer", self.close, "Fermer (Échap ; en plein écran, Échap quitte d'abord le plein écran)", side="right")
        self.b_full = B("⛶  Plein écran", self.toggle_full, "Plein écran (F ou double-clic sur l'image)", side="right")
        self.lbl_vol = tk.Label(row, text="", bg=C_BAR, fg=C_FG, font=FONT_SM, width=4, anchor="w")
        self.lbl_vol.pack(side="right")
        vol0 = 80
        try:
            if hasattr(master, "vol_var"):
                vol0 = int(float(master.vol_var.get() or volume))
            else:
                vol0 = int(volume)
        except Exception:
            vol0 = int(volume)
        self.vol_var = tk.DoubleVar(value=float(vol0))
        self.vol_scale = ttk.Scale(
            row, from_=0, to=100, variable=self.vol_var, orient="horizontal", length=130,
            style="Padawan.Horizontal.TScale", command=lambda v: self._vol_label(), takefocus=0,
        )
        self.vol_scale.pack(side="right", padx=4)
        self.vol_scale.bind("<ButtonRelease-1>", lambda e: self._apply_volume())
        _Tip(self.vol_scale, "Volume (↑ / ↓)")
        self.b_mute = B("🔊", self.mute, "Couper / remettre le son (M)", side="right")
        self.player = LightPlayer(self, self.video, self._on_update)
        self.player.MAX_PIX = 1600 * 900
        self.player.muted = bool(getattr(master, "_muted", False))
        self.player.volume = int(self.vol_var.get())
        self.player.load(path, info or {})
        if self.player.duration:
            self.pos_scale.configure(to=max(1.0, self.player.duration))
        self._vol_label()
        for seq, fn in (
            ("<space>", self.toggle), ("k", self.toggle), ("K", self.toggle),
            ("f", self.toggle_full), ("F", self.toggle_full), ("<F11>", self.toggle_full),
            ("<Escape>", self._escape), ("m", self.mute), ("M", self.mute),
            ("<Left>", lambda: self.skip(-5)), ("<Right>", lambda: self.skip(5)),
            ("<Shift-Left>", lambda: self.skip(-10)), ("<Shift-Right>", lambda: self.skip(10)),
            ("j", lambda: self.skip(-10)), ("l", lambda: self.skip(10)),
            ("<Up>", lambda: self.nudge_vol(5)), ("<Down>", lambda: self.nudge_vol(-5)),
            ("<Home>", lambda: self.seek(0)), ("s", self.stop_play), ("S", self.stop_play),
        ):
            self.bind(seq, lambda e, f=fn: (f(), "break")[1])
        self.video.bind("<Button-1>", lambda e: self.toggle())
        self.video.bind("<Double-Button-1>", lambda e: self.toggle_full())
        self.bind("<MouseWheel>", lambda e: self.nudge_vol(5 if e.delta > 0 else -5))
        self.bind("<Motion>", self._show_bar)
        self.bind("<Configure>", self._on_resize)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(120, lambda: (self.focus_force(), self.play(at)))

    def _b(self, row, text, cmd, tip, hi, side):
        b = tk.Button(
            row, text=text, command=cmd,
            bg=C_ACCENT if hi else C_BTN, fg=C_ACCENT_FG if hi else C_BTN_FG,
            activebackground=C_ACCENT_ACT if hi else C_ACCENT,
            activeforeground=C_ACCENT_FG,
            font=FONT_UI, relief="raised", bd=1, padx=10, pady=5,
            cursor="hand2", takefocus=0,
        )
        b.pack(side=side, padx=3)
        _Tip(b, tip)
        return b

    def _box(self) -> Tuple[int, int]:
        """Taille de la zone fixe (le cadre), pas du label — sinon l'image grossit à chaque seek."""
        self.update_idletasks()
        st = getattr(self, "stage", self.video)
        return max(160, int(st.winfo_width())), max(90, int(st.winfo_height()))

    def play(self, at: Optional[float] = None):
        w, h = self._box()
        self._last_size = (w, h)
        if self.player.state == "end":
            at = 0.0
        self.player.play(w, h, at=at)

    def toggle(self):
        if self.player.state == "play":
            self.player.pause()
        else:
            self.play(float(self.pos_var.get() or 0))

    def stop_play(self):
        """Arrêt : pause et retour au début."""
        try:
            self.player.pause()
        except Exception:
            pass
        self.seek(0.0)

    def skip(self, d: float):
        cur = self.player.current() if self.player.state == "play" else float(self.pos_var.get() or 0)
        self.seek(cur + d)

    def seek(self, t: float):
        t = max(0.0, min(float(t), self.player.duration or float(t)))
        self.pos_var.set(t)
        w, h = self._box()
        self.player.seek(t, w, h)
        self._show_time(t)

    def mute(self):
        self.player.set_volume(int(float(self.vol_var.get())), not self.player.muted)
        self._vol_label()

    def nudge_vol(self, d: int):
        self.vol_var.set(max(0, min(100, int(float(self.vol_var.get())) + d)))
        self._apply_volume()

    def _apply_volume(self):
        v = int(float(self.vol_var.get()))
        self.player.set_volume(v, False if v > 0 else self.player.muted)
        self._vol_label()

    def _vol_label(self):
        v = int(float(self.vol_var.get()))
        self.lbl_vol.configure(text=f"{v}%")
        self.b_mute.configure(text="🔇" if (self.player.muted or v == 0) else "🔊")

    def toggle_full(self):
        self._full = not self._full
        self.attributes("-fullscreen", self._full)
        self.b_full.configure(text="🗗  Fenêtre" if self._full else "⛶  Plein écran")
        self._show_bar()

    def _escape(self):
        if self._full:
            self.toggle_full()
        else:
            self.close()

    def _show_bar(self, e=None):
        if not self.bar.winfo_ismapped():
            self.bar.pack(side="bottom", fill="x")
        if self._hide_job:
            self.after_cancel(self._hide_job)
            self._hide_job = None
        if self._full:
            self._hide_job = self.after(3000, self._auto_hide)

    def _auto_hide(self):
        self._hide_job = None
        if self._full and self.player.state == "play" and not self._drag:
            self.bar.pack_forget()

    def _on_resize(self, e):
        if e.widget is not self:
            return
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(350, self._refit)

    def _refit(self):
        self._resize_job = None
        w, h = self._box()
        if abs(w - self._last_size[0]) < 24 and abs(h - self._last_size[1]) < 24:
            return
        self._last_size = (w, h)
        if self.player.state == "play":
            self.player.play(w, h, at=self.player.current())
        elif self.player.path:
            self.player.show_still(w, h, float(self.pos_var.get() or 0))

    def _on_drag(self):
        if self._drag:
            self._show_time(float(self.pos_var.get()))

    def _seek_press(self, e):
        self._drag = True
        try:
            wd = max(1, self.pos_scale.winfo_width())
            self.pos_var.set(max(0.0, min(1.0, e.x / wd)) * float(self.pos_scale.cget("to")))
        except Exception:
            pass

    def _seek_release(self, e):
        self._drag = False
        self.seek(float(self.pos_var.get()))

    def _show_time(self, pos: float):
        dur = self.player.duration
        self.lbl_time.configure(text=f"{fmt_ts(pos)} / {fmt_ts(dur) if dur else '—'}")

    def _on_update(self, pos: float, dur: float, state: str):
        if not self._drag:
            self.pos_var.set(pos)
            self._show_time(pos)
        self.b_play.configure(text="⏸  Pause" if state == "play" else "▶  Lecture")
        if state != "play":
            self._show_bar()

    def close(self):
        pos = self.player.current() if self.player.state == "play" else float(self.pos_var.get() or 0)
        try:
            self.player.stop()
        except Exception:
            pass
        cb = self._on_close
        if cb is None:
            cb = getattr(self.app, "_bigwin_closed", None)
        if callable(cb):
            try:
                cb(pos)
            except Exception:
                logger.exception("fermeture du lecteur")
        try:
            self.destroy()
        except Exception:
            pass


def open_media_player(master, path: str, title: str = "", at: float = 0.0,
                      on_close: Optional[Callable[[float], None]] = None,
                      volume: int = 80):
    """Ouvre la grande fenêtre de lecture. Retourne (fenêtre, None) ou (None, message d'erreur)."""
    ok, err = player_available(path)
    if not ok:
        return None, err
    try:
        win = BigPlayerWindow(
            master, path, {}, float(at or 0),
            title or os.path.basename(path),
            on_close=on_close, volume=volume,
        )
        return win, None
    except Exception as ex:
        logger.exception("ouverture du lecteur")
        return None, str(ex)
