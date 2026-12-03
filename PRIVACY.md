# Privacy Policy — Broadcast Pro

**Broadcast Pro** is an offline-first desktop and local-network broadcast controller for OBS Studio.

- **No telemetry or analytics:** Broadcast Pro does not collect, track, transmit, or sell any personal data, usage metrics, crash reports, or audio/video streams to external servers.
- **100% local processing:** Speech-to-text (`vendor/` Whisper ONNX models), Bible search, song libraries, media files, and OBS WebSocket control run strictly on the user's local machine and local Wi-Fi network.
- **Optional user-initiated external fetches:** During normal offline operation, the software makes zero background outbound network requests. External connections happen only when the user explicitly submits a YouTube URL to fetch song metadata/subtitles/audio for transcription (`youtube_lyrics.py`), or when running `scripts/fetch_vendor.py` at build/setup time to download open-source Transformers.js and Whisper model files.
- **Contact:** Please open an issue on [github.com/zeus-e/broadcast-pro-obs/issues](https://github.com/zeus-e/broadcast-pro-obs/issues) for any privacy or security question.
