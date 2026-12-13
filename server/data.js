// Truthful headline metrics from README.md. Case rows below are DEMO/sample
// data in the real output schema — the HackerRank dataset/output.csv is not
// included in this repo.
export const metrics = {
  cases: 500, campaigns: 30, funded: 489, held: 11,
  allocated: 63345, budget: 70136, unallocated: 6791,
  evaluatorPass: 500, f1Before: 0.924, f1After: 1.0,
  errorBefore: 9.7, errorAfter: 0.0, comparisons: 185, creative: 286,
  rsiCombinations: 432, stack: 'Python + SQLite', cost: '$0 run cost',
};
const mk = (id, camp, status, budget, alloc, objective, guard, q) => ({
  case_id: `demo_case_${id}`, campaign_id: `demo_campaign_${camp}`, status,
  budget_usd: budget, allocated_usd: alloc, unallocated_budget_usd: budget - alloc,
  as_of: '2026-12-12T18:00:00Z', objective, success_event: 'confirmed_outcome',
  secondary_guardrail: guard, question: q,
  allocations: status === 'Funded' ? [
    { ad_id: `demo_ad_${id}01`, scope_id: `demo_scope_${camp}a`, amount_usd: Math.round(alloc * 0.58) },
    { ad_id: `demo_ad_${id}02`, scope_id: `demo_scope_${camp}b`, amount_usd: alloc - Math.round(alloc * 0.58) },
  ] : [],
  evidence_refs: status === 'Funded' ? [`demo_evidence_${id}_delivery`, `demo_evidence_${id}_outcome`] : [],
  rationale: status === 'Funded'
    ? 'Demo rationale: funded placements confirm the secondary limit with evidence available by as_of; unsupported remainder stays unallocated.'
    : 'Demo rationale: held — secondary limit not confirmed by evidence available by as_of, so the full budget stays unallocated.',
  demo: true,
});
export const demoCases = [
  mk('001', '01', 'Funded', 320, 286, 'max_confirmed_outcomes', 'secondary_metric <= limit (confirmed)'),
  mk('002', '04', 'Funded', 210, 198, 'cost_per_outcome', 'secondary_metric <= limit (confirmed)'),
  mk('003', '07', 'Held', 180, 0, 'net_value', 'secondary_metric pending — not funded'),
  mk('004', '09', 'Funded', 450, 401, 'max_confirmed_outcomes', 'secondary_metric <= limit (confirmed)'),
  mk('005', '12', 'Funded', 260, 260, 'cost_per_outcome', 'secondary_metric <= limit (confirmed)'),
  mk('006', '15', 'Funded', 390, 342, 'net_value', 'secondary_metric <= limit (confirmed)'),
  mk('007', '18', 'Held', 150, 0, 'cost_per_outcome', 'secondary_metric unavailable — not funded'),
  mk('008', '21', 'Funded', 520, 468, 'max_confirmed_outcomes', 'secondary_metric <= limit (confirmed)'),
  mk('009', '24', 'Funded', 275, 231, 'net_value', 'secondary_metric <= limit (confirmed)'),
  mk('010', '27', 'Funded', 340, 315, 'cost_per_outcome', 'secondary_metric <= limit (confirmed)'),
  mk('011', '29', 'Funded', 195, 170, 'max_confirmed_outcomes', 'secondary_metric <= limit (confirmed)'),
  mk('012', '30', 'Held', 230, 0, 'net_value', 'secondary_metric pending — not funded'),
].map(c => ({ ...c, question: c.question || 'Demo question: which placements should be funded under this budget, objective and secondary guardrail?' }));
export const guardrails = [
  { name: 'Hard Constraints', desc: 'Allocation ≤ budget; scope eligibility/caps and ad limits enforced; secondary metric must be confirmed met; as_of cutoff enforced inside every data-access helper. Outside the RSI loop.' },
  { name: 'Evidence Traceability', desc: 'Every metric carries source report IDs. Unsupported spend stays unallocated, with an explanation of what evidence would change the plan.' },
  { name: 'Statistical Guardrails', desc: 'Minimum-outcome thresholds, shrinkage priors for small samples, concentration caps so one lucky ad cannot eat the budget.' },
  { name: 'RSI Self-Modification Limits', desc: 'The loop tunes policy parameters only — never hard constraints. Bounded iterations, keep-best/rollback, every change logged.' },
  { name: 'Output Validation', desc: 'Schema and packaging checks on all 500 rows before anything is written. Evaluator verdict per case.' },
];
