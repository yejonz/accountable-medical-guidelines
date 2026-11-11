"""A tiny typed formula language for guideline conditions.

Atoms test a single registry predicate; connectives are And/Or/Not; ``Ref``
points at a named condition of the same rule so subclaims can be composed
from named, individually-reported conditions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

from .models import AssertionValue
from .registry import PredicateRegistry


@dataclass(frozen=True)
class Eq:
    predicate: str
    value: AssertionValue


@dataclass(frozen=True)
class In:
    predicate: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class And:
    args: tuple["Formula", ...]


@dataclass(frozen=True)
class Or:
    args: tuple["Formula", ...]


@dataclass(frozen=True)
class Not:
    arg: "Formula"


@dataclass(frozen=True)
class Ref:
    condition_id: str


Formula = Union[Eq, In, And, Or, Not, Ref]


def all_of(*args: Formula) -> And:
    return And(tuple(args))


def any_of(*args: Formula) -> Or:
    return Or(tuple(args))


def predicates_in(f: Formula, conditions: dict[str, Formula] | None = None) -> tuple[str, ...]:
    """Predicate IDs referenced by ``f`` (resolving Refs), in first-seen order."""
    out: list[str] = []

    def walk(g: Formula) -> None:
        if isinstance(g, (Eq, In)):
            if g.predicate not in out:
                out.append(g.predicate)
        elif isinstance(g, (And, Or)):
            for a in g.args:
                walk(a)
        elif isinstance(g, Not):
            walk(g.arg)
        elif isinstance(g, Ref):
            if conditions is None or g.condition_id not in conditions:
                raise KeyError(f"unresolved condition reference {g.condition_id!r}")
            walk(conditions[g.condition_id])
        else:  # pragma: no cover
            raise TypeError(g)

    walk(f)
    return tuple(out)


def validate(f: Formula, registry: PredicateRegistry, conditions: dict[str, Formula] | None = None) -> None:
    if isinstance(f, Eq):
        registry[f.predicate].validate_value(f.value)
    elif isinstance(f, In):
        if not f.values:
            raise ValueError(f"empty In() for {f.predicate}")
        for v in f.values:
            registry[f.predicate].validate_value(v)
    elif isinstance(f, (And, Or)):
        if not f.args:
            raise ValueError("empty connective")
        for a in f.args:
            validate(a, registry, conditions)
    elif isinstance(f, Not):
        validate(f.arg, registry, conditions)
    elif isinstance(f, Ref):
        if conditions is None or f.condition_id not in conditions:
            raise KeyError(f"unresolved condition reference {f.condition_id!r}")
    else:
        raise TypeError(f"not a formula: {f!r}")


def render(f: Formula) -> str:
    if isinstance(f, Eq):
        v = f.value
        if isinstance(v, bool):
            return f.predicate if v else f"NOT {f.predicate}"
        return f"{f.predicate} = {v}"
    if isinstance(f, In):
        return f"{f.predicate} IN {{{', '.join(f.values)}}}"
    if isinstance(f, And):
        return "(" + " AND ".join(render(a) for a in f.args) + ")"
    if isinstance(f, Or):
        return "(" + " OR ".join(render(a) for a in f.args) + ")"
    if isinstance(f, Not):
        return f"NOT {render(f.arg)}"
    if isinstance(f, Ref):
        return f"[{f.condition_id}]"
    raise TypeError(f)
