# Broadcast Pro — OBS Studio Worship & Broadcast Controller

**Broadcast Pro** is a free, 100% offline, Open-Source (MIT) broadcast control suite designed for OBS Studio and live church/community events.

## Features
- **Bilingual Bible Projection (OBS Lower-Thirds):** Instant reference & full-text search across public-domain and user-imported Bible modules (`.bib` / `.json`), with side-by-side dual-language display.
- **Song Lyrics & Service Cue List (*Conducteur*):** Verse-by-verse or line-by-line lyrics control, reusable announcements, presets, countdown timer, and news ticker.
- **Live Schedule Poster & Stage Display (`retour.html`):** Real-time stage confidence monitor for speakers with timer and private alerts, plus HD schedule export (`programme.html`).
- **OBS WebSocket & LAN Tablet Mode:** Direct scene switching and status monitoring (`ws://127.0.0.1:4455`), plus read-only/proposal mode for room assistants over local Wi-Fi.
- **Offline Speech Recognition:** Built-in local Whisper speech-to-text (`vendor/`) for hands-free Bible reference lookup with zero cloud dependency.

## Downloads
Pre-built Windows installers and portable archives are published on the [GitHub Releases](https://github.com/zeus-e/broadcast-pro-obs/releases) page.

## Code Signing & Security
Free code signing on Windows is provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Builds are produced transparently and deterministically from this public repository using [GitHub Actions](https://github.com/zeus-e/broadcast-pro-obs/actions).
- Please review our [Privacy Policy](PRIVACY.md) and [MIT License](LICENSE).

## Quick Start (From Source)
1. Install Python 3.12+ and run:
   ```powershell
   pip install -r requirements.txt
   python scripts/fetch_vendor.py
   python serveur.py
   ```
2. See [LISEZMOI.md](LISEZMOI.md) for detailed French setup instructions.
