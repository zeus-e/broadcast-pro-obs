# Configuration SignPath Foundation (Signature Windows gratuite Open Source)

Ce dépôt est déjà préparé pour **SignPath Foundation** (`https://signpath.org`) avec :
- Une licence Open Source OSI : `LICENSE` (MIT)
- Un `.gitignore` strict qui bloque l'envoi des fichiers privés (`vendeur_licences/`, `licence.key`, `data/`, `config_regie.json`, bibles sous droits d'auteur et visuels locaux)
- Un téléchargement automatique des modèles vocaux hors ligne en CI : `scripts/fetch_vendor.py`
- Un workflow GitHub Actions en deux passes (`MCCS_Broadcast_Pro.exe` puis `Setup_Broadcast_Pro.exe`) : `.github/workflows/release.yml`

---

## Étapes à effectuer sur GitHub et SignPath Foundation

### 1. Publier le dépôt public sur GitHub
1. Créez un nouveau dépôt **Public** sur GitHub (ex. `votre-compte/mccs-broadcast-pro`).
2. Depuis ce dossier (`regie-culte-obs`), initialisez Git et vérifiez avant tout `push` qu'aucun fichier sensible n'apparaît :
   ```powershell
   git init
   git status
   ```
   Vérifiez notamment l'absence totale de `vendeur_licences`, `licence.key`, `data`, `MNB2020.json`, `NVI2011.json` et `vendor`.
3. Faites le premier commit et poussez sur `main` :
   ```powershell
   git add .
   git commit -m "Initial open-source release setup for SignPath Foundation"
   git branch -M main
   git remote add origin https://github.com/<votre-compte>/<votre-depot>.git
   git push -u origin main
   ```

### 2. Faire la demande gratuite sur SignPath Foundation
1. Rendez-vous sur `https://signpath.org` (**Apply for Open Source signing**).
2. Indiquez l'URL du dépôt GitHub public, confirmez la licence **MIT** (`LICENSE`), et décrivez le projet (*régie vidéo gratuite et open-source pour OBS Studio destinée aux églises*).
3. Dans l'interface SignPath (après validation de votre organisation) :
   - Liez votre dépôt GitHub dans **SignPath › Organizations › Projects › Source Control**.
   - Vérifiez que la **Default Artifact Configuration** accepte une archive `.zip` contenant un `.exe` à signer par Authenticode (ex. `<zip-file><pe-file path="*.exe" /></zip-file>`).
   - Activez deux **Signing Policies** : `test-signing` (pour tester sur `workflow_dispatch`) et `release-signing` (pour les releases officielles).

### 3. Configurer les clés dans GitHub
Dans votre dépôt GitHub (**Settings › Secrets and variables › Actions**) :
- **Repository secret** :
  - `SIGNPATH_API_TOKEN` : le jeton API généré depuis votre utilisateur CI dans SignPath.
- **Repository variables** :
  - `SIGNPATH_ORGANIZATION_ID` : l'UUID de votre organisation SignPath.
  - `SIGNPATH_PROJECT_SLUG` : le *slug* du projet créé dans SignPath.

### 4. Tester puis publier une release signée
1. Onglet **Actions › Build & Sign Release (SignPath Foundation) › Run workflow** avec `test-signing` pour vérifier le pipeline complet.
2. Quand tout passe au vert, créez une **Release** GitHub (tag `v1.0.0`) : le workflow signera automatiquement `MCCS_Broadcast_Pro.exe`, générera `Setup_Broadcast_Pro.exe` et `MCCS_Broadcast_Pro_Client.zip`, signera `Setup_Broadcast_Pro.exe`, puis les joindra à la release.

> **Important (règle Open Source SignPath Foundation)** : l'application publiée dans ce dépôt est 100 % gratuite et Open Source sous licence MIT (sans verrou de licence ni filigrane) ; les contributions complémentaires peuvent porter sur les services (installation sur site, formation des équipes média, personnalisation de scènes OBS et support dédié pour les églises).
