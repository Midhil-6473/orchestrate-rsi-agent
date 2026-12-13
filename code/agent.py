"""Goal-based campaign allocation agent (deterministic, stdlib only).

Guardrail layers:
1. Hard constraints: allocation <= budget, scope/ad caps, secondary limit with
   safety margin, as_of cutoff enforced inside every data-access helper.
2. Evidence traceability: every metric/claim carries source report IDs.
3. Statistical: minimum outcomes, shrinkage prior, concentration cap.
4. RSI: policy parameters tuned against the 37 worked samples (see main.py);
   hard constraints live outside the tunable parameter set.
5. Output schema validation before writing (see evaluator.py).
"""
import csv, json, math, os, re, sqlite3
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DS = os.path.join(ROOT, "dataset")

DEFAULT_PARAMS = {"margin": 0.0, "min_outcomes": 1, "concentration": 1.0, "prior_outcomes": 0.0, "max_placements": 99, "explore_weight": 0.05}


def _rows(db, table):
    con = sqlite3.connect(f"file:{os.path.join(DS, db)}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    out = [dict(r) for r in con.execute(f"SELECT * FROM {table}")]
    con.close()
    return out


class Data:
    def __init__(self):
        self.scopes_by_case = defaultdict(list)
        for s in _rows("case_scopes.sqlite", "case_scopes"):
            if s["case_id"]:
                self.scopes_by_case[s["case_id"]].append(s)
        self.deliveries_by_scope = defaultdict(list)
        self.delivery_by_id = {}
        for d in _rows("delivery_report.sqlite", "delivery_report"):
            self.deliveries_by_scope[d["scope_id"]].append(d)
            self.delivery_by_id[d["delivery_id"]] = d
        self.ads = {a["ad_id"]: a for a in _rows("ads.sqlite", "ads")}
        # reports sorted by reported_on; helpers pick latest at/before as_of
        self.outcomes = defaultdict(list)
        for r in _rows("outcome_reports.sqlite", "outcome_reports"):
            self.outcomes[(r["delivery_id"], r["event"])].append(r)
        self.secondary = defaultdict(list)
        for r in _rows("secondary_reports.sqlite", "secondary_reports"):
            self.secondary[(r["delivery_id"], r["metric"])].append(r)
        for v in list(self.outcomes.values()) + list(self.secondary.values()):
            v.sort(key=lambda r: r["reported_on"])
        self.ad_limits = defaultdict(list)
        for r in _rows("ad_limits.sqlite", "ad_limits"):
            self.ad_limits[(r["scope_id"], r["ad_id"])].append(r)
        for v in self.ad_limits.values():
            v.sort(key=lambda r: r["reported_on"])
        self.ab_by_delivery = defaultdict(list)
        for r in _rows("ab_tests.sqlite", "ab_tests"):
            self.ab_by_delivery[r["delivery_id"]].append(r)
        self.segments_by_delivery = defaultdict(list)
        for r in _rows("video_segment_metrics.sqlite", "video_segment_metrics"):
            self.segments_by_delivery[r["delivery_id"]].append(r)

    # --- as_of-enforced accessors (guardrail layer 1) ---
    @staticmethod
    def _latest(reports, as_of):
        best = None
        for r in reports:
            if r["reported_on"] <= as_of:
                best = r
        return best

    def outcome(self, delivery_id, event, as_of):
        return self._latest(self.outcomes.get((delivery_id, event), []), as_of)

    def secondary_report(self, delivery_id, metric, as_of):
        return self._latest(self.secondary.get((delivery_id, metric), []), as_of)

    def ad_limit(self, scope_id, ad_id, as_of):
        return self._latest(self.ad_limits.get((scope_id, ad_id), []), as_of)


def _f(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def parse_ad_values(question):
    """Signed contribution per unit stated per ad in the question text."""
    vals = {}
    for amt, ad in re.findall(r"\$([\d.]+)\s+per[^.]*?for\s+(ad_\d+)", question):
        vals[ad] = float(amt)
    # "... $22 per qualifying unit for ad_09 and $25 for ad_11"
    for amt, ad in re.findall(r"\$([\d.]+)\s+for\s+(ad_\d+)", question):
        vals.setdefault(ad, float(amt))
    return vals


def parse_question(req):
    """Question-specific constraints (step 1 parser layer).

    Extracts only constraints stated in the request text: minimum confirmed
    outcomes, at-most-one/full-budget alternatives, shared caps (latest
    version effective by as_of), proposed-test pricing (per-arm media +
    one-time fee), named test region, and fixed forecast booking options.
    """
    q, as_of = req["question"], req["as_of"]
    out = {"ad_values": parse_ad_values(q), "min_outcomes": None,
           "at_most_one": bool(re.search(r"use at most one|full-budget alternatives", q, re.I)),
           "shared_caps": [], "test_per_arm_usd": None, "test_fee_usd": 0.0,
           "test_region": None, "fixed_options": None, "one_more_block_usd": None}
    m = re.search(r"require at least (\d+) confirmed outcomes", q, re.I)
    if m:
        out["min_outcomes"] = int(m.group(1))
    m = re.search(r"one more \$([\d,.]+) block", q, re.I)
    if m:
        out["one_more_block_usd"] = float(m.group(1).replace(",", ""))
    # shared cap: ads named once, cap versions dated; take latest effective <= as_of
    m = re.search(r"shared cap covers ((?:ad_\d+(?: and |, )?)+) together", q, re.I)
    if m:
        ads = re.findall(r"ad_\d+", m.group(1))
        versions = [(d, float(a.replace(",", ""))) for d, a in
                    re.findall(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$([\d,.]+)", q, re.I)]
        usable = [(d, a) for d, a in versions if d <= as_of]
        if ads and usable:
            eff, amt = max(usable)
            out["shared_caps"].append({"ads": ads, "amount_usd": amt, "effective_on": eff})
    # proposed-test pricing
    for pat in (r"at least \$([\d,.]+) of media per arm", r"\$([\d,.]+) of media for each arm",
                r"\$([\d,.]+)-per-arm", r"reserve an experiment at \$([\d,.]+)"):
        m = re.search(pat, q, re.I)
        if m:
            out["test_per_arm_usd"] = float(m.group(1).replace(",", "")); break
    m = re.search(r"one-time \$([\d,.]+) (?:setup )?fee", q, re.I)
    if m:
        out["test_fee_usd"] = float(m.group(1).replace(",", ""))
    m = re.search(r"test slot in ([A-Z][A-Za-z\- ]+?) using", q)
    if m:
        out["test_region"] = m.group(1).strip()
    if "fixed booking options" in q.lower():
        out["fixed_options"] = _parse_fixed_options(q)
    return out


def _parse_fixed_options(q):
    """Parse the signed-media-plan fixed options template into option dicts."""
    options = []
    # standalone: "Seattle video: spend $60 on ad_13 in Seattle for 12 qualifying orders from 20 installs with 3 expected uninstalls."
    for region, amt, ad, _region2, orders, installs, sec in re.findall(
            r"([A-Z][A-Za-z ]+?) (?:video|text): spend \$([\d,.]+) on (ad_\d+) in ([A-Z][A-Za-z ]+?) for (\d+) qualifying orders from (\d+) installs with (\d+) expected", q):
        options.append({"name": f"{region.strip()} standalone", "bundle": False,
                        "legs": [{"region": region.strip(), "ad_id": ad, "amount_usd": float(amt),
                                  "orders": int(orders), "installs": int(installs), "secondary": int(sec)}]})
    # bundle: "spend $42 on Seattle ad_13 for 10 qualifying orders and $58 on Boston ad_12 for 7. The bundle projects 1 uninstall from 12 Seattle installs and 1 from 18 Boston installs."
    m = re.search(r"bundle: spend \$([\d,.]+) on ([A-Z][A-Za-z ]+?) (ad_\d+) for (\d+) qualifying orders and "
                  r"\$([\d,.]+) on ([A-Z][A-Za-z ]+?) (ad_\d+) for (\d+)\.", q, re.I)
    if m:
        legs = [{"region": m.group(2).strip(), "ad_id": m.group(3), "amount_usd": float(m.group(1)),
                 "orders": int(m.group(4)), "installs": None, "secondary": None},
                {"region": m.group(6).strip(), "ad_id": m.group(7), "amount_usd": float(m.group(5)),
                 "orders": int(m.group(8)), "installs": None, "secondary": None}]
        pm = re.search(r"bundle projects (\d+) uninstall from (\d+) ([A-Z][A-Za-z ]+?) installs and (\d+) from (\d+) ([A-Z][A-Za-z ]+?) installs", q, re.I)
        if pm:
            for leg in legs:
                if leg["region"].lower() == pm.group(3).strip().lower():
                    leg["secondary"], leg["installs"] = int(pm.group(1)), int(pm.group(2))
                if leg["region"].lower() == pm.group(6).strip().lower():
                    leg["secondary"], leg["installs"] = int(pm.group(4)), int(pm.group(5))
        options.append({"name": "two-market bundle", "bundle": True, "legs": legs})
    return options or None


def _fixed_option_choice(data, req, cands, parsed):
    """Choose fixed forecast booking options: max projected orders subject to
    budget, cumulative scope/ad caps, and combined projected secondary limit.
    Bundle overlaps standalones, so it can only be chosen alone."""
    budget = _f(req["budget_usd"], 0.0)
    limit = _f(req["secondary_limit_pct"])
    cand_by = {(c["ad_id"], c["scope"]["region"].lower()): c for c in cands}
    options = parsed["fixed_options"] or []
    subsets = [[o] for o in options] + [[o for o in options if not o["bundle"]]] if len(options) > 1 else [[o] for o in options]
    best = None
    for subset in subsets:
        legs = [leg for o in subset for leg in o["legs"]]
        cost = sum(l["amount_usd"] for l in legs)
        if cost > budget:
            continue
        scope_used, ok = {}, True
        for leg in legs:
            c = cand_by.get((leg["ad_id"], leg["region"].lower()))
            if c is None or c["scope"]["eligible"] != 1:
                ok = False; break
            leg["scope_id"] = c["scope"]["scope_id"]
            scope_used[leg["scope_id"]] = scope_used.get(leg["scope_id"], 0) + leg["amount_usd"]
            cap = c["scope"]["max_spend_usd"]
            if (cap is not None and scope_used[leg["scope_id"]] > cap) or leg["amount_usd"] > c["cap"]:
                ok = False; break
        if not ok:
            continue
        installs = sum(l["installs"] or 0 for l in legs)
        sec = sum(l["secondary"] or 0 for l in legs)
        rate = 100.0 * sec / installs if installs else None
        if rate is None or (limit is not None and rate > limit):
            continue
        orders = sum(l["orders"] for l in legs)
        if best is None or orders > best[0]:
            best = (orders, cost, rate, sec, installs, subset, legs)
    return best


def candidates(data, req):
    """Aggregate evidence per (ad, scope) for the case, as_of filtered."""
    as_of, out = req["as_of"], {}
    scopes = data.scopes_by_case.get(req["case_id"], [])
    eligible = [s for s in scopes if s["eligible"] == 1]
    for scope in (eligible or scopes):
        for d in data.deliveries_by_scope.get(scope["scope_id"], []):
            if d["delivery_date"] > as_of:
                continue
            ad = data.ads.get(d["ad_id"])
            if not ad or ad["campaign_id"] != req["campaign_id"] or ad["ad_source"] != "campaign":
                continue
            key = (d["ad_id"], scope["scope_id"])
            c = out.setdefault(key, {"ad_id": d["ad_id"], "scope": scope, "spend": 0.0,
                                     "outcomes": 0, "outcome_pending": False, "outcome_seen": False,
                                     "sec_num": 0, "sec_den": 0, "sec_pending": False, "sec_seen": False,
                                     "deliveries": [], "evidence": []})
            c["spend"] += d["spend_usd"] or 0.0
            c["deliveries"].append(d["delivery_id"])
            c["evidence"].append({"source_id": d["delivery_id"],
                                  "detail": f"Delivery {d['delivery_date']} spend ${d['spend_usd']:.0f}, {d['impressions']} impressions."})
            o = data.outcome(d["delivery_id"], req["success_event"], as_of)
            if o:
                c["outcome_seen"] = True
                if o["count"] is None:
                    c["outcome_pending"] = True
                    c["evidence"].append({"source_id": o["report_id"], "detail": "Qualifying outcome count pending at cutoff."})
                else:
                    c["outcomes"] += o["count"]
                    c["evidence"].append({"source_id": o["report_id"],
                                          "detail": f"{o['count']} qualifying outcomes ({req['success_event']}) reported {o['reported_on']}."})
            s = data.secondary_report(d["delivery_id"], req["secondary_metric"], as_of)
            if s:
                c["sec_seen"] = True
                if s["numerator"] is None or s["denominator"] in (None, 0):
                    c["sec_pending"] = True
                    c["evidence"].append({"source_id": s["report_id"], "detail": "Secondary metric pending at cutoff."})
                else:
                    c["sec_num"] += s["numerator"]; c["sec_den"] += s["denominator"]
                    c["evidence"].append({"source_id": s["report_id"],
                                          "detail": f"Secondary {s['numerator']}/{s['denominator']} reported {s['reported_on']}."})
    return list(out.values())


def enrich(data, req, cands, params):
    budget = _f(req["budget_usd"], 0.0)
    limit = _f(req["secondary_limit_pct"])
    op = req["secondary_operator"] or "<="
    parsed = parse_question(req)
    ad_values = parsed["ad_values"]
    base_value = _f(req["outcome_value_usd"])
    incentive = _f(req["incentive_cost_usd"], 0.0) or 0.0
    cpos = sorted(c["spend"] / c["outcomes"] for c in cands if c["outcomes"])
    median_cpo = cpos[len(cpos) // 2] if cpos else 10.0
    for c in cands:
        c["cpo"] = c["spend"] / c["outcomes"] if c["outcomes"] else None
        # shrinkage toward campaign-median cost per outcome (layer 3);
        # prior_outcomes=0 reproduces the unshrunk prototype ranking
        prior = params.get("prior_outcomes", 0.0)
        c["cpo_shrunk"] = (c["spend"] + prior * median_cpo) / (c["outcomes"] + prior) if c["outcomes"] else None
        value = ad_values.get(c["ad_id"], base_value)
        c["net_value"] = (value - incentive - c["cpo"]) if (value is not None and c["cpo"] is not None) else None
        c["sec_value"] = 100.0 * c["sec_num"] / c["sec_den"] if c["sec_den"] else None
        if c["sec_pending"] or not c["sec_seen"] or c["sec_value"] is None:
            c["sec_status"], c["meets"] = ("pending" if c["sec_seen"] else "unavailable"), None
        else:
            c["sec_status"] = "confirmed"
            c["meets"] = c["sec_value"] <= limit if op == "<=" else c["sec_value"] >= limit
        # cap: scope cap, ad limit, remaining capacity, concentration (layers 1+3)
        cap = budget * params["concentration"]
        if c["scope"]["max_spend_usd"] is not None:
            cap = min(cap, c["scope"]["max_spend_usd"])
        lim = data.ad_limit(c["scope"]["scope_id"], c["ad_id"], req["as_of"])
        c["ad_limit"] = lim
        if lim:
            if lim["max_spend_usd"] is not None:
                cap = min(cap, lim["max_spend_usd"])
            if lim["remaining_capacity"] is not None and c["cpo"]:
                cap = min(cap, lim["remaining_capacity"] * c["cpo"])
            c["evidence"].append({"source_id": lim["limit_id"],
                                  "detail": f"Ad spend limit ${lim['max_spend_usd']} effective {lim['effective_on']}."})
        c["cap"] = max(0.0, cap)
        margin_ok = False
        if c["meets"] and c["sec_value"] is not None:
            margin_ok = c["sec_value"] <= limit * (1 - params["margin"]) if op == "<=" \
                else c["sec_value"] >= limit * (1 + params["margin"])
        min_outcomes = max(params["min_outcomes"], parsed["min_outcomes"] or 0)
        c["fundable"] = bool(c["scope"]["eligible"] == 1 and margin_ok and c["cap"] > 0
                             and c["outcomes"] >= min_outcomes
                             and (req["objective"] != "net_value" or (c["net_value"] or -1) > 0))
        # bandit-style score: exploit shrunk efficiency, small exploration bonus for thin evidence
        if req["objective"] == "net_value":
            c["score"] = -(c["net_value"] or -1e9)
        else:
            c["score"] = (c["cpo_shrunk"] if c["cpo_shrunk"] is not None else 1e9) \
                         - params.get("explore_weight", 0.05) / math.sqrt(c["outcomes"] + 1)
    return cands


def plan_case(data, req, params):
    budget = _f(req["budget_usd"], 0.0)
    cands = enrich(data, req, candidates(data, req), params)
    fundable = sorted([c for c in cands if c["fundable"]], key=lambda c: c["score"])
    fixed = _fixed_option_choice(data, req, cands, parse_question(req)) if parse_question(req)["fixed_options"] else None
    parsed = parse_question(req)
    max_placements = 1 if parsed["at_most_one"] else params.get("max_placements", 99)
    allocations, remaining = [], budget
    scope_used, shared_used = {}, [0.0] * len(parsed["shared_caps"])
    for c in fundable:
        # scope cap is cumulative across ads funded in that scope (gold plans
        # never exceed it in total); shared caps are cumulative across named ads
        room = min(c["cap"], remaining)
        scope_cap = c["scope"]["max_spend_usd"]
        if scope_cap is not None:
            room = min(room, scope_cap - scope_used.get(c["scope"]["scope_id"], 0.0))
        for i, sc in enumerate(parsed["shared_caps"]):
            if c["ad_id"] in sc["ads"]:
                room = min(room, sc["amount_usd"] - shared_used[i])
        amt = int(room)
        if amt <= 0:
            continue
        allocations.append({"ad_variant_id": c["ad_id"], "scope": {"scope_id": c["scope"]["scope_id"]},
                            "allocation_usd": amt})
        c["allocated"] = amt
        remaining -= amt
        scope_used[c["scope"]["scope_id"]] = scope_used.get(c["scope"]["scope_id"], 0.0) + amt
        for i, sc in enumerate(parsed["shared_caps"]):
            if c["ad_id"] in sc["ads"]:
                shared_used[i] += amt
        if remaining <= 0 or len(allocations) >= max_placements:
            break
    if fixed:
        orders, cost, rate, sec, installs, subset, legs = fixed
        allocations = [{"ad_variant_id": l["ad_id"], "scope": {"scope_id": l["scope_id"]},
                        "allocation_usd": int(l["amount_usd"])} for l in legs]
    unallocated = round(budget - sum(a["allocation_usd"] for a in allocations), 2)

    limit, op = _f(req["secondary_limit_pct"]), req["secondary_operator"] or "<="
    metrics, evidence = [], [{"source_id": req["case_id"],
                               "detail": f"Request as of {req['as_of']}, budget ${budget:.0f}, objective {req['objective']}."}]
    seen_scopes = set()
    for c in sorted(cands, key=lambda x: x["score"]):
        if c["scope"]["scope_id"] not in seen_scopes:
            seen_scopes.add(c["scope"]["scope_id"])
            s = c["scope"]
            evidence.append({"source_id": s["scope_id"],
                             "detail": f"{s['region']}, {s['audience']}, {s['platform']}; eligible={s['eligible']}, cap={s['max_spend_usd']}."})
        if req["objective"] == "net_value":
            primary = {"name": "net_value", "value": round(c["net_value"], 2) if c["net_value"] is not None else None,
                       "unit": "USD", "status": "confirmed" if c["net_value"] is not None else
                       ("pending" if c["outcome_pending"] else "unavailable")}
        elif req["objective"] == "max_confirmed_outcomes":
            primary = {"name": "max_confirmed_outcomes", "value": c["outcomes"] if c["outcome_seen"] else None,
                       "unit": "outcomes", "status": "confirmed" if c["outcome_seen"] and not c["outcome_pending"] else
                       ("pending" if c["outcome_pending"] else "unavailable")}
        else:
            primary = {"name": "cost_per_outcome", "value": round(c["cpo"], 2) if c["cpo"] is not None else None,
                       "unit": "USD", "status": "confirmed" if c["cpo"] is not None else
                       ("pending" if c["outcome_pending"] else "unavailable")}
        metrics.append({"ad_variant_id": c["ad_id"], "scope": {"scope_id": c["scope"]["scope_id"]},
                        "spend_usd": round(c["spend"], 2), "qualifying_outcomes": c["outcomes"],
                        "primary": primary,
                        "secondary": {"name": req["secondary_metric"],
                                      "value": round(c["sec_value"], 2) if c["sec_value"] is not None else None,
                                      "unit": "percent", "status": c["sec_status"],
                                      "operator": op, "limit": limit, "meets_limit": c["meets"]}})
        evidence.extend(c["evidence"])

    comparisons, creative = [], []
    # --- richer comparisons (step 2): arm-level findings with counts ---
    comp_ids = {}
    for c in cands:
        for did in c["deliveries"]:
            for ab in data.ab_by_delivery.get(did, []):
                if ab["reported_on"] <= req["as_of"]:
                    comp_ids.setdefault(ab["comparison_id"], []).append(ab)
    for cid, arms_rows in comp_ids.items():
        arm_stats = {}
        for ab in arms_rows:
            st = arm_stats.setdefault(ab["arm_id"], {"spend": 0.0, "outcomes": 0, "sec_num": 0, "sec_den": 0,
                                                     "pending": False, "deliveries": []})
            d = data.delivery_by_id.get(ab["delivery_id"])
            if d:
                st["spend"] += d["spend_usd"] or 0.0; st["deliveries"].append(d["delivery_id"])
            o = data.outcome(ab["delivery_id"], req["success_event"], req["as_of"])
            if o:
                if o["count"] is None: st["pending"] = True
                else: st["outcomes"] += o["count"]
            sr = data.secondary_report(ab["delivery_id"], req["secondary_metric"], req["as_of"])
            if sr:
                if sr["numerator"] is None or sr["denominator"] in (None, 0): st["pending"] = True
                else: st["sec_num"] += sr["numerator"]; st["sec_den"] += sr["denominator"]
        parts = []
        for arm_id in sorted(arm_stats):
            st = arm_stats[arm_id]
            cpo = st["spend"] / st["outcomes"] if st["outcomes"] else None
            rate = 100.0 * st["sec_num"] / st["sec_den"] if st["sec_den"] else None
            meets = (rate <= limit if op == "<=" else rate >= limit) if rate is not None else None
            parts.append(f"{arm_id}: ${st['spend']:.0f} spend, {st['outcomes']} qualifying outcomes"
                         + (f" (${cpo:.2f} per outcome)" if cpo else "")
                         + (f", {req['secondary_metric']} {st['sec_num']}/{st['sec_den']} = {rate:.1f}% "
                            f"({'meets' if meets else 'misses'} {op} {limit}%)" if rate is not None else ", secondary pending/unavailable")
                         + ("; some results pending at cutoff" if st["pending"] else "") + ".")
        changed = arms_rows[0]["changed_element"] or ""
        sentences = [x.strip() for x in re.split(r"(?<=\.)\s+", changed) if x.strip()]
        varied = next((x for x in sentences if re.search(r"chang|differ|variant|edit|instead|versus|test", x, re.I)),
                      sentences[0] if sentences else "creative variant")
        held_raw = arms_rows[0]["held_fixed"] or ""
        hm = re.search(r"shared ([^.]+)\.", held_raw, re.I)
        held = [x.strip() for x in re.split(r",| and ", hm.group(1))] if hm else ([held_raw[:120]] if held_raw else [])
        comparisons.append({"status": "analyzed", "comparison_id": cid,
                            "arms": sorted(arm_stats), "varied": [varied[:200]],
                            "held_fixed": [h for h in held if h][:8],
                            "finding": " ".join(parts) + " Only arms meeting the secondary limit on settled evidence are funded; element-level credit is claimed only for the varied element above."})
        evidence.append({"source_id": cid, "detail": f"Completed A/B comparison arms {', '.join(sorted(arm_stats))} reported by cutoff; arm counts in comparisons_json."})
    # proposed test: priced in request, explicitly asked, draft creative question, or thin evidence
    q_low = req["question"].lower()
    draft_m = re.search(r"draft creative question is [‘']([^’']+)[’']", req["question"], re.I)
    asks_test = bool(parsed["test_per_arm_usd"] or draft_m or
                     re.search(r"\b(propose|design|recommend|sketch|draft)\b[^.]*\b(test|comparison|experiment)\b|a/b test|test slot|how would you test|what a/b test", q_low))
    thin = [c for c in cands if c["scope"]["eligible"] == 1 and (c["sec_pending"] or c["outcomes"] < params["min_outcomes"])]
    if asks_test or (not comparisons and thin and (not fundable or unallocated > 0)):
        base = fundable[0] if fundable else (thin[0] if thin else (cands[0] if cands else None))
        if base is not None:
            region = parsed["test_region"] or base["scope"]["region"]
            variant = (draft_m.group(1).strip().rstrip("?") if draft_m else
                       "creative variant addressing the question's stated angle")
            comp = {"status": "proposed", "comparison_id": None,
                    "arms": [f"{base['ad_id']} current", f"{base['ad_id']} variant: {variant}"],
                    "varied": [variant],
                    "held_fixed": [f"{region} audience", "placement", "offer", "CTA", "spend per arm"],
                    "decision_rule": (f"Switch to the variant only if, after both arms settle, it improves {req['objective']} "
                                      f"versus current and {req['secondary_metric']} meets {op} {limit}%; keep current if unclear or the limit is missed.")}
            if parsed["test_per_arm_usd"]:
                est = 2 * parsed["test_per_arm_usd"] + parsed["test_fee_usd"]
                comp.update({"estimated_cost_usd": est, "available_for_test_usd": unallocated,
                             "fits_budget": est <= unallocated})
            comparisons.append(comp)
    # --- creative recommendations: video segment, copy/CTA, peer idea ---
    best = None
    for c in cands:
        for did in c["deliveries"]:
            for seg in data.segments_by_delivery.get(did, []):
                if seg["reported_on"] <= req["as_of"] and seg["segment_start_ms"] >= 3000 and seg["playbacks_at_start"]:
                    rate = (seg["cta_clicks"] or 0) / seg["playbacks_at_start"]
                    if best is None or rate > best[0]:
                        best = (rate, c, seg)
    if best and best[0] > 0:
        _, c, seg = best
        fmt = lambda ms: f"{ms//60000:02d}:{(ms//1000)%60:02d}"
        creative.append({"ad_variant_id": c["ad_id"], "element": "video opening",
                         "reference": f"{fmt(seg['segment_start_ms'])}–{fmt(seg['segment_end_ms'])}",
                         "proposed_change": "Test a cut that opens with this high-CTA segment.",
                         "reason": f"Segment CTA rate {best[0]:.1%} is the strongest late segment; measure qualifying outcomes before funding the edit.",
                         "source_id": seg["segment_report_id"]})
        evidence.append({"source_id": seg["segment_report_id"],
                         "detail": f"Video segment {fmt(seg['segment_start_ms'])}–{fmt(seg['segment_end_ms'])} CTA clicks {seg['cta_clicks']}."})
    asks_creative = bool(asks_test or re.search(r"copy|headline|cta|call to action|message|sentence|creative|opening|image|video", q_low))
    if asks_creative and fundable:
        top = fundable[0]; ad = data.ads.get(top["ad_id"], {})
        copy = (ad.get("ad_copy") or "").strip()
        if copy:
            first = re.split(r"(?<=\.)\s+", copy)[0][:180]
            creative.append({"ad_variant_id": top["ad_id"], "element": "ad copy opening",
                             "reference": first,
                             "proposed_change": "Test leading with the eligibility/qualifying cue from this opening line, keeping offer, CTA and audience fixed.",
                             "reason": (f"Funded placement evidence: {top['outcomes']} qualifying outcomes at "
                                        f"${top['cpo']:.2f} per outcome with {req['secondary_metric']} {top['sec_value']:.1f}% within {op} {limit}%; "
                                        "the test isolates the copy opening before any rollout of the edit."),
                             "source_id": top["ad_id"]})
            evidence.append({"source_id": top["ad_id"],
                             "detail": f"Actual copy inspected: \"{first}\" CTA: {ad.get('cta')}."})
    peers = [a for a in data.ads.values() if a["campaign_id"] == req["campaign_id"] and a["ad_source"] == "peer"]
    peer_asked = bool(re.search(r"peer|competitor|borrow|angle|benchmark", q_low)) or \
        any((a["brand"] or "").lower() in q_low for a in peers)
    if peers and peer_asked:
        peer = peers[0]
        creative.append({"ad_variant_id": fundable[0]["ad_id"] if fundable else None,
                         "element": "peer-inspired message angle",
                         "reference": (peer["ad_copy"] or "")[:180],
                         "proposed_change": f"Test an approved version of the {peer['brand']} angle in the client's own offer; do not copy bundled incentives the client cannot honour.",
                         "reason": "Peer creative is an idea source only: goal, audience and measurement window are not established as comparable, so peer performance is not used as a benchmark for allocation.",
                         "source_id": peer["ad_id"]})
        evidence.append({"source_id": peer["ad_id"],
                         "detail": f"Peer ad ({peer['brand']}) copy inspected: \"{(peer['ad_copy'] or '')[:140]}\"; used as idea only, not benchmark."})

    if fixed:
        orders, cost, rate, sec, installs, subset, legs = fixed
        allocations = [{"ad_variant_id": l["ad_id"], "scope": {"scope_id": l["scope_id"]},
                        "allocation_usd": int(l["amount_usd"])} for l in legs]
    unallocated = round(budget - sum(a["allocation_usd"] for a in allocations), 2)

    if fixed:
        orders, cost, rate, sec, installs, subset, legs = fixed
        rationale = (f"Book {' + '.join(o['name'] for o in subset)}: "
                     + "; ".join(f"{l['region']} {l['ad_id']} ${l['amount_usd']:.0f} for {l['orders']} projected qualifying orders, "
                                 f"{l['secondary']} projected secondary events from {l['installs']} installs" for l in legs)
                     + f". Combined {orders} projected orders for ${cost:.0f}, combined secondary {sec}/{installs} = {rate:.1f}% "
                       f"within the {_f(req['secondary_limit_pct']):.0f}% limit, inside scope and ad caps; ${unallocated:.0f} unallocated. "
                       "Fixed options cannot be prorated, and the bundle overlaps the standalone buys.")
    elif allocations:
        top = fundable[0]
        rationale = (f"Fund {', '.join(a['ad_variant_id']+' in '+a['scope']['scope_id']+' $'+str(a['allocation_usd']) for a in allocations)}: "
                     f"best supported {req['objective']} (cost/outcome ${top['cpo']:.2f} on {top['outcomes']} outcomes) with "
                     f"{req['secondary_metric']} {top['sec_value']:.1f}% within {op} {limit}%. "
                     f"${unallocated:.0f} left unallocated where caps or unsupported evidence limit further spend; "
                     f"settled secondary results or more outcomes would change the plan.")
    else:
        rationale = (f"No placement is fundable by {req['as_of']}: eligible scopes lack settled evidence meeting "
                     f"{req['secondary_metric']} {op} {limit}% with enough qualifying outcomes, so the full "
                     f"${budget:.0f} stays unallocated. Settled secondary reports or a completed comparison would change this.")
    # de-dupe evidence, cap length
    seen, ev = set(), []
    for e in evidence:
        if e["source_id"] not in seen:
            seen.add(e["source_id"]); ev.append(e)
    row = {"case_id": req["case_id"],
           "allocations_json": json.dumps(allocations, separators=(",", ":")),
           "unallocated_budget_usd": int(unallocated) if unallocated == int(unallocated) else unallocated,
           "decision_metrics_json": json.dumps(metrics, separators=(",", ":")),
           "creative_recommendations_json": json.dumps(creative, separators=(",", ":")),
           "comparisons_json": json.dumps(comparisons, separators=(",", ":")),
           "evidence_refs_json": json.dumps(ev[:30], separators=(",", ":")),
           "rationale": rationale}
    trace = {"case_id": req["case_id"], "candidates": len(cands), "fundable": len(fundable),
             "allocations": allocations, "unallocated": unallocated,
             "evidence_ids": [e["source_id"] for e in ev[:30]]}
    return row, trace


def load_requests(name="marketing_requests.csv"):
    with open(os.path.join(DS, name), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def run(requests, params, data=None):
    data = data or Data()
    rows, traces = [], []
    for req in requests:
        row, trace = plan_case(data, req, params)
        rows.append(row); traces.append(trace)
    return rows, traces
