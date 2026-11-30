"""An MCP guest's seat in a recorded experiment: `ArenaSession`'s interface over the database.

The runner owns the clock. The "current day" is the experiment's checkpoint day, i.e. the next
day the runner decides on (before the run starts: its first decision day). `place_order`
stores the order for that day in `guest_orders`; the runner reads it when it decides the day
(`ExperimentRunner._guest_orders`), waits for it up to its timeout and lets the guest hold
without one. Nothing here moves a portfolio: the runner's `Simulator.step` does, exactly as
for every other agent.

Look-ahead: the market is loaded with the runner's own `experiment_market` (which refuses the
sealed test split) and is only ever handed out as a `MarketView` of the checkpoint day.
"""

import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mindex.config import Settings
from mindex.db.models import AgentKindDb, Experiment, ExperimentMode, ExperimentStatus, GuestOrder
from mindex.domain.decision import Decision
from mindex.mcp.session import SessionFinishedError
from mindex.services.runner import SessionFactory, experiment_costs, experiment_market
from mindex.sim.engine import AgentBook, ExecutionCosts, Portfolio, SimState
from mindex.sim.market import MarketView


class ExperimentSession:
    def __init__(
        self, sessions: SessionFactory, settings: Settings, experiment_id: uuid.UUID
    ) -> None:
        self._sessions = sessions
        self._settings = settings
        self.experiment_id = experiment_id
        with sessions() as session:
            exp = session.get(Experiment, experiment_id)
            if exp is None:
                raise ValueError(f"no experiment {experiment_id}")
            self._guests = {
                ea.agent.slug: ea.id for ea in exp.agents if ea.agent.kind is AgentKindDb.EXTERNAL
            }
            if not self._guests:
                raise ValueError("the experiment has no external (MCP) agent")
            self._costs = experiment_costs(exp)
            self._initial_cash = float(exp.agents[0].initial_cash)
            self._market, self._start = experiment_market(session, exp, settings)
            self._t = self._start
            self._books: dict[str, AgentBook] = {}
            self._finished = False
            self._waiting = len(self._guests)
            self._load(session, lock=False)

    @property
    def agent_ids(self) -> frozenset[str]:
        return frozenset(self._guests)

    @property
    def costs(self) -> ExecutionCosts:
        return self._costs

    @property
    def view(self) -> MarketView:
        """The market up to the close of the checkpoint day; the only market access there is."""
        return MarketView(self._market, self._t)

    @property
    def step(self) -> int:
        return self._t - self._start

    @property
    def finished(self) -> bool:
        return self._finished

    @property
    def waiting_for(self) -> int:
        """Guests of the experiment without an order for the current day."""
        return self._waiting

    def portfolio(self, agent_id: str) -> Portfolio:
        book = self._books.get(agent_id)
        return Portfolio(self._initial_cash) if book is None else book.portfolio

    def tick(self) -> bool:
        """Re-read the experiment's day and portfolios (called at the start of every tool
        call). Never advances anything: the runner does."""
        with self._sessions() as session:
            self._load(session, lock=False)
        return False

    def place_order(self, agent_id: str, decision: Decision) -> bool:
        """Store `agent_id`'s order for the current day (replacing an earlier one of the same
        day). Always False: the day advances when the runner decides it.

        The experiment row is locked while the day is read and the order written; the runner
        takes the same lock before its final read of the day's order, so an accepted order is
        never for a day the runner has already decided.
        """
        with self._sessions() as session:
            self._load(session, lock=True)
            if self._finished:
                raise SessionFinishedError("the experiment has no day left to execute on")
            order = insert(GuestOrder).values(
                experiment_agent_id=self._guests[agent_id],
                day=self._market.days[self._t],
                decision=decision.model_dump(mode="json"),
            )
            session.execute(
                order.on_conflict_do_update(
                    index_elements=[GuestOrder.experiment_agent_id, GuestOrder.day],
                    set_={"decision": order.excluded.decision, "created_at": func.now()},
                )
            )
            self._count_waiting(session)
            session.commit()
        return False

    def _load(self, session: Session, *, lock: bool) -> None:
        exp = session.get(Experiment, self.experiment_id, with_for_update=lock)
        if exp is None:
            raise SessionFinishedError("the experiment was deleted")
        if exp.mode is ExperimentMode.LIVE:  # new bars close while the server runs
            self._market, self._start = experiment_market(session, exp, self._settings)
        if exp.checkpoint is not None:
            state = SimState.from_json(json.dumps(exp.checkpoint))
            self._t, self._books = state.t, state.books
        # A replay ends on its last day; a live experiment always has a next bar to wait for.
        self._finished = exp.status is ExperimentStatus.COMPLETED or (
            exp.mode is ExperimentMode.REPLAY and self._t >= len(self._market) - 1
        )
        self._count_waiting(session)

    def _count_waiting(self, session: Session) -> None:
        ordered = session.scalar(
            select(func.count())
            .select_from(GuestOrder)
            .where(
                GuestOrder.experiment_agent_id.in_(list(self._guests.values())),
                GuestOrder.day == self._market.days[self._t],
            )
        )
        self._waiting = len(self._guests) - (ordered or 0)
