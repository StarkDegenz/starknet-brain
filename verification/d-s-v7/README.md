# D-S V7 · Three prompts, one Stwo circuit

[Download all three proofs and source code](DS-Native-AIR-v7.zip) · ZIP SHA-256 `1638367498290d01bfdde1c28cc755c04dd6bfb430efa9c20400da21b2067379`

Extract the archive before running the commands below.

The same circuit checks 8 ASCII input bytes and 16 greedy output bytes under a fixed D-S model. It processes 23 positions, including 7 prefix positions. Each proof has a separate public digest and fact. There is no aggregation across prompts.

| Directory | Prompt | Continuation | Proving run | Simulated test STRK |
|---|---|---|---:|---:|
| case0 | `Scalable` | ` Transparent ARg` | 31.93 s | 92.256477 |
| case1 | `Abstract` | `ion (i) in Figur` | 31.71 s | 92.343462 |
| case2 | `Security` | ` (CI) statements` | 32.84 s | 92.944906 |

The first and third continuations begin with a space. Each claim.bin contains exactly 24 bytes. Times include construction and gate checks on a remote Xeon Platinum 8273CL. They exclude compilation and network fees. They are not inference latency or a comparison to GPU serving.

## Starknet Sepolia

The [verifier](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55) accepted all three simulated sequences of 18 calls. The simulations skipped account validation and fee charging. For the three sessions, start used the distinct salts 725417, 725418 and 725419 in case order. Each job ID is Poseidon over the caller and salt. Only the session identifiers for cases 1 and 2 changed after preflight. The proof bytes and facts stayed identical. The combined estimate was 277.544845 test STRK.

