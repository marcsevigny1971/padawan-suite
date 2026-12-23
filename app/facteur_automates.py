# -*- coding: utf-8 -*-
"""
Facteur — Automates (cartes Arduino / ESP / Raspberry Pi) — module du Projet Padawan.

Pour les débutants, l'interface ne parle que de « ma carte Wi-Fi » et de « ma carte branchée en USB ».
Sous le capot :
  * carte Wi-Fi  = MQTT (paho-mqtt) via une « boîte aux lettres » (broker, ex. le Raspberry Pi) ;
  * carte USB    = port série (pyserial), une ligne de texte par message (« temperature=23.5 »).

Convention commune (les croquis fournis la suivent) :
  * Wi-Fi : canal  padawan/<nom de la carte>/<chose>   message = la valeur (ex. padawan/salon/temperature → 23.5)
  * USB   : ligne  <chose>=<valeur>                     (ex. temperature=23.5)

Sécurité :
  * un message reçu ne choisit JAMAIS l'action : les actions sont écrites par Marc dans ses règles locales ;
  * une commande libre (« executer ») déclenchée par une carte demande toujours une confirmation à l'écran ;
  * Facteur ne publie jamais sur les canaux protégés (par défaut buggy/# : la télécommande de Marc) ;
  * limite de déclenchements par minute (anti-inondation), tout est écrit dans le journal.

Le module reste optionnel : sans paho-mqtt ou pyserial, Facteur fonctionne comme avant et propose
d'installer le morceau manquant d'un clic.
"""
from __future__ import annotations

import datetime as dt
import importlib
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

AUTOMATES_VER = "1.0"
PREFIXE = "padawan"                 # padawan/<carte>/<chose>
SUJET_TEST = "padawan/test"
SUJETS_PROTEGES_DEFAUT = ["buggy/#"]  # télécommande du Raspberry Pi de Marc : jamais d'envoi
HOTE_DEFAUT = "10.0.0.28"           # adresse du Pi trouvée dans le croquis MQTT_BuggyControl de Marc
PORT_DEFAUT = 1883
VITESSES = [9600, 19200, 38400, 57600, 115200]
VITESSE_DEFAUT = 9600
MAX_MESSAGE = 2000
ACTIONS_FICHIER = ("deplacer", "copier", "renommer", "decompresser", "supprimer")

H = None   # module facteur1 (lié par bind) : jlog, C, mk_button, apply_action, Paths…


def bind(host_module) -> None:
    global H
    H = host_module


def _log(niveau: str, msg: str) -> None:
    try:
        H.jlog(niveau, "automate", msg)
    except Exception:
        pass


# ================================================================ modules optionnels
def _try_import(name: str):
    try:
        importlib.invalidate_caches()
        return importlib.import_module(name)
    except Exception:
        return None


def paho_mod():
    return _try_import("paho.mqtt.client")


def serial_mod():
    return _try_import("serial")


def deps_status() -> Dict[str, bool]:
    return {"wifi": paho_mod() is not None, "usb": serial_mod() is not None}


PIP_NAMES = {"wifi": "paho-mqtt", "usb": "pyserial"}


def install_deps(which: List[str], python_exe: str = "") -> Tuple[bool, str]:
    """Installe paho-mqtt / pyserial avec pip (aucun droit admin : --user si besoin)."""
    pkgs = [PIP_NAMES[w] for w in which if w in PIP_NAMES]
    if not pkgs:
        return True, "rien à installer"
    py = python_exe or sys.executable
    if py.lower().endswith("pythonw.exe"):
        cand = py[:-len("pythonw.exe")] + "python.exe"
        if os.path.isfile(cand):
            py = cand
    kw: Dict[str, Any] = {"capture_output": True, "timeout": 300}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000
    out = ""
    for extra in ([], ["--user"]):
        try:
            p = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check"] + extra + pkgs, **kw)
            out = (p.stdout or b"").decode("utf-8", "replace")[-600:] + (p.stderr or b"").decode("utf-8", "replace")[-600:]
            if p.returncode == 0:
                importlib.invalidate_caches()
                return True, "installé : " + ", ".join(pkgs)
        except Exception as ex:
            out = str(ex)
    return False, out


# ================================================================ conditions (filtres)
CONDITIONS = [  # (code, libellé débutant)
    ("", "n'importe quelle valeur"),
    ("=", "est exactement"),
    ("~", "contient"),
    (">", "est plus grande que"),
    ("<", "est plus petite que"),
]
_NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def first_number(text: str) -> Optional[float]:
    m = _NUM.search(text or "")
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", "."))
    except ValueError:
        return None


def make_filtre(code: str, valeur: str) -> str:
    valeur = (valeur or "").strip()
    if not code or not valeur:
        return ""
    return code + valeur


def split_filtre(f: str) -> Tuple[str, str]:
    f = (f or "").strip()
    if not f:
        return "", ""
    if f.startswith("re:"):
        return "re:", f[3:]
    if f[:2] in (">=", "<="):
        return f[:1], f[2:]
    if f[0] in "=~><":
        return f[0], f[1:]
    return "~", f


def filtre_ok(f: str, message: str) -> Tuple[bool, str]:
    """Condition simple sur la valeur reçue. Retourne (ok, explication)."""
    f = (f or "").strip()
    msg = (message or "").strip()
    if not f:
        return True, "✓ n'importe quelle valeur"
    if f.startswith("re:"):
        try:
            ok = re.search(f[3:], msg, re.IGNORECASE) is not None
        except re.error as ex:
            return False, f"✗ motif invalide : {ex}"
        return ok, ("✓" if ok else "✗") + f" motif {f[3:]}"
    op, val = f[:2] if f[:2] in (">=", "<=") else f[:1], ""
    if op in (">=", "<="):
        val = f[2:].strip()
    elif op in ("=", "~", ">", "<"):
        val = f[1:].strip()
    else:
        op, val = "~", f
    if op == "=":
        ok = msg.lower() == val.lower()
        return ok, ("✓" if ok else "✗") + f" valeur = {val}"
    if op == "~":
        ok = val.lower() in msg.lower()
        return ok, ("✓" if ok else "✗") + f" contient « {val} »"
    n, ref = first_number(msg), first_number(val)
    if n is None or ref is None:
        return False, f"✗ pas un nombre (reçu « {msg[:40]} »)"
    ok = {">": n > ref, "<": n < ref, ">=": n >= ref, "<=": n <= ref}[op]
    return ok, ("✓" if ok else "✗") + f" {n:g} {op} {ref:g}"


# ================================================================ canaux (topics)
def topic_matches(sub: str, topic: str) -> bool:
    s, t = sub.split("/"), topic.split("/")
    for i, part in enumerate(s):
        if part == "#":
            return True
        if i >= len(t):
            return False
        if part != "+" and part != t[i]:
            return False
    return len(s) == len(t)


