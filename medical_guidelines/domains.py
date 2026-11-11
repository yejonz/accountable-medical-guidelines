"""Finite value domains for registry predicates (used to enumerate completions)."""

from __future__ import annotations

import itertools
from typing import Iterator

from .models import AssertionValue, PredicateType
from .registry import PredicateRegistry


def values(registry: PredicateRegistry, pid: str) -> tuple[AssertionValue, ...]:
    pred = registry[pid]
    return (False, True) if pred.type is PredicateType.BOOL else tuple(pred.domain)


def completions(registry: PredicateRegistry, pids) -> Iterator[dict[str, AssertionValue]]:
    pids = list(pids)
    for combo in itertools.product(*[values(registry, p) for p in pids]):
        yield dict(zip(pids, combo))


def count_completions(registry: PredicateRegistry, pids) -> int:
    n = 1
    for p in pids:
        n *= len(values(registry, p))
    return n
