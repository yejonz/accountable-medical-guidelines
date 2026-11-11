"""Compile registry predicates, formulas and patient facts to Z3.

Encoding
--------
* BOOL predicate  -> ``z3.Bool(pid)``
* ENUM predicate  -> ``z3.Int(pid)`` restricted by a hard domain constraint
  ``0 <= x < len(domain)``. The domain contains clinical values only, so an
  unconstrained enum ranges over real clinical values, never over "UNKNOWN".
* A missing fact adds no constraint: the variable stays free.
"""

from __future__ import annotations

import z3

from . import formula as F
from .models import AssertionValue, PredicateType
from .registry import DEFAULT_REGISTRY, PredicateRegistry


class SolverUnknownError(RuntimeError):
    """Z3 returned ``unknown``; we never coerce that into a decision."""


class Z3Compiler:
    def __init__(self, registry: PredicateRegistry = DEFAULT_REGISTRY):
        self.registry = registry
        self._vars: dict[str, z3.ExprRef] = {}

    def var(self, pid: str) -> z3.ExprRef:
        if pid not in self._vars:
            pred = self.registry[pid]
            self._vars[pid] = z3.Bool(pid) if pred.type is PredicateType.BOOL else z3.Int(pid)
        return self._vars[pid]

    def domain_constraints(self) -> list[z3.BoolRef]:
        """Hard background axioms: every ENUM ranges over its clinical domain."""
        out = []
        for pred in self.registry:
            if pred.type is PredicateType.ENUM:
                x = self.var(pred.id)
                out.append(z3.And(x >= 0, x < len(pred.domain)))
        return out

    def value_expr(self, pid: str, value: AssertionValue) -> z3.BoolRef:
        pred = self.registry[pid]
        pred.validate_value(value)
        x = self.var(pid)
        if pred.type is PredicateType.BOOL:
            return x if value else z3.Not(x)
        return x == pred.domain.index(value)

    def const(self, pid: str, value: AssertionValue) -> z3.ExprRef:
        """Z3 literal for a registry value (used to substitute completions)."""
        pred = self.registry[pid]
        pred.validate_value(value)
        if pred.type is PredicateType.BOOL:
            return z3.BoolVal(value)
        return z3.IntVal(pred.domain.index(value))

    def domain_constraint(self, pid: str) -> z3.BoolRef:
        pred = self.registry[pid]
        if pred.type is PredicateType.BOOL:
            return z3.BoolVal(True)
        x = self.var(pid)
        return z3.And(x >= 0, x < len(pred.domain))

    def decode(self, pid: str, model_value: z3.ExprRef) -> AssertionValue:
        pred = self.registry[pid]
        if pred.type is PredicateType.BOOL:
            return z3.is_true(model_value)
        return pred.domain[model_value.as_long()]

    def formula(self, f: F.Formula, conditions: dict[str, F.Formula] | None = None) -> z3.BoolRef:
        if isinstance(f, F.Eq):
            return self.value_expr(f.predicate, f.value)
        if isinstance(f, F.In):
            return z3.Or(*[self.value_expr(f.predicate, v) for v in f.values])
        if isinstance(f, F.And):
            return z3.And(*[self.formula(a, conditions) for a in f.args])
        if isinstance(f, F.Or):
            return z3.Or(*[self.formula(a, conditions) for a in f.args])
        if isinstance(f, F.Not):
            return z3.Not(self.formula(f.arg, conditions))
        if isinstance(f, F.Ref):
            if conditions is None or f.condition_id not in conditions:
                raise KeyError(f"unresolved condition reference {f.condition_id!r}")
            return self.formula(conditions[f.condition_id], conditions)
        raise TypeError(f)


def check(solver: z3.Solver, *extra: z3.BoolRef) -> bool:
    """SAT check under temporary extra constraints; raises on ``unknown``."""
    solver.push()
    try:
        solver.add(*extra)
        r = solver.check()
    finally:
        solver.pop()
    if r == z3.unknown:
        raise SolverUnknownError(solver.reason_unknown())
    return r == z3.sat


def z3_version() -> str:
    return z3.get_version_string()
