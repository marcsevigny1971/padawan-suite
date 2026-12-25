<div align="center">

# 🧰 Padawan Suite

**Une trousse d'outils pour Windows, 100 % locale, gratuite et en français.**

Padawan Suite réunit derrière une seule icône, près de l'horloge, une IA qui tourne sur ton PC et peut faire des recherches sur Internet, **L'Apprenti 2.0** (routines, IA locale et automates), un studio vidéo, un archiveur, des carnets de notes et un journal privé, plus des outils pour Arduino / ESP et **Radar Wi-Fi Padawan v2.0** (avec le scanner console `scanner_wifi.py`).
Aucun compte, aucun abonnement, aucun droit d'administrateur.

**[⬇️ Télécharger Padawan-Setup.exe (v1.15.0)](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.15.0/Padawan-Setup.exe)** · [Version zip](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.15.0/Padawan-Projet.zip) · [Présentation en ligne](https://marcsevigny1971.github.io/padawan-suite/) · [Page sur marcsevigny.ca](https://marcsevigny.ca/padawan/)

</div>

## ⬇️ Télécharger et installer

| Fichier (version 1.15.0) | Taille | SHA256 |
|---|---|---|
| [`Padawan-Setup.exe`](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.15.0/Padawan-Setup.exe) | 4,61 MiB (4 833 848 octets) | `24D1B494202AF2F782E3E609B1737F8EBF11CEF32CABF6E885817D6C9AF9CDC6` |
| [`Padawan-Projet.zip`](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.15.0/Padawan-Projet.zip) | 2,68 MiB (2 809 295 octets) | `F248C9CA9A9B7D210414DF28B31E34A5FA3CD5B227225B325FA83637AFF424DE` |

1. Télécharge **`Padawan-Setup.exe`** et double-clique dessus.
2. Si Windows affiche « Windows a protégé votre ordinateur », c'est normal : l'installateur n'est pas signé. Clique **« Informations complémentaires »**, puis **« Exécuter quand même »**. Pour vérifier le fichier, compare son empreinte avec `Get-FileHash .\Padawan-Setup.exe` dans PowerShell.
3. Suis les étapes. Python s'installe tout seul s'il manque. À la fin, l'icône Padawan apparaît près de l'horloge : un clic droit ouvre tous les outils.

- Version zip : clic droit sur `Padawan-Projet.zip` > « Extraire tout », puis double-clic sur `INSTALLER.bat`.
- Mise à jour : réinstalle la nouvelle version par-dessus. Tes données restent en place.
- Windows 10 ou 11. L'IA locale (Ollama) est facultative : tous les autres outils fonctionnent sans elle.
- Première fois ? Le guide **Premiers pas** s'ouvre tout seul et te montre la suite en 5 minutes.

## 🆕 Nouveautés de la v1.15.0 (25 décembre 2026)

### 📡 Radar Wi-Fi Padawan v2.0
- **Nouvel outil visuel**, ouvert depuis l'icône Padawan : **Autres outils → 📡 Radar Wi-Fi…**.
- Montre **tous** les réseaux Wi-Fi captés, y compris les réseaux masqués, avec le signal (barre, % et dBm), la bande, le canal, la sécurité et le BSSID.
- Relie les bornes d'un même boîtier (familles d'adresses et fabricants reconnus hors ligne) et les surligne dans le tableau et sur le radar animé.
- Bandeau de la connexion actuelle, **Ping routeur** et **Ping Internet**, onglets **Radar**, **Canaux**, **Signal** en direct et **Réseau LAN** (appareils du réseau local).
- **Se connecter** et **Déconnecter** passent par Windows. Aucun mot de passe Wi-Fi n'est lu, affiché ni enregistré.
- Infobulles au survol, colonnes lisibles à 150 %, et un **mode Démo** étiqueté EXEMPLE, avec des données fictives.
- Le scanner console **`scanner_wifi.py`** liste aussi les réseaux visibles (SSID, signal, canal, sécurité), sans dépendance externe.
- Colonnes du tableau ajustées pour un écran 1920×1080 à 150 %.
- La suite garde ses capacités : Padawan et ses recherches sur Internet (avec repli hors ligne et sources citées), le Studio d'images, et L'Apprenti 2.0 avec l'atelier Arduino / ESP (COM et Wi-Fi) et ses 10 exemples prêts.

## 🆕 Avant : la v1.14.0 (24 décembre 2026)

