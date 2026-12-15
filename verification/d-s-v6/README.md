# Starknet Brain · D-S V6

[Download the kit](DS-Native-AIR-v6.zip) · [Verifier on Sepolia](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55)

Archive SHA-256 `1bd74fee27985c9409f52564a2a189187b688c50065ba61fb364f8cee676f3a6`. Extract it before running the commands below.

## What the proof checks

For the pinned D-S export and the ASCII prompt `Scalable, transparent, and post-quantum`, greedy integer decoding yields exactly ` secure ZK solut` (16 bytes, starting with a space). The circuit processes 54 positions. Positions 0–37 build the prefix. Positions 38–53 determine the 16 output decisions. The last byte is an output only.

This is a new, single Stwo circuit proof. It uses no V4 transcript, V5 proof, external cache or Python controller to verify the inference. The circuit specializes to a fixed model, prompt, claimed continuation and arithmetic branches. It is not a general-purpose inference endpoint. Its circuit identifier is essential. Checking an untrusted proof against a caller-supplied circuit identifier would not establish this statement.

## Verification status

Starknet Sepolia registered the fact in [block 19690969 on the final transaction](https://sepolia.voyager.online/tx/0x466c97f5aae0171df971180da7d9f1900934e861d5a954b45786bfbc84e8480). All 18 transactions succeeded (one start and 17 steps). Actual total fees were 91.177632625498203216 test STRK. A second RPC confirmed the calldata, receipts, FactRegistered event and is_verified = 1 at that block. The verification record was [96, 70, 1, 26, 1]. See [public receipts](sepolia.json) and run `python3 registry.py` to check the pinned fact against the live registry. An optional first argument selects a trusted Starknet Sepolia RPC URL.

The local Cairo planner accepted 18 calls and 39,409 application calldata felts. A query-only simulation on Starknet Sepolia at block 19,690,759 returned the expected FactRegistered event and estimated 91.151883 test STRK. It skipped account validation and fee charging. The simulation by itself does not register a fact.

## Public statement

- Frozen model SHA-256 `8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1`, over manifest.json, weights.bin, scales.bin and tables.bin in this order.
- Circuit identifier `40a2e28d8130da782e6fc2c095b1bdf96ae62a6aa11cdd5d378de3cca70366ce`.
- Output digest `965caf7cc50b329aaa907e2ad6a6cda34481b0c4e5ee0b48b3e78747878552b7`.
- Expected fact `0x44381aaa84f668aad427f0da0438342bc81238da89272cf6ec1f4df1272a595`.
- SHA-256 of pkg/root.json `29dc4bcac9d6cfcb0d678681380da7c04408b7b9c39301b84cab971f85539565`. The file contains 105,039 felt values.
- The output is BLAKE2s of little-endian u32 words. Each byte of DSV6, each byte of the model digest, the prompt length, each prompt byte, the continuation length and each continuation byte occupy one word each.

## Why these links hold

The Rust builder checks the frozen files and compiles coefficients, lookup values and fixed embedding rows into the circuit. Model identity is established by checking the circuit fingerprint built from these files. The circuit does not hash all 836,736 weight bytes internally or read mainnet. Each embedding lookup constrains the corresponding token index. Scalar weights act on four packed base-field coordinates. All four blocks directly reuse QKV wires for causal attention. Normalization uses bounded integer arithmetic and a limb-based Newton step. The circuit enforces clipping, residuals, ReLU squared, lookup intervals and the rounding remainders. Each winning byte is checked against every other score, with strict inequality for lower indices. The very same wire is consumed by the next embedding lookup and the public output hash. Although computed in parallel, the constraints enforce the causal dependency.

The claimed text is known when building the circuit. The score inequalities prove the claim. Intermediate branches such as saturation and lookup indices are selected at build time and guarded by interval constraints. Different prompts or branches can require new circuits. Rebuild the key from source to check which program the public fact refers to.

## Reproduce

On Linux from a new extraction use Python 3, Git, GNU coreutils and Scarb 2.22.0.

1. Run `bash verify.sh` for the cryptographic check using the pinned [Cairo verifier](https://github.com/starknet-innovation/stwo-verifier-contract/tree/e7da47cecf34df7916987b57572b29c330c48c72). It also checks two invalid proofs. No wallet is needed. The fixed caller used by the local planner may change the job identifier without changing the fact.
2. Run `(cd pkg && node check_scores.mjs && python3 -B compare.py)` with Node 22+ and NumPy for optional score comparisons. These use the browser decoder and the Python reference. Neither is used to accept the STARK.
3. On a large Linux host with Rustup, curl, build tools and ample memory, run `bash rebuild.sh` to reconstruct the preprocessed commitment and check the scores. For a fresh proof, use `bash rebuild.sh --prove` instead. The direct full run peaked near 43 GiB RSS on the remote host. Allow extra memory for compilation and the OS. Use a fresh directory per build.

## Test coverage and limits

Seven separate one-wire mutations of the prompt, feedback, last character, key, value, weight and decoder score failed the gate checker. A changed public output and a bit flip in the proof failed the Cairo planner. The reference and browser each matched all 6,912 scores. These tests are evidence for this fixed execution, not a formal soundness audit, a Lean proof, an assertion about training, a confidentiality guarantee or verification of inference on mainnet. The commands underlying the kit ran separately. The packaged shell wrappers have not been retested on a fresh machine.

## Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,690,922 | 0.404029 | [Voyager](https://sepolia.voyager.online/tx/0x55b2e072925d90de57179ee2328bc356ef3963766778c7fb5862abf15f3397c) |
| 2 · step | 19,690,924 | 0.672353 | [Voyager](https://sepolia.voyager.online/tx/0x6cbe8c073eadaa5738a58e29abed41e563874ecefe0ee95ec9509946027808b) |
| 3 · step | 19,690,927 | 5.358720 | [Voyager](https://sepolia.voyager.online/tx/0x1a775d1e8d633f1112fbb21eec4667fba8d8ea6751d0f5a4ee7779954327746) |
| 4 · step | 19,690,929 | 0.452588 | [Voyager](https://sepolia.voyager.online/tx/0x5651effceb37c412bb16fad4f15e75b161e2e7c9e00e4c43ff4548f39215c09) |
| 5 · step | 19,690,933 | 13.821433 | [Voyager](https://sepolia.voyager.online/tx/0x6ff439d17c1fd827d16b12b27a5bfb893b6dd1d0a78284aa06b8aca8dce177d) |
| 6 · step | 19,690,937 | 13.110108 | [Voyager](https://sepolia.voyager.online/tx/0x127124334c2e59ddd19a5e3424f7846e0fbee77b668e56912d2c9c718ddbe9a) |
| 7 · step | 19,690,939 | 2.265290 | [Voyager](https://sepolia.voyager.online/tx/0x3b6786e135076320c8c7b7db7f8fd72bbe75e028abc3d82506721e496fe9841) |
| 8 · step | 19,690,941 | 2.265290 | [Voyager](https://sepolia.voyager.online/tx/0x5d04cfc2e3fcefc0b7fb348d4282151f848dc6bf1bf79a78a6e19ae1d2d3518) |
| 9 · step | 19,690,943 | 2.265290 | [Voyager](https://sepolia.voyager.online/tx/0xcdcd57935695a194e3dbd70741783bd7454cd75b146f0f546df988caa5d842) |
| 10 · step | 19,690,946 | 2.265290 | [Voyager](https://sepolia.voyager.online/tx/0x2c6ec90c64a396f1d9dc8880ecf8e2b42480da19aec160b30f90089983de738) |
| 11 · step | 19,690,948 | 11.639717 | [Voyager](https://sepolia.voyager.online/tx/0x14e907a7d86b358961e0f3d8e69785c757d5d184ead8059416a34451cf1fc98) |
| 12 · step | 19,690,951 | 10.944925 | [Voyager](https://sepolia.voyager.online/tx/0x2c45aac2d1ac31f513f810604acbddd88c7527b2649f0b4a94388f7d1dbc323) |
| 13 · step | 19,690,955 | 10.473739 | [Voyager](https://sepolia.voyager.online/tx/0x5a70d4fa90da6cfac302bee8940909a61639e7cac062245b0448891abf921c4) |
| 14 · step | 19,690,958 | 9.175075 | [Voyager](https://sepolia.voyager.online/tx/0x42d2395cdedaec41d352b1e5dbd25f136b27755cfc53758112cdc919d65935d) |
| 15 · step | 19,690,961 | 5.001222 | [Voyager](https://sepolia.voyager.online/tx/0x74e2d565c2425d60ce0f503e5a69f115cb3d2c5dcb91c588a14addf476981db) |
| 16 · step | 19,690,964 | 0.652769 | [Voyager](https://sepolia.voyager.online/tx/0x3ba9a2ad554dcacf30335cc79315a538fbc6254dbc44849c3ecb59293349dcb) |
| 17 · step | 19,690,967 | 0.192316 | [Voyager](https://sepolia.voyager.online/tx/0x75adc1af6c629f47d69da17daf2808c77571549078ceb2a228ed121db205fb) |
| 18 · step | 19,690,969 | 0.217480 | [Voyager](https://sepolia.voyager.online/tx/0x466c97f5aae0171df971180da7d9f1900934e861d5a954b45786bfbc84e8480) |
