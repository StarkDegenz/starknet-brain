# Tier 0 v3 · Phase B schedule

**REPORTED · Owner rules, 14 December 2026.** This is a specification for a possible future Phase B. Stop at Phase A.2. Phase B requires the owner’s explicit go after reading [COST.md](COST.md). Any GPU use or spend requires separate authorization. [PLAN.md](PLAN.md) covers the run and reporting policy.

## LOCAL · Reference arithmetic

[The calculator](schedule_calc.py) uses the Python standard library. It does not import a model or read a dataset. The [example log](../evidence/a2/schedule.log) gives every dev evaluation step and the learning rates at key boundaries. [Resource log](../evidence/a2/schedule.resources.json).

| Scenario | Epoch budget E | T | Maximum floating evaluations | F_max | F | Q | QAT updates inclusive | Unused steps |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| CPU fallback cap | 300 | 4,445 | 20 | 3,200 | 3,200 | 1,067 | 3,201–4,267 | 178 |
| GPU reference, arithmetic only | 1,000 | 14,817 | 72 | 11,000 | 11,000 | 3,667 | 11,001–14,667 | 150 |
| CPU example, hypothetical plateau | 300 | 4,445 | 20 | 3,200 | 800 | 267 | 801–1,067 | 3,378 |
| Smallest viable multiple of ten epochs | 40 | 593 | 1 | 350 | 350 | 117 | 351–467 | 126 |

Run from the extracted project root.

```sh
python3.12 -B model/schedule_calc.py --self-test
python3.12 -B model/schedule_calc.py --epochs 300
python3.12 -B model/schedule_calc.py --epochs 1000
python3.12 -B model/schedule_calc.py --T 4445 --stop 800
python3.12 -B model/schedule_calc.py --epochs 40
```

`--epochs E` and `--T T` are alternatives. `--stop F` supplies the hypothetical last floating update. Omitting it uses F_max. The output lists all dev indices through F. The example ending at 800 evaluates at 350, 500, 650 and 800. Each table row above is arithmetic only.

## REPORTED · Budget and timing

Use the A.2 brief §1.4 and §1.6 before each approved configuration. Number optimizer updates from 1. One epoch is a budget of 242,751 tokens. Each full update consumes 64 × 256 = 16,384 tokens. The final batch is full. Evaluate after the optimizer update at the indicated step. Evaluations consume time but do not change the update counter.

```text
T(E) = ceil(E × 242751 / 16384)
K(T) = max(0, floor((floor(3T / 4) − 200) / 150))
s_k  = 200 + 150k,  k = 1 … K(T)
F_max = s_K,  provided K ≥ 1
projected_seconds = T × step_seconds + K × dev_seconds + integer_rank_seconds
```

Use the **full T** and every possible floating dev evaluation for the cost projection. The final integer dev evaluation for seed ranking runs on CPU. An early plateau may shorten the actual run. If the projection exceeds 6,300 seconds, take the largest lower multiple of ten epochs that satisfies this bound, with at least one evaluation. Declare the new E, T, timing inputs and budget deviation in COST.md before a run. Recompute the LR horizon using that T. The calculator requires a positive time for each input and refuses a budget with no valid horizon.

```sh
python3.12 -B model/schedule_calc.py --epochs 300 --fit "$STEP_SECONDS" "$DEV_SECONDS" "$INTEGER_RANK_SECONDS"
```

**LOCAL · Lower boundary.** K is zero for T below 467. E = 30 gives T = 445. E = 40 gives T = 593 and one floating evaluation. If even 40 epochs do not fit, report that no viable multiple exists and stop. No schedule depends on the test scores.

## REPORTED · Floating updates and plateau

For each configuration and seed, use only dev scores for all tuning and early stopping. Evaluate through [eval_harness.py](../bench/eval_harness.py) with the 200 fixed positions, all four variants and greedy 160-byte continuations. These are held-out positions, in-sample text. No filtering, resampling or deduplication.

At each floating evaluation rank by the strict lexicographic maximum of `(ge100@16, ge100@30, meanMatched@30)`. A success means at least 100 exact new bytes. Compare the integer sum of matched lengths over the 200 clean 30-byte cases for the mean term to avoid rounding ties. Record flip and delete at every evaluation without using either to select or to reset patience. Print the ceiling beside every count and include both corpus ambiguity and prompt conflict.

