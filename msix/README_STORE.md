# Publication Microsoft Store (MSIX) — Broadcast Pro

Ce dossier contient les modèles nécessaires pour générer le paquet `.msix` de **Broadcast Pro** destiné au Microsoft Store (où Microsoft signe gratuitement et automatiquement le paquet lors de la certification, sans alerte SmartScreen).

## 1. Créer votre compte développeur gratuit
1. Ouvrez **[storedeveloper.microsoft.com](https://storedeveloper.microsoft.com)** et choisissez **Individual developer (free)** (gratuit, sans frais d’inscription).
2. Connectez-vous avec votre compte Microsoft et validez la vérification d’identité (pièce d’identité + selfie).
3. Dans **Partner Center**, créez une nouvelle application et réservez son nom (ex. `Broadcast Pro`).

## 2. Copier vos identifiants Partner Center
Dans Partner Center, allez dans **Gestion des produits › Identité du produit** (*Product Identity*) et notez :
- `Package/Identity/Name` → mettez-le dans `identity_name` de `msix/msix_config.json`
- `Package/Identity/Publisher` (`CN=...`) → mettez-le dans `publisher` de `msix/msix_config.json`
- `Package/Properties/PublisherDisplayName` → mettez-le dans `publisher_display_name`

## 3. Générer le fichier `.msix`
Après avoir compilé l’application (`python build_release.py --no-setup`), exécutez :

```powershell
.\.venv\Scripts\python.exe scripts\build_msix.py
```

Le paquet prêt pour le Microsoft Store est créé dans :
`dist\Broadcast_Pro_1.0.0.0_x64.msix`

### (Optionnel) Tester localement avant l’envoi
Pour tester l’installation MSIX sur votre propre PC :
```powershell
.\.venv\Scripts\python.exe scripts\build_msix.py --test-sign
```
Puis suivez la notice Windows (importez `build\msix_test_cert\BroadcastPro_Test.cer` dans *Ordinateur local › Autorités de certification racines de confiance*, ou activez le Mode développeur) et double-cliquez sur le `.msix`.

## 4. Remarques pour la soumission Partner Center
- **Capacité `runFullTrust`** : lors de la soumission, Partner Center demande pourquoi `runFullTrust` est utilisé. Réponse recommandée :
  > *Broadcast Pro is a Win32 broadcast control tool for OBS Studio. It runs a local HTTP server (`127.0.0.1:8800`) for OBS Browser Source overlays and local-network tablet control, connects locally to OBS WebSocket (`127.0.0.1:4455`), and embeds Microsoft Edge WebView2.*
- **Politique de confidentialité** : utilisez le lien vers `PRIVACY.md` de votre dépôt GitHub (`https://github.com/zeus-e/broadcast-pro-obs/blob/main/PRIVACY.md`).
- **Stockage des données** : dans un paquet MSIX, [licence.py](../licence.py) écrit déjà dans `%LOCALAPPDATA%\BroadcastPro` (jamais dans `WindowsApps`).
