# Starknet Brain Tier 0 v3 · Phase A.1

**LOCAL · PASS · 14 December 2026.** The protocol, dev positions and comparison thresholds are frozen. Phase A is reproducible from both the PDF and the independently prepared pages. No Phase B training has begun. All paths refer to the enclosed project root. All benchmark values and file checks in this report are LOCAL unless otherwise labelled.

**LOCAL · What changes.** Selection now has 200 dedicated positions disjoint from every frozen test window. The original targets are still 40/50, 30/50 and 30/50 at 30 bytes, 16 bytes and flip respectively. Clearing those targets alone cannot support a claim of superiority. The comparative rules check all six specified suites with a single dev-selected median integer seed.

## LOCAL · Acceptance

| Check | Result | Evidence |
|---|---|---|
| Phase A integrity | PASS | Both fresh cmp runs, pinned SHA-256, check_results.py and 7z checks |
| Freeze coverage | PASS | 807 primary records including 10 English, 183 diagnostic records, 48 paired controls. 1,038 prompt fingerprints checked |
| Dev position isolation and scores | PASS | 200 positions on 73 pages, 0 overlaps with test and 0 between dev windows. 800 variants × 6 baselines |
| Ambiguity | PASS | Every reference case checked by occurrence scanning and a second sorted-prefix search. All retained |
| Gates | PASS | Unchanged PKM-T targets plus k30 and retrieval counts for each primary suite |
| Accounting | PASS | Conditional codelength, two-part cost, archive sizes and inference assets in bench/README.md |
| Plan | PASS | Guardrails and CPU fallback in model/PLAN.md. GPU assumptions are UNVERIFIED |
| Boundaries | PASS | CPU only, GPU cost USD 0. No training, proof, key activity, signing, chain calls, transactions or payments |

## LOCAL · Frozen test and dev protocol

The primary result is the number of openings producing at least 100 exact new bytes under greedy generation. Matching stops at the first discrepancy. A full 160 is right-censored. All case IDs, coordinates, prompt and reference digests, and ambiguity witnesses are in `bench/freeze.json` and `bench/dev_results.json`. The English screen has no target and carries null coordinates and a null target digest. It measures printable, nondegenerate output only. Each English prompt is hashed directly from its archived ASCII text.

The 64-byte primary result uses the 48 available fixed targets with the corresponding 30-byte control. The historical shifted variant remains diagnostic. The true flip starts at zero-based index 3 and moves right to the first letter. The literal rule and the 33 editable-only prompts remain separate. The other edits remove index 15 or repeat the first space. Short prompts keep the same target.

**LOCAL · Selection.** The exact seed is `STARK-2018-046/Tier0v3/dev-200/v1`. Of 2,483 v2 sentence starts with 190 bytes available, 1,053 overlapped test spans and 14 more lacked an editable letter from index 3 onward. All 1,416 eligible starts were ranked by SHA-256 of the ASCII seed followed by the page as unsigned big-endian 16 bits and the offset as unsigned big-endian 32 bits. Ties use page, then offset. Greedy selection skipped 58 further starts intersecting earlier dev choices before reaching 200. This is a declared sampling choice. A second implementation checked the seed order, eligibility and overlaps using byte masks. Test exclusions include the complete shifted and fixed 64-byte input and reference spans. A dev window is [offset, offset + 190). A visible 16-byte prompt starts at offset + 14.

## LOCAL · Dev results

**Held-out positions, in-sample text.** Successes out of 200 per column. All six predictors are frozen baselines. No training was required. The same paper can contain repeated strings at different offsets. Position isolation gives no evidence of transfer to unseen text.

| Predictor | 16 | 30 | Flip | Delete |
| --- | ---: | ---: | ---: | ---: |
| k8 | 0 | 0 | 0 | 0 |
| k12 | 8 | 8 | 8 | 8 |
| k20 | 77 | 77 | 77 | 77 |
| k30 | 127 | 136 | 136 | 122 |
| Longest-match retrieval | 168 | 191 | 188 | 160 |
| v2 memory | 0 | 155 | 4 | 0 |

The sorted-suffix oracle independently regenerated the 4,000 empirical outputs. The frozen v2 decoder replayed the other 800. Every hash, prefix length and loop flag agreed. These comparisons were local, with the original v2 decoder reused. The earlier external audit is REPORTED and predates these dev cases.

