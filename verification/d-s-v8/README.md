# D-S V8 · Variable-length inference

[Download all three proofs and source code](DS-Native-AIR-v8.zip) · ZIP SHA-256 `178fc9caaf86da1a7de01d34f6ccd58989f55a7e57ae1ed43afddb1f3335ce66`

[Read the Rust circuit](pkg/src/main.rs) · [Check the public statement](pkg/plan.py) · [Registry check](registry.py)

Extract the archive before running the commands below.

One Stwo circuit accepts nonempty ASCII prompts and continuations up to **24 bytes combined**. Each statement fixes its requested number of greedy predictions. It does not prove a stop condition. The model and maximum capacity are fixed.

| Case | Prompt | Output | Lengths | Proving run | Estimated test STRK |
|---|---|---|---|---:|---:|
| 0 | `T` | `h` | 1 + 1 | 0:38.98 | 92.305234 |
| 1 | `Scalable` | ` Transparent ARg` | 8 + 16 | 0:43.85 | 93.943213 |
| 2 | `Zero knowledge` | ` extra` | 14 + 6 | 0:42.11 | 92.334055 |

Case 1 and case 2 outputs start with a space. Elapsed times (minutes:seconds) include witness generation, circuit checks and proving on a remote EPYC 7402. This fixed-capacity implementation computes all 23 positions even when a short prompt requires fewer. Timing excludes compilation, simulation and network fees.

## Starknet Sepolia

The [verifier](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55) accepted all three simulations with account validation and fee charging skipped. Separate job salts 825417, 825418 and 825419 keep the sessions distinct.

