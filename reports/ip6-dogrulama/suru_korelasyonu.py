"""Sürü korelasyonu ve koşul farkları için blok bootstrap %95 güven aralığı (H6).

Nokta değeri `mindex.domain.metrics.herd_correlation`'dır (LLM ajanlarının yatırılan oranındaki
günlük değişimlerin çiftler arası ortalama Pearson korelasyonu). Yeniden örnekleme, Sharpe
aralıklarıyla aynıdır: dairesel blok, 2000 tekrar, aynı seed, bütün serilere aynı günler.

Çalıştırma (backend/ içinden): uv run python ../reports/ip6-dogrulama/suru_korelasyonu.py
"""

import csv
import random
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

from mindex.domain.metrics import herd_correlation
from mindex.evaluation.bootstrap import (
    RESAMPLES,
    SEED,
    block_indices,
    block_length,
    percentile_ci,
)

HERE = Path(__file__).parent
STUDIES = ("calisma-1-031d081b", "calisma-2-75b4ec85")
PAIRS = (("C3", "C0"), ("C2", "C1"), ("C3", "C2"), ("C1", "C0"), ("C1", "C1_NO_REGIME"))


def changes(study: str) -> dict[str, np.ndarray]:
    """Koşul -> (LLM ajanı, gün) matrisi: yatırılan oranın günlük değişimi."""
    invested: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    with (HERE / study / "yatirilan_oran.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            invested[row["kosul"]][row["ajan"]].append(float(row["yatirilan_oran"]))
    return {c: np.diff(np.array(list(agents.values()))) for c, agents in invested.items()}


def report(data: dict[str, np.ndarray]) -> None:
    n = next(iter(data.values())).shape[1]
    rng = random.Random(SEED)  # noqa: S311 (yeniden örnekleme, kriptografi değil)
    idx = np.array([block_indices(n, block_length(n), rng) for _ in range(RESAMPLES)])
    print(f"  {n} gün, blok {block_length(n)}, {RESAMPLES} yeniden örnekleme")
    point: dict[str, float] = {}
    draws: dict[str, np.ndarray] = {}
    for c, x in data.items():
        point[c] = herd_correlation(x.tolist())
        z = x[:, idx]  # (ajan, tekrar, gün)
        z = z - z.mean(axis=-1, keepdims=True)
        z /= np.sqrt((z**2).sum(axis=-1, keepdims=True))
        pairs = [(z[i] * z[j]).sum(axis=-1) for i, j in combinations(range(len(z)), 2)]
        draws[c] = np.mean(pairs, axis=0)
        lo, hi = percentile_ci(draws[c].tolist())
        print(f"    {c:<13} {point[c]:.2f} [{lo:.2f}, {hi:.2f}]")
    for a, b in PAIRS:
        lo, hi = percentile_ci((draws[a] - draws[b]).tolist())
        print(f"    {a} - {b}: {point[a] - point[b]:+.2f} [{lo:+.2f}, {hi:+.2f}]")


def main() -> None:
    for study in STUDIES:
        data = changes(study)
        print(study)
        report(data)
        # Duyarlılık: ilk gün bütün ajanlar nakitten piyasaya birlikte girer.
        print("  -- ilk alım günü hariç --")
        report({c: x[:, 1:] for c, x in data.items()})


if __name__ == "__main__":
    main()
