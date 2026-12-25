#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scanner_wifi.py — Scanner Wi-Fi simple et portable (Windows prioritaire).

Affiche les réseaux Wi-Fi visibles à proximité sous forme de tableau lisible :
SSID, force du signal (%), canal et type de sécurité.

Aucune dépendance externe : uniquement la bibliothèque standard de Python.

Plateformes :
- Windows : utilise `netsh wlan show networks mode=bssid` (sortie FR ou EN).
- Linux   : utilise `nmcli` (NetworkManager). Voir les commentaires en bas
            du fichier pour les alternatives (`iw`, `iwlist`).

Utilisation :
    python scanner_wifi.py
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
import sys


def _decoder_sortie_windows(donnees: bytes) -> str:
    """Décode la sortie brute de `netsh` (souvent cp850 en français sur Windows)."""
    for encodage in ("utf-8", "cp850", "cp1252", "latin-1"):
        try:
            return donnees.decode(encodage)
        except UnicodeDecodeError:
            continue
    return donnees.decode("utf-8", errors="replace")


def parser_netsh(texte: str) -> list[dict]:
    """
    Analyse la sortie de `netsh wlan show networks mode=bssid`.
    Compatible avec Windows en français et en anglais.
    Si un SSID possède plusieurs bornes (BSSID), on garde le signal le plus fort.
    """
    reseaux_par_ssid: dict[str, dict] = {}
    ssid_courant = ""
    auth_courante = ""
    chiffrement_courant = ""
    signal_bssid: int | None = None
    canal_bssid = ""

    def _enregistrer_bssid() -> None:
        if not ssid_courant and signal_bssid is None and not canal_bssid:
            return
        cle = ssid_courant if ssid_courant else "(Réseau masqué)"
        securite = auth_courante or "Inconnue"
        if chiffrement_courant and chiffrement_courant.lower() not in ("aucun", "none"):
            securite = f"{securite} ({chiffrement_courant})"

        existant = reseaux_par_ssid.get(cle)
        sig = signal_bssid if signal_bssid is not None else -1
        if existant is None or sig > existant["signal_num"]:
            reseaux_par_ssid[cle] = {
                "ssid": cle,
                "signal_num": sig,
                "signal": f"{sig} %" if sig >= 0 else "?",
                "canal": canal_bssid or "?",
                "securite": securite,
            }

    for ligne in texte.splitlines():
        ligne_strip = ligne.strip()

        # Début d'un bloc réseau : "SSID 1 : MonReseau" (exclut "BSSID 1 : ...")
        m_ssid = re.match(r"^SSID\s+\d+\s*:\s*(.*)$", ligne_strip, re.IGNORECASE)
        if m_ssid:
            _enregistrer_bssid()
            ssid_courant = m_ssid.group(1).strip()
            auth_courante = ""
            chiffrement_courant = ""
            signal_bssid = None
            canal_bssid = ""
            continue

        # Début d'une borne (BSSID) : on sauvegarde la précédente si présente
        if re.match(r"^BSSID\s+\d+\s*:", ligne_strip, re.IGNORECASE):
            _enregistrer_bssid()
            signal_bssid = None
            canal_bssid = ""
            continue

        # Type d'authentification (FR : "Authentification", EN : "Authentication")
        m_auth = re.match(r"^(?:Authentification|Authentication)\s*:\s*(.+)$", ligne_strip, re.IGNORECASE)
        if m_auth:
            auth_courante = m_auth.group(1).strip()
            continue

        # Chiffrement (FR : "Chiffrement", EN : "Encryption")
        m_chif = re.match(r"^(?:Chiffrement|Encryption)\s*:\s*(.+)$", ligne_strip, re.IGNORECASE)
        if m_chif:
            chiffrement_courant = m_chif.group(1).strip()
            continue

        # Force du signal (FR/EN : "Signal : 85%")
        m_sig = re.match(r"^Signal\s*:\s*(\d+)\s*%", ligne_strip, re.IGNORECASE)
        if m_sig:
            signal_bssid = int(m_sig.group(1))
            continue

        # Canal (FR : "Canal", EN : "Channel")
        m_canal = re.match(r"^(?:Canal|Channel)\s*:\s*(\d+)", ligne_strip, re.IGNORECASE)
        if m_canal:
            canal_bssid = m_canal.group(1).strip()
            continue

    _enregistrer_bssid()

    # Si un SSID a été vu sans aucun BSSID, il est déjà ajouté avec signal "?"
    return sorted(reseaux_par_ssid.values(), key=lambda r: r["signal_num"], reverse=True)


