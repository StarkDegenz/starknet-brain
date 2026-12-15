[Download the complete kit](DS-Native-AIR-v5.zip) · [Root proof](root.json) · [Sepolia receipts](sepolia.json) · [Simulation](simulation.json)

ZIP SHA-256 `7bdbabbf2eba0df56803dfa03ccf1b29bd4f19bdf95eae2bc80c7f7faf0d7cc7`

# D-S V5 · 54 Stwo proofs aggregated into one

On 15 December 2026, we regenerated all 54 V4 proofs byte for byte, checked the arithmetic in a dedicated recursive verifier, folded nine groups of six into one root and ran the split Cairo verifier. The root contains 59,187 felt values. Each group commits to six ordered public trace roots. The final output binds each group circuit identifier and its digest, in order.

**Verified on Starknet Sepolia.** All 18 transactions succeeded. The [last transaction](https://sepolia.voyager.online/tx/0x3dec7b6dd480e0b25fd348d5a83497d3bfebcea835a54d324609c6e0a9eb3c3) registered the fact at block 19,690,398. The contract returned true for `is_verified`. Actual fees totaled **46.46418702392718304 test STRK** across all 18 calls. The preceding simulation estimated 46.439539 test STRK with account validation and fee charging skipped. No mainnet inference claim is made.

## Scope of the result

The 39-byte prompt was `Scalable, transparent, and post-quantum`. D-S produced ` secure ZK solut`, including the leading space. There are 38 prefix positions and 16 output decisions. The V4 reference and browser decoder matched all 6,912 scores.

**The root verifies the arithmetic proofs for this fixed set of committed traces.** The root verifier needs no individual proof files. The semantic link between those trace commitments, model files, prompt, KV cache, step transitions and displayed output still relies on the V4 reconstruction and its pinned public record. The circuit does not independently derive all those links from a new prompt. This is an experimental aggregate, unaudited, with no full Lean verification or claim of mainnet inference.

## Check the evidence

- The quick check `python3 -B test.py` validates the ordered commitments against the pinned report and tests five substitutions. It does not check STARK validity.
- For cryptographic verification on Linux, use Python 3, Git, Scarb 2.22.0 and `bash verify.sh`. The planner executes the verifier locally, without a wallet. Its caller and salt determine a job identifier. The fact is independent of that identifier. Check the fact and the expected circuit and output hashes below. Use the original [V4 kit](https://github.com/StarkDegenz/starknet-brain/tree/16317e3bca44b9e9bef8afb141fac4c19324e2b4/verification/d-s-native) to audit the mapping from model to public traces.
- The archived simulation summary is in simulation.json. For the actual registration event and transaction hashes, see sepolia.json. The [verifier contract](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55) is an external, upgradeable testnet deployment.
- For a full rebuild on a large Linux host with Rustup, NumPy, Python 3, curl, Git, GNU time and build tools, use `bash rebuild/replay.sh` from a fresh archive. Provision at least 128 GiB RAM. The final proving process peaked at about 72 GiB. Heavy computations were run on a remote CPU. The rebuild script packages the separate commands used in the experiment and has not been rerun from a fresh machine.

## What changed

1. Reconstruct Stwo extended opening data with prove_ex and require byte equality with every original V4 proof.
2. Mirror V4's exact Fiat–Shamir schedule, public columns and 199 witness columns. The D-S component uses no LogUp. Evaluate all eight final FRI coefficients at each queried point.
3. Prove the groups and compose the recursive verifier at StarkWare proving revision e0035ffc. The first root used a newer wire format rejected by the deployed verifier. Transfer the finalized circuit and assignment to revision 5a7c5ede. Compare gate definitions, check the 79,524,196 values and gate yields, then prove with the contract-compatible Blake2s channel. The circuit identity and output remained identical. The archived root uses the compatible version.

## Expected identifiers

- Circuit `2724e2453524812f0980e818f8c68a4e0e6752484f8f7b1988704b48d139d506`
- Output `7a974fc0f0ad401b31fb677783f2301320e7a391f3fd336ae3fa61e1fe028813`
- Fact `0x1fbdf8b5720295c080d3e0c19b22df8b23f9eccdee44328665bc19e68d76a9d`
- SHA-256 of root.json `56fc47bbffb4f8e4070274ed1d5368580aea8460ae358ae2dc5009bb12ca09ba`

## Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,690,351 | 0.415231 | [Voyager](https://sepolia.voyager.online/tx/0x55bde1cc57d2f48a409cbb616467873ef4efdd2fb4af589f9f310e00d792136) |
| 2 · step | 19,690,354 | 0.685634 | [Voyager](https://sepolia.voyager.online/tx/0x27654126709a648cdd74bf36509b5430c82c28ca046464324ce6a3b6eaf34fb) |
| 3 · step | 19,690,357 | 5.429740 | [Voyager](https://sepolia.voyager.online/tx/0x4002ec4addbfa51c4f8bd99e21bdd8b36be3b56e1e5edca13b62d0d15b30646) |
| 4 · step | 19,690,359 | 0.427681 | [Voyager](https://sepolia.voyager.online/tx/0x58e81cfc13fc14fd6017535d044236c811dbdf87795a723046a2ebf2e1195e3) |
| 5 · step | 19,690,361 | 13.791745 | [Voyager](https://sepolia.voyager.online/tx/0xfae9e0b2dc660f3286b07996609c7898a97e412aa68d4597087e01f915d8ae) |
| 6 · step | 19,690,364 | 1.308315 | [Voyager](https://sepolia.voyager.online/tx/0x3337363d20b650df453501685dba47efb32370d97326af627ad76119ec355d4) |
| 7 · step | 19,690,366 | 1.308315 | [Voyager](https://sepolia.voyager.online/tx/0x72067fd0e54a1bbf30b258a983dfa74e71e36f495f22b052cadb5a3b80a075c) |
| 8 · step | 19,690,369 | 1.308315 | [Voyager](https://sepolia.voyager.online/tx/0x13b930cf070f3facd9b732e2bf4d2eff16bcba9d53caada97cc9dfbe5dbdc91) |
| 9 · step | 19,690,372 | 1.308315 | [Voyager](https://sepolia.voyager.online/tx/0xc0e7530ca24a6d8597e27575b40ffcc883755d731595245010046614e374f1) |
| 10 · step | 19,690,375 | 3.669290 | [Voyager](https://sepolia.voyager.online/tx/0x1df33014b5d186c181a3fcc70d99275214248df2e370f7b761648d48091358f) |
| 11 · step | 19,690,378 | 3.422701 | [Voyager](https://sepolia.voyager.online/tx/0x5163e4f6ffa2a3fd00c058e75c742410cf936715f7398f8254da8e7f467fbc0) |
| 12 · step | 19,690,383 | 3.237770 | [Voyager](https://sepolia.voyager.online/tx/0x71112b643e77ea8ae49cae720bacb885d5f60ea5afc4ceee33c6003817a5fbb) |
| 13 · step | 19,690,387 | 2.969090 | [Voyager](https://sepolia.voyager.online/tx/0x4254355bf35ae5752c0057c6ece76156efd4e2522b9f86cf60442b499de6c62) |
| 14 · step | 19,690,389 | 2.783354 | [Voyager](https://sepolia.voyager.online/tx/0x7e6f31aac5e4125052d2696fb61560cab1db464ec46fa8fa4318dd8cdd677dd) |
| 15 · step | 19,690,391 | 2.334665 | [Voyager](https://sepolia.voyager.online/tx/0x7521d4c325cde4adf01e21f67bf880b773bc25b753e7052c10bf12bf0d0a941) |
| 16 · step | 19,690,393 | 1.468017 | [Voyager](https://sepolia.voyager.online/tx/0x7c532cd50f2af1ccd30273ee350f4eb04ddf86b33b55e286d82a362bf3bc98f) |
| 17 · step | 19,690,395 | 0.379396 | [Voyager](https://sepolia.voyager.online/tx/0x553111fdda4254ada43d5cc582d156affcc390f460593a295b2e005c3dc4823) |
| 18 · step | 19,690,398 | 0.216615 | [Voyager](https://sepolia.voyager.online/tx/0x3dec7b6dd480e0b25fd348d5a83497d3bfebcea835a54d324609c6e0a9eb3c3) |