def clean_part(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[àâä]", "a", s); s = re.sub(r"[éèêë]", "e", s); s = re.sub(r"[îï]", "i", s)
    s = re.sub(r"[ôö]", "o", s); s = re.sub(r"[ùûü]", "u", s); s = s.replace("ç", "c")
    s = re.sub(r"[^a-z0-9_\-]+", "_", s).strip("_")
    return s


def topic_for(carte: str, chose: str) -> str:
    c = clean_part(carte) or "+"
    k = clean_part(chose) or "#"
    if k == "#":
        return f"{PREFIXE}/{c}/#"
    return f"{PREFIXE}/{c}/{k}"


def topic_parts(topic: str) -> Tuple[str, str]:
    p = (topic or "").split("/")
    if len(p) >= 3 and p[0] == PREFIXE:
        return p[1], "/".join(p[2:])
    return "", topic


def protected(topic: str, liste: List[str]) -> bool:
    return any(topic_matches(p, topic) or topic.startswith(p.rstrip("#").rstrip("/") + "/") and p.endswith("#")
               for p in (liste or []))


# ================================================================ messages d'erreur rassurants
def friendly_error(ex: Any, kind: str = "wifi") -> str:
    s = str(ex or "")
    low = s.lower()
    if kind == "wifi":
        if "refused" in low or "10061" in low or "111" in low:
            return ("La boîte aux lettres Wi-Fi ne répond pas encore. Pas de panique : vérifie que le "
                    "Raspberry Pi est allumé et branché au réseau, puis réessaie.")
        if "timed out" in low or "timeout" in low or "10060" in low:
            return ("Je ne trouve pas la boîte aux lettres à cette adresse. Le Raspberry Pi est peut-être éteint "
                    "ou a changé d'adresse. Vérifie qu'il est allumé, ou demande de l'aide pour retrouver son adresse.")
        if "getaddrinfo" in low or "name or service" in low or "11001" in low:
            return "L'adresse de la boîte aux lettres semble mal écrite. Vérifie les chiffres (ex. 10.0.0.28)."
        if "not authorised" in low or "bad user" in low or "5" == low.strip():
            return "La boîte aux lettres demande un nom et un mot de passe. Ajoute-les dans les réglages avancés."
        return "La connexion Wi-Fi ne marche pas encore. Réessaie dans un instant. (détail : " + s[:120] + ")"
    if "permission" in low or "access is denied" in low or "accès refusé" in low or "busy" in low:
        return ("Ta carte USB est déjà utilisée par un autre programme (souvent le moniteur série de "
                "l'Arduino IDE). Ferme-le, puis réessaie.")
    if "could not open" in low or "no such file" in low or "filenotfound" in low or "cannot find" in low:
        return ("Je ne trouve plus ta carte USB. Débranche-la et rebranche-la, attends 3 secondes, "
                "puis clique sur « Chercher mes cartes ».")
    return "La carte USB ne répond pas encore. Débranche-la, rebranche-la, puis réessaie. (détail : " + s[:120] + ")"


# ================================================================ détection des cartes USB
KNOWN_USB = [  # (morceau de description ou VID:PID, nom convivial)
    ("2341:", "Arduino"), ("2a03:", "Arduino"), ("1a86:", "Carte Arduino/ESP (puce CH340)"),
    ("10c4:", "Carte ESP (puce CP210x)"), ("0403:", "Carte (puce FTDI)"), ("303a:", "Carte ESP32"),
    ("ch340", "Carte Arduino/ESP (puce CH340)"), ("cp210", "Carte ESP (puce CP210x)"),
    ("arduino", "Arduino"), ("ftdi", "Carte (puce FTDI)"), ("usb-serial", "Carte USB"),
    ("usb serial", "Carte USB"),
]


def list_usb_cards() -> List[Dict[str, str]]:
    """[{port, nom, detail, probable}] — probable = ressemble à un Arduino/ESP."""
    out: List[Dict[str, str]] = []
    s = serial_mod()
    if s is None:
        return out
    try:
        from serial.tools import list_ports  # type: ignore
        ports = list(list_ports.comports())
    except Exception:
        return out
    for p in ports:
        desc = f"{p.description or ''} {p.manufacturer or ''}".strip()
        vidpid = f"{p.vid:04x}:{p.pid:04x}" if p.vid is not None and p.pid is not None else ""
        nom, prob = "Port série", ""
        for key, lab in KNOWN_USB:
            if (key.endswith(":") and vidpid.startswith(key)) or (not key.endswith(":") and key in desc.lower()):
                nom, prob = lab, "1"
                break
        out.append({"port": p.device, "nom": nom, "detail": desc, "probable": prob})
    out.sort(key=lambda d: (d["probable"] != "1", d["port"]))
    return out


def usb_label(d: Dict[str, str]) -> str:
    star = "⭐ " if d.get("probable") else ""
    return f"{star}{d['nom']}  ({d['port']})"


# ================================================================ lien Wi-Fi (MQTT)
class WifiLink:
    """Connexion à la boîte aux lettres (broker MQTT). Reconnexion automatique."""

    def __init__(self, on_message: Callable[[str, str], None]) -> None:
        self.on_message = on_message
        self.client = None
        self.state = "arrêté"          # arrêté | connexion | ok | erreur
        self.detail = ""
        self.subs: set = set()
        self.lock = threading.Lock()
        self.host, self.port = "", PORT_DEFAUT
        self.last_rx = 0.0

    def start(self, host: str, port: int, user: str = "", pwd: str = "", client_id: str = "") -> bool:
        mod = paho_mod()
        if mod is None:
            self.state, self.detail = "erreur", "Le morceau « carte Wi-Fi » n'est pas installé (bouton Installer)."
            return False
        self.stop()
        self.host, self.port = host, int(port or PORT_DEFAUT)
        cid = client_id or ("facteur-" + uuid.uuid4().hex[:6])
        try:
            if hasattr(mod, "CallbackAPIVersion"):
                c = mod.Client(mod.CallbackAPIVersion.VERSION2, client_id=cid)
            else:
                c = mod.Client(client_id=cid)
        except Exception as ex:
            self.state, self.detail = "erreur", str(ex)
            return False
        if user:
            c.username_pw_set(user, pwd or None)
        c.on_connect = self._on_connect
        c.on_disconnect = self._on_disconnect
        c.on_message = self._on_msg
        try:
            c.reconnect_delay_set(2, 30)
        except Exception:
            pass
        self.client = c
        self.state, self.detail = "connexion", f"connexion à {host}…"
        try:
            c.connect_async(self.host, self.port, keepalive=30)
            c.loop_start()
        except Exception as ex:
            self.state, self.detail = "erreur", friendly_error(ex)
            return False
        return True

    def stop(self) -> None:
        c, self.client = self.client, None
        if c is not None:
            try:
                c.loop_stop()
            except Exception:
                pass
            try:
                c.disconnect()
            except Exception:
                pass
        self.state, self.detail = "arrêté", ""

    def set_subscriptions(self, topics: set) -> None:
        topics = set(t for t in topics if t)
        with self.lock:
            old, self.subs = self.subs, topics
        c = self.client
        if c is None or self.state != "ok":
            return
        for t in old - topics:
            try:
                c.unsubscribe(t)
            except Exception:
                pass
        for t in topics - old:
            try:
                c.subscribe(t, qos=0)
            except Exception:
                pass

    # callbacks paho (v1 et v2)
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        code = getattr(rc, "value", rc)
        try:
            code = int(code)
        except Exception:
            code = 0 if str(rc).lower() == "success" else 1
        if code == 0:
            self.state, self.detail = "ok", f"connecté à {self.host}"
            with self.lock:
                subs = set(self.subs)
            for t in subs:
                try:
                    client.subscribe(t, qos=0)
                except Exception:
                    pass
            _log("OK", f"carte Wi-Fi : boîte aux lettres {self.host}:{self.port} connectée")
        else:
            self.state, self.detail = "erreur", friendly_error("not authorised" if code in (4, 5) else f"code {rc}")

    def _on_disconnect(self, client, userdata, *args):
        if self.client is not None and self.state == "ok":
            self.state, self.detail = "connexion", "connexion perdue, je réessaie tout seul…"
            _log("ALERTE", "carte Wi-Fi : connexion perdue, nouvel essai automatique")

    def _on_msg(self, client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8", "replace")[:MAX_MESSAGE]
        except Exception:
            payload = ""
        self.last_rx = time.time()
        try:
            self.on_message(msg.topic, payload)
        except Exception:
            pass

    def publish(self, topic: str, payload: str, retain: bool = False) -> Tuple[bool, str]:
        c = self.client
        if c is None or self.state != "ok":
            return False, "pas connecté à la boîte aux lettres Wi-Fi"
        try:
            info = c.publish(topic, payload, qos=0, retain=bool(retain))
            rc = getattr(info, "rc", 0)
            return (rc == 0), ("envoyé" if rc == 0 else f"erreur {rc}")
        except Exception as ex:
            return False, str(ex)


def probe_broker(host: str, port: int, timeout: float = 3.0) -> Tuple[bool, str]:
    """Test rapide « la boîte aux lettres répond-elle ? » (simple connexion TCP)."""
    try:
        with socket.create_connection((host, int(port or PORT_DEFAUT)), timeout=timeout):
            return True, "La boîte aux lettres répond."
    except Exception as ex:
        return False, friendly_error(ex, "wifi")


# ================================================================ cartes USB (série)
class UsbPort:
    def __init__(self, hub: "UsbHub", port: str, baud: int) -> None:
        self.hub, self.port, self.baud = hub, port, int(baud or VITESSE_DEFAUT)
        self.ser = None
        self.state, self.detail = "connexion", ""
        self.stop_ev = threading.Event()
        self.opened_at = 0.0
        self.wlock = threading.Lock()
        self.thread = threading.Thread(target=self._run, name=f"USB-{port}", daemon=True)
        self.thread.start()

    def _open(self):
        s = serial_mod()
        if s is None:
            raise RuntimeError("pyserial absent")
        ser = s.serial_for_url(self.port, baudrate=self.baud, timeout=0.5)
        self.opened_at = time.time()
        return ser

    def _run(self) -> None:
        buf = b""
        warned = False
        while not self.stop_ev.is_set():
            if self.ser is None:
                try:
                    self.ser = self._open()
                    self.state, self.detail = "ok", f"{self.port} ouvert"
                    _log("OK", f"carte USB {self.port} : connectée ({self.baud})")
                    warned = False
                except Exception as ex:
                    self.state, self.detail = "erreur", friendly_error(ex, "usb")
                    if not warned:
                        _log("ALERTE", f"carte USB {self.port} : {self.detail}")
                        warned = True
                    self.stop_ev.wait(5)
                    continue
            try:
                chunk = self.ser.read(256)
            except Exception as ex:
                self.state, self.detail = "erreur", friendly_error(ex, "usb")
                _log("ALERTE", f"carte USB {self.port} débranchée ? {self.detail}")
                try:
                    self.ser.close()
                except Exception:
                    pass
                self.ser = None
                continue
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                txt = line.decode("utf-8", "replace").strip("\r\n\t ")[:MAX_MESSAGE]
                if txt:
                    self.hub.on_line(self.port, txt)
            if len(buf) > 8192:
                buf = b""
        try:
            if self.ser is not None:
                self.ser.close()
        except Exception:
            pass
        self.ser = None
        self.state = "arrêté"

    def send(self, line: str) -> Tuple[bool, str]:
        for _ in range(20):          # attendre l'ouverture (max 2 s)
            if self.ser is not None:
                break
            time.sleep(0.1)
        if self.ser is None:
            return False, self.detail or "carte USB pas prête"
        wait = 2.0 - (time.time() - self.opened_at)   # un Arduino redémarre à l'ouverture du port
        if wait > 0:
            time.sleep(wait)
        try:
            with self.wlock:
                self.ser.write((line.rstrip("\r\n") + "\n").encode("utf-8"))
                self.ser.flush()
            return True, "envoyé"
        except Exception as ex:
            return False, friendly_error(ex, "usb")

    def stop(self) -> None:
        self.stop_ev.set()


class UsbHub:
    def __init__(self, on_line: Callable[[str, str], None]) -> None:
        self.on_line = on_line
        self.ports: Dict[str, UsbPort] = {}
        self.lock = threading.Lock()

    def ensure(self, port: str, baud: int) -> Optional[UsbPort]:
        if not port or serial_mod() is None:
            return None
        with self.lock:
            p = self.ports.get(port)
            if p is not None and p.baud != int(baud or VITESSE_DEFAUT):
                p.stop(); p = None
            if p is None:
                p = UsbPort(self, port, baud)
                self.ports[port] = p
            return p

    def keep_only(self, wanted: Dict[str, int]) -> None:
        with self.lock:
            for k in list(self.ports):
                if k not in wanted:
                    self.ports.pop(k).stop()
        for k, b in wanted.items():
            self.ensure(k, b)

    def send(self, port: str, baud: int, line: str) -> Tuple[bool, str]:
        p = self.ensure(port, baud)
        if p is None:
            return False, ("Le morceau « carte USB » n'est pas installé (bouton Installer)."
                           if serial_mod() is None else "aucune carte USB choisie")
        return p.send(line)

    def stop_all(self) -> None:
        with self.lock:
            for p in self.ports.values():
                p.stop()
            self.ports.clear()


# ================================================================ configuration
def default_auto_config() -> Dict[str, Any]:
    return {
        "wifi": {"actif": False, "hote": HOTE_DEFAUT, "port": PORT_DEFAUT, "utilisateur": "",
                 "mdp_dpapi": "", "client_id": "facteur-" + uuid.uuid4().hex[:6],
                 "note_hote": "adresse du Raspberry Pi trouvée dans ton croquis MQTT_BuggyControl"},
        "usb": {"vitesse": VITESSE_DEFAUT, "port": "", "noms": {}},
        "limite_par_minute": 30,
        "sujets_proteges": list(SUJETS_PROTEGES_DEFAUT),
        "mode_avance": False,
    }


def merge_auto_config(data: Dict[str, Any]) -> None:
    d = default_auto_config()
    a = data.setdefault("automates", {})
    for k, v in d.items():
        if k not in a:
            a[k] = v
        elif isinstance(v, dict):
            for kk, vv in v.items():
                a[k].setdefault(kk, vv)
    for p in SUJETS_PROTEGES_DEFAUT:   # la télécommande reste protégée
        if p not in a["sujets_proteges"]:
            a["sujets_proteges"].append(p)


def trigger_of(rule: Dict[str, Any]) -> Dict[str, Any]:
    t = rule.get("declencheur")
    if not isinstance(t, dict) or not t.get("type"):
        return {"type": "fichier"}
    return t


TRIGGER_LABELS = {
    "fichier": "📁 Un fichier arrive dans un dossier",
    "wifi": "📶 Ma carte Wi-Fi envoie quelque chose",
    "usb": "🔌 Ma carte branchée en USB envoie quelque chose",
    "heure": "⏰ À une heure précise ou régulièrement",
}


def describe_trigger(t: Dict[str, Any]) -> str:
    typ = t.get("type") or "fichier"
    if typ == "wifi":
        carte, chose = topic_parts(t.get("sujet") or "")
        base = f"📶 carte Wi-Fi « {carte or '?'} » envoie « {chose or 'quelque chose'} »"
    elif typ == "usb":
        base = f"🔌 carte USB {t.get('port') or '(celle choisie)'} envoie « {t.get('chose') or 'quelque chose'} »"
    elif typ == "heure":
        if t.get("mode") == "intervalle":
            return f"⏰ toutes les {t.get('minutes') or 15} min"
        return f"⏰ chaque jour à {t.get('heure') or '08:00'}"
    else:
        return "📁 fichier"
    f = t.get("filtre") or ""
    if f:
        code, val = split_filtre(f)
        lab = dict(CONDITIONS).get(code, "motif")
        base += f" si la valeur {lab} {val}"
    return base


# ================================================================ moteur des automates
class AutomatesHub:
    """Branché sur le moteur de Facteur : écoute les cartes, déclenche les règles, envoie les messages."""

    def __init__(self, engine) -> None:
        self.engine = engine
        self.cfg = engine.cfg
        self.wifi = WifiLink(self._rx_wifi)
        self.usb = UsbHub(self._rx_usb)
        self.events: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=2000)
        self.recent: List[Dict[str, str]] = []   # derniers messages reçus/envoyés (pour l'écran)
        self.rlock = threading.Lock()
        self.rate: Dict[str, List[float]] = {}
        self.rate_warned: Dict[str, float] = {}
        self.last_fire: Dict[str, float] = {}
        self.time_done: Dict[str, str] = {}
        self.listeners: List[Callable[[Dict[str, str]], None]] = []
        self.stop_ev = threading.Event()
        self.worker: Optional[threading.Thread] = None
        self.started = time.time()

    # ---- config
    def acfg(self) -> Dict[str, Any]:
        merge_auto_config(self.cfg.data)
        return self.cfg.data["automates"]

    def default_port(self) -> str:
        return str((self.acfg().get("usb") or {}).get("port") or "")

    def _password(self) -> str:
        enc = (self.acfg().get("wifi") or {}).get("mdp_dpapi") or ""
        if not enc:
            return ""
        try:
            import base64
            return H._dpapi(base64.b64decode(enc), protect=False).decode("utf-8")
        except Exception:
            return ""

    def set_password(self, pwd: str) -> None:
        w = self.acfg()["wifi"]
        if not pwd:
            w["mdp_dpapi"] = ""
            return
        try:
            import base64
            w["mdp_dpapi"] = base64.b64encode(H._dpapi(pwd.encode("utf-8"), protect=True)).decode("ascii")
        except Exception:
            w["mdp_dpapi"] = ""

    # ---- cycle de vie
    def start(self) -> None:
        self.stop_ev.clear()
        if not (self.worker and self.worker.is_alive()):
            self.worker = threading.Thread(target=self._work, name="FacteurAutomates", daemon=True)
            self.worker.start()
        self.refresh()

    def stop(self) -> None:
        self.stop_ev.set()
        self.wifi.stop()
        self.usb.stop_all()

    def needed(self) -> Tuple[set, Dict[str, int], bool]:
        topics: set = set()
        ports: Dict[str, int] = {}
        uses_wifi = False
        baud = int((self.acfg().get("usb") or {}).get("vitesse") or VITESSE_DEFAUT)
        for r in self.cfg.rules():
            if not r.get("actif"):
                continue
            t = trigger_of(r)
            if t["type"] == "wifi" and t.get("sujet"):
                topics.add(t["sujet"]); uses_wifi = True
            elif t["type"] == "usb" and (t.get("port") or self.default_port()):
                ports[t.get("port") or self.default_port()] = int(t.get("vitesse") or baud)
            for a in r.get("actions") or []:
                if a.get("type") == "wifi_envoyer":
                    uses_wifi = True
                elif a.get("type") == "usb_envoyer" and (a.get("port") or self.default_port()):
                    ports.setdefault(a.get("port") or self.default_port(), int(a.get("vitesse") or baud))
        return topics, ports, uses_wifi

    def refresh(self) -> None:
        """À appeler après un changement de règles ou de réglages."""
        topics, ports, uses_wifi = self.needed()
        w = self.acfg()["wifi"]
        want_wifi = bool(w.get("actif")) or uses_wifi
        if want_wifi and paho_mod() is not None and w.get("hote"):
            if (self.wifi.client is None or self.wifi.host != w["hote"]
                    or int(self.wifi.port) != int(w.get("port") or PORT_DEFAUT)):
                self.wifi.start(w["hote"], int(w.get("port") or PORT_DEFAUT), w.get("utilisateur") or "",
                                self._password(), w.get("client_id") or "")
            # on écoute tout padawan/# : l'onglet « Mes cartes » montre tout ce que disent les cartes
            self.wifi.set_subscriptions(topics | {SUJET_TEST, f"{PREFIXE}/#"})
        elif not want_wifi and self.wifi.client is not None:
            self.wifi.stop()
        self.usb.keep_only(ports)

    # ---- réception
    def _note(self, sens: str, canal: str, carte: str, message: str) -> None:
        e = {"ts": dt.datetime.now().strftime("%H:%M:%S"), "sens": sens, "canal": canal, "carte": carte,
             "message": message[:200]}
        with self.rlock:
            self.recent.append(e)
            if len(self.recent) > 300:
                del self.recent[:100]
        for fn in list(self.listeners):
            try:
                fn(e)
            except Exception:
                pass

    def _own_echo(self, topic: str, payload: str) -> bool:
        """Facteur reçoit aussi ses propres envois : on ne les fait pas re-déclencher (pas de boucle)."""
        now = time.time()
        with self.rlock:
            self.sent = [x for x in getattr(self, "sent", []) if now - x[2] < 3]
            for i, (t, p, _ts) in enumerate(self.sent):
                if t == topic and p == payload:
                    del self.sent[i]
                    return True
        return False

    def _rx_wifi(self, topic: str, payload: str) -> None:
        carte, chose = topic_parts(topic)
        if self._own_echo(topic, payload):
            return
        self._note("⬅", "Wi-Fi", carte or topic, f"{chose} = {payload}" if carte else payload)
        self._push({"source": "wifi", "sujet": topic, "carte": carte, "chose": chose, "message": payload})

    def _rx_usb(self, port: str, line: str) -> None:
        chose, val = "", line
        m = re.match(r"^\s*([A-Za-z0-9_\-/]{1,40})\s*[=:]\s*(.*)$", line)
        if m:
            chose, val = m.group(1).lower(), m.group(2).strip()
        self._note("⬅", "USB", port, line)
        self._push({"source": "usb", "port": port, "carte": port, "chose": chose, "message": val, "ligne": line})

    def _push(self, ev: Dict[str, Any]) -> None:
        try:
            self.events.put_nowait(ev)
        except queue.Full:
            pass

    def inject(self, ev: Dict[str, Any]) -> None:
        """Tests : simule un message reçu."""
        self._push(ev)

    # ---- correspondance règle / message
    def match(self, rule: Dict[str, Any], ev: Dict[str, Any]) -> Tuple[bool, List[str]]:
        t = trigger_of(rule)
        why: List[str] = []
        if t["type"] != ev.get("source"):
            return False, ["✗ autre genre de déclencheur"]
        if t["type"] == "wifi":
            if not topic_matches(t.get("sujet") or "#", ev.get("sujet") or ""):
                return False, [f"✗ canal {ev.get('sujet')} ≠ {t.get('sujet')}"]
            why.append(f"✓ canal {ev.get('sujet')}")
        elif t["type"] == "usb":
            if t.get("port") and t["port"] != ev.get("port"):
                return False, [f"✗ carte {ev.get('port')} ≠ {t.get('port')}"]
            want = clean_part(t.get("chose") or "")
            if want and want != clean_part(ev.get("chose") or ""):
                return False, [f"✗ la carte a envoyé « {ev.get('chose') or ev.get('ligne')} », pas « {want} »"]
            why.append(f"✓ carte {ev.get('port')}" + (f", « {want} »" if want else ""))
        ok, w = filtre_ok(t.get("filtre") or "", ev.get("message") or "")
        why.append(w)
        return ok, why

    def _rate_ok(self, rule: Dict[str, Any]) -> bool:
        lim = max(1, int(self.acfg().get("limite_par_minute") or 30))
        now = time.time()
        lst = [x for x in self.rate.get(rule["id"], []) if now - x < 60]
        if len(lst) >= lim:
            if now - self.rate_warned.get(rule["id"], 0) > 60:
                self.rate_warned[rule["id"]] = now
                _log("ALERTE", f"« {rule.get('nom')} » : plus de {lim} déclenchements par minute, je ralentis "
                               "(ta carte envoie peut-être trop souvent).")
            self.rate[rule["id"]] = lst
            return False
        lst.append(now)
        self.rate[rule["id"]] = lst
        return True

    def _work(self) -> None:
        while not self.stop_ev.is_set():
            try:
                ev = self.events.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self.dispatch(ev)
            except Exception as ex:
                _log("ERREUR", f"message non traité : {ex}")

    def dispatch(self, ev: Dict[str, Any]) -> int:
        if self.cfg.data.get("pause_globale"):
            return 0
        n = 0
        for rule in list(self.cfg.rules()):
            if not rule.get("actif"):
                continue
            if trigger_of(rule)["type"] != ev.get("source"):
                continue
            if not H.schedule_ok(rule):
                continue
            ok, _why = self.match(rule, ev)
            if not ok:
                continue
            iv = int(rule.get("intervalle") or 0)       # anti-rebond : secondes minimum entre deux fois
            if iv and time.time() - self.last_fire.get(rule["id"], 0) < iv:
                continue
            if not self._rate_ok(rule):
                continue
            self.last_fire[rule["id"]] = time.time()
            self.engine.run_event_rule(rule, ev)
            n += 1
        return n

    def tick_time(self) -> None:
        """Déclencheurs ⏰ (appelé chaque seconde par le moteur)."""
        if self.cfg.data.get("pause_globale"):
            return
        now = dt.datetime.now()
        for rule in self.cfg.rules():
            if not rule.get("actif"):
                continue
            t = trigger_of(rule)
            if t["type"] != "heure":
                continue
            jours = t.get("jours")
            if isinstance(jours, list) and jours and now.weekday() not in jours:
                continue
            rid = rule["id"]
            if t.get("mode") == "intervalle":
                mins = max(1, int(t.get("minutes") or 15))
                last = self.last_fire.get(rid, self.started)
                if time.time() - last >= mins * 60:
                    self.last_fire[rid] = time.time()
                    self.engine.run_event_rule(rule, {"source": "heure", "message": now.strftime("%H:%M")})
            else:
                hh = (t.get("heure") or "08:00").strip()
                key = now.date().isoformat()
                if now.strftime("%H:%M") == hh and self.time_done.get(rid) != key:
                    self.time_done[rid] = key
                    self.last_fire[rid] = time.time()
                    self.engine.run_event_rule(rule, {"source": "heure", "message": hh})

    # ---- envois (actions)
    def send_wifi(self, carte: str, chose: str, valeur: str, sujet: str = "", retain: bool = False) -> str:
        topic = (sujet or "").strip() or topic_for(carte, chose)
        if "+" in topic or "#" in topic:
            raise H.ActionError("canal incomplet : choisis le nom de la carte et la chose à envoyer")
        if protected(topic, self.acfg().get("sujets_proteges") or []):
            raise H.ActionError(f"refusé : le canal « {topic} » est protégé (télécommande), Facteur n'y écrit jamais")
        w = self.acfg()["wifi"]
        if self.wifi.client is None and paho_mod() is not None and w.get("hote"):
            self.wifi.start(w["hote"], int(w.get("port") or PORT_DEFAUT), w.get("utilisateur") or "",
                            self._password(), w.get("client_id") or "")
        for _ in range(40):
            if self.wifi.state == "ok":
                break
            time.sleep(0.1)
        with self.rlock:
            if not hasattr(self, "sent"):
                self.sent = []
            self.sent.append((topic, valeur, time.time()))
        ok, msg = self.wifi.publish(topic, valeur, retain)
        if not ok:
            raise H.ActionError("carte Wi-Fi : " + (self.wifi.detail if self.wifi.state == "erreur" else msg))
        carte2, chose2 = topic_parts(topic)
        self._note("➡", "Wi-Fi", carte2 or topic, f"{chose2} = {valeur}" if carte2 else valeur)
        return f"envoyé à la carte Wi-Fi ({topic} = {valeur})"

    def send_usb(self, port: str, chose: str, valeur: str, vitesse: int = 0) -> str:
        port = port or self.default_port()
        if not port:
            raise H.ActionError("aucune carte USB choisie")
        chose = (chose or "").strip()
        line = f"{chose}={valeur}" if chose else valeur
        baud = int(vitesse or (self.acfg().get("usb") or {}).get("vitesse") or VITESSE_DEFAUT)
        ok, msg = self.usb.send(port, baud, line)
        if not ok:
            raise H.ActionError("carte USB : " + msg)
        self._note("➡", "USB", port, line)
        return f"envoyé à la carte USB {port} ({line})"

    # ---- état pour l'écran
    def status(self) -> Dict[str, Any]:
        usb = {k: (p.state, p.detail) for k, p in list(self.usb.ports.items())}
        return {"wifi": (self.wifi.state, self.wifi.detail), "usb": usb, "deps": deps_status()}


# ================================================================ « Tester ma carte »
def test_wifi_card(hub: AutomatesHub, carte: str = "", attente: float = 8.0) -> Tuple[str, List[str]]:
    """Retourne (niveau ok|presque|non, lignes à afficher)."""
    lines: List[str] = []
    if paho_mod() is None:
        return "non", ["Le morceau « carte Wi-Fi » n'est pas encore installé.",
                       "👉 Clique sur « Installer d'un clic », puis recommence."]
    w = hub.acfg()["wifi"]
    ok, msg = probe_broker(w.get("hote") or "", int(w.get("port") or PORT_DEFAUT))
    if not ok:
        return "non", ["❌ " + msg, "👉 Astuce : la boîte aux lettres, c'est le Raspberry Pi. Il doit être allumé."]
    lines.append("✅ La boîte aux lettres Wi-Fi répond (" + str(w.get("hote")) + ").")
    if hub.wifi.state != "ok":
        hub.wifi.start(w["hote"], int(w.get("port") or PORT_DEFAUT), w.get("utilisateur") or "",
                       hub._password(), w.get("client_id") or "")
        hub.refresh()
        for _ in range(50):
            if hub.wifi.state == "ok":
                break
            time.sleep(0.1)
    if hub.wifi.state != "ok":
        return "non", lines + ["❌ " + (hub.wifi.detail or "connexion impossible")]
    lines.append("✅ Facteur est connecté à la boîte aux lettres.")
    sub = topic_for(carte, "") if carte else f"{PREFIXE}/#"
    got: List[Tuple[str, str]] = []

    def grab(e):
        if e.get("sens") == "⬅" and e.get("canal") == "Wi-Fi":
            got.append((e.get("carte", ""), e.get("message", "")))
    subs = set(hub.wifi.subs) | {sub}
    hub.wifi.set_subscriptions(subs)
    hub.listeners.append(grab)
    try:
        hub.wifi.publish(SUJET_TEST, "bonjour de Facteur")
        t0 = time.time()
        while time.time() - t0 < attente and not [g for g in got if g[0] not in (SUJET_TEST, "test")
                                                  and (not carte or g[0] == clean_part(carte))]:
            time.sleep(0.2)
    finally:
        try:
            hub.listeners.remove(grab)
        except ValueError:
            pass
        hub.refresh()
    cards = [g for g in got if g[0] and g[0] not in (SUJET_TEST, "test") and (not carte or g[0] == clean_part(carte))]
    if cards and all("hors ligne" in m.lower() for _c, m in cards):
        c = cards[-1][0]
        return "presque", lines + [f"😊 Ta carte « {c} » s'est déjà connectée, mais elle semble éteinte en ce moment.",
                                   "👉 Rebranche-la (câble USB ou bloc d'alimentation), attends 20 secondes, puis réessaie."]
    echo = [g for g in got if g[0] == SUJET_TEST or "bonjour de Facteur" in g[1]]
    if echo:
        lines.append("✅ Le message d'essai est bien revenu (padawan/test).")
    if cards:
        c, m = cards[-1]
        lines.append(f"🎉 Ta carte « {c} » parle ! Dernier message : {m}")
        return "ok", lines
    lines += ["😊 Tout est prêt du côté de Facteur, mais ta carte n'a encore rien envoyé.",
              "👉 Vérifie : la carte est branchée (petite lumière), le nom et le mot de passe du Wi-Fi",
              "   sont bien écrits dans le croquis, et le croquis a été téléversé."]
    return "presque", lines


def test_usb_card(port: str, vitesse: int = VITESSE_DEFAUT, attente: float = 6.0,
                  hub: Optional[AutomatesHub] = None) -> Tuple[str, List[str]]:
    if serial_mod() is None:
        return "non", ["Le morceau « carte USB » n'est pas encore installé.",
                       "👉 Clique sur « Installer d'un clic », puis recommence."]
    if not port:
        return "non", ["Je ne vois aucune carte USB choisie.",
                       "👉 Branche ta carte avec le câble USB, attends 3 secondes et clique sur « Chercher mes cartes »."]
    lines: List[str] = []
    got: List[str] = []
    existing = hub.usb.ports.get(port) if hub else None
    if existing is not None and existing.state == "ok":
        def grab(e):
            if e.get("canal") == "USB" and e.get("carte") == port and e.get("sens") == "⬅":
                got.append(e["message"])
        hub.listeners.append(grab)
        try:
            t0 = time.time()
            while time.time() - t0 < attente and not got:
                time.sleep(0.2)
        finally:
            hub.listeners.remove(grab)
    else:
        s = serial_mod()
        try:
            ser = s.serial_for_url(port, baudrate=int(vitesse or VITESSE_DEFAUT), timeout=0.5)
        except Exception as ex:
            return "non", ["❌ " + friendly_error(ex, "usb")]
        lines.append(f"✅ Ta carte est bien branchée ({port}).")
        buf = b""
        t0 = time.time()
        try:
            while time.time() - t0 < attente and not got:
                buf += ser.read(256)
                while b"\n" in buf:
                    ln, buf = buf.split(b"\n", 1)
                    tx = ln.decode("utf-8", "replace").strip()
                    if tx:
                        got.append(tx)
        finally:
            try:
                ser.close()
            except Exception:
                pass
    if got:
        lines.append(f"🎉 Ta carte parle ! Elle a envoyé : {got[-1]}")
        return "ok", lines
    lines += ["😊 La carte est branchée, mais elle n'a rien dit pendant quelques secondes.",
              "👉 Vérifie que le croquis « Padawan USB » est bien téléversé, puis réessaie.",
              "   (Si le moniteur série de l'Arduino IDE est ouvert, ferme-le.)"]
    return "presque", lines


# ================================================================ croquis
def sketches_dir() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "facteur_automates")


