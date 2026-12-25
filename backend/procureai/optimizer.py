"""Bounded branch-and-bound over integer packs. No provider or database calls."""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from time import perf_counter_ns

from .commercial import Offer, amounts, calculate, exclusions


@dataclass(frozen=True)
class Need:
    org: int
    product: int
    unit: str
    gap: int
    priority: int


@dataclass(frozen=True)
class Problem:
    org: int
    needs: list[Need]
    offers: list[Offer]
    today: str
    deadline: str
    budget: int
    blocked: tuple[int, ...] = ()
    excess_pct: int = 100
    require_full: bool = False


@dataclass(frozen=True)
class Limits:
    nodes: int = 50000
    milliseconds: int = 1000


def eligibility(p):
    needs = {r.product: r for r in p.needs if r.gap}
    usable = []
    rejected = []
    for o in p.offers:
        flags = exclusions(o, p.today, p.deadline, p.blocked)
        n = needs.get(o.product)
        if o.org != p.org or (n and n.org != p.org):
            raise ValueError("ownership")
        if not n:
            flags.append("no_requirement")
        elif n.unit != o.unit:
            flags.append("unit_mismatch")
        elif o.moq and o.pack * o.moq > n.gap * (100 + p.excess_pct) // 100:
            flags.append("minimum_exceeds_cap")
        if flags:
            rejected.append({"line": o.line, "reasons": flags})
        else:
            usable.append(o)
    return usable, rejected


def coverage(needs, filled):
    tiers = [Fraction(0) for _ in range(3)]
    excess = Fraction(0)
    for n in needs:
        qty = filled.get(n.product, 0)
        tiers[3 - n.priority] += Fraction(min(n.gap, qty), n.gap)
        excess += Fraction(max(0, qty - n.gap), n.gap)
    return tuple(tiers), excess


def solve(p: Problem, limits=Limits()):
    start = perf_counter_ns()
    eligible, rejected = eligibility(p)
    needs = {n.product: n for n in p.needs if n.gap}
    lines = sorted(
        eligible,
        key=lambda o: (
            -needs[o.product].priority,
            o.product,
            Fraction(o.price, o.pack),
            o.line,
        ),
    )
    cap = {pid: n.gap * (100 + p.excess_pct) // 100 for pid, n in needs.items()}
    remaining = [defaultdict(int) for _ in range(len(lines) + 1)]
    for i in reversed(range(len(lines))):
        remaining[i].update(remaining[i + 1])
        o = lines[i]
        remaining[i][o.product] += o.available * o.pack
    qty = defaultdict(int)
    orders = {}
    chosen = []
    best = None
    incumbent = []
    visited = 0
    stopped = None

    def visit(i, cost):
        nonlocal visited, stopped, best, incumbent
        if visited >= limits.nodes:
            stopped = "node_limit"
            return
        if perf_counter_ns() - start >= limits.milliseconds * 1000000:
            stopped = "time_limit"
            return
        visited += 1
        if i == len(lines):
            if not chosen or any(
                total < minimum for _, total, minimum in orders.values()
            ):
                return
            if p.require_full and any(qty[k] < n.gap for k, n in needs.items()):
                return
            tiers, excess = coverage(needs.values(), qty)
            rank = (tiers, -cost, -excess)
            if best is None or rank > best:
                best = rank
                incumbent = chosen.copy()
            return
        if best or p.require_full:
            upper = {k: qty[k] + remaining[i][k] for k in needs}
            if p.require_full and any(upper[k] < n.gap for k, n in needs.items()):
                return
            bound = coverage(needs.values(), upper)[0]
            if best and (bound < best[0] or (bound == best[0] and cost > -best[1])):
                return
        o = lines[i]
        prev = orders.get(o.supplier)
        if not prev or prev[0] == o.quote:
            fixed = 0 if prev else o.freight + o.handling
            max_packs = min(o.available, (cap[o.product] - qty[o.product]) // o.pack)
            # Monotone rounded goods cost allows skipping unaffordable ranges.
            low, high = 0, max_packs
            while low < high:
                mid = (low + high + 1) // 2
                if cost + fixed + amounts(o, mid)["goods"] <= p.budget:
                    low = mid
                else:
                    high = mid - 1
            # Try a covering pack count first, then all other counts.
            target = max(
                o.moq,
                min(
                    low, (needs[o.product].gap - qty[o.product] + o.pack - 1) // o.pack
                ),
            )
            for counts in (range(target, o.moq - 1, -1), range(target + 1, low + 1)):
                for count in counts:
                    if count > low:
                        continue
                    value = amounts(o, count)["goods"]
                    orders[o.supplier] = (
                        o.quote,
                        (prev[1] if prev else 0) + value,
                        o.minimum,
                    )
                    qty[o.product] += o.pack * count
                    chosen.append((o, count))
                    visit(i + 1, cost + fixed + value)
                    chosen.pop()
                    qty[o.product] -= o.pack * count
                    if stopped:
                        return
            if prev:
                orders[o.supplier] = prev
            else:
                orders.pop(o.supplier, None)
        visit(i + 1, cost)

    if needs:
        visit(0, 0)
    if not needs:
        status = "no_demand"
    elif stopped:
        status = "feasible" if best else "unknown"
    else:
        status = "optimal" if best else "infeasible"
    return {
        "status": status,
        "stop": stopped,
        "visited": visited,
        "elapsed_us": (perf_counter_ns() - start) // 1000,
        "excluded": rejected,
        "selection": [
            {
                "line": o.line,
                "supplier": o.supplier,
                "quote": o.quote,
                "product": o.product,
                "packs": n,
                "units": o.pack * n,
            }
            for o, n in incumbent
        ],
        "objective": {
            "tiers": [str(v) for v in best[0]],
            "landed": -best[1],
            "excess": str(-best[2]),
        }
        if best
        else None,
        "bill": calculate(incumbent),
    }
