# D-S V9 · 40 ASCII characters verified on Starknet Sepolia

**16 December 2026 · Sepolia verification review.** PublicNode and ZAN confirmed all 38 transactions for two proofs of the same prompt, `Scalable`. We replayed the Cairo verifier and reproduced both continuations with the D-S weights read from Starknet Mainnet. All 9,984 decoder scores matched across the two runs, including padding. [Review and evidence](review/) · [38 transactions](review/V9-Sepolia-38.csv)

[Download both proofs and source code](DS-Native-AIR-v9.zip) · ZIP SHA-256 `bc124ed44c49e4caa85afa721084c7697ed085b7f3995de7da1148a987755e54`

[Read the Rust circuit](pkg/src/main.rs) · [Check the public statement](pkg/plan.py) · [Registry check](registry.py)

Extract the archive before running the commands below.

This circuit accepts a nonempty prompt and a nonempty requested continuation totaling at most 40 ASCII bytes. The same D-S export and greedy tie rule are used in both cases. Both proofs are separate. Case 0 uses all 40 slots. Case 1 repeats the V8 input and requested length so the comparison holds the prediction task constant.

## Simulated costs at one Sepolia block

Each row is a read-only simulation at block 19,694,563. The verifier, account, network fees and simulation flags are held constant. Account validation and fee charging are skipped. The V8 simulation was replayed and matched the archived result byte for byte. Calldata counts include the four account wrapper felts per call.

| Circuit | Prompt + output | Calls | Calldata felts | L2 gas | Simulated test STRK | Fee saving vs V8 |
|---|---|---:|---:|---:|---:|---:|
| V8 | 8 + 16 | 18 | 40,173 | 4,706,296,560 | 93.943213 | 0.00% |
| V9 | 8 + 16 | 19 | 28,547 | 2,441,771,440 | 48.740630 | 48.12% |
| V9 | 8 + 32 | 19 | 28,649 | 2,451,053,680 | 48.925914 | 47.92% |

See costs.json and the three matched.json files for the comparison. The simulation.json files are separate preflight estimates at later blocks. Node fees can change. No mainnet inference is claimed.

## Prover trade-off

V9 raises FRI log blowup from 1 to 2, cuts the query count from 70 to 35, and changes the folding step from 4 to 3. The verifier's recorded threshold remains 96 bits by its formula (26 + 2 × 35). The larger evaluation domain increases off-chain prover work. This metric is not an independent security audit. All 39 positions are evaluated including padding.

| Case | Prompt | Output | Proving run (min:sec) | Peak RSS (GiB) |
|---|---|---|---:|---:|
| 0 | `Scalable` | ` Transparent ARgument of Knowled` | 1:27.26 | 140.35 |
| 1 | `Scalable` | ` Transparent ARg` | 1:39.82 | 141.40 |

Both outputs include a leading space. Timing includes circuit construction, checks and proving on a remote Xeon Platinum 8273CL. The host can run other tasks concurrently. Build time, network and the separate preprocessing rebuild are excluded.

## Starknet Sepolia

The [verifier](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55) registered both proofs on Starknet Sepolia. Case 0 uses salt 925417 and case 1 uses 925418.

