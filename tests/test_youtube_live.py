# -*- coding: utf-8 -*-
"""
tests/test_youtube_live.py — Tests unitaires & HTTP anti-SSRF pour YouTube Live Monitor.
"""

import http.server
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import serveur
import youtube_live


SAMPLE_WATCH_HTML = '''<!DOCTYPE html><html><head></head><body>
<script>
ytcfg.set({"INNERTUBE_API_KEY":"AIzaSyTestKey1234567890ABCDEFG","INNERTUBE_CLIENT_VERSION":"2.20250201.00.00"});
var ytInitialPlayerResponse = {
  "videoDetails": {
    "videoId": "dQw4w9WgXcQ",
    "title": "Culte de Dimanche — En direct",
    "author": "MCCS Grenoble",
    "isLive": true,
    "isLiveContent": true,
    "viewCount": "342"
  },
  "microformat": {
    "playerMicroformatRenderer": {
      "liveBroadcastDetails": {"isLiveNow": true}
    }
  }
};
var ytInitialData = {
  "contents": {
    "twoColumnWatchNextResults": {
      "results": {
        "results": {
          "contents": [
            {
              "videoPrimaryInfoRenderer": {
                "viewCount": {
                  "videoViewCountRenderer": {
                    "isLive": true,
                    "viewCount": {"runs": [{"text": "342 "}, {"text": "spectateurs actuels"}]}
                  }
                }
              }
            }
          ]
        }
      },
      "conversationBar": {
        "liveChatRenderer": {
          "isReplay": false,
          "continuations": [
            {"reloadContinuationData": {"continuation": "CHAT_CONT_TOKEN_1"}}
          ]
        }
      }
    }
  }
};
</script>
</body></html>'''


SAMPLE_CHAT_JSON = {
    "continuationContents": {
        "liveChatContinuation": {
            "continuations": [
                {"invalidationContinuationData": {"continuation": "CHAT_CONT_TOKEN_2", "timeoutMs": 3200}}
            ],
            "actions": [
                {
                    "addChatItemAction": {
                        "item": {
                            "liveChatTextMessageRenderer": {
                                "id": "MSG_1",
                                "authorName": {"simpleText": "Sœur Marie"},
                                "message": {"runs": [{"text": "Amen ! Quelle grâce ce matin."}]},
                                "timestampText": {"simpleText": "10:15"},
                                "authorBadges": [],
                            }
                        }
                    }
                },
                {
                    "addChatItemAction": {
                        "item": {
                            "liveChatPaidMessageRenderer": {
                                "id": "MSG_2",
                                "authorName": {"simpleText": "Frère Paul"},
                                "purchaseAmountText": {"simpleText": "20,00 €"},
                                "message": {"runs": [{"text": "Soutien pour la mission !"}]},
                                "timestampText": {"simpleText": "10:16"},
                                "authorBadges": [
                                    {"liveChatAuthorBadgeRenderer": {"icon": {"iconType": "MODERATOR"}}}
                                ],
                            }
                        }
                    }
                },
            ],
        }
    }
}


SAMPLE_META_JSON = {
    "actions": [
        {
            "updateViewershipAction": {
                "viewCount": {
                    "videoViewCountRenderer": {
                        "isLive": True,
                        "originalViewCount": "418",
                        "viewCount": {"runs": [{"text": "418 "}, {"text": "spectateurs"}]},
                    }
                }
            }
        },
        {
            "updateToggleButtonTextAction": {
                "buttonId": "TOGGLE_BUTTON_ID_TYPE_LIKE",
                "defaultText": {"simpleText": "125"},
            }
        },
    ],
    "continuation": {"timedContinuationData": {"continuation": "META_CONT_2", "timeoutMs": 6000}},
}


