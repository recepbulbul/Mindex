"""In-process experiment runner (F2, NF2): a job queue, the day loop and resumable checkpoints.

`POST /experiments/:id/start` marks a draft `queued` and submits it to a `JobQueue`. The
worker replays the experiment day by day with `Simulator.step`; after every day the
decisions, fills and portfolio snapshots of that day *and* the simulator checkpoint are
committed in one transaction. A process that dies mid-day therefore loses only that day, and
on restart (`resume_interrupted`) the run continues from the checkpoint with the same result,
bit for bit, as an uninterrupted run. Any error marks the experiment `failed`.

LLM answers are the exception to "loses only that day": the production chat client stores
every answer in `llm_responses` in its own transaction (`mindex.services.llm_cache`), so the
replayed day gets the answers the interrupted one got instead of asking the server again (F3).

Conditions of LLM agents: C0 has no memory; C1 and C1' recall the agent's own lessons before
each decision (C1 ranks with the day's regime, C1' without) and, after a position closes,
write a post-mortem lesson that passes the numeric consistency check (dated the closing day,
so it is usable from the next day on). The lesson is part of the day's transaction, so a
resumed run recalls and writes exactly what an uninterrupted run would.

C2 and C3 add the forum to C1 (`decision-v4`): before the agents decide on day `t`, advice
whose five-day horizon ended by `t` is judged on closes up to `t` and the readers' Beta trust in
its senders is updated; each LLM agent then reads the filtered posts of the previous days (C2:
every sender weighs the same; C3: by the reader's trust) and may post one view inside its
decision answer. Posts, reads, verdicts and trust are written in the day's transaction too
(`mindex.forum.store`), so a resumed forum run is bit for bit an uninterrupted one.

`live` experiments (F4) use the same day loop on the closed daily bars `mindex.services.live`
stores from the Binance stream instead of the snapshot: every call of `advance` continues from
the checkpoint over the days that closed since, and leaves the experiment `running`.

MCP guests (F9): an external agent's decision for day `t` is the order it placed for that day
through the MCP server (`mindex.mcp.experiment`), stored in `guest_orders`. The runner waits up
to `MINDEX_MCP_ORDER_TIMEOUT_SECONDS` for it; without one the guest holds. Days already
committed are never re-read, so a resumed run continues from the checkpoint as any other; the
interrupted day reads the stored order again.

Scope until later work packages (refused with an explicit message, never run silently):
- the PPO agent without a trained artefact (`MINDEX_PPO_MODEL_DIR`; training needs torch,
  which runs on the GPU machine).

Regimes come from the HMM artefact at `MINDEX_REGIME_MODEL_PATH`; without one every day is
labelled `sideways` (`PLACEHOLDER_REGIME`), a placeholder, not a measurement.

The queue lives in the API process (one worker thread): Redis Streams replace it in P6-P7
behind the same `JobQueue` protocol.
"""

import hashlib
import json
import queue
import threading
import time
import uuid
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, cast

import polars as pl
import structlog
from sqlalchemy import Engine, bindparam, select, text
from sqlalchemy.orm import Session

from mindex import telemetry
from mindex.agents.base import AgentKind, BaseAgent
from mindex.agents.llm import (
    DECISION_V1,
    FORUM_VERSION,
    MEMORY_VERSIONS,
    PROMPT_VERSIONS,
    ChatClient,
    Forum,
    LlamaCppClient,
    LLMAgent,
    LLMUnavailableError,
    PostOut,
    Recall,
    RecalledLesson,
    anonymise,
)
from mindex.agents.rule import BuyAndHoldAgent, EqualWeightAgent, MovingAverageCrossAgent
from mindex.config import Settings
from mindex.data.snapshot import SCHEMA, load_split
from mindex.data.splits import FULL_RANGE, SPLITS, ensure_readable
from mindex.db.models import (
    AgentKindDb,
    AgentRow,
    Condition,
    DecisionMemory,
    DecisionRow,
    Experiment,
    ExperimentAgent,
    ExperimentMode,
    ExperimentStatus,
    GuestOrder,
    PortfolioSnapshot,
    PriceRow,
    TradeRow,
    TradeSide,
)
from mindex.domain.decision import Asset, Decision, FailureKind
from mindex.domain.forum import FILTER_VERSION, HORIZON_DAYS, MAX_READS, WINDOW_DAYS, ForumRead
from mindex.domain.regime import Regime
from mindex.forum.store import ForumStore
from mindex.memory.embedder import Embedder, LlamaServerEmbedder
from mindex.memory.recall import make_recall
from mindex.memory.store import MemoryStore
from mindex.postmortem.counterfactual import closed_on, counterfactual
from mindex.postmortem.lesson import POSTMORTEM_PROMPT_VERSION, postmortem
from mindex.services.llm_cache import CachedChatClient
from mindex.sim.engine import ExecutionCosts, Fill, Observation, SimState, Simulator
from mindex.sim.market import MarketData, MarketView

