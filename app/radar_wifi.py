#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Radar Wi-Fi Padawan — v2.0

Scanner Wi-Fi et compagnon réseau complet, simple et rassurant, à la sauce Padawan.
- Affiche TOUS les réseaux Wi-Fi visibles (zéro réseau caché !) avec force du signal
  (barre, % et dBm estimé), bande (2,4 / 5 / 6 GHz), canal, sécurité et BSSID.
- Relie automatiquement les réseaux masqués au même boîtier/routeur (familles MAC +
  base de fabricants OUI hors ligne) et surligne les « cousins » sur le tableau et le radar.
- Connexion / Déconnexion sûre via Windows (netsh wlan connect / panneau natif Windows) :
  aucun mot de passe n'est jamais lu, affiché ni enregistré (zéro « key=clear »).
- Bandeau « Ma connexion actuelle » avec pulsation animée + test Ping routeur / Internet.
- Radar animé anti-chevauchement, graphique des canaux 2,4 / 5 GHz (avec conseil
  NodeMCU / ESP), courbe de signal en direct et découverte douce des appareils LAN.
- Infobulles riches au survol partout + Mode Démo clairement étiqueté EXEMPLE.

Aucune dépendance externe : bibliothèque standard de Python + tkinter uniquement.

Utilisation :
    python radar_wifi.py
    python radar_wifi.py --demo
    python radar_wifi.py --capture img.png [--vue radar|canaux|signal|lan|aide] [--delai 3.0] [--select SSID]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import math
import os
import platform
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import webbrowser
import zlib

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    tk = None  # type: ignore[assignment]
    filedialog = messagebox = ttk = None  # type: ignore[assignment]

APP = "Radar Wi-Fi Padawan"
VERSION = "v2.0"

# ---------------------------------------------------------------------------
# Palette Padawan (bleu nuit, cyan, ambre)
# ---------------------------------------------------------------------------
C = {
    "BG": "#0b1220",
    "DEEP": "#0a101d",
    "PANEL": "#16213a",
    "CARD": "#1c2a48",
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
    "AMBER_BG": "#3d2a08",
    "AMBER_LINE": "#6e5516",
    "COUSIN_BG": "#193b47",
    "CONN_BG": "#133a2c",
    "BANDE24": "#3ad1c2",
    "BANDE5": "#ffcc55",
    "BANDE6": "#c9a0ff",
}

POLICE = "Segoe UI"


def activer_dpi() -> None:
    """Rend la fenêtre nette sur un écran Windows à 150 % (sinon le texte est flou)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            return
        except Exception:
            pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return
        except Exception:
            pass
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# ===========================================================================
# 1. Base OUI hors ligne & regroupement des bornes d'un même boîtier
# ===========================================================================

FABRICANTS_OUI: dict[str, str] = {
    # Vidéotron / Helix / Fizz / Technicolor / Sagemcom / Arris / CommScope
    "10:36:aa": "Vidéotron / Helix",
    "38:ad:2b": "Vidéotron / Fizz",
    "f8:79:0a": "Helix / CommScope",
    "c4:ea:1d": "Technicolor",
    "a8:97:cd": "Technicolor",
    "58:23:8c": "Technicolor",
    "00:1d:d0": "Sagemcom",
    "e8:ad:a6": "Sagemcom",
    "b0:ea:bc": "Sagemcom",
    "00:15:96": "Arris / CommScope",
    "20:3d:66": "Arris / CommScope",
    # ASUS
    "c8:7f:54": "ASUS",
    "04:92:26": "ASUS",
    "1c:87:2c": "ASUS",
    "2c:fd:a1": "ASUS",
    "38:d5:47": "ASUS",
    "50:46:5d": "ASUS",
    "70:8b:cd": "ASUS",
    "ac:9e:17": "ASUS",
    "f0:2f:74": "ASUS",
    "08:60:6e": "ASUS",
    # Raspberry Pi
    "b8:27:eb": "Raspberry Pi",
    "dc:a6:32": "Raspberry Pi",
    "e4:5f:01": "Raspberry Pi",
    "d8:3a:dd": "Raspberry Pi",
    "2c:cf:67": "Raspberry Pi",
    # Espressif (NodeMCU / ESP8266 / ESP32)
    "24:0a:c4": "Espressif (ESP / NodeMCU)",
    "30:ae:a4": "Espressif (ESP / NodeMCU)",
    "5c:cf:7f": "Espressif (ESP / NodeMCU)",
    "60:01:94": "Espressif (ESP / NodeMCU)",
    "84:f3:eb": "Espressif (ESP / NodeMCU)",
    "a4:cf:12": "Espressif (ESP / NodeMCU)",
    "bc:dd:c2": "Espressif (ESP / NodeMCU)",
    "c8:2b:96": "Espressif (ESP / NodeMCU)",
    "cc:50:e3": "Espressif (ESP / NodeMCU)",
    "dc:4f:22": "Espressif (ESP / NodeMCU)",
    "ec:fa:bc": "Espressif (ESP / NodeMCU)",
    "f4:cf:a2": "Espressif (ESP / NodeMCU)",
    "7c:9e:bd": "Espressif (ESP / NodeMCU)",
    "94:b9:7e": "Espressif (ESP / NodeMCU)",
    "08:3a:f2": "Espressif (ESP / NodeMCU)",
    "40:f5:20": "Espressif (ESP / NodeMCU)",
    "c4:4f:33": "Espressif (ESP / NodeMCU)",
    # TP-Link
    "50:c7:bf": "TP-Link",
    "b0:be:76": "TP-Link",
    "c0:25:e9": "TP-Link",
    "d8:0d:17": "TP-Link",
    "f4:f2:6d": "TP-Link",
    "14:cc:20": "TP-Link",
    "60:32:b1": "TP-Link",
    "98:da:c4": "TP-Link",
    # Netgear
    "20:4e:7f": "Netgear",
    "a4:2b:8c": "Netgear",
    "c4:04:15": "Netgear",
    "e0:46:9a": "Netgear",
    "28:c6:8e": "Netgear",
    # D-Link
    "5c:d9:98": "D-Link",
    "1c:7e:e5": "D-Link",
    "28:10:7b": "D-Link",
    "c8:be:19": "D-Link",
    # Linksys / Belkin
    "00:14:bf": "Linksys",
    "c0:56:27": "Linksys",
    "68:7f:74": "Linksys",
    "08:86:3b": "Belkin",
    "94:10:3e": "Belkin",
    # Ubiquiti / Cisco
    "04:18:d6": "Ubiquiti",
    "18:e8:29": "Ubiquiti",
    "74:83:c2": "Ubiquiti",
    "f0:9f:c2": "Ubiquiti",
    "dc:9f:db": "Ubiquiti",
    "00:1a:a1": "Cisco",
    "00:26:0b": "Cisco",
    "cc:46:d6": "Cisco",
    # Apple / Google / Amazon / Samsung
    "3c:15:c2": "Apple",
    "a4:83:e7": "Apple",
    "dc:a9:04": "Apple",
    "f0:18:98": "Apple",
    "28:cf:e9": "Apple",
    "18:b4:30": "Google / Nest",
    "54:60:09": "Google / Nest",
    "f4:f5:d8": "Google / Nest",
    "3c:5a:b4": "Google",
    "44:65:0d": "Amazon",
    "68:37:e9": "Amazon",
    "74:c2:46": "Amazon",
    "fc:65:de": "Amazon",
    "00:26:37": "Samsung",
    "34:23:ba": "Samsung",
    "78:47:1d": "Samsung",
    "bc:14:85": "Samsung",
    # Intel / Realtek / Microsoft / Synology
    "44:37:e6": "Intel / PC",
    "00:1b:21": "Intel",
    "3c:97:0e": "Intel",
    "a4:c4:94": "Intel",
    "f8:63:3f": "Intel",
    "00:e0:4c": "Realtek",
    "4c:3b:df": "Microsoft",
    "00:11:32": "Synology",
    "90:09:d0": "Synology",
    # Imprimantes (HP, Canon, Brother, Epson)
    "fc:15:b4": "HP (imprimante)",
    "00:1e:0b": "HP",
    "3c:d9:2b": "HP",
    "b4:b5:2f": "HP",
    "9c:32:ce": "Canon (imprimante)",
    "00:1e:8f": "Canon",
    "18:0c:ac": "Canon",
    "00:1b:a9": "Brother",
    "30:05:5c": "Brother",
    "c8:94:02": "Brother",
    "00:26:ab": "Epson",
    "44:d2:44": "Epson",
    "64:eb:8c": "Epson",
}


def normaliser_mac(mac: str) -> str:
    """Normalise une adresse MAC vers le format 'aa:bb:cc:dd:ee:ff' (ou '')."""
    if not mac:
        return ""
    propre = mac.strip().lower().replace("-", ":")
    m = re.match(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", propre)
    return propre if m else ""


def _octets_mac(mac: str) -> list[int] | None:
    norm = normaliser_mac(mac)
    if not norm:
        return None
    return [int(x, 16) for x in norm.split(":")]


def est_mac_virtuelle(mac: str) -> bool:
    """Indique si le bit « localement administré » (0x02) du 1er octet est actif."""
    octs = _octets_mac(mac)
    return bool(octs and (octs[0] & 0x02))


def fabricant_oui(mac: str) -> str:
    """Identifie le fabricant à partir des 3 premiers octets (OUI), avec gestion MAC virtuelle."""
    octs = _octets_mac(mac)
    if not octs:
        return ""
    oui_exact = f"{octs[0]:02x}:{octs[1]:02x}:{octs[2]:02x}"
    virt = bool(octs[0] & 0x02)
    nom = FABRICANTS_OUI.get(oui_exact, "")
    if not nom and virt:
        oui_base = f"{(octs[0] & ~0x02):02x}:{octs[1]:02x}:{octs[2]:02x}"
        nom = FABRICANTS_OUI.get(oui_base, "")
    if nom:
        return f"{nom} (MAC virtuelle)" if virt else nom
    return "MAC virtuelle / multi-SSID" if virt else ""


def normaliser_mac_famille(bssid: str) -> str:
    """
    Calcule une clé de préfixe de boîtier (5 premiers octets avec bit 0x02 mis à 0
    + nibble haut du 6e octet). Utile pour regrouper des BSSID séquentiels d'un même routeur.
    """
    octs = _octets_mac(bssid)
    if not octs:
        return ""
    b0 = octs[0] & ~0x02
    return f"{b0:02x}:{octs[1]:02x}:{octs[2]:02x}:{octs[3]:02x}:{octs[4]:02x}:{octs[5] & 0xF0:02x}"


def _meme_boitier(bssid_a: str, bssid_b: str) -> bool:
    """
    Détermine si deux BSSID proviennent du même routeur physique :
    - Règle A : mêmes 5 premiers octets (bit 0x02 ignoré) + même demi-octet haut sur le 6e octet
      (ex. 12:36:aa:11:22:31, :32, :36 ou 06:aa:bb:cc:dd:11, :12, :13).
    - Règle B : les 5 derniers octets (1..5) sont strictement identiques et au moins une MAC
      est localement administrée (bit 0x02 actif) — cas fréquent sur Helix / Fizz / Technicolor
      (ex. 38:ad:2b:11:22:30 et 3e:ad:2b:11:22:30, ou f8/e6/f6:79:0a:11:22:30).
    """
    oa = _octets_mac(bssid_a)
    ob = _octets_mac(bssid_b)
    if not oa or not ob:
        return False
    if oa == ob:
        return True
    if ((oa[0] & ~0x02) == (ob[0] & ~0x02)
            and oa[1:5] == ob[1:5]
            and (oa[5] & 0xF0) == (ob[5] & 0xF0)):
        return True
    if oa[1:6] == ob[1:6] and ((oa[0] & 0x02) or (ob[0] & 0x02)):
        return True
    return False


def associer_familles_boitiers(bornes: list[dict]) -> list[dict]:
    """
    Regroupe les bornes issues d'un même boîtier physique (sans JAMAIS en cacher aucune)
    et enrichit chaque entrée avec :
      - fabricant, mac_virtuelle
      - famille_id, famille_taille, famille_nom
      - appareil_lien (texte court pour la colonne « Appareil / Lien »)
    """
    n = len(bornes)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    for i in range(n):
        bi = bornes[i].get("bssid", "")
        if not _octets_mac(bi):
            continue
        for j in range(i + 1, n):
            bj = bornes[j].get("bssid", "")
            if _meme_boitier(bi, bj):
                union(i, j)

    groupes: dict[int, list[int]] = {}
    for i in range(n):
        groupes.setdefault(find(i), []).append(i)

    for _racine, indices in groupes.items():
        nommes = [
            bornes[i] for i in indices
            if bornes[i].get("ssid") and bornes[i].get("ssid") != "(Réseau masqué)"
        ]
        nommes.sort(key=lambda b: b.get("signal", -1), reverse=True)
        nom_principal = nommes[0]["ssid"] if nommes else ""
        macs_tries = sorted(normaliser_mac(bornes[i].get("bssid", "")) or f"idx:{i}" for i in indices)
        fam_id = f"fam:{macs_tries[0]}"
        taille = len(indices)

        fab_famille = ""
        for i in indices:
            f = fabricant_oui(bornes[i].get("bssid", ""))
            if f and not f.startswith("MAC virtuelle"):
                fab_famille = f.replace(" (MAC virtuelle)", "")
                break

        for i in indices:
            b = bornes[i]
            mac = b.get("bssid", "")
            fab = fabricant_oui(mac)
            virt = est_mac_virtuelle(mac)
            if (not fab or fab.startswith("MAC virtuelle")) and fab_famille:
                fab = f"{fab_famille} (MAC virtuelle)" if virt else fab_famille
            b["fabricant"] = fab
            b["mac_virtuelle"] = virt
            b["famille_id"] = fam_id
            b["famille_taille"] = taille
            b["famille_nom"] = nom_principal

            est_masque = b.get("ssid") == "(Réseau masqué)"
            autres = taille - 1
            fab_court = fab.replace(" (MAC virtuelle)", "")
            if est_masque and nom_principal:
                b["appareil_lien"] = f"🔗 Boîtier {nom_principal}"
            elif not est_masque and autres > 0:
                b["appareil_lien"] = f"🔗 +{autres} borne{'s' if autres > 1 else ''} liée{'s' if autres > 1 else ''}"
            elif est_masque and autres > 0:
                b["appareil_lien"] = f"🔗 Même boîtier ({taille} masqués)"
            elif fab_court and fab_court != "MAC virtuelle / multi-SSID":
                b["appareil_lien"] = fab_court
            elif virt:
                b["appareil_lien"] = "MAC virtuelle"
            else:
                b["appareil_lien"] = "—"

    return bornes


# ===========================================================================
# 2. Lecture et analyse des résultats Wi-Fi (netsh / nmcli)
# ===========================================================================

def _subprocess_kwargs() -> dict:
    """Masque la fenêtre console noire sous Windows."""
    kw: dict = {"capture_output": True, "check": False}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kw


def decoder_sortie_windows(donnees: bytes) -> str:
    """Décode la sortie brute de Windows (souvent cp850 en français)."""
    for enc in ("utf-8", "cp850", "cp1252", "latin-1"):
        try:
            return donnees.decode(enc)
        except UnicodeDecodeError:
            continue
    return donnees.decode("utf-8", errors="replace")


def bande_depuis_canal(canal, frequence_mhz=None) -> str:
    """Déduit la bande radio (2,4 GHz / 5 GHz / 6 GHz) à partir de la fréquence ou du canal."""
    if frequence_mhz is not None:
        try:
            f = int(frequence_mhz)
            if 2400 <= f <= 2500:
                return "2,4 GHz"
            if 4900 <= f <= 5925:
                return "5 GHz"
            if f >= 5926:
                return "6 GHz"
        except (TypeError, ValueError):
            pass
    try:
        c = int(canal)
    except (TypeError, ValueError):
        return "?"
    if 1 <= c <= 14:
        return "2,4 GHz"
    if 32 <= c <= 177:
        return "5 GHz"
    return "?"


def normaliser_bande(texte: str) -> str:
    t = texte.strip().lower().replace(",", ".")
    if "2.4" in t:
        return "2,4 GHz"
    if "5" in t:
        return "5 GHz"
    if "6" in t:
        return "6 GHz"
    return "?"


def simplifier_securite(auth: str, chiffrement: str = "") -> str:
    """
    Rend le type de sécurité lisible en français.
    Normalise notamment « Ouvrir » / « Open » (Windows FR/EN) en « Ouvert ⚠ ».
    """
    a = re.sub(r"\s+", " ", (auth or "").replace("\xa0", " ")).strip()
    a_low = a.lower()
    if not a or a_low in ("ouvrir", "open", "ouvert", "none", "aucun", "--"):
        return "Ouvert ⚠"
    if "wpa3" in a_low and "wpa2" in a_low:
        return "WPA2 / WPA3"
    if "wpa3" in a_low:
        return "WPA3"
    if "wpa2" in a_low:
        return "WPA2 (Entreprise)" if ("entreprise" in a_low or "enterprise" in a_low) else "WPA2"
    if "wpa" in a_low:
        return "WPA (ancien)"
    if "wep" in a_low:
        return "WEP (obsolète ⚠)"
    if chiffrement and chiffrement.strip().lower() not in ("aucun", "none", "ccmp"):
        return f"{a} ({chiffrement.strip()})"
    return a


def dbm_estime(pourcent) -> str:
    """Approximation courante Windows (% -> dBm : 100 % ≈ -50 dBm, 0 % ≈ -100 dBm)."""
    try:
        p = int(pourcent)
    except (TypeError, ValueError):
        return "?"
    if p < 0:
        return "?"
    dbm = int(round((p / 2.0) - 100.0))
    return f"{dbm} dBm"


def _nouvelle_entree(ssid: str) -> dict:
    return {
        "ssid": ssid if ssid else "(Réseau masqué)",
        "signal": -1,
        "dbm": "?",
        "canal": None,
        "bande": "?",
        "securite": "Inconnue",
        "bssid": "",
        "radio": "",
        "nb_bornes": 1,
        "fabricant": "",
        "mac_virtuelle": False,
        "famille_id": "",
        "famille_taille": 1,
        "famille_nom": "",
        "appareil_lien": "—",
    }


def parser_netsh(texte: str) -> list[dict]:
    """
    Analyse la sortie de « netsh wlan show networks mode=bssid ».
    Compatible Windows français et anglais. Conserve TOUTES les bornes (BSSID).
    """
    bornes: list[dict] = []
    ssid_courant: str | None = None
    auth_courante = ""
    chiff_courant = ""
    borne: dict | None = None
    nb_bornes_ssid = 0

    def _finir_borne() -> None:
        nonlocal borne
        if borne is None:
            return
        if borne["bande"] == "?" and borne["canal"] is not None:
            borne["bande"] = bande_depuis_canal(borne["canal"])
        borne["dbm"] = dbm_estime(borne["signal"])
        bornes.append(borne)
        borne = None

    def _finir_reseau() -> None:
        nonlocal ssid_courant, auth_courante, chiff_courant, nb_bornes_ssid
        _finir_borne()
        if ssid_courant is not None and nb_bornes_ssid == 0:
            ent = _nouvelle_entree(ssid_courant)
            ent["securite"] = simplifier_securite(auth_courante, chiff_courant)
            bornes.append(ent)
        ssid_courant = None
        auth_courante = ""
        chiff_courant = ""
        nb_bornes_ssid = 0

    for ligne in texte.splitlines():
        ls = ligne.replace("\xa0", " ").strip()
        if not ls:
            continue

        m = re.match(r"^SSID\s+\d+\s*:\s*(.*)$", ls, re.IGNORECASE)
        if m:
            _finir_reseau()
            ssid_courant = m.group(1).strip()
            continue

        m = re.match(r"^BSSID\s+\d+\s*:\s*(.+)$", ls, re.IGNORECASE)
        if m and ssid_courant is not None:
            _finir_borne()
            nb_bornes_ssid += 1
            borne = _nouvelle_entree(ssid_courant)
            borne["bssid"] = normaliser_mac(m.group(1).strip()) or m.group(1).strip().lower()
            borne["securite"] = simplifier_securite(auth_courante, chiff_courant)
            continue

        m = re.match(r"^(?:Authentification|Authentication)\s*:\s*(.+)$", ls, re.IGNORECASE)
        if m:
            auth_courante = m.group(1).strip()
            continue

        m = re.match(r"^(?:Chiffrement|Encryption)\s*:\s*(.+)$", ls, re.IGNORECASE)
        if m:
            chiff_courant = m.group(1).strip()
            continue

        if borne is None:
            continue

        m = re.match(r"^Signal\s*:\s*(\d+)\s*%", ls, re.IGNORECASE)
        if m:
            borne["signal"] = max(0, min(100, int(m.group(1))))
            continue

        m = re.match(r"^(?:Canal|Channel)\s*:\s*(\d+)", ls, re.IGNORECASE)
        if m:
            borne["canal"] = int(m.group(1))
            continue

        m = re.match(r"^(?:Bande|Band)\s*:\s*(.+)$", ls, re.IGNORECASE)
        if m:
            borne["bande"] = normaliser_bande(m.group(1))
            continue

        m = re.match(r"^(?:Type de radio|Radio type)\s*:\s*(.+)$", ls, re.IGNORECASE)
        if m:
            borne["radio"] = m.group(1).strip()
            continue

    _finir_reseau()
    bornes.sort(key=lambda b: (b["signal"], b["ssid"].lower()), reverse=True)
    return associer_familles_boitiers(bornes)


def _decouper_nmcli(ligne: str) -> list[str]:
    champs, buf, echappe = [], [], False
    for ch in ligne:
        if echappe:
            buf.append(ch)
            echappe = False
        elif ch == "\\":
            echappe = True
        elif ch == ":":
            champs.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    champs.append("".join(buf))
    return champs


def parser_nmcli(texte: str) -> list[dict]:
    """Analyse « nmcli -t -f SSID,SIGNAL,CHAN,FREQ,SECURITY,BSSID dev wifi list »."""
    bornes: list[dict] = []
    for ligne in texte.splitlines():
        if not ligne.strip():
            continue
        p = _decouper_nmcli(ligne)
        if len(p) < 4:
            continue
        ssid = p[0].strip()
        ent = _nouvelle_entree(ssid)
        try:
            ent["signal"] = max(0, min(100, int(p[1].strip())))
        except ValueError:
            ent["signal"] = -1
        ent["dbm"] = dbm_estime(ent["signal"])
        try:
            ent["canal"] = int(p[2].strip())
        except ValueError:
            ent["canal"] = None
        if len(p) >= 6:
            m_freq = re.search(r"(\d+)", p[3])
            ent["bande"] = bande_depuis_canal(ent["canal"], int(m_freq.group(1)) if m_freq else None)
            ent["securite"] = simplifier_securite(p[4].strip())
            ent["bssid"] = normaliser_mac(p[5].strip())
        else:
            ent["bande"] = bande_depuis_canal(ent["canal"])
            ent["securite"] = simplifier_securite(p[3].strip())
        bornes.append(ent)
    bornes.sort(key=lambda b: (b["signal"], b["ssid"].lower()), reverse=True)
    return associer_familles_boitiers(bornes)


class ErreurScan(Exception):
    def __init__(self, message: str, genre: str = "autre"):
        super().__init__(message)
        self.genre = genre


def _classer_erreur_netsh(texte: str) -> ErreurScan:
    bas = texte.lower()
    if "wlansvc" in bas or "service de configuration automatique" in bas or "wireless autoconfig" in bas:
        return ErreurScan(
            "Le service Wi-Fi de Windows est arrêté (normal si ce PC est branché par câble Ethernet).",
            genre="sans_wifi",
        )
    if "aucune interface" in bas or "no wireless interface" in bas or "hors tension" in bas or "powered down" in bas:
        return ErreurScan(
            "Aucune carte Wi-Fi active n'a été détectée sur cet ordinateur.",
            genre="sans_wifi",
        )
    return ErreurScan(texte.strip() or "Impossible d'interroger le Wi-Fi Windows.", genre="autre")


def scanner_windows() -> list[dict]:
    try:
        proc = subprocess.run(
            ["netsh", "wlan", "show", "networks", "mode=bssid"],
            timeout=15,
            **_subprocess_kwargs(),
        )
    except subprocess.TimeoutExpired as exc:
        raise ErreurScan("La recherche Wi-Fi a pris trop de temps (15 s).", genre="autre") from exc
    except FileNotFoundError as exc:
        raise ErreurScan("L'outil système netsh est introuvable.", genre="autre") from exc
    except OSError as exc:
        raise ErreurScan(f"Erreur système pendant la recherche Wi-Fi : {exc}", genre="autre") from exc

    sortie = decoder_sortie_windows(proc.stdout)
    erreur = decoder_sortie_windows(proc.stderr)
    if proc.returncode != 0:
        raise _classer_erreur_netsh(erreur or sortie)
    return parser_netsh(sortie)


def scanner_linux() -> list[dict]:
    """Scanne sous Linux via nmcli (alternatives : sudo iw dev wlan0 scan, iwlist, wpa_cli)."""
    if not shutil.which("nmcli"):
        raise ErreurScan("La commande nmcli (NetworkManager) n'est pas installée.", genre="sans_wifi")
    try:
        proc = subprocess.run(
            ["nmcli", "-t", "-f", "SSID,SIGNAL,CHAN,FREQ,SECURITY,BSSID", "dev", "wifi", "list"],
            capture_output=True, text=True, timeout=15, check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise ErreurScan(f"Erreur nmcli : {exc}", genre="autre") from exc
    if proc.returncode != 0:
        raise ErreurScan((proc.stderr or proc.stdout).strip() or "Échec du scan Linux.", genre="autre")
    return parser_nmcli(proc.stdout)


def scanner() -> list[dict]:
    s = platform.system()
    if s == "Windows":
        return scanner_windows()
    if s == "Linux":
        return scanner_linux()
    raise ErreurScan(f"Système non pris en charge directement ({s}).", genre="sans_wifi")


# ===========================================================================
# 3. Interface active, profils enregistrés, connexion/déconnexion sûre, Ping
# ===========================================================================

def parser_interfaces_netsh(texte: str) -> dict:
    """Parse « netsh wlan show interfaces » (Windows FR et EN)."""
    info = {
        "presente": False,
        "connecte": False,
        "etat": "absent",
        "nom_interface": "",
        "description": "",
        "ssid": "",
        "bssid": "",
        "signal": -1,
        "canal": None,
        "bande": "?",
        "rx_mbps": "",
        "tx_mbps": "",
    }
    for ligne in texte.splitlines():
        ls = ligne.replace("\xa0", " ").strip()
        if not ls or ":" not in ls:
            continue
        cle, val = ls.split(":", 1)
        cle_l = cle.strip().lower()
        val = val.strip()
        if cle_l in ("nom", "name") and not info["nom_interface"]:
            info["nom_interface"] = val
            info["presente"] = True
        elif cle_l == "description" and not info["description"]:
            info["description"] = val
            info["presente"] = True
        elif cle_l in ("état", "etat", "state"):
            info["etat"] = val.lower()
            vlow = val.lower()
            if ("connecté" in vlow or "connected" in vlow) and "déconnect" not in vlow and "disconnect" not in vlow:
                info["connecte"] = True
            else:
                info["connecte"] = False
        elif cle_l == "ssid":
            info["ssid"] = val
        elif cle_l in ("bssid", "ap bssid"):
            info["bssid"] = normaliser_mac(val) or val.lower()
        elif cle_l in ("canal", "channel"):
            m = re.search(r"(\d+)", val)
            if m:
                info["canal"] = int(m.group(1))
                info["bande"] = bande_depuis_canal(info["canal"])
        elif cle_l == "signal":
            m = re.search(r"(\d+)\s*%", val)
            if m:
                info["signal"] = int(m.group(1))
        elif "réception" in cle_l or "receive rate" in cle_l:
            info["rx_mbps"] = val
        elif "transmission" in cle_l or "transmit rate" in cle_l:
            info["tx_mbps"] = val
    return info


def parser_profils_netsh(texte: str) -> set[str]:
    """Parse « netsh wlan show profiles » (SANS jamais lire de clé / mot de passe)."""
    profils: set[str] = set()
    for ligne in texte.splitlines():
        ls = ligne.replace("\xa0", " ").strip()
        m = re.match(
            r"^(?:Profil\s+Tous\s+les\s+utilisateurs|All\s+User\s+Profile|Profil\s+utilisateur\s+actuel|Current\s+User\s+Profile)\s*:\s*(.+)$",
            ls,
            re.IGNORECASE,
        )
        if m:
            nom = m.group(1).strip()
            if nom and nom != "<Aucun>" and nom != "<None>":
                profils.add(nom)
    return profils


def lire_interface_wifi() -> dict:
    """Lit l'état réel de la carte Wi-Fi sans rien modifier."""
    if platform.system() != "Windows":
        return parser_interfaces_netsh("")
    try:
        proc = subprocess.run(["netsh", "wlan", "show", "interfaces"], timeout=8, **_subprocess_kwargs())
        return parser_interfaces_netsh(decoder_sortie_windows(proc.stdout))
    except Exception:
        return parser_interfaces_netsh("")


