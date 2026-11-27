"""Policy sensitivity analysis and implicit-policy recovery.

For every combination of the named policies, re-decide every (case, rule) pair
with gold facts and record:

* which decisions each policy changes on its own, and which change only when
  policies are combined (interactions);
* how many decisions are robust (identical under every combination);
* agreement with the direct-LLM baseline's cached answers, and the smallest
  policy sets that maximize it. These sets are the baseline's *implicit
  policies*, recovered as explicit, named assumptions.

No model calls are made; baseline answers come from a previous live run.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

from .extraction import build_record, load_cases
from .policies import POLICIES, evaluate_with_policies
from .rules import RULES

DEFAULT_BASELINE = Path(__file__).resolve().parents[1] / "results" / "benchmark_live_llm.json"


def run_policy_analysis(cases=None, baseline_results: Path | None = DEFAULT_BASELINE) -> dict:
    cases = cases or load_cases()
    ids = list(POLICIES)
    combos = [frozenset(c) for r in range(len(ids) + 1) for c in itertools.combinations(ids, r)]
    pairs = [(cid, rid) for cid, c in cases.items() for rid in RULES if rid in c.expected]
    records = {cid: build_record(c) for cid, c in cases.items()}

    decisions: dict[frozenset, dict[tuple, str]] = {}
    for combo in combos:
        decisions[combo] = {(cid, rid): evaluate_with_policies(RULES[rid], records[cid], combo).status.value
                            for cid, rid in pairs}
    base = decisions[frozenset()]

    single = {}
    for pid in ids:
        d = decisions[frozenset({pid})]
        single[pid] = [{"case": c, "rule": r, "from": base[(c, r)], "to": d[(c, r)]}
                       for c, r in pairs if d[(c, r)] != base[(c, r)]]
    explained_by_single = {(f["case"], f["rule"]) for fl in single.values() for f in fl}
    interactions = {}
    for combo in combos:
        for c, r in pairs:
            if decisions[combo][(c, r)] != base[(c, r)] and (c, r) not in explained_by_single:
                interactions.setdefault(f"{c}/{r}", set()).add(combo)
    interaction_rows = []
    for key, cs in interactions.items():
        minimal = [sorted(c) for c in cs if not any(o < c for o in cs)]
        c, r = key.split("/")
        interaction_rows.append({"case": c, "rule": r, "from": base[(c, r)],
                                 "minimal_policy_sets": sorted(minimal, key=len)})

    robust = [p for p in pairs if len({decisions[c][p] for c in combos}) == 1]
    result = {
        "policies": {p.id: {"kind": p.kind, "summary": p.summary, "source": p.source} for p in POLICIES.values()},
        "n_decisions": len(pairs),
        "n_combinations": len(combos),
        "robust_decisions": len(robust),
        "policy_dependent": sorted(f"{c}/{r}" for c, r in pairs if (c, r) not in set(robust)),
        "single_policy_flips": single,
        "interaction_flips": sorted(interaction_rows, key=lambda x: (x["case"], x["rule"])),
    }

    if baseline_results and Path(baseline_results).exists():
        rows = json.loads(Path(baseline_results).read_text())["rows"]
        bl = {(r["case_id"], r["rule_id"]): r["baseline_status"] for r in rows if r["baseline_status"]}
        scored = [p for p in pairs if p in bl]
        agree = {combo: sum(decisions[combo][p] == bl[p] for p in scored) for combo in combos}
        best = max(agree.values())
        best_sets = [c for c in combos if agree[c] == best]
        minimal_best = [c for c in best_sets if not any(o < c for o in best_sets)]
        top = minimal_best[0]
        result["baseline_agreement"] = {
            "n": len(scored),
            "default_policies": agree[frozenset()],
            "best": best,
            "minimal_best_policy_sets": [sorted(c) for c in sorted(minimal_best, key=len)],
            "remaining_disagreements_under_best": [
                {"case": c, "rule": r, "formal": decisions[top][(c, r)], "baseline": bl[(c, r)]}
                for c, r in scored if decisions[top][(c, r)] != bl[(c, r)]],
            "by_combination": sorted(({"policies": sorted(c), "agree": agree[c]} for c in combos),
                                     key=lambda x: (-x["agree"], len(x["policies"]))),
            "marginal_gain_from_default": {pid: agree[frozenset({pid})] - agree[frozenset()] for pid in ids},
        }
    return result


def to_markdown(res: dict) -> str:
    L = ["# Policy sensitivity analysis", "",
         f"{res['n_decisions']} decisions (gold facts) re-decided under all {res['n_combinations']} combinations of "
         f"{len(res['policies'])} named policies. No model calls; the direct-LLM answers come from the cached live run.",
         "",
         f"**{res['robust_decisions']}/{res['n_decisions']} decisions are identical under every policy combination.** "
         f"The other {res['n_decisions'] - res['robust_decisions']} depend on at least one policy choice: "
         + ", ".join(res["policy_dependent"]) + ".", "",
         "## Policies", "", "| Policy | Kind | What it does | Source / status |", "|---|---|---|---|"]
    for pid, p in res["policies"].items():
        L.append(f"| `{pid}` | {p['kind']} | {p['summary']} | {p['source']} |")
    L += ["", "## What each policy changes on its own", "", "| Policy | Decisions changed |", "|---|---|"]
    for pid, flips in res["single_policy_flips"].items():
        txt = "; ".join(f"{f['case']} {f['rule'].replace('ASCO-', '')}: {f['from']} → {f['to']}" for f in flips) or "none"
        L.append(f"| `{pid}` | {txt} |")
    if res["interaction_flips"]:
        L += ["", "## Changes that need policies in combination", ""]
        for f in res["interaction_flips"]:
            sets = " or ".join("{" + ", ".join(s) + "}" for s in f["minimal_policy_sets"])
            L.append(f"- {f['case']} {f['rule']}: {f['from']} changes only under {sets}")
    ba = res.get("baseline_agreement")
    if ba:
        L += ["", "## Recovering the direct LLM's implicit policies", "",
              f"Agreement with the direct-LLM baseline: **{ba['default_policies']}/{ba['n']}** with default policies, "
              f"**{ba['best']}/{ba['n']}** at best.", "",
              "Smallest policy sets that reach the best agreement:", ""]
        L += [f"- {{{', '.join(s)}}}" for s in ba["minimal_best_policy_sets"]]
        L += ["", "Gain from each policy alone: "
              + ", ".join(f"`{k}` +{v}" for k, v in ba["marginal_gain_from_default"].items()), ""]
        rem = ba["remaining_disagreements_under_best"]
        L += [f"Disagreements that no policy combination explains ({len(rem)}):", ""]
        L += [f"- {r['case']} {r['rule']}: formal {r['formal']}, baseline {r['baseline']}" for r in rem] or ["- none"]
    return "\n".join(L) + "\n"