- Case 0 · 8 + 32 · [block 19,695,580](https://sepolia.voyager.online/tx/0x4c88bc25caf5461a51af0cd2e1163a92dad240f0d7df8cb3c91e8d0fddffef2) · 47.640514093387664384 test STRK · [19 receipts](case0/sepolia.json)
- Case 1 · 8 + 16 · [block 19,695,635](https://sepolia.voyager.online/tx/0xe39c520b48f1bdcdc5886623ce85de957ff9dd85e6307738a1c5a2460659ef) · 47.460182479702046432 test STRK · [19 receipts](case1/sepolia.json)

All 38 transactions succeeded for 95.100696573089710816 test STRK. A second RPC checked the calldata, receipts, final events and registry records. V8 also remains [verified on Sepolia](https://github.com/StarkDegenz/starknet-brain/tree/b2712c67991b6a7fc9f30f3a4212428340436f80/verification/d-s-v8/).

## Public statement

Circuit identifier `f1f54977902b26cf644e7b2eeb31f8f1c81184a245eafa27de64d83784dc9a28`. The D-S SHA-256 digest over manifest, weights, scales and tables in order is `8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1`. Rebuild the circuit to check the model binding. The contract does not read mainnet weights.

Each claim.bin is 42 bytes. The first two bytes encode prompt length p and output length n. Then come p prompt bytes, n predicted bytes and 40−p−n zero bytes. BLAKE2s hashes DSV9, the model digest and claim.bin with each byte expanded to one little-endian u32. A split change therefore changes the statement even if the concatenated text stays the same.

- Scalable · digest `d156515671d36f781875c13cbe16a3866528422f6ada99ff65df943a10d57dd8` · fact `0x31b3535b4ff20b447308196a588f1049772426707b48c5a821650b5bae9aab0`

- Scalable · digest `ec19732778339baebfd4f43667a5ab145d988cfa3e4e9e7eb49a97b871d8a95b` · fact `0x28a38443b327dfe99efe50738c63c4bb264f454883f4b0672e4ec13cd4fb89e`

The circuit enforces positive lengths and bounds the sum. Two constrained one-hot selectors produce a mask for the interval [p,p+n). Padding must be zero. Every active byte at index i must win against all alternatives at position i−1, breaking ties in favor of the smallest index. The same bytes feed the embedding lookup and the public hash. Causal attention excludes future positions.

## Validation scope

The JavaScript and NumPy decoders each checked all 9,984 scores including padded positions. Only 6,144 scores correspond to the 48 output decisions. The gate checker tested ten changed wires per case, and the Cairo planner tested a changed public output and corrupted proof. This prototype has no independent soundness audit.

Run `python3 lengths.py` for the lightweight reference encoding check over all 65,536 length pairs. This is separate from checking STARKs. After a full proving build, use `python3 attacks.py` for invalid input tests and `python3 edges.py` with NumPy for the 1+39 and 39+1 boundary witnesses. These two witnesses check the circuit and preprocessing commitment only.
## Reproduction

Use a fresh extraction for each workflow. Check SHA256SUMS first.

- Run `python3 registry.py` for both live registry checks. The command exits with status 1 if either fact is unregistered, which would indicate a failed registry check. You may supply a trusted Sepolia RPC URL as the first argument. No wallet is needed.
- Run `bash verify.sh` with Linux, Git, Python 3, GNU coreutils and Scarb 2.22.0 to check each proof locally and reject two altered versions. The script downloads the pinned Cairo verifier. Its caller changes the job ID, not the fact.
- On a large Linux host with Rustup, curl and build tools, run `bash rebuild.sh` to reconstruct the preprocessing commitment and scores or `bash rebuild.sh --prove` to generate fresh proofs too. Provision at least 256 GiB RAM. Allow extra memory for compilation and the OS.
- Use Node 22+ and Python with NumPy for the optional decoder checks below. The underlying remote commands were tested individually. The combined build and verifier wrappers have not been retested on a clean server.

```bash
set -e
for d in case0 case1; do
  (cd "$d"
   cp -R ../pkg/{ds-final,model,anchor-mainnet.json,decoder.cjs,check_scores.mjs,compare.py,plan.py} .
   python3 -B plan.py
   node check_scores.mjs
   python3 -B compare.py)
done
```

## Scalable · 32 output characters · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,695,536 | 0.397594 | [Voyager](https://sepolia.voyager.online/tx/0x7d5a84dea132a1af191fdbed256116938930cf12f20f17b09fb9296af4099c1) |
| 2 · step | 19,695,539 | 0.662422 | [Voyager](https://sepolia.voyager.online/tx/0x5b29caff72c6b3ae1fbc60ef7d03baa8d105c9cd43cacf97da79ac3c3a39265) |
| 3 · step | 19,695,541 | 5.279594 | [Voyager](https://sepolia.voyager.online/tx/0x12de21352df961bf0dd62b40a8099ab8b429b7dda3668e52c4edbabaf9982e) |
| 4 · step | 19,695,544 | 0.439978 | [Voyager](https://sepolia.voyager.online/tx/0xc70e9a41df04e524ef681bcca01ecb62e3584aa571cc43a543bc9f87b461da) |
| 5 · step | 19,695,546 | 13.263242 | [Voyager](https://sepolia.voyager.online/tx/0x6788ce69465c9d8e673baa2a276ae6928c5c40e6a5a2f6cfd1c89c879956955) |
| 6 · step | 19,695,549 | 1.355213 | [Voyager](https://sepolia.voyager.online/tx/0x7577acd2c80d1f892fb41d1ce14d73d6e70d9e9dbd509bde6b3e9fb6e829b49) |
| 7 · step | 19,695,551 | 1.355213 | [Voyager](https://sepolia.voyager.online/tx/0x3397775d0462ccef76aeffea985b2441848946b851c59a6bf029da8d8b93f5e) |
| 8 · step | 19,695,554 | 1.355213 | [Voyager](https://sepolia.voyager.online/tx/0x64e96d26460af632b0f4cacb45da88a2e0324328a3270cf2597a46c4a1382af) |
| 9 · step | 19,695,557 | 1.355213 | [Voyager](https://sepolia.voyager.online/tx/0x3369750c707dd67cd0bf0a2a3e267a57783a34476b8377bafaf7bc5304f76df) |
| 10 · step | 19,695,559 | 3.583767 | [Voyager](https://sepolia.voyager.online/tx/0x6d14295f525593fb7e44683fd086b66c903bcf4674510bb47979346eca9913c) |
| 11 · step | 19,695,562 | 3.417498 | [Voyager](https://sepolia.voyager.online/tx/0x6c94f2cae87f62195362f6f4b2a1190657405dcd28dec9ab08afa4bb2a2e12c) |
| 12 · step | 19,695,564 | 3.178243 | [Voyager](https://sepolia.voyager.online/tx/0x3220375075d4e6258fbe81c66ac3985a7e5779a9ca487f190aaca37b9f902dc) |
| 13 · step | 19,695,566 | 3.005042 | [Voyager](https://sepolia.voyager.online/tx/0x7f57304f8162afd07672f7a1f28b8a108284cc274d3eeaf06d05461ffcaec9b) |
| 14 · step | 19,695,569 | 2.752577 | [Voyager](https://sepolia.voyager.online/tx/0x44068b166a61a22967dd1b8ba3004c1e3e7c9b9e8185f1f66678095970b506e) |
| 15 · step | 19,695,571 | 2.579376 | [Voyager](https://sepolia.voyager.online/tx/0x35a15ed20b5e1f2c38c271c80bb3ec794bc26b211956b0b08f8c3b87a717e2d) |
| 16 · step | 19,695,573 | 2.156706 | [Voyager](https://sepolia.voyager.online/tx/0x382c0aace78db930c7464ca373114509527315038f74fde9369dde71ca78ec) |
| 17 · step | 19,695,575 | 1.045068 | [Voyager](https://sepolia.voyager.online/tx/0x52a41c55bfb65f727901b3abb9ff5659eeb66af013550dc5ee0d64fc6287237) |
| 18 · step | 19,695,577 | 0.245217 | [Voyager](https://sepolia.voyager.online/tx/0x33fbac749930415d8e4bf30bb620e54149074e010203fa90ed53374e594389e) |
| 19 · step | 19,695,580 | 0.213339 | [Voyager](https://sepolia.voyager.online/tx/0x4c88bc25caf5461a51af0cd2e1163a92dad240f0d7df8cb3c91e8d0fddffef2) |

## Scalable · 16 output characters · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,695,587 | 0.397594 | [Voyager](https://sepolia.voyager.online/tx/0x6e4021c2bf55677d23c3f77f165461bd8da2c1063cf7d1663fe5fa9f382b04d) |
| 2 · step | 19,695,589 | 0.662422 | [Voyager](https://sepolia.voyager.online/tx/0x4fb714ae496bfe14cac676b86d78af17bd8122bd937b8a717aa493abecef43f) |
| 3 · step | 19,695,591 | 5.279594 | [Voyager](https://sepolia.voyager.online/tx/0x70b741e5e58a0e1378188a663c6f1aadbedb1011f7a03494110435a31022c28) |
| 4 · step | 19,695,593 | 0.439978 | [Voyager](https://sepolia.voyager.online/tx/0x60875689f4637571ac451ccc60db7408145b26e325e884edadbe46225fb9e51) |
| 5 · step | 19,695,597 | 13.262465 | [Voyager](https://sepolia.voyager.online/tx/0x19f1ab66fdffd86f35646d5fef3bee7a38948e4e1ee221a02a069f1883a12a0) |
| 6 · step | 19,695,600 | 1.349755 | [Voyager](https://sepolia.voyager.online/tx/0x73c94a02069b90104d16d6ce239b66a972c97b8efac971441ab49e44e5af743) |
| 7 · step | 19,695,604 | 1.349755 | [Voyager](https://sepolia.voyager.online/tx/0x7dcd7892744539553f0e64e19593e5df9e6b84d9c0fda0ebe64b240f0515667) |
| 8 · step | 19,695,607 | 1.349755 | [Voyager](https://sepolia.voyager.online/tx/0x5929c4253ac128634c479de9bee77845fa0f63b78ebc1d3448cca366c4db76b) |
| 9 · step | 19,695,609 | 1.349755 | [Voyager](https://sepolia.voyager.online/tx/0x428365305616fa7754d81a7fb1a050d214b0ae4ab774fce98920ba7ba5cbfe3) |
| 10 · step | 19,695,613 | 3.577531 | [Voyager](https://sepolia.voyager.online/tx/0x12f6621c5dc8971197ec3439fa37c3cbb2bb92a3b4366f23aa0a854093be6fe) |
| 11 · step | 19,695,617 | 3.411262 | [Voyager](https://sepolia.voyager.online/tx/0x3f8dbac67312ef06ec23c3f5c90811e0f60cc2ea96874a7a5af6c2e70a24698) |
| 12 · step | 19,695,620 | 3.172785 | [Voyager](https://sepolia.voyager.online/tx/0x4308b8a92d90d5e1d1c2312a40da679e2de69a9140cddc82a657e867b5f6a4e) |
| 13 · step | 19,695,622 | 2.998807 | [Voyager](https://sepolia.voyager.online/tx/0x15648b82428208a2f69bfe0de3093aacadd62f3285f388f025a4c99a5c381fb) |
| 14 · step | 19,695,625 | 2.747118 | [Voyager](https://sepolia.voyager.online/tx/0x5cd270b7035d5ade2fd02a7a45bed5eece44736524fd7fbfbd7b7d8b3ea85e0) |
| 15 · step | 19,695,627 | 2.512905 | [Voyager](https://sepolia.voyager.online/tx/0x67596f09dc25842e88c388c852cf8ad7e5e001d76e6e7ad760cc0c888553307) |
| 16 · step | 19,695,629 | 2.153579 | [Voyager](https://sepolia.voyager.online/tx/0x2fe9db75b2c0e8e24dae826eb79a8845086e3af8b5d335bd8344cbfbc054b81) |
| 17 · step | 19,695,631 | 0.986188 | [Voyager](https://sepolia.voyager.online/tx/0x79ad96c161691c7200edd9ad453c47bba7e35eb1b43f7c3c14f3142d4a704f9) |
| 18 · step | 19,695,633 | 0.245596 | [Voyager](https://sepolia.voyager.online/tx/0xfc41e4f0fb736f9261f8a6fa352edb8f73aa64e9f4810a10faa4e31caf5f84) |
| 19 · step | 19,695,635 | 0.213339 | [Voyager](https://sepolia.voyager.online/tx/0xe39c520b48f1bdcdc5886623ce85de957ff9dd85e6307738a1c5a2460659ef) |