def make_wifi_sketch(dest_dir: str, carte: str, hote: str, port: int = PORT_DEFAUT) -> str:
    """Copie le croquis Wi-Fi avec le nom de la carte et l'adresse de la boîte déjà remplis.
    Il ne reste que le nom et le mot de passe du Wi-Fi à écrire (2 lignes)."""
    src = os.path.join(sketches_dir(), "padawan_wifi", "padawan_wifi.ino")
    with open(src, "r", encoding="utf-8") as f:
        txt = f.read()
    nom = clean_part(carte) or "salon"
    txt = re.sub(r'(const char\* NOM_CARTE\s*=\s*)"[^"]*"', lambda m: m.group(1) + f'"{nom}"', txt)
    txt = re.sub(r'(const char\* BOITE_AUX_LETTRES\s*=\s*)"[^"]*"', lambda m: m.group(1) + f'"{hote}"', txt)
    txt = re.sub(r'(const int\s+BOITE_PORT\s*=\s*)\d+', lambda m: m.group(1) + str(int(port or PORT_DEFAUT)), txt)
    folder = os.path.join(dest_dir, f"padawan_wifi_{nom}")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, f"padawan_wifi_{nom}.ino")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    return out


# ================================================================ modèles prêts
def automate_templates(rule_factory) -> List[Dict[str, Any]]:
    docs = os.path.join(os.path.expanduser("~"), "Documents", "Padawan", "Automates")
    csv = os.path.join(docs, "mesures.csv")
    return [
        rule_factory("🔘 Bouton → allumer/éteindre une lumière (Wi-Fi)", False,
                     declencheur={"type": "wifi", "sujet": topic_for("salon", "bouton"), "filtre": ""},
                     intervalle=1,
                     actions=[{"type": "wifi_envoyer", "carte": "salon", "chose": "lumiere", "valeur": "BASCULE"}],
                     note="Quand on appuie sur le bouton de la carte « salon », sa lumière s'allume ou s'éteint."),
        rule_factory("📈 Mesure du capteur → journal + fichier (Wi-Fi)", False,
                     declencheur={"type": "wifi", "sujet": topic_for("salon", "mesure"), "filtre": ""},
                     intervalle=60,
                     actions=[{"type": "journal", "texte": "📈 Mesure {carte} : {valeur}"},
                              {"type": "fichier_ligne", "fichier": csv, "ligne": "{date};{heure};{valeur}"}],
                     note="Écrit la mesure dans le journal de Facteur et dans mesures.csv (s'ouvre avec Excel)."),
        rule_factory("⚠ Mesure trop haute → me prévenir (Wi-Fi)", False,
                     declencheur={"type": "wifi", "sujet": topic_for("salon", "mesure"), "filtre": ">800"},
                     intervalle=900,
                     actions=[{"type": "notifier", "message": "⚠ La carte {carte} mesure {valeur} !"}],
                     note="Une notification Windows si ça dépasse 800 (au plus une fois par 15 minutes)."),
        rule_factory("🔘 Bouton de la carte USB → notification", False,
                     declencheur={"type": "usb", "port": "", "chose": "bouton", "filtre": ""},
                     intervalle=1,
                     actions=[{"type": "notifier", "message": "🔘 On a appuyé sur le bouton de la carte USB"}],
                     note="Fonctionne avec le croquis padawan_usb fourni."),
        rule_factory("🔌 Carte USB → écrire ce qu'elle dit dans le journal", False,
                     declencheur={"type": "usb", "port": "", "chose": "", "filtre": ""},
                     actions=[{"type": "journal", "texte": "🔌 {carte} : {ligne}"}],
                     note="Pratique pour voir ce que ta carte Arduino raconte."),
        rule_factory("⏰ Chaque soir 20 h → allumer la lumière (Wi-Fi)", False,
                     declencheur={"type": "heure", "mode": "chaque_jour", "heure": "20:00",
                                  "jours": [0, 1, 2, 3, 4, 5, 6]},
                     actions=[{"type": "wifi_envoyer", "carte": "salon", "chose": "lumiere", "valeur": "ON"}],
                     note="Exemple d'heure qui envoie un message à une carte."),
        rule_factory("📄 Un PDF arrive → prévenir ma carte (padawan/test)", False,
                     extensions=["pdf"], intervalle=60,
                     actions=[{"type": "wifi_envoyer", "carte": "", "chose": "", "sujet": SUJET_TEST,
                               "valeur": "Nouveau fichier : {nom_ext}"}],
                     note="Exemple : un fichier qui arrive envoie un message Wi-Fi."),
    ]


