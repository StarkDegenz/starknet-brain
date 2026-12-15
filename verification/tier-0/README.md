# Historical Tier 0 verification kit · Starknet Sepolia

The historical Tier 0 model predicts **e** (ASCII 101) after **th** (116, 104). This kit covers one prediction. D-S is a separate model.

| Evidence | What it establishes |
| --- | --- |
| [Direct inference at block 19,681,340](https://sepolia.voyager.online/tx/0x78378a7e9fed8812e259c41e34fc42d6e021060a5ba615f400e9b21395969f6) | The Cairo contract authenticated 25 weight blocks against the registry root and emitted the prediction. |
| [PROOF2 check at block 19,682,327](https://sepolia.voyager.online/tx/0xca96b551d45564b408ef7c5fa73f134b1e46a34834a2c1640031e52327eb61) | A new virtual execution used Sepolia state at block 19,682,229. The relay checked the protocol proof facts and returned true. |
| Archived Stwo proof in `stwo/` | A separate local proof can be checked against the direct inference event. This proof was never submitted to Sepolia. |

## Download

[Download the verification ZIP](https://raw.githubusercontent.com/StarkDegenz/starknet-brain/starknet-publish/verification/tier-0/Tier-0-Sepolia-verification-kit.zip)

SHA-256 `3be78857a5458b88f7f46b084633523dca29531331812be34fd84f7f33dec7d2`

## Quick checks

Extract the ZIP into a fresh directory. Run these commands from its root with Python 3.11, shasum and curl. No wallet, signature, paid service or transaction is needed. Leave Python assertions enabled.

```sh
shasum -a 256 -c SHA256SUMS
python3 -B check.py
python3 -B sepolia.py
(cd native && python3 -B check_chain.py)
```

The first two checks are offline. They verify file integrity and consistency of the archived evidence. The third compares the prediction event, registry and all 1,579,520 weight bytes against Sepolia. The last checks the receipt, nine proof facts, class and successful return value through two public RPC providers. RPC availability and historical data retention may vary. These checks trust RPC responses.

## Recompute the prediction

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r inference/requirements.txt
.venv/bin/python -B check.py --model
```

This checks the Poseidon tree, reconstructs the contract arguments and compares all 128 scores with the local reference. The public proof message binds the relay, domain, inference contract, model root, prompt and winning token. The 128 individual scores are local diagnostics.

## Cryptographic verification

On a machine with Rust stable, Cargo and Git, run the independent verifier. The first build downloads dependencies and may require significant resources.

```sh
(cd native && cargo run --release --locked --manifest-path verify/Cargo.toml)
```

Expect a valid recursive proof and rejection of a changed token. The RPC endpoints returned public facts without the original proof bytes. The verifier checks the supplied binary against the expected public statement. RPC data alone cannot demonstrate byte-for-byte identity with the submitted binary.

For the separate archived Stwo proof, use Scarb 2.22.0, Bash, curl, tar and Python 3 on a machine suitable for Cairo verification.

```sh
bash stwo/replay.sh
```

See the French instructions in each subdirectory for more detail. The historical verifier downloads pinned sources and checks their digest. Its six negative tests alter copies. No step requires proof generation.

## Contents and limits

- `registry/`, `inference/` and `native/relay/` contain Cairo sources for the registry, predictor and relay. The 13 data pages are represented by their bytes and class hashes in `model/`.
- `native/transactions.json` lists the 34 successful transaction records. The copied receipt omits fee events and the two trace excerpts omit the outer caller address. Use the linked transactions for full records.
- This is a verification kit. It excludes the signed virtual execution trace and signing material. It makes no claim about training, other prompts, mainnet inference or independent third-party review.
