#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
youtube_lyrics.py — Extraction robuste de paroles depuis un lien YouTube (sans ffmpeg requis).

Stratégie multi-niveaux :
  1. Validation stricte de l'URL YouTube (extraction video_id 11 caractères, anti-SSRF).
  2. Récupération métadonnées + sous-titres (manuels prioritaires, puis automatiques JSON3/VTT)
     via yt-dlp (ou repli HTTP natif Python si yt-dlp absent).
  3. Repli description : si l'auteur a collé les paroles dans la description, extraction propre.
  4. Repli Audio IA : téléchargement de la piste audio brute (.m4a/.webm) en cache local
     (data/yt_cache/) pour décodage natif WebAudio + transcription Whisper côté régie.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import yt_dlp  # type: ignore
except Exception:
    yt_dlp = None

YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YT_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}
HALLU_RE = re.compile(
    r"(?:^\[.*\]$|^♪+$|sous-titr|merci d'avoir regard|amara\.org|abonnez-vous|thanks for watching|musique|music|applause)",
    re.I,
)


def extract_video_id(raw_url: str) -> str:
    """Extrait l'ID vidéo YouTube (11 caractères) depuis une URL valide ou un ID nu, sinon ''."""
    s = (raw_url or "").strip()
    if not s:
        return ""
    if YT_ID_RE.match(s):
        return s
    if not re.match(r"^https?://", s, re.I):
        s = "https://" + s
    try:
        u = urllib.parse.urlsplit(s)
    except Exception:
        return ""
    host = (u.hostname or "").lower()
    if host not in YT_HOSTS:
        return ""
    if host.endswith("youtu.be"):
        cand = u.path.strip("/").split("/")[0]
        return cand if YT_ID_RE.match(cand) else ""
    qs = urllib.parse.parse_qs(u.query)
    if "v" in qs and qs["v"] and YT_ID_RE.match(qs["v"][0]):
        return qs["v"][0]
    parts = [p for p in u.path.split("/") if p]
    for idx, seg in enumerate(parts):
        if seg in ("shorts", "live", "embed", "v") and idx + 1 < len(parts):
            cand = parts[idx + 1]
            if YT_ID_RE.match(cand):
                return cand
    return ""


def clean_song_title(title: str, channel: str = "") -> str:
    """Nettoie le titre YouTube des mentions parasites (Official Video, Lyrics, HD...)."""
    t = re.sub(r"\s*[\(\[](?:official\s*(?:music\s*)?video|clip\s*officiel|lyrics?|paroles?|audio|hd|4k|live)[^\)\]]*[\)\]]", "", title or "", flags=re.I)
    t = re.sub(r"\s+\|\s+.*$", "", t).strip(" -–—|")
    return t or title or "Chant YouTube"


def _clean_caption_line(txt: str) -> str:
    t = html.unescape(re.sub(r"<[^>]+>", " ", txt or ""))
    t = re.sub(r"\[[^\]]+\]", " ", t)
    t = t.replace("♪", " ").replace("♫", " ")
    t = re.sub(r"\s+", " ", t).strip()
    if not t or HALLU_RE.search(t):
        return ""
    return t


def parse_json3_captions(raw_json: str) -> str:
    """Parse des sous-titres YouTube format json3 en strophes propres sans doublons roulants."""
    try:
        data = json.loads(raw_json)
    except Exception:
        return ""
    lines: list[str] = []
    breaks: list[bool] = []
    last_end_ms = 0
    for ev in data.get("events") or []:
        segs = ev.get("segs") or []
        txt = "".join(str(s.get("utf8") or "") for s in segs).replace("\n", " ")
        cleaned = _clean_caption_line(txt)
        if not cleaned:
            continue
        if lines and (cleaned == lines[-1] or cleaned.lower() == lines[-1].lower()):
            continue
        # Gère le sous-titrage roulant YouTube où la ligne suivante étend la précédente
        if lines and cleaned.lower().startswith(lines[-1].lower()) and len(cleaned) - len(lines[-1]) <= 40:
            lines[-1] = cleaned
            continue
        t_start = int(ev.get("tStartMs") or 0)
        gap = t_start - last_end_ms if lines else 0
        lines.append(cleaned)
        breaks.append(gap >= 1600)
        last_end_ms = t_start + int(ev.get("dDurationMs") or 2000)
    return format_lines_into_stanzas(lines, breaks)