def lister_profils_wifi() -> set[str]:
    """Liste les noms des profils Wi-Fi déjà enregistrés dans Windows (aucun mot de passe lu)."""
    if platform.system() != "Windows":
        return set()
    try:
        proc = subprocess.run(["netsh", "wlan", "show", "profiles"], timeout=8, **_subprocess_kwargs())
        if proc.returncode != 0:
            return set()
        return parser_profils_netsh(decoder_sortie_windows(proc.stdout))
    except Exception:
        return set()


def lire_reseau_local_base() -> dict:
    """Lit l'IP locale et la passerelle par défaut (sans aucune modification)."""
    res = {"ip_locale": "", "passerelle": ""}
    try:
        if platform.system() == "Windows":
            proc = subprocess.run(["route", "print", "0.0.0.0"], timeout=6, **_subprocess_kwargs())
            txt = decoder_sortie_windows(proc.stdout)
            for ligne in txt.splitlines():
                m = re.match(
                    r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+\.\d+\.\d+\.\d+)\s+\d+",
                    ligne,
                )
                if m:
                    res["passerelle"] = m.group(1)
                    res["ip_locale"] = m.group(2)
                    break
        else:
            proc = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True, timeout=5)
            m_gw = re.search(r"via\s+(\d+\.\d+\.\d+\.\d+)", proc.stdout)
            m_src = re.search(r"src\s+(\d+\.\d+\.\d+\.\d+)", proc.stdout)
            if m_gw:
                res["passerelle"] = m_gw.group(1)
            if m_src:
                res["ip_locale"] = m_src.group(1)
    except Exception:
        pass
    if not res["ip_locale"]:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect(("1.1.1.1", 80))
            res["ip_locale"] = s.getsockname()[0]
            s.close()
        except Exception:
            pass
    return res


def connecter_wifi_windows(ssid: str, profils_connus: set[str]) -> tuple[bool, str]:
    """
    Connecte à un réseau Wi-Fi connu via « netsh wlan connect name=... ».
    Si le profil n'est pas enregistré dans Windows, ouvre le panneau Wi-Fi natif de Windows
    sans jamais demander ni stocker de mot de passe dans Padawan.
    """
    if not ssid or ssid == "(Réseau masqué)":
        return False, "Sélectionne d'abord un réseau qui affiche son nom."
    if platform.system() != "Windows":
        return False, "La connexion en un clic est disponible sous Windows."
    if ssid in profils_connus:
        try:
            proc = subprocess.run(
                ["netsh", "wlan", "connect", f"name={ssid}"],
                timeout=12,
                **_subprocess_kwargs(),
            )
            sortie = decoder_sortie_windows(proc.stdout) or decoder_sortie_windows(proc.stderr)
            if proc.returncode == 0:
                return True, f"Demande de connexion envoyée à « {ssid} »."
            return False, sortie.strip() or f"Impossible de se connecter à « {ssid} »."
        except Exception as exc:
            return False, f"Erreur pendant la connexion : {exc}"
    try:
        os.startfile("ms-availablenetworks:")  # type: ignore[attr-defined]
        return True, (
            f"« {ssid} » n'est pas encore enregistré dans Windows. "
            "Le panneau Wi-Fi de Windows vient de s'ouvrir : clique dessus pour entrer le mot de passe en toute sécurité."
        )
    except Exception:
        return False, (
            f"« {ssid} » n'est pas encore enregistré dans Windows. "
            "Clique sur l'icône réseau en bas à droite de Windows pour t'y connecter une première fois."
        )


def deconnecter_wifi_windows() -> tuple[bool, str]:
    """Déconnecte proprement l'interface Wi-Fi Windows."""
    if platform.system() != "Windows":
        return False, "La déconnexion directe est disponible sous Windows."
    try:
        proc = subprocess.run(["netsh", "wlan", "disconnect"], timeout=10, **_subprocess_kwargs())
        sortie = decoder_sortie_windows(proc.stdout) or decoder_sortie_windows(proc.stderr)
        if proc.returncode == 0:
            return True, "Wi-Fi déconnecté proprement."
        return False, sortie.strip() or "Impossible de déconnecter le Wi-Fi."
    except Exception as exc:
        return False, f"Erreur pendant la déconnexion : {exc}"


def parser_ping(texte: str) -> dict:
    """Parse la sortie de « ping » (Windows FR/EN et Linux)."""
    res = {"ok": False, "moy_ms": None, "min_ms": None, "max_ms": None, "perte_pct": 100, "verdict": "Aucune réponse"}
    m_perte = re.search(r"perte\s+(\d+)\s*%|(\d+)\s*%\s*(?:de\s+perte|loss|packet\s+loss)", texte, re.IGNORECASE)
    if m_perte:
        val = m_perte.group(1) or m_perte.group(2)
        res["perte_pct"] = int(val)

    m_win = re.search(
        r"Minimum\s*=\s*(\d+)\s*ms.*?Maximum\s*=\s*(\d+)\s*ms.*?(?:Moyenne|Average)\s*=\s*(\d+)\s*ms",
        texte,
        re.IGNORECASE | re.DOTALL,
    )
    if m_win:
        res["min_ms"] = float(m_win.group(1))
        res["max_ms"] = float(m_win.group(2))
        res["moy_ms"] = float(m_win.group(3))
    else:
        m_lin = re.search(r"=\s*([\d.]+)/([\d.]+)/([\d.]+)/[\d.]+\s*ms", texte)
        if m_lin:
            res["min_ms"] = float(m_lin.group(1))
            res["moy_ms"] = float(m_lin.group(2))
            res["max_ms"] = float(m_lin.group(3))
        else:
            mesures: list[float] = []
            for m in re.finditer(r"(?:temps|time)\s*([=<])\s*([\d.]+)\s*ms", texte, re.IGNORECASE):
                mesures.append(0.5 if m.group(1) == "<" else float(m.group(2)))
            if mesures:
                res["min_ms"] = min(mesures)
                res["max_ms"] = max(mesures)
                res["moy_ms"] = round(sum(mesures) / len(mesures), 1)

    if res["moy_ms"] is not None and res["perte_pct"] < 100:
        res["ok"] = True
        moy = res["moy_ms"]
        perte = res["perte_pct"]
        ms_txt = "< 1 ms" if moy < 1 else f"{int(round(moy))} ms"
        if perte > 0:
            res["verdict"] = f"Instable : {ms_txt}, {perte} % perte"
        elif moy < 30:
            res["verdict"] = f"Excellent : {ms_txt}, 0 % perte"
        elif moy < 80:
            res["verdict"] = f"Très bon : {ms_txt}, 0 % perte"
        elif moy < 150:
            res["verdict"] = f"Correct : {ms_txt}, 0 % perte"
        else:
            res["verdict"] = f"Lent : {ms_txt}, 0 % perte"
    return res