# =====================================================================================================
#                                   INTERFACE (Tk) — pour débutants
# =====================================================================================================
try:
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
except Exception:   # pragma: no cover
    tk = None  # type: ignore

BADGES = {  # état -> (pastille, texte, couleur du thème)
    "ok": ("🟢", "connectée", "OK"),
    "connexion": ("🟡", "je cherche…", "WARN"),
    "erreur": ("🔴", "pas connectée", "ERR"),
    "arrêté": ("⚪", "pas utilisée", "DIM"),
}


def automates_dir() -> str:
    return os.path.join(os.path.expanduser("~"), "Documents", "Padawan", "Automates")


def _C(k: str) -> str:
    return H.C.get(k, "#888888")


# ------------------------------------------------------------------ petits schémas dessinés
def _box(cv, x, y, w, h, text, fill, sub=""):
    cv.create_rectangle(x, y, x + w, y + h, fill=fill, outline=_C("HI"), width=2)
    cv.create_text(x + w / 2, y + h / 2 - (7 if sub else 0), text=text, fill="#000000",
                   font=("Segoe UI Emoji", 11, "bold"))
    if sub:
        cv.create_text(x + w / 2, y + h / 2 + 12, text=sub, fill="#000000", font=("Segoe UI", 8))


def _waves(cv, x1, x2, y, label):
    cv.create_line(x1, y, x2, y, fill=_C("FG"), width=3, dash=(6, 4), arrow="both")
    cv.create_text((x1 + x2) / 2, y - 14, text=label, fill=_C("TEXT"), font=("Segoe UI", 9))


def draw_diagram(cv, kind: str) -> None:
    """Schémas simples : wifi, usb, bouton, led."""
    cv.delete("all")
    W = int(cv.cget("width")); Hh = int(cv.cget("height"))
    cv.create_rectangle(0, 0, W, Hh, fill=_C("CARD"), outline="")
    y = Hh / 2 - 30
    if kind == "wifi":
        _box(cv, 10, y, 150, 64, "🔧 Ma carte", "#FFE08A", "ESP8266 / ESP32")
        _waves(cv, 165, 250, y + 32, "Wi-Fi")
        _box(cv, 255, y, 170, 64, "📮 Boîte aux lettres", "#BDE5FF", "le Raspberry Pi")
        _waves(cv, 430, 515, y + 32, "réseau")
        _box(cv, 520, y, 150, 64, "💻 Facteur", "#C8F7C5", "ce PC")
        cv.create_text(W / 2, Hh - 14, fill=_C("DIM"), font=("Segoe UI", 9),
                       text="Ta carte dépose ses messages dans la boîte aux lettres ; Facteur les lit (et peut lui répondre).")
    elif kind == "usb":
        _box(cv, 60, y, 170, 64, "🔧 Ma carte", "#FFE08A", "Arduino Uno, Nano…")
        cv.create_line(235, y + 32, 420, y + 32, fill=_C("HI"), width=6)
        cv.create_text(327, y + 14, text="câble USB", fill=_C("TEXT"), font=("Segoe UI", 9))
        _box(cv, 425, y, 170, 64, "💻 Facteur", "#C8F7C5", "ce PC")
        cv.create_text(W / 2, Hh - 14, fill=_C("DIM"), font=("Segoe UI", 9),
                       text="Branche la carte avec son câble USB : c'est tout ! Facteur la trouve tout seul.")
    elif kind in ("bouton", "led"):
        _box(cv, 20, y - 10, 140, 84, "🔧 Carte", "#FFE08A", "broche D5 / GND" if kind == "bouton" else "broche D6 / GND")
        if kind == "bouton":
            cv.create_line(160, y + 10, 300, y + 10, fill="#FF5555", width=3)
            cv.create_text(230, y - 2, text="fil 1 : broche D5", fill=_C("TEXT"), font=("Segoe UI", 9))
            cv.create_rectangle(300, y - 5, 360, y + 65, fill="#DDDDDD", outline="#333333", width=2)
            cv.create_oval(315, y + 15, 345, y + 45, fill="#333333")
            cv.create_text(330, y + 80, text="bouton", fill=_C("TEXT"), font=("Segoe UI", 9))
            cv.create_line(160, y + 55, 300, y + 55, fill="#333333", width=3)
            cv.create_text(230, y + 67, text="fil 2 : GND", fill=_C("TEXT"), font=("Segoe UI", 9))
            cv.create_text(W / 2 + 120, y + 30, fill=_C("DIM"), font=("Segoe UI", 9), anchor="w",
                           text="Pas de résistance à ajouter :\nla carte s'en occupe.")
        else:
            cv.create_line(160, y + 10, 250, y + 10, fill="#FF5555", width=3)
            cv.create_rectangle(250, y + 2, 300, y + 18, fill="#C8A165", outline="#333333")
            cv.create_text(275, y - 6, text="résistance 220 Ω", fill=_C("TEXT"), font=("Segoe UI", 8))
            cv.create_line(300, y + 10, 340, y + 10, fill="#FF5555", width=3)
            cv.create_oval(340, y - 5, 370, y + 25, fill="#FF3333", outline="#333333")
            cv.create_text(355, y + 38, text="LED (patte longue ici)", fill=_C("TEXT"), font=("Segoe UI", 8))
            cv.create_line(370, y + 10, 400, y + 10, 400, y + 55, 160, y + 55, fill="#333333", width=3)
            cv.create_text(280, y + 67, text="retour : GND", fill=_C("TEXT"), font=("Segoe UI", 9))


# ------------------------------------------------------------------ utilitaires UI
def _bg(w) -> str:
    try:
        return w.cget("bg")
    except Exception:
        return _C("BG")


def big_button(parent, text, cmd, kind="accent", tip=""):
    b = H.mk_button(parent, text, cmd, kind, tip=tip)
    b.configure(padx=16, pady=8, font=H.fnt("GUIB"))
    return b


def run_bg(widget, fn, done) -> None:
    """Exécute fn() dans un fil à part, puis done(résultat) dans l'interface."""
    def worker():
        try:
            res = fn()
        except Exception as ex:
            res = ex
        try:
            widget.after(0, lambda: done(res))
        except Exception:
            pass
    threading.Thread(target=worker, daemon=True).start()


def show_result(parent, level: str, lines: List[str], title: str = "Tester ma carte") -> None:
    d = H.Modal(parent, title, 680, 380)
    head = {"ok": ("🎉 Ça marche !", "OK"), "presque": ("😊 Presque !", "WARN"),
            "non": ("🙂 Pas encore, mais on va y arriver", "ERR")}.get(level, ("Résultat", "FG"))
    tk.Label(d, text=head[0], fg=_C(head[1]), bg=_C("BG"), font=(H.fnt("GTitle").actual("family"), 18, "bold")
             ).pack(anchor="w", padx=18, pady=(16, 8))
    body = tk.Frame(d, bg=_C("BG"), padx=18); body.pack(fill="both", expand=True)
    for ln in lines:
        H.mk_label(body, ln, "TEXT", "GUI", wraplength=630, justify="left").pack(anchor="w", pady=2)
    bot = tk.Frame(d, bg=_C("PANEL"), padx=10, pady=8); bot.pack(fill="x", side="bottom")
    H.mk_button(bot, "OK", d.cancel, "accent").pack(side="right")


def ensure_dep(parent, which: str, after: Optional[Callable[[], None]] = None) -> bool:
    """Vérifie le morceau nécessaire ; propose de l'installer d'un clic. Retourne True si présent."""
    if deps_status()[which]:
        return True
    lab = "les cartes Wi-Fi" if which == "wifi" else "les cartes branchées en USB"
    if not messagebox.askyesno(H.APP_NAME, f"Pour parler avec {lab}, Facteur a besoin d'un petit morceau "
                               f"gratuit ({PIP_NAMES[which]}).\n\nJe l'installe maintenant ? (environ 30 secondes, "
                               "Internet nécessaire)", parent=parent):
        return False
    install_ui(parent, [which], after)
    return False


def install_ui(parent, which: List[str], after: Optional[Callable[[], None]] = None) -> None:
    d = H.Modal(parent, "Installation", 520, 200)
    H.mk_label(d, "⏳ J'installe le morceau manquant…\nTu peux continuer à utiliser Facteur.", "HI", "GUIB",
               justify="left").pack(anchor="w", padx=16, pady=16)
    pb = ttk.Progressbar(d, mode="indeterminate"); pb.pack(fill="x", padx=16); pb.start(12)

    def done(res):
        try:
            pb.stop(); d.destroy()
        except Exception:
            pass
        ok, msg = res if isinstance(res, tuple) else (False, str(res))
        if ok:
            try:
                import site
                site.addsitedir(site.getusersitepackages())
            except Exception:
                pass
            _log("OK", "automates : " + msg)
            messagebox.showinfo(H.APP_NAME, "✅ C'est installé ! Tu peux maintenant brancher ta carte.", parent=parent)
            if after:
                after()
        else:
            _log("ERREUR", "installation : " + msg[-300:])
            messagebox.showwarning(H.APP_NAME, "L'installation n'a pas marché cette fois-ci.\n\n"
                                   "👉 Vérifie que tu es connecté à Internet, puis réessaie.\n"
                                   "(Détail technique dans le Journal.)", parent=parent)
    run_bg(d, lambda: install_deps(which, H.find_python()), done)


def usb_choices() -> Tuple[List[str], Dict[str, str]]:
    cards = list_usb_cards()
    labels = [usb_label(c) for c in cards]
    return labels, {usb_label(c): c["port"] for c in cards}


def port_from_label(lab: str) -> str:
    m = re.search(r"\(([^()]+)\)\s*$", lab or "")
    return m.group(1) if m else (lab or "").strip()


def write_sketch_copy(name: str) -> str:
    """Copie un croquis fourni dans Documents\\Padawan\\Automates (rien à remplir pour l'USB)."""
    src = os.path.join(sketches_dir(), name, name + ".ino")
    folder = os.path.join(automates_dir(), name)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, name + ".ino")
    with open(src, "r", encoding="utf-8") as f:
        txt = f.read()
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    return out


