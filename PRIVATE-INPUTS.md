# Data boundary

The public checkout includes the byte extraction code, page checksums, a development manifest, aggregate historical reports and the frozen hashes of private benchmark inputs. No PDF, full page text, trained weights or final paper test case files are distributed here. The ten synthetic English screening prompts are part of the frozen protocol source. They are separate from paper recitation cases.

## Private archive

The original Phase A.2 artifact has SHA-256 `2dd564879fbf740bc2ba949f11115b4e9796075477bff316f0e4a5e9694e0b71`. Its complete historical checks apply to a separate, unchanged extraction of that archive. The current model directory has additional Phase B sources. The public verification command therefore checks pinned files individually.

The following paths are deliberately absent. They are required by the corresponding historical replay or final evaluation scripts. A source-only checkout should not pass a complete private replay. Do not invent replacements or change the frozen hashes.

- `bench/freeze.json`
- `bench/results.json`
- `bench/matched_lengths.json`
- `bench/prompt_conflicts.json`
- `results/openings.json`
- `reference/v2/model/weights.bin`
- `reference/v2/model/metadata.json`
- `reference/v2/results/stress.json`
- `reference/v2/results/evaluation.json`

## Extract the paper locally

Use a lawfully obtained copy of the [reference PDF](https://starkware.co/wp-content/uploads/2022/05/STARK-paper.pdf). The extraction program verifies SHA-256 before processing. The recorded Poppler version is in [the audit](corpus/audit.json). Keep the source and page files outside the checkout. The following commands only extract and compare the audit.

```sh
set -eu
umask 077
scratch="$(mktemp -d)"
python3.12 -B corpus/prepare.py --pdf "$PAPER_PDF" --out "$scratch/pages" --audit "$scratch/audit.json"
cmp corpus/audit.json "$scratch/audit.json"
```

[The training instructions](model/README.md) describe the offline experiment in a separate private copy. Honor the resource limits and the pre-test selection lock. The development cases are held-out positions within training text. For the Phase B study, keep test inputs out of the training environment until all six checkpoints have been ranked and locked. Record all interruptions. The interrupted run here is a historical record, not a resumption point.

Before running a public contribution, check the staging area for local artifacts. Raw outputs and trained models may reproduce text even when the PDF is absent.
