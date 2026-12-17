# Starknet Brain · D-S

[Try the model](https://starkdegenz.github.io/starknet-brain/) · [Model export](exports/ds-final/) · [Contribute](CONTRIBUTING.md)

D-S learned to recite the [2018 STARK paper](https://starkware.co/wp-content/uploads/2022/05/STARK-paper.pdf). It completes ASCII text in the browser. The reader checks a pinned Poseidon commitment, file hashes and five reference continuations before generation.

## Mainnet model

The [data page deployment](https://voyager.online/tx/0x4df38202830c18905a7f165d713a808c7a4478f3cda6a17b07b37d32071dfed) and [registry deployment](https://voyager.online/tx/0x7425d7fd14e45300faac1a202222e4792d164752ed9e71e66639d1c9d15264e) are on Starknet mainnet. The [release anchor](web/reader/anchor-mainnet.json) identifies the 848,518-byte container, including 836,736 bytes of int8 weights.

Anyone can fetch the weights from Starknet mainnet, check their integrity and run D-S locally in the browser.

## V10 · 64 generated characters verified on Starknet Sepolia

D-S continued the eight-character prompt `Scalable`. The [final transaction](https://sepolia.voyager.online/tx/0x32709572d2435a15941780c3384b3c3136a8dd60712f9fff6535256a14e4732) registered the inference proof at block 19,795,221. All 19 transactions succeeded for 38.532361 test STRK. On 18 December 2026, two RPC providers reported `ACCEPTED_ON_L1` for all 19. This is Sepolia settlement. The model weights are on Starknet mainnet.

[Review the proof and 19 receipts](verification/d-s-v10/) · [Download the verification kit](verification/d-s-v10/DS-V10-Sepolia.zip)

## V9 · 40-character inference verified on Starknet Sepolia

**16 December 2026 · Sepolia verification review.** PublicNode and ZAN confirmed all 38 transactions for two proofs of the same prompt, `Scalable`. We replayed the Cairo verifier and reproduced both continuations with the D-S weights read from Starknet Mainnet. All 9,984 decoder scores matched across the two runs, including padding. [Review and evidence](verification/d-s-v9/review/) · [38 transactions](verification/d-s-v9/review/V9-Sepolia-38.csv)

[Verification guide and 38 receipts](verification/d-s-v9/) · [Download V9 with both proofs](verification/d-s-v9/DS-Native-AIR-v9.zip)

Starknet Sepolia verified two D-S proofs using the same circuit. V9 supports up to 40 ASCII characters across the prompt and continuation, up from 24 in [V8](verification/d-s-v8/). All 38 transactions succeeded for 95.100697 test STRK. The model weights are on Starknet Mainnet.

| Input + output | Prompt | Continuation | Final transaction | Test STRK |
|---|---|---|---|---:|
| 8 + 32 | `Scalable` | ` Transparent ARgument of Knowled` | [Block 19,695,580](https://sepolia.voyager.online/tx/0x4c88bc25caf5461a51af0cd2e1163a92dad240f0d7df8cb3c91e8d0fddffef2) | 47.640514 |
| 8 + 16 | `Scalable` | ` Transparent ARg` | [Block 19,695,635](https://sepolia.voyager.online/tx/0xe39c520b48f1bdcdc5886623ce85de957ff9dd85e6307738a1c5a2460659ef) | 47.460182 |

Both outputs start with a space. The second is the prefix of the first. These tests use one prompt with two requested output lengths.

**Simulated comparison.** At Sepolia block 19,694,563 the same 8 + 16 task cost an estimated 93.94 test STRK with V8 and 48.74 with V9, a 48.12% reduction. The 8 + 32 estimate was 48.93. See the [matched simulations](verification/d-s-v9/costs.json). The table above reports actual fees. V9 uses 19 calls per proof and more off-chain memory. Independent review remains open.

## V8 · Variable-length inference verified on Starknet Sepolia

[Verification guide and 54 receipts](verification/d-s-v8/) · [Download V8 with all three proofs](verification/d-s-v8/DS-Native-AIR-v8.zip)

One Stwo circuit checked three D-S continuations with different input and output lengths. Each prompt and output must be nonempty and fit within 24 ASCII characters combined. All 54 transactions succeeded for 278.216808 test STRK. The model weights are on mainnet. The three inference proofs were verified on Sepolia.

| Input + output | Prompt | Continuation | Final transaction | Test STRK |
|---|---|---|---|---:|
| 1 + 1 | `T` | `h` | [Block 19,694,678](https://sepolia.voyager.online/tx/0x6e7084036100464941dceea8a96750dcd6c13840cebdf0724b00e5e6922cc68) | 92.330472 |
| 8 + 16 | `Scalable` | ` Transparent ARg` | [Block 19,694,734](https://sepolia.voyager.online/tx/0x2ea3f044a3bee2059f776ded88535c554bc93d1a003afc3a8d006996fa9f080) | 93.967652 |
| 14 + 6 | `Zero knowledge` | ` extra` | [Block 19,694,782](https://sepolia.voyager.online/tx/0x3006ee28e46e35970648a521a2c890382d91e9d99b84430aa416b29183d0570) | 91.918684 |

The second and third continuations start with a space. Both decoders matched all 2,944 scores for the 23 predicted characters. Local checks rejected 43 invalid cases. The encoding test covered all 276 valid length pairs. Only the three rows above were verified on Sepolia. The circuit checks a requested output length and does not prove when generation should stop. Independent review remains open.

## V7 · Three prompts, one Stwo circuit on Starknet Sepolia

[Verification guide and 54 receipts](verification/d-s-v7/) · [Download V7 with all three proofs](verification/d-s-v7/DS-Native-AIR-v7.zip)

D-S generated 16 characters for each of three eight-character ASCII prompts. The same circuit verified each continuation in a separate proof. All 54 transactions succeeded for 277.621225 test STRK. The model weights are on mainnet. The three inference proofs were verified on Sepolia.

| Prompt | Continuation | Final transaction | Test STRK |
|---|---|---|---:|
| `Scalable` | ` Transparent ARg` | [Block 19,694,082](https://sepolia.voyager.online/tx/0x14b3c70a08f3e0e82f86fd9f5bf748fee660e696d595b7ee7d1c6a8f7aff317) | 92.281671 |
| `Abstract` | `ion (i) in Figur` | [Block 19,694,166](https://sepolia.voyager.online/tx/0x6ae63686d632bb0be5e0627da7ccc7bcf1c84e4517e6a783fd30ec3b89fcb97) | 92.368656 |
| `Security` | ` (CI) statements` | [Block 19,694,210](https://sepolia.voyager.online/tx/0x34baebd6aa70fd4b1d8d2931e731328cdd219320ed57efeea060bf292372ba4) | 92.970897 |

The first and third continuations start with a space. The browser decoder and NumPy reference each matched all 8,832 scores. All 27 tampering tests failed as expected. The circuit uses fixed input and output lengths. These results cover the three examples above. Independent review remains open.

## V6 · 16 characters verified on Starknet Sepolia

[Final transaction](https://sepolia.voyager.online/tx/0x466c97f5aae0171df971180da7d9f1900934e861d5a954b45786bfbc84e8480) · [Verification guide and 18 receipts](verification/d-s-v6/) · [Download V6](verification/d-s-v6/DS-Native-AIR-v6.zip)

Given `Scalable, transparent, and post-quantum`, D-S generated ` secure ZK solut` (including the leading space). A single Stwo circuit checks all 16 greedy choices, connecting the text, fixed model coefficients and attention cache across 54 positions. The browser decoder and Python reference each matched all 6,912 scores.

The Sepolia verifier registered the fact at block 19,690,969. All 18 transactions succeeded for a total of 91.177633 test STRK. This circuit is specific to the pinned D-S export, prompt and claimed output. Check its identifier against the model files. The contract does not fetch mainnet weights or verify arbitrary browser sessions.

## V5 · one recursive proof verified on Starknet Sepolia

[Final transaction](https://sepolia.voyager.online/tx/0x3dec7b6dd480e0b25fd348d5a83497d3bfebcea835a54d324609c6e0a9eb3c3) · [18 receipts and verification guide](verification/d-s-v5/) · [Download V5](verification/d-s-v5/DS-Native-AIR-v5.zip) · [V4 benchmark](verification/d-s-native/)

D-S generated ` secure ZK solut` after `Scalable, transparent, and post-quantum`. One STARK aggregates 54 arithmetic proofs in order. At block 19,690,398 the Sepolia contract registered the fact and returned true for `is_verified`. The 18 calls cost 46.464187 test STRK in total.

The root binds the ordered trace commitments for this run. The V4 reconstruction still maps them to the model, text and attention cache off-chain. Making those links independently verifiable for arbitrary inputs is the next research goal. The historical Sepolia transactions below cover individual predictions.

## Local STARKs for one byte

[Download the verification kit](web/DS-Stwo.zip). Its SHA-256 is `a71d333fcf4f1d83e135b71c95849904a5a9189e0f60598599e5120d5828607f`. After extraction, follow [the verification instructions](CONTRIBUTING.md). Four Stwo proofs cover the fixed prediction **th → e**. The checker links 768 intermediate values and compares all 128 scores. The first stage is specialized to this prompt. The browser replay compares the scores locally.

## Ten new D-S predictions verified on Starknet Sepolia

[Explore the ten transactions and verification kit](verification/d-s-pairs/). One contract accepted ten recursive proofs for ten distinct two-byte prompts. Each proof binds a next-byte prediction and a commitment to all 128 scores. The browser decoder and the Python reference matched on all 1,280 scores. These checks cover ten specific virtual executions on Sepolia.

## First D-S prediction on Starknet Sepolia

**Starknet Sepolia verified a recursive STARK proof of the D-S prediction `th` → `e`.** The contract returned `true` at block 19,684,617.

[Verification guide](verification/d-s/) · [Download the D-S proof and verifier](https://raw.githubusercontent.com/StarkDegenz/starknet-brain/starknet-publish/verification/d-s/DS-PROOF2-Sepolia.zip)

| Public record | Sepolia block | Result |
| --- | ---: | --- |
| [Class declaration](https://sepolia.voyager.online/tx/0x4f9823e96c0ca18f4e30dd7a8af1dd49c2bff7ef66a79f727df3e1006e61651) | 19,682,568 | Succeeded |
| [Contract deployment](https://sepolia.voyager.online/tx/0x5baf57ecdbd7b19911163d99e383927cc97249b4725f78392fd128dd0bb800c) | 19,682,571 | Succeeded |
| [PROOF2 verification](https://sepolia.voyager.online/tx/0x4b08e473fa71c12d7f1fe32ddfb91fef8302f28775de0fde0cf2fac61e1941c) | 19,684,617 | Succeeded |

We ran the [D-S contract](https://sepolia.voyager.online/contract/0x121dc6e0fd0c9acdc07e774329307a28994514e81fb74abf8ae784fae8d787b) locally in the Starknet virtual OS using Sepolia state at block 19,682,765. Given **th**, D-S predicted **e** with the highest of 128 scores (7,399). The run took 6,477,369 Cairo steps. The Poseidon commitment to all 128 scores matched the local reference.

All 13 local contract tests passed. A separate Sepolia simulation confirmed that the contract rejects `check_result` without proof facts.

The public result binds the winning byte, its score and a Poseidon commitment to all 128 scores. We checked the link to the mainnet model files off-chain. The proof covers this one virtual execution on Sepolia. The four original Stwo proofs remain separate local artifacts. The earlier [Tier 0 verification](https://sepolia.voyager.online/tx/0xca96b551d45564b408ef7c5fa73f134b1e46a34834a2c1640031e52327eb61) covers a different model.

## Historical Tier 0 verification kit

[Verification guide](verification/tier-0/) · [Download the ZIP](https://raw.githubusercontent.com/StarkDegenz/starknet-brain/starknet-publish/verification/tier-0/Tier-0-Sepolia-verification-kit.zip)

The historical Tier 0 model predicted **e** after **th**. The kit includes the Sepolia model weights, Cairo contracts, native recursive proof, independent verifier and a separate local Stwo proof. The guide distinguishes the public result from the 128 scores reproduced locally.

## Historical training notes

The sections below describe the initial CPU benchmark. The [locked export](exports/ds-final/README.md) supersedes the early run status.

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
