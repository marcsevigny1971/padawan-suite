# Journal des versions — Padawan Suite

## v1.15.0 — 2026.12.25 — 📡 Radar Wi-Fi Padawan v2.0
- **📡 Radar Wi-Fi Padawan v2.0** : nouvel outil visuel, 100 % local et gratuit, ouvert depuis **Autres outils → 📡 Radar Wi-Fi…**.
- Affiche tous les réseaux Wi-Fi visibles, réseaux masqués compris, avec signal, bande, canal, sécurité et BSSID.
- Regroupe les bornes d'un même boîtier et les relie sur le radar animé.
- Bandeau de connexion, ping du routeur et d'Internet, onglets Radar, Canaux, Signal en direct et Réseau LAN.
- Connexion et déconnexion via Windows, sans lire ni enregistrer de mot de passe.
- Infobulles au survol, animations utiles, colonnes du tableau lisibles à 150 % DPI, mode Démo étiqueté EXEMPLE.
- **`scanner_wifi.py`** : scanner Wi-Fi en console (SSID, signal, canal, sécurité).
- Capacités conservées : recherches sur Internet de Padawan (repli hors ligne, sources citées), Studio d'images, L'Apprenti 2.0, atelier Arduino / ESP et 10 exemples prêts.

## v1.14.0 — 2026.12.24 — 🧑‍🚀 L'Apprenti 2.0 : atelier Arduino / ESP, exemples prêts et menu Padawan réorganisé
- **Modifier un automate** : résumé clair en haut de la fenêtre (vrai dossier surveillé, condition, action, état). Les dossiers hérités des dossiers généraux sont affichés (« ↳ [hérité] ») au lieu d'une liste vide. Fenêtre agrandie : plus de texte coupé, même à 150 %.
- **Dossier en pause** : badge « ⚠ Dossier en pause » et bouton « ▶ Activer ce dossier » sur la carte ; bouton « ▶ Activer / Pause » dans le bandeau de la veille.
- **Cartes d'automates** : boutons « Modifier » et « ⋯ Plus » (Dupliquer, Tester à blanc, Supprimer), en-tête raccourci, et protection sur les commandes signées `.padawan`.
- **🧭 Guide « Mon premier automate en 3 clics »**.
- **🔌 Atelier « Mes cartes Arduino / ESP » (COM et Wi-Fi)** : moniteur en direct des ports USB/COM et des messages Wi-Fi (MQTT), simulateur sans carte avec essais rapides, onglet « 📈 Courbe » des 50 dernières mesures avec ligne de seuil, 7 croquis Arduino commentés en français (sans mot de passe écrit dedans) et schémas de branchement colorés.
- **✨ 10 exemples prêts**, ajoutés éteints : 🌱 Jardin intelligent (vedette : humidité du sol par USB ou Wi-Fi, pompe par relais, croquis et simulation), alerte de surchauffe (atelier ou serre), classeur PDF, vidéos vers l'Archiveur, tri des Téléchargements par type, alerte porte ou congélateur ouvert, lumière au mouvement ou à la noirceur, gros bouton physique de raccourci, classement des photos et croquis par année-mois, ménage doux des vieux installateurs (30 jours et plus) déplacés dans « À trier » — rien n'est supprimé automatiquement.
- **Correctifs vérifiés en conditions réelles** : les vidéos sont vraiment importées dans l'Archiveur (plus seulement la fenêtre ouverte) ; une commande signée `.padawan` s'exécute dès que sa règle est allumée, avec toutes les vérifications de sécurité (signature, expiration, anti-rejeu, liste blanche, quarantaine) ; un 2e fichier arrivé pendant le délai entre deux fichiers est remis en attente au lieu d'être oublié ; les règles qui visent un dossier par son chemin fonctionnent.
- **Nouvelles actions réelles** : classement par année-mois et ménage doux réversible des fichiers de 30 jours et plus.
- **Dossier Téléchargements et Documents détectés automatiquement** : Windows en français (« Téléchargements »), en anglais (« Downloads ») ou dossier déplacé (autre disque, OneDrive). Si le dossier configuré est introuvable, un avertissement clair et le bouton « Pointer vers le vrai dossier Téléchargements » sont proposés.
- **Menu de l'icône Padawan (clic droit)** : « Journal de bord » en premier ; Gestionnaire de fichiers, Arsenal, Messager et Rétro dans le menu principal ; « Coller dans le journal » (`Ctrl+Alt+K`) et « Recherche Padawan » (`Ctrl+Alt+R`) regroupés juste avant « Autres outils ».
- Padawan garde toutes ses capacités, dont les recherches sur Internet (multi-chasse) avec sources citées.
- Tableau de bord 1.14.0 (suite 1.14.0, 2026.12.24).

