"""The memory screen's search (F7): hybrid ranking with an embedder, substring without one."""

import uuid
from collections.abc import Iterator
from datetime import date
from typing import cast

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from mindex.api import security
from mindex.api.app import create_app
from mindex.api.deps import get_embedder
from mindex.api.routers.results import SEARCH_MODE_HEADER
from mindex.config import Settings, get_settings
from mindex.db.models import (
    AgentKindDb,
    AgentRow,
    Condition,
    Experiment,
    ExperimentAgent,
    ExperimentMode,
    ExperimentStatus,
    User,
    UserRole,
)
from mindex.db.session import get_session
from mindex.domain.regime import Regime
from mindex.memory.embedder import Embedder, HashEmbedder, LlamaServerEmbedder
from mindex.memory.store import MemoryStore

pytestmark = pytest.mark.db

PASSWORD = "dogru-at-pil-zimba"
CF = {"actual": 0.01, "skip": 0.0, "half": 0.005, "stop_loss": 0.002}
FUNDING = "Funding yüksekken long açmak riskli çıktı, zarar ettim."
SIDEWAYS = "ETH yatay seyirde al-sat komisyonu eritti, bekle."
CASH = "Ayı rejiminde nakit tutmak düşüşü sınırladı."
# No lesson contains this as a substring; FUNDING shares four of its words.
QUERY = "funding long riskli zarar"


def make_experiment(session: Session, n_agents: int) -> tuple[Experiment, list[ExperimentAgent]]:
    user = User(email=f"{uuid.uuid4().hex}@test.local", password_hash="not-a-real-hash")
    session.add(user)
    session.flush()
    exp = Experiment(
        owner_id=user.id,
        name="hafıza tarayıcı testi",
        mode=ExperimentMode.REPLAY,
        condition=Condition.C1,
        status=ExperimentStatus.COMPLETED,
        start_date=date(2025, 1, 1),
        assets=["BTC"],
        seed=0,
        config={},
        model_version="test",
        prompt_version="test",
    )
    session.add(exp)
    session.flush()
    links: list[ExperimentAgent] = []
    for _ in range(n_agents):
        tag = uuid.uuid4().hex
        agent = AgentRow(slug=f"llm-{tag[:12]}", name=f"Ajan {tag}", kind=AgentKindDb.LLM)
        session.add(agent)
        session.flush()
        link = ExperimentAgent(experiment_id=exp.id, agent_id=agent.id)
        session.add(link)
        session.flush()
        links.append(link)
    return exp, links


@pytest.fixture
def store(db_session: Session) -> MemoryStore:
    return MemoryStore(db_session, HashEmbedder())


def test_browse_search_ranks_all_given_agents_without_day_cutoff(
    db_session: Session, store: MemoryStore
) -> None:
    """Hybrid order over several agents; a lesson of any day is listed (a read for people)."""
    _, (first, second) = make_experiment(db_session, 2)
    _, (stranger,) = make_experiment(db_session, 1)
    store.add(first.id, date(2025, 6, 1), SIDEWAYS, CF, Regime.SIDEWAYS, 0.9)
    relevant = store.add(second.id, date(2030, 1, 1), FUNDING, CF, Regime.BULL, 0.1)
    store.add(stranger.id, date(2025, 6, 1), FUNDING, CF, Regime.BULL, 0.9)
    hits = store.browse_search([first.id, second.id], QUERY)
    assert hits[0].memory.id == relevant.id  # relevance beats importance
    assert {h.memory.experiment_agent_id for h in hits} == {first.id, second.id}
    assert all(0 <= h.score <= 1 for h in hits)
    assert hits[0].score > hits[1].score


def test_browse_search_filters_by_regime_and_cuts_at_k(
    db_session: Session, store: MemoryStore
) -> None:
    _, (agent,) = make_experiment(db_session, 1)
    bull = store.add(agent.id, date(2025, 6, 1), FUNDING, CF, Regime.BULL, 0.5)
    bear = store.add(agent.id, date(2025, 6, 2), FUNDING, CF, Regime.BEAR, 0.5)
    store.add(agent.id, date(2025, 6, 3), CASH, CF, Regime.BEAR, 0.5)
    in_bear = store.browse_search([agent.id], QUERY, regime=Regime.BEAR)
    assert bull.id not in {h.memory.id for h in in_bear}
    assert in_bear[0].memory.id == bear.id
    # The regime is a filter here, not a bonus: equal lessons of two regimes score equally.
    both = store.browse_search([agent.id], QUERY, k=2)
    assert {h.memory.id for h in both} == {bull.id, bear.id}
    assert both[0].score == pytest.approx(both[1].score)
    assert store.browse_search([], QUERY) == []


