"""The checkpoint keeps the order of an agent's holdings (#72).

PostgreSQL `jsonb` does not keep an object's key order. The holdings used to be stored as an
object, so a resumed run got them back in another order than the uninterrupted run had them in
memory. That order reaches the LLM prompt (the portfolio's weights) and the float sums, so a
killed and resumed run could decide differently from the same run left alone.
"""

import json
from typing import Any, cast

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from mindex.domain.decision import Asset
from mindex.sim.engine import AgentBook, Portfolio, SimState

# Bought in this order; `jsonb` would hand them back as BNB, BTC, ETH, SOL, XRP.
BOUGHT = [Asset.XRP, Asset.BTC, Asset.SOL, Asset.BNB, Asset.ETH]
PRICES = {
    Asset.XRP: 0.5,
    Asset.BTC: 60_000.0,
    Asset.SOL: 150.0,
    Asset.BNB: 600.0,
    Asset.ETH: 3_000.0,
}


def _state() -> SimState:
    holdings = {a: 100.0 / PRICES[a] * (i + 1) for i, a in enumerate(BOUGHT)}
    book = AgentBook(Portfolio(12.5, holdings), [10_000.0], [0.9], [], 3, 0)
    return SimState(7, {"llm-sentiment": book})


def _through_jsonb(db_session: Session, raw: str) -> str:
    stored = db_session.execute(text("select cast(:raw as jsonb)"), {"raw": raw}).scalar_one()
    return json.dumps(stored)


pytestmark = pytest.mark.db


def test_jsonb_reorders_an_object_but_the_checkpoint_keeps_the_holdings_order(
    db_session: Session,
) -> None:
    state = _state()
    # The premise: an object with these keys does not survive `jsonb` in insertion order.
    as_object = json.dumps({str(a): 1 for a in BOUGHT})
    assert list(json.loads(_through_jsonb(db_session, as_object))) != [str(a) for a in BOUGHT]

    restored = SimState.from_json(_through_jsonb(db_session, state.to_json()))

    before, after = (
        state.books["llm-sentiment"].portfolio,
        restored.books["llm-sentiment"].portfolio,
    )
    assert list(after.holdings) == BOUGHT
    assert restored == state
    # What the prompt shows and what the books sum are the same, bit for bit.
    assert list(after.weights(PRICES).items()) == list(before.weights(PRICES).items())
    assert after.value(PRICES) == before.value(PRICES)


def test_a_checkpoint_written_before_the_fix_still_loads() -> None:
    data = cast(dict[str, Any], json.loads(_state().to_json()))
    book = data["books"]["llm-sentiment"]
    book["holdings"] = dict(book["holdings"])  # the old format: an object
    restored = SimState.from_json(json.dumps(data))
    assert (
        restored.books["llm-sentiment"].portfolio.holdings
        == _state().books["llm-sentiment"].portfolio.holdings
    )
