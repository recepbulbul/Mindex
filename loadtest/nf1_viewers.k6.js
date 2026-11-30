// NF1 (#16): 50 concurrent viewers on the live WebSocket, tick -> viewer p95 < 500 ms,
// errors < 1 %. Run against loadtest/server.py (see README.md):
//
//   k6 run -e LOADTEST_PASSWORD=... loadtest/nf1_viewers.k6.js
//
// tick_publish_to_viewer_ms: receipt time minus the tick's `at` (server stamp on publish).
// tick_feed_to_viewer_ms:    receipt time minus the emission time loadtest/server.py writes
//                            into the open bar's `volume` (epoch ms).
// Both use wall clocks: k6 and the server must run on the same host (or synced clocks).
import http from "k6/http";
import ws from "k6/ws";
import { check, fail } from "k6";
import { Rate, Trend } from "k6/metrics";

const BASE = __ENV.BASE_URL || "http://127.0.0.1:8765";
const VIEWERS = Number(__ENV.VIEWERS || 50);
const DURATION_S = Number(__ENV.DURATION_S || 60);
const WARMUP_S = Number(__ENV.WARMUP_S || 5);
const EMAIL = "yuk-izleyici@mindex.dev";

const publishToViewer = new Trend("tick_publish_to_viewer_ms", true);
const feedToViewer = new Trend("tick_feed_to_viewer_ms", true);
const errors = new Rate("viewer_errors");

export const options = {
  scenarios: {
    viewers: {
      executor: "per-vu-iterations",
      vus: VIEWERS,
      iterations: 1,
      maxDuration: `${WARMUP_S + DURATION_S + 30}s`,
    },
  },
  thresholds: {
    tick_publish_to_viewer_ms: ["p(95)<500"],
    tick_feed_to_viewer_ms: ["p(95)<500"],
    viewer_errors: ["rate<0.01"],
  },
  summaryTrendStats: ["count", "med", "p(95)", "p(99)", "max"],
};

// One log-in for every viewer: the API allows 20 log-ins per client address per 5 minutes.
export function setup() {
  const json = { headers: { "Content-Type": "application/json" } };
  const login = http.post(
    `${BASE}/api/auth/login`,
    JSON.stringify({ email: EMAIL, password: __ENV.LOADTEST_PASSWORD }),
    json,
  );
  if (login.status !== 200) fail(`login ${login.status}`);
  const token = login.json("token");
  let experiment = __ENV.EXPERIMENT_ID;
  if (!experiment) {
    const list = http.get(`${BASE}/api/experiments`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const live = list.json().filter((e) => e.mode === "live" && e.status === "running");
    if (live.length === 0) fail("no running live experiment");
    experiment = live[0].id;
  }
  return { token, experiment, startAt: Date.now() + WARMUP_S * 1000 };
}

// "2026-11-30T12:00:00.123456+00:00" -> epoch ms (Python's isoformat, always UTC here).
function epochMs(at) {
  const m = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d{1,3})?/.exec(at);
  return m ? Date.parse(`${m[1]}${m[2] || ""}Z`) : NaN;
}

export default function (data) {
  const url = `${BASE.replace(/^http/, "ws")}/api/ws/experiments/${data.experiment}`;
  const endAt = data.startAt + DURATION_S * 1000;
  let lastSeq = null;
  let finished = false;
  const res = ws.connect(url, {}, (socket) => {
    socket.on("open", () => {
      socket.send(JSON.stringify({ token: data.token }));
      socket.setTimeout(
        () => {
          finished = true;
          socket.close();
        },
        Math.max(1, endAt - Date.now()),
      );
    });
    socket.on("message", (raw) => {
      const now = Date.now();
      const message = JSON.parse(raw);
      const gap = lastSeq === null ? 0 : message.seq - lastSeq - 1;
      lastSeq = message.seq;
      if (now < data.startAt) return; // warm-up: the backlog's old tick, viewers connecting
      for (let i = 0; i < gap; i++) errors.add(true); // messages this viewer never got
      if (message.type !== "tick") return;
      errors.add(false);
      const at = epochMs(message.at);
      if (!isNaN(at)) publishToViewer.add(now - at);
      const sent = Math.max(...Object.values(message.candles).map((c) => c.volume));
      feedToViewer.add(now - sent);
    });
    socket.on("error", () => errors.add(true));
    socket.on("close", () => {
      if (!finished) errors.add(true); // closed by the server before the end
    });
  });
  if (!check(res, { "101 Switching Protocols": (r) => r && r.status === 101 })) errors.add(true);
}