def parse_vtt_captions(raw_vtt: str) -> str:
    """Parse des sous-titres WebVTT / SRT en strophes propres sans doublons."""
    lines: list[str] = []
    for raw in raw_vtt.replace("\r", "").splitlines():
        s = raw.strip()
        if not s or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or "-->" in s or s.isdigit():
            continue
        cleaned = _clean_caption_line(s)
        if not cleaned:
            continue
        if lines and (cleaned == lines[-1] or cleaned.lower() == lines[-1].lower()):
            continue
        if lines and cleaned.lower().startswith(lines[-1].lower()):
            lines[-1] = cleaned
            continue
        lines.append(cleaned)
    return format_lines_into_stanzas(lines)


def format_lines_into_stanzas(lines: list[str], breaks: list[bool] | None = None, max_per_stanza: int = 4) -> str:
    """Regroupe des lignes de paroles en strophes lisibles (4 lignes max par bloc)."""
    stanzas: list[list[str]] = []
    cur: list[str] = []
    for idx, line in enumerate(lines):
        if breaks and idx < len(breaks) and breaks[idx] and cur:
            stanzas.append(cur)
            cur = []
        cur.append(line)
        if len(cur) >= max_per_stanza:
            stanzas.append(cur)
            cur = []
    if cur:
        stanzas.append(cur)
    return "\n\n".join("\n".join(st) for st in stanzas)


def extract_lyrics_from_description(desc: str) -> str:
    """Tente d'extraire des paroles collées dans une description YouTube (hors liens/hashtags)."""
    if not desc:
        return ""
    blocks = []
    cur = []
    url_re = re.compile(r"https?://|www\.|@|#[A-Za-z0-9_]+|\b(?:subscribe|abonnez|suivez|follow|instagram|facebook|tiktok|spotify|apple\s*music|deezer|contact|email|copyright|©|℗)\b", re.I)
    for raw in desc.replace("\r", "").splitlines():
        s = raw.strip()
        if not s:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        if url_re.search(s) or len(s) > 110:
            if len(cur) < 2:
                cur = []
            continue
        # Ignore les marqueurs "01:23 Intro"
        if re.match(r"^\d{1,2}:\d{2}\b", s):
            continue
        cur.append(s)
    if cur:
        blocks.append(cur)

    # Ne retient que s'il y a une vraie structure de paroles (au moins 6 lignes en strophes)
    good = [b for b in blocks if 2 <= len(b) <= 12]
    total_lines = sum(len(b) for b in good)
    if total_lines >= 8 and len(good) >= 2:
        return "\n\n".join("\n".join(b) for b in good)
    return ""


def _pick_caption_track(subs_dict: dict, pref_lang: str) -> tuple[str, dict] | None:
    if not subs_dict:
        return None
    order = []
    if pref_lang:
        order.extend([pref_lang, f"{pref_lang}-orig"])
    for code in ("fr", "fr-FR", "fr-CA", "en", "en-US", "pt", "es", "ln", "sw"):
        if code not in order:
            order.append(code)
    for lang in order:
        if lang in subs_dict and subs_dict[lang]:
            fmts = subs_dict[lang]
            for ext in ("json3", "vtt", "srv1"):
                for f in fmts:
                    if f.get("ext") == ext and f.get("url"):
                        return lang, f
    # Sinon première langue disponible
    for lang, fmts in subs_dict.items():
        if not fmts:
            continue
        for ext in ("json3", "vtt"):
            for f in fmts:
                if f.get("ext") == ext and f.get("url"):
                    return lang, f
    return None