def executer_ping(cible: str, nb: int = 4) -> dict:
    """Lance un petit ping (4 paquets) et renvoie un résumé lisible."""
    if not cible:
        return {"ok": False, "moy_ms": None, "min_ms": None, "max_ms": None, "perte_pct": 100, "verdict": "Adresse absente"}
    cmd = ["ping", "-n", str(nb), "-w", "1500", cible] if platform.system() == "Windows" else ["ping", "-c", str(nb), "-W", "2", cible]
    try:
        proc = subprocess.run(cmd, timeout=12, **_subprocess_kwargs())
        txt = decoder_sortie_windows(proc.stdout) if platform.system() == "Windows" else proc.stdout.decode("utf-8", errors="replace")
        return parser_ping(txt)
    except Exception as exc:
        return {"ok": False, "moy_ms": None, "min_ms": None, "max_ms": None, "perte_pct": 100, "verdict": f"Erreur ping : {exc}"}


# ===========================================================================
# 4. Scanner LAN doux (table ARP + OUI + nom inverse + ports web)
# ===========================================================================

PORTS_WEB_COURANTS = (80, 443, 8080, 1880, 8123)


def _est_ip_unicast_lan(ip: str) -> bool:
    """Exclut multicast (224-239), broadcast (.255 / 255.255.255.255) et APIPA (169.254)."""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)\.(\d+)$", ip)
    if not m:
        return False
    a, b, c, d = (int(x) for x in m.groups())
    if a >= 224 or a == 0 or a == 127:
        return False
    if a == 169 and b == 254:
        return False
    if d == 255:
        return False
    return True


def parser_arp(texte: str) -> list[dict]:
    """Parse la sortie de « arp -a » (Windows FR/EN et Linux)."""
    appareils: dict[str, dict] = {}
    for ligne in texte.splitlines():
        ls = ligne.strip()
        m = re.match(
            r"^(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f]{2}(?:[-:][0-9a-f]{2}){5})\s+(\S+)",
            ls,
            re.IGNORECASE,
        )
        if m:
            ip, mac, typ = m.group(1), normaliser_mac(m.group(2)), m.group(3).lower()
            if not _est_ip_unicast_lan(ip) or mac == "ff:ff:ff:ff:ff:ff":
                continue
            appareils[ip] = {"ip": ip, "mac": mac, "type_arp": typ}
            continue
        m2 = re.search(r"\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+([0-9a-f]{2}(?::[0-9a-f]{2}){5})", ls, re.IGNORECASE)
        if m2:
            ip, mac = m2.group(1), normaliser_mac(m2.group(2))
            if not _est_ip_unicast_lan(ip) or mac == "ff:ff:ff:ff:ff:ff":
                continue
            appareils[ip] = {"ip": ip, "mac": mac, "type_arp": "dynamique"}
    return sorted(appareils.values(), key=lambda x: tuple(int(p) for p in x["ip"].split(".")))


def _deduire_role_lan(ip: str, mac: str, fab: str, ip_locale: str, passerelle: str, ports: list[int]) -> str:
    if ip == passerelle:
        return "Routeur / Passerelle"
    if ip == ip_locale:
        return "Ce PC"
    f = fab.lower()
    if "raspberry" in f:
        return "Raspberry Pi"
    if "espressif" in f or "esp" in f or "nodemcu" in f:
        return "Module ESP / NodeMCU"
    if "imprimante" in f or "canon" in f or "epson" in f or "brother" in f or "hp" in f:
        return "Imprimante / Scanner"
    if 8123 in ports:
        return "Home Assistant"
    if 1880 in ports:
        return "Node-RED / Domotique"
    if "synology" in f:
        return "Serveur NAS"
    return "Appareil réseau"


def _sonder_appareil_lan(ent: dict, ip_locale: str, passerelle: str) -> dict:
    """Résolution nom inverse douce + vérification ultra-courte des ports web courants."""
    ip = ent["ip"]
    mac = ent.get("mac", "")
    fab = fabricant_oui(mac) or "Fabricant inconnu"

    hote = ""
    def _rdns(addr: str) -> str:
        try:
            nom, _, _ = socket.gethostbyaddr(addr)
            return nom.split(".")[0] if (nom and nom != addr) else ""
        except Exception:
            return ""
    res_rdns: list[str] = [""]
    t_rdns = threading.Thread(target=lambda: res_rdns.__setitem__(0, _rdns(ip)), daemon=True)
    t_rdns.start()
    t_rdns.join(timeout=0.9)
    hote = res_rdns[0]
    if ip == ip_locale and not hote:
        hote = platform.node() or "Ce PC"

    ports_ouverts: list[int] = []
    for port in PORTS_WEB_COURANTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.25)
        try:
            if s.connect_ex((ip, port)) == 0:
                ports_ouverts.append(port)
        except Exception:
            pass
        finally:
            try:
                s.close()
            except Exception:
                pass

    role = _deduire_role_lan(ip, mac, fab, ip_locale, passerelle, ports_ouverts)
    url = ""
    if ports_ouverts:
        p0 = 443 if (443 in ports_ouverts and 80 not in ports_ouverts) else ports_ouverts[0]
        proto = "https" if p0 == 443 else "http"
        url = f"{proto}://{ip}" if p0 in (80, 443) else f"{proto}://{ip}:{p0}"

    return {
        "ip": ip,
        "hote": hote or "—",
        "mac": mac or "—",
        "fabricant": fab,
        "role": role,
        "ports_web": ports_ouverts,
        "url": url,
    }


def scanner_lan(base_reseau: dict | None = None) -> list[dict]:
    """Découvre doucement les appareils du réseau local via « arp -a » + OUI + ports web."""
    base = base_reseau or lire_reseau_local_base()
    ip_loc = base.get("ip_locale", "")
    gw = base.get("passerelle", "")

    brut: list[dict] = []
    try:
        proc = subprocess.run(["arp", "-a"], timeout=8, **_subprocess_kwargs())
        txt = decoder_sortie_windows(proc.stdout) if platform.system() == "Windows" else proc.stdout.decode("utf-8", errors="replace")
        brut = parser_arp(txt)
    except Exception:
        brut = []

    par_ip = {a["ip"]: a for a in brut}
    if ip_loc and _est_ip_unicast_lan(ip_loc) and ip_loc not in par_ip:
        par_ip[ip_loc] = {"ip": ip_loc, "mac": "", "type_arp": "local"}
    if gw and _est_ip_unicast_lan(gw) and gw not in par_ip:
        par_ip[gw] = {"ip": gw, "mac": "", "type_arp": "passerelle"}

    liste = sorted(par_ip.values(), key=lambda x: tuple(int(p) for p in x["ip"].split(".")))
    if not liste:
        return []

    resultats: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(liste))) as pool:
        futs = [pool.submit(_sonder_appareil_lan, ent, ip_loc, gw) for ent in liste]
        for fut in concurrent.futures.as_completed(futs):
            try:
                resultats.append(fut.result())
            except Exception:
                pass

    resultats.sort(key=lambda x: (0 if x["ip"] == gw else (1 if x["ip"] == ip_loc else 2),
                                  tuple(int(p) for p in x["ip"].split("."))))
    return resultats


# ===========================================================================
# 5. Qualité, canaux, conseils et algorithme anti-chevauchement du radar
# ===========================================================================

def qualite_signal(p) -> tuple[str, str]:
    try:
        v = int(p)
    except (TypeError, ValueError):
        return "Inconnu", C["DIM"]
    if v < 0:
        return "Inconnu", C["DIM"]
    if v >= 80:
        return "Excellent", C["OK"]
    if v >= 60:
        return "Bon", C["ACC"]
    if v >= 40:
        return "Moyen", C["WARN"]
    return "Faible", C["ERR"]


def barre_signal(p, largeur: int = 10) -> str:
    try:
        v = max(0, min(100, int(p)))
    except (TypeError, ValueError):
        return "░" * largeur
    plein = round(v / 100 * largeur)
    return "█" * plein + "░" * (largeur - plein)


def occupation_canaux_24(bornes: list[dict]) -> dict[int, float]:
    charge = {c: 0.0 for c in range(1, 14)}
    for b in bornes:
        if b.get("bande") != "2,4 GHz" or b.get("canal") is None:
            continue
        c0 = int(b["canal"])
        poids = max(0.25, (b.get("signal", 40) if b.get("signal", -1) >= 0 else 40) / 100.0)
        for c in range(1, 14):
            ecart = abs(c - c0)
            if ecart == 0:
                charge[c] += 1.0 * poids
            elif ecart == 1:
                charge[c] += 0.65 * poids
            elif ecart == 2:
                charge[c] += 0.35 * poids
            elif ecart == 3:
                charge[c] += 0.15 * poids
    return charge


def recommander_canal_24(bornes: list[dict]) -> tuple[int, dict[int, float], str]:
    charge = occupation_canaux_24(bornes)
    candidats = [1, 6, 11]
    meilleur = min(candidats, key=lambda c: charge[c])
    val = charge[meilleur]
    if val == 0:
        explication = f"Canal {meilleur} conseillé (complètement libre pour un routeur ou un NodeMCU / ESP)."
    elif val < 1.2:
        explication = f"Canal {meilleur} conseillé (le moins encombré parmi 1, 6 et 11 — idéal pour un NodeMCU / ESP)."
    else:
        explication = f"Canal {meilleur} conseillé (tous les canaux 2,4 GHz sont actifs, mais le {meilleur} reste le plus calme)."
    return meilleur, charge, explication


def voisins_canal(borne: dict, bornes: list[dict]) -> int:
    c0, bande = borne.get("canal"), borne.get("bande")
    if c0 is None:
        return 0
    n = 0
    for autre in bornes:
        if autre is borne:
            continue
        if autre.get("bssid") and autre.get("bssid") == borne.get("bssid"):
            continue
        if autre.get("bande") != bande or autre.get("canal") is None:
            continue
        c1 = int(autre["canal"])
        if bande == "2,4 GHz" and abs(c1 - int(c0)) <= 2:
            n += 1
        elif bande != "2,4 GHz" and c1 == int(c0):
            n += 1
    return n


def conseils(borne: dict, bornes: list[dict]) -> list[str]:
    """Conseils simples, concrets et rassurants en français québécois."""
    items: list[str] = []
    p = borne.get("signal", -1)
    sec = borne.get("securite", "")
    bande = borne.get("bande", "?")
    canal = borne.get("canal")
    ssid = borne.get("ssid", "")
    fam_taille = borne.get("famille_taille", 1)
    fam_nom = borne.get("famille_nom", "")
    fab = borne.get("fabricant", "")

    if p >= 80:
        items.append("Signal excellent : très proche ou sans gros obstacle (parfait pour la vidéo, un PC ou un NodeMCU).")
    elif p >= 60:
        items.append("Bon signal : stable au quotidien, confortable pour un PC ou un projet NodeMCU / ESP.")
    elif p >= 40:
        items.append("Signal moyen : ça passe, mais un mur ou la distance le freine (viser ≥ 60 % / -70 dBm pour un ESP).")
    elif p >= 0:
        items.append("Signal faible : risque de coupures. Rapproche-toi ou ajoute un répéteur / borne mesh.")

    if sec.startswith("Ouvert"):
        items.append("⚠ Réseau ouvert (sans mot de passe) : n'importe qui à proximité peut s'y brancher. Si c'est ton répéteur ou routeur, active WPA2 ou WPA3 !")
    elif "WEP" in sec or "ancien" in sec:
        items.append("⚠ Sécurité ancienne : passe idéalement en WPA2 ou WPA3 dans les réglages du routeur.")
    elif "WPA3" in sec:
        items.append("Sécurité moderne (WPA3) : excellente protection.")
    elif "WPA2" in sec:
        items.append("Sécurité WPA2 : bon niveau de protection pour la maison.")

    if ssid == "(Réseau masqué)":
        if fam_nom:
            items.append(
                f"🔗 Réseau masqué lié au boîtier « {fam_nom} » : c'est normal ! Les routeurs modernes créent des sous-réseaux cachés "
                "(box TV / Helix, mesh, répéteur ou objets connectés) sur le même appareil."
            )
        elif fam_taille > 1:
            items.append(
                f"🔗 Fait partie d'un même boîtier qui diffuse {fam_taille} réseaux masqués (souvent un lien interne mesh, box TV ou répéteur)."
            )
        else:
            items.append(
                "Ce réseau cache son nom (SSID masqué) : souvent un lien interne de routeur, box TV ou équipement domotique."
            )
    elif fam_taille > 1:
        items.append(
            f"🔗 Ce boîtier diffuse aussi {fam_taille - 1} autre(s) borne(s) (souvent des réseaux masqués pour la TV ou le mesh) — "
            "elles sont surlignées dans le tableau et reliées en pointillé sur le radar."
        )

    vois = voisins_canal(borne, bornes)
    if bande == "2,4 GHz":
        if canal is not None and int(canal) not in (1, 6, 11):
            items.append(f"Canal {canal} entre deux : les canaux 1, 6 et 11 évitent de chevaucher les voisins.")
        elif vois >= 3:
            meilleur, _, _ = recommander_canal_24(bornes)
            items.append(f"{vois} voisins sur/près du canal {canal} : le canal {meilleur} est plus calme.")
        elif fab:
            items.append(f"Bande 2,4 GHz (compatible NodeMCU / ESP8266 / ESP32) · Matériel détecté : {fab}.")
    elif bande == "5 GHz":
        items.append("Bande 5 GHz : rapide et moins encombrée, mais portée plus courte (non captée par un NodeMCU ESP8266).")

    return items[:4]


def repousser_points_radar(
    positions: list[tuple[float, float]],
    cx: float,
    cy: float,
    rayon_min: float,
    rayon_max: float,
    dist_min: float,
    iterations: int = 60,
) -> list[tuple[float, float]]:
    """
    Algorithme déterministe de répulsion douce pour empêcher deux bulles du radar
    de se chevaucher (même lorsque 4 réseaux ou plus sont à 100 %).
    """
    pts = [[float(x), float(y)] for x, y in positions]
    n = len(pts)
    if n <= 1:
        return [(p[0], p[1]) for p in pts]

    for _ in range(iterations):
        bouge = False
        for i in range(n):
            for j in range(i + 1, n):
                dx = pts[j][0] - pts[i][0]
                dy = pts[j][1] - pts[i][1]
                d = math.hypot(dx, dy)
                if d < dist_min:
                    bouge = True
                    if d < 1e-4:
                        ang = (i * 2.39996 + j * 0.7) % (2 * math.pi)
                        ux, uy = math.cos(ang), math.sin(ang)
                        poussee = dist_min * 0.55
                    else:
                        ux, uy = dx / d, dy / d
                        poussee = (dist_min - d) * 0.52
                    pts[i][0] -= ux * poussee
                    pts[i][1] -= uy * poussee
                    pts[j][0] += ux * poussee
                    pts[j][1] += uy * poussee

        for k in range(n):
            vx = pts[k][0] - cx
            vy = pts[k][1] - cy
            r = math.hypot(vx, vy)
            if r < 1e-4:
                ang = k * 2.39996
                pts[k][0] = cx + rayon_min * math.cos(ang)
                pts[k][1] = cy + rayon_min * math.sin(ang)
            elif r < rayon_min:
                pts[k][0] = cx + vx / r * rayon_min
                pts[k][1] = cy + vy / r * rayon_min
            elif r > rayon_max:
                pts[k][0] = cx + vx / r * rayon_max
                pts[k][1] = cy + vy / r * rayon_max
        if not bouge:
            break

    return [(p[0], p[1]) for p in pts]


# ===========================================================================
# 6. Mode Démo (EXEMPLE clairement indiqué, jamais mélangé à un scan réel)
# ===========================================================================

DEMO_NETSH_FR = """Nom de l'interface : Wi-Fi
Actuellement 8 réseaux sont visibles.

SSID 1 : Maison_Salon_5G
    Type de réseau          : Infrastructure
    Authentification        : WPA2 - Personnel
    Chiffrement             : CCMP
    BSSID 1                 : 10:36:aa:11:22:31
         Signal             : 94%
         Type de radio      : 802.11ax
         Bande              : 5 GHz
         Canal              : 36

SSID 2 :
    Type de réseau          : Infrastructure
    Authentification        : WPA2 - Entreprise
    Chiffrement             : CCMP
    BSSID 1                 : 12:36:aa:11:22:32
         Signal             : 94%
         Type de radio      : 802.11ax
         Canal              : 1
    BSSID 2                 : 12:36:aa:11:22:36
         Signal             : 92%
         Type de radio      : 802.11ax
         Canal              : 1

SSID 3 : Maison_24G
    Type de réseau          : Infrastructure
    Authentification        : WPA2 - Personnel
    Chiffrement             : CCMP
    BSSID 1                 : 12:36:aa:11:22:31
         Signal             : 96%
         Type de radio      : 802.11n
         Canal              : 1

SSID 4 : Repeteur_Atelier
    Type de réseau          : Infrastructure
    Authentification        : Ouvrir
    Chiffrement             : Aucun
    BSSID 1                 : c8:7f:54:11:22:01
         Signal             : 96%
         Type de radio      : 802.11ax
         Canal              : 1

SSID 5 : Voisin_Nord
    Type de réseau          : Infrastructure
    Authentification        : WPA3 - Personnel
    Chiffrement             : CCMP
    BSSID 1                 : 38:ad:2b:11:22:10
         Signal             : 62%
         Type de radio      : 802.11ax
         Canal              : 6

SSID 6 :
    Type de réseau          : Infrastructure
    Authentification        : WPA2 - Entreprise
    Chiffrement             : CCMP
    BSSID 1                 : 3e:ad:2b:11:22:10
         Signal             : 58%
         Type de radio      : 802.11ax
         Canal              : 6

SSID 7 : Atelier_NodeMCU
    Type de réseau          : Infrastructure
    Authentification        : WPA2 - Personnel
    Chiffrement             : CCMP
    BSSID 1                 : 24:0a:c4:12:34:56
         Signal             : 76%
         Type de radio      : 802.11n
         Canal              : 11

SSID 8 : Pi_Domotique
    Type de réseau          : Infrastructure
    Authentification        : WPA2 - Personnel
    Chiffrement             : CCMP
    BSSID 1                 : 2c:cf:67:11:22:02
         Signal             : 54%
         Type de radio      : 802.11n
         Canal              : 11
"""


def donnees_demo() -> list[dict]:
    return parser_netsh(DEMO_NETSH_FR)


