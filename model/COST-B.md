# Phase B · CPU decision before the first paper update

**LOCAL · 14 December 2026.** This addendum updates [COST.md](COST.md) while preserving its frozen A.2 digest. The A.2 forecast used a 900 second placeholder for integer scoring. The new inputs are the [original float probe](../evidence/a2/probe.json), the full dev harness on disposable random networks for [D-S](../evidence/b/preflight-DS.log) and [PKM-T](../evidence/b/preflight-PKM.log), and a [checkpoint probe](../evidence/b/checkpoint.log). See [the complete decision table](../evidence/b/budget.json) and [calculation](../phase_b/budget.py). No test input contributes to this decision.

**UNVERIFIED · Forecast policy.** Linux CPU only, four intra-op threads, three separate seeds per model, no D-L. A.2 and B were timed in different instrumentation conditions. To accommodate host variability, A and D are the larger observed float update means and larger dev times across A.2 and B. B uses six timed float updates and four timed QAT updates after two warmups each. R is the slowest timed QAT update, floored at A. I and G are the integer and QAT full dev seconds. C is the largest of four checkpoint encode/write/readback timings and X covers calibration and integer export/load. Reserve a further 30 seconds for startup, logging and bookkeeping. Times below are seconds.

| LOCAL inputs | A | R | D | I | G | C | X |
|---|---:|---:|---:|---:|---:|---:|---:|
| D-S | 4.294100 | 7.541898 | 18.655907 | 96.522795 | 30.381959 | 0.087982 | 0.864327 |
| PKM-T | 2.084125 | 3.960064 | 11.671136 | 41.424516 | 15.232948 | 0.152151 | 0.695593 |

**UNVERIFIED · Projections.** Use [SCHEDULE.md](SCHEDULE.md) for T, K, maximum floating steps and maximum QAT steps. Reserve full T even when fewer updates can run. Take the largest multiple of ten epochs in 40 through 300 fitting 6,300 seconds, computed before training. Each seed has its own hard kill at 7,190 seconds and a 12 GiB virtual-memory cap. No resume after interruption. Final post-lock tests and codelength calculations are independent jobs outside the training projection.

`seconds = T × A + Qmax × (R − A) + K × D + I + G + (K + 2) × C + X + 30`

| UNVERIFIED forecast | A.2 E | E | T | K | Fmax | Qmax | Seconds/seed | Next E seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D-S | 80 | 80 | 1186 | 4 | 800 | 267 | 6192.89 | 7009.55 |
| PKM-T | 170 | 160 | 2371 | 10 | 1700 | 567 | 6211.01 | 6625.08 |

**UNVERIFIED · Total.** Six sequential seed projections sum to 10.34 hours before the plateau rule. Actual elapsed time depends on CPU contention. Unequal update budgets confound architecture comparisons. No GPU or paid compute is used.
