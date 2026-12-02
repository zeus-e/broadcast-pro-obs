# Régie OBS — Culte MCCS Grenoble (100 % hors ligne)

Pilotez versets, chants, bandeaux et programme **depuis un dock dans OBS Studio**, sans changer d'application.

## 1. Démarrage rapide

1. **Bibles** : copiez vos modules BibleShow dans `bibles_source/` (`LSG1910.bib`, `MNB2020.bib`, `NVI2011.bib`, `KJV1769.bib`), puis :
   ```
   python -m venv .venv && .venv\Scripts\activate
   pip install -r requirements.txt
   python convert_bibleshow.py
   ```
   → crée `bibles/*.json` + `bibles/index.json`. (`python convert_bibleshow.py --inspect LSG1910.bib` affiche les tables si un module a une structure inattendue.)
2. **Serveur local** (indispensable, voir §5) : double-clic sur `lancer_regie.bat` (ou `python serveur.py`). Laissez la fenêtre ouverte.
3. **Dock OBS** : *Docks › Docks de navigateur personnalisés* → Nom `Régie MCCS`, URL `http://localhost:8800/dock.html`.
4. **Scènes** : voir §3.

## 2. Contenu du dossier

| Fichier | Rôle |
|---|---|
| `dock.html` | Régie (5 onglets, Aperçu privé / En direct, raccourcis, voix) |
| `overlay.html` | Calque transparent 1920×1080 : versets, chants, bandeaux |
| `programme.html` | Affiche 1920×1080 modifiable en direct + export PNG |
| `common.js` | Noyau partagé (palette, BroadcastChannel, IndexedDB/localStorage) |
| `books_i18n.js` | 66 livres FR / Lingala / Portugais / Anglais + analyse des références (tapées ou dictées) |
| `convert_bibleshow.py` | `.bib` (Access Jet 4) → `.json`, via `access-parser` (pur Python) |
| `voice_bridge.py` | Secours vocal Python (`faster-whisper`, `ws://localhost:8765`) |
| `serveur.py`, `lancer_regie.bat` | Serveur local 127.0.0.1 (aucun accès Internet) |
| `sw.js` | Met en cache la bibliothèque vocale pour l'usage hors ligne |
| `generer_scenes_obs.py` | Analyse d'OBS + génère la copie sécurisée et la collection modèle |
| `collection_scenes_obs.json` | Collection modèle : 7 scènes + scène imbriquée « Caméra » + audio global |
| `obs/` | Rapport `analyse_obs.md` et copie sécurisée de votre collection |
| `tests/` | Tests (`node tests/test_refs.js`, `node tests/cdp_test.js`) |

## 3. Scènes OBS

`python generer_scenes_obs.py` (lecture seule dans OBS) :

- Rapport de votre configuration : `obs/analyse_obs.md`.
- **Copie sécurisée** de chaque collection existante : `obs/<nom>_MCCS_copie.json`. L'original n'est jamais modifié. Dans la copie, chaque scène reçoit **tout en haut** `MCCS Overlay` (visible) et `MCCS Programme` (masqué : cochez l'œil pour l'afficher).
- **Collection modèle** `collection_scenes_obs.json` : *Avant-culte, Louange, Prédication, Prédication + Versets, Clôture, Fin de culte, Pause / Standby* + scène imbriquée *Caméra* + audio global (Audio du bureau, Micro/Aux). Chaque scène n'utilise que le type d'overlay utile (`?show=lower`, `?show=lower,song`, `?show=lower,verse`).

Pour les importer : fermez OBS, lancez `python generer_scenes_obs.py --installer` (copie sous un nouveau nom, n'écrase rien) ou *Collection de scènes › Importer*, puis choisissez la collection. Dans la scène « Caméra », sélectionnez votre périphérique de capture.

## 4. Utilisation en direct

| Touche | Action |
|---|---|
| `↑` / `Retour arrière` | Précédent (aperçu) |
| `↓` / `Espace` | Suivant (aperçu) |
| `Entrée` | Envoyer l'aperçu à l'antenne |
| `Échap` | Effacer l'écran |
| `Ctrl+Entrée` | Envoyer à l'antenne même depuis un champ de saisie |

Dans le champ de recherche biblique : `Entrée` charge l'aperçu, un 2ᵉ `Entrée` l'envoie à l'antenne. Les bandeaux ont un bouton **Aperçu** et un bouton **Afficher**.

## 5. Pourquoi un petit serveur local ?

Les pages ouvertes en `file://` n'ont pas d'origine commune dans le navigateur d'OBS : `BroadcastChannel`, `IndexedDB` et le micro ne fonctionneraient pas entre le dock et les sources. `serveur.py` écoute **uniquement sur 127.0.0.1** et sert ce dossier ; tout reste sur l'ordinateur. Pour changer de port : `python serveur.py --port 8801` puis adaptez les URL (et `--base` du générateur de scènes).

## 6. Reconnaissance vocale

- **Dans le dock** (onglet *Style & Micro*) : *Activer le modèle vocal* télécharge **une seule fois** `Xenova/whisper-tiny` (≈ 40 Mo) et la bibliothèque `@huggingface/transformers` ; ils sont ensuite en cache (Cache API + service worker) et fonctionnent sans Internet. **Cette première activation nécessite une connexion.**
- La voix **ne charge que l'Aperçu** (références dictées en mode Parole, titre de chant en mode Louange) ; l'antenne exige `Entrée` ou le bouton *Afficher*.
- **Si OBS bloque le micro** : lancez `python voice_bridge.py` (après `pip install faster-whisper sounddevice websockets numpy`). Le dock bascule seul sur le pont. Le pont n'accepte que les connexions venant de `http://localhost:8800`.
- Whisper *tiny* est rapide mais approximatif ; pour plus de précision, utilisez le pont avec `--modele small`.

## 7. Charte graphique

Seules les couleurs officielles sont utilisées dans `overlay.html` et `programme.html` : `#141A5E`, `#0B1D6E → #15329C`, `#2A175E`, `#F5D033` (+ filet `#D4AF37 → #F5D033`), `#FFFFFF`. Les logos FOW / MCCS, les 3 icônes et l'image de fond s'importent dans *Style & Micro* (IndexedDB, hors ligne) ; des pastilles de remplacement aux couleurs de la charte s'affichent tant qu'ils ne sont pas importés.
