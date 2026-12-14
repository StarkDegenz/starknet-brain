# Starknet Brain · D-S publication

Frozen export [7c1021a8](https://github.com/StarkDegenz/starknet-brain/tree/7c1021a85b424b149d2089a5b26646c76ebaf0a5/exports/ds-final). Paper memorization only. The commitment authenticates bytes. There is no inference proof or deployment claim.

## Build and rehearse

Use Node 24.22.3, Scarb and Cairo 2.22.0 (Sierra 1.10.0) for Sepolia and devnet, starknet-devnet 0.12.0 and Python 3.12. Foundry is pinned to 0.65.0 but optional. From the repository root, in a fresh virtual environment without credentials, run

```sh
cd starknet
npm ci --ignore-scripts --no-audit
node scripts/build.mjs
python3 -m pip install -r requirements-test.txt
BROWSER_CHECK=1 node tests/simulate.mjs
python3 -B tests/parity.py
```

The generated src/lib.cairo and target/ are ignored. The generator compiles DataPage, derives the UDC address, recompiles with Registry and compares both builds and the [release pin](../web/reader/anchor.json). Stop on pin drift. Only target/DataPage.json and target/Registry.json are used for publication.

The rehearsal uses three loopback devnets with zero user accounts and a fork adapter on four consecutive ports starting at SIM_PORT (default 15781). A stateless relay supplies Cairo 1 multicall with validation disabled. Its reserved entry point is for simulation only. Never publish that fixture. The simulation includes two declarations, both UDC deployments, and a final multicall reading both contracts. It checks state diffs, class hashes, addresses and getter bytes. It mirrors only the resulting class/address mappings into a new fork to execute fresh RPC calls and the Chromium reader. Install Chromium or omit BROWSER_CHECK to skip the browser leg. The swap check uses two equal halves of the real bytes because production has a single page.

## Separate compiler pins

The Sepolia gateway rejected Sierra 1.9.0 with error 50 and explicitly required 1.10.0. The mainnet candidate follows the [chain version table](https://docs.starknet.io/learn/cheatsheets/chain-info.md). Recheck the accepted range before any future release. The compiled class hashes, UDC addresses and roots differ between networks even with identical model and decoder bytes.

For the mainnet candidate use Scarb 2.19.0 (Sierra 1.9.0) on PATH and run `node scripts/build.mjs --mainnet`. This offline command builds into target/mainnet/target and checks [anchor-mainnet.json](../web/reader/anchor-mainnet.json). The CLI and reader choose the anchor by network. Neither build submits anything. The release pins must be reviewed independently of the website.

## G1 persistent run by the owner

On a trusted local machine run a fresh node with the default Sepolia chain ID. Keep its temporary credentials private. Never reuse them elsewhere.

```sh
starknet-devnet --host 127.0.0.1 --port 5050 --accounts 1
```

From starknet/ in a second shell use only that local devnet's deployed Cairo 1 account. Supply STARKNET_ACCOUNT as the hex address and STARKNET_PRIVATE_KEY through the local environment for send only. Never put secrets in command arguments, a repository, terminal transcripts or messages. This cap is for devnet only.

```sh
export STARKNET_RPC=http://127.0.0.1:5050
./scripts/deploy --network devnet --dry-run --max-fee-strk 6 &&
./scripts/deploy --network devnet --send --max-fee-strk 6 &&
node scripts/verify.mjs --network devnet
```

Keep the local node available until the check finishes. Inspect receipts/devnet/receipts.json. Only share transaction hashes, statuses, fees, block numbers and verification output. A clean successful run needs four accepted transactions and byte-exact readback. A simulation alone cannot establish this. Stop here until G1 passes.

## Later owner-only gates

The same CLI supports --network sepolia and --network mainnet with exactly one of --dry-run or --send. Clear the devnet environment first. Never reuse a test account. Use a deployed single-signer Stark curve account supporting Cairo 1 call encoding and two-felt signatures. STARKNET_RPC optionally overrides the HTTPS endpoint. Public RPCs may restrict submission or large payloads.

- G2 requires owner submission on Sepolia and a fresh `node scripts/verify.mjs --network sepolia --all` using both public RPCs.
- G3 is a mainnet dry-run only after G2, with a fee proposal for explicit owner approval. Stop before any mainnet submission.

Dry-run uses query-version transactions with SKIP_VALIDATE and an existing public account address. It omits signature validation costs. The owner CLI re-estimates the remaining bundle at one accepted block. Per resource it rounds amount up by 10% and price up by 25%, plus 10,000,000 L2 gas per operation as validation allowance, with zero tip. This is a policy choice. A positive --max-fee-strk decimal is mandatory for send. It bounds actual prior fees in the same journal plus all remaining signed resource maxima, with exact integer FRI arithmetic. Insufficient headroom stops before the first new transaction. No transfers, approvals, or account creation are included.

Resume by repeating the same command with the same chain, account and journal. Each hash is written before submission. Accepted receipts are rechecked against RPC. Existing classes and predicted addresses are checked before planning. An unresolved hash, revert, inconsistent state or stale lock fails closed. Inspect chain and journal before resolving ambiguity. Never start a parallel sender or reset the journal to work around a fee cap. The budget covers one journal and excludes unrelated account costs.

## Format and reader

Concatenate manifest.json, weights.bin, scales.bin and tables.bin. Pack big-endian groups of 31 bytes, right padding only the last word with zeros. Each digest is SHA-256 split into unsigned high then low 128-bit halves. The single registry getter returns the Poseidon hash-many result and its preimage as a span.

```text
ASCII BRAIN, 1, ASCII D-S, 31, 0, total bytes, manifest length,
packed manifest words, digest(decoder.js), page count,
for each page in order:
    index from zero, length in bytes, class hash, address, digest(unpadded page)
```

No mutable fields, admin, constructor, setters or upgrades. The UDC deploys with zero deployer, a fixed salt and no constructor arguments. See [official limits](https://docs.starknet.io/learn/cheatsheets/chain-info.md) and [sequencer checks](https://github.com/starkware-libs/sequencer/blob/690cc6a84045528a2285e74a9ec339bb02b58c9b/crates/apollo_gateway/src/stateless_transaction_validator.rs#L88-L95). This source exempts DECLARE from a gas-bound check. Public acceptance remains unverified. The compact wire class excludes debug data and uses a string ABI. Never submit the raw debug file.

For hosting serve only web/reader/ and exports/ds-final/REFERENCE.json at the corresponding paths on HTTPS or localhost. Never expose the repository, receipts or environment files. The browser checks the network and class hashes at one accepted block, the pinned root, ordered page contents, lengths, padding, manifest and decoder bytes before importing the verified decoder as a blob module. The five greedy generations are compared byte for byte before enabling interaction. Trust the independently obtained release code and pin. RPCs can misrepresent chain inclusion. No account is needed to read. Reproducing the reference vectors says nothing about whether a continuation is true or verbatim from the source paper.

## Mainnet owner handoff

The prebuilt release archive includes target/mainnet/target/DataPage.json and Registry.json. The CLI recomputes the Sierra class hashes and UDC addresses. For a source checkout rebuild with Scarb 2.19.0 using the mainnet instructions above. The archive skips that compiler step. Keep the same working directory on retry to preserve receipts.

From starknet/ run `npm ci --ignore-scripts --no-audit --no-fund` before configuring signing credentials. Use Node 24.22.3. Never import a seed into a website. Configure STARKNET_ACCOUNT in a private local shell for the deployed, dedicated Cairo 1 mainnet account. A fresh address with no deployed account cannot submit the release. Clear any testnet environment first.

1. Run `./scripts/mainnet --dry-run` and inspect the network, root, estimate and maximum. No signing material is needed for this step.
2. Only on the owner's machine, with the local signing environment configured for that same single-signer account, run `./scripts/mainnet --send`. This rechecks the full remaining budget and STRK balance before signing. It stops above the approved cumulative limit of 135 STRK and verifies the reader after successful submission. Account setup is excluded.
3. Keep receipts/mainnet/receipts.json. If an RPC times out, check the saved hash and resume in the same directory. A readback failure cannot undo an accepted transaction. Repeat just `node scripts/verify.mjs --network mainnet --all` for read-only verification.

The release CLI defaults to the Alchemy public demo mainnet endpoint, with gzip for large bodies. Public submission support and rate limits may vary. A trusted HTTPS STARKNET_RPC override may use STARKNET_RPC_GZIP=1 when supported. Do not send RPC credentials or local account secrets to anyone.