# ------------------------------------------------------------------ onglet « Mes cartes »
class CardsTab:
    def __init__(self, parent, app) -> None:
        self.app, self.p = app, parent
        self.hub: AutomatesHub = app.engine.auto
        a = self.hub.acfg()
        self.v_adv = tk.BooleanVar(value=bool(a.get("mode_avance")))
        sf = H.ScrollFrame(parent, _C("BG")); sf.pack(fill="both", expand=True)
        t = self.root = sf.inner
        head = tk.Frame(t, bg=_C("BG")); head.pack(fill="x", padx=12, pady=(10, 4))
        H.mk_label(head, "🤖 Mes cartes (Arduino, ESP…)", "HI", "GTitle").pack(side="left")
        big_button(head, "✨ Brancher ma carte (assistant)", lambda: wizard(app),
                   tip="Je te guide pas à pas, avec des images. Aucune connaissance technique nécessaire.").pack(side="right")
        H.mk_label(t, "Facteur peut écouter tes petites cartes électroniques et leur répondre. "
                      "Exemple : tu appuies sur un bouton → Facteur range un fichier, t'envoie une notification "
                      "ou allume une lumière.", "DIM", "GUI", wraplength=980, justify="left").pack(anchor="w", padx=12)
        self.dep_bar = tk.Frame(t, bg=_C("BG")); self.dep_bar.pack(fill="x", padx=12, pady=4)
        row = tk.Frame(t, bg=_C("BG")); row.pack(fill="x", padx=8, pady=6)
        # --- carte Wi-Fi
        cw = tk.Frame(row, bg=_C("CARD"), padx=12, pady=10, highlightthickness=1, highlightbackground=_C("LINE"))
        cw.pack(side="left", fill="both", expand=True, padx=4)
        H.mk_label(cw, "📶 Ma carte Wi-Fi", "HI", "GTitle", bg=_C("CARD")).pack(anchor="w")
        H.mk_label(cw, "ESP8266, ESP32… (elle parle par le Wi-Fi de la maison)", "DIM", "GSM", bg=_C("CARD")).pack(anchor="w")
        self.lbl_wifi = tk.Label(cw, text="", bg=_C("CARD"), fg=_C("TEXT"), font=H.fnt("GUIB"))
        self.lbl_wifi.pack(anchor="w", pady=6)
        r = tk.Frame(cw, bg=_C("CARD")); r.pack(fill="x")
        H.mk_label(r, "Nom de ma carte :", "TEXT", "GUI", bg=_C("CARD")).pack(side="left")
        self.v_carte = tk.StringVar(value=a.get("derniere_carte") or "salon")
        H.mk_entry(r, self.v_carte, 14).pack(side="left", padx=6)
        H.Tooltip(r, "Le même nom que dans ton croquis (ligne NOM_CARTE). Ex. salon, garage, serre.")
        br = tk.Frame(cw, bg=_C("CARD")); br.pack(fill="x", pady=(8, 0))
        big_button(br, "🔍 Tester ma carte", self.test_wifi,
                   tip="Vérifie la boîte aux lettres et écoute ta carte pendant quelques secondes.").pack(side="left")
        H.mk_button(br, "🔌 Me connecter", self.connect_wifi,
                    tip="Facteur reste connecté pour écouter tes cartes Wi-Fi.").pack(side="left", padx=6)
        H.mk_button(br, "📝 Créer mon croquis", self.make_wifi_sketch,
                    tip="Prépare un croquis avec le nom de ta carte et l'adresse de la boîte déjà remplis : "
                        "il ne reste que le nom et le mot de passe de ton Wi-Fi.").pack(side="left")
        # --- carte USB
        cu = tk.Frame(row, bg=_C("CARD"), padx=12, pady=10, highlightthickness=1, highlightbackground=_C("LINE"))
        cu.pack(side="left", fill="both", expand=True, padx=4)
        H.mk_label(cu, "🔌 Ma carte branchée en USB", "HI", "GTitle", bg=_C("CARD")).pack(anchor="w")
        H.mk_label(cu, "Arduino Uno, Nano, Mega… (branchée avec son câble)", "DIM", "GSM", bg=_C("CARD")).pack(anchor="w")
        self.lbl_usb = tk.Label(cu, text="", bg=_C("CARD"), fg=_C("TEXT"), font=H.fnt("GUIB"))
        self.lbl_usb.pack(anchor="w", pady=6)
        r2 = tk.Frame(cu, bg=_C("CARD")); r2.pack(fill="x")
        self.v_usb = tk.StringVar(value="")
        self.cb_usb = ttk.Combobox(r2, textvariable=self.v_usb, state="readonly", width=34)
        self.cb_usb.pack(side="left")
        self.cb_usb.bind("<<ComboboxSelected>>", lambda _e: self._usb_selected())
        H.mk_button(r2, "🔄 Chercher mes cartes", self.scan_usb,
                    tip="Branche ta carte, attends 3 secondes, puis clique ici.").pack(side="left", padx=6)
        bu = tk.Frame(cu, bg=_C("CARD")); bu.pack(fill="x", pady=(8, 0))
        big_button(bu, "🔍 Tester ma carte", self.test_usb,
                   tip="Écoute ta carte quelques secondes et te dit si elle parle.").pack(side="left")
        H.mk_button(bu, "📝 Ouvrir le croquis USB", self.open_usb_sketch,
                    tip="Le croquis à téléverser dans ta carte avec l'Arduino IDE. Rien à remplir !").pack(side="left", padx=6)
        # --- envoyer un message d'essai
        se = tk.Frame(t, bg=_C("CARD"), padx=12, pady=8, highlightthickness=1, highlightbackground=_C("LINE"))
        se.pack(fill="x", padx=12, pady=6)
        H.mk_label(se, "💬 Envoyer un message à ma carte (pour essayer)", "HI", "GUIB", bg=_C("CARD")).pack(anchor="w")
        r3 = tk.Frame(se, bg=_C("CARD")); r3.pack(fill="x", pady=4)
        self.v_dest = tk.StringVar(value="wifi")
        for val, lab in (("wifi", "📶 carte Wi-Fi"), ("usb", "🔌 carte USB")):
            tk.Radiobutton(r3, text=lab, variable=self.v_dest, value=val, bg=_C("CARD"), fg=_C("TEXT"),
                           selectcolor=_C("ENTRY_BG"), activebackground=_C("CARD"), font=H.fnt("GUI")).pack(side="left")
        self.v_chose = tk.StringVar(value="lumiere"); self.v_val = tk.StringVar(value="BASCULE")
        H.mk_label(r3, "   quoi :", "TEXT", "GUI", bg=_C("CARD")).pack(side="left")
        ttk.Combobox(r3, textvariable=self.v_chose, values=["lumiere", "message", "moteur"], width=10).pack(side="left", padx=4)
        H.mk_label(r3, "valeur :", "TEXT", "GUI", bg=_C("CARD")).pack(side="left")
        ttk.Combobox(r3, textvariable=self.v_val, values=["ON", "OFF", "BASCULE"], width=10).pack(side="left", padx=4)
        H.mk_button(r3, "Envoyer ➜", self.send_test, "accent",
                    tip="Avec le croquis fourni : lumiere = ON / OFF / BASCULE allume ou éteint la petite lumière de la carte.").pack(side="left", padx=6)
        # --- ce que mes cartes disent
        H.mk_label(t, "👂 Ce que mes cartes disent (en direct)", "HI", "GUIB").pack(anchor="w", padx=12, pady=(8, 0))
        self.tree = ttk.Treeview(t, columns=("ts", "sens", "canal", "carte", "message"), show="headings", height=9)
        for c, lab, w in (("ts", "Heure", 80), ("sens", "", 70), ("canal", "Par", 60), ("carte", "Carte", 140),
                          ("message", "Message", 520)):
            self.tree.heading(c, text=lab); self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="x", padx=12, pady=4)
        ex = tk.Frame(t, bg=_C("BG")); ex.pack(fill="x", padx=12, pady=4)
        H.mk_button(ex, "📚 Exemples prêts à l'emploi…", app.templates,
                    tip="Des règles toutes faites (bouton → lumière, mesure → fichier Excel…).").pack(side="left")
        H.mk_button(ex, "📁 Ouvrir mes croquis", lambda: (os.makedirs(automates_dir(), exist_ok=True),
                                                         H.open_path(automates_dir())),
                    tip=automates_dir()).pack(side="left", padx=6)
        H.mk_button(ex, "📖 Mode d'emploi", lambda: H.open_path(os.path.join(sketches_dir(), "LISEZMOI.txt")),
                    "ghost").pack(side="left")
        # --- réglages avancés
        adv = tk.Frame(t, bg=_C("BG")); adv.pack(fill="x", padx=12, pady=(10, 4))
        H.mk_check(adv, "Afficher les réglages techniques (pour les curieux)", self.v_adv, cmd=self._toggle_adv).pack(anchor="w")
        self.adv_box = tk.Frame(t, bg=_C("CARD"), padx=12, pady=8, highlightthickness=1, highlightbackground=_C("LINE"))
        self._build_adv()
        self._toggle_adv(save=False)
        # les messages arrivent dans un autre fil : on les met en file et l'interface les lit (sans risque)
        self.inbox: "queue.Queue[Dict[str, str]]" = queue.Queue()
        self.hub.listeners.append(self.inbox.put)
        with self.hub.rlock:
            for e in self.hub.recent[-50:]:
                self._on_msg(e)
        self._poll()
        self.scan_usb(quiet=True)
        self.refresh()

    # ---- réglages avancés
    def _build_adv(self):
        a = self.hub.acfg(); w = a["wifi"]
        b = self.adv_box
        H.mk_label(b, "Réglages techniques", "HI", "GUIB", bg=_C("CARD")).grid(row=0, column=0, columnspan=4, sticky="w")
        self.v_host = tk.StringVar(value=w.get("hote") or "")
        self.v_port = tk.StringVar(value=str(w.get("port") or PORT_DEFAUT))
        self.v_user = tk.StringVar(value=w.get("utilisateur") or "")
        self.v_pwd = tk.StringVar(value="")
        self.v_actif = tk.BooleanVar(value=bool(w.get("actif")))
        self.v_baud = tk.StringVar(value=str((a.get("usb") or {}).get("vitesse") or VITESSE_DEFAUT))
        self.v_lim = tk.StringVar(value=str(a.get("limite_par_minute") or 30))
        self.v_prot = tk.StringVar(value=", ".join(a.get("sujets_proteges") or []))
        rows = [("Adresse de la boîte aux lettres (broker MQTT)", self.v_host, 22,
                 "Adresse IP du Raspberry Pi (mosquitto). Trouvée dans ton croquis : " + HOTE_DEFAUT),
                ("Port", self.v_port, 8, "1883 en général"),
                ("Nom d'utilisateur (facultatif)", self.v_user, 18, "Vide si ta boîte n'en demande pas"),
                ("Mot de passe (facultatif)", self.v_pwd, 18, "Gardé chiffré (Windows) ; vide = ne change pas"),
                ("Vitesse USB (bauds)", self.v_baud, 8, "9600 avec les croquis fournis"),
                ("Maximum de déclenchements par minute", self.v_lim, 6, "Protection si une carte envoie trop vite"),
                ("Canaux protégés (Facteur n'y écrit jamais)", self.v_prot, 30, "Ex. buggy/# (la télécommande)")]
        for i, (lab, var, wd, tip) in enumerate(rows, start=1):
            H.mk_label(b, lab, "TEXT", "GSM", bg=_C("CARD")).grid(row=i, column=0, sticky="w", pady=1)
            e = H.mk_entry(b, var, wd)
            if var is self.v_pwd:
                e.configure(show="•")
            e.grid(row=i, column=1, sticky="w", padx=6)
            H.mk_label(b, tip, "DIM", "GSM", bg=_C("CARD")).grid(row=i, column=2, sticky="w")
        H.mk_check(b, "Rester connecté à la boîte aux lettres même sans règle Wi-Fi", self.v_actif, _C("CARD")
                   ).grid(row=len(rows) + 1, column=0, columnspan=3, sticky="w", pady=4)
        H.mk_button(b, "Enregistrer les réglages techniques", self.save_adv, "accent"
                    ).grid(row=len(rows) + 2, column=0, sticky="w", pady=4)
        H.mk_label(b, f"Canal d'essai : {SUJET_TEST}  ·  convention : {PREFIXE}/<carte>/<chose>  ·  "
                      f"USB : une ligne « chose=valeur »", "DIM", "GSM", bg=_C("CARD")
                   ).grid(row=len(rows) + 3, column=0, columnspan=3, sticky="w")

    def _toggle_adv(self, save=True):
        if self.v_adv.get():
            self.adv_box.pack(fill="x", padx=12, pady=(0, 12))
        else:
            self.adv_box.pack_forget()
        if save:
            self.hub.acfg()["mode_avance"] = bool(self.v_adv.get())
            self.app.cfg.save()

    def save_adv(self):
        a = self.hub.acfg(); w = a["wifi"]
        try:
            port = int(self.v_port.get() or PORT_DEFAUT); baud = int(self.v_baud.get() or VITESSE_DEFAUT)
            lim = max(1, int(self.v_lim.get() or 30))
        except ValueError:
            messagebox.showwarning(H.APP_NAME, "Le port, la vitesse et le maximum doivent être des nombres.", parent=self.p)
            return
        w["hote"] = self.v_host.get().strip(); w["port"] = port
        w["utilisateur"] = self.v_user.get().strip(); w["actif"] = bool(self.v_actif.get())
        if self.v_pwd.get():
            self.hub.set_password(self.v_pwd.get()); self.v_pwd.set("")
        a["usb"]["vitesse"] = baud; a["limite_par_minute"] = lim
        a["sujets_proteges"] = [x.strip() for x in re.split(r"[,;\s]+", self.v_prot.get()) if x.strip()]
        merge_auto_config(self.app.cfg.data)
        self.app.cfg.save()
        self.hub.wifi.stop()
        self.hub.refresh()
        _log("OK", "réglages techniques des cartes enregistrés")
        messagebox.showinfo(H.APP_NAME, "✅ Réglages enregistrés.", parent=self.p)

    # ---- état
    def refresh(self):
        st = self.hub.status()
        deps = st["deps"]
        for w in self.dep_bar.winfo_children():
            w.destroy()
        miss = [k for k, v in deps.items() if not v]
        if miss:
            box = tk.Frame(self.dep_bar, bg=_C("CARD"), padx=10, pady=6, highlightthickness=1, highlightbackground=_C("WARN"))
            box.pack(fill="x")
            names = " et ".join("cartes Wi-Fi" if m == "wifi" else "cartes USB" for m in miss)
            H.mk_label(box, f"🧩 Il manque un petit morceau gratuit pour les {names}. Rien de grave : "
                            "le reste de Facteur marche normalement.", "WARN", "GUI", bg=_C("CARD")).pack(side="left")
            H.mk_button(box, "⬇ Installer d'un clic", lambda: install_ui(self.p, miss, self.after_install), "accent"
                        ).pack(side="right")
        ws, wd = st["wifi"]
        dot, txt, col = BADGES.get(ws, BADGES["arrêté"])
        if not deps["wifi"]:
            dot, txt, col = "⚪", "morceau à installer", "DIM"
        extra = ""
        if ws == "erreur" and wd:
            extra = "\n" + wd
        self.lbl_wifi.configure(text=f"{dot} Boîte aux lettres : {txt}{extra}", fg=_C(col), wraplength=440, justify="left")
        port = self.hub.default_port()
        if not deps["usb"]:
            self.lbl_usb.configure(text="⚪ morceau à installer", fg=_C("DIM"))
        elif port and port in st["usb"]:
            s2, d2 = st["usb"][port]
            dot, txt, col = BADGES.get(s2, BADGES["arrêté"])
            self.lbl_usb.configure(text=f"{dot} {port} : {txt}" + (f"\n{d2}" if s2 == "erreur" else ""),
                                   fg=_C(col), wraplength=440, justify="left")
        elif port:
            self.lbl_usb.configure(text=f"⚪ {port} choisie (écoutée dès qu'une règle l'utilise)", fg=_C("DIM"))
        else:
            self.lbl_usb.configure(text="⚪ aucune carte choisie", fg=_C("DIM"))

    def _poll(self):
        try:
            for _ in range(200):
                self._on_msg(self.inbox.get_nowait())
        except queue.Empty:
            pass
        try:
            if self.p.winfo_exists():
                self.p.after(400, self._poll)
        except Exception:
            pass

    def after_install(self):
        self.hub.refresh(); self.scan_usb(quiet=True); self.refresh()

    def _on_msg(self, e):
        try:
            sens = {"⬅": "reçu", "➡": "envoyé"}.get(e.get("sens", ""), e.get("sens", ""))
            self.tree.insert("", 0, values=(e["ts"], sens, e["canal"], e["carte"], e["message"]))
            kids = self.tree.get_children()
            for k in kids[120:]:
                self.tree.delete(k)
        except Exception:
            pass

    # ---- Wi-Fi
    def _save_carte(self):
        self.hub.acfg()["derniere_carte"] = clean_part(self.v_carte.get()) or "salon"
        self.app.cfg.save()

    def test_wifi(self):
        if not ensure_dep(self.p, "wifi", self.after_install):
            return
        self._save_carte()
        carte = clean_part(self.v_carte.get())
        self.lbl_wifi.configure(text="⏳ Je teste… (jusqu'à 10 secondes)", fg=_C("WARN"))
        run_bg(self.p, lambda: test_wifi_card(self.hub, carte),
               lambda res: (self.refresh(), show_result(self.p, *res) if isinstance(res, tuple)
                            else show_result(self.p, "non", [friendly_error(res)])))

    def connect_wifi(self):
        if not ensure_dep(self.p, "wifi", self.after_install):
            return
        self.hub.acfg()["wifi"]["actif"] = True
        self.v_actif.set(True)
        self.app.cfg.save(); self.hub.refresh()
        self.p.after(1500, self.refresh)

    def make_wifi_sketch(self):
        self._save_carte()
        w = self.hub.acfg()["wifi"]
        try:
            out = make_wifi_sketch(automates_dir(), self.v_carte.get(), w.get("hote") or HOTE_DEFAUT,
                                   int(w.get("port") or PORT_DEFAUT))
        except Exception as ex:
            messagebox.showwarning(H.APP_NAME, f"Je n'arrive pas à créer le croquis ({ex}).", parent=self.p)
            return
        messagebox.showinfo(H.APP_NAME, "📝 Ton croquis est prêt !\n\n" + out + "\n\nOuvre-le avec l'Arduino IDE et "
                            "remplis seulement 2 lignes : le nom de ton Wi-Fi et son mot de passe "
                            "(elles sont marquées 👉 dans le croquis).", parent=self.p)
        H.reveal(out)

    # ---- USB
    def scan_usb(self, quiet=False):
        if not deps_status()["usb"]:
            self.cb_usb.configure(values=[]); self.v_usb.set("")
            if not quiet:
                ensure_dep(self.p, "usb", self.after_install)
            return
        labels, _m = usb_choices()
        self.cb_usb.configure(values=labels)
        cur = self.hub.default_port()
        sel = next((l for l in labels if port_from_label(l) == cur), "")
        if not sel:   # on ne choisit tout seul qu'une carte qui ressemble à un Arduino/ESP (⭐)
            sel = next((l for l in labels if l.startswith("⭐")), "")
        self.v_usb.set(sel)
        if sel and port_from_label(sel) != cur:
            self._usb_selected()
        if not quiet and not labels:
            messagebox.showinfo(H.APP_NAME, "Je ne vois aucune carte USB pour l'instant.\n\n👉 Branche ta carte avec "
                                "son câble USB, attends 3 secondes, puis clique encore sur « Chercher mes cartes ».\n\n"
                                "Astuce : certains câbles servent seulement à recharger. Si rien n'apparaît, "
                                "essaie un autre câble.", parent=self.p)
        self.refresh()

    def _usb_selected(self):
        self.hub.acfg()["usb"]["port"] = port_from_label(self.v_usb.get())
        self.app.cfg.save(); self.hub.refresh(); self.refresh()

    def test_usb(self):
        if not ensure_dep(self.p, "usb", self.after_install):
            return
        port = port_from_label(self.v_usb.get())
        baud = int((self.hub.acfg().get("usb") or {}).get("vitesse") or VITESSE_DEFAUT)
        self.lbl_usb.configure(text="⏳ J'écoute ta carte… (6 secondes)", fg=_C("WARN"))
        run_bg(self.p, lambda: test_usb_card(port, baud, hub=self.hub),
               lambda res: (self.refresh(), show_result(self.p, *res) if isinstance(res, tuple)
                            else show_result(self.p, "non", [friendly_error(res, "usb")])))

    def open_usb_sketch(self):
        try:
            out = write_sketch_copy("padawan_usb")
        except Exception as ex:
            messagebox.showwarning(H.APP_NAME, f"Croquis introuvable ({ex}).", parent=self.p)
            return
        H.reveal(out)

    # ---- envoi d'essai
    def send_test(self):
        chose, val = self.v_chose.get().strip(), self.v_val.get().strip()
        if self.v_dest.get() == "wifi":
            if not ensure_dep(self.p, "wifi", self.after_install):
                return
            carte = clean_part(self.v_carte.get())
            fn = lambda: self.hub.send_wifi(carte, chose, val)
        else:
            if not ensure_dep(self.p, "usb", self.after_install):
                return
            port = port_from_label(self.v_usb.get())
            fn = lambda: self.hub.send_usb(port, chose, val)

        def done(res):
            if isinstance(res, Exception):
                messagebox.showwarning(H.APP_NAME, "Le message n'est pas parti.\n\n" + str(res), parent=self.p)
            self.refresh()
        run_bg(self.p, fn, done)


