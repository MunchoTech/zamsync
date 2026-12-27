"""Network logger: records what a mobile connection actually does, every few minutes.

Runs on a laptop (tethered to a phone) or directly on Android in Termux.
Standard library only.

  python logger/probe.py --server http://YOUR_SERVER:8080 --operator mtn --out data/real/mtn.jsonl
  python logger/probe.py --server http://127.0.0.1:8080 --operator test --once     # quick check

Each probe writes one JSON line:
  ts, operator, ok, connect_ms, rtt_ms, up_kbps, down_kbps, bytes_used, error,
  plus battery and network type when Termux:API is installed.

Data budget: with the defaults (every 5 minutes, 16 kB up, 32 kB down) a probe
uses about 50 kB, roughly 14 MB a day or 430 MB a month per SIM.

On Android: install Termux and Termux:API from F-Droid, then
  pkg install python termux-api
  termux-wake-lock            # stop Android from killing the logger
and run the command above inside Termux. Keep the phone where a field worker
would be, not on your desk on campus Wi-Fi: mobile data only.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse


def _termux(cmd: str) -> dict | list | None:
    if not shutil.which(cmd):
        return None
    try:
        out = subprocess.run([cmd], capture_output=True, text=True, timeout=8).stdout
        return json.loads(out) if out.strip() else None
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
        return None


def device_context() -> dict:
    ctx: dict = {}
    batt = _termux("termux-battery-status")
    if isinstance(batt, dict):
        ctx["battery_pct"] = batt.get("percentage")
        ctx["plugged"] = batt.get("plugged")
    info = _termux("termux-telephony-deviceinfo")
    if isinstance(info, dict):
        ctx["network_operator"] = info.get("network_operator_name")
        ctx["network_type"] = info.get("data_network_type")
    cells = _termux("termux-telephony-cellinfo")
    if isinstance(cells, list):
        reg = [c for c in cells if c.get("registered")]
        if reg:
            ctx["signal_dbm"] = reg[0].get("dbm")
    return ctx


def probe(server: str, up_bytes: int, down_bytes: int, timeout: float) -> dict:
    url = urlparse(server)
    host = url.hostname or "localhost"
    port = url.port or (443 if url.scheme == "https" else 80)
    conn_cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    rec: dict = {"ts": round(time.time(), 3), "ok": False, "connect_ms": None, "rtt_ms": None,
                 "up_kbps": None, "down_kbps": None, "bytes_used": 0, "error": None}
    conn = None
    try:
        t0 = time.perf_counter()
        socket.create_connection((host, port), timeout=timeout).close()
        rec["connect_ms"] = round((time.perf_counter() - t0) * 1000, 1)

        conn = conn_cls(host, port, timeout=timeout)
        rtts = []
        for _ in range(3):
            t0 = time.perf_counter()
            conn.request("GET", "/ping")
            conn.getresponse().read()
            rtts.append((time.perf_counter() - t0) * 1000)
        rec["rtt_ms"] = round(sorted(rtts)[1], 1)        # median of three
        rec["ok"] = True
        rec["bytes_used"] += 3 * 300

        body = os.urandom(up_bytes)
        t0 = time.perf_counter()
        conn.request("POST", "/upload", body=body, headers={"Content-Type": "application/octet-stream"})
        conn.getresponse().read()
        secs = time.perf_counter() - t0
        rec["up_kbps"] = round(up_bytes * 8 / 1000 / secs, 1)
        rec["bytes_used"] += up_bytes + 400

        t0 = time.perf_counter()
        conn.request("GET", f"/blob?size={down_bytes}")
        got = len(conn.getresponse().read())
        secs = time.perf_counter() - t0
        rec["down_kbps"] = round(got * 8 / 1000 / secs, 1)
        rec["bytes_used"] += got + 400
    except Exception as exc:  # any failure is data, not a crash
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
    finally:
        if conn is not None:
            conn.close()
    return rec


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", required=True, help="e.g. https://probe.example.org")
    ap.add_argument("--operator", required=True, help="label for this SIM, e.g. mtn, airtel, zamtel")
    ap.add_argument("--interval", type=float, default=300.0, help="seconds between probes")
    ap.add_argument("--up-bytes", type=int, default=16_000)
    ap.add_argument("--down-bytes", type=int, default=32_000)
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--out", default="probes.jsonl")
    ap.add_argument("--once", action="store_true", help="run one probe and exit")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    used = 0
    while True:
        started = time.time()
        rec = probe(args.server, args.up_bytes, args.down_bytes, args.timeout)
        rec.update(operator=args.operator, interval_s=args.interval, **device_context())
        used += rec["bytes_used"]
        with out.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        state = "ok" if rec["ok"] else "FAIL"
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {args.operator} {state} rtt={rec['rtt_ms']}ms "
              f"up={rec['up_kbps']}kbps down={rec['down_kbps']}kbps used={used / 1e6:.2f}MB "
              f"{rec['error'] or ''}", flush=True)
        if args.once:
            break
        time.sleep(max(1.0, args.interval - (time.time() - started)))


if __name__ == "__main__":
    main()
