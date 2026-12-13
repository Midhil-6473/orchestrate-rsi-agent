"""Evaluator: deterministic checks per case (evidence, reasoning, decision)."""
import csv, json, os
from agent import Data, load_requests, DS

COLS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
        "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]


def evaluate(rows, requests, data=None):
    data = data or Data()
    req_by_id = {r["case_id"]: r for r in requests}
    verdicts, checks_total, checks_pass = [], 0, 0
    seen = set()
    for row in rows:
        req = req_by_id.get(row["case_id"])
        problems = []
        def check(ok, label):
            nonlocal checks_total, checks_pass
            checks_total += 1
            if ok:
                checks_pass += 1
            else:
                problems.append(label)
        check(req is not None, "unknown case_id")
        check(row["case_id"] not in seen, "duplicate case_id"); seen.add(row["case_id"])
        if req is None:
            verdicts.append((row["case_id"], "FAIL", problems)); continue
        budget = float(req["budget_usd"])
        try:
            allocs = json.loads(row["allocations_json"])
            metrics = json.loads(row["decision_metrics_json"])
            json.loads(row["creative_recommendations_json"]); json.loads(row["comparisons_json"])
            evidence = json.loads(row["evidence_refs_json"])
            check(all(isinstance(x, list) for x in [allocs, metrics, evidence]), "json cells not arrays")
        except Exception:
            check(False, "invalid JSON cell"); allocs, metrics, evidence = [], [], []
        total = sum(a["allocation_usd"] for a in allocs)
        check(total <= budget + 0.01, f"allocations {total} exceed budget {budget}")
        check(abs(total + float(row["unallocated_budget_usd"]) - budget) < 0.01, "budget does not reconcile")
        scopes = {s["scope_id"]: s for s in data.scopes_by_case.get(req["case_id"], [])}
        metric_by_key = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in metrics}
        for a in allocs:
            sid = a["scope"]["scope_id"]
            check(sid in scopes and scopes[sid]["eligible"] == 1, f"funded ineligible/unknown scope {sid}")
            if sid in scopes and scopes[sid]["max_spend_usd"] is not None:
                check(a["allocation_usd"] <= scopes[sid]["max_spend_usd"] + 0.01, f"scope cap breached {sid}")
            lim = data.ad_limit(sid, a["ad_variant_id"], req["as_of"])
            if lim and lim["max_spend_usd"] is not None:
                check(a["allocation_usd"] <= lim["max_spend_usd"] + 0.01, f"ad limit breached {a['ad_variant_id']}")
            m = metric_by_key.get((a["ad_variant_id"], sid))
            check(m is not None, f"no decision metric for funded {a['ad_variant_id']}")
            if m:
                check(m["secondary"]["meets_limit"] is True, f"funded placement secondary limit not confirmed {a['ad_variant_id']}")
        check(len(evidence) > 0, "no evidence refs")
        check(bool(row["rationale"].strip()), "empty rationale")
        verdicts.append((row["case_id"], "PASS" if not problems else "FAIL", problems))
    missing = set(req_by_id) - seen
    score = checks_pass / checks_total if checks_total else 0.0
    return {"verdicts": verdicts, "score": score, "checks_pass": checks_pass,
            "checks_total": checks_total, "missing_cases": sorted(missing),
            "pass_cases": sum(1 for _, v, _ in verdicts if v == "PASS")}


def write_evaluation(result, path):
    lines = ["# Evaluation report", "",
             f"Evaluator score: {result['score']:.3f} ({result['checks_pass']}/{result['checks_total']} checks), "
             f"{result['pass_cases']}/{len(result['verdicts'])} cases PASS. "
             "Checks: case coverage/duplicates, JSON schema, budget reconciliation, scope eligibility and caps, "
             "ad limits, secondary-limit confirmation for funded placements, evidence presence, rationale presence. "
             "Evidence retrieval is as_of-filtered inside the agent's data tools.", ""]
    for case_id, verdict, problems in result["verdicts"]:
        lines.append(f"- {case_id}: {verdict}" + (f" — {'; '.join(problems)}" if problems else ""))
    if result["missing_cases"]:
        lines.append(f"\nMissing cases: {', '.join(result['missing_cases'])}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
