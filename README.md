<div align="center">

# 🧰 Padawan Suite

**Une trousse d'outils pour Windows, 100 % locale, gratuite et en français.**

Padawan Suite réunit derrière une seule icône, près de l'horloge, une IA qui tourne sur ton PC, un studio vidéo, un archiveur, des carnets de notes et un journal privé, plus des outils pour Arduino / ESP.
Aucun compte, aucun abonnement, aucun droit d'administrateur.

**[⬇️ Télécharger Padawan-Setup.exe (v1.12.0)](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.12.0/Padawan-Setup.exe)** · [Version zip](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.12.0/Padawan-Projet.zip) · [Présentation en ligne](https://marcsevigny1971.github.io/padawan-suite/) · [Page sur marcsevigny.ca](https://marcsevigny.ca/padawan/)

</div>

## ⬇️ Télécharger et installer

| Fichier (version 1.12.0) | Taille | SHA256 |
|---|---|---|
| [`Padawan-Setup.exe`](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.12.0/Padawan-Setup.exe) | 4,43 MiB (4 647 305 octets) | `76017120AE779D69348524AD5ECFA1F1C0DB68DFDBD888892CDA38C643B1D96B` |
| [`Padawan-Projet.zip`](https://github.com/marcsevigny1971/padawan-suite/releases/download/v1.12.0/Padawan-Projet.zip) | 2,50 MiB (2 620 755 octets) | `BC08D42E0E031D0491BC03BA30F4ED35CFA0CFB9C3AC1C756176979135823193` |

1. Télécharge **`Padawan-Setup.exe`** et double-clique dessus.
2. Si Windows affiche « Windows a protégé votre ordinateur », c'est normal : l'installateur n'est pas signé. Clique **« Informations complémentaires »**, puis **« Exécuter quand même »**. Pour vérifier le fichier, compare son empreinte avec `Get-FileHash .\Padawan-Setup.exe` dans PowerShell.
3. Suis les étapes. Python s'installe tout seul s'il manque. À la fin, l'icône Padawan apparaît près de l'horloge : un clic droit ouvre tous les outils.

- Version zip : clic droit sur `Padawan-Projet.zip` > « Extraire tout », puis double-clic sur `INSTALLER.bat`.
- Mise à jour : réinstalle la nouvelle version par-dessus. Tes données restent en place.
- Windows 10 ou 11. L'IA locale (Ollama) est facultative : tous les autres outils fonctionnent sans elle.

## 🧩 Qu'est-ce qu'on peut faire avec ?

| Outil | À quoi il sert |
|---|---|
| 🤖 **Padawan (IA locale)** | Discuter avec une IA qui tourne sur ton PC (Ollama), sans rien envoyer sur Internet. Comprend un gestionnaire de modèles et des prompts. |
| 🎬 **La Régie 2.1 (studio vidéo)** | Monter ou créer une vidéo éducative ou explicative : clips ou diaporama, voix écrite fr-CA hors ligne, titres, bulles et bandeaux animés, cartes de liens publics. Chaque élément se déplace et se redimensionne directement sur l'écran. Miniature 1280×720 et nettoyage du son. |
| 📬 **Facteur v2 (« Mes cartes » Arduino / ESP)** | Piloter et tester des cartes Arduino / ESP branchées en USB ou reliées par Wi-Fi / MQTT. Assistant débutant en 5 étapes et croquis prêts à l'emploi. Facteur range aussi tes fichiers automatiquement selon tes règles. |
| 🎞️ **Archiveur** | Sauvegarder sur ton PC des vidéos et des pages web : colle un lien avec `Ctrl+V`. Formats ouverts (MP4, HTML). |
| 📚 **Grimoire** | Carnet de notes et de recherches classé par sujets, avec lecture intégrée des vidéos archivées. |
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
| <img src="docs/img/regie21.png" alt="La Régie 2.1 : scène avec textes et bandeau, panneau Calque choisi et timeline" width="480"><br>**La Régie 2.1** : scène, panneau « Calque choisi » et timeline | <img src="docs/img/facteur-mes-cartes.png" alt="Facteur v2 : onglet Mes cartes, carte Wi-Fi et carte USB" width="480"><br>**Facteur v2** : onglet « Mes cartes » (Wi-Fi et USB) |
| <img src="docs/img/padawan-ia.png" alt="Padawan : réponse de l'IA locale avec ses sources" width="480"><br>**Padawan (IA locale)** : réponse avec ses sources | <img src="docs/img/archiveur.png" alt="Archiveur : liste des archives et lecteur vidéo" width="480"><br>**Archiveur** : archives et lecteur |
| <img src="docs/img/grimoire.png" alt="Grimoire : sujets à gauche, fiches au centre" width="480"><br>**Grimoire** : sujets et fiches | <img src="docs/img/journal-recherche.png" alt="Journal de bord : entrée avec lien, image et recherche" width="480"><br>**Journal de bord** : une entrée |

## 🆕 Nouveautés de la v1.12.0 (18 décembre 2026)

**La Régie 2.1**, un studio de création vidéo complet :
- affichage net à 150 % ;
- lecture avec tous les calques visibles, boutons **Pause** et **Arrêter** ;
- déplacement et redimensionnement de chaque élément à la souris ;
- Bulle à pointe, Bandeau Présentateur, Carton Chapitre ;
- Diaporama express, Vignette 1280×720, Voix écrite fr-CA hors ligne, Son propre ;
- Cartes de lien et collage `Ctrl+V`.

Historique complet : [CHANGELOG.md](CHANGELOG.md) · [Toutes les versions publiées](https://github.com/marcsevigny1971/padawan-suite/releases)

## ❓ Questions fréquentes

**Mes données partent-elles quelque part ?** Non. Les outils travaillent sur ton PC. Seul le Messager passe par un serveur, et tu peux utiliser le tien.

**Faut-il l'IA pour utiliser le reste ?** Non. Ollama est facultatif.

**Comment sauvegarder ?** Avec le Coffre Padawan : un seul .zip daté.

**Un problème ?** Tableau de bord > « Rapport de problème ». Chaque programme a une aide avec `F1`.

## 🗂️ Ce dépôt

`app/` : le code des programmes · `installer/` et `INSTALLER.bat` : l'installation · `docs/` : la [présentation en ligne](https://marcsevigny1971.github.io/padawan-suite/) · [LISEZMOI.txt](LISEZMOI.txt) · [CHANGELOG.md](CHANGELOG.md)

## 📄 Licence

MIT. Voir [LICENSE](LICENSE).
