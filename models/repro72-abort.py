"""#72: yarıda kesilen (iptal edilen) bir üretim, sunucunun SONRAKİ yanıtlarını değiştiriyor mu?
Kullanım: python repro72-abort.py <port> <bodies.jsonl> <baseline.json> <çıktı.json> [mode]
Her denemede: istek i gönderilir ve ABORT_AFTER sn sonra bağlantı kapatılır (süreç öldürmenin sunucudaki
karşılığı); sonra i yeniden, ardından i+1 ve i+2 tam olarak sorulur ve kesintisiz temel yanıtlarla karşılaştırılır.
mode=plain: olduğu gibi. mode=nocache-first: kesintiden sonraki ilk istek `cache_prompt: false` ile gider."""

import http.client
import json
import sys
import time
import urllib.request

port, src, base, dst = sys.argv[1:5]
mode = sys.argv[5] if len(sys.argv) > 5 else "plain"
ABORT_AFTER = 2.5
bodies = [json.loads(line) for line in open(src, encoding="utf-8") if line.strip()]
baseline = [a[0] for a in json.load(open(base, encoding="utf-8"))["answers"]]


def ask(body: dict, **extra) -> str:  # type: ignore[type-arg,no-untyped-def]
    req = urllib.request.Request(
        f"http://localhost:{port}/v1/chat/completions",
        data=json.dumps({**body, **extra}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def abort(body: dict) -> None:  # type: ignore[type-arg]
    conn = http.client.HTTPConnection("localhost", int(port), timeout=300)
    conn.request("POST", "/v1/chat/completions", body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    time.sleep(ABORT_AFTER)
    conn.sock.close()  # yanıt beklenmeden bağlantı kesilir
    time.sleep(1.0)


results = []
for i in range(0, len(bodies) - 2, 3):
    abort(bodies[i])
    first = {"cache_prompt": False} if mode == "nocache-first" else {}
    got = [ask(bodies[i], **first), ask(bodies[i + 1]), ask(bodies[i + 2])]
    same = [got[k] == baseline[i + k] for k in range(3)]
    results.append({"i": i, "same": same})
    print(i, same, flush=True)
n = len(results)
summary = {"mode": mode, "trials": n, "differs_any": sum(1 for r in results if not all(r["same"])),
           "differs_by_position": [sum(1 for r in results if not r["same"][k]) for k in range(3)]}
json.dump({"summary": summary, "results": results}, open(dst, "w", encoding="utf-8"))
print(summary, flush=True)