## v1.13.1 — 2026.12.22 — 🎨 Studio d'images réparé
- **Studio d'images (`Ctrl+G`)** : corrigé le message « ComfyUI ne répond pas : délai dépassé au démarrage ». L'arrêt automatique au repos (10 min) n'arrête plus ComfyUI pendant qu'il démarre.
- Démarrage du moteur d'images : délai porté à 300 s, avec l'avancement affiché en direct. Un plantage de ComfyUI est détecté tout de suite, avec un extrait de son journal, et aucun ComfyUI orphelin n'est laissé derrière.
- Si la mémoire est presque pleine (moins de 3,5 Go libres) et qu'Ollama occupe la mémoire, le modèle de texte est libéré avant de démarrer ComfyUI. L'option « jamais » est respectée.
- Traduction de l'idée en anglais : délai porté de 60 s à 180 s, message clair si elle ne réussit pas (au lieu d'envoyer le texte français sans rien dire), et consigne améliorée pour que l'IA décrive la scène visible au lieu de recopier « plein de détails » ou « page couverture ».
- Qualité par défaut : 4 pas au lieu de 2 (SD-Turbo), pour des images plus détaillées.
- Tableau de bord 1.13.1 (suite 1.13.1, 2026.12.22).

## v1.13.0 — 2026.12.22 — 🧑‍🚀 L'Apprenti 2.0 et Grimoire : traduction locale
- **L'Apprenti 2.0**, « one with everything » : Facteur et L'Apprenti sont réunis dans une seule fenêtre, avec 5 espaces : 🏠 Accueil, 🤖 Mes routines, ⚡ Automates & Déclencheurs, 🧠 Assistant IA local et ⚙️ Mode Avancé.
- **Mes routines** : créer une routine, la montrer à l'écran (« Montre-moi ») ou la demander à l'IA locale (Ollama). Rien ne s'exécute sans ton approbation ; le bouton STOP (Ctrl+Alt+Échap) arrête tout. Les champs de mot de passe, les banques et les pages de connexion sont toujours ignorés.
- **Automates & Déclencheurs** : les règles de Facteur et les déclencheurs (heure, fichier, cartes Arduino / ESP) sont réunis, avec un interrupteur pour chacun. L'assistant « Nouvel automate » crée toujours un automate éteint. La veille automatique reste en pause tant que tu ne l'actives pas.
- **Mode Avancé** : contrôle du moteur d'arrière-plan, diagnostic (Ollama, MQTT, sécurité), journaux et accès à l'ancienne fenêtre de Facteur (onglet « Mes cartes »).
- Un ancien raccourci de Facteur ouvre maintenant L'Apprenti 2.0.
- **Grimoire** : bouton « 🌍 Traduire » qui affiche une fiche dans la langue de ton choix, hors ligne, avec l'IA locale Ollama. La traduction est gardée, l'original n'est jamais modifié, et « Voir l'original » revient en arrière. La traduction peut contenir des erreurs : vérifie avec l'original, surtout pour les noms et les chiffres.
- **Menu de l'icône Padawan épuré** : une seule entrée « L'Apprenti (routines et automates) » et la bascule « L'Apprenti : actif / passif ». Rétro, Arsenal, Messager, Coffre, Gestionnaire de fichiers et Chantier sont rangés dans « Autres outils ».
- Tableau de bord et Premiers pas mis à jour pour L'Apprenti 2.0.
- La Régie 2.1 (studio vidéo) est inchangée.
- L'Apprenti 2.0, Tableau de bord 1.13.0 (suite 1.13.0, 2026.12.22).

## v1.12.0 — 2026.12.18 — 🎬 La Régie 2.1 : studio de création complet
- La Régie passe en **version 2.1** : un studio de création vidéo complet, gratuit, en français et 100 % local.
- Affichage net à 150 % (DPI), fenêtre ouverte maximisée, libellés raccourcis pour éviter les textes coupés.
- Lecture **Lire** dans l'aperçu avec tous les calques visibles par-dessus la vidéo (textes, bulles, bandeaux, chapitres, éléments Par-dessus).
- Boutons **⏸ Pause** et **⏹ Arrêter** : le son s'arrête toujours complètement (plus de son en arrière-plan). En fin de lecture, **Lire** rejoue depuis le début ; un projet ouvert affiche sa première image avec ses éléments.
- Édition directe sur la scène pour tous les éléments : cadre de sélection, poignée dorée au coin bas-droite pour agrandir ou rétrécir, glisser pour déplacer avec repères de centrage, molette sur l'élément choisi.
- Panneau **Calque choisi** : **➖ Plus petit** / **➕ Plus grand**, taille affichée, **🎯 Centrer**, début, durée, **🗑 Supprimer ce calque**. Le panneau droit suit maintenant l'agrandissement de l'affichage, pour ne plus couper ses boutons à 150 %.
- Nouveaux styles animés : **Bulle à pointe**, **Bandeau Présentateur** (glisse depuis la gauche), **Carton Chapitre** (fondu doux).
- **Diaporama express**, **Vignette** 1280×720, **Voix écrite** (narration française hors ligne avec les voix de Windows, fr-CA en premier), **Son propre** (nettoyage du son et des silences).
- **Carte de lien** : aperçu public d'un lien (YouTube, Wikipédia, article…), champs modifiables, capture d'écran collable, aperçu en direct, ajout sur la piste Par-dessus. **Ctrl+V** intelligent et bouton **Coller capture**.
- Barres de progression animées pendant les travaux longs et petit ✓ discret quand une action réussit.
- Les anciens projets de La Régie s'ouvrent toujours.
- La Régie 2.1, Tableau de bord 1.12.0 (suite 1.12.0, 2026.12.18).