def donnees_demo_lan() -> list[dict]:
    return [
        {"ip": "192.168.50.1", "hote": "routeur-helix", "mac": "10:36:aa:11:22:01", "fabricant": "Vidéotron / Helix",
         "role": "Routeur / Passerelle", "ports_web": [80, 443], "url": "http://192.168.50.1"},
        {"ip": "192.168.50.20", "hote": "PC-Atelier", "mac": "44:37:e6:11:22:03", "fabricant": "Intel / PC",
         "role": "Ce PC", "ports_web": [], "url": ""},
        {"ip": "192.168.50.42", "hote": "raspberrypi", "mac": "2c:cf:67:11:22:02", "fabricant": "Raspberry Pi",
         "role": "Raspberry Pi", "ports_web": [80, 1880], "url": "http://192.168.50.42"},
        {"ip": "192.168.50.55", "hote": "esp-telecommande", "mac": "24:0a:c4:12:34:56", "fabricant": "Espressif (ESP / NodeMCU)",
         "role": "Module ESP / NodeMCU", "ports_web": [80], "url": "http://192.168.50.55"},
    ]


# ===========================================================================
# 7. Capture PNG autonome (pour tests visuels sans dépendance Pillow)
# ===========================================================================

def _ecrire_png(chemin: str, largeur: int, hauteur: int, lignes_rgb: list[bytes]) -> None:
    def bloc(typ: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + typ + data + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    brut = b"".join(b"\x00" + l for l in lignes_rgb)
    png = (b"\x89PNG\r\n\x1a\n"
           + bloc(b"IHDR", struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0))
           + bloc(b"IDAT", zlib.compress(brut, 6))
           + bloc(b"IEND", b""))
    with open(chemin, "wb") as f:
        f.write(png)


def capturer_fenetre(racine: tk.Tk, chemin: str) -> None:
    """Enregistre la fenêtre (avec sa barre de titre) en PNG. Windows seulement."""
    if os.name != "nt":
        raise RuntimeError("La capture intégrée fonctionne sous Windows seulement.")
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    racine.update_idletasks()
    hwnd = user32.GetAncestor(racine.winfo_id(), 2)
    rect = wintypes.RECT()
    try:
        dwmapi = ctypes.windll.dwmapi
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
            raise OSError
    except Exception:
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
    largeur, hauteur = rect.right - rect.left, rect.bottom - rect.top

    hdc_ecran = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_ecran)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_ecran, largeur, hauteur)
    ancien = gdi32.SelectObject(hdc_mem, hbmp)
    ok = user32.PrintWindow(hwnd, hdc_mem, 2)
    if not ok:
        gdi32.BitBlt(hdc_mem, 0, 0, largeur, hauteur, hdc_ecran, 0, 0, 0x00CC0020)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = largeur
    bmi.biHeight = -hauteur
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0
    tampon = ctypes.create_string_buffer(largeur * hauteur * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, hauteur, tampon, ctypes.byref(bmi), 0)
    gdi32.SelectObject(hdc_mem, ancien)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_ecran)

    px = tampon.raw
    lignes = []
    for y in range(hauteur):
        debut = y * largeur * 4
        rang = px[debut:debut + largeur * 4]
        rgb = bytearray(largeur * 3)
        rgb[0::3] = rang[2::4]
        rgb[1::3] = rang[1::4]
        rgb[2::3] = rang[0::4]
        lignes.append(bytes(rgb))
    dossier = os.path.dirname(os.path.abspath(chemin))
    if dossier:
        os.makedirs(dossier, exist_ok=True)
    _ecrire_png(chemin, largeur, hauteur, lignes)


# ===========================================================================
# 8. Infobulles (statiques sur widgets + dynamiques au survol Canvas/Treeview)
# ===========================================================================

class Bulle:
    """Infobulle simple et rassurante au survol d'un bouton ou label."""

    def __init__(self, widget: tk.Widget, texte: str):
        self.widget = widget
        self.texte = texte
        self.fen: tk.Toplevel | None = None
        self.job: str | None = None
        widget.bind("<Enter>", self._programmer, add="+")
        widget.bind("<Leave>", self._cacher, add="+")
        widget.bind("<ButtonPress>", self._cacher, add="+")

    def set_texte(self, texte: str) -> None:
        self.texte = texte

    def _programmer(self, _e=None) -> None:
        self._annuler()
        self.job = self.widget.after(320, self._montrer)

    def _annuler(self) -> None:
        if self.job:
            try:
                self.widget.after_cancel(self.job)
            except Exception:
                pass
            self.job = None

    def _montrer(self) -> None:
        if self.fen or not self.texte:
            return
        try:
            x = self.widget.winfo_rootx() + 14
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
            sw = self.widget.winfo_screenwidth()
            sh = self.widget.winfo_screenheight()
            if x > sw - 340:
                x = max(12, sw - 360)
            if y > sh - 120:
                y = max(12, self.widget.winfo_rooty() - 72)
            self.fen = tk.Toplevel(self.widget)
            self.fen.wm_overrideredirect(True)
            self.fen.wm_geometry(f"+{x}+{y}")
            try:
                self.fen.attributes("-topmost", True)
            except Exception:
                pass
            cadre = tk.Frame(self.fen, bg=C["ACC"], padx=1, pady=1)
            cadre.pack()
            tk.Label(
                cadre,
                text=self.texte,
                bg=C["CARD"],
                fg=C["TEXT"],
                font=(POLICE, 9),
                justify="left",
                wraplength=330,
                padx=10,
                pady=6,
            ).pack()
        except Exception:
            self._cacher()

    def _cacher(self, _e=None) -> None:
        self._annuler()
        if self.fen:
            try:
                self.fen.destroy()
            except Exception:
                pass
            self.fen = None


class BulleDynamique:
    """Infobulle réactive qui suit la souris sur un Canvas ou un Treeview."""

    def __init__(self, racine: tk.Tk):
        self.racine = racine
        self.fen: tk.Toplevel | None = None
        self.lbl: tk.Label | None = None
        self.dernier_texte = ""

    def montrer(self, x_ecran: int, y_ecran: int, texte: str) -> None:
        if not texte:
            self.cacher()
            return
        try:
            sw = self.racine.winfo_screenwidth()
            sh = self.racine.winfo_screenheight()
            px = min(x_ecran + 18, max(12, sw - 380))
            py = min(y_ecran + 18, max(12, sh - 190))
            if self.fen is None:
                self.fen = tk.Toplevel(self.racine)
                self.fen.wm_overrideredirect(True)
                try:
                    self.fen.attributes("-topmost", True)
                except Exception:
                    pass
                cadre = tk.Frame(self.fen, bg=C["ACC"], padx=1, pady=1)
                cadre.pack()
                self.lbl = tk.Label(
                    cadre,
                    text=texte,
                    bg=C["CARD"],
                    fg=C["TEXT"],
                    font=(POLICE, 9),
                    justify="left",
                    wraplength=360,
                    padx=10,
                    pady=7,
                )
                self.lbl.pack()
                self.dernier_texte = texte
            elif texte != self.dernier_texte and self.lbl is not None:
                self.lbl.configure(text=texte)
                self.dernier_texte = texte
            self.fen.wm_geometry(f"+{px}+{py}")
        except Exception:
            self.cacher()

    def cacher(self, _e=None) -> None:
        self.dernier_texte = ""
        if self.fen is not None:
            try:
                self.fen.destroy()
            except Exception:
                pass
            self.fen = None
            self.lbl = None


# ===========================================================================
# 9. Interface graphique principale — Radar Wi-Fi Padawan v2.0
# ===========================================================================

AIDE_COLONNES = {
    "num": "Numéro de la ligne (correspond au numéro affiché dans la bulle du radar).",
    "ssid": "Nom du réseau Wi-Fi (SSID). Les réseaux masqués restent tous affichés ici !",
    "signal": "Force du signal en % et en dBm estimé. Plus c'est proche de 100 % (-50 dBm), plus c'est fort.",
    "bande": "Fréquence radio : 2,4 GHz (porte loin, compatible NodeMCU/ESP) ou 5 GHz (plus rapide).",
    "canal": "Canal radio utilisé. En 2,4 GHz, les canaux 1, 6 et 11 évitent les chevauchements.",
    "securite": "Protection du réseau. « Ouvert ⚠ » veut dire sans mot de passe !",
    "lien": "Fabricant reconnu (OUI) ou lien vers le boîtier frère qui diffuse aussi des réseaux masqués.",
    "bssid": "Adresse matérielle (MAC) unique de la borne Wi-Fi.",
}


