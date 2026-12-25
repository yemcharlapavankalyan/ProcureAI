"""Repeat a synthetic two-supplier benchmark with the standard library only."""

import platform
from dataclasses import replace
from statistics import median

from .commercial import Offer
from .optimizer import Need, Problem, solve
from .validation import validate


def run():
    a = Offer(
        1,
        1,
        1,
        1,
        1,
        1,
        "piece",
        9000,
        10,
        1,
        2,
        "2026-01-01",
        "2026-12-31",
        0,
        0,
        False,
        10000,
        0,
        0,
        "Net 15",
    )
    b = replace(a, line=2, quote=2, supplier=2, price=8800, moq=10, freight=0)
    times = []
    for budget, cost, gap in [(90000, 88000, 0), (85000, 82000, 2)]:
        p = Problem(
            1, [Need(1, 1, "piece", 10, 2)], [a, b], "2026-04-01", "2026-04-03", budget
        )
        selections = set()
        for _ in range(100):
            result = solve(p)
            checked = validate(p, result)
            assert checked["valid"] and checked["coverage"][0]["unfulfilled"] == gap
            assert (
                result["status"] == "optimal"
                and result["bill"]["totals"]["landed"] == cost <= budget
            )
            selections.add(str(result["selection"]))
            times.append(result["elapsed_us"])
        assert len(selections) == 1
    print(
        platform.system(),
        platform.machine(),
        platform.python_version(),
        len(times),
        "verified runs",
        median(times),
        "median us",
        sorted(times)[189],
        "p95 us",
    )


if __name__ == "__main__":
    run()
