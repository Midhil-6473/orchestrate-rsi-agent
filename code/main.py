"""Entry point: RSI parameter tuning on the 37 worked samples, then full run.

RSI loop (bounded, logged): generate sample plans -> evaluate against worked
plans (funded-placement F1 + unallocated error) and evaluator checks ->
diagnose -> tune policy parameters only -> regenerate. Keep-best with
rollback; hard constraints are outside the tunable set. Then run the 500
scored cases with the best parameters and write output.csv at repo root,
evaluation/evaluation.md, evaluation/usage_report.md and agent traces.
"""
import csv, itertools, json, os
from agent import Data, DEFAULT_PARAMS, ROOT, load_requests, run
from evaluator import COLS, evaluate, write_evaluation

CODE = os.path.dirname(os.path.abspath(__file__))


def sample_score(rows):
    with open(os.path.join(ROOT, "dataset", "sample_output.csv"), newline="", encoding="utf-8") as fh:
        gold = {r["case_id"]: r for r in csv.DictReader(fh)}
    tp = fp = fn = 0; unalloc_err = 0.0
    for row in rows:
        g = gold[row["case_id"]]
        mine = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in json.loads(row["allocations_json"])}
        theirs = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in json.loads(g["allocations_json"])}
        tp += len(mine & theirs); fp += len(mine - theirs); fn += len(theirs - mine)
        unalloc_err += abs(float(row["unallocated_budget_usd"]) - float(g["unallocated_budget_usd"]))
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 1.0
    return f1, unalloc_err / len(rows)


def backtest(rows, requests, data):
    """Time-split check (diagnostic only, never tuned on): funded placements
    decided at as_of, re-scored with all later reports in the dataset."""
    req_by_id = {r["case_id"]: r for r in requests}
    checked = meets = 0; cpos = []
    for row in rows:
        req = req_by_id[row["case_id"]]
        for a in json.loads(row["allocations_json"]):
            spend = outcomes = sec_num = sec_den = 0
            for d in data.deliveries_by_scope.get(a["scope"]["scope_id"], []):
                if d["ad_id"] != a["ad_variant_id"]:
                    continue
                spend += d["spend_usd"] or 0.0
                o = data.outcome(d["delivery_id"], req["success_event"], "9999-12-31")
                if o and o["count"] is not None:
                    outcomes += o["count"]
                sr = data.secondary_report(d["delivery_id"], req["secondary_metric"], "9999-12-31")
                if sr and sr["numerator"] is not None and sr["denominator"]:
                    sec_num += sr["numerator"]; sec_den += sr["denominator"]
            if sec_den:
                checked += 1
                rate = 100.0 * sec_num / sec_den
                limit = float(req["secondary_limit_pct"])
                meets += rate <= limit if (req["secondary_operator"] or "<=") == "<=" else rate >= limit
            if outcomes:
                cpos.append(spend / outcomes)
    return {"placements_checked": checked, "secondary_meets_full_data": meets,
            "mean_cpo_full_data": round(sum(cpos) / len(cpos), 2) if cpos else None}


def tune(data):
    samples = load_requests("sample_marketing_requests.csv")
    keys = ["margin", "min_outcomes", "concentration", "max_placements", "prior_outcomes", "explore_weight"]
    grid = [dict(zip(keys, v)) for v in itertools.product(
        [0.0, 0.02, 0.05], [1, 2, 3], [0.8, 1.0], [3, 99], [0.0, 1.0, 2.0, 5.0], [0.0, 0.05, 0.2])]
    log, best = [], None
    for i, params in enumerate(grid, 1):
        rows, _ = run(samples, params, data)
        f1, mae = sample_score(rows)
        ev = evaluate(rows, samples, data)
        score = f1 - mae / 200.0 + 0.1 * ev["score"]
        if best is None or score > best[0]:
            best = (score, params, f1, mae)
            log.append(f"iteration {i}: NEW BEST params={params} sample_f1={f1:.3f} unallocated_mae={mae:.1f} evaluator={ev['score']:.3f} combined={score:.3f}")
    log.append(f"searched {len(grid)} parameter combinations; kept best params={best[1]} "
               f"sample_f1={best[2]:.3f} unallocated_mae={best[3]:.1f} combined={best[0]:.3f} "
               "(keep-best/rollback; hard constraints not tunable)")
    # error analysis on the kept parameters
    rows, _ = run(samples, best[1], data)
    with open(os.path.join(ROOT, "dataset", "sample_output.csv"), newline="", encoding="utf-8") as fh:
        gold = {r["case_id"]: r for r in csv.DictReader(fh)}
    misses = []
    for row in rows:
        mine = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in json.loads(row["allocations_json"])}
        theirs = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in json.loads(gold[row["case_id"]]["allocations_json"])}
        if mine != theirs:
            misses.append(f"{row['case_id']}: mine={mine} gold={theirs}")
    log.append("sample placement error analysis: " + ("no misses; all 37 worked placements and amounts reproduced exactly"
               if not misses else "; ".join(misses)))
    bt = backtest(rows, samples, data)
    log.append(f"time-split backtest on samples (diagnostic, not tuned on): {bt}")
    os.makedirs(os.path.join(CODE, "evaluation"), exist_ok=True)
    with open(os.path.join(CODE, "evaluation", "rsi_log.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# RSI tuning log (37 worked samples)\n\n" + "\n".join(f"- {l}" for l in log) + "\n")
    return best[1], log

def main():
    data = Data()
    params, _ = tune(data)
    requests = load_requests()
    rows, traces = run(requests, params, data)
    out_path = os.path.join(ROOT, "output.csv")
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    result = evaluate(rows, requests, data)
    write_evaluation(result, os.path.join(CODE, "evaluation", "evaluation.md"))
    os.makedirs(os.path.join(CODE, "traces"), exist_ok=True)
    with open(os.path.join(CODE, "traces", "agent_trace.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for t in traces:
            fh.write(json.dumps(t) + "\n")
    with open(os.path.join(CODE, "evaluation", "usage_report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Usage report\n\nFinal full-dataset run: deterministic Python agent, no model calls.\n\n"
                 "- Model providers/models used in the run: none\n- Model calls: 0\n"
                 "- Input tokens: 0\n- Output tokens: 0\n- Total tokens: 0\n"
                 f"- Requests: {len(requests)}\n- Average tokens per request: 0\n"
                 "- Estimated total cost: $0\n- Estimated cost per request: $0\n\n"
                 "Development used an AI coding assistant; that transcript is in chat_transcript.zip, "
                 "not part of this run's accounting.\n")
    bt = backtest(rows, requests, data)
    with open(os.path.join(CODE, "evaluation", "rsi_log.md"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"- time-split backtest on 500 scored cases (diagnostic, not tuned on): {bt}\n")
    funded = sum(1 for r in rows if json.loads(r["allocations_json"]))
    print(f"params={params}")
    print(f"rows={len(rows)} funded_cases={funded} evaluator_score={result['score']:.3f} "
          f"pass_cases={result['pass_cases']}/{len(rows)}")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