# ------------------------------------------------------------------ déclencheur dans l'éditeur de règle
class TriggerPanel(tk.Frame if tk else object):  # type: ignore[misc]
    """« Quand ? » : un fichier arrive / ma carte Wi-Fi / ma carte USB / une heure."""

    def __init__(self, parent, app, trig: Dict[str, Any], on_change: Callable[[], None]) -> None:
        super().__init__(parent, bg=_C("CARD"), padx=10, pady=8, highlightthickness=1, highlightbackground=_C("HI"))
        self.app, self.on_change = app, on_change
        t = dict(trig or {"type": "fichier"})
        self.v_type = tk.StringVar(value=t.get("type") or "fichier")
        H.mk_label(self, "Qu'est-ce qui déclenche la règle ?", "HI", "GUIB", bg=_C("CARD")).pack(anchor="w")
        g = tk.Frame(self, bg=_C("CARD")); g.pack(fill="x", pady=2)
        for i, (k, lab) in enumerate(TRIGGER_LABELS.items()):
            tk.Radiobutton(g, text=lab, variable=self.v_type, value=k, command=self._changed, bg=_C("CARD"),
                           fg=_C("TEXT"), selectcolor=_C("ENTRY_BG"), activebackground=_C("CARD"),
                           activeforeground=_C("HI"), font=H.fnt("GUI"), anchor="w"
                           ).grid(row=i, column=0, sticky="w", padx=4, pady=0)
        carte, chose = topic_parts(t.get("sujet") or "")
        code, val = split_filtre(t.get("filtre") or "")
        self.v_carte = tk.StringVar(value=carte if carte and carte != "+" else
                                    ((app.cfg.data.get("automates") or {}).get("derniere_carte") or "salon"))
        self.v_chose = tk.StringVar(value=(chose if chose != "#" else "") if t.get("type") == "wifi" else (t.get("chose") or ""))
        self.v_cond = tk.StringVar(value=dict(CONDITIONS).get(code, "contient (motif avancé)" if code == "re:" else CONDITIONS[0][1]))
        self.v_val = tk.StringVar(value=val)
        self.v_sujet = tk.StringVar(value=t.get("sujet") or "")
        self.v_port = tk.StringVar(value=t.get("port") or "")
        self.v_mode = tk.StringVar(value=t.get("mode") or "chaque_jour")
        self.v_heure = tk.StringVar(value=t.get("heure") or "08:00")
        self.v_min = tk.StringVar(value=str(t.get("minutes") or 15))
        self.raw_code = code if code == "re:" else ""
        self.body = tk.Frame(self, bg=_C("CARD")); self.body.pack(fill="x", pady=(6, 0))
        self._build_body()

    def kind(self) -> str:
        return self.v_type.get()

    def _changed(self):
        self._build_body()
        self.on_change()

    def _row(self):
        r = tk.Frame(self.body, bg=_C("CARD")); r.pack(fill="x", pady=2)
        return r

    def _lab(self, r, text):
        H.mk_label(r, text, "TEXT", "GUI", bg=_C("CARD")).pack(side="left")

    def _cond_row(self):
        r = self._row()
        self._lab(r, "Seulement si la valeur")
        ttk.Combobox(r, textvariable=self.v_cond, values=[c[1] for c in CONDITIONS], state="readonly", width=22
                     ).pack(side="left", padx=4)
        H.mk_entry(r, self.v_val, 12).pack(side="left")
        H.Tooltip(r, "Exemples : « est plus grande que » 28  ·  « est exactement » appui  ·  "
                     "« n'importe quelle valeur » pour toujours réagir.")

    def _build_body(self):
        for w in self.body.winfo_children():
            w.destroy()
        k = self.kind()
        adv = bool((self.app.cfg.data.get("automates") or {}).get("mode_avance"))
        if k == "fichier":
            H.mk_label(self.body, "Choisis plus bas le dossier et le genre de fichiers.", "DIM", "GSM", bg=_C("CARD")).pack(anchor="w")
        elif k == "wifi":
            r = self._row(); self._lab(r, "Quand ma carte Wi-Fi")
            H.mk_entry(r, self.v_carte, 12).pack(side="left", padx=4)
            self._lab(r, "envoie")
            ttk.Combobox(r, textvariable=self.v_chose, values=["bouton", "mesure", "etat", "message", ""], width=12
                         ).pack(side="left", padx=4)
            H.Tooltip(r, "Le nom de la carte et de la chose, comme dans ton croquis. Laisse « envoie » vide pour tout écouter.")
            self._cond_row()
            if adv:
                r2 = self._row(); self._lab(r2, "Canal exact (avancé, remplace les cases ci-dessus) :")
                H.mk_entry(r2, self.v_sujet, 30).pack(side="left", padx=4)
                H.mk_label(self.body, "Astuce : + = un niveau, # = tout le reste. Motif avancé : écris re:… dans la valeur.",
                           "DIM", "GSM", bg=_C("CARD")).pack(anchor="w")
        elif k == "usb":
            r = self._row(); self._lab(r, "Quand ma carte USB")
            labels, _m = usb_choices()
            vals = ["(celle choisie dans Mes cartes)"] + labels
            if self.v_port.get() and not any(port_from_label(l) == self.v_port.get() for l in labels):
                vals.append(self.v_port.get())
            cur = next((l for l in labels if port_from_label(l) == self.v_port.get()), self.v_port.get() or vals[0])
            self.v_port_lab = tk.StringVar(value=cur)
            ttk.Combobox(r, textvariable=self.v_port_lab, values=vals, state="readonly", width=30).pack(side="left", padx=4)
            r1 = self._row(); self._lab(r1, "envoie")
            ttk.Combobox(r1, textvariable=self.v_chose, values=["bouton", "mesure", "message", ""], width=12
                         ).pack(side="left", padx=4)
            H.Tooltip(r1, "Le croquis USB envoie des lignes « bouton=appui », « mesure=512 ». Vide = toutes les lignes.")
            self._cond_row()
        elif k == "heure":
            r = self._row()
            tk.Radiobutton(r, text="Chaque jour à", variable=self.v_mode, value="chaque_jour", bg=_C("CARD"),
                           fg=_C("TEXT"), selectcolor=_C("ENTRY_BG"), activebackground=_C("CARD"), font=H.fnt("GUI")).pack(side="left")
            H.mk_entry(r, self.v_heure, 7).pack(side="left", padx=4)
            self._lab(r, "(HH:MM)")
            r2 = self._row()
            tk.Radiobutton(r2, text="Toutes les", variable=self.v_mode, value="intervalle", bg=_C("CARD"),
                           fg=_C("TEXT"), selectcolor=_C("ENTRY_BG"), activebackground=_C("CARD"), font=H.fnt("GUI")).pack(side="left")
            H.mk_entry(r2, self.v_min, 6).pack(side="left", padx=4)
            self._lab(r2, "minutes")
            H.mk_label(self.body, "Les jours de la semaine se choisissent dans l'onglet « Quand » (plage horaire).",
                       "DIM", "GSM", bg=_C("CARD")).pack(anchor="w")
        if k in ("wifi", "usb"):
            H.mk_label(self.body, "Mots magiques utilisables dans les actions : {valeur} {carte} {chose} {heure} {date}",
                       "DIM", "GSM", bg=_C("CARD")).pack(anchor="w", pady=(4, 0))

    def get(self) -> Optional[Dict[str, Any]]:
        k = self.kind()
        if k == "fichier":
            return None
        code = next((c for c, l in CONDITIONS if l == self.v_cond.get()), self.raw_code)
        val = self.v_val.get().strip()
        if val.startswith("re:"):
            filtre = val
        elif code == "re:":
            filtre = "re:" + val if val else ""
        else:
            filtre = make_filtre(code, val)
        if k == "wifi":
            sujet = self.v_sujet.get().strip()
            adv = bool((self.app.cfg.data.get("automates") or {}).get("mode_avance"))
            auto = topic_for(self.v_carte.get(), self.v_chose.get())
            if not adv or not sujet:
                sujet = auto
            return {"type": "wifi", "sujet": sujet, "filtre": filtre}
        if k == "usb":
            lab = getattr(self, "v_port_lab", None)
            port = "" if (lab is None or lab.get().startswith("(")) else port_from_label(lab.get())
            return {"type": "usb", "port": port, "chose": clean_part(self.v_chose.get()), "filtre": filtre}
        if k == "heure":
            hh = self.v_heure.get().strip() or "08:00"
            if not re.match(r"^\d{1,2}:\d{2}$", hh):
                raise ValueError("L'heure doit ressembler à 08:00")
            h_, m_ = hh.split(":"); hh = f"{int(h_):02d}:{int(m_):02d}"
            try:
                mins = max(1, int(self.v_min.get() or 15))
            except ValueError:
                raise ValueError("Le nombre de minutes doit être un nombre")
            return {"type": "heure", "mode": self.v_mode.get(), "heure": hh, "minutes": mins}
        return None