## v1.11.0 — 2026.12.18 — 🤖 Facteur et tes cartes Arduino / ESP
- Nouvel onglet « Mes cartes » dans Facteur : Facteur peut écouter tes cartes Arduino et ESP et leur répondre, qu'elles soient branchées en USB ou reliées par le Wi-Fi.
- Assistant pour débutants en 5 étapes, avec des images : il te guide pour brancher ta carte, sans mot technique.
- Bouton « Tester ma carte » : il te dit clairement si ça marche, et sinon quoi faire. Les messages d'erreur sont expliqués simplement.
- Règles en cliquant : « quand ma carte envoie quelque chose », « à telle heure » ou « quand un fichier arrive ». Des modèles sont prêts à l'emploi (bouton, lumière, mesures notées dans un fichier…).
- Les programmes de base des cartes (croquis commentés) sont inclus dans le dossier `facteur_automates` : celui de la carte USB n'a rien à remplir, celui de la carte Wi-Fi a seulement 2 lignes à remplir (nom et mot de passe du Wi-Fi).
- Deux modules facultatifs s'ajoutent à l'installation (`paho-mqtt` pour la carte Wi-Fi, `pyserial` pour la carte USB). Facteur marche quand même sans eux.
- Tes anciennes règles de Facteur marchent comme avant.
- Facteur v2, Tableau de bord 1.11.0 (suite 1.11.0, 2026.12.18).

## v1.10.0 — 2026.12.09 — 🎬 La Régie 2.0 : un studio de création
- La Régie devient un studio de création vidéo local, gratuit et sans IA : fais un film sur n'importe quel sujet et partage-le à tes amis.
- Piste « Par-dessus » : image, vidéo ou webcam par-dessus le film, cadre rond ou carré avec bordure, position et taille à la souris, début et durée.
- Textes placés : clic dans l'aperçu, frappe directe, glisser ; police, taille, couleur, contour, durée. Les projets de La Régie 1.x s'ouvrent toujours.
- Bouton rouge « Enregistrer » (touche R) avec décompte 3-2-1 : micro et/ou webcam (dshow), le clip se place tout seul (voix sur Son, webcam sur Par-dessus) ; case « baisser la musique quand je parle ».
- Boîte à outils : styles de texte (gros titre, sous-titre, bulle, flèche, encadré Source avec lien, texte pop), effets (zoom, flash, secousse), sons fabriqués par ffmpeg (bip, whoosh, ding, pop).
- Tiroir « Mes sources » : Grimoire en lecture seule, fichiers, et un lien collé devient une carte titre + adresse (rien n'est téléchargé).
- Aperçu complet de 10 secondes (touche P). Export en arrière-plan avec barre de progression, avec choix du cadre (16:9, 9:16, 1:1…).
- Fenêtre adaptative de 1024×600 au plein écran, bulles d'aide qui restent à l'écran.
- Corrigé : un clip vidéo qui ne commençait pas à 0 montrait la mauvaise image ; une image fixe au milieu d'un fondu sortait noire.
- La Régie 2.0, Tableau de bord 1.10.0 (suite 1.10.0, 2026.12.09).

## v1.9.2 — 2026.12.07 — 🛠 Grimoire : réparation des médias, La Régie : son de la timeline
- Grimoire : la réparation des vieilles fiches de l'Archiveur plantait (`sqlite3.Row` n'a pas `.get()`). Corrigé. Elle ne copie plus une page `index.html` à la place d'une vidéo.
- La Régie : « Extraire le son (MP3) » exporte le son des plans de la timeline (découpes, vitesse, volume), pas le fichier source entier.
- La Régie : on peut glisser-déposer une vidéo, un son ou une image dans la zone Média (tkinterdnd2, déjà dans la suite). Le clic reste disponible.
- Les numéros de version à trois chiffres sont entre guillemets. Un contrôle `py_compile` de toutes les parties (y compris celles chargées par `exec`) tourne avant chaque construction.
- Grimoire 1.7.4, La Régie 1.1, Tableau de bord 1.9.2 (suite 1.9.2, 2026.12.07).

## v1.9.1 — 2026.12.07 — 🛠 Correctif : le Grimoire s'ouvre de nouveau
- Le Grimoire ne démarrait plus : dans `grimoire_parties/g01_base.py`, le numéro de version était écrit sans guillemets (`APP_FILE_VER = 1.7.2`), ce qui est une erreur de syntaxe Python. Lancé sans console (pythonw), il se fermait sans rien afficher.
- Corrigé en écrivant le numéro entre guillemets : `APP_FILE_VER = "1.7.3"`.
- Grimoire 1.7.3, Tableau de bord 1.9.1 (suite 1.9.1, 2026.12.07).