def scanner_windows() -> list[dict]:
    """Lance `netsh wlan show networks mode=bssid` sur Windows."""
    if not shutil.which("netsh"):
        raise RuntimeError("La commande 'netsh' est introuvable sur ce système.")

    try:
        proc = subprocess.run(
            ["netsh", "wlan", "show", "networks", "mode=bssid"],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Le scan Wi-Fi a dépassé le délai de 20 secondes.") from exc
    except OSError as exc:
        raise RuntimeError(f"Impossible de lancer netsh : {exc}") from exc

    sortie = _decoder_sortie_windows(proc.stdout or b"")
    erreur = _decoder_sortie_windows(proc.stderr or b"").strip()

    if proc.returncode != 0:
        detail = erreur or sortie.strip() or f"code de retour {proc.returncode}"
        raise RuntimeError(
            f"Échec du scan Wi-Fi Windows.\n"
            f"Vérifie que le Wi-Fi est activé (et que la localisation est permise si Windows 10/11 la demande).\n"
            f"Détail : {detail}"
        )

    return parser_netsh(sortie)


def _decouper_champs_nmcli(ligne: str) -> list[str]:
    """Découpe une ligne `nmcli -t` en gérant les `:` échappés (`\\:`)."""
    champs: list[str] = []
    tampon: list[str] = []
    echappe = False
    for ch in ligne:
        if echappe:
            tampon.append(ch)
            echappe = False
        elif ch == "\\":
            echappe = True
        elif ch == ":":
            champs.append("".join(tampon))
            tampon = []
        else:
            tampon.append(ch)
    champs.append("".join(tampon))
    return champs


def parser_nmcli(texte: str) -> list[dict]:
    """Analyse la sortie de `nmcli -t -f SSID,SIGNAL,CHAN,SECURITY dev wifi list`."""
    reseaux_par_ssid: dict[str, dict] = {}
    for ligne in texte.splitlines():
        if not ligne.strip():
            continue
        champs = _decouper_champs_nmcli(ligne)
        if len(champs) < 4:
            continue
        ssid, signal_txt, canal, securite = champs[0].strip(), champs[1].strip(), champs[2].strip(), champs[3].strip()
        cle = ssid if ssid else "(Réseau masqué)"
        try:
            sig = int(signal_txt)
        except ValueError:
            sig = -1
        sec = securite if securite else "Ouvert"
        existant = reseaux_par_ssid.get(cle)
        if existant is None or sig > existant["signal_num"]:
            reseaux_par_ssid[cle] = {
                "ssid": cle,
                "signal_num": sig,
                "signal": f"{sig} %" if sig >= 0 else "?",
                "canal": canal or "?",
                "securite": sec,
            }
    return sorted(reseaux_par_ssid.values(), key=lambda r: r["signal_num"], reverse=True)


def scanner_linux() -> list[dict]:
    """
    Scanne les réseaux Wi-Fi sous Linux avec `nmcli` (NetworkManager).

    Alternatives sous Linux si `nmcli` n'est pas installé :
    - `sudo iw dev wlan0 scan` (outil moderne du noyau Linux, sortie à analyser
      avec les lignes SSID, signal en dBm, DS Parameter set pour le canal, RSN/WPA).
    - `sudo iwlist wlan0 scan` (paquet `wireless-tools`, plus ancien).
    - `wpa_cli scan && wpa_cli scan_results` (si `wpa_supplicant` gère la carte).
    Note : sous macOS, on peut utiliser `system_profiler SPAirPortDataType`.
    """
    if not shutil.which("nmcli"):
        raise RuntimeError(
            "La commande 'nmcli' est introuvable sur ce système Linux.\n"
            "Installe NetworkManager, ou adapte ce script pour utiliser `sudo iw dev <iface> scan` "
            "ou `sudo iwlist <iface> scan`."
        )

    try:
        proc = subprocess.run(
            ["nmcli", "-t", "-f", "SSID,SIGNAL,CHAN,SECURITY", "dev", "wifi", "list"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Le scan Wi-Fi (nmcli) a dépassé le délai de 20 secondes.") from exc
    except OSError as exc:
        raise RuntimeError(f"Impossible de lancer nmcli : {exc}") from exc

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"code {proc.returncode}"
        raise RuntimeError(f"Échec du scan Wi-Fi Linux (nmcli) : {detail}")

    return parser_nmcli(proc.stdout)


def afficher_tableau(reseaux: list[dict]) -> None:
    """Affiche les réseaux trouvés dans un tableau ASCII propre."""
    if not reseaux:
        print("Aucun réseau Wi-Fi visible détecté.")
        return

    l_ssid = min(max(len("SSID"), *(len(r["ssid"]) for r in reseaux)), 34)
    l_sig = max(len("Signal"), *(len(r["signal"]) for r in reseaux))
    l_can = max(len("Canal"), *(len(r["canal"]) for r in reseaux))
    l_sec = max(len("Sécurité"), *(len(r["securite"]) for r in reseaux))

    def _tronquer(texte: str, largeur: int) -> str:
        return texte if len(texte) <= largeur else texte[: largeur - 3] + "..."

    separateur = f"+-{'-' * l_ssid}-+-{'-' * l_sig}-+-{'-' * l_can}-+-{'-' * l_sec}-+"
    print(f"\n{len(reseaux)} réseau(x) Wi-Fi détecté(s) :\n")
    print(separateur)
    print(f"| {'SSID':<{l_ssid}} | {'Signal':<{l_sig}} | {'Canal':<{l_can}} | {'Sécurité':<{l_sec}} |")
    print(separateur)
    for r in reseaux:
        print(
            f"| {_tronquer(r['ssid'], l_ssid):<{l_ssid}} "
            f"| {r['signal']:>{l_sig}} "
            f"| {r['canal']:>{l_can}} "
            f"| {r['securite']:<{l_sec}} |"
        )
    print(separateur)


def main() -> int:
    systeme = platform.system()
    print(f"Scan des réseaux Wi-Fi ({systeme})...")
    try:
        if systeme == "Windows":
            reseaux = scanner_windows()
        elif systeme == "Linux":
            reseaux = scanner_linux()
        else:
            print(
                f"Système non pris en charge directement : {systeme}.\n"
                "Ce script cible Windows (netsh) et Linux (nmcli).",
                file=sys.stderr,
            )
            return 1
    except RuntimeError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1

    afficher_tableau(reseaux)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
