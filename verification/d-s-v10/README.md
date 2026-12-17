# D-S V10 · 64 generated characters verified on Starknet Sepolia

D-S continued the eight-character prompt `Scalable`. The [final transaction](https://sepolia.voyager.online/tx/0x32709572d2435a15941780c3384b3c3136a8dd60712f9fff6535256a14e4732) registered the inference proof at block 19,795,221. All 19 transactions succeeded for 38.532361 test STRK. On 18 December 2026, two RPC providers reported `ACCEPTED_ON_L1` for all 19. This is Sepolia settlement. The model weights are on Starknet mainnet.

### What was verified

The line below includes the prompt. The 64-character continuation begins with a space and stops inside a word.

    Scalable Transparent ARgument of Knowledge (STARK). The two main transfo

The JavaScript decoder and NumPy reference matched all 9,088 scores including 8,192 active decision scores. This evidence covers one greedy continuation. Universal equivalence of the circuit and D-S remains open.

- [Verifier](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55)
- Circuit ID `d61fc0af15aaf0c81f670004cdb44e0342428df73c7598dc8a91a2c184f453be`
- Fact `0x3c16f0c6ef3fb2caaedb3d933c18436a971b3b519471c64f8a822454cfa38d3`
- Model SHA-256 `8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1`

### Reproduce the checks

Download the [Sepolia kit](DS-V10-Sepolia.zip) and extract it. Run the following in a fresh directory with Node 22+, Python 3 and curl. These scripts require no wallet.

```sh
npm install --no-save starknet@10.8.0
python3 -B plan.py
node fact.mjs
python3 verify.py 0
python3 verify.py 1
```

[18 December audit](DS-V10-Sepolia-audit-18-dec.json) includes the later finality readings from ZAN and PublicNode. The original kit preserves the initial L2 receipts. For Cairo proof replay and full source use the [archived benchmark kit](DS-Native-AIR-v10.zip) and its CAIRO=1 instructions. Its simulation-only status refers to the earlier benchmark. The submitted proof is the byte-identical file in profile `lean`, a configuration name unrelated to formal verification in Lean.

### Prover and verification costs

On one shared EPYC 7542 machine the [Provably Fast fork](https://github.com/starknet-innovation/proving/tree/9df00f2249b61849be69cc14942742d0c1f81ad2) reduced peak RSS from 278.2 to 50.4 GiB and time from 171.38 to 116.01 seconds with identical serialized proofs. One run per profile, with some concurrent compilation during the control run. The submitted FRI configuration took 132 seconds and 69.8 GiB. It uses 23 queries, log blowup 3 and 27 PoW bits. The verifier reports 96 nominal security bits.

[Matched simulations](DS-V10-metrics.json) at block 19,694,563 estimated 48.93 test STRK for V9 (32 generated characters) and 37.08 for V10 (64), a 24.2% L2 gas reduction. The change in FRI parameters produced the savings. Actual fees at different blocks were 47.64 and 38.53 test STRK respectively.

### Public receipts

| Call | Block | Transaction |
|---|---:|---|
| 1 · start | 19,795,166 | [Voyager](https://sepolia.voyager.online/tx/0x18db1006faa849cbb33c2b5e20921c005e83dc8eac0f9bc3848484828b61ce2) |
| 2 · step | 19,795,168 | [Voyager](https://sepolia.voyager.online/tx/0x1fb5e49035544b25dcf96a29576ef70c93aa34ab3d22046f26fabdd21d1edb7) |
| 3 · step | 19,795,172 | [Voyager](https://sepolia.voyager.online/tx/0x60249633a51b3ad2d0aa10c6b7b431c4e70e7ff0423fb3f1d11ee0d6d63a0d0) |
| 4 · step | 19,795,175 | [Voyager](https://sepolia.voyager.online/tx/0xe03521dc0dca0470c927b00ae2b662c4002cfb3a5ecd9b978d17371a53759b) |
| 5 · step | 19,795,178 | [Voyager](https://sepolia.voyager.online/tx/0x2b9b4f1c2154875bfd42805fb0899656195ccc27485b3bbdb457479e840e323) |
| 6 · step | 19,795,182 | [Voyager](https://sepolia.voyager.online/tx/0x2c49348f3615e4c43b960da1522b44da9b3824f748d320027b3bd6ac5ba68d3) |
| 7 · step | 19,795,186 | [Voyager](https://sepolia.voyager.online/tx/0x7d5e8b4a3f4c42fad29a802d6855add38178ff8afc4d1c424cfd632fd1061ce) |
| 8 · step | 19,795,189 | [Voyager](https://sepolia.voyager.online/tx/0x3d3be883f4c6e7f486ca6743f2c228ad0039a402ca7d8039016472270f08dfa) |
| 9 · step | 19,795,193 | [Voyager](https://sepolia.voyager.online/tx/0x4d87a3884016ab7f4985b4b4fc5fd1c78488cc97fc30899610294cca80e73c8) |
| 10 · step | 19,795,197 | [Voyager](https://sepolia.voyager.online/tx/0x4b7118f46256cd35079bda0d40d437677a0f3755a414341cc4b2674ed4e80bc) |
| 11 · step | 19,795,200 | [Voyager](https://sepolia.voyager.online/tx/0x7886703b51d102afa17618b97b6d3a8ef3d7533d738f5b1135a2329550dbf81) |
| 12 · step | 19,795,203 | [Voyager](https://sepolia.voyager.online/tx/0x43e1475b297e840ac9f289a0006f9815e3dc52d9f27e6f9aaead48a2e322cc8) |
| 13 · step | 19,795,206 | [Voyager](https://sepolia.voyager.online/tx/0x422088c006fb7c44dc2789473f6578fe0f79d121e48948193c311d35da9d5d7) |
| 14 · step | 19,795,209 | [Voyager](https://sepolia.voyager.online/tx/0x7800d74248695df7d86b9b073733b3db2a7fa6db29031bddb196de183ec075c) |
| 15 · step | 19,795,212 | [Voyager](https://sepolia.voyager.online/tx/0x2dca5ff2065cf4752b5d00921b159fe83244138dc1e29cec54e6ea4435544dd) |
| 16 · step | 19,795,214 | [Voyager](https://sepolia.voyager.online/tx/0x2eae552927b66dd3980e4327e7c3026f805955b54e9c334771a4f0136c59c1f) |
| 17 · step | 19,795,217 | [Voyager](https://sepolia.voyager.online/tx/0x32b356a57d3e5a40380f711b8ead4f0828106e3354c640d2a26e347fe8526b5) |
| 18 · step | 19,795,219 | [Voyager](https://sepolia.voyager.online/tx/0x459b79821894d8d02a1a3b697eba9eff307825a221bf48733041841a56878a4) |
| 19 · step | 19,795,221 | [Voyager](https://sepolia.voyager.online/tx/0x32709572d2435a15941780c3384b3c3136a8dd60712f9fff6535256a14e4732) |
