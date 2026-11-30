"""#72 tekrarlanabilirlik testi: bir çalışmanın C1 koşusunu tek bir llama-server'da koşturur.
Kullanım: python repro72.py <study_id> <port> [nocache]
`nocache`: her LLM isteğine `cache_prompt: false` ekler (kod değişmeden, yalnızca bu süreçte).
Yarıda öldürülürse aynı komut kaldığı yerden sürdürür."""

import json
import os
import sys
import urllib.request
import uuid

study_id, port = sys.argv[1], sys.argv[2]
os.environ["MINDEX_LLM_BASE_URL"] = f"http://localhost:{port}/v1"

if "nocache" in sys.argv[3:]:
    _Request = urllib.request.Request

    class _NoCache(_Request):
        def __init__(self, url, data=None, *args, **kwargs):  # type: ignore[no-untyped-def]
            if data is not None and str(url).endswith("/chat/completions"):
                data = json.dumps({**json.loads(data), "cache_prompt": False}).encode()
            super().__init__(url, data, *args, **kwargs)

    urllib.request.Request = _NoCache  # type: ignore[misc]

if "capture" in sys.argv[3:]:  # istek gövdelerini dosyaya yaz (tekrar oynatma testi için)
    _Base = urllib.request.Request

    class _Capture(_Base):
        def __init__(self, url, data=None, *args, **kwargs):  # type: ignore[no-untyped-def]
            if data is not None and str(url).endswith("/chat/completions"):
                with open(os.environ.get("REPRO_CAPTURE", "../models/logs/repro72-bodies.jsonl"), "ab") as f:
                    f.write(data + bytes([10]))
            super().__init__(url, data, *args, **kwargs)

    urllib.request.Request = _Capture  # type: ignore[misc]

COND = os.environ.get("REPRO_COND", "C1")

from mindex.config import get_settings  # noqa: E402
from mindex.db.session import get_sessionmaker  # noqa: E402
from mindex.services.runner import ExperimentRunner  # noqa: E402
from mindex.services.study import get_study, queue_study, study_out  # noqa: E402

sessions, settings = get_sessionmaker(), get_settings()
with sessions() as session:
    study = get_study(session, study_id)
    queue_study(session, settings, study)
    run = next(r for r in study_out(session, study).runs if r.condition == COND)
print(f"{COND} {run.experiment_id} @ {port} {sys.argv[3:]}", flush=True)
ExperimentRunner(sessions, settings)(uuid.UUID(str(run.experiment_id)))
print("bitti", flush=True)