### 🧑‍🚀 L'Apprenti 2.0 : automates plus clairs, atelier Arduino / ESP et exemples prêts
- **Modifier un automate** : un résumé en haut de la fenêtre montre le vrai dossier surveillé (même quand la règle hérite des dossiers généraux, affiché « ↳ [hérité] »), la condition, l'action et l'état. Plus aucun texte coupé, même à 150 %.
- **Dossier en pause bien visible** : un badge « ⚠ Dossier en pause » et un bouton « ▶ Activer ce dossier » directement sur la carte. Le bandeau de la veille a aussi son bouton « ▶ Activer / Pause ».
- **Boutons sur chaque carte** : « Modifier » et « ⋯ Plus » (Dupliquer, Tester à blanc, Supprimer), avec une protection sur les commandes signées `.padawan`.
- **🧭 Guide « Mon premier automate en 3 clics »** pour démarrer sans se perdre.
- **🔌 Mes cartes Arduino / ESP (COM et Wi-Fi)** : moniteur en direct des ports USB/COM et des messages Wi-Fi (MQTT), simulateur sans carte, onglet « 📈 Courbe » (les 50 dernières mesures, avec une ligne de seuil), 7 croquis Arduino commentés en français et des schémas de branchement colorés.
- **✨ Exemples prêts** : 10 exemples qui fonctionnent pour de vrai, tous ajoutés éteints : 🌱 Jardin intelligent (humidité du sol, pompe par relais), alerte de surchauffe (atelier ou serre), classeur PDF, vidéos vers l'Archiveur, tri des Téléchargements par type, alerte porte ou congélateur ouvert, lumière au mouvement ou à la noirceur, gros bouton physique, classement des photos et croquis par année-mois, et ménage doux des vieux installateurs (30 jours et plus, déplacés dans « À trier », jamais supprimés).
- **Correctifs trouvés en testant chaque règle pour de vrai** : une vidéo est maintenant vraiment importée dans l'Archiveur ; une commande signée `.padawan` s'exécute dès que sa règle est allumée (signature, expiration, anti-rejeu, liste blanche et quarantaine toujours vérifiées) ; un 2e fichier arrivé moins d'une minute après le premier n'est plus oublié ; une règle qui vise un dossier par son chemin fonctionne comme une règle qui le vise par son nom interne.
- **Dossier Téléchargements trouvé tout seul** : Windows en français, en anglais ou dossier déplacé (autre disque, OneDrive). Si le dossier est introuvable, un avertissement et le bouton « Pointer vers le vrai dossier Téléchargements » apparaissent.

### 🖱️ Menu de l'icône Padawan réorganisé
- « Journal de bord » revient en premier. Gestionnaire de fichiers, Arsenal, Messager et Rétro sont de retour dans le menu principal. Les raccourcis « Coller dans le journal » (`Ctrl+Alt+K`) et « Recherche Padawan » (`Ctrl+Alt+R`) sont regroupés juste avant « Autres outils ».

## 🆕 Avant : la v1.13.1 (22 décembre 2026)

