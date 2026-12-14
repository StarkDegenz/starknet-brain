# Phase A.2 · CPU-only synthetic throughput probe

**LOCAL · Scope.** [The probe](probe.py) has no dataset argument. It runs two sequential, isolated Python workers in a clean directory containing only [model.py](model.py) and probe.py. A Python audit hook rejects source documents, numeric page text files, corpus, benchmark and workspace paths, weight files and network connections. A separate Linux file and network syscall trace covered the supervisor and workers. See [the trace summary](../evidence/a2/probe-access.json), [measurements](../evidence/a2/probe.json), [host](../evidence/a2/host.json) and [the budget](COST.md). An audit hook is a check on this program's behavior, not an isolation boundary for malicious software.

**LOCAL · Workload.** The worker generates independent uniform random integers from 0 to 127 inclusive. A training input row has 257 sampled bytes to supply the 256 source/next-byte pairs. This measures the cost of optimization on synthetic noise only. The same seeds and batch shape are used for each model, without a document, tokenizer file or saved checkpoint. Only summary statistics and timings leave the worker. Before timing, small random-input checks compare cached batched greedy output to independent unpadded forwards, check causal masking and check three PKM-T selections against all 65,536 joint scores. Initialization and the checks are outside the timed steps.

Each worker performs five warmups then 30 timed float32 forward, cross-entropy, backward and AdamW updates. The per-step interval includes sampling, gradient reset, finite-loss check and optimizer update. Learning rates are fixed at the intended peaks for this throughput measurement. The future warmup, QAT and integer kernels are outside its scope. It deletes model and optimizer, constructs independent random weights, then measures one cached greedy generation of 800 rows × 160 bytes, with 200 rows of length 16, 400 of length 30 and 200 of length 29. Left padding and a mask allow one batch with independent per-row positions. The timer includes prefill, KV allocation and decoding, and excludes file, scoring and checkpoint I/O. There is no model quality result.

**LOCAL · Resource controls.** A 900-second external kill and an 885-second internal deadline cover the two workers together. The address-space ceiling of 8,000,000,000 bytes per process is below 8 GiB. Workers are sequential. The supervisor also checks worker RSS and that staging contains no extra files. Peak RSS values are individual process peaks. No checkpoint is written. The trace adds timing overhead, so these numbers apply to this instrumented run. Keep timing records even when repeating with a different CPU or trace setup.

## LOCAL · Parameter and MAC accounting

Count distinct parameter scalars read for a cached one-token pass with all 128 logits. Tied input/output weights count once. Include norm scales, the current learned position row, all projection and subkey weights and exactly 16 selected value rows. A full optimizer update may touch the entire memory. This accounting does not describe the cost of a proof.

Let d = 128, H = 4, L = 4 for D-S or 2 for PKM-T, r = 0 for D-S or 1 for PKM-T, and t be current context including the new position. Biases are absent. One MAC is a multiply-accumulate.

```text
P = 128d + L(4d²) + (L−r)(2d × 512) + r(128d + 2 × 256 × 64 + 64d)
stored  = P + (2L+1)d + 256d + r(65536 × 64)
touched = P + (2L+1)d + d + r(16 × 64)
MAC(t)  = P + 2Ldt + r(16 × 64)
```

The two attention matrix products are included. Exclude table lookups, normalization, activation, softmax, candidate additions, sort comparisons, masks, residual adds and cache traffic. The model asserts its parameter total against PyTorch. Token cost varies with t. The full-context t = 256 and first-token t = 1 records are supplied.

## Reproduction on a similarly constrained host

**LOCAL · Dependencies.** The measured environment used CPython 3.12.14 and pip 25.0.1 from a new venv. [Linux lock](requirements-linux-x86_64.lock) · [Apple Silicon lock](requirements-macos-arm64.lock) · [index URLs and hashes](wheels.json) · [pin checks](../evidence/a2/wheel-pins.log). Only public binary wheels were used, with a second hash check by pip in offline mode. No source distribution, source checkout or build script. The optional Apple lock pins metadata from PyPI, with no installation on this Linux host.

