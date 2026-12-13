# RSI tuning log (37 worked samples)

- iteration 1: NEW BEST params={'margin': 0.0, 'min_outcomes': 1, 'concentration': 0.8, 'max_placements': 3, 'prior_outcomes': 0.0, 'explore_weight': 0.0} sample_f1=0.992 unallocated_mae=0.3 evaluator=1.000 combined=1.090
- iteration 25: NEW BEST params={'margin': 0.0, 'min_outcomes': 1, 'concentration': 1.0, 'max_placements': 3, 'prior_outcomes': 0.0, 'explore_weight': 0.0} sample_f1=1.000 unallocated_mae=0.0 evaluator=1.000 combined=1.100
- searched 432 parameter combinations; kept best params={'margin': 0.0, 'min_outcomes': 1, 'concentration': 1.0, 'max_placements': 3, 'prior_outcomes': 0.0, 'explore_weight': 0.0} sample_f1=1.000 unallocated_mae=0.0 combined=1.100 (keep-best/rollback; hard constraints not tunable)
- sample placement error analysis: no misses; all 37 worked placements and amounts reproduced exactly
- time-split backtest on samples (diagnostic, not tuned on): {'placements_checked': 59, 'secondary_meets_full_data': 59, 'mean_cpo_full_data': 4.1}
- time-split backtest on 500 scored cases (diagnostic, not tuned on): {'placements_checked': 569, 'secondary_meets_full_data': 569, 'mean_cpo_full_data': 6.25}
