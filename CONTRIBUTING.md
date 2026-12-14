# Build the next Starknet Brain

D-S memorizes the 2018 STARK paper. The next goal is a conversational open-weight model that readers can independently reconstruct. [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) is a candidate.

Choose one reproducible contribution.

- **Model selection** — share the exact model card, license and notices, tokenizer, quantization recipe and SHA-256 of every proposed file. Check redistribution before sharing any weights.
- **Browser performance** — report browser and device class, peak memory, first-token latency and tokens per second for a fixed prompt. Remove identifying metadata and local paths.
- **Verification** — compare deterministic integer scores against a reference implementation. Include a failing test for a one-byte mutation. For D-S, start with the [proof bundle](web/DS-Stwo.zip) and run the commands below.
- **Storage** — propose a reproducible local packing test with class sizes and a read-back checksum. Keep it offline.

Open a [project issue](https://github.com/StarkDegenz/starknet-brain/issues/new) before a large change. Never include credentials, account files, personal information or paid infrastructure access.

## D-S local check

Unzip the archive. With Python 3.12 and Scarb 2.22.0 on Linux, run from the archive root

```sh
sha256sum -c SHA256SUMS
bash proof/verify.sh
```

The four experimental proofs cover one fixed next byte, “th” → “e”. The checker verifies the proofs and intermediate state equality. Inspect the pinned program identities and rebuild them from the authenticated export with the included instructions. The other browser completions have no inference proof.
