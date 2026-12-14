# Tier 0 v3 · Phase B CPU reproduction

**LOCAL · Implementation.** See [PLAN](PLAN.md), [fixed schedule](SCHEDULE.md), [A.2 estimate](COST.md), [updated decision](COST-B.md), [integer specification](INTEGER.md), [benchmark protocol](../bench/README.md) and [the offline trainer](train.py). The module description in the frozen [decoder](model.py) reflects its A.2 origin. Phase B imports those same two architectures unchanged. D-L is omitted on the CPU path. No network, key material, signature, chain operation or proof is part of these commands.

## REPORTED · Reproduction procedure

Use a fresh unprivileged Linux x86-64 environment, with Python 3.12.14 and the pinned CPU wheels. Set up dependencies as in [PROBE.md](PROBE.md), then disconnect the network. The original source PDF and the 83 private page files are deliberately excluded. Reconstruct them by following [the corpus instructions](../bench/README.md) in a private directory. Use the same input hash and page boundaries. The trainer checks the full corpus and every page against [the audit](../corpus/audit.json).

Run from a fresh extracted project root. Retain the original results elsewhere for comparison. To repeat training use a separate working copy without prior results/runs, results/tests, results/selection*, results/test-access-*, results/evaluation.json, results/TABLES.md or per-seed B logs. Never resume or overwrite a failed seed or an existing test marker. Preserve the A.2 inputs, the B preflight logs and [budget.json](../evidence/b/budget.json) to replay the same E. A different host must establish its own affordability first. Replications on a different stack or with a different epoch decision must be reported separately.

```sh
# VENV and PAGES are absolute paths to the isolated environment and the private page folder.
export PATH="$VENV/bin:/usr/bin:/bin"
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2
export TORCH_DEVICE_BACKEND_AUTOLOAD=0 CUDA_VISIBLE_DEVICES='' PYTHONHASHSEED=0
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
python -B phase_b/budget.py
# One externally limited job at a time. Stop on any nonzero exit.
for cfg in D-S PKM-T; do
  for s in 1 2 3; do
    python -B phase_b/job.py train "$cfg-$s" --pages "$PAGES" || exit 1
  done
done
python -B phase_b/lock.py
for cfg in D-S PKM-T; do
  for s in 1 2 3; do
    python -B phase_b/job.py test "$cfg-$s" --pages "$PAGES" || exit 1
  done
done
python -B phase_b/aggregate.py
python -B model/int_ref.py --check results/evaluation.json
```

**LOCAL · Developer checks.** The following preflight commands use disposable networks and random training inputs. They time the fixed dev suite and never score the final tests. The checkpoint probe has no corpus input. Record stdout for each in a fresh directory. The supplied forecast uses preflight-DS.log, preflight-PKM.log and checkpoint.log under evidence/b. The budget script refuses to overwrite a different decision.

```sh
python -B model/preflight.py --config D-S --pages "$PAGES"
python -B model/preflight.py --config PKM-T --pages "$PAGES"
python -B phase_b/checkpoint_probe.py
```

**LOCAL · Selection.** The training process rejects test file opens and network calls. It samples uniformly among valid page-local starts with replacement. It cannot sample a page shorter than 257 bytes. The entire cleaned stream is in-sample, with held-out evaluation positions. A training epoch is a token budget, so this sampling policy does not guarantee literal coverage of every position. Calibration uses a separate draw. The best floating snapshot is diagnostic. QAT continues from the final floating step and optimizer state. An integer export, its manifest and its dev scores determine selection. The final evaluation requires a SHA-256 lock and an exclusive per-seed access marker. Report differences rather than replacing a seed.

**UNVERIFIED · Portability.** Only matched hardware and software are candidates for byte-identical reproduction. macOS CPU needs its own pinned environment and wall/memory supervisor. No MPS or CUDA fallback is permitted by this recipe. The native codelength kernel has a separate build and parity check. Native timing on other hosts is unknown.