The first evaluation establishes the best rank. A strict improvement resets the consecutive miss count to zero. A tie or regression increments it. End floating updates at the third consecutive miss, or at F_max if it comes first. The first possible patience stop is step 800. With fewer than four evaluations, the schedule ends at F_max. Record the actual final floating step F. Retain the best floating checkpoint for diagnostics only.

## REPORTED · QAT and learning rate

Start quantization-aware training (QAT) from the **last** floating weights and optimizer state at F. Do not rewind to the diagnostic checkpoint, restart the optimizer, repeat update F or add a new warmup. Perform exactly Q = ceil(F / 3) additional updates, F + 1 through F + Q. This gives F + Q = ceil(4F / 3) ≤ T. Leave any spare budget unused. The integer export for ranking comes from the final QAT checkpoint.

For each optimizer group use the original brief’s peak P of 0.003 for ordinary parameters or 0.01 for memory values. Set L = 0.0003. The value at update 0 is a boundary only. The floating cosine uses the original planned T even when F occurs early.

```text
C(a, u) = L + (a − L) × (1 + cos(πu)) / 2
lr(s)   = P × s / 200                         for 0 ≤ s ≤ 200
lr(s)   = C(P, (s − 200) / (T − 200))         for 200 < s ≤ F
lr(F+q) = C(lr(F), q / Q)                      for 1 ≤ q ≤ Q
```

The second cosine joins the first at q = 0 and reaches L at q = Q.

## REPORTED · Determinism and selection

1. Use seeds 1, 2 and 3. For each seed initialize Python, NumPy, PyTorch and an explicit offset-sampler generator separately from that same seed. Pin the runtime, dependency hashes, hardware, precision, thread counts, sampler and tie rules. Enable `torch.use_deterministic_algorithms(True)`. A future authorized CUDA machine must set `CUBLAS_WORKSPACE_CONFIG=:4096:8` before CUDA initialization, pin the exact device, driver, CUDA and PyTorch versions, and disable automatic nondeterministic fallbacks. Treat unsupported deterministic operations as blockers. The owner’s M3 CPU path must keep MPS disabled. The same seed alone gives no cross-platform byte identity guarantee.
2. At every evaluation record the exact checkpoint SHA-256, configuration and source hashes, seed, update, stage and scores. Preserve the final floating and final QAT states and hash the integer export. Every disclosed rerun compares the hashes at matching evaluation steps and identifies missing or differing records. Only the same hardware and software stack is a candidate for byte-identical reproduction.
3. For each completed configuration rank its three **integer** exports on the full dev set by the same strict rank, then fewer MACs per token under the same accounting convention, then lower seed ID. Select the middle seed as one whole checkpoint. Report all three seeds, including any failures. Compare configurations by their median seed’s integer dev rank. If ranks are identical, use the same MAC and seed tie rules and disclose the tie. An exact tie remaining after those rules must be disclosed before test access.
4. Lock and hash the headline configuration choice and all selected checkpoints before any test access. Use only the shared harness for final tests. Evaluate the final paths once per checkpoint per seed. Report the PKM-T targets of 40/50 at 30 bytes, 30/50 at 16 bytes and 30/50 on flip regardless of which configuration wins. Apply the [claims amendment](../bench/phaseB-claims-amendment.json) separately per configuration.
5. Publish the entire dev flip and delete curves. For each, disclose when the selected checkpoint’s count falls below that seed’s best recorded count, with both counts, stages and step numbers. No checkpoint substitution after test access.

## REPORTED · Interruption and safety

Enforce a hard kill at two hours and a hard memory cap at the lower of 30 GiB or the host’s available limit. A run interrupted by either cap is incomplete and is never resumed or split across jobs. Record the cause, step, wall time and peak RSS. Withhold median-seed claims for incomplete triples and positive claims without exact QAT/integer greedy parity. On any external machine use a fresh isolated environment without credentials or accounts, with no network except approved, pinned package installations with hash checks. Stop at the phase boundary and wait for owner approval.