## v1.9.0 — 2026.12.07 — 🎬 La Régie, studio de montage local
- Nouveau programme **La Régie** : un studio de montage 100 % local et gratuit, en français, « à notre sauce ».
- Onglets Média, Enregistrer, Audio, Texte, Transitions, Effets ; aperçu au centre (même moteur que le lecteur : zone fixe, barre toujours visible) ; panneau Scène (ratios 16:9, 9:16, 1:1, 4:5, 4:3, 21:9 ou perso, arrière-plan) ; timeline Texte / Vidéo / Son / Musique (verrou, muet).
- Couper, supprimer, annuler / rétablir, zoom de la timeline, vitesse, rotation, recadrage, filtres couleur, fondus, titres, volume par clip, extraction audio, capture d'écran ou webcam (ffmpeg), export MP4 / WebM / GIF / MP3 avec une barre de progression encourageante.
- S'ouvre depuis l'Archiveur et le Grimoire ; l'export peut créer une fiche dans le Grimoire. Entrée dans le menu du tray et le Tableau de bord. Aucun compte, aucun téléversement.
- Grimoire 1.7.2, Archiveur 5.2.2, Tableau de bord 1.9.0 (suite 1.9.0, 2026.12.07).

## v1.8.3 — 2026.12.07 — 🖼 L'image du lecteur ne grossit plus à chaque avance
- Dans le Grimoire (et la Grande fenêtre de l'Archiveur), l'image reste dans une **zone fixe** : elle s'ajuste en conservant son ratio, sans recadrage, et ne grossit plus quand tu avances de 10 s ou que tu déplaces la barre.
- La barre de contrôles du bas **reste toujours visible**.
- Grimoire 1.7.1, Archiveur 5.2.1, Tableau de bord 1.8.3 (suite 1.8.3, 2026.12.07).

## v1.8.2 — 2026.12.05 — 🎛 Lecteur avec contrôles dans le Grimoire
- La lecture d'une vidéo (ou d'un son) dans le Grimoire ouvre la **même grande fenêtre que l'Archiveur**, avec de gros boutons : Lecture / Pause, Arrêt, ±10 s, barre de position (glisser ou cliquer), temps écoulé / total, volume, muet, plein écran et Fermer.
- Clavier : Espace (pause), flèches (±5 s, Maj = ±10 s), F (plein écran), M (muet), Échap (quitter le plein écran, puis fermer).
- Plus de fenêtre ffplay sans boutons, ni console noire derrière. Si le lecteur intégré ne peut pas s'ouvrir, le fichier s'ouvre avec le lecteur de Windows.
- Grimoire 1.7, Tableau de bord 1.8.2 (suite 1.8.2, 2026.12.05).

