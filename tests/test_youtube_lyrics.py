#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import youtube_lyrics as yl


def main():
    # 1. URL validation & anti-SSRF
    assert yl.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert yl.extract_video_id("https://youtu.be/dQw4w9WgXcQ?si=abc") == "dQw4w9WgXcQ"
    assert yl.extract_video_id("https://music.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert yl.extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert yl.extract_video_id("https://evil.example/watch?v=dQw4w9WgXcQ") == ""
    assert yl.extract_video_id("http://127.0.0.1:8800/watch?v=dQw4w9WgXcQ") == ""
    assert yl.extract_video_id("file:///etc/passwd") == ""

    # 2. Title cleaning
    assert yl.clean_song_title("Tu es Bon (Official Video) | Église") == "Tu es Bon"
    assert yl.clean_song_title("Saint Esprit [Lyrics FR]") == "Saint Esprit"

    # 3. JSON3 rolling caption cleanup & stanza grouping
    raw_json3 = json.dumps({
        "events": [
            {"tStartMs": 0, "dDurationMs": 1500, "segs": [{"utf8": "♪ [Musique] ♪"}]},
            {"tStartMs": 2000, "dDurationMs": 1800, "segs": [{"utf8": "Notre Dieu est grand"}]},
            {"tStartMs": 2600, "dDurationMs": 2000, "segs": [{"utf8": "Notre Dieu est grand et digne"}]},
            {"tStartMs": 4800, "dDurationMs": 2000, "segs": [{"utf8": "De recevoir la louange"}]},
            {"tStartMs": 9000, "dDurationMs": 2000, "segs": [{"utf8": "Alléluia"}]},
            {"tStartMs": 11200, "dDurationMs": 2000, "segs": [{"utf8": "Sous-titres par Amara.org"}]},
        ]
    })
    parsed = yl.parse_json3_captions(raw_json3)
    assert "Notre Dieu est grand et digne\nDe recevoir la louange\n\nAlléluia" == parsed, repr(parsed)

    # 4. VTT cleanup
    raw_vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nJésus règne\n\n00:00:03.500 --> 00:00:05.000\nJésus règne à jamais\n"
    assert yl.parse_vtt_captions(raw_vtt) == "Jésus règne à jamais"

    # 5. Description lyrics extraction
    desc = (
        "Abonnez-vous https://example.com\n"
        "@eglise #louange\n\n"
        "Couplet 1\nTu es fidèle Seigneur\nChaque matin je vois ta grâce\nTon amour ne faillit jamais\n\n"
        "Refrain\nSaint est ton nom\nToute la terre chante ta gloire\nNous t'adorons Éternel\n\n"
        "Suivez-nous sur Instagram"
    )
    lyr = yl.extract_lyrics_from_description(desc)
    assert "Tu es fidèle Seigneur" in lyr and "https://" not in lyr and "Instagram" not in lyr, repr(lyr)

    # 6. Cache pruning keeps newest max_files and cleans older files
    import tempfile, os, time
    with tempfile.TemporaryDirectory() as td:
        tp = Path(td)
        for i in range(4):
            af = tp / f"vid{i:07d}1234.audio.m4a"
            mf = tp / f"vid{i:07d}1234.meta.json"
            af.write_bytes(b"x")
            mf.write_text("{}", encoding="utf-8")
            t = time.time() - (4 - i) * 100
            os.utime(af, (t, t))
        removed = yl.prune_cache(tp, max_files=2, max_age_days=7)
        assert removed == 2 and len(list(tp.glob("*.audio.*"))) == 2

    print("OK   tests youtube_lyrics (URL/anti-SSRF, titres, json3/vtt, description, cache prune)")


if __name__ == "__main__":
    main()
