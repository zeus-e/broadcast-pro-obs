# -*- coding: utf-8 -*-
"""
tests/test_performance.py — Suite de tests de charge, latence et non-blocage en live.

Simule des conditions réelles de culte en direct :
  1. Rafales de commandes régie (/api/cmd + /api/state) sous concurrence.
  2. Multi-écrans SSE (/api/events) recevant des diffusions simultanées.
  3. Résilience face à des clients Wi-Fi figés / lents (éviction sans bloquer la régie).
  4. Tempête de messages YouTube Live Chat (2 000 messages + dédup).
  5. Cache & saturation de la vue multiple OBS (cap à 64 entrées, latence sub-15 ms).
  6. Benchmarks CPU Frontend (fitFont, 10k events, Bible LSG1910 31k versets).
  7. Endurance mémoire & fuite de threads (400 requêtes mixtes + tracemalloc).
"""

import http.client
import json
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import serveur
import youtube_live


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


class TestLivePerformance(unittest.TestCase):
    METRICS: dict = {}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp.name)
        self._orig_cfg = serveur.CONFIG_FILE
        self._orig_state = serveur.STATE_FILE
        self._orig_logos = serveur.LOGOS_DIR
        self._orig_cache = serveur._STATE_CACHE
        self._orig_cache_key = serveur._STATE_CACHE_KEY

        serveur.CONFIG_FILE = tmp_path / "config_regie.json"
        serveur.STATE_FILE = tmp_path / "state_regie.json"
        serveur.LOGOS_DIR = tmp_path / "logos"
        serveur.LOGOS_DIR.mkdir(parents=True, exist_ok=True)
        serveur._STATE_CACHE = None
        serveur._STATE_CACHE_KEY = None
        serveur.YT_LIVE.disconnect()

        self.srv = serveur.Server(("127.0.0.1", 0), serveur.Handler)
        self.port = self.srv.server_port
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        try:
            serveur.YT_LIVE.disconnect()
            self.srv.shutdown()
            self.srv.server_close()
        finally:
            serveur.CONFIG_FILE = self._orig_cfg
            serveur.STATE_FILE = self._orig_state
            serveur.LOGOS_DIR = self._orig_logos
            serveur._STATE_CACHE = self._orig_cache
            serveur._STATE_CACHE_KEY = self._orig_cache_key
            self._tmp.cleanup()

    def _http_req(self, method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            raw = json.dumps(body).encode("utf-8") if body is not None else None
            hdrs = {"Content-Type": "application/json"} if raw is not None else {}
            conn.request(method, path, body=raw, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, data
        finally:
            conn.close()

    def test_01_burst_cmd_and_state_cache(self):
        latencies_cmd: list[float] = []
        latencies_state: list[float] = []
        errors: list[str] = []
        lock = threading.Lock()

        def worker(idx: int):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                for step in range(75):
                    seq = idx * 75 + step
                    payload = json.dumps({
                        "msg": {"t": "show", "target": "live", "payload": {"kind": "song", "seq": seq}},
                        "statePatch": {"live": {"seq": seq, "title": f"Cantique {seq}"}},
                    }).encode("utf-8")
                    t0 = time.perf_counter()
                    conn.request("POST", "/api/cmd", body=payload, headers={"Content-Type": "application/json"})
                    r = conn.getresponse()
                    r.read()
                    dt = (time.perf_counter() - t0) * 1000.0
                    with lock:
                        if r.status != 200:
                            errors.append(f"cmd status={r.status}")
                        latencies_cmd.append(dt)
            except Exception as exc:
                with lock:
                    errors.append(repr(exc))
            finally:
                conn.close()

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(worker, range(4)))
        total_s = time.perf_counter() - t_start

        for _ in range(100):
            t0 = time.perf_counter()
            st, raw = self._http_req("GET", "/api/state")
            latencies_state.append((time.perf_counter() - t0) * 1000.0)
            self.assertEqual(st, 200)
            parsed = json.loads(raw.decode("utf-8"))
            self.assertIn("live", parsed)

        self.assertEqual(errors, [])
        self.assertEqual(len(latencies_cmd), 300)
        p95_cmd = _pct(latencies_cmd, 95)
        p95_st = _pct(latencies_state, 95)
        rps = 300.0 / max(total_s, 1e-6)
        TestLivePerformance.METRICS["cmd_burst"] = {
            "count": 300,
            "rps": round(rps, 1),
            "p50_ms": round(statistics.median(latencies_cmd), 2),
            "p95_ms": round(p95_cmd, 2),
            "state_p95_ms": round(p95_st, 2),
        }
        self.assertGreater(rps, 80.0)
        self.assertLess(p95_cmd, 60.0)
        self.assertLess(p95_st, 25.0)

    def test_02_sse_multi_screen_fanout(self):
        num_clients = 12
        num_events = 80
        sockets: list[socket.socket] = []
        recv_counts = [0] * num_clients
        recv_lat: list[float] = []
        done = threading.Event()
        rlock = threading.Lock()

        def reader(i: int, sock: socket.socket):
            buf = b""
            sock.settimeout(3.0)
            while not done.is_set():
                try:
                    chunk = sock.recv(8192)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n\n" in buf:
                        line, buf = buf.split(b"\n\n", 1)
                        if line.startswith(b"data: "):
                            msg = json.loads(line[6:].decode("utf-8"))
                            if msg.get("t") == "perf_tick":
                                dt = (time.perf_counter() - msg["ts"]) * 1000.0
                                with rlock:
                                    recv_counts[i] += 1
                                    recv_lat.append(dt)
                except socket.timeout:
                    continue
                except OSError:
                    break

        threads = []
        try:
            for i in range(num_clients):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=3.0)
                s.sendall(b"GET /api/events HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
                hdr = b""
                while b"\r\n\r\n" not in hdr:
                    hdr += s.recv(1024)
                sockets.append(s)
                t = threading.Thread(target=reader, args=(i, s), daemon=True)
                t.start()
                threads.append(t)

            # Laisser les : ok initiaux arriver
            time.sleep(0.08)
            for seq in range(num_events):
                serveur.broadcast_sse({"t": "perf_tick", "seq": seq, "ts": time.perf_counter()})
                time.sleep(0.001)

            deadline = time.perf_counter() + 4.0
            while time.perf_counter() < deadline:
                with rlock:
                    if sum(recv_counts) >= num_clients * num_events:
                        break
                time.sleep(0.02)
        finally:
            done.set()
            for s in sockets:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                s.close()
            for t in threads:
                t.join(timeout=1.5)

        total_deliv = sum(recv_counts)
        self.assertEqual(total_deliv, num_clients * num_events)
        p95_sse = _pct(recv_lat, 95)
        TestLivePerformance.METRICS["sse_fanout"] = {
            "clients": num_clients,
            "deliveries": total_deliv,
            "p95_ms": round(p95_sse, 2),
        }
        self.assertLess(p95_sse, 80.0)

        # Vérifier qu'aucun client SSE fantôme ne subsiste
        deadline = time.perf_counter() + 2.0
        while time.perf_counter() < deadline and len(serveur.SSE_CLIENTS) > 0:
            serveur.broadcast_sse({"t": "noop"})
            time.sleep(0.05)
        self.assertEqual(len(serveur.SSE_CLIENTS), 0)

    def test_03_stalled_sse_clients_evicted_nonblocking(self):
        # 3 sockets connectés à /api/events qui remplissent leur buffer puis ne lisent JAMAIS plus (Wi-Fi figé)
        # tandis qu'un client sain lit en continu dans son thread.
        stalled: list[socket.socket] = []
        healthy = None
        h_done = threading.Event()
        h_buf = bytearray()
        h_lock = threading.Lock()
        h_thread = None
        try:
            for _ in range(3):
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(2.0)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
                s.connect(("127.0.0.1", self.port))
                s.sendall(b"GET /api/events HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
                hdr = b""
                while b"\r\n\r\n" not in hdr:
                    hdr += s.recv(1024)
                stalled.append(s)

            healthy = socket.create_connection(("127.0.0.1", self.port), timeout=3.0)
            healthy.sendall(b"GET /api/events HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
            hdr = b""
            while b"\r\n\r\n" not in hdr:
                hdr += healthy.recv(1024)

            def read_healthy():
                healthy.settimeout(0.5)
                while not h_done.is_set():
                    try:
                        chunk = healthy.recv(65536)
                        if not chunk:
                            break
                        with h_lock:
                            h_buf.extend(chunk)
                    except socket.timeout:
                        continue
                    except OSError:
                        break

            h_thread = threading.Thread(target=read_healthy, daemon=True)
            h_thread.start()
            time.sleep(0.05)

            # Envoie 450 diffusions (~4 KB chacune) : sature TCP + queue=200 des clients figés
            pad = "A" * 4096
            t0 = time.perf_counter()
            for seq in range(450):
                serveur.broadcast_sse({"t": "storm", "seq": seq, "pad": pad})
                if seq % 15 == 0:
                    time.sleep(0.002)
            bcast_ms = (time.perf_counter() - t0) * 1000.0

            deadline = time.perf_counter() + 4.0
            got_last = False
            while time.perf_counter() < deadline:
                with h_lock:
                    if b'"seq": 449' in h_buf or b'"seq":449' in h_buf:
                        got_last = True
                        break
                time.sleep(0.01)

            with serveur.SSE_LOCK:
                alive = len(serveur.SSE_CLIENTS)

            self.assertTrue(got_last)
            self.assertEqual(alive, 1)
            self.assertLess(bcast_ms, 1500.0)
            TestLivePerformance.METRICS["stalled_eviction"] = {
                "bcast450_ms": round(bcast_ms, 2),
                "remaining_clients": alive,
            }
        finally:
            h_done.set()
            for s in stalled:
                s.close()
            if healthy:
                try:
                    healthy.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                healthy.close()
            if h_thread:
                h_thread.join(timeout=1.5)

    def test_04_youtube_live_chat_storm(self):
        poll_idx = {"i": 0}

        def fake_fetch(url: str, payload: dict | None):
            if "get_live_chat" in url:
                i = poll_idx["i"]
                poll_idx["i"] += 1
                actions = []
                for j in range(100):
                    mid = f"M_{i}_{j}" if j < 85 else f"M_0_{j}"  # 15% doublons
                    actions.append({
                        "addChatItemAction": {
                            "item": {
                                "liveChatTextMessageRenderer": {
                                    "id": mid,
                                    "authorName": {"simpleText": f"Membre_{j}"},
                                    "message": {"runs": [{"text": f"Amen Gloire à Dieu #{i}-{j}"}]},
                                    "timestampText": {"simpleText": "10:30"},
                                    "authorBadges": [],
                                }
                            }
                        }
                    })
                return json.dumps({
                    "continuationContents": {
                        "liveChatContinuation": {
                            "continuations": [{"timedContinuationData": {"continuation": f"C_{i+1}", "timeoutMs": 3000}}],
                            "actions": actions,
                        }
                    }
                })
            if "updated_metadata" in url:
                return json.dumps({
                    "actions": [{"updateViewershipAction": {"viewCount": {"videoViewCountRenderer": {"isLive": True, "originalViewCount": "950"}}}}],
                    "continuation": {"timedContinuationData": {"continuation": "MC_1", "timeoutMs": 5000}},
                })
            return (
                '{"INNERTUBE_API_KEY":"AIzaSyStressKey1234567890ABCDEF",'
                '"INNERTUBE_CLIENT_VERSION":"2.20250201.00.00"}'
                'var ytInitialPlayerResponse = {"videoDetails":{"videoId":"dQw4w9WgXcQ","isLive":true,"title":"Live"}};'
                'var ytInitialData = {"contents":{"twoColumnWatchNextResults":{"conversationBar":'
                '{"liveChatRenderer":{"continuations":[{"reloadContinuationData":{"continuation":"C_0"}}]}}}}};'
            )

        mon = youtube_live.YouTubeLiveMonitor(fetcher=fake_fetch)
        try:
            mon.connect("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
            t0 = time.perf_counter()
            for _ in range(20):
                mon._poll_once()
            dt_ms = (time.perf_counter() - t0) * 1000.0
            st = mon.status()
            self.assertEqual(len(st["messages"]), 120)
            self.assertLessEqual(len(mon._seen_ids), 400)
            self.assertLess(dt_ms, 500.0)
            TestLivePerformance.METRICS["yt_chat_storm"] = {
                "raw_messages": 2000,
                "poll20_ms": round(dt_ms, 2),
                "kept_messages": len(st["messages"]),
            }
        finally:
            mon.disconnect()

    def test_05_multiview_cache_bound_and_latency(self):
        bridge = serveur.ObsWsBridge()
        now = time.monotonic()
        with bridge._lock:
            bridge._sock = object()
            bridge._state["connected"] = True
            bridge._state["scenes"] = [f"Scene_{i}" for i in range(24)]
            for i in range(100):
                bridge._shot_cache[f"scenes:Scene_{i}"] = (now - (0.01 * i), f"data:image/jpeg;base64,AAA{i}")

        lat: list[float] = []
        for _ in range(40):
            t0 = time.perf_counter()
            res = bridge.get_multiview(targets=[f"Scene_{i}" for i in range(20)], kind="scenes", max_age=2.0)
            lat.append((time.perf_counter() - t0) * 1000.0)
            self.assertTrue(res["connected"])
            self.assertEqual(len(res["shots"]), 20)

        with bridge._lock:
            cache_len = len(bridge._shot_cache)
        p95 = _pct(lat, 95)
        self.assertLessEqual(cache_len, 64)
        self.assertLess(p95, 15.0)
        TestLivePerformance.METRICS["multiview_cache"] = {
            "cache_len_capped": cache_len,
            "p95_ms": round(p95, 2),
        }

    def test_06_frontend_and_bible_benchmark(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "bench_frontend.js")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
        marker = "BENCH_JSON:"
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith(marker)), "")
        self.assertTrue(line, msg=proc.stdout)
        TestLivePerformance.METRICS["frontend"] = json.loads(line[len(marker):])

    def test_07_endurance_memory_and_threads(self):
        tracemalloc.start()
        try:
            # Warmup initial
            self._http_req("GET", "/dock.html")
            self._http_req("GET", "/overlay.html")
            self._http_req("GET", "/api/state")
            snap1, _ = tracemalloc.get_traced_memory()
            threads_before = threading.active_count()

            routes = [
                ("GET", "/dock.html", None),
                ("GET", "/overlay.html", None),
                ("GET", "/api/state", None),
                ("GET", "/api/yt-live", None),
                ("GET", "/api/obs-multiview", None),
                ("POST", "/api/cmd", {"msg": {"t": "ping"}, "statePatch": {"live": {"k": 1}}}),
            ]
            for i in range(300):
                m, p, b = routes[i % len(routes)]
                st, _ = self._http_req(m, p, b)
                self.assertEqual(st, 200)
                if i % 15 == 0:
                    s = socket.create_connection(("127.0.0.1", self.port), timeout=2.0)
                    s.sendall(b"GET /api/events HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
                    s.recv(512)
                    s.close()

            time.sleep(0.15)
            serveur.broadcast_sse({"t": "gc_flush"})
            time.sleep(0.05)
            snap2, peak = tracemalloc.get_traced_memory()
            threads_after = threading.active_count()
        finally:
            tracemalloc.stop()

        delta_mb = (snap2 - snap1) / (1024.0 * 1024.0)
        peak_mb = peak / (1024.0 * 1024.0)
        thread_delta = threads_after - threads_before
        TestLivePerformance.METRICS["endurance"] = {
            "requests": 320,
            "heap_delta_mb": round(delta_mb, 2),
            "heap_peak_mb": round(peak_mb, 2),
            "thread_delta": thread_delta,
        }
        self.assertLess(delta_mb, 10.0)
        self.assertLessEqual(thread_delta, 3)

    @classmethod
    def tearDownClass(cls):
        if cls.METRICS:
            print("\n=== PERFORMANCE REPORT ===")
            print(json.dumps(cls.METRICS, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    unittest.main()