def test_agent_recall_still_hides_same_day_lessons(db_session: Session, store: MemoryStore) -> None:
    """The shared ranking did not loosen the agents' look-ahead rule (`day < as_of_day`)."""
    _, (agent,) = make_experiment(db_session, 1)
    today = date(2025, 6, 10)
    store.add(agent.id, today, FUNDING, CF, Regime.BULL, 0.5)
    assert store.search(agent.id, QUERY, today, Regime.BULL, 5, True) == []
    assert len(store.browse_search([agent.id], QUERY)) == 1


@pytest.fixture
def app_client(db_session: Session) -> Iterator[TestClient]:
    app = create_app()
    settings = Settings(_env_file=None, jwt_secret=SecretStr("x" * 64))  # pyright: ignore[reportCallIssue]

    def session_override() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        db_session.add(
            User(
                email="izleyici@mindex.dev",
                password_hash=security.hash_password(PASSWORD),
                role=UserRole.VIEWER,
            )
        )
        db_session.commit()
        login = {"email": "izleyici@mindex.dev", "password": PASSWORD}
        token = c.post("/api/auth/login", json=login).json()["token"]
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def with_embedder(client: TestClient, embedder: Embedder | None) -> None:
    cast(FastAPI, client.app).dependency_overrides[get_embedder] = lambda: embedder


@pytest.fixture
def lessons(db_session: Session) -> tuple[str, list[str]]:
    """`/memories` URL of an experiment with three lessons, and its two agents' slugs."""
    exp, (first, second) = make_experiment(db_session, 2)
    store = MemoryStore(db_session, HashEmbedder())
    store.add(first.id, date(2025, 6, 1), SIDEWAYS, CF, Regime.SIDEWAYS, 0.9)
    store.add(second.id, date(2025, 6, 2), FUNDING, CF, Regime.BULL, 0.2)
    store.add(second.id, date(2025, 6, 3), CASH, CF, Regime.BEAR, 0.5)
    db_session.commit()
    return f"/api/experiments/{exp.id}/memories", [first.agent.slug, second.agent.slug]


def test_search_is_hybrid_when_an_embedder_answers(
    app_client: TestClient, lessons: tuple[str, list[str]]
) -> None:
    url, (first, second) = lessons
    with_embedder(app_client, HashEmbedder())
    res = app_client.get(url, params={"q": QUERY})
    assert res.status_code == 200
    assert res.headers[SEARCH_MODE_HEADER] == "hybrid"
    found = res.json()
    assert found[0]["lesson"] == FUNDING  # no substring match, least important: ranked first
    assert len(found) == 3  # every lesson is scored; the order carries the relevance
    # Existing filters still apply, before the ranking.
    by_agent = app_client.get(url, params={"q": QUERY, "agent": first}).json()
    assert [m["lesson"] for m in by_agent] == [SIDEWAYS]
    by_regime = app_client.get(url, params={"q": QUERY, "regime": "bear", "agent": second}).json()
    assert [m["lesson"] for m in by_regime] == [CASH]
    # Without a query nothing is embedded and the order is by importance, as before.
    plain = app_client.get(url)
    assert SEARCH_MODE_HEADER not in plain.headers
    assert [m["lesson"] for m in plain.json()] == [SIDEWAYS, CASH, FUNDING]


def test_search_falls_back_to_substring_when_embedding_server_is_down(
    app_client: TestClient, lessons: tuple[str, list[str]]
) -> None:
    """NF2: an unreachable embedding server degrades the search, it does not fail the page."""
    url, _ = lessons
    calls: list[str] = []

    def refuse(request: httpx2.Request) -> httpx2.Response:
        calls.append(str(request.url))
        raise httpx2.ConnectError("connection refused")

    down = LlamaServerEmbedder(
        "http://embedding.invalid/v1", "test-model", transport=httpx2.MockTransport(refuse)
    )
    with_embedder(app_client, down)
    res = app_client.get(url, params={"q": "nakit"})
    assert res.status_code == 200
    assert calls  # the embedder was tried first
    assert res.headers[SEARCH_MODE_HEADER] == "text"
    assert [m["lesson"] for m in res.json()] == [CASH]
    assert app_client.get(url, params={"q": QUERY}).json() == []  # substring: no match


def test_search_without_an_embedder_is_substring(
    app_client: TestClient, lessons: tuple[str, list[str]]
) -> None:
    """Plain `create_app()` (no runner process) configures no embedder."""
    url, _ = lessons
    res = app_client.get(url, params={"q": "komisyonu erit"})
    assert res.headers[SEARCH_MODE_HEADER] == "text"
    assert [m["lesson"] for m in res.json()] == [SIDEWAYS]