# ------------------------------------------------------------------ champs des nouvelles actions
NEW_ACTION_TYPES = ["wifi_envoyer", "usb_envoyer", "journal", "fichier_ligne"]
NEW_ACTION_LABELS = {
    "wifi_envoyer": "📶 Envoyer un message à ma carte Wi-Fi",
    "usb_envoyer": "🔌 Envoyer un message à ma carte USB",
    "journal": "📝 Écrire dans le journal de Facteur",
    "fichier_ligne": "📄 Ajouter une ligne à un fichier (ex. Excel .csv)",
}


def action_fields(ed, t: str, a: Dict[str, Any]) -> bool:
    """Construit les champs des actions « automates » dans un ActionEditor. Retourne True si géré."""
    app = getattr(H, "_APP", None)
    adv = bool(((app.cfg.data.get("automates") or {}) if app else {}).get("mode_avance"))
    if t == "wifi_envoyer":
        last = ""
        try:
            last = (H._APP.cfg.data.get("automates") or {}).get("derniere_carte") or ""
        except Exception:
            pass
        ed._str("carte", a.get("carte") if a.get("carte") is not None else (last or "salon"), "Nom de la carte Wi-Fi")
        ed._combo("chose", a.get("chose") if a.get("chose") is not None else "lumiere", "Quoi (ex. lumiere, moteur, message)",
                  ["lumiere", "moteur", "message"])
        ed._combo("valeur", a.get("valeur") or "ON", "Valeur (ex. ON, OFF, BASCULE, ou {valeur} pour répéter)",
                  ["ON", "OFF", "BASCULE", "{valeur}"])
        if adv or a.get("sujet"):
            ed._str("sujet", a.get("sujet") or "", "Canal exact (avancé ; vide = padawan/<carte>/<quoi>)")
        H.mk_label(ed.body, "Facteur n'écrit jamais sur les canaux protégés (ex. la télécommande buggy).",
                   "DIM", "GSM", bg=_C("CARD")).pack(anchor="w")
        return True
    if t == "usb_envoyer":
        labels, _m = usb_choices()
        vals = ["(celle choisie dans Mes cartes)"] + labels
        cur = next((l for l in labels if port_from_label(l) == (a.get("port") or "")), a.get("port") or vals[0])
        ed._combo("port", cur, "Quelle carte USB", vals, readonly=True)
        ed._combo("chose", a.get("chose") if a.get("chose") is not None else "lumiere", "Quoi (ex. lumiere)",
                  ["lumiere", "moteur", "message"])
        ed._combo("valeur", a.get("valeur") or "ON", "Valeur (ex. ON, OFF, BASCULE)", ["ON", "OFF", "BASCULE", "{valeur}"])
        return True
    if t == "journal":
        ed._str("texte", a.get("texte") or "{carte} : {chose} = {valeur}", "Texte à écrire")
        return True
    if t == "fichier_ligne":
        ed._file("fichier", a.get("fichier") or os.path.join(automates_dir(), "mesures.csv"), "Fichier (.csv, .txt ou .log)")
        ed._str("ligne", a.get("ligne") or "{date};{heure};{valeur}", "Ligne à ajouter (le ; sépare les colonnes dans Excel)")
        return True
    return False


def action_port_value(lab: str) -> str:
    return "" if (not lab or lab.startswith("(")) else port_from_label(lab)