## LOCAL · Ambiguous targets by suite

A flag requires a second, page-local corpus location matching the actual prompt and the first j reference bytes, followed by a different byte at j, for 0 ≤ j < 100. The table gives flagged / total. A missing edited prompt cannot produce a conflicting occurrence, so zero flags after editing does not imply an easy continuation. English has no reference. No flagged cases were excluded.

| Suite | Role | Test | Dev |
| --- | ---: | ---: | ---: |
| 1 | Primary | 50/50 | — |
| 4 | Primary | 44/50 | — |
| 8 | Primary | 33/50 | — |
| 16 | Primary | 15/50 | 54/200 |
| 24 | Primary | 8/50 | — |
| 29 | Primary | 5/50 | — |
| 30 | Primary | 4/50 | 16/200 |
| 30 paired | Paired control | 3/48 | — |
| 64 fixed | Primary | 0/48 | — |
| 64 shifted | Diagnostic | 2/50 | — |
| flip | Primary | 0/50 | 0/200 |
| Editable-only flip | Diagnostic | 0/33 | — |
| Literal index 3 | Diagnostic | 1/50 | — |
| Third byte then right | Diagnostic | 0/50 | — |
| delete | Primary | 0/50 | 0/200 |
| double | Primary | 0/50 | — |
| stress | Primary | 23/249 | — |
| english | Primary | N/A (10 screens) | — |

### LOCAL · All ambiguous clean 30-byte test starts

| Page | Offset | First conflicting j | Other page | Other offset | Retrieval match | v2 match |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 41 | 1611 | 50 | 42 | 1669 | 160 | 50 |
| 45 | 57 | 26 | 2 | 2502 | 26 | 26 |
| 53 | 172 | 4 | 58 | 1386 | 160 | 4 |
| 78 | 0 | 76 | 76 | 2178 | 76 | 76 |

The two previously reported shared misses coincide with the first differing successor at page 45 offset 57 and page 78 offset 0. A competing continuation does not force any particular predictor to fail on that opening.

## LOCAL · Distribution checks

The table shows the clean 30-byte test. All 194 test and dev predictor/suite combinations are in `bench/distributions.md`. The exact histogram indices in `bench/matched_lengths.json` run from 0 to 160, with separate threshold and ambiguity counts. These files include all four alternative-order diagnostics from Phase A.

| Predictor | ≥50 | ≥100 | =160 | Mean | Median | Loops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| k8 | 1 | 0 | 0 | 11.72 | 9.0 | 29 |
| k12 | 6 | 1 | 0 | 23.62 | 12.0 | 8 |
| k20 | 24 | 17 | 10 | 69.3 | 48.0 | 4 |
| k30 | 42 | 36 | 31 | 124.94 | 160.0 | 3 |
| Longest-match retrieval | 49 | 48 | 48 | 155.64 | 160.0 | 2 |
| v2 memory | 45 | 41 | 36 | 137.42 | 160.0 | 1 |
| k7 | 1 | 0 | 0 | 9.42 | 7.0 | 42 |
| k11 | 5 | 0 | 0 | 20.38 | 12.0 | 7 |
| k19 | 23 | 16 | 7 | 65.84 | 47.0 | 4 |
| k29 | 40 | 34 | 29 | 119.32 | 160.0 | 3 |

## LOCAL · Claim thresholds

The comparison uses one whole median seed by dev rank, with all three seeds completed. No per-suite seed substitution. Each column must meet or exceed its own comparator. Equality must be disclosed. The eight non-claim entries in each gates-file baseline comprise six other primary recitation suites, the English screen and the paired 30 control.

| Comparator | 16 /50 | 30 /50 | Flip /50 | Editable /33 diagnostic | Delete /50 | Double /50 | Stress /249 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| k30 | 32 | 36 | 35 | 22 | 30 | 36 | 184 |
| Longest-match retrieval | 39 | 48 | 44 | 31 | 37 | 44 | 233 |

