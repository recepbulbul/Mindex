"""Canlı modun gerçek Binance akışıyla uçtan uca denemesi (F4/F5). `mindex serve` 8000'de açıkken:
python live_e2e.py [mevcut-deney-id]
Kural ajanlarıyla canlı deney kurar ve başlatır, 90 sn WebSocket dinler, zaman çizelgesini okur."""

import asyncio
import json
import sys
import time
import urllib.error
import urllib.request

import websockets

API = "http://127.0.0.1:8000/api"
creds = dict(line.strip().split("=", 1) for line in open(r"C:\Users\Renicames\mindex-llm\researcher-hesap.txt") if "=" in line)


def call(method: str, path: str, body=None, token=None):  # type: ignore[no-untyped-def]
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:600]


status, login = call("POST", "/auth/login", {"email": creds["email"], "password": creds["password"]})
assert status == 200, (status, login)
token = login["token"]

if len(sys.argv) > 1:
    exp_id = sys.argv[1]
else:
    status, exp = call(
        "POST",
        "/experiments",
        {
            "name": "Canlı uçtan uca deneme (gerçek Binance)",
            "mode": "live",
            "condition": "C0",
            "startDate": "2026-11-20",
            "endDate": None,
            "assets": ["BTC", "ETH", "SOL", "BNB", "XRP"],
            "agentIds": ["buy-hold-btc", "equal-weight", "ma-cross"],
            "seed": 1,
            "commissionRate": 0.001,
            "slippageBps": 5,
        },
        token,
    )
    print("olustur:", status, exp if status != 201 else exp["id"])
    assert status == 201
    exp_id = exp["id"]
    print("baslat:", call("POST", f"/experiments/{exp_id}/start", None, token)[0])


async def listen() -> None:
    kinds: dict[str, int] = {}
    lags: list[float] = []
    first_tick = None
    async with websockets.connect(f"ws://127.0.0.1:8000/api/ws/experiments/{exp_id}") as ws:
        await ws.send(json.dumps({"token": token}))
        end = time.time() + 90
        while time.time() < end:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=end - time.time()))
            except TimeoutError:
                break
            kind = msg.get("type", "?")
            kinds[kind] = kinds.get(kind, 0) + 1
            if kind == "status":
                print("status:", json.dumps(msg, ensure_ascii=False)[:300])
            if kind == "tick":
                first_tick = first_tick or msg
    print("mesaj sayilari (90 sn):", kinds)
    if first_tick:
        print("ilk tick:", json.dumps(first_tick, ensure_ascii=False)[:700])


asyncio.run(listen())
status, exp = call("GET", f"/experiments/{exp_id}", None, token)
print("deney:", status, {k: exp.get(k) for k in ("status", "lastDay", "startDate", "mode")} if status == 200 else exp)
status, tl = call("GET", f"/experiments/{exp_id}/timeline", None, token)
if status == 200:
    days = tl.get("days") or tl.get("timeline") or []
    print("zaman cizelgesi anahtarlari:", list(tl)[:12], "gun sayisi:", len(days))
    if days:
        print("ilk gun:", json.dumps(days[0], ensure_ascii=False)[:400])
        print("son gun:", json.dumps(days[-1], ensure_ascii=False)[:400])
else:
    print("timeline:", status, tl)
print("deney id:", exp_id)
