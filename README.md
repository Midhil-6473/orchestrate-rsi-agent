# Orchestrate Agent — Goal-Based Campaign Allocation with Recursive Self-Improvement

A deterministic, guardrailed AI agent that decides which ads to fund, where to run them, and how to split a fixed budget across 500 marketing cases — then improves its own decision policy through an evaluator-driven RSI loop. Pure Python standard library, SQLite evidence store, zero model calls, $0 run cost.

Built during **HackerRank Orchestrate December'26** (challenge: *"Are the Campaigns Working?"* — 500 scored marketing cases across 30 campaigns). Honest note: the submission window closed before this package was uploaded, so this repo is the hackathon build itself, shared as a portfolio project rather than a submitted entry.

## Architecture

```mermaid
flowchart TD
    A[500 marketing requests<br/>budget · objective · secondary limit · as_of] --> B[Goal-based agent<br/>code/agent.py]
    D[(SQLite evidence store<br/>delivery · outcomes · secondary reports<br/>ad limits · A/B tests · video segments)] -->|as_of-filtered tools only| B
    B --> C[Bandit-style allocation<br/>shrinkage-adjusted cost per outcome<br/>+ exploration bonus]
    C --> E[output.csv<br/>allocations · metrics · creative recs<br/>comparisons · evidence refs · rationale]
    E --> F[Evaluator<br/>code/evaluator.py]
    F -->|verdict per case| G{RSI loop<br/>code/main.py}
    G -->|diagnose failures<br/>tune policy params only| B
    G -->|keep-best / rollback| E
```

## How it works

**Goal-based agent** (`code/agent.py`) — For each case, the agent joins delivery, outcome and secondary-metric reports by delivery ID, aggregates the funnel per (ad, scope) placement, and plans allocations against the case goal: `cost_per_outcome`, `max_confirmed_outcomes`, or `net_value`. A question parser extracts constraints stated in the request itself — minimum outcomes, shared caps (latest version effective by `as_of`), proposed-test pricing, per-ad contribution values, fixed forecast options. Allocation ranking is bandit-style: shrinkage-adjusted cost per outcome (pulled toward the campaign median for thin samples) plus a tunable exploration bonus.

**Evaluator** (`code/evaluator.py`) — Deterministic checks over all 500 output rows: coverage, JSON schema, budget reconciliation, scope eligibility/caps, ad spend/fulfillment limits, secondary-limit confirmation for every funded placement, and evidence/rationale presence. One verdict per case in `code/evaluation/evaluation.md`.

**RSI loop — Recursive Self-Improvement** (`code/main.py`) — Generate → evaluate against the 37 worked sample plans (funded-placement F1 + unallocated-budget error + evaluator score) → diagnose → tune *policy parameters only* (guardrail margin, minimum outcomes, concentration cap, max placements, shrinkage prior, exploration weight; **432 combinations** searched) → regenerate. Keep-best with rollback, fully logged in `code/evaluation/rsi_log.md`, plus a time-split backtest diagnostic that is never tuned on.

## Guardrails (five layers)

1. **Hard constraints, outside the RSI loop** — Allocation ≤ budget; scope eligibility/caps and ad limits enforced; the secondary metric must be *confirmed* met (pending or unavailable evidence is never funded); the `as_of` cutoff is enforced inside every data-access helper, so future data cannot leak into a decision by construction.
2. **Evidence traceability** — Every metric and claim carries source report IDs; creative citations only from inspected video-segment records, actual ad copy, or actual peer copy (peers are idea-only, never benchmarks unless goal/audience/window are comparable). Unsupported spend stays unallocated, with an explanation of what evidence would change the plan.
3. **Statistical** — Minimum-outcome thresholds, shrinkage priors for small samples, concentration caps so one lucky ad cannot eat the budget.
4. **RSI self-modification limits** — The loop can tune policy parameters and rules, never the hard constraints in layer 1. Bounded iterations, keep-best/rollback, every change logged — self-improvement that stays auditable.
5. **Output validation** — Schema and packaging checks on all 500 rows before anything is written.

## Results