**REPORTED · Rules.** “Beats n-gram baselines” requires all six k30 comparisons. “Beats retrieval” requires all six retrieval comparisons. Otherwise the required wording is “below retrieval”. Editable-only is shown beside the true flip as a diagnostic and is excluded from the six. Withhold positive claims if seed coverage or QAT/integer parity is incomplete. Use the dev set alone for selection. The complete rules and seed tie-breaks are in `bench/phaseB-gates.json` and `model/PLAN.md`.

**LOCAL · Accounting anchors.** Raw corpus 242,751 bytes, PPMd order 16 archive 61,027 bytes, zstd -19 archive 69,689 bytes (69,685 without checksum), v2 weights 5,000,256 bytes. For future scores report the probability-conditioned bit sum, the weights and metadata plus ideal coded bytes, complete archives, and inference storage separately. The conditional score alone cannot establish a smaller archive.

## LOCAL · Reproduction and limits

Both fresh Phase A modes were compared to the same pinned file with cmp. The executable and module SHA-256 values matched both 7-Zip pins. See `evidence/a1/check_results.log`, `pdf.cmp.log`, `pages.cmp.log`, `7z-pin.log`, `check_a1.log`, `independent.log` and `outputs.cmp.log` in that directory. The A.1 rebuild reproduced all four deterministic JSON artifacts byte for byte. The checker initially reported a false gate mismatch because Python compared a tuple to a deserialized list. Emitting the suite names as a list fixed the comparison. The serialized gates and all results remained byte-identical.

| Job | Wall s | Peak process KiB | GPU USD |
| --- | ---: | ---: | ---: |
| Phase A PDF replay | 52.24155 | 163012 | 0 |
| Phase A pages replay | 44.381133 | 165436 | 0 |
| A.1 freeze and scoring | 15.177087 | 169660 | 0 |
| A.1 cross-check | 17.33952 | 142644 | 0 |
| A.1 aggregate checks | 0.21506 | 20944 | 0 |
| A.1 repeat build | 15.020999 | 169112 | 0 |

Each peak is the highest individual process RSS. Timings for nested drivers and their children overlap. See all `evidence/a1/*.resources.json` for driver and subprocess records, including the two cmp jobs. The source PDF, page text, indexes and lossless text archives are excluded. The frozen v2 weights can still recite passages.

**UNVERIFIED · Plan only.** An illustrative RunPod A100 80 GB scenario assumes USD 1.40 per GPU-hour, 10.50 GPU-hours across three seeds and three configurations, or USD 14.70. No quote, throughput measurement or reservation was obtained. The selected fallback after authorization is CPU only, D-S and PKM-T, three seeds each, at most 300 epochs per run. Completion inside the resource limits is uncertain. No spend is authorized.

## LOCAL · Artifact fingerprints

| Artifact | SHA-256 |
| --- | ---: |
| corpus | `e1b28270e2ab7a8f1ebf50b2413f6d269bdc9db6f60191a2aead67f92c8f0ccd` |
| results/openings.json | `85f62d66205c5ed3bb6a4dde0682a44d04653b07d5208e8bda5596afbdfa3d60` |
| reference/v2/results/stress.json | `72cb0f18b4128c6ec02882477fdf923026969dfa85e76606c4f735d7ff2127c9` |
| bench/results.json | `4bcc37ae63fb6424b0e023fb79b81fd1b3ae8d19c40ba74631e6eba9458800e9` |
| bench/baselines.py | `951a59341ab958527b5b383efeaa251ef15b9fdddacb471134bc5a398135e362` |
| bench/protocol.py | `823b045c119ef6b8e411202ddec1b05705af22975777bb0e656cbc0d48e75060` |
| bench/freeze.json | `7cfb9f0aed41b1c4be240594afebc2a0c61a0b06a5d90f17e6bf4b997e193ed1` |
| bench/dev_results.json | `0cc09a617d17c0c227f1e260a3e26e57df54dfcec54036a45e1920e8c6bc1e0d` |
| bench/phaseB-gates.json | `b33e43eb1615d55685eae61ffef6a933f67f89302eca443ed7b0064a0c1219a6` |
| bench/matched_lengths.json | `6cba8734f322394e162473437b2928245bd3a6a4f8e09750a1a24f8ebd3eeeb6` |

**LOCAL · STOP.** Phase A.1 ends here. Phase B has not started.