# ------------------------------------------------------------------ assistant « Brancher ma carte »
def wizard(app) -> None:
    hub: AutomatesHub = app.engine.auto
    a = hub.acfg()
    d = H.Modal(app, "Brancher ma carte — je te guide", 820, 640)
    body = tk.Frame(d, bg=_C("BG"), padx=18, pady=10); body.pack(fill="both", expand=True)
    bar = tk.Frame(d, bg=_C("PANEL"), padx=10, pady=8); bar.pack(fill="x", side="bottom")
    v_kind = tk.StringVar(value="usb")
    v_carte = tk.StringVar(value=a.get("derniere_carte") or "salon")
    v_host = tk.StringVar(value=a["wifi"].get("hote") or HOTE_DEFAUT)
    v_usb = tk.StringVar(value="")
    v_use = tk.StringVar(value="journal")
    st = {"step": 0, "ports0": set(), "job": None, "tested": ""}

    def clear():
        if st["job"]:
            try:
                d.after_cancel(st["job"])
            except Exception:
                pass
            st["job"] = None
        for w in body.winfo_children():
            w.destroy()

    def title(n, txt, sub=""):
        total = 5
        H.mk_label(body, f"Étape {n}/{total}", "DIM", "GSM").pack(anchor="w")
        H.mk_label(body, txt, "HI", "GTitle").pack(anchor="w")
        if sub:
            H.mk_label(body, sub, "TEXT", "GUI", wraplength=760, justify="left").pack(anchor="w", pady=(2, 8))

    def diagram(kind, h=150):
        cv = tk.Canvas(body, width=700, height=h, highlightthickness=0, bg=_C("CARD"))
        cv.pack(pady=6)
        draw_diagram(cv, kind)
        return cv

    def big_choice(val, emoji, text, sub):
        fr = tk.Frame(body, bg=_C("CARD"), padx=12, pady=10, highlightthickness=2,
                      highlightbackground=_C("HI") if v_kind.get() == val else _C("LINE"), cursor="hand2")
        fr.pack(fill="x", pady=5)
        l1 = tk.Label(fr, text=f"{emoji}  {text}", bg=_C("CARD"), fg=_C("HI"), font=H.fnt("GTitle"), cursor="hand2")
        l1.pack(anchor="w")
        l2 = tk.Label(fr, text=sub, bg=_C("CARD"), fg=_C("TEXT"), font=H.fnt("GUI"), justify="left", wraplength=720)
        l2.pack(anchor="w")
        for w in (fr, l1, l2):
            w.bind("<Button-1>", lambda _e: (v_kind.set(val), show()))

    def result_box(level, lines):
        col = {"ok": "OK", "presque": "WARN", "non": "ERR"}.get(level, "FG")
        head = {"ok": "🎉 Ça marche !", "presque": "😊 Presque !", "non": "🙂 Pas encore"}.get(level, "")
        box = tk.Frame(body, bg=_C("CARD"), padx=12, pady=8, highlightthickness=2, highlightbackground=_C(col))
        box.pack(fill="x", pady=8)
        tk.Label(box, text=head, bg=_C("CARD"), fg=_C(col), font=H.fnt("GTitle")).pack(anchor="w")
        for ln in lines:
            H.mk_label(box, ln, "TEXT", "GUI", bg=_C("CARD"), wraplength=740, justify="left").pack(anchor="w")

    def code_view(txt, highlight_words):
        tx = tk.Text(body, height=9, bg=_C("ENTRY_BG"), fg=_C("ENTRY_FG"), font=H.fnt("GMono"), relief="flat")
        tx.pack(fill="x", pady=4)
        tx.insert("1.0", txt)
        tx.tag_configure("fill", background="#FFF59D", foreground="#000000")
        for i, ln in enumerate(txt.splitlines(), start=1):
            if any(wd in ln for wd in highlight_words):
                tx.tag_add("fill", f"{i}.0", f"{i}.end")
        tx.configure(state="disabled")

    # ----------------------------------------------------------- étapes
    def show():
        clear()
        s, k = st["step"], v_kind.get()
        if s == 0:
            title(1, "Quel genre de carte as-tu ?", "Pas sûr ? Regarde ce qui est écrit sur la carte. "
                  "« ESP » = Wi-Fi. « Arduino Uno / Nano » = USB.")
            big_choice("usb", "🔌", "Ma carte se branche en USB", "Arduino Uno, Nano, Mega… Le plus simple pour commencer : "
                       "elle reste branchée au PC avec son câble.")
            big_choice("wifi", "📶", "Ma carte a le Wi-Fi", "ESP8266 (NodeMCU, Wemos D1) ou ESP32. Elle peut être "
                       "n'importe où dans la maison, branchée sur un chargeur de téléphone.")
            diagram(k, 120)
            if not deps_status()[k]:
                box = tk.Frame(body, bg=_C("BG")); box.pack(fill="x")
                H.mk_label(box, "🧩 Il manque un petit morceau gratuit pour ce genre de carte.", "WARN").pack(side="left")
                H.mk_button(box, "⬇ Installer d'un clic", lambda: install_ui(d, [k], show), "accent").pack(side="left", padx=6)
        elif k == "usb":
            show_usb(s)
        else:
            show_wifi(s)
        nav()

    def show_usb(s):
        if s == 1:
            title(2, "Prépare ta carte (une seule fois)", "On met un petit programme (un « croquis ») dans ta carte. "
                  "Il est déjà écrit : il n'y a RIEN à remplir.")
            steps = ["1️⃣  Installe l'Arduino IDE (gratuit) : arduino.cc/en/software",
                     "2️⃣  Clique « Ouvrir le croquis » ci-dessous : il s'ouvre dans l'Arduino IDE.",
                     "3️⃣  Branche ta carte, choisis-la en haut de l'Arduino IDE.",
                     "4️⃣  Clique la flèche ➜ (Téléverser). Attends « Téléversement terminé »."]
            for x in steps:
                H.mk_label(body, x, "TEXT", "GUI").pack(anchor="w", pady=2)
            r = tk.Frame(body, bg=_C("BG")); r.pack(anchor="w", pady=8)
            big_button(r, "📝 Ouvrir le croquis", lambda: _open_usb()).pack(side="left")
            H.mk_link(r, "Télécharger l'Arduino IDE", "https://www.arduino.cc/en/software", _C("BG")).pack(side="left", padx=12)
            H.mk_label(body, "Facultatif : un bouton et une petite lumière (sinon la lumière intégrée de la carte suffit) :",
                       "DIM", "GSM").pack(anchor="w", pady=(6, 0))
            diagram("bouton", 130)
        elif s == 2:
            title(3, "Branche ta carte", "Branche le câble USB. Je la cherche tout seul…")
            diagram("usb", 120)
            lab = tk.Label(body, text="🔎 Je cherche…", bg=_C("BG"), fg=_C("WARN"), font=H.fnt("GTitle"))
            lab.pack(anchor="w", pady=6)
            cb = ttk.Combobox(body, textvariable=v_usb, state="readonly", width=44); cb.pack(anchor="w")
            H.mk_label(body, "Tu en vois plusieurs ? Débranche ta carte, attends, rebranche-la : je mets la nouvelle en premier.",
                       "DIM", "GSM").pack(anchor="w", pady=4)

            def poll():
                if not deps_status()["usb"]:
                    lab.configure(text="🧩 Il faut d'abord installer le morceau « carte USB » (étape 1).", fg=_C("ERR"))
                    return
                cards = list_usb_cards()
                ports = {c["port"] for c in cards}
                new = [c for c in cards if c["port"] not in st["ports0"]]
                if not st["ports0"] and not cards:
                    st["ports0"] = set()
                ordered = new + [c for c in cards if c not in new]
                labels = [usb_label(c) for c in ordered]
                cb.configure(values=labels)
                # choix automatique : une carte qu'on vient de brancher, sinon une qui ressemble à un Arduino/ESP (⭐)
                good = [usb_label(c) for c in new] or [usb_label(c) for c in ordered if c.get("probable")]
                if v_usb.get() and port_from_label(v_usb.get()) not in ports:
                    v_usb.set("")
                if good and (not v_usb.get() or new):
                    v_usb.set(good[0])
                if v_usb.get():
                    lab.configure(text=f"✅ Trouvée : {v_usb.get()}", fg=_C("OK"))
                elif labels:
                    lab.configure(text="🔎 Je cherche ta carte… (je vois d'autres ports, mais pas encore d'Arduino/ESP. "
                                       "Branche-la maintenant, ou choisis-la dans la liste si tu la reconnais.)",
                                  fg=_C("WARN"), wraplength=760, justify="left")
                else:
                    lab.configure(text="🔎 Je cherche… (branche la carte ; essaie un autre câble si rien ne vient)", fg=_C("WARN"))
                st["ports0"] = ports if not new else st["ports0"]
                st["job"] = d.after(2000, poll)
            st["ports0"] = {c["port"] for c in list_usb_cards()} if deps_status()["usb"] else set()
            poll()
        elif s == 3:
            port = port_from_label(v_usb.get())
            title(4, "Testons ta carte !", f"Je vais écouter ta carte ({port or 'aucune choisie'}) pendant 6 secondes.")
            big_button(body, "🔍 Tester ma carte", lambda: do_test_usb(port)).pack(anchor="w", pady=8)
            if st["tested"]:
                result_box(*st["tested"])
        elif s == 4:
            choose_use("usb")

    def show_wifi(s):
        if s == 1:
            title(2, "La boîte aux lettres", "Ta carte Wi-Fi ne parle pas directement au PC : elle dépose ses messages "
                  "dans une « boîte aux lettres » (le Raspberry Pi de la maison). Je l'ai déjà trouvée pour toi.")
            diagram("wifi", 150)
            r = tk.Frame(body, bg=_C("BG")); r.pack(anchor="w", pady=6)
            H.mk_label(r, "Adresse de la boîte aux lettres :").pack(side="left")
            H.mk_entry(r, v_host, 18).pack(side="left", padx=6)
            res = tk.Label(body, text="", bg=_C("BG"), fg=_C("TEXT"), font=H.fnt("GUIB"), wraplength=760, justify="left")
            def check():
                res.configure(text="⏳ Je vérifie…", fg=_C("WARN"))
                run_bg(d, lambda: probe_broker(v_host.get().strip(), int(a["wifi"].get("port") or PORT_DEFAUT)),
                       lambda r_: res.configure(text=("✅ " if r_[0] else "❌ ") + r_[1],
                                                fg=_C("OK" if r_[0] else "ERR")) if isinstance(r_, tuple) else None)
            big_button(r, "Vérifier", check, "").pack(side="left")
            res.pack(anchor="w", pady=6)
            H.mk_label(body, "Tu ne connais pas l'adresse ? Garde celle proposée : elle vient du croquis de Marc. "
                       "Les autres réglages sont dans « Mes cartes » > réglages techniques.", "DIM", "GSM",
                       wraplength=760, justify="left").pack(anchor="w")
        elif s == 2:
            title(3, "Ton croquis, prêt à l'emploi", "Donne un petit nom à ta carte, puis clique « Créer mon croquis ». "
                  "Il te restera seulement 2 lignes à remplir : le nom de ton Wi-Fi et son mot de passe.")
            r = tk.Frame(body, bg=_C("BG")); r.pack(anchor="w", pady=4)
            H.mk_label(r, "Nom de ma carte :").pack(side="left")
            H.mk_entry(r, v_carte, 14).pack(side="left", padx=6)
            H.mk_label(r, "(ex. salon, garage, serre — sans espace)", "DIM", "GSM").pack(side="left")
            big_button(body, "📝 Créer mon croquis", lambda: _make_wifi()).pack(anchor="w", pady=6)
            code_view('// 👉 1) Le nom de ton Wi-Fi (entre les guillemets) :\n'
                      'const char* WIFI_NOM = "Le nom de mon Wi-Fi";\n'
                      '// 👉 2) Le mot de passe de ton Wi-Fi :\n'
                      'const char* WIFI_MOT_DE_PASSE = "mon mot de passe";\n\n'
                      '// (déjà rempli par Facteur, ne touche à rien)\n'
                      f'const char* NOM_CARTE = "{clean_part(v_carte.get()) or "salon"}";\n'
                      f'const char* BOITE_AUX_LETTRES = "{v_host.get().strip()}";', ["WIFI_NOM", "WIFI_MOT_DE_PASSE"])
            H.mk_label(body, "Ensuite : ouvre-le avec l'Arduino IDE, choisis ta carte (ESP8266 ou ESP32), clique ➜ Téléverser. "
                       "La première fois, l'Arduino IDE demandera d'installer « PubSubClient » : le LISEZMOI explique tout.",
                       "DIM", "GSM", wraplength=760, justify="left").pack(anchor="w")
        elif s == 3:
            carte = clean_part(v_carte.get()) or "salon"
            title(4, "Testons ta carte !", f"Branche ta carte « {carte} » (câble USB ou chargeur). Attends 20 secondes "
                  "qu'elle se connecte au Wi-Fi, puis clique sur le gros bouton.")
            big_button(body, "🔍 Tester ma carte", lambda: do_test_wifi(carte)).pack(anchor="w", pady=8)
            if st["tested"]:
                result_box(*st["tested"])
        elif s == 4:
            choose_use("wifi")

    def choose_use(k):
        title(5, "Que veux-tu que Facteur fasse ?", "Choisis un exemple. Tu pourras le changer plus tard dans l'onglet Règles.")
        opts = [("journal", "📝 Écrire tout ce que dit ma carte dans le journal (parfait pour commencer)"),
                ("notif", "🔔 Quand j'appuie sur le bouton → une notification sur le PC"),
                ("lumiere", "💡 Quand j'appuie sur le bouton → la lumière de la carte s'allume / s'éteint"),
                ("csv", "📈 Noter chaque mesure dans un fichier (s'ouvre avec Excel)")]
        for val, lab in opts:
            tk.Radiobutton(body, text=lab, variable=v_use, value=val, bg=_C("BG"), fg=_C("TEXT"), selectcolor=_C("ENTRY_BG"),
                           activebackground=_C("BG"), activeforeground=_C("HI"), font=H.fnt("GUI"), anchor="w",
                           wraplength=740, justify="left").pack(anchor="w", pady=4)
        H.mk_label(body, "La règle sera active tout de suite (tu peux la mettre en pause d'un clic).", "DIM", "GSM").pack(anchor="w", pady=6)

    # ----------------------------------------------------------- actions des étapes
    def _open_usb():
        try:
            out = write_sketch_copy("padawan_usb")
            H.open_path(out)
        except Exception as ex:
            messagebox.showwarning(H.APP_NAME, f"Croquis introuvable ({ex}).", parent=d)

    def _make_wifi():
        try:
            out = make_wifi_sketch(automates_dir(), v_carte.get(), v_host.get().strip() or HOTE_DEFAUT,
                                   int(a["wifi"].get("port") or PORT_DEFAUT))
        except Exception as ex:
            messagebox.showwarning(H.APP_NAME, f"Je n'arrive pas à créer le croquis ({ex}).", parent=d)
            return
        H.reveal(out)
        messagebox.showinfo(H.APP_NAME, "📝 C'est prêt !\n\n" + out + "\n\nRemplis les 2 lignes surlignées en jaune "
                            "(nom et mot de passe du Wi-Fi), puis téléverse.", parent=d)

    def do_test_usb(port):
        hub.acfg()["usb"]["port"] = port
        app.cfg.save()
        st["tested"] = ("presque", ["⏳ J'écoute…"]); show()
        run_bg(d, lambda: test_usb_card(port, int((a.get("usb") or {}).get("vitesse") or VITESSE_DEFAUT), hub=hub),
               lambda r_: (st.__setitem__("tested", r_ if isinstance(r_, tuple) else ("non", [friendly_error(r_, "usb")])),
                           show() if st["step"] == 3 else None))

    def do_test_wifi(carte):
        st["tested"] = ("presque", ["⏳ Je teste… (jusqu'à 10 secondes)"]); show()
        run_bg(d, lambda: test_wifi_card(hub, carte, 10.0),
               lambda r_: (st.__setitem__("tested", r_ if isinstance(r_, tuple) else ("non", [friendly_error(r_)])),
                           show() if st["step"] == 3 else None))

    def save_step():
        s, k = st["step"], v_kind.get()
        if k == "wifi" and s == 1:
            a["wifi"]["hote"] = v_host.get().strip() or HOTE_DEFAUT
            app.cfg.save(); hub.wifi.stop(); hub.refresh()
        if k == "wifi" and s == 2:
            a["derniere_carte"] = clean_part(v_carte.get()) or "salon"; app.cfg.save()
        if k == "usb" and s == 2:
            a["usb"]["port"] = port_from_label(v_usb.get()); app.cfg.save(); hub.refresh()

    def finish():
        k, use = v_kind.get(), v_use.get()
        carte = clean_part(v_carte.get()) or "salon"
        port = ""   # vide = la carte choisie dans « Mes cartes »
        csv = os.path.join(automates_dir(), "mesures.csv")
        if k == "wifi":
            trig_all = {"type": "wifi", "sujet": topic_for(carte, ""), "filtre": ""}
            trig_btn = {"type": "wifi", "sujet": topic_for(carte, "bouton"), "filtre": ""}
            trig_mes = {"type": "wifi", "sujet": topic_for(carte, "mesure"), "filtre": ""}
            send = {"type": "wifi_envoyer", "carte": carte, "chose": "lumiere", "valeur": "BASCULE"}
            nom_c = f"carte Wi-Fi « {carte} »"
        else:
            trig_all = {"type": "usb", "port": port, "chose": "", "filtre": ""}
            trig_btn = {"type": "usb", "port": port, "chose": "bouton", "filtre": ""}
            trig_mes = {"type": "usb", "port": port, "chose": "mesure", "filtre": ""}
            send = {"type": "usb_envoyer", "port": port, "chose": "lumiere", "valeur": "BASCULE"}
            nom_c = "carte USB"
        if use == "journal":
            r = H._rule(f"📝 Ce que dit ma {nom_c} → journal", True, declencheur=trig_all,
                        actions=[{"type": "journal", "texte": "{carte} dit : {chose} = {valeur}"}])
        elif use == "notif":
            r = H._rule(f"🔔 Bouton de ma {nom_c} → notification", True, declencheur=trig_btn, intervalle=1,
                        actions=[{"type": "notifier", "message": "🔘 Bouton appuyé ({carte})"}])
        elif use == "lumiere":
            r = H._rule(f"💡 Bouton de ma {nom_c} → lumière", True, declencheur=trig_btn, intervalle=1, actions=[send])
        else:
            r = H._rule(f"📈 Mesures de ma {nom_c} → fichier", True, declencheur=trig_mes, intervalle=10,
                        actions=[{"type": "fichier_ligne", "fichier": csv, "ligne": "{date};{heure};{valeur}"}])
        r["note"] = "Créée par l'assistant « Brancher ma carte »."
        app.cfg.rules().append(r)
        app.cfg.save(); hub.refresh(); app.refresh_rules()
        _log("OK", f"assistant cartes : règle créée « {r['nom']} »")
        d.ok(r)
        messagebox.showinfo(H.APP_NAME, f"🎉 C'est parti !\n\n« {r['nom']} »\n\nTu vois ce que ta carte raconte dans "
                            "l'onglet « Mes cartes ».", parent=app)

    def nav():
        for w in bar.winfo_children():
            w.destroy()
        H.mk_button(bar, "Annuler", d.cancel, "ghost").pack(side="left")
        if st["step"] < 4:
            big_button(bar, "Suivant →", lambda: go(1)).pack(side="right", padx=4)
        else:
            big_button(bar, "✔ Créer et activer", finish).pack(side="right", padx=4)
        if st["step"] > 0:
            H.mk_button(bar, "← Retour", lambda: go(-1)).pack(side="right", padx=4)

    def go(n):
        if n > 0:
            save_step()
            if st["step"] == 0 and not deps_status()[v_kind.get()] and not getattr(app, "readonly_test", False):
                if not messagebox.askyesno(H.APP_NAME, "Le petit morceau nécessaire n'est pas encore installé.\n"
                                           "Continuer quand même ? (tu pourras l'installer plus tard)", parent=d):
                    return
        if st["step"] == 3 and n > 0:
            pass
        if (st["step"] == 0) or n < 0:
            st["tested"] = "" if st["step"] <= 3 else st["tested"]
        st["step"] = max(0, min(4, st["step"] + n)); show()

    app._auto_wiz = {"dialog": d, "go": go, "kind": v_kind, "finish": finish, "vars": (v_carte, v_host, v_usb, v_use)}
    show()
    if not getattr(app, "readonly_test", False):
        app.wait_window(d)


# ================================================================ auto-test (sans interface)
def selftest(host: str = "", port: int = PORT_DEFAUT, serial_url: str = "") -> int:
    """Tests rapides : conditions, canaux, sécurité, et (si donnés) vrai broker / vrai port série."""
    errs: List[str] = []

    def check(cond, msg):
        print(("  OK  " if cond else "  ÉCHEC ") + msg)
        if not cond:
            errs.append(msg)
    print("== conditions")
    check(filtre_ok("", "x")[0], "sans condition = toujours")
    check(filtre_ok(">28", "29.5")[0] and not filtre_ok(">28", "27")[0], "plus grand que")
    check(filtre_ok("<10", "temp 3,5 C")[0], "plus petit (virgule, texte autour)")
    check(filtre_ok("=appui", "APPUI")[0] and not filtre_ok("=appui", "appui long")[0], "est exactement")
    check(filtre_ok("~long", "appui long")[0], "contient")
    check(filtre_ok("re:^a.+i$", "appui")[0], "motif avancé")
    check(not filtre_ok(">5", "abc")[0], "pas un nombre = non")
    print("== canaux")
    check(topic_matches("padawan/salon/#", "padawan/salon/bouton"), "# attrape tout")
    check(topic_matches("padawan/+/bouton", "padawan/garage/bouton"), "+ attrape un niveau")
    check(not topic_matches("padawan/salon/bouton", "padawan/salon/mesure"), "canal différent")
    check(topic_for("Salle à manger", "Lumière") == "padawan/salle_a_manger/lumiere", "noms nettoyés")
    check(protected("buggy/commande", ["buggy/#"]), "buggy protégé")
    check(not protected("padawan/test", ["buggy/#"]), "padawan/test libre")
    if host:
        print(f"== vrai broker {host}:{port}")
        got: List[Tuple[str, str]] = []
        rx = WifiLink(lambda t, p: got.append((t, p)))
        rx.set_subscriptions({"padawan/#"})
        check(rx.start(host, port), "connexion lancée")
        t0 = time.time()
        while rx.state != "ok" and time.time() - t0 < 6:
            time.sleep(0.1)
        check(rx.state == "ok", f"connecté ({rx.detail})")
        ok, _m = rx.publish(SUJET_TEST, "selftest")
        check(ok, "publication padawan/test")
        t0 = time.time()
        while not got and time.time() - t0 < 5:
            time.sleep(0.1)
        check(any(t == SUJET_TEST and p == "selftest" for t, p in got), "message reçu en retour")
        rx.stop()
    if serial_url:
        print(f"== port série {serial_url}")
        lines: List[Tuple[str, str]] = []
        hubu = UsbHub(lambda p, l: lines.append((p, l)))
        p = hubu.ensure(serial_url, 9600)
        time.sleep(0.5)
        check(p is not None and p.state == "ok", "port ouvert")
        hubu.stop_all()
    print("SELFTEST " + ("OK" if not errs else f"ÉCHECS : {len(errs)}"))
    return 0 if not errs else 1


if __name__ == "__main__":
    # v2.0 : lancé directement (vieux raccourci), ce module ouvre L'Apprenti 2.0 sur l'onglet Automates.
    import subprocess as _sp
    _here = os.path.dirname(os.path.abspath(__file__))
    _pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.isfile(_pyw):
        _pyw = sys.executable
    _sp.Popen([_pyw, os.path.join(_here, "facteur_apprenti.py"), "--onglet", "automates"], cwd=_here,
              creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0) if sys.platform.startswith("win") else 0)
