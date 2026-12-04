# Mode d’emploi — MCCS Broadcast Pro (Guide Débutant & Régie)

Bienvenue dans **MCCS Broadcast Pro** ! Ce guide explique étape par étape comment installer et utiliser le logiciel, **même si vous débutez complètement** en régie vidéo ou avec OBS Studio.

> 📥 **Version PDF imprimable et illustrée (5 pages avec captures annotées) :** [Mode_Emploi_Broadcast_Pro_Debutant.pdf](docs/Mode_Emploi_Broadcast_Pro_Debutant.pdf)

---

## 1. Installer le logiciel

### Option A — Microsoft Store *(recommandé, 1 clic)*
1. Installez **MCCS Broadcast Pro** depuis le [Microsoft Store](https://apps.microsoft.com/detail/9NQ8CP3QTGK4).
2. Aucune alerte Windows SmartScreen : les mises à jour se font automatiquement.

### Option B — Installateur Windows (`Setup_Broadcast_Pro.exe`)
1. Téléchargez `Setup_Broadcast_Pro.exe` depuis les [GitHub Releases](https://github.com/zeus-e/broadcast-pro-obs/releases).
2. Si Windows affiche l’écran bleu SmartScreen au tout premier lancement, cliquez sur **Informations complémentaires** → **Exécuter quand même**.

---

## 2. Premier démarrage (30 secondes)

1. Au premier lancement, l’assistant **Bienvenue — Configuration rapide de votre église** apparaît :
   - Saisissez le nom de votre église, la ville/adresse et choisissez votre couleur.
   - Cliquez sur **Enregistrer & démarrer** *(ou **Passer** pour configurer plus tard)*.
2. **Comprendre la règle d’or (Aperçu vs En direct)** :
   - En haut à gauche, vous voyez deux mini-écrans :
     - **APERÇU** : ce que **vous préparez en privé** (le public ne le voit pas encore).
     - **● EN DIRECT** : ce que **la salle / le live voit vraiment**.
   - Rien ne part à l’écran par accident : il faut cliquer sur **`AFFICHER ⏎`** (ou appuyer sur `Entrée`) pour envoyer l’aperçu en direct.
3. **Les 3 boutons en haut à droite** :
   - **`🟢 Mode Débutant` / `⚙ Interface Pro`** : cliquez sur ce bouton en haut à droite pour activer le **Mode Débutant** *(affiche le badge vert `🟢 Mode Débutant`, masque les réglages complexes pendant le culte sans jamais effacer votre configuration)*.
   - **`🎛 Mode Studio ON`** : affiche ou masque l’écran Aperçu si vous préférez travailler plus vite.
   - **`📽 Écran 2`** : ouvre directement la sortie plein écran vers un vidéoprojecteur, un deuxième écran ou un mélangeur ATEM *(même sans OBS Studio !)*.

---

## 3. Les 4 boutons essentiels pendant le culte

Sous les deux écrans, vous avez 4 commandes principales :
- **`◀ Préc.`** *(touche `↑` ou `Retour arrière`)* : passer au verset ou couplet précédent dans l’aperçu.
- **`Suiv. ▶`** *(touche `↓` ou `Espace`)* : passer au verset ou couplet suivant dans l’aperçu.
- **`AFFICHER ⏎`** *(touche `Entrée`)* : envoyer l’aperçu à l’antenne (**● EN DIRECT**).
- **`EFFACER ⎋`** *(touche `Échap`)* : retirer ce qui est affiché à l’écran.

---

## 4. Utiliser chaque onglet pas à pas

### 📖 Parole (Verset biblique)
- **Taper une référence** : écrivez par exemple `Jean 3:16` ou `Romains 8:28-30` dans la barre de recherche :
  - `1ʳᵉ Entrée` → charge en **APERÇU**
  - `2ᵉ Entrée` → envoie **● EN DIRECT**
- **Ou cliquer simplement** : utilisez les boutons **Livres → Chapitres → Versets → Texte**, puis cliquez sur un verset.
- **2 langues côte à côte** : cochez **2 versions** puis choisissez la *Bible principale (V1)* et la *Bible secondaire (V2)*.
- **Fermer le verset et son cadre** : cliquez sur le bouton rouge **`✕ Fermer`** (ou **`EFFACER ⎋`**).
- **Ajouter d’autres Bibles** : cliquez sur **`＋ Importer des Bibles (.bib / .json)…`** *(compatible BibleShow `.bib` et `.json`)*.

### 🎵 Louange (Chants & Transcription IA)
- **Créer un chant manuellement** : cliquez sur **`＋ Nouveau chant`**, entrez le titre et les paroles *(laissez une ligne vide entre chaque couplet)*, puis **Enregistrer**.
- **Récupérer les paroles d’une vidéo YouTube ou d’un MP3** :
  1. Cliquez sur **`▶ YouTube / Audio`**.
  2. Collez un lien YouTube *(ou cliquez sur **`🎵 Importer fichier audio/vidéo`**)*.
  3. Cliquez sur **`✨ Transcrire`** : le logiciel récupère les sous-titres ou transcrit l’audio localement par IA (**Whisper**, sans clé API).
  4. Vérifiez/corrigez si besoin puis cliquez sur **Enregistrer**.
- **Projeter un chant** : cliquez sur le chant dans la liste, puis sur le couplet souhaité, et appuyez sur **`Entrée`** (**`AFFICHER ⏎`**).

### 🎤 Orateur & Bandeaux
- Ajoutez vos pasteurs/intervenants dans le **Carnet d’intervenants** (`＋ Ajouter`), choisissez leur rôle (`ORATEUR DU JOUR`, `MODÉRATION`, `LOUANGE`, `ANNONCES`), puis cliquez pour afficher leur bandeau à l’écran.
- Utilisez les **6 bandeaux du culte** en dessous pour vos annonces récurrentes.

### 📋 Conducteur (Préparer le culte à l’avance)
- Pendant la semaine ou avant le culte : chargez un chant, un verset ou un bandeau en **Aperçu**, puis cliquez sur **`＋ Ajouter l’aperçu`**.
- Pendant le culte : cliquez simplement sur **`🚀 Diffuser le suivant`** pour enchaîner chaque élément dans l’ordre !

### 🎬 Médias (Images, Vidéos, GIF)
- Cliquez sur **`📁 Dossier…`** pour choisir votre dossier d’affiches ou vidéos.
- Cliquez sur un visuel pour le prévisualiser, puis **`Entrée`** pour l’envoyer à l’écran.
- Cliquez sur **`■ Couper média`** *(ou deux fois `Échap`)* pour le retirer.
- *(En Interface Pro, la zone **Scène libre façon OBS** permet aussi de placer des GIF/logos librement à l’écran et d’ajuster la **ZONE BIBLE**.)*

### 📅 Programme
- Modifiez les jours, horaires, le thème de la semaine et cliquez sur **`⬇ Exporter en PNG`** pour obtenir une affiche prête à diffuser (ou à afficher dans OBS).

### 🎛 Réglages
- **🎨 Apparence** : basculez entre **Mode Débutant** et **Interface Pro**, réglez la taille de texte, la police et le cadre Bible.
- **🎙 Micro IA** : cliquez sur **`Activer le modèle vocal`** *(1ʳᵉ fois avec Internet pour charger Whisper hors ligne)* puis cochez **Écoute vocale**. *Sécurité : la voix remplit uniquement l’**Aperçu**, jamais le direct sans votre validation.*
- **⚙ OBS & Écran 2** :
  - **OBS Studio en 1 clic** : fermez OBS Studio, cliquez sur **`✨ Installer les scènes dans OBS`**, puis rouvrez OBS → toutes les scènes (`MCCS Overlay`, `MCCS Programme`, etc.) sont prêtes sans rien écraser.
  - **Sans OBS (vidéoprojecteur / ATEM)** : choisissez votre moniteur cible, le fond (*Noir*, *Vert Chroma*, *Thème Église*) puis cliquez sur **`📽 Ouvrir Écran 2`**.
  - **Hub Partage Wi-Fi (Tablette & Écrans de la salle)** : cliquez sur **`📡 Wi-Fi`** en haut de la fenêtre (ou dans `⚙ OBS & Écran 2`) pour activer en 1 clic le partage réseau local sans redémarrer, obtenir les QR Codes et adresses IP pour projection salle, Retour Scène, Programme HD ou Tablette Assistant.

---

## 5. Raccourcis clavier utiles

| Touche | Action |
|---|---|
| `↑` ou `Retour arrière` | Verset / couplet précédent (Aperçu) |
| `↓` ou `Espace` | Verset / couplet suivant (Aperçu) |
| `Entrée` | Envoyer l’Aperçu **● EN DIRECT** (`AFFICHER`) |
| `Échap` | Effacer l’affichage à l’antenne (`EFFACER`) |
| `Ctrl + Entrée` | Envoyer directement même depuis une zone de texte |

---

## 6. Problèmes fréquents & solutions rapides

- **Rien n’apparaît sur mon live OBS** : vérifiez que le verset/chant est bien dans la fenêtre **● EN DIRECT** (pas seulement dans **APERÇU**). Vérifiez aussi que vous avez installé les scènes via `🎛 Réglages › OBS & Écran 2 › ✨ Installer les scènes dans OBS` avec OBS fermé.
- **Je veux retirer le cadre de Bible de l’écran** : cliquez sur **`✕ Fermer`** sous les versets (ou décochez *Toujours afficher le cadre Bible* dans `🎛 Réglages › Apparence`).
- **Le Mode Tablette Wi-Fi ne charge pas sur mon téléphone** : vérifiez que le PC et la tablette sont sur le **même réseau Wi-Fi** et autorisez l’accès au réseau privé si le pare-feu Windows le demande.
- **Pour les utilisateurs avancés / développeurs (depuis les sources Python)** : lancez `pip install -r requirements.txt`, `python scripts/fetch_vendor.py`, puis `python MCCS_Broadcast_Pro.py` (ou `python serveur.py`).

---

## À propos & Contact

Développé par **Betsaleel_lna** — **Ministère Chrétien du Combat Spirituel (Siège de Grenoble)** pour aider les églises à mieux utiliser OBS Studio et à être plus libres dans leur diffusion.

Pour toute question, idée d’amélioration, collaboration ou projet de développement logiciel : **Adonnayndalago@gmail.com**