**REPORTED · Isolation.** On an approved offline host use a fresh unprivileged user without wallet files, credentials or other sensitive material. Never give the worker a source folder, a network connection or an account. Before isolating the machine, stage the appropriate wheels using only the pinned sources. Here is an example of a pre-install download and verification step from the project root. It requires read access to public package servers. Omit this step if the matching verified wheelhouse is already available.

```sh
set -eu
umask 077
scratch="$(mktemp -d)"
mkdir "$scratch/wheels" "$scratch/home" "$scratch/probe"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) platform=linux-x86_64 ;;
  Darwin-arm64) platform=macos-arm64 ;;
  *) exit 1 ;;
esac
python3.12 -I -B - "$platform" "$scratch/wheels" <<'PY'
import hashlib, json, pathlib, sys, subprocess
for row in json.loads(pathlib.Path("model/wheels.json").read_bytes())["platforms"][sys.argv[1]]:
    path = pathlib.Path(sys.argv[2]) / row["filename"]
    if path.name != row["filename"] or not row["url"].startswith(("https://files.pythonhosted.org/","https://download-r2.pytorch.org/")):
        raise SystemExit("unexpected path or source")
    subprocess.run(["curl","-q","--proto","=https","--proto-redir","=https","-fsSL",row["url"],"-o",str(path)],check=True)
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=row["sha256"]:
            raise SystemExit("wheel digest mismatch")
PY
```

Then disconnect networking, check hashes against the delivered manifest, and use only these wheels. Use a fresh scratch directory per run. Do not retry if a dependency cannot be pinned or a resource cap is hit.

```sh
py="$(command -v python3.12)"
env -i HOME="$scratch/home" PATH=/usr/bin:/bin "$py" -I -m venv "$scratch/venv"
env -i HOME="$scratch/home" PATH=/usr/bin:/bin PIP_CONFIG_FILE=/dev/null SETUPTOOLS_USE_DISTUTILS=stdlib \
  "$scratch/venv/bin/python" -I -B -m pip --isolated --disable-pip-version-check install \
  --no-input --no-index --no-cache-dir --no-compile --only-binary=:all: --require-hashes \
  --find-links "$scratch/wheels" -r "model/requirements-$platform.lock"
cp model/model.py model/probe.py "$scratch/probe/"
cd "$scratch/probe"
```

**LOCAL · Linux command.** The trace path is outside the two-file staging directory. The supplied summary removes absolute paths and retains syscall counts. The machine needs strace, timeout and prlimit already installed. No binary artifacts should remain in staging.

```sh
env -i HOME="$scratch/home" TMPDIR="$scratch/home" LANG=C PATH=/usr/bin:/bin SETUPTOOLS_USE_DISTUTILS=stdlib \
  timeout -s KILL 900 prlimit --as=8000000000 --core=0 -- \
  strace -f -qq -s 512 -e trace=open,openat,openat2,connect,sendto,creat,rename -o "$scratch/syscalls" \
  "$scratch/venv/bin/python" -I -B probe.py > "$scratch/probe.json"
```

**UNVERIFIED · MacBook Pro M3, 16 GB.** Use native arm64 Python, the matching macOS wheel set, four compute threads and CPU tensors only. MPS is an accelerator and must stay unused. Linux strace and prlimit are not macOS utilities. The unmeasured Mac path uses the Python access hook, per-worker RSS checks, shared alarm and RLIMIT_AS in probe.py. Some Darwin configurations may reject the virtual-memory limit or exhaust virtual address space early. If hard limits cannot be enforced, do not launch or loosen them. Check for an enforceable external limit on the actual machine first. The command below uses a new process group to kill all descendants at the deadline. Failure is a blocker. An M3 speed or memory claim requires a separate local result.

```sh
env -i HOME="$scratch/home" TMPDIR="$scratch/home" LANG=C PATH=/usr/bin:/bin SETUPTOOLS_USE_DISTUTILS=stdlib \
  "$scratch/venv/bin/python" -I -B - > "$scratch/probe.json" <<'PY'
import os, signal, subprocess, sys
p=subprocess.Popen([sys.executable,"-I","-B","probe.py"],start_new_session=True)
try:
    raise SystemExit(p.wait(timeout=900))
except subprocess.TimeoutExpired:
    os.killpg(p.pid,signal.SIGKILL)
    p.wait()
    raise SystemExit("CPU probe time limit")
PY
```
