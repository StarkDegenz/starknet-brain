# D-S · median seed 3

A byte-level memorization experiment on all 83 pages of the [2018 STARK paper](https://starkware.co/wp-content/uploads/2022/05/STARK-paper.pdf). The 242,751 normalized ASCII bytes were the only training corpus. The scores below measure recitation at development positions in training text. The final test set remained closed.

## Training and selection

All six runs finished on the same RTX 4090 machine in two consecutive groups. D-S and PKM-T each used seeds 1, 2 and 3. Only D-S was eligible for this release. The independent CPU fallback was paused and excluded. Training used batches of 64 × 256 bytes, AdamW, a 1,000-epoch ceiling and [early stopping](../../model/SCHEDULE.md). Seed 3 ran 3,200 floating-point updates and 1,067 quantization-aware updates.

| D-S seed in rank order | ≥100 exact after 16 bytes | ≥100 exact after 30 bytes | Sum of matched bytes after 30 |
|---|---:|---:|---:|
| 1 | 53/200 | 93/200 | 16,453 |
| **3** | **30/200** | **77/200** | **13,927** |
| 2 | 18/200 | 52/200 | 10,471 |

The three integer scores sort descending from left to right. The middle checkpoint was locked before the final [export](../../model/export.py). The manifest, int8 weights, scales and tables total 848,518 bytes. The local re-export matched all four locked file digests.

- D-S selection lock SHA-256 `c237e7176188f0e355d22af4d3d028c450ba78d24e52e737553fee306ed5a2c5`
- Both families’ lock SHA-256 `25ee0f2aac93d2bcd77f4a658c61e9b6df5a8c1c2beae51c6e60acfad2621496`

## Reproduction

[REFERENCE.json](REFERENCE.json) includes file lengths and SHA-256 digests, parity counts and five fixed 30-byte prompts with their greedy 160-byte continuations. Page numbers start at 1 and byte offsets at 0. Output excludes the prompt. No target continuations are bundled. The QAT simulator and [integer decoder](../../model/int_ref.py) agreed on 128,000 development bytes, 800 reference bytes and 120,960 reference logits at scale 2^−10.

Run from the repository root with Python 3.12 and NumPy 2.2.6.

```python
import hashlib, json
from pathlib import Path
from model.int_ref import Reference

d = Path("exports/ds-final")
r = json.loads((d / "REFERENCE.json").read_bytes())
for name, spec in r["files"].items():
    raw = (d / name).read_bytes()
    assert len(raw) == spec["bytes"]
    assert hashlib.sha256(raw).hexdigest() == spec["sha256"]
net = Reference(d)
for case in r["cases"]:
    got = net.generate(case["prompt"].encode("ascii"), steps=160)
    assert got == case["output"].encode("ascii")
```