## v1.8.1 — 2026.12.05 — 🎬 Vidéos de l'Archiveur jouables dans le Grimoire
- **Envoyer au Grimoire** copie maintenant la vidéo (ou le son) dans le dossier du sujet, avec la vignette, la note et le lien d'origine. Une barre de progression s'affiche pendant la copie des gros fichiers.
- Dans le Grimoire, un gros bouton **▶ Jouer la vidéo** (ou **▶ Écouter**) lance le média : lecteur intégré (ffplay, comme dans l'Archiveur), ou le lecteur Windows au besoin. Un clic sur la vignette joue aussi la vidéo locale.
- Les fiches déjà envoyées (vignette et note seulement, fichier encore dans l'Archiveur) sont copiées automatiquement au prochain lancement du Grimoire.
- Archiveur 5.2, Grimoire 1.6, Tableau de bord 1.8.1 (suite 1.8.1, 2026.12.05).

## v1.8.0 — 2026.12.01 — 🛰 Coureurs d'étoiles, 🎮 mode Jeu immersif et 🎲 de vrais moteurs d'aventure
- Padawan v41.7 → v43.1.
- 🎮 **Mode Jeu immersif** (v41.9) : au lancement d'une partie, Padawan passe en plein écran sans distraction — grande image avec fondu, visionneuse (`V`), galerie, 💾 enregistrer l'image, récit lisible à côté, gros choix 1-4, action libre, stats repliables (`I`). **Échap** = ⏸ retour à Padawan (sauvegarde + pause), ▶ Reprendre la partie. Ambiances sonores synthétisées (`M`), animations d'attente propres à chaque jeu, images environ 10 fois plus rapides, dolphin3:8b gardé chargé pendant la partie. Les images de jeu s'affichent entières, sans zoom ni rognage (v42.0).
- 🛰 **Nouveau jeu : Coureurs d'étoiles — la Traite du Fleuve galactique** (v42.0) : commerce interstellaire façon BBS des années 90, à la québécoise. 36 secteurs, comptoirs (Minerai du Bouclier, Denrées de la Beauce, Quincaillerie) aux prix qui bougent, Quai-Étoile, planètes à coloniser, Carcajous et Grippe-Sous, palmarès des fortunes. Moteur déterministe `padawan_coureurs.py` : Padawan tient les comptes, le modèle raconte seulement. Thème terminal ANSI avec connexion modem.
- 🕵 **Polar — Montréal 1947 refait** (v41.8) : vraie enquête tenue par Padawan (coupable tiré au sort et caché, indices cohérents avec la solution, fausses pistes), 5 profils de détective aux dés, épreuves 2d6, interrogatoires avec mémoire des témoins, 📁 dossier (`F7`), plan de Montréal 1947 avec brouillard (`F9`), accusation finale à 4 dénouements, 📖 dossier d'enquête HTML, thème film noir.
- 🎲 **Moteur d'aventure `padawan_aventure.py`** (v43.0) : dans **Fallout** et **Donjon BBS**, Padawan lance les dés et tient la feuille (vie, jauges, inventaire, XP et niveaux), la quête est en 5 chapitres avec boss, rencontres, butin et écussons ; le modèle raconte seulement. Tous les jeux : narration forcée au « tu », écussons.
- ✍️ **Français soigné** (v43.1) : passé simple ramené au présent, « vous » du narrateur ramené au « tu », verbes inventés corrigés dans les choix (lexique de verbes d'après Grammalecte / LibreOffice, MPL 2.0).
- 🩺 **Images plus fiables** (v43.0) : un plantage de ComfyUI est détecté en quelques secondes et le moteur est relancé ; premier chargement avec la mémoire vidéo libérée (PC de 8 Go).
- 📦 **Archiveur** : les vidéos YouTube se téléchargent de nouveau — yt-dlp exige maintenant un moteur JavaScript, et l'Archiveur détecte `deno` tout seul (PATH, winget, `~/.deno`).
- Tableau de bord 1.8.0 (suite 1.8.0, 2026.12.01). Le setup contient maintenant `padawan_aventure.py` et `padawan_coureurs.py`. ComfyUI et les modèles d'images ne sont toujours pas inclus.

## v1.7.0 — 2026.11.24 — 🎮 Jeux illustrés, 🚀 Galaxie 42 et 📜 La Légende s'écrit
- Padawan v41.2 → v41.7.
- 🖼 Fallout (v41.3–v41.4) : image couleur générée à chaque action (ComfyUI + SD-Turbo local, 1 étape, images périmées annulées, gros plan quand on examine un objet), défaut « Générées · à chaque action » avec repli automatique sur la banque sans moteur, menu 🖼 (mode + fréquence), fiche d'apparence du héros, F8 = redessiner. « Autre action » libre, choix qui défilent, fenêtre de jeu maximisée.
- 🚀 Nouveau jeu **Galaxie 42** (v41.5) : aventure spatiale humoristique, ordinateur de bord Coque/Carburant/Oxygène/Énergie, missions des starbases au journal, carte stellaire F9 avec coût de saut et effet d'hyperespace, ciel étoilé animé, thème bleu nuit, banque d'images `padawan_jeux_images_galaxie.json.gz`.
- 📜 Nouveau jeu **La Légende s'écrit** (v41.6) : aventure médiévale-fantastique continue, feuille d'aventure HABILETÉ/ENDURANCE/CHANCE/MAGIE tirée aux dés, combats aux dés animés gérés par Padawan, magie à coût, bestiaire mythologique, carte des royaumes F9 avec brouillard, voyages (cheval, navire, souterrains, canot volant), quêtes d'auberge, réputation, compagnons, monde qui se souvient, thème parchemin, banque d'images `padawan_jeux_images_legende.json.gz`. 📖 **Chronique** : la partie en livre illustré HTML.
- v41.7 : La Légende s'écrit n'affiche plus la feuille d'aventure brute ni les rappels du maître du jeu dans le récit ; les images générées restent toujours en vraie couleur (bascule F7 vers l'ANSI retirée).
- Correctif : les jeux intégrés manquants (Galaxie 42, La Légende s'écrit) sont ajoutés au menu Jouer à la mise à jour, sans toucher aux prompts existants.
- Studio d'images 1.4 (`padawan_studio.py`) : styles d'image des jeux (BD Fallout, SF rétro années 70-80, peinture fantasy années 80).
- Tableau de bord 1.7.0 (suite 1.7.0, 2026.11.24). Les deux nouvelles banques d'images font partie de la distribution. ComfyUI et les modèles d'images ne sont toujours pas inclus.

## v1.6.0 — 2026.11.23 — 🎨 Studio, 🖼 ANSI et 💻 Atelier 1.4
- Padawan v40.0 → v41.2.
- 🎨 **Studio d'images** (`Ctrl+G`, module `padawan_studio.py`, v41.0) : ComfyUI local + SD-Turbo démarré à la demande sur 127.0.0.1, idée FR → prompt EN par le modèle courant, 6 styles, graine, variations, image + art ANSI côte à côte, export .png/.ans/.html, galerie, partage de la VRAM avec Ollama. ComfyUI et les modèles d'images ne sont pas inclus.
- 🖼 **ANSI** (module `padawan_ansi.py`, v40.1–v40.2) : 🖼→ANSI dans l'Atelier (16 couleurs DOS, truecolor, ASCII, Pip-Boy, ░▒▓█ ; .ans + SAUCE, .txt, HTML). Jeux illustrés : 31 scènes originales (`padawan_jeux_images.json.gz`), effet CRT, clic = agrandir, bouton 🖼 Images (Banque / Générées / Fixes / NON).
- 💻 **Atelier 1.4** : les demandes de modification dans le chat modifient le vrai fichier (lignes numérotées, recalage des numéros, SEARCH/REPLACE accepté), garde-fou anti-fragment avec une relance, couleurs du fichier nommées pour le modèle, aperçu sur « montre-moi le résultat », diff avec gros boutons Appliquer/Refuser. 📎 Insérer un fichier (`Ctrl+I`, glisser-déposer : au curseur, joint au chat, ou onglet), tous encodages, binaires refusés. Gros fichiers joints en partie avec avis. Copie de récupération des onglets non enregistrés.
- 🎮 Jeux (v41.1) : jamais de modèle « coder » en jeu (bascule temporaire dolphin3:8b), relance automatique si réponse coupée ou sans choix, ▶ Continuer + choix de secours. v41.2 : Atelier et Studio s'ouvrent en pleine partie (pause + sauvegarde).
- 📦 **Archiveur 5.1** : liens Google/YouTube normalisés (vid: dans le fragment, /url?q=, youtu.be, m., music., shorts, embed, nocookie), yt-dlp mis à jour chaque semaine et après un échec (nouvel essai), erreurs en français clair, 🧩 Embed (iframe YouTube ou lecteur local `lecteur.html`).
- Tableau de bord 1.6.0 (suite 1.6.0, 2026.11.23). La construction du setup refuse aussi ComfyUI, les modèles d'images et les réglages du Studio.

## v1.5.0 — 2026.11.18 — 💻 Atelier du programmeur
- Padawan v39.6 → v40.0.
- 💻 **Atelier** (`Ctrl+K`, module `padawan_atelier.py`) : mode programmeur plein écran. Chat à gauche (le modèle de code `qwen2.5-coder` s'active le temps de l'Atelier, puis le modèle d'avant revient), éditeur à droite : onglets, numéros de ligne, coloration HTML/CSS/JS/Python/PHP/Arduino/JSON, recherche/remplacement, annuler/rétablir propres, mini-carte.
- Aperçu : page HTML dans le navigateur avec rechargement automatique (petit serveur 127.0.0.1 seulement), Python exécuté dans un panneau, PHP via `php -S` local s'il est présent. 🩺 « Corriger l'erreur » renvoie la trace au modèle.
- Le code proposé par l'IA passe par un **diff** (accepter/rejeter morceau par morceau) ; toute écriture fait d'abord une copie `.bak`.
- Déploiement : dossier Python, dossier Web local, ou serveur FTP / FTPS / SFTP (mot de passe chiffré par Windows, empreinte du serveur vérifiée). Projets, modèles de départ, snippets, outils. Réglages privés dans `atelier.json` / `atelier_projets.json` (jamais dans le setup).
- 📋 **Copier/coller partout** : bouton « 📋 Copier le code » et « 💻 Ouvrir dans l'Atelier » sous chaque bloc de code des réponses, menu clic droit (couper, copier, coller, tout sélectionner) dans les zones de texte, collage multiligne sans envoi accidentel. Le Chercheur suggère l'Atelier quand une demande ressemble à du code.
- 🧠 **Gestionnaire de modèles** (`Ctrl+M`, module `padawan_modeles.py`, v39.6–39.7) : diagnostic de la machine (carte graphique et VRAM, RAM, processeur, disque), mes modèles (activer, effacer), catalogue intégré (mise à jour facultative depuis ollama.com), installation en un clic avec progression et annulation, banc d'essai côte à côte (temps, jetons/s). Recommandations cliquables (⬇ Installer / ⭐ Activer) et bouton par ligne au catalogue. Un prompt ou un jeu peut avoir son propre modèle.
- 🎮 Correctifs du chargement des modèles (v39.8) : un clic dans un jeu n'est plus jamais perdu pendant le chargement (file d'attente, repli sur dolphin3), gemma2 ne se charge plus deux fois (même taille de contexte), statut de chargement chronométré, la Mission est vidée en mode jeu, compatibilité des modèles recalibrée sur des mesures réelles.
- Tableau de bord 1.5.0 (suite 1.5.0, 2026.11.18). La construction du setup refuse aussi les réglages de l'Atelier et du gestionnaire de modèles.

## v1.4.0 — 2026.11.17 — Padawan : prompts, jeux et briefings
- Padawan v39.3 → v39.5.
- 📜 Panneau Prompts (`Ctrl+P`) : favoris modifiables, un prompt actif par rôle, en mode « remplacer » ou « ajouter » ; copie de sécurité avant chaque écriture.
- 🎮 Jouer : Fallout, Polar, Donjon et « Créer un jeu ». Pip-Boy (PV, RAD, faim, soif, quêtes, inventaire). L'inventaire et les barres se mettent à jour même si le modèle formate mal son bloc de statut (lecteur tolérant et indices tirés du récit), les dés d20 pèsent sur les barres, le récit est au « tu ». Parties sauvegardées ; option « Rouvrir la dernière partie au démarrage » (désactivée par défaut).
- 📰 Nouvelles : briefings « 🌍 Géopoliticologue du futur » et « 🔭 Découvertes & avancées ». Recherche web, sources datées et citées, faits séparés de l'interprétation, passages douteux marqués « ⚠ à vérifier ». Modes Hier / Cette semaine / « Ce qui a changé », Régénérer, export HTML. Avec un petit modèle local, la qualité varie.
- Démarrage : Padawan s'ouvre de nouveau sur le Chercheur, avec le prompt par défaut.
- Réglages et état privés hors du dossier des programmes : `%APPDATA%\Padawan` (Padawan) et `%APPDATA%\Padawan\<App>` (Arsenal, Archiveur, Facteur, journal du Grimoire), ou `C:\web_private\<App>` s'il existe. Migration automatique au démarrage : copie, puis l'ancien fichier est rangé dans `bak\config_move_<date>` (jamais effacé, jamais écrasé). Outil commun `padawan_commun.private_dir()` / `migrate_private()`.
- Tableau de bord 1.4.0 (suite 1.4.0, 2026.11.17). La construction du setup refuse maintenant les réglages et l'état privés.
- Archives, Grimoire et vidéos : inchangés.

## v1.3.0 — 2026.11.11 — CaptureScreen : enregistrer l'écran pour enseigner
- Nouveau : CaptureScreen 1.3.0 (`capturescreen1.py` + `capturescreen_parties\`). Écran entier, moniteur, fenêtre ou zone, en MP4 (H.264 + AAC), son de l'ordinateur et/ou micro (module `soundcard`), 15/30/60 i/s. Clics en halo, bulle des touches, caméra en vignette, compte à rebours, pause, barre flottante. Dessin à l'écran, loupe, projecteur, tableau blanc, minuteur, repères. Bibliothèque, coupe rapide, sous-titres (faster-whisper si installé), capture PNG.
- CaptureScreen 1.3.0 : arrêt pile à l'heure (statistiques ffmpeg toutes les 0,25 s), chien de garde qui relance un enregistrement planté ou figé (25 s), réparation d'un morceau abîmé, écran de fin « Bravo ! », test `--test-robustesse`.
- Archiveur : bouton rouge « 🎥 Enregistrer » (la vidéo arrive dans une fiche) ; fiches et aperçus pour 52 sites via le module commun `padawan_embeds.py` (oEmbed/OpenGraph, cache 7 jours, lecteur officiel dans une petite fenêtre). Aucun contournement : contenu protégé = aperçu + lien.
- Padawan : cartes Sources dépliables (`padawan_cartes.py`) ; errors.log tourne au-delà de 2 Mo (errors.log.1).
- Tableau de bord 1.3.0 (suite 1.3.0, 2026.11.11) ; Premiers pas : scénario CaptureScreen ; menu de l'icône : CaptureScreen.
- Installateur : raccourcis CaptureScreen (Bureau + menu Démarrer comme les autres) ; correctif de l'installation silencieuse (`/VERYSILENT`), où `-NoLaunch` en double faisait échouer la configuration.
- Aucune donnée touchée.

## v1.2.5 — 2026.11.05 — Archiveur : contrôles dans la Grande fenêtre
- « ⛶ Grande fenêtre » s'ouvre maintenant avec sa propre barre de contrôles, toujours visible : ▶/⏸ Lecture-Pause, ⏪ 10 s / 10 s ⏩, barre de position (clic ou glisser), temps, 🔊/🔇 et volume, ⛶ Plein écran, ✖ Fermer. Bulle d'aide sur chaque bouton.
- En plein écran, la barre se replie après 3 s sans bouger la souris et revient au moindre mouvement (ou en pause).
- Souris : clic sur l'image = pause/lecture, double-clic = plein écran, molette = volume.
- Clavier : Espace/K = pause, F/F11 = plein écran, Échap = sortir du plein écran puis fermer, ←/→ = ±5 s, Maj+←/→ ou J/L = ±10 s, ↑/↓ = volume, M = muet, Début = retour au début.
- À la fermeture, le petit lecteur reprend à la même position (en pause). Si le lecteur intégré n'est pas disponible, l'ancienne fenêtre ffplay sert de secours.
- Tableau de bord 1.2.5. Aucune donnée touchée.

## v1.2.4 — 2026.11.05 — Archiveur : barre Collections plus compacte
- La barre « Collections » à gauche de l'Archiveur n'a plus de largeur fixe : elle s'ajuste toute seule à ses noms (entre 120 et 280 px, au plus 22 % de la fenêtre), et l'Historique récupère l'espace perdu.
- Une poignée (séparateur) entre Collections et Historique permet de choisir la largeur à la souris ; la largeur choisie est mémorisée (réglage `coll_side_w`).
- Double-clic sur la poignée : retour à la largeur automatique. Le bouton ◀ cache/affiche toujours la barre.
- Tableau de bord 1.2.4. Aucune donnée touchée.

## v1.2.3 — 2026.11.05 — Les thèmes du Journal partout dans la suite
- Nouveau module commun `padawan_themes.py` : les 4 thèmes du Journal de bord (🌌 Cosmos, 📜 Papier, 🌙 Nuit douce, 🌲 Forêt), mêmes noms et mêmes couleurs, plus ✨ Original (le look propre de chaque programme, par défaut : rien ne change tant que tu ne choisis rien).
- Dans Grimoire, Archiveur, Arsenal, Facteur, Messager, Padawan, Gestionnaire, Chantier, Rétro, Coffre, Recherche et Premiers pas : menu « 🎨 Thème » (bulle d'aide) et raccourci Ctrl+Maj+T (thème suivant). Le changement se fait en direct ; les rares détails qui ne suivent pas changent au prochain lancement (un message le dit).
- Tableau de bord : bouton « 🎨 Thème de toute la suite » ; le choix vaut pour tous les programmes, Journal de bord compris.
- Le choix est gardé dans %APPDATA%\Padawan\themes.json (un choix par programme passe avant celui de toute la suite). Aucune donnée touchée.
- Les textes trop pâles sur le thème Papier (ex. couleurs de sujets) sont foncés automatiquement pour rester lisibles.

## v1.2.2 — 2026.11.04 — Archiveur et Grimoire plus robustes (code découpé)
- Archiveur 5 et Grimoire : le code (11 700 et 11 000 lignes dans un seul fichier) est découpé en parties de moins de 2 000 lignes, dans `archiveur_parties\` et `grimoire_parties\`. Plus facile à lire, à corriger et à ouvrir dans un éditeur.
- Aucun changement de fonctionnement : mêmes raccourcis, même icône, mêmes données (grimoire.db, archives, réglages). `archiveur5.py` et `grimoire1.py` restent les fichiers à lancer.
- Vérifié : le code découpé est identique, ligne pour ligne, à l'ancien fichier ; tests automatiques (--smoke, --check, --verify, --stats) identiques avant et après.
- Journal de bord 1.4.3 : correctif du calendrier (1.4.2) et animation d’ouverture retirée (1.4.3).
- Installateur : une mise à jour par `INSTALLER.bat` fusionne maintenant les dossiers au lieu de les imbriquer.

## v1.2.1 — 2026.11.02 — Correctifs Journal et Nouvelle conversation
- Padawan 39.1 : bouton « 🧹 Nouvelle conversation » (Ctrl+L ou Ctrl+Shift+N) qui repart l'esprit clair : chat vidé, contexte du modèle remis à zéro (seulement ses consignes de base), ancienne conversation archivée dans %APPDATA%\Padawan\conversations (rien n'est effacé).
- Padawan 39.1 : « 🕘 Historique » (Ctrl+Shift+H) pour relire les anciennes conversations ; chaque lancement repart aussi sur une conversation neuve.
- Journal de bord 1.4.1 :
  - Une pièce retirée (image, fichier, lien, mémo vocal) ne revient plus après Consigner et rechargement ; son fichier va dans _corbeille du journal.
  - Bouton « ✕ Retirer » sur chaque carte (bulle d'aide), touche Suppr sur une carte sélectionnée.

## v1.2 — 2026.10.31 — Cartes, liens permanents et curseur vivant
- Journal de bord 1.4 : date normale dans le titre, 4 thèmes, animations, modèles, favoris, corbeille, impression/export, série de jours, démarrage intelligent (nouvelle entrée ou quart de nuit), heure ajoutée dans le texte, curseur vivant, aperçus de liens + « Rendre permanent » via l'Archiveur, panneau « Mes liens ».
- Grimoire 1.5 : vue en cartes, carte des sujets animée (F8), aperçus de liens + liens permanents.
- Archiveur : conversion accélérée par la carte graphique (NVENC/QSV/MF, repli processeur), barre de progression, storyboard automatique, collections avec classement suggéré, « Envoyer au Grimoire ».
- Tableau de bord et menu de l'icône réordonnés (outils courants en haut, serveurs en bas), barre de défilement, fenêtres ouvertes agrandies.

## v1.1 — 2026.10.24 — Journal de bord
- Nouveau Journal de bord, Padawan plus vivant (dolphin3:8b), recherche dans le journal.

## v1.0 — 2026.10.24 — Première version publique
- Première publication de la Padawan Suite : une trousse d'outils Windows gratuite, en français, réunie derrière une seule icône près de l'horloge.
- Au menu : Padawan IA (IA locale avec Ollama), Tableau de bord, Premiers pas, Recherche Padawan (`Ctrl+Alt+R`), Coffre Padawan, Archiveur, Grimoire, Arsenal, Gestionnaire de fichiers, Messager, Facteur, Chantier et Rétro.
- Installateur `Padawan-Setup.exe` sans droits d'administrateur ni compte, et version `Padawan-Projet.zip` (même contenu).
