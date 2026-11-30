"""Run a study's runs in parallel, one llama-server per worker (outputs match a sequential run).
Usage: python run_parallel.py <study_id> <ports,comma> [COND:SEED ...]   (no filter: all runs)"""
import os, subprocess, sys
from mindex.config import get_settings
from mindex.db.session import get_sessionmaker
from mindex.services.study import get_study, queue_study, study_out

ONE = "import sys,uuid;from mindex.config import get_settings as g;from mindex.db.session import get_sessionmaker as s;from mindex.services.runner import ExperimentRunner as R;R(s(),g())(uuid.UUID(sys.argv[1]))"
study_id, ports, want = sys.argv[1], sys.argv[2].split(","), set(sys.argv[3:])
with get_sessionmaker()() as session:
    study = get_study(session, study_id)
    queued = {str(i) for i in queue_study(session, get_settings(), study)}
    runs = [r for r in study_out(session, study).runs if str(r.experiment_id) in queued]
todo = [r for r in runs if not want or f"{r.condition}:{r.seed}" in want]
print(f"{len(todo)} runs, {len(ports)} workers", flush=True)
procs = []
for r, port in zip(todo, ports):
    env = {**os.environ, "MINDEX_LLM_BASE_URL": f"http://localhost:{port}/v1"}
    log = open(f"../models/logs/par-{r.condition}-s{r.seed}.log", "ab")
    procs.append((subprocess.Popen([sys.executable, "-c", ONE, str(r.experiment_id)], env=env, stdout=log, stderr=log), r))
    print(f"started {r.condition} seed {r.seed} @ {port}", flush=True)
for p, r in procs:
    print(f"finished {r.condition} seed {r.seed} (exit {p.wait()})", flush=True)
