# MCCS Broadcast Pro — OBS Studio Worship & Broadcast Controller

[![Get it from Microsoft](https://get.microsoft.com/images/en-us%20dark.svg)](https://apps.microsoft.com/detail/9NQ8CP3QTGK4)

📘 **Nouveau sur Broadcast Pro ?** Consultez le **[Mode d’emploi pas à pas pour débutants (FR)](LISEZMOI.md)** ou téléchargez le **[Guide PDF illustré (5 pages)](docs/Mode_Emploi_Broadcast_Pro_Debutant.pdf)**.

**MCCS Broadcast Pro** is a free, local-first, Open-Source (MIT) broadcast control suite designed for OBS Studio, churches, and live community events.

## Features
- **Bilingual Bible Projection (OBS Lower-Thirds):** Instant reference & full-text search across public-domain and user-imported Bible modules (`.bib` / `.json`), with side-by-side dual-language display and auto-fitting columns (`overlay.html`).
- **Song Lyrics & Service Cue List (*Conducteur*):** Verse-by-verse or line-by-line lyrics control, reusable announcements, presets, countdown timer, and news ticker.
- **AI Song Lyrics Transcription (Offline Whisper + YouTube):** Built-in local Whisper speech-to-text (`vendor/`) for offline Bible lookup and local audio transcription, plus subtitle/audio lyrics extraction from YouTube URLs (`youtube_lyrics.py`).
- **Beginner & Pro Modes + Accessibility:** Guided *Mode Débutant* for first-time operators alongside full *Interface Pro*, keyboard navigation, and ARIA accessibility.
- **Stage Monitor & Screen 2 / ATEM Output:** Real-time stage confidence monitor (`retour.html`), HD schedule export (`programme.html`), and secondary monitor / ATEM fullscreen output.
- **OBS WebSocket & LAN Tablet Mode:** Direct scene switching and status monitoring (`ws://127.0.0.1:4455`), plus proposal/control mode for room assistants over local Wi-Fi.

## Downloads & Distribution
- **Microsoft Store (Recommended — Officially Signed):** Install directly on Windows 10/11 from the [Microsoft Store](https://apps.microsoft.com/detail/9NQ8CP3QTGK4) (no SmartScreen warning, automatic updates). Packaging manifests and build script are included in [`msix/`](msix/README_STORE.md) (`scripts/build_msix.py`).
- **Windows Installers & Portable Archives:** Published on the [GitHub Releases](https://github.com/zeus-e/broadcast-pro-obs/releases) page (`Setup_Broadcast_Pro.exe` and `MCCS_Broadcast_Pro_Client.zip`).
- Builds are produced transparently from this public repository using [GitHub Actions](https://github.com/zeus-e/broadcast-pro-obs/actions).
- Please review our [Privacy Policy](PRIVACY.md) and [MIT License](LICENSE).

## Quick Start (From Source)
1. Install Python 3.12+ and run:
   ```powershell
   pip install -r requirements.txt
   python scripts/fetch_vendor.py
   python serveur.py
   ```
2. See [LISEZMOI.md](LISEZMOI.md) for detailed French setup instructions, or run `python MCCS_Broadcast_Pro.py` for the desktop window.

## Author, Mission & Contact
Developed by **Betsaleel_lna** — **Ministère Chrétien du Combat Spirituel (Siège de Grenoble)** to help churches use OBS Studio more effectively and enjoy greater freedom in their broadcasts.

- Questions, feature ideas, collaboration, or custom software development: **<Adonnayndalago@gmail.com>**
