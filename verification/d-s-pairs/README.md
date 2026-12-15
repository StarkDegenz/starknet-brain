# D-S on Starknet Sepolia · Ten two-byte prompts

[Download the verification kit](https://raw.githubusercontent.com/StarkDegenz/starknet-brain/starknet-publish/verification/d-s-pairs/DS-pairs-Sepolia.zip)

SHA-256 `b475a25c9927b5216b67f954531cc92eb28539f177b4642b62d4d8cc273e4907`

One Cairo contract accepted ten separate recursive proofs. Each row covers a single next-byte prediction. Click a block number to inspect its transaction. The contract binds both input bytes, the winning byte, the winning score and a Poseidon commitment to all 128 scores.

[Contract](https://sepolia.voyager.online/contract/0x314cc6041811a8cde3a90db7436628f1f315b55f8d77f9ee6e1e5f7aa34e75c) · Declaration [19,685,249](https://sepolia.voyager.online/tx/0xc635cd424d928beb99354f01b034a9b820185692747a1ac971c6ccdafc2193) · Deployment [19,685,253](https://sepolia.voyager.online/tx/0x6b65bef971d10749a93ece3177b578b73e1cc376fc52769393b2d1566cbbf83)

| Case | Prompt | Next byte | ASCII | Score | Virtual block | Verified at |
|---:|:---|:---|---:|---:|---:|---:|
| 0 | `ti` | `o` | 111 | 6,871 | 19,685,358 | [19,686,324](https://sepolia.voyager.online/tx/0xefa63fdcc7c421e6be255c70914962c4409d411fd62b38c9682947becab58d) |
| 1 | `in` | `space` | 32 | 4,788 | 19,685,444 | [19,686,328](https://sepolia.voyager.online/tx/0x1bd08148ee5a599391d18a5cd8bbee62561d1b524e22fe42ceb91642b3b58c9) |
| 2 | `ST` | `A` | 65 | 7,371 | 19,685,545 | [19,686,331](https://sepolia.voyager.online/tx/0x7cb45c9edc949286c5255f7a4e938ff8656d7e2de4d4c06fcae052b2fa5ea5) |
| 3 | `pr` | `o` | 111 | 9,266 | 19,685,640 | [19,686,335](https://sepolia.voyager.online/tx/0x1b265817444a9838023fe46fef7962e21f1e671a2631f2f491170bdf377f8af) |
| 4 | `of` | `space` | 32 | 8,375 | 19,685,740 | [19,686,340](https://sepolia.voyager.online/tx/0x1586a2e264ac02d77d5b6e4f9aaf3792e5f74ec07df6c223c0da94e8ec7b0d7) |
| 5 | `an` | `d` | 100 | 6,628 | 19,685,837 | [19,686,344](https://sepolia.voyager.online/tx/0x6ccd49dfc5d6e66eb744d721261754ce7a087081c80ec101ebf0346105c7a9f) |
| 6 | `co` | `m` | 109 | 7,717 | 19,685,932 | [19,686,354](https://sepolia.voyager.online/tx/0x7928ceabff97401369e35a64af1b73d3eddf26cc967769967c253d68d436dfd) |
| 7 | `ve` | `r` | 114 | 5,808 | 19,686,025 | [19,686,484](https://sepolia.voyager.online/tx/0x651118deb89d8c89dc70564f3b3cb879977064e00df4ec257a2d3777399648f) |
| 8 | `ex` | `i` | 105 | 6,664 | 19,686,117 | [19,686,613](https://sepolia.voyager.online/tx/0x18d9317663bc6819cd5e109a1ee39ce5fc5b96715453e1407770199b851a472) |
| 9 | `is` | `space` | 32 | 5,350 | 19,686,216 | [19,686,744](https://sepolia.voyager.online/tx/0x1a757aa350a813ca3dfc819ae6d02dd3a355e7a945bd4e980131e31456932d6) |

## Reproduce the checks

Run these commands from the extracted directory. The first two checks work offline with shasum and Node.js 22+. The final command queries two public Sepolia RPCs using Python 3 and curl. It checks all twelve receipts, the class, reference blocks, calldata, proof facts, fees and ten successful return values. Some nodes omit raw proof bytes. When available, the script compares them with the archive.

```sh
shasum -a 256 -c SHA256SUMS
node check_scores.mjs
python3 check_chain.py
```

To verify the proofs independently, use Rust with the pinned StarkWare verifier. The first build fetches dependencies. No wallet or signature is needed.

```sh
cargo +nightly-2026-01-15 run --release --locked --manifest-path verify/Cargo.toml
```

The verifier reconstructs each message from the scores, checks the recursive proof, then changes each of the five result arguments and one proof byte separately. All six changes must fail per case.

## Evidence and limits

* The integer Python reference and the browser decoder agreed on all 1,280 scores. The decoder and a snapshot of the D-S model files are included. The link to the mainnet model files was checked off-chain.
* Each virtual run used a Sepolia state snapshot. The protocol authenticated the proof facts. The deployed contract checked their binding to the prediction. The ten public transactions called `check_result`. Full inference ran off-chain.
* Each `results/<case>/tests.txt` records a separate native check that rejected changes to each of nine facts and to the proof. Each `simulation.json` records rejections for altered input bytes, token, score, digest and missing proof. These negative tests used local verification and unsigned simulations. Only the valid results were submitted.
* `transactions.json` records fees in FRI. `expected.json` contains all scores in byte order. The Cairo sources are in `contract/`. The proof binds a model-specific packed representation. This benchmark does not establish model accuracy, equivalence for all possible inputs, training provenance or mainnet inference verification.
