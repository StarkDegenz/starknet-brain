"""Offline checks for a clean public checkout. No training or final evaluation."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FROZEN = "bench/freeze-addendum.json"
PIN = "416b0d5dfde7a7b0cd7750e590d3ba9c76a297a7f5080d8344e751a873411882"
OMITTED = {"bench/freeze.json", "bench/matched_lengths.json",
           "bench/results.json", "bench/prompt_conflicts.json"}


def hashes(name):
    result = {}
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        if path in result or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError(f"Invalid digest entry in {name}")
        result[path] = digest
    return result


def verify():
    public = hashes("SHA256SUMS")
    if public.get(FROZEN) != PIN:
        raise ValueError("Phase A.2 manifest digest changed")
    for name, digest in public.items():
        path = ROOT / name
        if name in OMITTED or not path.resolve().is_relative_to(ROOT) or path.is_symlink():
            raise ValueError(f"Unexpected public path {name}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Digest mismatch for {name}")
        if name.endswith(".py"):
            compile(data, name, "exec")
        elif name.endswith(".sh"):
            subprocess.run(["bash", "-n", str(path)], check=True)
    frozen = json.loads((ROOT / FROZEN).read_bytes())["sha256"]
    implementation = hashes("evidence/b/implementation.sha256")
    if set(frozen) - public.keys() != OMITTED:
        raise ValueError("Unexpected change to the public subset of Phase A.2")
    for name, digest in [*frozen.items(), *implementation.items()]:
        if name not in OMITTED and public.get(name) != digest:
            raise ValueError(f"Source pin mismatch for {name}")
    print(f"PASS {len(public)} public files, {len(frozen) - len(OMITTED)} A.2 pins, "
          f"{len(implementation)} B pins. Four private A.2 inputs skipped.", flush=True)


def run(*args, cwd=ROOT, quiet=False):
    subprocess.run([sys.executable, "-B", *args], cwd=cwd, check=True,
                   stdout=subprocess.DEVNULL if quiet else None)


if __name__ == "__main__":
    verify()
    run("bench/sanity.py")
    run("model/schedule_calc.py", "--self-test")
    run("phase_b/budget.py", quiet=True)
    run("-m", "unittest", "test_claims.Claims.test_strict_outcomes",
        "test_claims.Claims.test_equal_counts_different_cases",
        "test_claims.Claims.test_incomplete_or_failed_parity",
        "test_claims.Claims.test_bad_counts_and_pairings",
        cwd=ROOT / "bench", quiet=True)
    print("PASS synthetic controls and CPU budget replay")