LOOKBACK_DAYS = 31  # indicator warm-up before the first decision day (30 returns, MA(30))
PLACEHOLDER_REGIME = Regime.SIDEWAYS
# `failed` restarts from its checkpoint (e.g. after the LLM server came back).
# `paused` is not startable yet: nothing pauses a run until a pause endpoint exists.
STARTABLE = (ExperimentStatus.DRAFT, ExperimentStatus.FAILED)
# C2 and C3 keep C1's personal memory (docs/04-ai-pipeline.md, ablation table), so C2 - C1
# isolates the forum and C3 - C2 the trust weighting.
MEMORY_CONDITIONS = (Condition.C1, Condition.C1_NO_REGIME, Condition.C2, Condition.C3)
FORUM_CONDITIONS = (Condition.C2, Condition.C3)
ACTIVE = (ExperimentStatus.QUEUED, ExperimentStatus.RUNNING)

log = structlog.get_logger(__name__)

SessionFactory = Callable[[], Session]
ChatClientFactory = Callable[[Experiment], ChatClient]
GuestOrders = Callable[[date], Decision | None]  # a guest's order for a decision day, if any
GUEST_POLL_SECONDS = 0.5


class DataUnavailableError(RuntimeError):
    """The snapshot does not cover the experiment's period or assets."""


class UnsupportedExperimentError(ValueError):
    def __init__(self, fields: Mapping[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in fields.items()))
        self.fields = dict(fields)


# ---------------------------------------------------------------- queue


class JobQueue(Protocol):
    def submit(self, experiment_id: uuid.UUID) -> None: ...


