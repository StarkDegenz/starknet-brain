# Verify the D-S prediction on Starknet Sepolia

[Download the verification kit](https://raw.githubusercontent.com/StarkDegenz/starknet-brain/starknet-publish/verification/d-s/DS-PROOF2-Sepolia.zip) · [View the transaction](https://sepolia.voyager.online/tx/0x4b08e473fa71c12d7f1fe32ddfb91fef8302f28775de0fde0cf2fac61e1941c) · [View the contract](https://sepolia.voyager.online/contract/0x121dc6e0fd0c9acdc07e774329307a28994514e81fb74abf8ae784fae8d787b)

D-S predicted **e** (ASCII 101) after **th**. Its score of 7,399 was the unique maximum across 128 candidates. The virtual execution used Sepolia state at block 19,682,765. The proof transaction succeeded at block 19,684,617, where `check_result` returned `0x1`. The fee was 1.445377672059017600 test STRK.

## Check the archive and public record

Download the ZIP and run the following in its directory with Python 3, curl, unzip and shasum. No wallet or transaction is needed.

```sh
echo '7adca6074f31cd18f9526f5625cc82c4a4b2661c806778ec9323aa4cdf8c0f56  DS-PROOF2-Sepolia.zip' | shasum -a 256 -c -
unzip DS-PROOF2-Sepolia.zip -d ds-proof2
cd ds-proof2
shasum -a 256 -c SHA256SUMS
python3 check_chain.py
```

Expect `PASS two nodes`. The script reads PublicNode and ZAN, checks the receipt and contract class, compares all nine proof facts and checks the call trace. It relies on those providers for historical data. Both returned the public facts without the original proof bytes. The RPC responses alone cannot establish byte-for-byte identity with the submitted proof.

## Verify the proof locally

From the same extracted directory, use Rust stable, Cargo and Git. The first build downloads pinned dependencies and may require significant CPU and memory.

```sh
cargo run --release --locked --manifest-path verify/Cargo.toml
```

The verifier checks the 239,702-byte proof against the virtual OS program and reference block. It recomputes the Poseidon commitment from `scores.json`, checks the unique maximum, reconstructs the message and tests rejection of a changed token. The scores are available in the kit. The public message commits to their digest.

## Scope and implementation

The [D-S release anchor](../../web/reader/anchor-mainnet.json) identifies the model published on mainnet. The correspondence between those files and the transformed parameters was checked off-chain. Sepolia verified one new execution for this fixed prompt. The [four local Stwo proofs](../../web/DS-Stwo.zip) and the [historical Tier 0 proof](../tier-0/) are separate.

The prover used [StarkWare proving revision e0035ff](https://github.com/starkware-libs/proving/tree/e0035ffc8e08da270b8cb4a71f3708af70c2c775) with the large proof registry. In `crates/leaf_prover/src/prove_leaf.rs`, the Cairo execution layout was changed from `all_cairo_stwo` to `stwo_no_ecop`. The verifier was unchanged. The archive includes the Cairo contract sources and verification code. It omits the signed execution trace, caller address in the trace excerpt and fee events in the archived receipts.
