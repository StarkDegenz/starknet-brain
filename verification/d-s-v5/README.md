[Download the complete kit](DS-Native-AIR-v5.zip) · [Root proof](root.json) · [Simulation](simulation.json)

ZIP SHA-256 `bce2d9b5aaca1ecbb60d2f9ed2be3a4ff388ffe35232ada4209d4689287cd1e8`

# D-S V5 · 54 Stwo proofs aggregated into one

On 15 December 2026, we regenerated all 54 V4 proofs byte for byte, checked the arithmetic in a dedicated recursive verifier, folded nine groups of six into one root and ran the split Cairo verifier. The root contains 59,187 felt values. Each group commits to six ordered public trace roots. The final output binds each group circuit identifier and its digest, in order.

**Sepolia simulation passed.** The 18 calls simulated at block 19,690,219 produced the expected FactRegistered event. The simulation estimated 46.439539 test STRK. Account validation and fee charging were skipped. This simulation alone did not register a fact or spend STRK.

## Scope of the result

The 39-byte prompt was `Scalable, transparent, and post-quantum`. D-S produced ` secure ZK solut`, including the leading space. There are 38 prefix positions and 16 output decisions. The V4 reference and browser decoder matched all 6,912 scores.

**The root verifies the arithmetic proofs for this fixed set of committed traces.** The root verifier needs no individual proof files. The semantic link between those trace commitments, model files, prompt, KV cache, step transitions and displayed output still relies on the V4 reconstruction and its pinned public record. The circuit does not independently derive all those links from a new prompt. This is an experimental aggregate, unaudited, with no full Lean verification or claim of mainnet inference.

## Check the evidence

- The quick check `python3 -B test.py` validates the ordered commitments against the pinned report and tests five substitutions. It does not check STARK validity.
- For cryptographic verification on Linux, use Python 3, Git, Scarb 2.22.0 and `bash verify.sh`. The planner executes the verifier locally, without a wallet. Its caller and salt determine a job identifier. The fact is independent of that identifier. Check the fact and the expected circuit and output hashes below. Use the original [V4 kit](https://github.com/StarkDegenz/starknet-brain/tree/16317e3bca44b9e9bef8afb141fac4c19324e2b4/verification/d-s-native) to audit the mapping from model to public traces.
- The archived simulation summary is in simulation.json. The event is simulated. The [verifier contract](https://sepolia.voyager.online/contract/0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55) is an external, upgradeable testnet deployment.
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
