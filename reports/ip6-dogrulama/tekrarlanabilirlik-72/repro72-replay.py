"""#72: yakalanan gerçek karar isteklerini aynı sunucuya farklı geçmişlerle yeniden gönderir.
Soru: aynı istek, sunucunun önbelleğinde ne olduğuna göre farklı yanıt alıyor mu?
Kullanım: python repro72-replay.py <port> <on|off> <bodies.jsonl> <çıktı.json>
Üç sıra dener: özgün sıra, ters sıra, her istek art arda iki kez. Her istek için 4 yanıt toplar."""

import json
import sys
import urllib.request

port, mode, src, dst = sys.argv[1:5]
bodies = [json.loads(line) for line in open(src, encoding="utf-8") if line.strip()]
url = f"http://localhost:{port}/v1/chat/completions"


def ask(body: dict) -> str:  # type: ignore[type-arg]
    if mode == "off":
        body = {**body, "cache_prompt": False}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["choices"][0]["message"]["content"]


n = len(bodies)
answers: list[list[str]] = [[] for _ in range(n)]
for i in range(n):  # özgün sıra
    answers[i].append(ask(bodies[i]))
for i in reversed(range(n)):  # ters sıra
    answers[i].append(ask(bodies[i]))
for i in range(n):  # art arda iki kez: ikincide önbellek tam eşleşir
    answers[i].append(ask(bodies[i]))
    answers[i].append(ask(bodies[i]))
differ = [i for i, a in enumerate(answers) if len(set(a)) > 1]
json.dump({"mode": mode, "n": n, "differ": differ, "answers": answers}, open(dst, "w", encoding="utf-8"), ensure_ascii=False)
print(f"cache_prompt={mode}: {n} istek, 4'er yanıt; yanıtları birbirinden farklı olan istek sayısı: {len(differ)} {differ[:20]}", flush=True)
