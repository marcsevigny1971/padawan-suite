<div align="center">

# 🧰 Padawan Suite

**Une trousse d'outils pour Windows, 100 % locale, gratuite et en français.**

Padawan Suite réunit derrière une seule icône, près de l'horloge, une IA qui tourne sur ton PC, **L'Apprenti 2.0** (routines, IA locale et automates), un studio vidéo, un archiveur, des carnets de notes et un journal privé, plus des outils pour Arduino / ESP.
Aucun compte, aucun abonnement, aucun droit d'administrateur.

**[⬇️ Télécharger Padawan-Setup.exe (v1.13.0)](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.13.0/Padawan-Setup.exe)** · [Version zip](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.13.0/Padawan-Projet.zip) · [Présentation en ligne](https://marcsevigny1971.github.io/padawan-suite/) · [Page sur marcsevigny.ca](https://marcsevigny.ca/padawan/)

</div>

## ⬇️ Télécharger et installer

| Fichier (version 1.13.0) | Taille | SHA256 |
|---|---|---|
| [`Padawan-Setup.exe`](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.13.0/Padawan-Setup.exe) | 4,52 MiB (4 739 859 octets) | `44094BB8E822B5F02B44AA20BF689FEB751C5C540C2CE6BE5C50BD8907C8CA48` |
| [`Padawan-Projet.zip`](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.13.0/Padawan-Projet.zip) | 2,59 MiB (2 714 342 octets) | `0F2B847795FDB86EFA4C4C289A37531CA682B01E476C87E686A3E92820A18FEF` |

1. Télécharge **`Padawan-Setup.exe`** et double-clique dessus.
2. Si Windows affiche « Windows a protégé votre ordinateur », c'est normal : l'installateur n'est pas signé. Clique **« Informations complémentaires »**, puis **« Exécuter quand même »**. Pour vérifier le fichier, compare son empreinte avec `Get-FileHash .\Padawan-Setup.exe` dans PowerShell.
3. Suis les étapes. Python s'installe tout seul s'il manque. À la fin, l'icône Padawan apparaît près de l'horloge : un clic droit ouvre tous les outils.

- Version zip : clic droit sur `Padawan-Projet.zip` > « Extraire tout », puis double-clic sur `INSTALLER.bat`.
- Mise à jour : réinstalle la nouvelle version par-dessus. Tes données restent en place.
- Windows 10 ou 11. L'IA locale (Ollama) est facultative : tous les autres outils fonctionnent sans elle.
- Première fois ? Le guide **Premiers pas** s'ouvre tout seul et te montre la suite en 5 minutes.

## 🆕 Nouveautés de la v1.13.0 (22 décembre 2026)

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
| 🤖 **Padawan (IA locale)** | Discuter avec une IA qui tourne sur ton PC (Ollama), sans rien envoyer sur Internet. Comprend un gestionnaire de modèles et des prompts. |
| 🧑‍🚀 **L'Apprenti 2.0 (routines, IA locale et automates)** | Faire faire des tâches répétitives à ton PC, avec ton accord, et ranger tes fichiers tout seul selon tes règles (heure, fichier, carte Arduino / ESP). Réunit l'ancien Facteur et ses cartes Arduino / ESP. |
| 🎬 **La Régie 2.1 (studio vidéo)** | Monter ou créer une vidéo éducative ou explicative : clips ou diaporama, voix écrite fr-CA hors ligne, titres, bulles et bandeaux animés, cartes de liens publics. Chaque élément se déplace et se redimensionne directement sur l'écran. Miniature 1280×720 et nettoyage du son. |
| 🎞️ **Archiveur** | Sauvegarder sur ton PC des vidéos et des pages web : colle un lien avec `Ctrl+V`. Formats ouverts (MP4, HTML). |
| 📚 **Grimoire** | Carnet de notes et de recherches classé par sujets, avec lecture intégrée des vidéos archivées et traduction locale des fiches. |
| 📓 **Journal de bord** | Journal privé, gardé sur ton PC, avec recherche. |
| 💻 **Atelier (`Ctrl+K`) et 🎨 Studio d'images (`Ctrl+G`)** | Éditeur de code assisté par l'IA, et génération ou retouche d'images sur ton PC. |
| 🎥 **CaptureScreen et 🧭 Tableau de bord** | Capturer ou enregistrer l'écran rapidement. Le Tableau de bord donne la vue d'ensemble de tous les outils et de leurs versions. |
| 🧰 **Arsenal** | Raccourcis, commandes et outils Windows rangés à un seul endroit. |
| 🗂️ **Gestionnaire de fichiers** | Gestion de fichiers à deux panneaux, au clavier. |
| 💬 **Messager** | Clavardage entre personnes qui ont la suite, avec un pseudo. |
| 🏗️ **Chantier** | Petit serveur local (web, base de données, FTP), démarré seulement quand tu le demandes. |
| 🕹️ **Rétro** | Commodore 64, MS-DOS et Windows 98, avec des jeux gratuits et légaux. |
| 🎮 **Jeux illustrés** | Jeux d'aventure illustrés dans Padawan IA (Fallout, Galaxie 42, La Légende s'écrit, Coureurs d'étoiles…). |
| 🔎 **Recherche Padawan** | `Ctrl+Alt+R` : cherche en même temps dans le Grimoire, les archives, l'Arsenal et tes dossiers. |
| 🗄️ **Coffre Padawan** | Sauvegarde toutes tes données dans un seul .zip daté, et les remet en place sur un autre PC. |

## 🖼️ Captures

| | |
|---|---|
| <img src="docs/img/apprenti20-accueil.png" alt="L'Apprenti 2.0 : page Accueil" width="480"><br>**L'Apprenti 2.0** : Accueil, veille automatique et accès rapides | <img src="docs/img/apprenti20-routines.png" alt="L'Apprenti 2.0 : Mes routines" width="480"><br>**L'Apprenti 2.0** : Mes routines, avec essai sans agir et approbation |
| <img src="docs/img/regie21.png" alt="La Régie 2.1 : scène avec textes et bandeau, panneau Calque choisi et timeline" width="480"><br>**La Régie 2.1** : scène, panneau « Calque choisi » et timeline | <img src="docs/img/facteur-mes-cartes.png" alt="Facteur v2 : onglet Mes cartes, carte Wi-Fi et carte USB" width="480"><br>**Mes cartes** (Arduino / ESP, maintenant dans L'Apprenti 2.0, Mode Avancé) |
| <img src="docs/img/padawan-ia.png" alt="Padawan : réponse de l'IA locale avec ses sources" width="480"><br>**Padawan (IA locale)** : réponse avec ses sources | <img src="docs/img/archiveur.png" alt="Archiveur : liste des archives et lecteur vidéo" width="480"><br>**Archiveur** : archives et lecteur |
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