### 🎨 Studio d'images réparé
- Le Studio d'images (`Ctrl+G`) ne plante plus au démarrage avec « ComfyUI ne répond pas : délai dépassé ». L'arrêt automatique au repos n'arrête plus le moteur d'images pendant qu'il démarre.
- Le démarrage peut prendre jusqu'à 300 s la première fois, avec l'avancement affiché en direct. Si le moteur plante, le Studio le dit tout de suite.
- Si la mémoire est presque pleine, le modèle de texte d'Ollama est libéré avant de démarrer le moteur d'images (sauf si l'option est réglée sur « jamais »).
- La traduction de ton idée en anglais a plus de temps (180 s), un message clair s'affiche si elle ne réussit pas, et la description suit mieux la scène demandée.
- Qualité par défaut : 4 pas au lieu de 2, pour des images plus détaillées.
- Le reste de la suite (L'Apprenti 2.0, Grimoire, La Régie 2.1, etc.) est inchangé.

## Aussi dans la v1.13.0 (22 décembre 2026)

### 🤖 L'Apprenti 2.0 — « One with everything »
Facteur et L'Apprenti sont maintenant **un seul outil**, dans une seule fenêtre et une seule entrée du menu :
- **🏠 Accueil** : le gros bouton **Veille automatique** (en pause par défaut), l'état du moteur d'arrière-plan, et des accès rapides : Nouvelle routine, Montre-moi, Demander à l'IA, Mes automates, STOP.
- **🤖 Mes routines** : crée une routine, montre-la à l'écran avec **Montre-moi**, ou décris-la à l'IA locale. Rien ne s'exécute sans ton approbation, et **STOP** (`Ctrl+Alt+Échap`) arrête tout.
- **⚡ Automates & Déclencheurs** : tes règles de rangement de Facteur et tes cartes Arduino / ESP, avec un interrupteur pour chacune. L'assistant **Nouvel automate** crée toujours un automate éteint.
- **🧠 Assistant IA local** : parle à Ollama, hors ligne, avec des exemples cliquables.
- **⚙️ Mode Avancé** : moteur, diagnostic, journaux et l'ancienne fenêtre de Facteur au besoin.

<img src="docs/img/apprenti20-accueil.png" alt="L'Apprenti 2.0 : page Accueil avec la veille automatique en pause et les accès rapides" width="720">

### 🌍 Grimoire : traduction locale
Un bouton **« Traduire »** affiche une fiche dans la langue de ton choix, hors ligne, grâce à l'IA locale Ollama. L'original n'est jamais modifié, et tu peux revenir à l'original d'un clic.

### 🧹 Menu de l'icône Padawan épuré
Les outils principaux sont en haut (La Régie 2.1, L'Apprenti, Archiveur, Grimoire, Journal, CaptureScreen, Recherche). Rétro, Arsenal, Messager, Coffre, Gestionnaire de fichiers et Chantier sont rangés dans **Autres outils**.

### 🎬 La Régie 2.1
Le studio de création vidéo de la v1.12.0 est toujours là, sans changement.

Historique complet : [CHANGELOG.md](CHANGELOG.md) · [Toutes les versions publiées](https://github.com/marcsevigny1971/padawan-suite/releases)

## 🧩 Qu'est-ce qu'on peut faire avec ?

| Outil | À quoi il sert |
|---|---|
| 🤖 **Padawan (IA locale et recherche sur Internet)** | Discuter avec une IA qui tourne sur ton PC (Ollama). Faire des recherches sur Internet (multi-chasse : Web, Québec, Tech, Nouvelles, Arduino, Nature) : Padawan lit les pages trouvées et cite ses sources avec leurs liens. Briefings de nouvelles sourcés, lecture à voix haute, rôles (Capitaine, Chercheur, Contre), prompts favoris, historique et export des conversations. Gestionnaire de modèles inclus. |
| 🧑‍🚀 **L'Apprenti 2.0 (routines, IA locale et automates)** | Faire faire des tâches répétitives à ton PC, avec ton accord, et ranger tes fichiers tout seul selon tes règles (heure, fichier, carte Arduino / ESP). Réunit l'ancien Facteur et ses cartes Arduino / ESP. Atelier « Mes cartes » (moniteur USB/COM et Wi-Fi en direct, simulateur sans carte, courbe des mesures, croquis commentés et schémas de branchement), 10 exemples prêts dont un Jardin intelligent, guide en 3 clics, et détection automatique du dossier Téléchargements (Windows en français ou en anglais). |
| 🎬 **La Régie 2.1 (studio vidéo)** | Monter ou créer une vidéo éducative ou explicative : clips ou diaporama, voix écrite fr-CA hors ligne, titres, bulles et bandeaux animés, cartes de liens publics. Chaque élément se déplace et se redimensionne directement sur l'écran. Miniature 1280×720 et nettoyage du son. |
| 🎞️ **Archiveur** | Sauvegarder sur ton PC des vidéos, des publications (X, Facebook, YouTube) et des pages web complètes : colle un lien avec `Ctrl+V`. Lecteur intégré, transcription, extraits (vidéo, MP3, GIF, captures), favoris, collections, export et vérification des liens. Formats ouverts (MP4, HTML). |
| 📚 **Grimoire** | Carnet de notes et de recherches classé par sujets : textes enrichis, liens, images, documents, sons et mémos vocaux, avec lecture intégrée des vidéos archivées, recherche plein texte et traduction locale des fiches. |
| 📓 **Journal de bord** | Journal privé, gardé sur ton PC : texte enrichi, humeur, images, mémos vocaux et liens gardés en copie locale, avec calendrier, chronologie, recherche, « Ce jour-là », partage et verrou. |
| 💻 **Atelier (`Ctrl+K`) et 🎨 Studio d'images (`Ctrl+G`)** | Atelier : éditeur de code assisté par l'IA, avec aperçu, correction des erreurs, art ANSI et déploiement. Studio : transformer une idée en image, sur ton PC. |
| 🎥 **CaptureScreen et 🧭 Tableau de bord** | Capturer l'écran ou l'enregistrer avec le son, par exemple pour montrer une manipulation : outils pour enseigner (dessin, loupe, projecteur), coupe rapide et sous-titres. Le Tableau de bord donne la vue d'ensemble : outils, versions, mises à jour et « Rapport de problème ». |
| 🧰 **Arsenal** | Lanceur de favoris : liens, programmes, dossiers, scripts et commandes Windows, rangés par catégories, avec recherche instantanée. |
| 🗂️ **Gestionnaire de fichiers** | Gestion de fichiers à deux panneaux, au clavier. |
| 💬 **Messager** | Clavardage entre personnes qui ont la suite, avec un pseudo : salon général, messages privés, réactions, images, fichiers et messages vocaux. |
| 🏗️ **Chantier** | Petit serveur local (web, base de données, FTP), démarré seulement quand tu le demandes. |
| 🕹️ **Rétro** | Commodore 64, MS-DOS et Windows 98, avec des jeux gratuits et légaux. |
| 🎮 **Jeux illustrés** | Jeux d'aventure illustrés dans Padawan IA (Fallout, Galaxie 42, La Légende s'écrit, Coureurs d'étoiles…). |
| 🔎 **Recherche Padawan** | `Ctrl+Alt+R` : une seule recherche dans le Grimoire, les archives, l'Arsenal et tes dossiers, avec « Demander à Padawan » qui résume les résultats grâce à l'IA locale. |
| 🗄️ **Coffre Padawan** | Sauvegarde toutes tes données dans un seul .zip daté, et les remet en place sur le même PC ou un autre, sans rien effacer. |

## 🖼️ Captures

| | |
|---|---|
| <img src="docs/img/apprenti20-accueil.png" alt="L'Apprenti 2.0 : page Accueil" width="480"><br>**L'Apprenti 2.0** : Accueil, veille automatique et accès rapides | <img src="docs/img/apprenti20-routines.png" alt="L'Apprenti 2.0 : Mes routines" width="480"><br>**L'Apprenti 2.0** : Mes routines, avec essai sans agir et approbation |
| <img src="docs/img/regie21.png" alt="La Régie 2.1 : scène avec textes et bandeau, panneau Calque choisi et timeline" width="480"><br>**La Régie 2.1** : scène, panneau « Calque choisi » et timeline | <img src="docs/img/facteur-mes-cartes.png" alt="Facteur v2 : onglet Mes cartes, carte Wi-Fi et carte USB" width="480"><br>**Mes cartes** (Arduino / ESP, maintenant dans L'Apprenti 2.0, Mode Avancé) |
| <img src="docs/img/padawan-ia.png" alt="Padawan : réponse de l'IA locale avec ses sources" width="480"><br>**Padawan (IA locale)** : réponse d'une recherche sur Internet, avec ses sources | <img src="docs/img/archiveur.png" alt="Archiveur : liste des archives et lecteur vidéo" width="480"><br>**Archiveur** : archives et lecteur |
| <img src="docs/img/grimoire.png" alt="Grimoire : sujets à gauche, fiches au centre" width="480"><br>**Grimoire** : sujets et fiches | <img src="docs/img/journal-recherche.png" alt="Journal de bord : entrée avec lien, image et recherche" width="480"><br>**Journal de bord** : une entrée |

## ❓ Questions fréquentes

**Mes données partent-elles quelque part ?** Non. Les outils travaillent sur ton PC. Seul le Messager passe par un serveur, et tu peux utiliser le tien.

**Faut-il l'IA pour utiliser le reste ?** Non. Ollama est facultatif. La traduction du Grimoire et l'assistant de L'Apprenti l'utilisent quand il est installé.

**Comment sauvegarder ?** Avec le Coffre Padawan : un seul .zip daté.

**Un problème ?** Tableau de bord > « Rapport de problème ». Chaque programme a une aide avec `F1`.

## 🗂️ Ce dépôt

`app/` : le code des programmes · `installer/` et `INSTALLER.bat` : l'installation · `docs/` : la [présentation en ligne](https://marcsevigny1971.github.io/padawan-suite/) · [LISEZMOI.txt](LISEZMOI.txt) · [CHANGELOG.md](CHANGELOG.md)

## 📄 Licence

MIT. Voir [LICENSE](LICENSE).