class InProcessQueue:
    """One daemon worker thread draining a FIFO of experiment ids."""

    def __init__(self, work: Callable[[uuid.UUID], None]) -> None:
        self._work = work
        self._jobs: queue.Queue[uuid.UUID | None] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="mindex-runner", daemon=True)
        self._thread.start()

    def submit(self, experiment_id: uuid.UUID) -> None:
        self._jobs.put(experiment_id)

    def join(self) -> None:
        """Block until every submitted job has finished (tests, shutdown)."""
        self._jobs.join()

    def close(self, timeout: float | None = None) -> None:
        self._jobs.put(None)
        self._thread.join(timeout)

    def _loop(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                if job is None:
                    return
                self._work(job)
            except Exception:  # the runner marks failures itself; never kill the worker
                log.exception("runner_job_crashed", experiment_id=str(job))
            finally:
                self._jobs.task_done()


def resume_interrupted(sessions: SessionFactory, jobs: JobQueue) -> list[uuid.UUID]:
    """Resubmit experiments a previous process left queued or running (NF2)."""
    with sessions() as session:
        ids = list(session.scalars(select(Experiment.id).where(Experiment.status.in_(ACTIVE))))
    for experiment_id in ids:
        jobs.submit(experiment_id)
    if ids:
        log.info("runner_resumed", experiments=[str(i) for i in ids])
    return ids


# ---------------------------------------------------------------- market data


def load_market(
    snapshot_dir: Path, start: date, end: date, assets: Sequence[str]
) -> tuple[MarketData, int]:
    """Prices from `start - LOOKBACK_DAYS` to `end` for `assets`, plus the index of the first
    decision day. Every split the period touches goes through `ensure_readable`, so the
    sealed test split is refused here as well as in the API."""
    since = start - timedelta(days=LOOKBACK_DAYS)
    frames: list[pl.DataFrame] = []
    for split, window in SPLITS.items():
        if window.start <= end and window.end >= since:
            ensure_readable(split)
            frames.append(load_split(snapshot_dir, split))
    if not frames:
        raise DataUnavailableError("the snapshot has no split for this period")
    df = pl.concat(frames).filter(
        pl.col("day").is_between(since, end) & pl.col("asset").is_in(list(assets))
    )
    if df.is_empty():
        raise DataUnavailableError("the snapshot has no prices for this period")
    market = MarketData.from_frame(df)
    missing = set(assets) - {str(a) for a in market.assets}
    if missing:
        raise DataUnavailableError(f"the snapshot has no prices for {sorted(missing)}")
    first = next((i for i, d in enumerate(market.days) if d >= start), None)
    if first is None or first >= len(market) - 1:
        raise DataUnavailableError("the snapshot ends before the experiment's first day")
    return market, first


LIVE_FIRST_DAY = FULL_RANGE.end + timedelta(days=1)  # live data starts after the snapshots


def live_since(start: date) -> date:
    """The first bar a live experiment starting on `start` reads: the indicator warm-up, but
    never a day of the snapshots' range (whose last part is the sealed test set)."""
    return max(start - timedelta(days=LOOKBACK_DAYS), LIVE_FIRST_DAY)


def live_market(
    session: Session, start: date, end: date | None, assets: Sequence[str]
) -> tuple[MarketData, int]:
    """`load_market` for live mode: the closed daily bars stored in `prices` from
    `live_since(start)` on (to `end`, or everything so far). Reads no snapshot file. Fear &
    Greed and funding are not part of the stream, so both are missing (None) on every day.

    The first day and every later day must be there without a hole: a checkpoint's day index
    is only stable (and a resumed run only identical) on an unbroken calendar."""
    since = live_since(start)
    query = (
        select(PriceRow)
        .where(PriceRow.asset.in_(list(assets)), PriceRow.day >= since)
        .order_by(PriceRow.asset, PriceRow.day)
    )
    if end is not None:
        query = query.where(PriceRow.day <= end)
    rows = [
        {
            "asset": r.asset,
            "day": r.day,
            "open": float(r.open),
            "high": float(r.high),
            "low": float(r.low),
            "close": float(r.close),
            "volume": float(r.volume),
            "fear_greed": r.fear_greed,
            "funding_rate": None if r.funding_rate is None else float(r.funding_rate),
        }
        for r in session.scalars(query)
    ]
    if {r["asset"] for r in rows} != set(assets):
        raise DataUnavailableError("no closed live bar for every asset yet")
    market = MarketData.from_frame(pl.DataFrame(rows, schema=SCHEMA))
    if list(market.days) != [since + timedelta(days=i) for i in range(len(market))]:
        raise DataUnavailableError("the stored live bars have a hole")
    first = next((i for i, d in enumerate(market.days) if d >= start), None)
    if first is None or first >= len(market) - 1:
        raise DataUnavailableError("no bar has closed after the experiment's first day yet")
    return market, first


def experiment_market(
    session: Session, exp: Experiment, settings: Settings
) -> tuple[MarketData, int]:
    if exp.mode is ExperimentMode.LIVE:
        return live_market(session, exp.start_date, None, exp.assets)
    if exp.end_date is None:
        raise DataUnavailableError("a replay needs an end date")
    return load_market(settings.snapshot_dir, exp.start_date, exp.end_date, exp.assets)


REGIME_SOURCE = "regime_source"  # `config` keys the runner adds (not part of the user's form)
REGIME_SHA256 = "regime_sha256"
REGIME_LABELING = "regime_labeling"
ERROR = "error"  # why the last run failed; cleared by the next start
MAX_ERROR_CHARS = 500


def regime_provenance(settings: Settings) -> dict[str, str | None]:
    """Where an experiment's regime labels come from, recorded in its `config` (NF5): the
    HMM artefact's SHA-256 (as `RegimeModel.save` returns it) and the labeling method stored
    in it, or the explicit placeholder. The labeling is read from the artefact only (there is
    no separate setting that could disagree with it)."""
    path = settings.regime_model_path
    if path is None:
        return {REGIME_SOURCE: "placeholder", REGIME_SHA256: None, REGIME_LABELING: None}
    from mindex.regime.hmm import RegimeModel

    raw = path.read_text(encoding="utf-8")
    return {
        REGIME_SOURCE: "hmm",
        REGIME_SHA256: hashlib.sha256(raw.encode()).hexdigest(),
        REGIME_LABELING: str(RegimeModel.from_json(raw).labeling),
    }


# Post-mortem attempts of the run so far that matched the lesson schema (`valid`) and of those
# the ones that passed the numeric check (`consistent`): the lesson consistency rate of
# docs/04-ai-pipeline.md, measured before rejection. Updated in the day's transaction.
LESSON_CHECKS = "lesson_checks"


def lesson_consistency(config: Mapping[str, Any]) -> tuple[int, int]:
    """(valid, consistent) post-mortem attempts a run has recorded so far."""
    checks = cast(dict[str, int], config.get(LESSON_CHECKS) or {})
    return checks.get("valid", 0), checks.get("consistent", 0)


POSTMORTEM_VERSION = "postmortem_prompt_version"  # more `config` keys, for memory conditions
EMBEDDING_MODEL = "embedding_model"


FORUM_SETTINGS = "forum"  # `config` key of a forum run's fixed parameters
PROMPT_VERSION_KEY = "prompt_version"  # the decision prompt, copied into `config` (NF5)


def forum_provenance(condition: Condition) -> dict[str, Any]:
    """The forum's fixed parameters, recorded for C2/C3 and checked on resume; empty otherwise."""
    if condition not in FORUM_CONDITIONS:
        return {}
    return {
        FORUM_SETTINGS: {
            "horizon_days": HORIZON_DAYS,
            "window_days": WINDOW_DAYS,
            "max_reads": MAX_READS,
            "filter": FILTER_VERSION,
            "weighting": "beta" if condition is Condition.C3 else "equal",
        }
    }


def memory_provenance(settings: Settings, memory: bool) -> dict[str, str | None]:
    """What the lessons of a C1/C1' run depend on besides the decision prompt (NF5): the
    post-mortem prompt version and the embedding model. Empty for C0 (no memory)."""
    if not memory:
        return {}
    return {
        POSTMORTEM_VERSION: POSTMORTEM_PROMPT_VERSION,
        EMBEDDING_MODEL: settings.embedding_model,
    }


def regime_labels(market: MarketData, settings: Settings) -> list[Regime]:
    """The HMM's filtered (no look-ahead) label per day, on the features of the artefact's own
    labeling, or the placeholder without a model."""
    if settings.regime_model_path is None:
        return [PLACEHOLDER_REGIME] * len(market)
    from mindex.regime.hmm import RegimeModel

    return RegimeModel.load(settings.regime_model_path).label_market(market)


# ---------------------------------------------------------------- agents


def agent_available(agent: AgentRow, settings: Settings) -> bool:
    """Whether this server can run the agent: PPO needs a trained model. Unavailable agents
    stay listed (the form warns about them)."""
    return agent.kind is not AgentKindDb.RL or settings.ppo_model_dir is not None


def agent_rows(exp: Experiment) -> list[ExperimentAgent]:
    """The experiment's agent links in the order the configuration lists them."""
    by_slug = {ea.agent.slug: ea for ea in exp.agents}
    return [by_slug[s] for s in cast(list[str], exp.config["agentIds"])]


def runnable_errors(
    exp: Experiment, agents: Sequence[AgentRow], settings: Settings
) -> dict[str, str]:
    """Why this runner cannot run `exp`, keyed by the configuration field to change."""
    errors: dict[str, str] = {}
    problems: list[str] = []
    for a in agents:
        if a.kind is AgentKindDb.RL and settings.ppo_model_dir is None:
            problems.append(
                f"{a.slug}: PPO ajanı eğitilmiş model ister (MINDEX_PPO_MODEL_DIR ayarlı değil)"
            )
        elif a.params.get("rule") == "buy_and_hold" and a.params["asset"] not in exp.assets:
            problems.append(f"{a.slug}: varlıklarda {a.params['asset']} olmalı")
    if problems:
        errors["agentIds"] = "; ".join(problems) + "."
    if any(a.kind is AgentKindDb.LLM for a in agents):
        if exp.prompt_version not in PROMPT_VERSIONS:
            errors["promptVersion"] = (
                f"Deney {exp.prompt_version} prompt'uyla kaydedilmiş; bu sunucu "
                f"{', '.join(PROMPT_VERSIONS)} çalıştırır."
            )
        elif exp.condition in FORUM_CONDITIONS and exp.prompt_version != FORUM_VERSION:
            errors["promptVersion"] = (
                f"{exp.prompt_version} forumu bilmez ya da güveni eski (paylaşımlı) biçimde "
                f"ağırlıklar; C2 ve C3 koşulları {FORUM_VERSION} ister. Deneyi yeniden oluşturun."
            )
        elif exp.prompt_version not in MEMORY_VERSIONS and exp.condition in MEMORY_CONDITIONS:
            errors["promptVersion"] = (
                f"{DECISION_V1} hafızayı bilmez; C1 ve C1_NO_REGIME koşulları "
                f"{' ya da '.join(MEMORY_VERSIONS)} ister."
            )
    return errors


def llama_cpp_clients(settings: Settings, sessions: SessionFactory) -> ChatClientFactory:
    """The production client: the experiment's model and seed on the configured llama-server,
    behind the response cache unless `MINDEX_LLM_RESPONSE_CACHE` is off (replay and live)."""

    def make(exp: Experiment) -> ChatClient:
        client = LlamaCppClient(
            settings.llm_base_url,
            exp.model_version,
            timeout=settings.llm_timeout_seconds,
            seed=exp.seed,
        )
        return CachedChatClient(client, sessions) if settings.llm_response_cache else client

    return make


class ExperimentGuest(BaseAgent):
    """An MCP guest in a recorded experiment: it plays the order placed for the decision day
    and holds without one. The observation is not used: the guest saw the same day through
    the MCP tools (`mindex.mcp.experiment`)."""

    kind = AgentKind.EXTERNAL

    def __init__(self, agent_id: str, orders: GuestOrders) -> None:
        super().__init__(agent_id)
        self._orders = orders

    def decide(self, obs: Observation) -> Decision | None:
        return self._orders(obs.view.day)


def build_agent(
    row: AgentRow,
    exp: Experiment,
    settings: Settings,
    chat_client: ChatClientFactory,
    recall: Recall | None = None,
    forum: Forum | None = None,
    orders: GuestOrders | None = None,
) -> BaseAgent:
    params = row.params
    match row.kind, params.get("rule"):
        case AgentKindDb.RULE, "buy_and_hold":
            return BuyAndHoldAgent(Asset(params["asset"]), agent_id=row.slug)
        case AgentKindDb.RULE, "equal_weight":
            return EqualWeightAgent(int(params["rebalance_days"]), agent_id=row.slug)
        case AgentKindDb.RULE, "ma_cross":
            return MovingAverageCrossAgent(
                int(params["short"]), int(params["long"]), agent_id=row.slug
            )
        case AgentKindDb.LLM, _:
            return LLMAgent(
                chat_client(exp),
                persona=str(params["persona"]),
                max_retries=settings.llm_max_retries,
                agent_id=row.slug,
                prompt_version=exp.prompt_version,
                costs=experiment_costs(exp),
                recall=recall,
                forum=forum,
            )
        case AgentKindDb.RL, _ if settings.ppo_model_dir is not None:
            from mindex.agents.ppo import PPOAgent  # loads SB3/torch only when used

            return PPOAgent.from_artifact(settings.ppo_model_dir, agent_id=row.slug)
        case AgentKindDb.EXTERNAL, _ if orders is not None:
            return ExperimentGuest(row.slug, orders)
        case _:
            raise UnsupportedExperimentError({"agentIds": f"{row.slug}: koşucu bu ajanı kuramaz"})


@dataclass(frozen=True, slots=True)
class Recorded:
    decision: Decision | None
    weights: dict[Asset, float]  # before the decision (what a hold keeps)
    attempts: int
    latency_ms: int
    lessons: tuple[RecalledLesson, ...] = ()  # recalled for this decision (memory conditions)
    reads: tuple[ForumRead, ...] = ()  # forum posts read for it (C2/C3) ...
    read_weights: tuple[float, ...] = ()  # ... with the sender weight w of each
    post: PostOut | None = None  # what the decision said on the forum
    failures: tuple[FailureKind, ...] = ()  # why each failed attempt failed
    trace_id: str | None = None  # the decision's trace (NF4); None when tracing is off


class RecordingAgent:
    """Passes decisions through unchanged and remembers the last one for the database."""

    def __init__(self, inner: BaseAgent) -> None:
        self.inner = inner
        self.last: Recorded | None = None

    @property
    def agent_id(self) -> str:
        return self.inner.agent_id

    def decide(self, obs: Observation) -> Decision | None:
        started = time.perf_counter()
        decision = self.inner.decide(obs)
        latency = round((time.perf_counter() - started) * 1000)
        inner = self.inner
        if isinstance(inner, LLMAgent):
            self.last = Recorded(
                decision,
                dict(obs.weights),
                inner.stats.attempts[-1],
                latency,
                inner.last_lessons,
                inner.last_reads,
                inner.last_weights,
                inner.last_post,
                inner.last_failures,
                inner.last_trace_id,
            )
        else:
            self.last = Recorded(decision, dict(obs.weights), 1, latency)
        return decision


# ---------------------------------------------------------------- runner


def experiment_costs(exp: Experiment) -> ExecutionCosts:
    return ExecutionCosts(float(exp.commission_rate), float(exp.slippage_bps))


def _money(x: float) -> Decimal:
    return Decimal(str(round(x, 2)))


def _midnight(day: date) -> datetime:
    return datetime.combine(day, dtime(0), tzinfo=UTC)  # orders execute at the daily open


class ExperimentRunner:
    """The queue's worker: `runner(experiment_id)` runs (or resumes) one experiment."""

    def __init__(
        self,
        sessions: SessionFactory,
        settings: Settings,
        chat_client: ChatClientFactory | None = None,
        embedder: Embedder | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.sessions = sessions
        self.settings = settings
        self.sleep = sleep  # between polls for a guest's order; injected so tests do not wait
        self.chat_client = chat_client or llama_cpp_clients(settings, sessions)
        self.embedder = embedder or LlamaServerEmbedder(
            settings.embedding_base_url,
            settings.embedding_model,
            timeout=settings.llm_timeout_seconds,
        )

    def __call__(self, experiment_id: uuid.UUID) -> None:
        self.run(experiment_id)

    def run(self, experiment_id: uuid.UUID, *, max_days: int | None = None) -> None:
        """Run until the end, or stop after `max_days` days (status stays `running`, as if the
        process had stopped; the next `run` resumes from the checkpoint).

        Only the worker that holds the experiment's advisory lock runs it, and only that
        worker writes its final status; another worker given the same id returns at once.
        The lock lives on its own connection, so it is released if the process dies.
        """
        with self.claim(experiment_id) as claimed:
            if not claimed:
                log.info("experiment_claimed_elsewhere", experiment_id=str(experiment_id))
                return
            try:
                with telemetry.scope(experiment=str(experiment_id)):
                    self.advance(experiment_id, max_days)
            except Exception as exc:
                self.fail(experiment_id, exc)

    def fail(self, experiment_id: uuid.UUID, exc: Exception) -> None:
        log.error("experiment_failed", experiment_id=str(experiment_id), exc_info=exc)
        with self.sessions() as session:
            exp = session.get(Experiment, experiment_id)
            if exp is not None:
                exp.status = ExperimentStatus.FAILED
                reason = f"{type(exc).__name__}: {exc}"[:MAX_ERROR_CHARS]
                exp.config = {**exp.config, ERROR: reason}
                session.commit()

    @contextmanager
    def claim(self, experiment_id: uuid.UUID) -> Generator[bool]:
        key = int.from_bytes(experiment_id.bytes[:8], "big", signed=True)
        with self.sessions() as probe:
            bind = probe.get_bind()
        # An Engine gives the lock a dedicated connection; a Connection (tests that share one
        # transaction) is used as is.
        conn = bind.connect() if isinstance(bind, Engine) else bind
        try:
            got = bool(conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar())
            if isinstance(bind, Engine):
                conn.commit()
            try:
                yield got
            finally:
                if got:
                    conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
                    if isinstance(bind, Engine):
                        conn.commit()
        finally:
            if isinstance(bind, Engine):
                conn.close()

    def advance(self, experiment_id: uuid.UUID, max_days: int | None = None) -> None:
        """Run every day the market has from the checkpoint on; errors are the caller's
        (`run` marks the experiment failed, the live runner retries some). A replay ends
        `completed`; a live experiment stays `running` and is advanced again when the next
        bar closes."""
        with self.sessions() as session:
            exp = session.get(Experiment, experiment_id)
            if exp is None or exp.status not in ACTIVE:
                return  # deleted, or already finished by an earlier worker
            links = agent_rows(exp)
            errors = runnable_errors(exp, [ea.agent for ea in links], self.settings)
            if errors:
                raise UnsupportedExperimentError(errors)

            try:
                market, start = experiment_market(session, exp, self.settings)
            except DataUnavailableError:
                if exp.mode is not ExperimentMode.LIVE:
                    raise
                # Live: no bar has closed after the first day yet. Nothing to decide on.
                exp.status = ExperimentStatus.RUNNING
                session.commit()
                return
            regimes = regime_labels(market, self.settings)
            memory = exp.condition in MEMORY_CONDITIONS
            store = MemoryStore(session, self.embedder) if memory else None
            forum = (
                ForumStore(
                    session,
                    exp.id,
                    {ea.id: ea.agent.slug for ea in links},
                    market,
                    anonymise(market.assets),
                )
                if exp.condition in FORUM_CONDITIONS
                else None
            )
            members = [ea.id for ea in links if ea.agent.kind is AgentKindDb.LLM]
            agents = [
                RecordingAgent(
                    build_agent(
                        ea.agent,
                        exp,
                        self.settings,
                        self.chat_client,
                        recall=self._recall(store, exp, ea, regimes),
                        forum=(
                            forum.feed(ea.id, by_trust=exp.condition is Condition.C3)
                            if forum is not None and ea.id in members
                            else None
                        ),
                        orders=(
                            self._guest_orders(session, ea)
                            if ea.agent.kind is AgentKindDb.EXTERNAL
                            else None
                        ),
                    )
                )
                for ea in links
            ]
            sim = Simulator(
                market,
                agents,
                start=start,
                costs=experiment_costs(exp),
                initial_cash=float(links[0].initial_cash),
            )
            provenance: dict[str, Any] = {
                **regime_provenance(self.settings),
                **memory_provenance(self.settings, memory),
                **forum_provenance(exp.condition),
            }
            postmortem_chat = self.chat_client(exp) if memory else None

            if exp.checkpoint is None:
                # The prompt version is copied for the record only: it cannot change after a
                # draft, and runs started before it was recorded must still resume.
                exp.config = {
                    **exp.config,
                    **provenance,
                    PROMPT_VERSION_KEY: exp.prompt_version,
                }
                if forum is not None:
                    forum.start(members)
                state = sim.initial_state()
                for ea in links:
                    self._snapshot(session, ea, state, market.days[start])
                self._checkpoint(exp, state, market)
            else:
                # The Simulator keeps the original `start` (agents see `t - start`); only
                # `t` and the books come from the checkpoint.
                state = SimState.from_json(json.dumps(exp.checkpoint))
                recorded = {k: exp.config.get(k) for k in provenance}
                if recorded != provenance:
                    raise RuntimeError(
                        f"run provenance changed since the run started: {recorded} -> {provenance}"
                    )
            exp.status = ExperimentStatus.RUNNING
            session.commit()
            log.info("experiment_running", experiment_id=str(exp.id), day=state.t)

            days = 0
            while state.t < len(market) - 1:
                if max_days is not None and days >= max_days:
                    return
                t = state.t
                if forum is not None:
                    forum.verify(MarketView(market, t))  # before today's decisions read trust
                before = {ea.agent.slug: len(state.books[ea.agent.slug].fills) for ea in links}
                state = sim.step(state)
                for ea, agent in zip(links, agents, strict=True):
                    fill_ids = self._record_day(
                        session, ea, agent, state, market, t, before, regimes[t], forum
                    )
                    if (
                        store is not None
                        and postmortem_chat is not None
                        and ea.agent.kind is AgentKindDb.LLM
                    ):
                        self._post_mortems(
                            store, postmortem_chat, exp, ea, state, market, t, regimes, fill_ids
                        )
                self._checkpoint(exp, state, market)
                session.commit()  # the day's rows and the checkpoint, atomically
                days += 1

            if exp.mode is ExperimentMode.LIVE:
                return  # open-ended: it ends when someone stops it
            exp.status = ExperimentStatus.COMPLETED
            session.commit()
            log.info("experiment_completed", experiment_id=str(exp.id))

    def _guest_orders(self, session: Session, ea: ExperimentAgent) -> GuestOrders:
        """The order an MCP guest placed for a decision day, waited for up to
        `mcp_order_timeout_seconds`; None (hold) when none arrived.

        The final read holds the experiment's row lock, as `ExperimentSession.place_order`
        does while it writes: an order is either read here or written for a later day, never
        accepted for a day that was already decided. The lock lasts until the day's commit.
        """
        query = select(GuestOrder.decision).where(
            GuestOrder.experiment_agent_id == ea.id, GuestOrder.day == bindparam("day")
        )
        lock = select(Experiment.id).where(Experiment.id == ea.experiment_id).with_for_update()

        def order_for(day: date) -> Decision | None:
            deadline = time.monotonic() + self.settings.mcp_order_timeout_seconds
            while session.scalar(query, {"day": day}) is None and time.monotonic() < deadline:
                self.sleep(GUEST_POLL_SECONDS)
            session.execute(lock)
            order = session.scalar(query, {"day": day})
            if order is None:
                log.info("guest_order_missing", agent=ea.agent.slug, day=day.isoformat())
                return None
            return Decision.model_validate(order)

        return order_for

    @staticmethod
    def _recall(
        store: MemoryStore | None,
        exp: Experiment,
        ea: ExperimentAgent,
        regimes: Sequence[Regime],
    ) -> Recall | None:
        """Memory recall for an LLM agent in C1/C1'; C1' ranks without the regime bonus."""
        if store is None or ea.agent.kind is not AgentKindDb.LLM:
            return None
        return make_recall(
            store, ea.id, regimes=regimes, use_regime=exp.condition is not Condition.C1_NO_REGIME
        )

    def _post_mortems(
        self,
        store: MemoryStore,
        chat: ChatClient,
        exp: Experiment,
        ea: ExperimentAgent,
        state: SimState,
        market: MarketData,
        t: int,
        regimes: Sequence[Regime],
        fill_ids: Mapping[Fill, uuid.UUID],
    ) -> None:
        """Post-mortems for the positions the day's fills closed, at the close of that day.

        Fills of decision day `t` execute at the open of day `t + 1`; the lesson is dated that
        closing day, so `MemoryStore.search` (`day < as_of_day`) first returns it on the next
        decision day. Nothing after the closing day is read.
        """
        exit_day = market.days[t + 1]
        for trip in closed_on(state.books[ea.agent.slug].fills, exit_day):
            cf = counterfactual(trip, market, costs=experiment_costs(exp))
            result, _ = postmortem(
                chat,
                store,
                ea.id,
                cf,
                assets=market.assets,
                regime_hint=regimes[t + 1],
                max_retries=self.settings.llm_max_retries,
                source_trade_id=fill_ids.get(trip.fills[-1]),
                agent=ea.agent.slug,
                day=(exit_day - exp.start_date).days,  # as in the prompts: a number, no date
            )
            valid = [a for a in result.attempts if a.schema_valid]
            if not result.llm_unavailable:
                seen, passed = lesson_consistency(exp.config)
                exp.config = {
                    **exp.config,
                    LESSON_CHECKS: {
                        "valid": seen + len(valid),
                        "consistent": passed + sum(a.consistent for a in valid),
                    },
                }
            log.info(
                "postmortem_stats",
                experiment_id=str(exp.id),
                agent=ea.agent.slug,
                exit_day=exit_day.isoformat(),
                accepted=result.accepted,
                attempts=len(result.attempts),
                valid_attempts=len(valid),
                consistent_attempts=sum(a.consistent for a in valid),
            )
            if result.llm_unavailable:
                # An attempt lost to an outage would make a resumed run differ from an
                # uninterrupted one: stop like an unreachable decision call, the day is rolled
                # back and replayed.
                raise LLMUnavailableError(result.reason or "LLM erişilemedi")

    @staticmethod
    def _checkpoint(exp: Experiment, state: SimState, market: MarketData) -> None:
        exp.checkpoint = cast(dict[str, Any], json.loads(state.to_json()))
        exp.last_checkpoint_day = market.days[state.t]

    @staticmethod
    def _snapshot(session: Session, ea: ExperimentAgent, state: SimState, day: date) -> None:
        book = state.books[ea.agent.slug]
        session.add(
            PortfolioSnapshot(
                experiment_agent_id=ea.id,
                day=day,
                equity=_money(book.equity[-1]),
                cash=_money(book.portfolio.cash),
                holdings={str(a): q for a, q in book.portfolio.holdings.items()},
            )
        )

    def _record_day(
        self,
        session: Session,
        ea: ExperimentAgent,
        agent: RecordingAgent,
        state: SimState,
        market: MarketData,
        t: int,
        fills_before: Mapping[str, int],
        regime: Regime,
        forum: ForumStore | None = None,
    ) -> dict[Fill, uuid.UUID]:
        """Write the day's decision, recalled memories, forum reads and post, trades and
        snapshot; returns the new fills with their trade ids (the post-mortem links its lesson
        to the closing trade)."""
        rec = agent.last
        assert rec is not None  # noqa: S101 (step() asked every agent)
        d = rec.decision
        weights = d.weights() if d is not None else rec.weights
        decision = DecisionRow(
            id=uuid.uuid4(),
            experiment_agent_id=ea.id,
            day=market.days[t],
            target_weights={str(a): w for a, w in weights.items()},
            confidence=None if d is None else Decimal(str(round(d.confidence, 3))),
            rationale=None if d is None else d.rationale,
            regime=regime,
            attempts=rec.attempts,
            held_position=d is None,
            failures=[str(kind) for kind in rec.failures],
            latency_ms=rec.latency_ms,
            trace_id=rec.trace_id,
        )
        session.add(decision)
        session.flush()  # the rows below reference it; the mappers declare no relationships
        for lesson in rec.lessons:
            session.add(
                DecisionMemory(
                    decision_id=decision.id,
                    memory_id=lesson.memory_id,
                    score=Decimal(str(round(lesson.score, 5))),
                )
            )
        if forum is not None:
            forum.record_reads(decision.id, rec.reads, rec.read_weights)
            if rec.post is not None:
                forum.post(ea.id, market.days[t], rec.post)
        book = state.books[ea.agent.slug]
        fill_ids: dict[Fill, uuid.UUID] = {}
        for f in book.fills[fills_before[ea.agent.slug] :]:
            fill_ids[f] = uuid.uuid4()
            session.add(
                TradeRow(
                    id=fill_ids[f],
                    decision_id=decision.id,
                    asset=str(f.asset),
                    side=TradeSide(str(f.side)),
                    quantity=Decimal(repr(f.quantity)),
                    price=Decimal(repr(f.price)),
                    fee=Decimal(repr(f.fee)),
                    executed_at=_midnight(f.day),
                )
            )
        self._snapshot(session, ea, state, market.days[t + 1])
        session.flush()  # a lesson's `source_trade_id` points at one of these trades
        return fill_ids