def _http_get_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _extract_native_watch(vid: str) -> dict:
    """Repli 100 % pur Python (sans yt-dlp) via la page watch YouTube (titre + sous-titres/description)."""
    watch_url = f"https://www.youtube.com/watch?v={vid}&hl=fr"
    page = _http_get_text(watch_url, timeout=12)
    m = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;", page)
    if not m:
        return {}
    try:
        pr = json.loads(m.group(1))
    except Exception:
        return {}
    vd = pr.get("videoDetails") or {}
    caps = (((pr.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}).get("captionTracks")) or []
    return {
        "title": vd.get("title") or "",
        "channel": vd.get("author") or "",
        "duration": int(vd.get("lengthSeconds") or 0),
        "description": vd.get("shortDescription") or "",
        "caption_tracks": caps,
    }


def prune_cache(cache_dir: Path, max_files: int = 10, max_age_days: int = 7) -> int:
    """Supprime les pistes audio en cache trop anciennes ou excédentaires pour éviter d'encombrer le disque."""
    if not cache_dir.is_dir():
        return 0
    now = time.time()
    cutoff = now - max_age_days * 86400
    audios = sorted(cache_dir.glob("*.audio.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for idx, p in enumerate(audios):
        try:
            stale = p.stat().st_mtime < cutoff
            if idx >= max_files or stale:
                vid = p.name.split(".audio.", 1)[0]
                p.unlink(missing_ok=True)
                (cache_dir / f"{vid}.meta.json").unlink(missing_ok=True)
                removed += 1
        except Exception:
            pass
    return removed


def capabilities() -> dict:
    return {"ytdlp": yt_dlp is not None, "nativeFallback": True}


def fetch_youtube_lyrics(raw_url: str, cache_dir: Path, mode: str = "auto", pref_lang: str = "fr") -> dict:
    """
    Extrait les paroles ou prépare l'audio d'une vidéo YouTube.
    mode:
      - 'auto'  : sous-titres manuels/auto -> paroles description -> téléchargement audio pour Whisper
      - 'subs'  : sous-titres / description uniquement
      - 'audio' : télécharge directement la piste audio (.m4a/.webm) pour transcription Whisper
    """
    vid = extract_video_id(raw_url)
    if not vid:
        return {"ok": False, "error": "Lien YouTube invalide (collez une URL youtube.com ou youtu.be)."}

    cache_dir.mkdir(parents=True, exist_ok=True)
    prune_cache(cache_dir)
    cached_meta = cache_dir / f"{vid}.meta.json"
    info = None
    title = ""
    channel = ""
    duration = 0
    description = ""

    # 1. Lecture info sans téléchargement vidéo lourd
    if yt_dlp is not None:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "extract_flat": False,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
        except Exception as exc:
            info = None
            yt_err = str(exc)
        else:
            yt_err = ""
    else:
        yt_err = ""

    if info:
        title = clean_song_title(info.get("title") or "", info.get("channel") or info.get("uploader") or "")
        channel = info.get("channel") or info.get("uploader") or ""
        duration = int(info.get("duration") or 0)
        description = info.get("description") or ""
    else:
        nat = {}
        try:
            nat = _extract_native_watch(vid)
        except Exception:
            nat = {}
        if nat:
            title = clean_song_title(nat.get("title") or "", nat.get("channel") or "")
            channel = nat.get("channel") or ""
            duration = int(nat.get("duration") or 0)
            description = nat.get("description") or ""

    # 2. Sous-titres & Description (si mode in ('auto', 'subs'))
    if mode in ("auto", "subs"):
        # 2a. Sous-titres manuels (yt-dlp) -> priorité absolue
        if info:
            for src_key, src_label in (("subtitles", "Sous-titres officiels YouTube"), ("automatic_captions", "Sous-titres auto YouTube")):
                # En mode auto, préfère vérifier description avant sous-titres automatiques (souvent meilleurs s'il y a des paroles collées)
                if src_key == "automatic_captions":
                    desc_lyr = extract_lyrics_from_description(description)
                    if desc_lyr:
                        return {"ok": True, "videoId": vid, "title": title, "channel": channel, "duration": duration, "source": "description", "sourceLabel": "Paroles détectées dans la description", "lyrics": desc_lyr}
                pick = _pick_caption_track(info.get(src_key) or {}, pref_lang)
                if pick:
                    lang_used, fmt = pick
                    try:
                        raw_sub = _http_get_text(fmt["url"])
                        lyr = parse_json3_captions(raw_sub) if fmt.get("ext") == "json3" else parse_vtt_captions(raw_sub)
                        if lyr and len(lyr.splitlines()) >= 2:
                            return {
                                "ok": True,
                                "videoId": vid,
                                "title": title,
                                "channel": channel,
                                "duration": duration,
                                "lang": lang_used,
                                "source": "subs",
                                "sourceLabel": f"{src_label} ({lang_used})",
                                "lyrics": lyr,
                            }
                    except Exception:
                        pass

        # 2b. Description (si pas déjà vérifiée)
        desc_lyr = extract_lyrics_from_description(description)
        if desc_lyr:
            return {"ok": True, "videoId": vid, "title": title, "channel": channel, "duration": duration, "source": "description", "sourceLabel": "Paroles détectées dans la description", "lyrics": desc_lyr}

        # 2c. Sous-titres natifs sans yt-dlp
        if not info:
            try:
                nat = _extract_native_watch(vid)
                for tr in nat.get("caption_tracks") or []:
                    base_u = tr.get("baseUrl") or ""
                    if not base_u:
                        continue
                    vcode = tr.get("languageCode") or ""
                    if pref_lang and vcode != pref_lang and any((t.get("languageCode") or "").startswith(pref_lang) for t in nat.get("caption_tracks") or []):
                        continue
                    raw_sub = _http_get_text(base_u + "&fmt=json3")
                    lyr = parse_json3_captions(raw_sub)
                    if lyr:
                        return {"ok": True, "videoId": vid, "title": title or clean_song_title(nat.get("title") or ""), "channel": channel, "duration": duration, "lang": vcode, "source": "subs", "sourceLabel": f"Sous-titres YouTube ({vcode})", "lyrics": lyr}
            except Exception:
                pass

        if mode == "subs":
            return {"ok": False, "error": "Aucun sous-titre ni paroles trouvés dans cette vidéo (essayez le mode Auto / Audio IA)."}

    # 3. Téléchargement piste audio pour transcription Whisper locale (navigateur WebAudio)
    if yt_dlp is None:
        return {"ok": False, "error": "Aucun sous-titre disponible et yt-dlp n'est pas installé pour extraire l'audio."}

    # Vérifie si l'audio est déjà en cache local
    existing = sorted(cache_dir.glob(f"{vid}.audio.*"))
    audio_file = existing[0] if existing and existing[0].stat().st_size > 10000 else None

    if audio_file is None:
        if duration and duration > 1800:
            return {"ok": False, "error": f"Vidéo trop longue ({duration // 60} min — limite 30 min pour la transcription audio directe)."}
        out_tpl = str(cache_dir / f"{vid}.audio.%(ext)s")
        dl_opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
            "outtmpl": out_tpl,
        }
        try:
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                dl_info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
                if dl_info and not title:
                    title = clean_song_title(dl_info.get("title") or "", dl_info.get("channel") or "")
                    duration = int(dl_info.get("duration") or 0)
        except Exception as exc:
            msg = str(exc)
            if "Sign in" in msg or "bot" in msg.lower():
                return {"ok": False, "error": "YouTube a bloqué le téléchargement automatique pour cette vidéo — utilisez un fichier audio/vidéo local (.mp3/.mp4)."}
            return {"ok": False, "error": f"Téléchargement audio impossible : {msg[:180]}"}
        found = sorted(cache_dir.glob(f"{vid}.audio.*"))
        audio_file = found[0] if found else None

    if audio_file is None or not audio_file.is_file():
        return {"ok": False, "error": yt_err or "Fichier audio introuvable après téléchargement."}

    cached_meta.write_text(json.dumps({"videoId": vid, "title": title, "duration": duration, "file": audio_file.name}, ensure_ascii=False), encoding="utf-8")
    return {
        "ok": True,
        "needsWhisper": True,
        "videoId": vid,
        "title": title or "Chant YouTube",
        "channel": channel,
        "duration": duration,
        "audioUrl": f"/api/yt-audio/{urllib.parse.quote(audio_file.name)}",
        "source": "audio",
        "sourceLabel": "Audio YouTube prêt pour transcription Whisper",
    }
