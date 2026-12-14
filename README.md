# Starknet Brain · Tier 0 v3

Can a tiny byte model recite passages from the [2018 STARK paper](https://starkware.co/wp-content/uploads/2022/05/STARK-paper.pdf) with an integer decoder that could later be proved in Cairo?

**Research status — local CPU work, Phase B incomplete.** The benchmark is frozen. The first training run stopped at [660 updates](evidence/b/interrupted/summary.json). The six checkpoints have yet to be ranked and locked. There is no final model score, inference proof or onchain deployment in this release.

## What is being measured

The [corpus audit](corpus/audit.json) records 83 pages and 242,751 normalized bytes. All pages are training material. The benchmark measures recitation at held-out positions in that same text. Its main metric counts continuations that match the next 100 bytes exactly within a 160-byte generation. Results cannot establish factual accuracy or generalization. See the [benchmark and baselines](bench/README.md) and [claim rules](bench/phaseB-claims-amendment.json).

| Candidate | Decoder | Parameters | CPU plan per seed |
|---|---|---:|---:|
| D-S | 4 dense transformer layers | 836,736 | 80 epochs |
| PKM-T | 2 transformer layers with product-key memory | 4,563,584 | 160 epochs |

Both use a 256-byte context and three planned seeds. Parameter counts come from the [local synthetic probe](evidence/a2/probe.json) and [architecture](model/model.py). The [CPU budget](model/COST-B.md) is a forecast. The different update budgets limit direct comparisons.

## Check the public snapshot

From the repository root with Python 3.12 and Bash, run the following command. It uses only the standard library and local files. It checks the public hashes, the frozen source digests, the Python and shell syntax, synthetic scoring cases and the schedule. It does not install packages, access the paper, train a model or read the private test suite.

```sh
python3.12 -B tools/verify_public.py
```

[SHA256SUMS](SHA256SUMS) covers public files other than itself. Compare the commit ID through a trusted channel for provenance. Checksums alone cannot authenticate a publisher.

## Reproduction and limits

- [Data boundary and local PDF extraction](PRIVATE-INPUTS.md) lists the inputs omitted from Git. The original paper, extracted pages, final paper test manifests, checkpoints and weights stay outside this repository. Historical reports describe their original archives.
- [Phase A.1](REPORT-A1.md) and [Phase A.2](REPORT-A2.md) document benchmark design, baseline scores and preflight checks. The references to private diagnostics in the frozen [experiment plan](model/PLAN.md) apply to the original archive.
- [CPU procedure](model/README.md), [training schedule](model/SCHEDULE.md) and [integer decoder specification](model/INTEGER.md) describe the study. Use a separate private copy for training. Keep the final test cases closed until the six exports have been ranked and locked.
- [Interrupted run](evidence/b/interrupted/) contains numeric logs and metadata only. The saved weights cannot restore the complete optimizer state. Preserve the interrupted run separately.
- [Mac probe](tools/Starknet-Brain-Mac-Probe.sh) and [Linux probe](tools/Starknet-Brain-Linux-CPU.sh) are standalone synthetic timing tools. Review the dependency downloads before running them. The [offline cost calculator](docs/estimateur.html) uses user-supplied estimates.
- **GPU support is pending.** The [trainer](model/train.py#L147) requires a CPU build of PyTorch. Prepare and validate a separate CUDA implementation, deterministic comparisons, integer parity and restart handling before renting compute. No cloud speedup or cost has been measured.

[Guide en français pour comparer les offres Vast.ai](docs/vast-ai.fr.md)