- Scalable · [final receipt](https://sepolia.voyager.online/tx/0x14b3c70a08f3e0e82f86fd9f5bf748fee660e696d595b7ee7d1c6a8f7aff317) · block 19,694,082 · 92.281671390845489008 test STRK · [all receipts](case0/sepolia.json)

- Abstract · [final receipt](https://sepolia.voyager.online/tx/0x6ae63686d632bb0be5e0627da7ccc7bcf1c84e4517e6a783fd30ec3b89fcb97) · block 19,694,166 · 92.368655994767712176 test STRK · [all receipts](case1/sepolia.json)

- Security · [final receipt](https://sepolia.voyager.online/tx/0x34baebd6aa70fd4b1d8d2931e731328cdd219320ed57efeea060bf292372ba4) · block 19,694,210 · 92.970897346812196048 test STRK · [all receipts](case2/sepolia.json)

All 54 transactions succeeded for 277.621224732425397232 test STRK. A second RPC confirmed all calldata and receipts, three FactRegistered events and three registry records.

## Public inputs and checks

Circuit identifier `6af26522b361884090568675512503844ace17a596c1818f0160d87483ecfb6d`. Model SHA-256 `8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1` over manifest, weights, scales and tables in that order. The public BLAKE2s digest encodes each byte of DSV7, each byte of the model digest, 8, the 8 prompt bytes, 16 and the 16 output bytes as separate little-endian u32 words.

- Scalable · digest `bb2319c52bbdb6fffb0d0e4d9b4757582d2c108dcfcf0edff8a88b43005a3e13` · fact `0x6c40fd624189ae7106a73d7b7e3e251ae48fca0e5eec959ec692c8f86f085f6`

- Abstract · digest `fdc1b51f6023bf91315ad71b1f1b939bf9d5f08d450e509e64e87527d745a1ef` · fact `0x492d32311bd80e16a0d5b9880de81c97d9f3e2e27a37ac08774258dbb7378ce`

- Security · digest `554074806a96de4d99617e6c8126ba30ae4588297ba85867c0cdd1ce9fd53f05` · fact `0x74aac796ae6edb053a8008b7a097744b5d63077a6f913388ecb91ca3e459fb1`

The model is fixed in the circuit. Rebuild the circuit to check the binding to the model files. The verifier does not read mainnet. Input and output bytes are witnesses. Binary selectors choose token embeddings and lookup values. Range checks constrain normalization, rounded division and clipping. Attention takes the earlier keys and values directly from the QKV wires. The winning score must beat every lower index and equal or beat every higher index. The winning byte is reused for feedback and hashing. No prompt or claimed continuation is compiled into the Rust builder.

Each case matched all 2,944 scores in the JavaScript decoder and NumPy reference. The gate checker rejected seven individual wire changes per case. The Cairo planner rejected changes to the public output and proof per case. This is experimental and unaudited. The tests cover these three examples, not all ASCII inputs, variable lengths, new models or training.

## Reproduction

Use a fresh extraction for each workflow. Check SHA256SUMS first.

- Run `python3 registry.py` for the three live registry checks. You may supply a trusted Sepolia RPC URL as the first argument. No wallet is needed.
- Run `bash verify.sh` with Linux, Git, Python 3, GNU coreutils and Scarb 2.22.0 to check each proof locally and reject two altered versions. The script downloads the pinned Cairo verifier. Its caller changes the job ID, not the fact.
- On a large Linux host with Rustup, curl and build tools, run `bash rebuild.sh` to reconstruct the preprocessing commitment and scores or `bash rebuild.sh --prove` to generate fresh proofs too. The prover peaked near 44 GiB RSS. Allow extra memory for compilation and the OS.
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

## Scalable · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,694,032 | 0.407819 | [Voyager](https://sepolia.voyager.online/tx/0x25217ed580d918e6b22ce18e4762b4beabc3e2a9cb802e87f246343d4a4ad2) |
| 2 · step | 19,694,035 | 0.678660 | [Voyager](https://sepolia.voyager.online/tx/0x6c55ecdcae0eda7aa9590f3b274444b7f5585d9a33996be49581f0583f65988) |
| 3 · step | 19,694,037 | 5.408190 | [Voyager](https://sepolia.voyager.online/tx/0x65b6c78d72b7fbd9b8815fdcf03bee7fb9550182f9e14a907b02294fcda38b8) |
| 4 · step | 19,694,040 | 0.456833 | [Voyager](https://sepolia.voyager.online/tx/0x55cf7e8ba4b27213b171cf202fcbc95edf78c8debe8e81833488545e08a1e28) |
| 5 · step | 19,694,043 | 13.951882 | [Voyager](https://sepolia.voyager.online/tx/0x3fd8e548807920a9b93a0ac51dfb909884dec56796a2edf1e4d167925667f4b) |
| 6 · step | 19,694,049 | 13.233088 | [Voyager](https://sepolia.voyager.online/tx/0x6e690f78c929ab5bf3b9542b3c19d5c1f54c29212d9a0ac4baf713a9f6d29a9) |
| 7 · step | 19,694,051 | 2.286539 | [Voyager](https://sepolia.voyager.online/tx/0x4dbc1c8c436ee9e90a75b2bd2ff1ac3c7b610bcf1f7243efbb2ca40d0ee9b0e) |
| 8 · step | 19,694,053 | 2.286539 | [Voyager](https://sepolia.voyager.online/tx/0x369a883ebab5b058a03cdcc3dbe9bc908e95826be87171a7bdee7ac7c056bc3) |
| 9 · step | 19,694,055 | 2.286539 | [Voyager](https://sepolia.voyager.online/tx/0x2da81eb24d0c5de07860fe8762e03396e1d0a249568ca78afb5139aeb0424bb) |
| 10 · step | 19,694,059 | 2.286539 | [Voyager](https://sepolia.voyager.online/tx/0x69507f3b858656638397bf922274f66c13682da21b6b7d509151add915292f2) |
| 11 · step | 19,694,063 | 11.748904 | [Voyager](https://sepolia.voyager.online/tx/0x2d6e0595402295dedc489dd9faac5b90e43d72bb6f39335526f0d0095f9ff57) |
| 12 · step | 19,694,065 | 11.047594 | [Voyager](https://sepolia.voyager.online/tx/0x3b03d10d1a9b4631ad2ce22b165b69ffaf4bf52d5daffb080ea3dc2a604623c) |
| 13 · step | 19,694,067 | 10.571987 | [Voyager](https://sepolia.voyager.online/tx/0x297593960966e68ee0f2eb9726e1320ebbf90c80c6ad4544b57796e6734d040) |
| 14 · step | 19,694,070 | 9.387897 | [Voyager](https://sepolia.voyager.online/tx/0x41bf9a646f2026f60161ae4f9dbc321846ddcd8c1cb017ad1b47cb09f4ae034) |
| 15 · step | 19,694,073 | 5.169721 | [Voyager](https://sepolia.voyager.online/tx/0x30138c4195091970ce05fac7a5d25d0a46ed8d7a28e1f17c9574cfe001b04ba) |
| 16 · step | 19,694,076 | 0.659300 | [Voyager](https://sepolia.voyager.online/tx/0x7292bed51f2af5aa121e3d94bcd28e1bb8cfb9a4f69366d1fe7063f85c2aafe) |
| 17 · step | 19,694,079 | 0.194120 | [Voyager](https://sepolia.voyager.online/tx/0x78ea11a02e270d92401c6c2c8d939edb513918a81cb439f041cd6b9d21d389e) |
| 18 · step | 19,694,082 | 0.219520 | [Voyager](https://sepolia.voyager.online/tx/0x14b3c70a08f3e0e82f86fd9f5bf748fee660e696d595b7ee7d1c6a8f7aff317) |

## Abstract · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,694,124 | 0.407819 | [Voyager](https://sepolia.voyager.online/tx/0x53861b792e75c97a288e32f1fe23ec8d5987fb5c7bf11175536e108f7851c90) |
| 2 · step | 19,694,126 | 0.678660 | [Voyager](https://sepolia.voyager.online/tx/0x690b482a48c0d10b6ea38405a0f28eb814b26ff6285a6df8d3d194b050e9043) |
| 3 · step | 19,694,129 | 5.408190 | [Voyager](https://sepolia.voyager.online/tx/0x459e5bf498b515f748fb3f77894744a32d0422a99953bc15a4042294d4432ce) |
| 4 · step | 19,694,132 | 0.456833 | [Voyager](https://sepolia.voyager.online/tx/0x67ec7a6b475d5b469063939aeb7431a1ad3c4cbde2ad592b5f479102a955ff) |
| 5 · step | 19,694,134 | 13.951085 | [Voyager](https://sepolia.voyager.online/tx/0x7b2136cba58b36aabddb435c068d152ba28272c562f7b0697ea29fad48d92a5) |
| 6 · step | 19,694,137 | 13.233088 | [Voyager](https://sepolia.voyager.online/tx/0x2c3a7996cefa1454839166ac9b699421394d2a1807258cd0b8cee8a63a90cf) |
| 7 · step | 19,694,139 | 2.296736 | [Voyager](https://sepolia.voyager.online/tx/0x6cb7258e09226bff3ab3d55f8a8d05e45dc29414dff7d9a07b3119b9cf47817) |
| 8 · step | 19,694,142 | 2.296736 | [Voyager](https://sepolia.voyager.online/tx/0x310e531f3cd062bed290242e00e65b0a71aa09c6576d287f82fbd5ae9ce6b09) |
| 9 · step | 19,694,144 | 2.296736 | [Voyager](https://sepolia.voyager.online/tx/0x4c8943f6c7c53ddaaed9e5b27f6b9a1bfe8e83537388da380e517fbe8fb1f76) |
| 10 · step | 19,694,146 | 2.296736 | [Voyager](https://sepolia.voyager.online/tx/0x257af69ae0ad556fc978a1a898a2163199ec2ddea4382fcf08d3c21eafc3513) |
| 11 · step | 19,694,148 | 11.759100 | [Voyager](https://sepolia.voyager.online/tx/0x36dbbbc5eb2d938d213d222f80eccfcc8bfb134dc512259b03670db47a0cac7) |
| 12 · step | 19,694,150 | 11.058587 | [Voyager](https://sepolia.voyager.online/tx/0x59e770b755fffec77bba0d286dbc74da34ef9a6fb12c44a4b81e23f1926738) |
| 13 · step | 19,694,153 | 10.582184 | [Voyager](https://sepolia.voyager.online/tx/0x6af52c3103b74a0941dc822bd76e39fcbde9a1932fa428ff114b3f80b355e58) |
| 14 · step | 19,694,156 | 9.271338 | [Voyager](https://sepolia.voyager.online/tx/0x31ebf0df7d594426d3de060b49827b36818d72178852e9af9d6d47117c06a88) |
| 15 · step | 19,694,158 | 5.302280 | [Voyager](https://sepolia.voyager.online/tx/0x54c6efae2195b52d1d1c62690c88decfa1ce1e7f7bd24057ca91b7d736236b1) |
| 16 · step | 19,694,161 | 0.658911 | [Voyager](https://sepolia.voyager.online/tx/0x5e05db791e06265d11eac924801ce2c9643a8c2a81ee77ad76fa11566092dbd) |
| 17 · step | 19,694,163 | 0.194120 | [Voyager](https://sepolia.voyager.online/tx/0x715168c9fe898b90989cd853cc5cee7022c4faebeff3821eaf6e8395522fb6f) |
| 18 · step | 19,694,166 | 0.219520 | [Voyager](https://sepolia.voyager.online/tx/0x6ae63686d632bb0be5e0627da7ccc7bcf1c84e4517e6a783fd30ec3b89fcb97) |

## Security · Sepolia transactions

| Call | Block | Fee in test STRK | Receipt |
|---|---:|---:|---|
| 1 · start | 19,694,172 | 0.407819 | [Voyager](https://sepolia.voyager.online/tx/0x104a0f2b1b7f10568e829fa0697cbdd19f4847f17918fdd705f8ea85d53314a) |
| 2 · step | 19,694,175 | 0.678660 | [Voyager](https://sepolia.voyager.online/tx/0x74ac001184ad52e5364516fc5b33458052b42e840d6fc672585adec642bd21f) |
| 3 · step | 19,694,177 | 5.408190 | [Voyager](https://sepolia.voyager.online/tx/0xb99b4cbe011a5b3ca66490b491a3a238864899c6c890e4a7587ac85bf2c240) |
| 4 · step | 19,694,180 | 0.456833 | [Voyager](https://sepolia.voyager.online/tx/0x31827aaebfc7c127243c88dfc41df9efa7170156cf89005d3c484410a6d723f) |
| 5 · step | 19,694,182 | 13.951085 | [Voyager](https://sepolia.voyager.online/tx/0x522e91c5e8ea1a66e8537850fda6c75b7701a030039d434b9234b053afd07c3) |
| 6 · step | 19,694,184 | 13.233088 | [Voyager](https://sepolia.voyager.online/tx/0x5aa887f70ef3c40d4dd2bab561b630f9d5e2d9afdf625bfc3d5016e452eef28) |
| 7 · step | 19,694,186 | 2.308730 | [Voyager](https://sepolia.voyager.online/tx/0x476db45a8a24465e2ba3ad5a37df1a39e31f87f1317d3f7eefa35d1c51a8bcf) |
| 8 · step | 19,694,188 | 2.308730 | [Voyager](https://sepolia.voyager.online/tx/0x1e2d55b3b706997c347d03583f8bacd4e4a947b7131e82295534a41d7fd6e9a) |
| 9 · step | 19,694,191 | 2.308730 | [Voyager](https://sepolia.voyager.online/tx/0x618f50721f8243e490f399ef9890a7815c112fb77b5d47b4f6f00fb4bde8c5c) |
| 10 · step | 19,694,193 | 2.308730 | [Voyager](https://sepolia.voyager.online/tx/0x1561cd81d2b171a4f078e0114787fb4185859054b8f47b62d4c25fac09734f2) |
| 11 · step | 19,694,195 | 11.771892 | [Voyager](https://sepolia.voyager.online/tx/0x3845f1334a49c3ac6845f56c84e268206f04402df2ca80af561d2708c836ce5) |
| 12 · step | 19,694,197 | 11.070582 | [Voyager](https://sepolia.voyager.online/tx/0x7adfda3a5f4bdfbc98a26ea4e983d384e0e572822f88b3a740b70fdc1a9d70c) |
| 13 · step | 19,694,199 | 10.594178 | [Voyager](https://sepolia.voyager.online/tx/0x34259591811e0be3cfa9eb30923f663c03ba4a5d990c1a7b7e6835b3e2f7523) |
| 14 · step | 19,694,202 | 9.536640 | [Voyager](https://sepolia.voyager.online/tx/0x2b550153cee5738316667806d5365ec90a586d508c3cd9638297de50f287915) |
| 15 · step | 19,694,204 | 5.553643 | [Voyager](https://sepolia.voyager.online/tx/0x7ab490b26e31cb1a3c5cb2d457dd2f3f80fbbe14d248636c926a565902a705f) |
| 16 · step | 19,694,206 | 0.659727 | [Voyager](https://sepolia.voyager.online/tx/0x7c0899173bcc0b4d6586bb8f48de5add9c929a6935d556b42c4957faa3c207f) |
| 17 · step | 19,694,208 | 0.194120 | [Voyager](https://sepolia.voyager.online/tx/0x3c8cc4fc20c33e8a768c6029850f3a86fee08573820eb701a77e5df06a93ecc) |
| 18 · step | 19,694,210 | 0.219520 | [Voyager](https://sepolia.voyager.online/tx/0x34baebd6aa70fd4b1d8d2931e731328cdd219320ed57efeea060bf292372ba4) |