| Metric | Result |
|---|---|
| Worked-sample funded-placement F1 | **0.924 → 1.000** (all 37 placements and amounts reproduced exactly) |
| Unallocated-budget error (samples) | **$9.7 → $0.0** per case |
| Evaluator verdicts | **500 / 500 PASS** |
| Cases funded | 489 of 500 (11 fully unallocated — unsupported spend left unspent) |
| Budget allocated | **$63,345 of $70,136** |
| Cases with A/B comparisons | 185 |
| Cases with creative recommendations | 286 |
| RSI search | 432 parameter combinations, keep-best/rollback |
| Reproducibility | Deterministic; clean-extract rerun byte-identical; no randomness, no API keys, $0 cost |

A key fix along the way: cumulative scope caps had been double-counted across ads funded in the same scope — correcting that single bug took sample F1 from 0.924 to 1.000.

## How to run

The HackerRank dataset is **not included** in this repo. It came from the official starter repository: https://github.com/interviewstreet/hackerrank-orchestrate-december26 — place its `dataset/` folder at this project's root, then one command reproduces everything:

```bash
python3 code/main.py
```

This runs the RSI tuning loop against the 37 worked samples, executes the 500 cases, and writes `output.csv` at the project root plus the evaluation reports under `code/evaluation/`. Python 3 standard library only — nothing to install.

## Web interface (React + Node.js)

A balanced light/dark dashboard (Stitch v3 base design, with added visual richness — gradient-mesh hero, F1 improvement curve, allocation donut, RSI pipeline nodes, layered guardrail shield) sits alongside the Python agent. Headline metrics shown are the real recorded results; case rows are clearly labelled demo/sample data in the real schema, since the dataset is not included. The **Run Agent** button returns an honestly-labelled demo summary for the same reason.

```bash
npm install
npm run build
npm start          # → http://127.0.0.1:5000
```

For frontend development with hot reload: `npm start` in one terminal (API on :5000), `npm run dev` in another (Vite on :5173, proxying `/api`).

Views: Dashboard · Cases (search/filter + detail panel) · RSI Loop · Guardrails · Evaluator. Theme toggle (sun/moon, top bar) persists in `localStorage`; both modes are balanced — soft warm stone light, soft charcoal dark, sage/teal accent.

Screenshots: `screenshots/dashboard-light.png`, `screenshots/dashboard-dark.png`, `screenshots/rsi-loop-light.png`, `screenshots/guardrails-light.png`.

## Project structure

```
orchestrate-agent-github/
├── README.md
├── NOTES.md                  # suggested repo metadata + resume bullet
├── .gitignore
├── package.json              # React 18 + Vite frontend, Express backend
├── index.html
├── src/                      # App.jsx (all views), index.css (balanced themes)
├── server/                   # Express API: metrics, demo cases, guardrails, demo run
├── screenshots/              # light/dark dashboard + RSI/guardrails captures
└── code/
    ├── agent.py              # goal-based agent, guardrails, bandit allocation
    ├── evaluator.py          # deterministic evaluator, one verdict per case
    ├── main.py               # RSI loop + full run + packaging
    └── evaluation/
        ├── evaluation.md     # 500 per-case verdicts
        ├── rsi_log.md        # RSI tuning log + backtest diagnostic
        └── usage_report.md   # run cost accounting ($0, no model calls)
```

## What was learned / reuse for other events

- **Agent + evaluator is the reusable core.** Any future agent hackathon can swap the domain tools and keep the generate → evaluate → diagnose → tune loop.
- **Guardrails belong outside the self-improvement loop.** An RSI system that can "improve" by breaking the client's limits scores worse, not better — and being able to explain that boundary is a strong interview story.
- **Deterministic beats LLM-per-case at scale.** 500 one-shot cases with hard constraints reward a rules-first engine: consistent, auditable, reproducible byte-for-byte.
- **Prototype first, then improve with evidence.** The evaluator's failure breakdown, not intuition, chose which improvements mattered.
- Next time: submit early. The package was verified ready hours before the deadline; the upload simply happened after the window closed.