class YouTubeLiveParserTests(unittest.TestCase):
    def test_parse_live_source_valid_formats(self):
        v1 = youtube_live.parse_live_source("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(v1["kind"], "video")
        self.assertEqual(v1["video_id"], "dQw4w9WgXcQ")

        v2 = youtube_live.parse_live_source("https://youtu.be/dQw4w9WgXcQ?si=test")
        self.assertEqual(v2["video_id"], "dQw4w9WgXcQ")

        v3 = youtube_live.parse_live_source("https://www.youtube.com/live/dQw4w9WgXcQ?feature=share")
        self.assertEqual(v3["video_id"], "dQw4w9WgXcQ")

        h1 = youtube_live.parse_live_source("@MCCS_Grenoble")
        self.assertEqual(h1["kind"], "handle")
        self.assertEqual(h1["watch_url"], "https://www.youtube.com/@MCCS_Grenoble/live")

        c1 = youtube_live.parse_live_source("UC1234567890123456789012")
        self.assertEqual(c1["kind"], "channel")
        self.assertEqual(c1["watch_url"], "https://www.youtube.com/channel/UC1234567890123456789012/live")

    def test_parse_live_source_rejects_ssrf(self):
        for bad in (
            "http://127.0.0.1:8800/api/cmd",
            "https://evil.com/watch?v=dQw4w9WgXcQ",
            "https://user:pass@www.youtube.com/watch?v=dQw4w9WgXcQ",
            "file:///C:/Windows/win.ini",
            "https://169.254.169.254/latest/meta-data",
        ):
            with self.assertRaises(ValueError):
                youtube_live.parse_live_source(bad)

    def test_parse_watch_chat_and_metadata(self):
        info = youtube_live.parse_watch_page(SAMPLE_WATCH_HTML)
        self.assertEqual(info["videoId"], "dQw4w9WgXcQ")
        self.assertEqual(info["channelName"], "MCCS Grenoble")
        self.assertTrue(info["isLive"])
        self.assertEqual(info["viewers"], 342)
        self.assertEqual(info["chatContinuation"], "CHAT_CONT_TOKEN_1")

        msgs, next_c, wait_ms = youtube_live.parse_chat_response(SAMPLE_CHAT_JSON)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["author"], "Sœur Marie")
        self.assertEqual(msgs[1]["kind"], "superchat")
        self.assertEqual(msgs[1]["role"], "mod")
        self.assertEqual(msgs[1]["amount"], "20,00 €")
        self.assertEqual(next_c, "CHAT_CONT_TOKEN_2")
        self.assertEqual(wait_ms, 3200)

        meta = youtube_live.parse_metadata_response(SAMPLE_META_JSON)
        self.assertEqual(meta["viewers"], 418)
        self.assertEqual(meta["likes"], "125")
        self.assertEqual(meta["continuation"], "META_CONT_2")

    def test_monitor_poll_dedup(self):
        calls = []

        def fake_fetch(url, payload):
            calls.append(url)
            if "get_live_chat" in url:
                return json.dumps(SAMPLE_CHAT_JSON)
            if "updated_metadata" in url:
                return json.dumps(SAMPLE_META_JSON)
            return SAMPLE_WATCH_HTML

        mon = youtube_live.YouTubeLiveMonitor(fetcher=fake_fetch)
        try:
            st = mon.connect("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
            self.assertTrue(st["connected"])
            self.assertTrue(st["live"])
            changed, _ = mon._poll_once()
            self.assertTrue(changed)
            st2 = mon.status()
            self.assertEqual(st2["viewers"], 418)
            self.assertEqual(len(st2["messages"]), 2)
            # Poll encore avec mêmes IDs -> pas de doublons
            mon._poll_once()
            self.assertEqual(len(mon.status()["messages"]), 2)
        finally:
            mon.disconnect()


class YouTubeLiveHttpTests(unittest.TestCase):
    def setUp(self):
        serveur.YT_LIVE.disconnect()
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), serveur.Handler)
        self.port = self.srv.server_port
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        serveur.YT_LIVE.disconnect()
        self.srv.shutdown()
        self.srv.server_close()

    def test_local_yt_live_endpoints(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/yt-live", timeout=3) as r:
            self.assertEqual(r.status, 200)
            data = json.loads(r.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertFalse(data["connected"])

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/yt-live",
            data=json.dumps({"action": "connect", "source": "https://evil.com/abc"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 400)

        # Remote non-local client must get 403 on GET & POST /api/yt-live
        with mock.patch.object(serveur.Handler, "_is_local_client", return_value=False):
            with self.assertRaises(urllib.error.HTTPError) as ctx_g:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/yt-live", timeout=3)
            self.assertEqual(ctx_g.exception.code, 403)
            req_p = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/api/yt-live",
                data=json.dumps({"action": "disconnect"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_p:
                urllib.request.urlopen(req_p, timeout=3)
            self.assertEqual(ctx_p.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