class RadarWifi:
    def __init__(
        self,
        racine: tk.Tk,
        demo: bool = False,
        capture: str | None = None,
        vue: str = "radar",
        delai: float = 3.0,
        select_ssid: str | None = None,
    ):
        self.racine = racine
        self.mode_demo = demo
        self.capture = capture
        self.vue_capture = vue
        self.delai_capture = delai
        self.select_initial = select_ssid

        self.bornes: list[dict] = []
        self.lignes: list[dict] = []
        self.id_vers_ligne: dict[str, dict] = {}
        self.selection_cle: str | None = None
        self.tri_col = "signal"
        self.tri_desc = True

        self.interface_wifi: dict = parser_interfaces_netsh("")
        self.profils_connus: set[str] = set()
        self.reseau_base: dict = {"ip_locale": "", "passerelle": ""}
        self.appareils_lan: list[dict] = []
        self.id_vers_lan: dict[str, dict] = {}

        # Historique réel du signal en mémoire : cle -> list[(ts, pct, ssid)]
        self.historique_signal: dict[str, list[tuple[float, int, str]]] = {}
        self.suivi_signal_actif = False
        self.cle_signal_suivie: str | None = None

        self.scan_en_cours = False
        self.lan_en_cours = False
        self.ping_en_cours = False
        self.auto_actif = False
        self.auto_job: str | None = None
        self.angle_balayage = 0.0
        self.phase_anim = 0.0

        self.points_radar: list[tuple[float, float, dict, int]] = []
        self.zones_canaux: list[tuple[float, float, float, float, str]] = []
        self.points_courbe: list[tuple[float, float, str]] = []
        self.dernier_ping: dict | None = None

        self.file_msg: queue.Queue = queue.Queue()
        self.bulle_dyn = BulleDynamique(racine)
        self.fen_aide: tk.Toplevel | None = None

        self._configurer_fenetre()
        self._construire()

        self.racine.bind("<F5>", lambda _e: self.lancer_scan())
        self.racine.bind("<F1>", lambda _e: self.ouvrir_aide())
        self.racine.bind("<Control-e>", lambda _e: self.exporter_csv())
        self.racine.bind("<Control-E>", lambda _e: self.exporter_csv())

        self.racine.after(60, self._verifier_file)
        self.racine.after(60, self._animer)
        self.racine.after(150, lambda: self.lancer_scan(demo=self.mode_demo))
        self.racine.after(400, self.lancer_scan_lan)

        if self.capture:
            if self.vue_capture == "aide":
                self.racine.after(int(max(0.8, self.delai_capture - 0.7) * 1000), self.ouvrir_aide)
            elif self.vue_capture == "signal":
                self.racine.after(1600, lambda: self.lancer_scan(demo=self.mode_demo))
                self.racine.after(3000, lambda: self.lancer_scan(demo=self.mode_demo))
            self.racine.after(int(self.delai_capture * 1000), self._faire_capture)

    # ------------------------------------------------------------ fenêtre/style
    def _configurer_fenetre(self) -> None:
        self.racine.title(f"{APP} — {VERSION}")
        self.racine.configure(bg=C["BG"])
        sw = self.racine.winfo_screenwidth()
        sh = self.racine.winfo_screenheight()
        # [v1.15.0] Fenêtre plus large par défaut : à 150 % DPI (1920x1080), le tableau
        # de gauche montre toutes ses colonnes sans défilement horizontal.
        w = min(1880, max(1120, sw - 28))
        h = min(960, max(720, sh - 64))
        x = max(8, (sw - w) // 2)
        y = max(6, (sh - h) // 2 - 10)
        self.racine.geometry(f"{w}x{h}+{x}+{y}")
        self.racine.minsize(1060, 680)

        style = ttk.Style(self.racine)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Padawan.Treeview",
            background=C["DEEP"],
            foreground=C["TEXT"],
            fieldbackground=C["DEEP"],
            borderwidth=0,
            rowheight=28,
            font=(POLICE, 10),
        )
        style.configure(
            "Padawan.Treeview.Heading",
            background=C["PANEL"],
            foreground=C["ACC"],
            relief="flat",
            borderwidth=0,
            font=(POLICE, 10, "bold"),
            padding=(6, 6),
        )
        style.map(
            "Padawan.Treeview",
            background=[("selected", "#214b6e")],
            foreground=[("selected", "#ffffff")],
        )
        style.map(
            "Padawan.Treeview.Heading",
            background=[("active", C["CARD"])],
        )
        style.configure("Padawan.TNotebook", background=C["BG"], borderwidth=0)
        style.configure(
            "Padawan.TNotebook.Tab",
            background=C["PANEL"],
            foreground=C["DIM"],
            padding=(3, 5),
            font=(POLICE, 9, "bold"),
            borderwidth=0,
        )
        style.map(
            "Padawan.TNotebook.Tab",
            background=[("selected", C["CARD"]), ("active", C["BTN"])],
            foreground=[("selected", C["ACC"]), ("active", C["TEXT"])],
        )
        style.configure(
            "Padawan.TCombobox",
            fieldbackground=C["CARD"],
            background=C["BTN"],
            foreground=C["TEXT"],
            arrowcolor=C["ACC"],
        )
        style.map(
            "Padawan.TCombobox",
            fieldbackground=[("readonly", C["CARD"])],
            foreground=[("readonly", C["TEXT"])],
            selectbackground=[("readonly", C["CARD"])],
            selectforeground=[("readonly", C["TEXT"])],
        )
        style.configure(
            "Padawan.Horizontal.TProgressbar",
            troughcolor=C["DEEP"],
            background=C["ACC"],
            borderwidth=0,
            thickness=8,
        )

    def _btn(self, parent, texte: str, cmd, primaire: bool = False, bulle: str = "", **kw) -> tk.Button:
        bg = C["ACC"] if primaire else C["BTN"]
        fg = C["ONACC"] if primaire else C["TEXT"]
        hov = C["ACC_H"] if primaire else C["BTNH"]
        b = tk.Button(
            parent,
            text=texte,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=hov,
            activeforeground=fg,
            relief="flat",
            bd=0,
            padx=kw.pop("padx", 11),
            pady=kw.pop("pady", 5),
            cursor="hand2",
            font=(POLICE, kw.pop("taille", 10), "bold" if primaire else "normal"),
            **kw,
        )
        b.bind("<Enter>", lambda _e, btn=b, h=hov: btn.configure(bg=h) if str(btn["state"]) != "disabled" else None)
        b.bind("<Leave>", lambda _e, btn=b, n=bg: btn.configure(bg=n) if str(btn["state"]) != "disabled" else None)
        if bulle:
            Bulle(b, bulle)
        return b

    # ------------------------------------------------------------ construction UI
    def _construire(self) -> None:
        # 1. En-tête principal
        entete = tk.Frame(self.racine, bg=C["BG"])
        entete.pack(fill="x", padx=16, pady=(10, 4))

        gauche_h = tk.Frame(entete, bg=C["BG"])
        gauche_h.pack(side="left")
        tk.Label(
            gauche_h, text=f"📡  {APP}", bg=C["BG"], fg=C["TEXT"], font=(POLICE, 16, "bold")
        ).pack(side="left")
        lbl_ver = tk.Label(
            gauche_h, text=f"  {VERSION}", bg=C["CARD"], fg=C["ACC"], font=(POLICE, 9, "bold"), padx=6, pady=2
        )
        lbl_ver.pack(side="left", padx=(10, 0), pady=2)
        Bulle(lbl_ver, "Version 2.0 : tous les réseaux visibles (zéro masquage), liens boîtiers, connexion sûre, ping, courbe signal et LAN.")

        droite_h = tk.Frame(entete, bg=C["BG"])
        droite_h.pack(side="right")

        self.btn_scan = self._btn(
            droite_h, "🔍 Scanner", lambda: self.lancer_scan(), primaire=True,
            bulle="Lance un nouveau scan Wi-Fi en direct (raccourci F5)."
        )
        self.btn_scan.pack(side="left", padx=(0, 6))

        self.btn_auto = self._btn(
            droite_h, "▶ Auto", self.basculer_auto,
            bulle="Active ou met en pause la mise à jour automatique toutes les 10 secondes."
        )
        self.btn_auto.pack(side="left", padx=(0, 6))

        self.btn_connect = self._btn(
            droite_h, "🔗 Se connecter", self.action_connecter,
            bulle="Connecte ce PC au réseau sélectionné via Windows (sans jamais lire ni enregistrer de mot de passe)."
        )
        self.btn_connect.pack(side="left", padx=(0, 6))

        self.btn_disconnect = self._btn(
            droite_h, "🔌 Déconnecter", self.action_deconnecter,
            bulle="Déconnecte proprement la carte Wi-Fi Windows (avec confirmation)."
        )
        self.btn_disconnect.pack(side="left", padx=(0, 6))

        self.btn_csv = self._btn(
            droite_h, "💾 CSV", self.exporter_csv,
            bulle="Exporte tous les réseaux détectés en fichier CSV ouvrable dans Excel (Ctrl+E)."
        )
        self.btn_csv.pack(side="left", padx=(0, 6))

        self.btn_demo = self._btn(
            droite_h, "🧪 Démo", self.basculer_demo,
            bulle="Bascule entre le vrai scan en direct et un jeu d'EXEMPLE clairement étiqueté."
        )
        self.btn_demo.pack(side="left", padx=(0, 6))

        self.btn_aide = self._btn(
            droite_h, "❓ Aide", self.ouvrir_aide,
            bulle="Affiche le guide simple en français (F1) : réseaux masqués, signal NodeMCU, ping et LAN."
        )
        self.btn_aide.pack(side="left")

        # 2. Bandeau « Ma connexion actuelle » + Ping animé
        self.barre_conn = tk.Frame(self.racine, bg=C["PANEL"], highlightbackground=C["LINE"], highlightthickness=1)
        self.barre_conn.pack(fill="x", padx=16, pady=(2, 4))

        self.cv_voyant = tk.Canvas(self.barre_conn, width=20, height=20, bg=C["PANEL"], highlightthickness=0)
        self.cv_voyant.pack(side="left", padx=(10, 4), pady=5)
        Bulle(self.cv_voyant, "Voyant d'état : vert = Wi-Fi connecté · cyan = Ethernet actif · ambre = hors ligne.")

        self.lbl_conn = tk.Label(
            self.barre_conn,
            text="Lecture de ta connexion réseau…",
            bg=C["PANEL"],
            fg=C["TEXT"],
            font=(POLICE, 10),
            anchor="w",
        )
        self.lbl_conn.pack(side="left", fill="x", expand=True, padx=(2, 8), pady=5)
        Bulle(self.lbl_conn, "Résumé en direct de ta connexion active (Wi-Fi ou Ethernet), ton IP locale et ton routeur.")

        zone_ping = tk.Frame(self.barre_conn, bg=C["PANEL"])
        zone_ping.pack(side="right", padx=(4, 10), pady=4)

        self.btn_ping_gw = self._btn(
            zone_ping, "⚡ Ping routeur", lambda: self.lancer_ping("routeur"), padx=9, pady=3, taille=9,
            bulle="Teste la réactivité entre ton PC et ton routeur local (4 paquets ping)."
        )
        self.btn_ping_gw.pack(side="left", padx=(0, 6))

        self.btn_ping_net = self._btn(
            zone_ping, "🌐 Ping Internet", lambda: self.lancer_ping("internet"), padx=9, pady=3, taille=9,
            bulle="Teste ta latence vers Internet (1.1.1.1, 4 paquets ping)."
        )
        self.btn_ping_net.pack(side="left", padx=(0, 8))

        self.cv_jauge_ping = tk.Canvas(zone_ping, width=96, height=14, bg=C["DEEP"], highlightthickness=1, highlightbackground=C["LINE"])
        self.cv_jauge_ping.pack(side="left", padx=(0, 8))
        Bulle(self.cv_jauge_ping, "Jauge de latence : vert < 30 ms · cyan < 80 ms · ambre < 150 ms · rouge > 150 ms ou perte.")

        self.lbl_ping = tk.Label(zone_ping, text="Ping : prêt", bg=C["PANEL"], fg=C["DIM"], font=(POLICE, 9, "bold"))
        self.lbl_ping.pack(side="left")
        Bulle(self.lbl_ping, "Résultat du dernier test ping (temps moyen et perte de paquets).")

        # 3. Bandeau d'info / alerte / démo (masqué par défaut)
        self.bandeau = tk.Frame(self.racine, bg=C["AMBER_BG"], highlightbackground=C["AMBER_LINE"], highlightthickness=1)
        self.lbl_bandeau = tk.Label(
            self.bandeau, text="", bg=C["AMBER_BG"], fg=C["ACC2"], font=(POLICE, 10, "bold"), anchor="w", padx=12, pady=5
        )
        self.btn_bandeau_demo = self._btn(
            self.bandeau, "🧪 Essayer le mode Démo", lambda: self.lancer_scan(demo=True), primaire=True, padx=10, pady=3, taille=9
        )
        self.btn_bandeau_reel = self._btn(
            self.bandeau, "📡 Revenir au vrai scan", lambda: self.lancer_scan(demo=False), padx=10, pady=3, taille=9
        )

        # 4. Pied de page & panneau de détail ancrés en bas AVANT le centre (zéro rognage garanti à 150 % DPI)
        pied = tk.Frame(self.racine, bg=C["BG"])
        pied.pack(side="bottom", fill="x", padx=16, pady=(2, 8))
        self.lbl_statut = tk.Label(
            pied,
            text="Prêt · F5 = scanner · F1 = aide · Survole n'importe quel élément pour une explication simple.",
            bg=C["BG"],
            fg=C["DIM"],
            font=(POLICE, 9),
            anchor="w",
        )
        self.lbl_statut.pack(side="left", fill="x", expand=True)

        self._construire_detail()

        # 5. Zone centrale (Tableau à gauche, Onglets visuels à droite)
        self.centre = tk.PanedWindow(
            self.racine, orient="horizontal", bg=C["BG"], sashwidth=6, sashrelief="flat", bd=0
        )
        self.centre.pack(fill="both", expand=True, padx=16, pady=(4, 4))

        # --- Panneau gauche : Tableau ---
        cadre_table = tk.Frame(self.centre, bg=C["PANEL"], highlightbackground=C["LINE"], highlightthickness=1)
        self.centre.add(cadre_table, stretch="always", minsize=720)

        barre_tab = tk.Frame(cadre_table, bg=C["PANEL"])
        barre_tab.pack(fill="x", padx=10, pady=(6, 4))
        self.lbl_compte = tk.Label(
            barre_tab, text="Recherche des réseaux Wi-Fi…", bg=C["PANEL"], fg=C["ACC"], font=(POLICE, 10, "bold")
        )
        self.lbl_compte.pack(side="left")
        Bulle(self.lbl_compte, "Toutes les bornes détectées sont affichées (zéro réseau caché).")

        self.lbl_info_cousins = tk.Label(
            barre_tab,
            text="Survol = détails · Clic = relier",
            bg=C["PANEL"],
            fg=C["DIM"],
            font=(POLICE, 9),
        )
        self.lbl_info_cousins.pack(side="right")

        zone_tree = tk.Frame(cadre_table, bg=C["DEEP"])
        zone_tree.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        cols = ("num", "ssid", "signal", "bande", "canal", "securite", "lien", "bssid")
        self.table = ttk.Treeview(zone_tree, columns=cols, show="headings", style="Padawan.Treeview", selectmode="browse")
        titres = {
            "num": "#",
            "ssid": "Nom du réseau (SSID)",
            "signal": "Signal",
            "bande": "Bande",
            "canal": "Ch",
            "securite": "Sécurité",
            "lien": "Appareil / Lien",
            "bssid": "BSSID (MAC)",
        }
        # Largeurs calées sur la police Segoe UI 10 à 150 % DPI (texte + marge de cellule).
        largeurs = {
            "num": 46,
            "ssid": 248,
            "signal": 252,
            "bande": 92,
            "canal": 46,
            "securite": 182,
            "lien": 282,
            "bssid": 176,
        }
        ancres = {"num": "center", "canal": "center", "bande": "center"}
        for col in cols:
            self.table.heading(col, text=titres[col], command=lambda c=col: self.trier(c))
            self.table.column(col, width=largeurs[col], minwidth=36, anchor=ancres.get(col, "w"), stretch=(col in ("ssid", "lien")))

        self.table.tag_configure("fort", foreground=C["OK"])
        self.table.tag_configure("bon", foreground=C["TEXT"])
        self.table.tag_configure("moyen", foreground=C["WARN"])
        self.table.tag_configure("faible", foreground="#ff8fa3")
        self.table.tag_configure("ouvert", foreground=C["ACC2"])
        self.table.tag_configure("masque", foreground=C["DIM"])
        self.table.tag_configure("cousin", background=C["COUSIN_BG"], foreground=C["ACC_H"])
        self.table.tag_configure("connecte", background=C["CONN_BG"], foreground=C["OK"])

        sy = ttk.Scrollbar(zone_tree, orient="vertical", command=self.table.yview)
        sx = ttk.Scrollbar(zone_tree, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        zone_tree.rowconfigure(0, weight=1)
        zone_tree.columnconfigure(0, weight=1)

        self.table.bind("<<TreeviewSelect>>", self._selection_table)
        self.table.bind("<Motion>", self._survol_table)
        self.table.bind("<Leave>", self.bulle_dyn.cacher)

        # --- Panneau droit : Notebook 4 onglets ---
        cadre_droit = tk.Frame(self.centre, bg=C["BG"])
        self.centre.add(cadre_droit, stretch="always", minsize=460)

        self.onglets = ttk.Notebook(cadre_droit, style="Padawan.TNotebook")
        self.onglets.pack(fill="both", expand=True)

        # Onglet 1 : Radar
        self.page_radar = tk.Frame(self.onglets, bg=C["DEEP"])
        self.onglets.add(self.page_radar, text="📡 Radar")
        self.canvas_radar = tk.Canvas(self.page_radar, bg=C["DEEP"], highlightthickness=0)
        self.canvas_radar.pack(fill="both", expand=True)
        self.canvas_radar.bind("<Configure>", lambda _e: self.dessiner_radar())
        self.canvas_radar.bind("<Button-1>", self._clic_radar)
        self.canvas_radar.bind("<Motion>", self._survol_radar)
        self.canvas_radar.bind("<Leave>", self.bulle_dyn.cacher)

        # Onglet 2 : Canaux
        self.page_canaux = tk.Frame(self.onglets, bg=C["DEEP"])
        self.onglets.add(self.page_canaux, text="📊 Canaux")
        self.canvas_canaux = tk.Canvas(self.page_canaux, bg=C["DEEP"], highlightthickness=0)
        self.canvas_canaux.pack(fill="both", expand=True)
        self.canvas_canaux.bind("<Configure>", lambda _e: self.dessiner_canaux())
        self.canvas_canaux.bind("<Motion>", self._survol_canaux)
        self.canvas_canaux.bind("<Leave>", self.bulle_dyn.cacher)

        # Onglet 3 : Signal en direct
        self.page_signal = tk.Frame(self.onglets, bg=C["DEEP"])
        self.onglets.add(self.page_signal, text="📈 Signal")
        self._construire_onglet_signal()

        # Onglet 4 : Appareils LAN
        self.page_lan = tk.Frame(self.onglets, bg=C["DEEP"])
        self.onglets.add(self.page_lan, text="🖥️ Réseau LAN")
        self.onglets.bind("<<NotebookTabChanged>>", lambda _e: self.racine.after(30, self._ajuster_panneau))
        self._construire_onglet_lan()



        # Positionner la séparation pour que le tableau de gauche montre toutes ses colonnes.
        self.racine.after(120, self._ajuster_panneau)

    def _onglet_lan_actif(self) -> bool:
        try:
            return self.onglets.select() == str(self.page_lan)
        except Exception:
            return False

    def _ajuster_panneau(self) -> None:
        """Donne la largeur au tableau de gauche, sauf sur l'onglet Réseau LAN."""
        try:
            tot = self.centre.winfo_width()
            if tot <= 800:
                return
            if self._onglet_lan_actif():
                besoin_lan = sum(int(self.table_lan.column(c, "width")) for c in self.table_lan["columns"]) + 64
                pos = tot - besoin_lan
                # Le tableau Wi-Fi garde une largeur utilisable (défilement horizontal si besoin).
                pos = max(560, pos)
                pos = min(pos, tot - 520)
            else:
                besoin = self._largeur_colonnes_table() + 58
                # Priorité au tableau : toutes les colonnes visibles, les onglets compacts tiennent à droite.
                pos = min(besoin, tot - 470)
                pos = max(pos, besoin)
            self.centre.sash_place(0, int(pos), 0)
        except Exception:
            pass

    def _largeur_colonnes_table(self) -> int:
        total = 0
        for col in self.table["columns"]:
            total += int(self.table.column(col, "width"))
        return total

    def _construire_onglet_signal(self) -> None:
        barre = tk.Frame(self.page_signal, bg=C["PANEL"])
        barre.pack(fill="x", padx=8, pady=(8, 4))

        tk.Label(barre, text="Réseau suivi :", bg=C["PANEL"], fg=C["DIM"], font=(POLICE, 9, "bold")).pack(side="left", padx=(8, 4), pady=5)
        self.var_combo_sig = tk.StringVar()
        self.combo_sig = ttk.Combobox(barre, textvariable=self.var_combo_sig, state="readonly", width=26, style="Padawan.TCombobox")
        self.combo_sig.pack(side="left", padx=(0, 8), pady=5)
        self.combo_sig.bind("<<ComboboxSelected>>", self._changer_reseau_suivi)
        Bulle(self.combo_sig, "Choisis le réseau dont tu veux observer l'évolution du signal en temps réel.")

        self.btn_suivi = self._btn(
            barre, "▶ Suivre (5 s)", self.basculer_suivi_signal, primaire=True, padx=9, pady=3, taille=9,
            bulle="Lance un scan toutes les 5 secondes pour tester l'emplacement d'un répéteur ou d'un NodeMCU."
        )
        self.btn_suivi.pack(side="right", padx=8, pady=4)

        self.lbl_stats_sig = tk.Label(
            self.page_signal,
            text="Sélectionne un réseau pour suivre son signal en direct (repère NodeMCU : -70 dBm / 60 %).",
            bg=C["DEEP"],
            fg=C["ACC2"],
            font=(POLICE, 9),
            anchor="w",
            justify="left",
            wraplength=560,
            padx=12,
            pady=4,
        )
        self.lbl_stats_sig.pack(fill="x")

        self.canvas_signal = tk.Canvas(self.page_signal, bg=C["DEEP"], highlightthickness=0)
        self.canvas_signal.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.canvas_signal.bind("<Configure>", lambda _e: self.dessiner_courbe_signal())
        self.canvas_signal.bind("<Motion>", self._survol_courbe)
        self.canvas_signal.bind("<Leave>", self.bulle_dyn.cacher)

    def _construire_onglet_lan(self) -> None:
        barre = tk.Frame(self.page_lan, bg=C["PANEL"])
        barre.pack(fill="x", padx=8, pady=(8, 4))

        self.lbl_lan_titre = tk.Label(
            barre, text="Appareils sur ton réseau local", bg=C["PANEL"], fg=C["ACC"], font=(POLICE, 10, "bold")
        )
        self.lbl_lan_titre.pack(side="left", padx=8, pady=5)

        self.btn_lan_scan = self._btn(
            barre, "🔄 Actualiser", self.lancer_scan_lan, primaire=True, padx=9, pady=3, taille=9,
            bulle="Relit la table réseau locale (ARP), identifie les fabricants et détecte les pages web locales."
        )
        self.btn_lan_scan.pack(side="right", padx=(4, 8), pady=4)

        self.prog_lan = ttk.Progressbar(self.page_lan, mode="indeterminate", style="Padawan.Horizontal.TProgressbar")

        zone = tk.Frame(self.page_lan, bg=C["DEEP"])
        zone.pack(fill="both", expand=True, padx=8, pady=(2, 4))

        cols = ("ip", "hote", "fabricant", "role", "web")
        self.table_lan = ttk.Treeview(zone, columns=cols, show="headings", style="Padawan.Treeview", selectmode="browse")
        for c, t, w in [
            ("ip", "IP", 156),
            ("hote", "Nom / Hôte", 196),
            ("fabricant", "Fabricant (OUI)", 200),
            ("role", "Rôle", 236),
            ("web", "Web", 128),
        ]:
            self.table_lan.heading(c, text=t)
            self.table_lan.column(c, width=w, minwidth=50, anchor="w", stretch=(c in ("fabricant", "role")))

        sy = ttk.Scrollbar(zone, orient="vertical", command=self.table_lan.yview)
        self.table_lan.configure(yscrollcommand=sy.set)
        self.table_lan.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        zone.rowconfigure(0, weight=1)
        zone.columnconfigure(0, weight=1)

        self.table_lan.bind("<<TreeviewSelect>>", self._maj_boutons_lan)
        self.table_lan.bind("<Motion>", self._survol_lan)
        self.table_lan.bind("<Leave>", self.bulle_dyn.cacher)

        actions = tk.Frame(self.page_lan, bg=C["DEEP"])
        actions.pack(fill="x", padx=8, pady=(2, 8))

        self.btn_lan_copier = self._btn(
            actions, "📋 Copier l'IP", self.action_lan_copier, padx=9, pady=4, taille=9,
            bulle="Copie l'adresse IP de l'appareil sélectionné dans le presse-papiers."
        )
        self.btn_lan_copier.pack(side="left", padx=(0, 6))

        self.btn_lan_ping = self._btn(
            actions, "⚡ Pinger", self.action_lan_ping, padx=9, pady=4, taille=9,
            bulle="Lance un test ping vers cet appareil local."
        )
        self.btn_lan_ping.pack(side="left", padx=(0, 6))

        self.btn_lan_web = self._btn(
            actions, "🌐 Ouvrir dans le navigateur", self.action_lan_web, padx=9, pady=4, taille=9,
            bulle="Ouvre la page web locale de l'appareil (routeur, Raspberry Pi, Node-RED, ESP…) si un port web a répondu."
        )
        self.btn_lan_web.pack(side="left")
        self.btn_lan_web.configure(state="disabled")

    def _construire_detail(self) -> None:
        self.bas = tk.Frame(self.racine, bg=C["PANEL"], highlightbackground=C["LINE"], highlightthickness=1)
        self.bas.pack(side="bottom", fill="x", padx=16, pady=(2, 2))
        self.bas.columnconfigure(0, weight=3, uniform="bas")
        self.bas.columnconfigure(1, weight=7, uniform="bas")

        # Gauche : fiche identité du réseau
        gauche = tk.Frame(self.bas, bg=C["CARD"], padx=12, pady=8)
        gauche.grid(row=0, column=0, sticky="nsew", padx=(8, 4), pady=8)

        self.lbl_det_nom = tk.Label(
            gauche, text="Clique un réseau", bg=C["CARD"], fg=C["TEXT"], font=(POLICE, 12, "bold"), anchor="w"
        )
        self.lbl_det_nom.pack(fill="x")
        self.lbl_det_meta = tk.Label(
            gauche,
            text="Survole le tableau ou le radar pour un aperçu rapide.",
            bg=C["CARD"],
            fg=C["DIM"],
            font=(POLICE, 9),
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.lbl_det_meta.pack(fill="x", pady=(4, 0))

        # Droite : conseils + bouton Copier la fiche dans la ligne d'en-tête (zéro chevauchement)
        droite = tk.Frame(self.bas, bg=C["PANEL"])
        droite.grid(row=0, column=1, sticky="nsew", padx=(4, 8), pady=6)

        ent_c = tk.Frame(droite, bg=C["PANEL"])
        ent_c.pack(fill="x", padx=4, pady=(0, 4))
        tk.Label(ent_c, text="💡  Conseils pratiques", bg=C["PANEL"], fg=C["ACC2"], font=(POLICE, 11, "bold")).pack(side="left")
        self.btn_copier = self._btn(
            ent_c, "📋 Copier la fiche", self.copier_fiche, padx=10, pady=3, taille=9,
            bulle="Copie toutes les informations du réseau sélectionné (SSID, signal, canal, sécurité, BSSID et conseils)."
        )
        self.btn_copier.pack(side="right")

        self.cadre_conseils = tk.Frame(droite, bg=C["PANEL"])
        self.cadre_conseils.pack(fill="both", expand=True, padx=2)
        self.cadre_conseils.columnconfigure(0, weight=1, uniform="cons")
        self.cadre_conseils.columnconfigure(1, weight=1, uniform="cons")

    # ------------------------------------------------------------ bandeaux
    def _montrer_bandeau(self, texte: str, demo_bouton: bool, reel_bouton: bool) -> None:
        self.lbl_bandeau.configure(text=texte)
        self.btn_bandeau_demo.pack_forget()
        self.btn_bandeau_reel.pack_forget()
        self.lbl_bandeau.pack_forget()
        if reel_bouton:
            self.btn_bandeau_reel.pack(side="right", padx=(6, 10), pady=4)
        if demo_bouton:
            self.btn_bandeau_demo.pack(side="right", padx=(6, 10), pady=4)
        self.lbl_bandeau.pack(side="left", fill="x", expand=True)
        if not self.bandeau.winfo_ismapped():
            self.bandeau.pack(fill="x", padx=16, pady=(2, 2), before=self.centre)

    def _cacher_bandeau(self) -> None:
        if self.bandeau.winfo_ismapped():
            self.bandeau.pack_forget()

    # ------------------------------------------------------------ scans & threads
    def lancer_scan(self, demo: bool | None = None) -> None:
        if self.scan_en_cours:
            return
        if demo is not None:
            self.mode_demo = demo
        self.scan_en_cours = True
        self.btn_scan.configure(text="⏳ Scan…", state="disabled")
        self.btn_demo.configure(text="📡 Vrai scan" if self.mode_demo else "🧪 Démo")
        self.lbl_statut.configure(text="Mode Démo (EXEMPLE)…" if self.mode_demo else "Scan Wi-Fi réel en cours…")

        est_demo = self.mode_demo

        def travail() -> None:
            try:
                base = lire_reseau_local_base()
                if est_demo:
                    # Données fictives : le bandeau Démo ne montre pas l'IP réelle du PC.
                    base = {"ip_locale": "192.168.50.20", "passerelle": "192.168.50.1"}
                    time.sleep(0.25)
                    bornes = donnees_demo()
                    iface = {
                        "presente": True, "connecte": True, "etat": "connecté",
                        "nom_interface": "Wi-Fi", "description": "Carte Démo (EXEMPLE)",
                        "ssid": "Maison_Salon_5G", "bssid": "10:36:aa:11:22:31",
                        "signal": 94, "canal": 36, "bande": "5 GHz", "rx_mbps": "866", "tx_mbps": "866",
                    }
                    profils = {"Maison_Salon_5G", "Maison_24G", "Atelier_NodeMCU"}
                else:
                    bornes = scanner()
                    iface = lire_interface_wifi()
                    profils = lister_profils_wifi()
                self.file_msg.put(("scan_ok", (bornes, iface, profils, base, est_demo)))
            except ErreurScan as exc:
                iface = lire_interface_wifi()
                base = lire_reseau_local_base()
                self.file_msg.put(("scan_err", (str(exc), exc.genre, iface, base, est_demo)))
            except Exception as exc:
                self.file_msg.put(("scan_err", (f"Erreur inattendue : {exc}", "autre", parser_interfaces_netsh(""), lire_reseau_local_base(), est_demo)))

        threading.Thread(target=travail, daemon=True).start()

    def lancer_scan_lan(self) -> None:
        if self.lan_en_cours:
            return
        self.lan_en_cours = True
        self.btn_lan_scan.configure(text="⏳ Scan…", state="disabled")
        self.lbl_lan_titre.configure(text="Découverte douce du réseau local…")
        if not self.prog_lan.winfo_ismapped():
            self.prog_lan.pack(fill="x", padx=8, pady=(0, 4), before=self.table_lan.master)
        self.prog_lan.start(12)
        est_demo = self.mode_demo

        def travail() -> None:
            if est_demo:
                time.sleep(0.25)
                res = donnees_demo_lan()
            else:
                res = scanner_lan()
            self.file_msg.put(("lan_ok", (res, est_demo)))

        threading.Thread(target=travail, daemon=True).start()

    def lancer_ping(self, mode: str, ip_custom: str = "") -> None:
        if self.ping_en_cours:
            return
        if mode == "routeur":
            cible = self.reseau_base.get("passerelle", "") or ""
            if not cible:
                self.lbl_ping.configure(text="Ping routeur : passerelle introuvable", fg=C["WARN"])
                return
            etiq = f"routeur ({cible})"
        elif mode == "internet":
            cible = "1.1.1.1"
            etiq = "Internet (1.1.1.1)"
        else:
            cible = ip_custom
            etiq = ip_custom

        self.ping_en_cours = True
        self.lbl_ping.configure(text=f"Ping {etiq}…", fg=C["ACC"])
        self._dessiner_jauge_ping(None, en_cours=True)

        def travail() -> None:
            res = executer_ping(cible, nb=4)
            self.file_msg.put(("ping_ok", (etiq, res)))

        threading.Thread(target=travail, daemon=True).start()

    def _verifier_file(self) -> None:
        try:
            while True:
                genre, charge = self.file_msg.get_nowait()
                if genre == "scan_ok":
                    self._fin_scan_ok(*charge)
                elif genre == "scan_err":
                    self._fin_scan_err(*charge)
                elif genre == "lan_ok":
                    self._fin_lan_ok(*charge)
                elif genre == "ping_ok":
                    self._fin_ping_ok(*charge)
                elif genre == "conn_msg":
                    ok, msg = charge
                    self.lbl_statut.configure(text=msg)
                    if ok:
                        self.racine.after(1500, lambda: self.lancer_scan(demo=False))
        except queue.Empty:
            pass
        self.racine.after(80, self._verifier_file)

    def _fin_scan_ok(self, bornes: list[dict], iface: dict, profils: set[str], base: dict, est_demo: bool) -> None:
        self.scan_en_cours = False
        self.btn_scan.configure(text="🔍 Scanner", state="normal")
        self.bornes = bornes
        self.interface_wifi = iface
        self.profils_connus = profils
        self.reseau_base = base

        maintenant = time.time()
        for b in bornes:
            cle = self._cle(b)
            if b.get("signal", -1) >= 0:
                hist = self.historique_signal.setdefault(cle, [])
                hist.append((maintenant, int(b["signal"]), b.get("ssid", "")))
                if len(hist) > 120:
                    del hist[:-120]

        if est_demo:
            self._montrer_bandeau(
                "🧪 MODE DÉMO (EXEMPLE) — Données fictives pour tester l'interface (jamais mélangées à un vrai scan).",
                demo_bouton=False,
                reel_bouton=True,
            )
        else:
            self._cacher_bandeau()

        self._maj_barre_connexion()
        self.rafraichir()

        # Sélection initiale automatique (pratique pour --select ou 1re ouverture)
        if self.select_initial and self.lignes:
            cible = self.select_initial.lower()
            for l in self.lignes:
                if l.get("ssid", "").lower() == cible:
                    self.selectionner(l)
                    break
            self.select_initial = None
        elif self.selection_cle is None and self.lignes:
            self.selectionner(self.lignes[0])

        heure = time.strftime("%H:%M:%S")
        nb_fam = len({b["famille_id"] for b in bornes if b.get("famille_taille", 1) > 1})
        self.lbl_statut.configure(
            text=f"Mis à jour à {heure} · {len(bornes)} bornes visibles (zéro masquage) · {nb_fam} boîtier(s) multi-réseaux relié(s)."
        )
        self._programmer_auto()

    def _fin_scan_err(self, message: str, genre: str, iface: dict, base: dict, est_demo: bool) -> None:
        self.scan_en_cours = False
        self.btn_scan.configure(text="🔍 Scanner", state="normal")
        self.interface_wifi = iface
        self.reseau_base = base
        self._maj_barre_connexion()
        self._montrer_bandeau(
            f"ℹ  {message} — Tu peux essayer le mode Démo (EXEMPLE) pour voir l'interface.",
            demo_bouton=(genre == "sans_wifi"),
            reel_bouton=False,
        )
        self.lbl_statut.configure(text=message)
        self._programmer_auto()

    def _fin_lan_ok(self, appareils: list[dict], est_demo: bool) -> None:
        self.lan_en_cours = False
        self.prog_lan.stop()
        if self.prog_lan.winfo_ismapped():
            self.prog_lan.pack_forget()
        self.btn_lan_scan.configure(text="🔄 Actualiser", state="normal")
        self.appareils_lan = appareils
        self.id_vers_lan.clear()
        for item in self.table_lan.get_children():
            self.table_lan.delete(item)
        for a in appareils:
            ports = a.get("ports_web") or []
            web_txt = "🌐 " + ",".join(str(p) for p in ports) if ports else "—"
            iid = self.table_lan.insert(
                "", "end",
                values=(a["ip"], a["hote"], a["fabricant"], a["role"], web_txt),
            )
            self.id_vers_lan[iid] = a
        etiq = " (EXEMPLE)" if est_demo else ""
        self.lbl_lan_titre.configure(text=f"{len(appareils)} appareil(s) sur ton réseau local{etiq}")
        self._maj_boutons_lan()

    def _fin_ping_ok(self, etiq: str, res: dict) -> None:
        self.ping_en_cours = False
        self.dernier_ping = res
        verdict = res.get("verdict", "Aucune réponse")
        moy = res.get("moy_ms")
        perte = res.get("perte_pct", 100)
        if not res.get("ok"):
            fg = C["ERR"]
        elif perte > 0 or (moy is not None and moy >= 150):
            fg = C["ERR"]
        elif moy is not None and moy < 30:
            fg = C["OK"]
        elif moy is not None and moy < 80:
            fg = C["ACC"]
        else:
            fg = C["WARN"]
        self.lbl_ping.configure(text=f"{etiq} → {verdict}", fg=fg)
        self._dessiner_jauge_ping(res, en_cours=False)

    # ------------------------------------------------------------ connexion & ping
    def _maj_barre_connexion(self) -> None:
        ifc = self.interface_wifi
        ip = self.reseau_base.get("ip_locale", "")
        gw = self.reseau_base.get("passerelle", "")
        if ifc.get("connecte"):
            bits = [f"Wi-Fi connecté : {ifc.get('ssid', '?')}"]
            if ifc.get("signal", -1) >= 0:
                bits.append(f"{ifc['signal']} %")
            if ifc.get("canal") is not None:
                bits.append(f"canal {ifc['canal']} ({ifc.get('bande', '?')})")
            if ifc.get("rx_mbps"):
                bits.append(f"Rx {ifc['rx_mbps']} Mbps")
            if ip:
                bits.append(f"IP {ip}")
            if gw:
                bits.append(f"Routeur {gw}")
            self.lbl_conn.configure(text=" · ".join(bits), fg=C["OK"])
        elif ip:
            carte = ifc.get("description", "")
            etat_w = f"Wi-Fi prêt ({carte[:34]}, déconnecté)" if ifc.get("presente") else "Pas de Wi-Fi actif"
            txt = f"Ethernet actif · IP {ip}" + (f" · Routeur {gw}" if gw else "") + f" · {etat_w}"
            self.lbl_conn.configure(text=txt, fg=C["TEXT"])
        else:
            self.lbl_conn.configure(text="Aucune connexion réseau active détectée.", fg=C["WARN"])

        self.btn_disconnect.configure(state="normal" if (ifc.get("connecte") and not self.mode_demo) else "disabled")

    def _dessiner_jauge_ping(self, res: dict | None, en_cours: bool = False) -> None:
        cv = self.cv_jauge_ping
        cv.delete("all")
        w, h = 96, 14
        if en_cours:
            cv.create_rectangle(2, 2, w - 2, h - 2, fill="#1a3d52", outline="")
            cv.create_text(w / 2, h / 2, text="…", fill=C["ACC"], font=(POLICE, 8, "bold"))
            return
        if not res or not res.get("ok") or res.get("moy_ms") is None:
            cv.create_rectangle(2, 2, 18, h - 2, fill=C["ERR"], outline="")
            return
        moy = float(res["moy_ms"])
        perte = int(res.get("perte_pct", 0))
        # Qualité inversée : 0 ms = 100 % plein, 200 ms = 12 %
        frac = max(0.12, min(1.0, 1.0 - (moy / 200.0)))
        if perte > 0 or moy >= 150:
            col = C["ERR"]
        elif moy < 30:
            col = C["OK"]
        elif moy < 80:
            col = C["ACC"]
        else:
            col = C["WARN"]
        cv.create_rectangle(2, 2, max(8, int((w - 2) * frac)), h - 2, fill=col, outline="")

    def action_connecter(self) -> None:
        if self.mode_demo:
            messagebox.showinfo(APP, "Tu es en mode Démo (EXEMPLE). Reviens au vrai scan pour te connecter à un vrai Wi-Fi.")
            return
        sel = self._ligne_selectionnee()
        if not sel:
            messagebox.showinfo(APP, "Clique d'abord sur un réseau dans la liste à gauche.")
            return
        ssid = sel.get("ssid", "")
        if ssid == "(Réseau masqué)":
            messagebox.showinfo(APP, "Un réseau masqué ne diffuse pas son nom : Windows demande de saisir son nom dans le panneau Wi-Fi.")
            return
        if sel.get("securite", "").startswith("Ouvert"):
            if not messagebox.askyesno(
                APP,
                f"⚠ Le réseau « {ssid} » est OUVERT (sans mot de passe).\n\nVeux-tu vraiment ouvrir la connexion vers ce réseau ?",
            ):
                return
        elif self.interface_wifi.get("connecte") and self.interface_wifi.get("ssid") != ssid:
            if not messagebox.askyesno(
                APP,
                f"Tu es actuellement connecté à « {self.interface_wifi.get('ssid')} ».\nBasculer vers « {ssid} » ?",
            ):
                return

        self.lbl_statut.configure(text=f"Connexion vers « {ssid} »…")
        profils = set(self.profils_connus)

        def travail() -> None:
            ok, msg = connecter_wifi_windows(ssid, profils)
            self.file_msg.put(("conn_msg", (ok, msg)))

        threading.Thread(target=travail, daemon=True).start()

    def action_deconnecter(self) -> None:
        if self.mode_demo:
            return
        ssid = self.interface_wifi.get("ssid", "le Wi-Fi")
        if not messagebox.askyesno(APP, f"Déconnecter la carte Wi-Fi de « {ssid} » ?"):
            return
        self.lbl_statut.configure(text="Déconnexion du Wi-Fi…")

        def travail() -> None:
            ok, msg = deconnecter_wifi_windows()
            self.file_msg.put(("conn_msg", (ok, msg)))

        threading.Thread(target=travail, daemon=True).start()

    # ------------------------------------------------------------ auto / démo
    def _programmer_auto(self) -> None:
        if self.auto_job:
            try:
                self.racine.after_cancel(self.auto_job)
            except Exception:
                pass
            self.auto_job = None
        if self.suivi_signal_actif:
            self.auto_job = self.racine.after(5000, lambda: self.lancer_scan())
        elif self.auto_actif:
            self.auto_job = self.racine.after(10000, lambda: self.lancer_scan())

    def basculer_auto(self) -> None:
        self.auto_actif = not self.auto_actif
        self.btn_auto.configure(text="⏸ Auto (10 s)" if self.auto_actif else "▶ Auto")
        self._programmer_auto()

    def basculer_suivi_signal(self) -> None:
        self.suivi_signal_actif = not self.suivi_signal_actif
        self.btn_suivi.configure(text="⏸ Pause suivi" if self.suivi_signal_actif else "▶ Suivre (5 s)")
        if self.suivi_signal_actif:
            self.lancer_scan()
        self._programmer_auto()

    def basculer_demo(self) -> None:
        self.historique_signal.clear()
        self.selection_cle = None
        self.lancer_scan(demo=not self.mode_demo)
        self.racine.after(200, self.lancer_scan_lan)

    # ------------------------------------------------------------ tableau & tri
    def _cle(self, l: dict) -> str:
        return f"{l.get('ssid', '')}|{l.get('bssid', '')}"

    def rafraichir(self) -> None:
        # Toujours afficher TOUTES les bornes (zéro réseau caché !)
        self.lignes = list(self.bornes)
        self._trier_lignes()
        self._remplir_table()
        self._maj_combo_signal()
        self._maj_detail()
        self.dessiner_radar()
        self.dessiner_canaux()
        self.dessiner_courbe_signal()

    def _valeur_tri(self, l: dict, col: str):
        if col == "signal":
            return l.get("signal", -1)
        if col == "canal":
            return l.get("canal") if l.get("canal") is not None else -1
        if col == "ssid":
            return (l.get("ssid") == "(Réseau masqué)", l.get("ssid", "").lower())
        if col == "lien":
            return l.get("appareil_lien", "").lower()
        return str(l.get(col, "")).lower()

    def _trier_lignes(self) -> None:
        self.lignes.sort(key=lambda l: self._valeur_tri(l, self.tri_col), reverse=self.tri_desc)

    def trier(self, col: str) -> None:
        if col == "num":
            return
        if self.tri_col == col:
            self.tri_desc = not self.tri_desc
        else:
            self.tri_col = col
            self.tri_desc = col in ("signal", "canal")
        self.rafraichir()

    def _remplir_table(self) -> None:
        self.id_vers_ligne.clear()
        for item in self.table.get_children():
            self.table.delete(item)

        sel = self._ligne_selectionnee()
        fam_sel = sel.get("famille_id", "") if sel and sel.get("famille_taille", 1) > 1 else ""
        cle_sel = self._cle(sel) if sel else ""
        ssid_conn = self.interface_wifi.get("ssid", "") if self.interface_wifi.get("connecte") else ""

        iid_a_selectionner = None
        for idx, l in enumerate(self.lignes, start=1):
            p = l.get("signal", -1)
            sig_txt = f"{barre_signal(p, 4)} {p}% ({l.get('dbm', '?')})" if p >= 0 else "?"
            ssid = l.get("ssid", "")
            est_conn = bool(ssid_conn and ssid == ssid_conn)
            est_connu = ssid in self.profils_connus
            prefix = "● " if est_conn else ("✓ " if est_connu else "")
            ssid_aff = f"{prefix}{ssid}"

            tags = []
            cle = self._cle(l)
            if est_conn:
                tags.append("connecte")
            elif fam_sel and l.get("famille_id") == fam_sel and cle != cle_sel:
                tags.append("cousin")
            elif l.get("securite", "").startswith("Ouvert"):
                tags.append("ouvert")
            elif ssid == "(Réseau masqué)":
                tags.append("masque")
            elif p >= 80:
                tags.append("fort")
            elif p >= 60:
                tags.append("bon")
            elif p >= 40:
                tags.append("moyen")
            else:
                tags.append("faible")

            iid = self.table.insert(
                "",
                "end",
                values=(
                    idx,
                    ssid_aff,
                    sig_txt,
                    l.get("bande", "?"),
                    l.get("canal") if l.get("canal") is not None else "?",
                    l.get("securite", "?"),
                    l.get("appareil_lien", "—"),
                    l.get("bssid", ""),
                ),
                tags=tuple(tags),
            )
            self.id_vers_ligne[iid] = l
            if cle == cle_sel:
                iid_a_selectionner = iid

        if iid_a_selectionner:
            self.table.selection_set(iid_a_selectionner)
            self.table.see(iid_a_selectionner)

        nb_masq = sum(1 for l in self.lignes if l.get("ssid") == "(Réseau masqué)")
        etiq = " · EXEMPLE" if self.mode_demo else ""
        self.lbl_compte.configure(
            text=f"{len(self.lignes)} bornes ({nb_masq} masquées — tout visible){etiq}"
        )

    def _ligne_selectionnee(self) -> dict | None:
        if not self.selection_cle:
            return None
        for l in self.lignes:
            if self._cle(l) == self.selection_cle:
                return l
        return None

    def _selection_table(self, _e=None) -> None:
        sels = self.table.selection()
        if not sels:
            return
        l = self.id_vers_ligne.get(sels[0])
        if l is not None:
            nouvelle = self._cle(l)
            if nouvelle != self.selection_cle:
                self.selection_cle = nouvelle
                self.cle_signal_suivie = nouvelle
                self._remplir_table()
                self._maj_combo_signal()
                self._maj_detail()
                self.dessiner_radar()
                self.dessiner_courbe_signal()

    def selectionner(self, l: dict) -> None:
        self.selection_cle = self._cle(l)
        self.cle_signal_suivie = self.selection_cle
        self._remplir_table()
        self._maj_combo_signal()
        self._maj_detail()
        self.dessiner_radar()
        self.dessiner_courbe_signal()

    # ------------------------------------------------------------ détail & conseils
    def _maj_detail(self) -> None:
        for w in self.cadre_conseils.winfo_children():
            w.destroy()

        sel = self._ligne_selectionnee()
        if sel is None:
            self.lbl_det_nom.configure(text="Clique un réseau", fg=C["TEXT"])
            self.lbl_det_meta.configure(text="Survole le tableau ou le radar pour des explications en direct.")
            return

        q_nom, q_col = qualite_signal(sel.get("signal", -1))
        self.lbl_det_nom.configure(text=f"{sel.get('ssid', '?')}  ·  {q_nom}", fg=q_col)

        infos = [
            f"Signal : {sel.get('signal', '?')} % ({sel.get('dbm', '?')}) · {sel.get('bande', '?')} · Canal {sel.get('canal') or '?'}",
            f"Sécurité : {sel.get('securite', '?')} · BSSID : {sel.get('bssid') or '?'}",
        ]
        if sel.get("fabricant"):
            infos.append(f"Matériel : {sel['fabricant']}")
        if sel.get("famille_taille", 1) > 1:
            fam_nom = sel.get("famille_nom") or "même boîtier"
            infos.append(f"Boîtier partagé ({fam_nom}) : {sel['famille_taille']} bornes liées")
        if sel.get("ssid") in self.profils_connus:
            infos.append("Profil Windows : déjà enregistré (connexion directe)")
        self.lbl_det_meta.configure(text="\n".join(infos))

        liste = conseils(sel, self.bornes)
        for i, texte in enumerate(liste):
            r, c = divmod(i, 2)
            bg = C["AMBER_BG"] if texte.startswith("⚠") else C["CARD"]
            fg = C["ACC2"] if texte.startswith("⚠") else C["TEXT"]
            carte = tk.Frame(self.cadre_conseils, bg=bg, padx=9, pady=6)
            carte.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
            lbl = tk.Label(carte, text=texte, bg=bg, fg=fg, font=(POLICE, 9), justify="left", anchor="nw", wraplength=410)
            lbl.pack(fill="both", expand=True)
            carte.bind("<Configure>", lambda e, l_=lbl: l_.configure(wraplength=max(180, e.width - 18)))

    def copier_fiche(self) -> None:
        sel = self._ligne_selectionnee()
        if not sel:
            return
        lignes = [
            f"Réseau : {sel.get('ssid', '')}",
            f"Signal : {sel.get('signal', '?')} % ({sel.get('dbm', '?')})",
            f"Bande / Canal : {sel.get('bande', '?')} / canal {sel.get('canal') or '?'}",
            f"Sécurité : {sel.get('securite', '?')}",
            f"BSSID : {sel.get('bssid', '')}",
            f"Fabricant / Lien : {sel.get('fabricant') or sel.get('appareil_lien', '')}",
            "Conseils :",
            *[f"- {c}" for c in conseils(sel, self.bornes)],
        ]
        self.racine.clipboard_clear()
        self.racine.clipboard_append("\n".join(lignes))
        self.lbl_statut.configure(text=f"Fiche de « {sel.get('ssid', '')} » copiée dans le presse-papiers.")

    def exporter_csv(self) -> None:
        if not self.lignes:
            return
        chemin = filedialog.asksaveasfilename(
            title="Enregistrer le scan Wi-Fi en CSV",
            defaultextension=".csv",
            initialfile=f"scan_wifi_{time.strftime('%Y%m%d_%H%M%S')}.csv",
            filetypes=[("Fichier CSV (Excel)", "*.csv"), ("Tous les fichiers", "*.*")],
        )
        if not chemin:
            return
        try:
            with open(chemin, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["SSID", "Signal %", "dBm", "Bande", "Canal", "Sécurité", "Appareil / Lien", "Fabricant", "BSSID"])
                for l in self.lignes:
                    w.writerow([
                        l.get("ssid", ""), l.get("signal", ""), l.get("dbm", ""),
                        l.get("bande", ""), l.get("canal") or "", l.get("securite", ""),
                        l.get("appareil_lien", ""), l.get("fabricant", ""), l.get("bssid", ""),
                    ])
            self.lbl_statut.configure(text=f"CSV enregistré : {chemin}")
        except OSError as exc:
            messagebox.showerror(APP, f"Impossible d'enregistrer le CSV : {exc}")

    # ------------------------------------------------------------ Radar (anti-chevauchement + liens cousins)
    def _couleur_bande(self, bande: str) -> str:
        return {"2,4 GHz": C["BANDE24"], "5 GHz": C["BANDE5"], "6 GHz": C["BANDE6"]}.get(bande, C["DIM"])

    def dessiner_radar(self) -> None:
        cv = self.canvas_radar
        cv.delete("fond")
        cv.delete("liens")
        cv.delete("points")
        cv.delete("halo")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 60 or h < 60:
            return

        legende_h = 62
        cx, cy = w / 2, (h - legende_h) / 2 + 10
        rayon = max(50, min(w / 2 - 36, (h - legende_h) / 2 - 34))
        self._radar_geo = (cx, cy, rayon)

        for i, frac in enumerate([1.0, 0.75, 0.5, 0.25]):
            rr = rayon * frac
            cv.create_oval(
                cx - rr, cy - rr, cx + rr, cy + rr,
                outline="#1f5f5a" if i % 2 == 0 else "#18464a",
                width=2 if i == 0 else 1,
                tags="fond",
            )
        cv.create_line(cx - rayon, cy, cx + rayon, cy, fill="#18464a", tags="fond")
        cv.create_line(cx, cy - rayon, cx, cy + rayon, fill="#18464a", tags="fond")
        cv.create_text(cx + 6, cy - rayon * 0.25 - 7, text="fort", fill="#3d8f88", anchor="w", font=(POLICE, 8), tags="fond")
        cv.create_text(cx + 6, cy - rayon * 0.50 - 7, text="moyen", fill="#3d8f88", anchor="w", font=(POLICE, 8), tags="fond")
        cv.create_text(cx + 6, cy - rayon + 10, text="faible", fill="#3d8f88", anchor="w", font=(POLICE, 8), tags="fond")

        # Centre = ce PC
        cv.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, fill=C["ACC"], outline="", tags="fond")
        cv.create_text(cx, cy + 16, text="toi", fill=C["ACC"], font=(POLICE, 8, "bold"), tags="fond")

        # Légende en bas
        y0 = h - legende_h + 8
        x = 14
        for col, txt in [(C["BANDE24"], "2,4 GHz"), (C["BANDE5"], "5 GHz"), (C["BANDE6"], "6 GHz")]:
            cv.create_oval(x, y0, x + 12, y0 + 12, fill=col, outline="", tags="fond")
            cv.create_text(x + 18, y0 + 6, text=txt, fill=C["TEXT"], anchor="w", font=(POLICE, 9), tags="fond")
            x += 86
        cv.create_text(
            14, y0 + 28,
            text="N° = ligne du tableau · pointillé = même boîtier · survole une bulle pour les détails",
            fill=C["DIM"], anchor="w", font=(POLICE, 9), tags="fond",
        )
        if self.mode_demo:
            cv.create_text(w - 14, 16, text="🧪 EXEMPLE (démo)", fill=C["ACC2"], anchor="e", font=(POLICE, 10, "bold"), tags="fond")

        if not self.lignes:
            self.points_radar = []
            return

        # Placement initial puis répulsion anti-chevauchement déterministe
        n = len(self.lignes)
        ordre = sorted(range(n), key=lambda i: (self.lignes[i].get("ssid", "").lower(), self.lignes[i].get("bssid", "")))
        angles = {i: -90.0 + 360.0 * k / max(n, 1) + 12.0 for k, i in enumerate(ordre)}

        brut: list[tuple[float, float]] = []
        for idx, l in enumerate(self.lignes):
            ang = math.radians(angles[idx])
            p = max(0, l.get("signal", 0))
            dist = rayon * (0.28 + 0.66 * (1.0 - p / 100.0))
            brut.append((cx + dist * math.cos(ang), cy + dist * math.sin(ang)))

        taille = 12
        positions = repousser_points_radar(
            brut, cx, cy, rayon_min=28.0, rayon_max=max(36.0, rayon - taille - 4), dist_min=taille * 2 + 6, iterations=60
        )

        self.points_radar = [(positions[i][0], positions[i][1], self.lignes[i], i + 1) for i in range(n)]

        sel = self._ligne_selectionnee()
        cle_sel = self._cle(sel) if sel else ""
        fam_sel = sel.get("famille_id", "") if sel and sel.get("famille_taille", 1) > 1 else ""

        # Traits pointillés entre la bulle sélectionnée et ses cousins du même boîtier
        pt_sel = next(((x, y, l, num) for x, y, l, num in self.points_radar if self._cle(l) == cle_sel), None)
        if pt_sel and fam_sel:
            sx, sy, _sl, _snum = pt_sel
            for x, y, l, _num in self.points_radar:
                if l.get("famille_id") == fam_sel and self._cle(l) != cle_sel:
                    cv.create_line(sx, sy, x, y, fill=C["ACC2"], width=2, dash=(4, 4), tags="liens")
                    cv.create_oval(
                        x - taille - 5, y - taille - 5, x + taille + 5, y + taille + 5,
                        outline=C["ACC2"], width=2, dash=(3, 3), tags="liens",
                    )

        # Dessiner les bulles
        for x, y, l, num in self.points_radar:
            col = self._couleur_bande(l.get("bande", ""))
            est_sel = self._cle(l) == cle_sel
            if est_sel:
                cv.create_oval(
                    x - taille - 5, y - taille - 5, x + taille + 5, y + taille + 5,
                    outline="#ffffff", width=2, tags="points",
                )
            cv.create_oval(
                x - taille, y - taille, x + taille, y + taille,
                fill=col, outline=C["DEEP"], width=2, tags="points",
            )
            cv.create_text(x, y, text=str(num), fill="#06121f", font=(POLICE, 8, "bold"), tags="points")
            if l.get("securite", "").startswith("Ouvert"):
                cv.create_text(x + taille + 3, y - taille - 1, text="⚠", fill=C["WARN"], font=(POLICE, 9, "bold"), tags="points")

        if pt_sel:
            _, _, sl, snum = pt_sel
            extra = f" · 🔗 {sl['famille_taille']} bornes liées" if fam_sel else ""
            cv.create_text(
                14, 16, text=f"n° {snum} · {sl.get('ssid', '')}{extra}",
                fill="#ffffff", anchor="w", font=(POLICE, 11, "bold"), tags="points",
            )

    def _clic_radar(self, e) -> None:
        meilleur, dmin = None, 24 ** 2
        for x, y, l, _num in self.points_radar:
            d = (e.x - x) ** 2 + (e.y - y) ** 2
            if d < dmin:
                meilleur, dmin = l, d
        if meilleur is not None:
            self.selectionner(meilleur)

    def _animer(self) -> None:
        self.phase_anim = (self.phase_anim + 0.14) % (2 * math.pi)
        # 1. Pulsation douce du voyant de connexion
        try:
            self.cv_voyant.delete("all")
            if self.interface_wifi.get("connecte"):
                col, halo = C["OK"], "#1e5c3e"
            elif self.reseau_base.get("ip_locale"):
                col, halo = C["ACC"], "#1a4d52"
            else:
                col, halo = C["WARN"], "#5c4114"
            r_halo = 6.5 + 2.2 * math.sin(self.phase_anim)
            self.cv_voyant.create_oval(10 - r_halo, 10 - r_halo, 10 + r_halo, 10 + r_halo, fill=halo, outline="")
            self.cv_voyant.create_oval(5, 5, 15, 15, fill=col, outline="")
        except Exception:
            pass

        # 2. Balayage radar pendant le scan + halo doux sur la bulle sélectionnée
        cv = self.canvas_radar
        cv.delete("balayage")
        cv.delete("halo")
        if hasattr(self, "_radar_geo"):
            if self.scan_en_cours:
                cx, cy, rayon = self._radar_geo
                self.angle_balayage = (self.angle_balayage + 5) % 360
                for k in range(8):
                    a0 = self.angle_balayage - k * 3.5
                    teinte = ["#1d6f68", "#195f5a", "#16524d", "#134642", "#113b38", "#0e312f", "#0c2827", "#0b2020"][k]
                    cv.create_arc(
                        cx - rayon, cy - rayon, cx + rayon, cy + rayon,
                        start=-(a0 + 3.5), extent=3.5, fill=teinte, outline="", tags="balayage",
                    )
                a = math.radians(-self.angle_balayage)
                cv.create_line(cx, cy, cx + rayon * math.cos(a), cy + rayon * math.sin(a), fill=C["ACC_H"], width=2, tags="balayage")
            elif self.selection_cle:
                for x, y, l, _num in self.points_radar:
                    if self._cle(l) == self.selection_cle:
                        rr = 17 + 3.0 * (0.5 + 0.5 * math.sin(self.phase_anim))
                        cv.create_oval(x - rr, y - rr, x + rr, y + rr, outline=C["ACC_H"], width=1.5, tags="halo")
                        break
            cv.tag_raise("liens")
            cv.tag_raise("points")

        self.racine.after(55, self._animer)

    # ------------------------------------------------------------ Canaux 2,4 / 5 GHz
    def dessiner_canaux(self) -> None:
        cv = self.canvas_canaux
        cv.delete("all")
        self.zones_canaux = []
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 80 or h < 80:
            return

        if not self.bornes:
            cv.create_text(w / 2, h / 2, text="Lance un scan pour voir l'occupation des canaux.", fill=C["DIM"], font=(POLICE, 10))
            return

        meilleur, charge, explication = recommander_canal_24(self.bornes)
        cv.create_text(14, 10, text="Canaux 2,4 GHz (1 à 13)", fill=C["ACC"], anchor="nw", font=(POLICE, 11, "bold"))
        if self.mode_demo:
            cv.create_text(w - 14, 12, text="🧪 EXEMPLE", fill=C["ACC2"], anchor="ne", font=(POLICE, 9, "bold"))
        cv.create_text(14, 38, text=explication, fill=C["ACC2"], anchor="nw", font=(POLICE, 9), width=w - 28)

        # Zone barres 2,4 GHz
        top_24 = 90
        bot_24 = int(h * 0.52)
        bar_h = max(60, bot_24 - top_24)
        max_val = max(1.5, max(charge.values()) if charge else 1.5)
        marge_g, marge_d = 18, 18
        pas = (w - marge_g - marge_d) / 13.0

        par_canal_24: dict[int, list[dict]] = {c: [] for c in range(1, 14)}
        for b in self.bornes:
            if b.get("bande") == "2,4 GHz" and b.get("canal") in par_canal_24:
                par_canal_24[int(b["canal"])].append(b)

        for idx, c in enumerate(range(1, 14)):
            val = charge[c]
            x0 = marge_g + idx * pas + 3
            x1 = marge_g + (idx + 1) * pas - 3
            bh = max(6, int((val / max_val) * (bar_h - 24)))
            y0 = bot_24 - bh
            col = C["OK"] if val < 0.8 else (C["WARN"] if val < 2.0 else C["ERR"])
            if c == meilleur:
                cv.create_rectangle(x0 - 2, top_24 - 2, x1 + 2, bot_24 + 2, outline=C["ACC2"], width=2)
                cv.create_text((x0 + x1) / 2, top_24 - 10, text="★", fill=C["ACC2"], font=(POLICE, 10, "bold"))
            cv.create_rectangle(x0, y0, x1, bot_24, fill=col, outline="")
            cv.create_text((x0 + x1) / 2, bot_24 + 12, text=str(c), fill=C["TEXT"] if c in (1, 6, 11) else C["DIM"],
                           font=(POLICE, 9, "bold" if c in (1, 6, 11) else "normal"))
            nb_c = len(par_canal_24[c])
            if nb_c > 0:
                cv.create_text((x0 + x1) / 2, y0 - 8, text=str(nb_c), fill=C["TEXT"], font=(POLICE, 8, "bold"))

            noms = [f"• {b['ssid']} ({b['signal']}%)" for b in par_canal_24[c][:8]]
            if len(par_canal_24[c]) > 8:
                noms.append(f"… +{len(par_canal_24[c]) - 8} autre(s)")
            tip = (
                f"Canal {c} (2,4 GHz)" + (" ★ CONSEILLÉ" if c == meilleur else "")
                + f"\nCharge estimée : {val:.2f} · {nb_c} borne(s) directe(s)\n"
                + ("\n".join(noms) if noms else "Aucune borne directement sur ce canal.")
            )
            self.zones_canaux.append((x0, top_24, x1, bot_24 + 20, tip))

        # Section 5 GHz en bas
        y_sep = bot_24 + 36
        cv.create_line(14, y_sep, w - 14, y_sep, fill=C["LINE"])
        cv.create_text(14, y_sep + 10, text="Canaux 5 GHz détectés", fill=C["ACC2"], anchor="nw", font=(POLICE, 10, "bold"))

        par_5: dict[int, list[dict]] = {}
        for b in self.bornes:
            if b.get("bande") == "5 GHz" and b.get("canal") is not None:
                par_5.setdefault(int(b["canal"]), []).append(b)

        if not par_5:
            cv.create_text(
                14, y_sep + 38,
                text="Aucun réseau 5 GHz capté actuellement (une clé USB Wi-Fi 2,4 GHz seule comme la D-Link DWA-125 ne voit que le 2,4 GHz).",
                fill=C["DIM"], anchor="nw", font=(POLICE, 9), width=w - 28,
            )
        else:
            canaux5 = sorted(par_5.keys())
            top_5 = y_sep + 36
            bot_5 = h - 30
            h5 = max(36, bot_5 - top_5)
            max5 = max(len(v) for v in par_5.values())
            pas5 = min(70.0, (w - 36) / max(1, len(canaux5)))
            for idx, c in enumerate(canaux5):
                x0 = 18 + idx * pas5 + 4
                x1 = 18 + (idx + 1) * pas5 - 4
                nb = len(par_5[c])
                bh = max(10, int((nb / max5) * (h5 - 16)))
                y0 = bot_5 - bh
                cv.create_rectangle(x0, y0, x1, bot_5, fill=C["BANDE5"], outline="")
                cv.create_text((x0 + x1) / 2, y0 - 8, text=str(nb), fill=C["TEXT"], font=(POLICE, 8, "bold"))
                cv.create_text((x0 + x1) / 2, bot_5 + 12, text=str(c), fill=C["TEXT"], font=(POLICE, 9, "bold"))
                noms = [f"• {b['ssid']} ({b['signal']}%)" for b in par_5[c][:8]]
                tip = f"Canal {c} (5 GHz)\n{nb} borne(s) :\n" + "\n".join(noms)
                self.zones_canaux.append((x0, top_5, x1, bot_5 + 20, tip))

    # ------------------------------------------------------------ Courbe Signal en direct
    def _maj_combo_signal(self) -> None:
        valeurs = [f"{l.get('ssid', '')} [{l.get('bssid', '')[-8:]}]" for l in self.lignes]
        self.combo_sig["values"] = valeurs
        if not self.lignes:
            return
        cle_cible = self.cle_signal_suivie or self.selection_cle or self._cle(self.lignes[0])
        for idx, l in enumerate(self.lignes):
            if self._cle(l) == cle_cible:
                self.cle_signal_suivie = cle_cible
                self.var_combo_sig.set(valeurs[idx])
                return
        self.cle_signal_suivie = self._cle(self.lignes[0])
        self.var_combo_sig.set(valeurs[0])

    def _changer_reseau_suivi(self, _e=None) -> None:
        idx = self.combo_sig.current()
        if 0 <= idx < len(self.lignes):
            self.cle_signal_suivie = self._cle(self.lignes[idx])
            self.dessiner_courbe_signal()

    def dessiner_courbe_signal(self) -> None:
        cv = self.canvas_signal
        cv.delete("all")
        self.points_courbe = []
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 100 or h < 100:
            return

        cle = self.cle_signal_suivie or self.selection_cle
        hist = list(self.historique_signal.get(cle or "", []))

        # En mode démo, générer une petite série d'exemple si un seul point existe
        if self.mode_demo and len(hist) <= 1 and cle:
            base_sig = hist[0][1] if hist else 76
            nom = hist[0][2] if hist else "Atelier_NodeMCU"
            now = time.time()
            deltas = [-3, -1, 0, 2, 1, -2, 0, 1, 2, 0]
            hist = [(now - (len(deltas) - i) * 5, max(5, min(100, base_sig + d)), nom) for i, d in enumerate(deltas)]

        if not hist:
            cv.create_text(w / 2, h / 2, text="Clique un réseau puis appuie sur « ▶ Suivre (5 s) » pour tracer sa courbe en direct.",
                           fill=C["DIM"], font=(POLICE, 10), width=w - 40, justify="center")
            return

        vals = [p for _, p, _ in hist]
        actuel, vmin, vmax = vals[-1], min(vals), max(vals)
        moy = sum(vals) / len(vals)
        ecart = vmax - vmin
        stab = "Très stable" if ecart <= 6 else ("Correcte" if ecart <= 15 else "Variable")
        etiq_demo = "  [EXEMPLE]" if self.mode_demo else ""
        self.lbl_stats_sig.configure(
            text=f"Actuel : {actuel}% ({dbm_estime(actuel)}) · Min : {vmin}% · Moy : {moy:.0f}% · Max : {vmax}% · Stabilité : {stab}{etiq_demo}"
        )

        mg, md, mt, mb = 44, 72, 24, 34
        gw, gh = max(40, w - mg - md), max(40, h - mt - mb)

        # Grille horizontale 0..100 % + dBm à droite
        for pct in (0, 25, 50, 75, 100):
            y = mt + gh * (1.0 - pct / 100.0)
            cv.create_line(mg, y, mg + gw, y, fill="#192a47")
            cv.create_text(mg - 8, y, text=f"{pct}%", fill=C["DIM"], anchor="e", font=(POLICE, 8))
            cv.create_text(mg + gw + 8, y, text=dbm_estime(pct), fill=C["DIM"], anchor="w", font=(POLICE, 8))

        n = len(hist)
        coords: list[tuple[float, float]] = []
        for i, (ts, pct, ssid) in enumerate(hist):
            x = mg + (gw / 2 if n == 1 else gw * i / (n - 1))
            y = mt + gh * (1.0 - pct / 100.0)
            coords.append((x, y))
            heure = time.strftime("%H:%M:%S", time.localtime(ts))
            self.points_courbe.append((x, y, f"{ssid}\nHeure : {heure}\nSignal : {pct} % ({dbm_estime(pct)})"))

        # Aire remplie + ligne repère NodeMCU / ESP (-70 dBm = 60 %) + courbe
        if len(coords) >= 2:
            poly = [mg, mt + gh]
            for x, y in coords:
                poly.extend([x, y])
            poly.extend([coords[-1][0], mt + gh])
            cv.create_polygon(poly, fill="#123842", outline="")

        y_esp = mt + gh * (1.0 - 0.60)
        cv.create_line(mg, y_esp, mg + gw, y_esp, fill=C["ACC2"], dash=(5, 4), width=1.5)
        cv.create_text(mg + 6, y_esp - 8, text="Repère confortable NodeMCU / ESP (-70 dBm / 60 %)",
                       fill=C["ACC2"], anchor="w", font=(POLICE, 8, "bold"))

        if len(coords) >= 2:
            plat = [v for pt in coords for v in pt]
            cv.create_line(plat, fill=C["ACC"], width=2.5, smooth=False)

        for x, y in coords:
            cv.create_oval(x - 4, y - 4, x + 4, y + 4, fill=C["ACC_H"], outline=C["DEEP"], width=1.5)

        if self.mode_demo:
            cv.create_text(w - 14, 12, text="🧪 EXEMPLE", fill=C["ACC2"], anchor="e", font=(POLICE, 9, "bold"))

    # ------------------------------------------------------------ Actions LAN
    def _lan_selectionne(self) -> dict | None:
        sels = self.table_lan.selection()
        return self.id_vers_lan.get(sels[0]) if sels else None

    def _maj_boutons_lan(self, _e=None) -> None:
        sel = self._lan_selectionne()
        a_url = bool(sel and sel.get("url"))
        self.btn_lan_web.configure(state="normal" if a_url else "disabled")

    def action_lan_copier(self) -> None:
        sel = self._lan_selectionne()
        if not sel:
            return
        self.racine.clipboard_clear()
        self.racine.clipboard_append(sel["ip"])
        self.lbl_statut.configure(text=f"Adresse IP {sel['ip']} copiée dans le presse-papiers.")

    def action_lan_ping(self) -> None:
        sel = self._lan_selectionne()
        if sel:
            self.lancer_ping("custom", ip_custom=sel["ip"])

    def action_lan_web(self) -> None:
        sel = self._lan_selectionne()
        if sel and sel.get("url"):
            webbrowser.open(sel["url"])

    # ------------------------------------------------------------ Survols (infobulles partout !)
    def _survol_table(self, e) -> None:
        region = self.table.identify_region(e.x, e.y)
        if region == "heading":
            col_id = self.table.identify_column(e.x)
            try:
                idx = int(col_id.replace("#", "")) - 1
                col_nom = self.table["columns"][idx]
                self.bulle_dyn.montrer(e.x_root, e.y_root, AIDE_COLONNES.get(col_nom, ""))
            except Exception:
                self.bulle_dyn.cacher()
            return
        if region == "cell":
            iid = self.table.identify_row(e.y)
            l = self.id_vers_ligne.get(iid)
            if l:
                q_nom, _ = qualite_signal(l.get("signal", -1))
                profil = "Enregistré dans Windows" if l.get("ssid") in self.profils_connus else "Non enregistré"
                lignes = [
                    f"{l.get('ssid', '?')}  ({q_nom})",
                    f"Signal : {l.get('signal', '?')} % ({l.get('dbm', '?')}) · {l.get('bande', '?')} · Canal {l.get('canal') or '?'}",
                    f"Sécurité : {l.get('securite', '?')} · Profil : {profil}",
                    f"Fabricant / Lien : {l.get('fabricant') or l.get('appareil_lien', '—')}",
                    f"BSSID : {l.get('bssid') or '?'}",
                ]
                if l.get("famille_taille", 1) > 1:
                    lignes.append(f"🔗 Même boîtier : {l['famille_taille']} bornes liées (clique pour les relier sur le radar)")
                self.bulle_dyn.montrer(e.x_root, e.y_root, "\n".join(lignes))
                return
        self.bulle_dyn.cacher()

    def _survol_radar(self, e) -> None:
        meilleur, dmin = None, 22 ** 2
        for x, y, l, num in self.points_radar:
            d = (e.x - x) ** 2 + (e.y - y) ** 2
            if d < dmin:
                meilleur, dmin = (l, num), d
        if meilleur is not None:
            l, num = meilleur
            tip = (
                f"n° {num} · {l.get('ssid', '?')}\n"
                f"Signal : {l.get('signal', '?')} % ({l.get('dbm', '?')}) · Canal {l.get('canal') or '?'} ({l.get('bande', '?')})\n"
                f"Sécurité : {l.get('securite', '?')} · {l.get('appareil_lien', '—')}\n"
                "Clique pour voir les conseils et relier ses bornes voisines."
            )
            self.bulle_dyn.montrer(e.x_root, e.y_root, tip)
        else:
            self.bulle_dyn.cacher()

    def _survol_canaux(self, e) -> None:
        for x0, y0, x1, y1, tip in self.zones_canaux:
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                self.bulle_dyn.montrer(e.x_root, e.y_root, tip)
                return
        self.bulle_dyn.cacher()

    def _survol_courbe(self, e) -> None:
        meilleur, dmin = None, 20 ** 2
        for x, y, tip in self.points_courbe:
            d = (e.x - x) ** 2 + (e.y - y) ** 2
            if d < dmin:
                meilleur, dmin = tip, d
        if meilleur:
            self.bulle_dyn.montrer(e.x_root, e.y_root, meilleur)
        else:
            self.bulle_dyn.cacher()

    def _survol_lan(self, e) -> None:
        iid = self.table_lan.identify_row(e.y)
        a = self.id_vers_lan.get(iid)
        if a:
            ports = ", ".join(str(p) for p in a.get("ports_web", [])) or "Aucun port web détecté"
            tip = (
                f"IP : {a['ip']} · Hôte : {a['hote']}\n"
                f"MAC : {a['mac']}\n"
                f"Fabricant : {a['fabricant']}\n"
                f"Rôle probable : {a['role']}\n"
                f"Pages web locales : {ports}"
            )
            self.bulle_dyn.montrer(e.x_root, e.y_root, tip)
        else:
            self.bulle_dyn.cacher()

    # ------------------------------------------------------------ Aide (F1)
    def ouvrir_aide(self) -> None:
        if self.fen_aide and self.fen_aide.winfo_exists():
            self.fen_aide.lift()
            return
        fen = tk.Toplevel(self.racine)
        self.fen_aide = fen
        fen.title(f"Aide — {APP} {VERSION}")
        fen.configure(bg=C["BG"])
        fen.geometry("760x620")

        tk.Label(fen, text=f"❓  Guide rapide — {APP} {VERSION}", bg=C["BG"], fg=C["ACC"],
                 font=(POLICE, 14, "bold"), anchor="w", padx=18, pady=12).pack(fill="x")

        sections = [
            ("1. Pourquoi certains réseaux s'appellent « (Réseau masqué) » ?",
             "Rien n'est caché dans ce programme : toutes les bornes restent visibles ! "
             "Les routeurs modernes (Helix, Vidéotron, Fizz, répéteurs mesh) créent plusieurs sous-réseaux cachés "
             "(box TV, lien mesh, objets connectés) depuis le même boîtier. Quand tu cliques un réseau, "
             "Radar Wi-Fi surligne automatiquement toutes les bornes du même boîtier et les relie en pointillé sur le radar."),
            ("2. Connexion et déconnexion en toute sécurité",
             "« 🔗 Se connecter » utilise Windows (netsh wlan connect) si le réseau est déjà enregistré, ou ouvre "
             "le panneau Wi-Fi natif de Windows pour un nouveau réseau. Padawan ne lit, n'affiche et n'enregistre JAMAIS aucun mot de passe."),
            ("3. Courbe de signal & projets NodeMCU / ESP",
             "Dans l'onglet « 📈 Signal », clique sur « ▶ Suivre (5 s) » pour observer le signal en direct en te déplaçant. "
             "La ligne dorée à 60 % (-70 dBm) indique un signal confortable pour un NodeMCU / ESP8266 / ESP32 (qui utilisent le 2,4 GHz)."),
            ("4. Ping routeur / Internet et onglet Réseau LAN",
             "Les boutons Ping mesurent ta latence en millisecondes (vert < 30 ms = excellent). "
             "L'onglet « 🖥️ Réseau LAN » liste doucement les appareils de ton réseau local (routeur, Raspberry Pi, ESP, imprimante) "
             "et propose un lien cliquable si une page web locale répond."),
        ]
        for titre, corps in sections:
            cadre = tk.Frame(fen, bg=C["PANEL"], padx=14, pady=10)
            cadre.pack(fill="x", padx=18, pady=5)
            tk.Label(cadre, text=titre, bg=C["PANEL"], fg=C["ACC2"], font=(POLICE, 10, "bold"), anchor="w").pack(fill="x")
            tk.Label(cadre, text=corps, bg=C["PANEL"], fg=C["TEXT"], font=(POLICE, 9), justify="left", anchor="w", wraplength=690).pack(fill="x", pady=(4, 0))

        self._btn(fen, "Fermer", fen.destroy, primaire=True, padx=18, pady=6).pack(pady=12)

    # ------------------------------------------------------------ capture / fin
    def _faire_capture(self) -> None:
        try:
            if self.vue_capture == "canaux":
                self.onglets.select(self.page_canaux)
                self.racine.update()
                self.dessiner_canaux()
            elif self.vue_capture == "signal":
                self.onglets.select(self.page_signal)
                self.racine.update()
                self.dessiner_courbe_signal()
            elif self.vue_capture == "lan":
                self.onglets.select(self.page_lan)
                self.racine.update()
            self.racine.update()
            if self.vue_capture == "aide" and self.fen_aide and self.fen_aide.winfo_exists():
                capturer_fenetre(self.fen_aide, self.capture)
            else:
                capturer_fenetre(self.racine, self.capture)
            print(f"Capture enregistrée : {self.capture}")
        except Exception as exc:
            print(f"Capture impossible : {exc}", file=sys.stderr)
        finally:
            self.fermer()

    def fermer(self) -> None:
        try:
            self.bulle_dyn.cacher()
            self.racine.destroy()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description=f"{APP} — {VERSION}")
    parser.add_argument("--demo", action="store_true", help="démarre en mode Démo (EXEMPLE)")
    parser.add_argument("--capture", metavar="PNG", help="enregistre une image de la fenêtre puis ferme")
    parser.add_argument("--vue", choices=["radar", "canaux", "signal", "lan", "aide"], default="radar",
                        help="onglet ou fenêtre à capturer avec --capture")
    parser.add_argument("--delai", type=float, default=3.2, help="secondes avant la capture")
    parser.add_argument("--select", metavar="SSID", help="sélectionne ce SSID au démarrage")
    args = parser.parse_args()

    activer_dpi()
    racine = tk.Tk()
    RadarWifi(
        racine,
        demo=args.demo,
        capture=args.capture,
        vue=args.vue,
        delai=args.delai,
        select_ssid=args.select,
    )
    racine.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