- T · [final receipt](https://sepolia.voyager.online/tx/0x6e7084036100464941dceea8a96750dcd6c13840cebdf0724b00e5e6922cc68) · block 19,694,678 · 92.330471730073230752 test STRK · [all receipts](case0/sepolia.json)

- Scalable · [final receipt](https://sepolia.voyager.online/tx/0x2ea3f044a3bee2059f776ded88535c554bc93d1a003afc3a8d006996fa9f080) · block 19,694,734 · 93.967652221994658912 test STRK · [all receipts](case1/sepolia.json)

- Zero knowledge · [final receipt](https://sepolia.voyager.online/tx/0x3006ee28e46e35970648a521a2c890382d91e9d99b84430aa416b29183d0570) · block 19,694,782 · 91.91868401529729312 test STRK · [all receipts](case2/sepolia.json)

All 54 transactions succeeded for 278.216807967365182784 test STRK. A second RPC confirmed all calldata and receipts, three FactRegistered events and three registry records.

## Public statement

Circuit identifier `99f7632e1cda651b555d9091dc7ca0821e36a45ae8b08b83f9966d77f8c816d6`. The D-S SHA-256 digest over manifest, weights, scales and tables in order is `8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1`. Rebuild the circuit to check the model binding. The contract does not read mainnet weights.

Each claim.bin is 26 bytes. The first two bytes encode prompt length p and output length n. Then come p prompt bytes, n predicted bytes and 24−p−n zero bytes. BLAKE2s hashes DSV8, the model digest and claim.bin with each byte expanded to one little-endian u32. A split change therefore changes the statement even if the concatenated text stays the same.

- T · digest `1e9d4fa161c3c8b1e0b59016d788b5ca6edec4f0068f136c9b8964b5470fa7e7` · fact `0x596fdd2680b15e4d4f5b82f1c09dfc5f726d16c4b645fc853f19a7a8d9d86ff`

- Scalable · digest `59062f503fe84aab8e398f128036eec85225b8cc2459deddccd0714fa0f691b7` · fact `0xdaffed00f09aaf721f53e8759d4ae9b6836d1d24ca5ad19154913b3d1cbc35`

- Zero knowledge · digest `0efa97fab494e521b10f85020ddd32480dd1175d6b8fd2740b199ba483611433` · fact `0x1795d3e25925b2a9e46f1eb85f530aee34556275e89189e73018e714b77c73f`

The circuit enforces positive lengths and bounds the sum. Two constrained one-hot selectors produce a mask for the interval [p,p+n). Padding must be zero. Every active byte at index i must win against all alternatives at position i−1, breaking ties in favor of the smallest index. The same bytes feed the embedding lookup and the public hash. Causal attention excludes future positions.

## Validation scope

The JavaScript and NumPy decoders each checked all 8,832 scores including padded positions. Only 2,944 scores correspond to the 23 output decisions. The gate checker tested ten changed wires per case, and the Cairo planner tested a changed public output and corrupted proof. This prototype has no independent soundness audit.

Run `python3 lengths.py` for the lightweight reference encoding check over all 65,536 length pairs. This is separate from checking STARKs. After a full proving build, use `python3 attacks.py` for invalid input tests and `python3 edges.py` with NumPy for the 1+23 and 23+1 boundary witnesses. These two witnesses check the circuit and preprocessing commitment only.
## Reproduction

Use a fresh extraction for each workflow. Check SHA256SUMS first.

- Run `python3 registry.py` for the three live registry checks. You may supply a trusted Sepolia RPC URL as the first argument. No wallet is needed.
- Run `bash verify.sh` with Linux, Git, Python 3, GNU coreutils and Scarb 2.22.0 to check each proof locally and reject two altered versions. The script downloads the pinned Cairo verifier. Its caller changes the job ID, not the fact.
- On a large Linux host with Rustup, curl and build tools, run `bash rebuild.sh` to reconstruct the preprocessing commitment and scores or `bash rebuild.sh --prove` to generate fresh proofs too. Provision at least 64 GiB RAM. Allow extra memory for compilation and the OS.
- Use Node 22+ and Python with NumPy for the optional decoder checks below. The underlying remote commands were tested individually. The combined build and verifier wrappers have not been retested on a clean server.

```bash
set -e
for d in case0 case1 case2; do
  (cd "$d"
   cp -R ../pkg/{ds-final,model,anchor-mainnet.json,decoder.cjs,check_scores.mjs,compare.py,plan.py} .
   python3 -B plan.py
   node check_scores.mjs
   python3 -B compare.py)
done
```

## T · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,694,630 | 0.408514 | [Voyager](https://sepolia.voyager.online/tx/0x120de73d7383aaddbd8955e0cc7662c6c8915bd5615fa2a42df8f7ad3bb11d1) |
| 2 · step | 19,694,633 | 0.679817 | [Voyager](https://sepolia.voyager.online/tx/0x7494d7569cda5f6402cbe3e93e56e4c6e751150fda2ed21f73fee7c7ad3808d) |
| 3 · step | 19,694,638 | 5.417412 | [Voyager](https://sepolia.voyager.online/tx/0x5b01ea4828708d948fd7ed69425701e96801ff1b78b92acb70b04aa68c8e6c6) |
| 4 · step | 19,694,641 | 0.457612 | [Voyager](https://sepolia.voyager.online/tx/0x7131c99b8781529c42adabb198f627e3425cd8e4ea7dd5e70b3580e7985c359) |
| 5 · step | 19,694,643 | 13.974075 | [Voyager](https://sepolia.voyager.online/tx/0x2806c643bfbd60854604076fa62b55fe5ebe1dd255a1751ea96a7f7efda80bb) |
| 6 · step | 19,694,647 | 13.255651 | [Voyager](https://sepolia.voyager.online/tx/0x676c8d61e3e58f371d75ce34cfa5b3073ca5e96c9adee828e032388fc2e57e0) |
| 7 · step | 19,694,651 | 2.293242 | [Voyager](https://sepolia.voyager.online/tx/0x79866de412de23583e031b30c322bb3751f69d2ac21c3d6d5043bfd4d38c326) |
| 8 · step | 19,694,654 | 2.293242 | [Voyager](https://sepolia.voyager.online/tx/0x45baf41ed3e2d619c8fc1944a544e187e4fe6325bc5fe60692bdd0a9afc54ab) |
| 9 · step | 19,694,657 | 2.293242 | [Voyager](https://sepolia.voyager.online/tx/0x5fd6f61a23001ebde5939771c147cd66245947ae8da7e52467c22cc638e30e1) |
| 10 · step | 19,694,659 | 2.293242 | [Voyager](https://sepolia.voyager.online/tx/0x268cabe76aa5fd832693f16ffb449695461d5ab79c76baddc9d773950157e3f) |
| 11 · step | 19,694,661 | 11.771741 | [Voyager](https://sepolia.voyager.online/tx/0x2c42054a31abd99fc14f8129f1e5138cc3dfad288e415358db216375801cffa) |
| 12 · step | 19,694,663 | 11.069235 | [Voyager](https://sepolia.voyager.online/tx/0x3a5cf04865bbc16031d6e24662897e2be9c2b9512832112b243d1bd2217b022) |
| 13 · step | 19,694,666 | 10.592818 | [Voyager](https://sepolia.voyager.online/tx/0x2eeb294ed113323e31d36627e1e35169d36856db77f7ddb4546b1c636114ddc) |
| 14 · step | 19,694,668 | 9.272327 | [Voyager](https://sepolia.voyager.online/tx/0x5ef41f61cad97bb8cedd60a49a25d3f71ea1cd82ca356a97677823fefdfa694) |
| 15 · step | 19,694,670 | 5.183531 | [Voyager](https://sepolia.voyager.online/tx/0x6ab2271bd5144f33ce6b25021408df29d7c96c64a4b1e8cefb8e8b196d79733) |
| 16 · step | 19,694,672 | 0.660424 | [Voyager](https://sepolia.voyager.online/tx/0x23be4f169b832354eb43f1bb4535a2228f9183a52b1eae05bd1bfa9b72146bb) |
| 17 · step | 19,694,675 | 0.194451 | [Voyager](https://sepolia.voyager.online/tx/0x67232c90cda8aeb70aa7ec93e76b437607852ff067f9c69c2b29f1931b73c20) |
| 18 · step | 19,694,678 | 0.219894 | [Voyager](https://sepolia.voyager.online/tx/0x6e7084036100464941dceea8a96750dcd6c13840cebdf0724b00e5e6922cc68) |

## Scalable · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,694,684 | 0.408514 | [Voyager](https://sepolia.voyager.online/tx/0x46cb2d7bd2ace971d673b8befa8928669fb243a112ad47366296a796561daad) |
| 2 · step | 19,694,687 | 0.679817 | [Voyager](https://sepolia.voyager.online/tx/0x5164c223f42c2fc9ecc29fce882197570b3334e5d96d649b42ce95f77e536f2) |
| 3 · step | 19,694,689 | 5.417412 | [Voyager](https://sepolia.voyager.online/tx/0x552693f66222e82cc93a85f7fa97d4c63a63aa2cd72a1bf0c05603bd7364344) |
| 4 · step | 19,694,692 | 0.457612 | [Voyager](https://sepolia.voyager.online/tx/0x42b339c3282de9b34714ff87f00adc6a74681459ee7f97ee4333675bc6a58e9) |
| 5 · step | 19,694,696 | 13.974873 | [Voyager](https://sepolia.voyager.online/tx/0x4be44143f9735713f3818d5aaa826e1e382287bc2d2e240348a59c67331fe8d) |
| 6 · step | 19,694,699 | 13.255651 | [Voyager](https://sepolia.voyager.online/tx/0x44a044ab4599c1c6f55d81eef4b98ff0bc82417c07728c5ed7274974a7d6c89) |
| 7 · step | 19,694,702 | 2.337495 | [Voyager](https://sepolia.voyager.online/tx/0x12851687e494c0dfaba160dfb7bcb8fef74763078c13b7786ab3830725aa8db) |
| 8 · step | 19,694,704 | 2.337495 | [Voyager](https://sepolia.voyager.online/tx/0x2313e496184be78d86e8cbaf5b9ed030546ecf260d2fc835f3c338e8c28f0a6) |
| 9 · step | 19,694,706 | 2.337495 | [Voyager](https://sepolia.voyager.online/tx/0x5636a3d0efd2ca72cad166c26574495c5a34f1f2369ae4da4570de857653706) |
| 10 · step | 19,694,710 | 2.337495 | [Voyager](https://sepolia.voyager.online/tx/0x27a1314a0929ece1c85a410eef95c8c77edbfd58f0afeda445df303a46db892) |
| 11 · step | 19,694,713 | 11.815994 | [Voyager](https://sepolia.voyager.online/tx/0x34b0b40081a7df1e7f75a6bf46eafa06c72c370dbc45e175efacd638edb0778) |
| 12 · step | 19,694,717 | 11.113488 | [Voyager](https://sepolia.voyager.online/tx/0x766b438935d80fc018d905b4d41baa84145c75fe10d9efaebc807abf0bd14dc) |
| 13 · step | 19,694,720 | 10.636273 | [Voyager](https://sepolia.voyager.online/tx/0x6f5da65e1b1170c139bee2c81744f64cb7e98f87debfce52e77fc4a59fc3523) |
| 14 · step | 19,694,724 | 9.581537 | [Voyager](https://sepolia.voyager.online/tx/0x3ee29a421fd8f969934afa8fc9d1683adcdc825b817090b78084ad346fed79d) |
| 15 · step | 19,694,727 | 6.200855 | [Voyager](https://sepolia.voyager.online/tx/0x28638c3cca14b7e84a405b3fa9334a607a4f61f2e12b855a4448b36d8bb7e2d) |
| 16 · step | 19,694,729 | 0.661299 | [Voyager](https://sepolia.voyager.online/tx/0x70a591e6f4aca71753d1c4e61cb3dac409b9a4aee21e6245bea793e78be6132) |
| 17 · step | 19,694,731 | 0.194451 | [Voyager](https://sepolia.voyager.online/tx/0x72c05b5a77f787a211bd1da485c8492505eca0a77f5828cf672ba848237ed79) |
| 18 · step | 19,694,734 | 0.219894 | [Voyager](https://sepolia.voyager.online/tx/0x2ea3f044a3bee2059f776ded88535c554bc93d1a003afc3a8d006996fa9f080) |

## Zero knowledge · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,694,740 | 0.408514 | [Voyager](https://sepolia.voyager.online/tx/0x38e0abc037fa28afadf5a626ec0f948a5ab203965cac3ebd1ab3e622f3259a4) |
| 2 · step | 19,694,743 | 0.679817 | [Voyager](https://sepolia.voyager.online/tx/0x7f5c565efd2daa8c5a591252fc5dba5bed9d88d5eb3a5a32f85ed80bd3b964b) |
| 3 · step | 19,694,746 | 5.417412 | [Voyager](https://sepolia.voyager.online/tx/0x3b51da2f0c063c6376077d34756d48941d8b98bea03b74c713ef61b089c3e00) |
| 4 · step | 19,694,749 | 0.457612 | [Voyager](https://sepolia.voyager.online/tx/0xc7a27a75ef68b5666e2b27e42eac1375080c56abe0ab6075a9c2af435b236a) |
| 5 · step | 19,694,751 | 13.974873 | [Voyager](https://sepolia.voyager.online/tx/0x5fb3739e59d5dd01005eb059d1dbeb6e74bdfece20d0e99d608a90add2f6572) |
| 6 · step | 19,694,754 | 13.229193 | [Voyager](https://sepolia.voyager.online/tx/0x1e32d20e8b6904904c783622748f684d90c134c5786dc3aeb7b199e59b1f303) |
| 7 · step | 19,694,757 | 2.291463 | [Voyager](https://sepolia.voyager.online/tx/0x5e20feea4bf2ddb27504d30f09653746e0abe114eb8906cffd6f35af2bc45f2) |
| 8 · step | 19,694,761 | 2.286890 | [Voyager](https://sepolia.voyager.online/tx/0x2fba3f78328c3728d1dcec3c5a0daace33627af6133c845eeb13f4e8914c452) |
| 9 · step | 19,694,764 | 2.284607 | [Voyager](https://sepolia.voyager.online/tx/0x5aee363426ace7c3a9a34cd72fb9c24f8fa0b12684bf0eacde2e3c3a6a33b9) |
| 10 · step | 19,694,766 | 2.282325 | [Voyager](https://sepolia.voyager.online/tx/0x3df6cda287054e2d8150a6650c73c0b397ca7f328b544117ac869c765666e45) |
| 11 · step | 19,694,768 | 11.702719 | [Voyager](https://sepolia.voyager.online/tx/0x5fef61b21211a6347a7807cb88d55ccf40055d060a97171c8200737de7a6c3b) |
| 12 · step | 19,694,770 | 10.991562 | [Voyager](https://sepolia.voyager.online/tx/0x5dba29388d04dff23493cc9142d5e156988f920e8f8ad84ddb9649310101ed4) |
| 13 · step | 19,694,772 | 10.511279 | [Voyager](https://sepolia.voyager.online/tx/0x2c111af22283f7401c1895830e8d650ff3291b80604c2a265144965fb5b5154) |
| 14 · step | 19,694,774 | 9.330124 | [Voyager](https://sepolia.voyager.online/tx/0x6d7719b2afa7cd20f4ae9c49f83b155515f7d02f0b2709b4d1de6ae937f48f0) |
| 15 · step | 19,694,776 | 5.006977 | [Voyager](https://sepolia.voyager.online/tx/0x52e3067f2a9ce4b45fc2e97e891a6547377de32023b6674c8ff3a090cdbcf0e) |
| 16 · step | 19,694,778 | 0.653434 | [Voyager](https://sepolia.voyager.online/tx/0x53de30a4a2035c341fe5d67b48a176b3fb2601eaf4248cc7a93164af11d8e65) |
| 17 · step | 19,694,780 | 0.192387 | [Voyager](https://sepolia.voyager.online/tx/0x15eabb5d4137fca01787ab2730f51f3076a47492fc733f8e045b43778286615) |
| 18 · step | 19,694,782 | 0.217494 | [Voyager](https://sepolia.voyager.online/tx/0x3006ee28e46e35970648a521a2c890382d91e9d99b84430aa416b29183d0570) |
