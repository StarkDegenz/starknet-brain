"""Phase A.2 schedule arithmetic only. Standard library, no training or file access."""
import argparse
import json
import math

EPOCH_TOKENS = 242_751
BATCH_TOKENS = 64 * 256
WARMUP = 200
CADENCE = 150
PATIENCE = 3
FLOOR = 0.0003
PEAKS = {"ordinary": 0.003, "memoryValues": 0.01}
WALL_TARGET = 6_300


def budget(epochs):
    if not isinstance(epochs, int) or epochs <= 0:
        raise ValueError("epochs must be a positive integer")
    return (epochs * EPOCH_TOKENS + BATCH_TOKENS - 1) // BATCH_TOKENS


def eval_count(T):
    """Maximum floating dev evaluations, with no early stop."""
    if not isinstance(T, int) or T <= 0:
        raise ValueError("T must be a positive integer")
    return max(0, (3 * T // 4 - WARMUP) // CADENCE)


def fit_epochs(max_epochs, step_seconds, dev_seconds, integer_seconds):
    """Return the largest schedulable multiple of ten or None. Reserve full T."""
    if not all(math.isfinite(x) and x > 0 for x in (step_seconds, dev_seconds, integer_seconds)):
        raise ValueError("all projected times must be finite and positive")
    for e in range(max_epochs // 10 * 10, 0, -10):
        T = budget(e)
        n = eval_count(T)
        if n and T * step_seconds + n * dev_seconds + integer_seconds <= WALL_TARGET:
            return e
    return None


def plateau(T, ranks):
    """Consume strict dev ranks (ge100@16, ge100@30, sumMatched@30) in order."""
    best, misses = None, 0
    n = eval_count(T)
    for k, rank in enumerate(ranks, 1):
        if k > n:
            break
        if best is None or rank > best:
            best, misses = rank, 0
        else:
            misses += 1
        if misses == PATIENCE or k == n:
            return WARMUP + CADENCE * k
    raise ValueError("no valid end of floating schedule yet")


def lr(step, T, F, peak):
    """One-based optimizer update index. Zero is the pre-training boundary."""
    Q = (F + 2) // 3
    if not 0 <= step <= F + Q:
        raise ValueError("step outside schedule")
    if step <= WARMUP:
        return peak * (step / WARMUP)

    def cosine(start, ratio):
        return FLOOR + (start - FLOOR) * 0.5 * (1 + math.cos(math.pi * ratio))

    floating = cosine(peak, (min(F, step) - WARMUP) / (T - WARMUP))
    return floating if step <= F else cosine(floating, (step - F) / Q)


def schedule(T, stop=None):
    n = eval_count(T)
    if n == 0:
        raise ValueError("T must be at least 467 to reach a floating evaluation")
    F_max = WARMUP + CADENCE * n
    F = F_max if stop is None else stop
    if F != F_max and (F < WARMUP + CADENCE * (1 + PATIENCE) or
                       F >= F_max or (F - WARMUP) % CADENCE):
        raise ValueError("early stop must be an evaluation at or after 800, before F_max")
    Q = (F + 2) // 3
    points = list(range(WARMUP + CADENCE, F + 1, CADENCE))
    return {
        "T": T, "maxFloatEvaluations": n, "F_max": F_max,
        "warmupStepsInclusive": [1, WARMUP], "floatStepsInclusive": [1, F],
        "devEvaluationSteps": points, "F": F,
        "Q": Q, "qatStepsInclusive": [F + 1, F + Q],
        "integerRankAfterStep": F + Q, "unusedSteps": T - F - Q,
        "lrByUpdate": {str(s): {name: lr(s, T, F, p) for name, p in PEAKS.items()}
                       for s in (1, WARMUP, F, F + 1, F + Q)}
    }


def self_test():
    for E, T, n, F, Q in [(300, 4445, 20, 3200, 1067), (1000, 14817, 72, 11000, 3667)]:
        row = schedule(budget(E))
        assert (row["T"], row["maxFloatEvaluations"], row["F_max"], row["Q"]) == (T, n, F, Q)
        assert row["devEvaluationSteps"] == [200 + 150*k for k in range(1, n+1)]
        assert plateau(T, [(k, 0, 0) for k in range(n)]) == F
        for p in PEAKS.values():
            assert lr(0, T, F, p) == 0 and lr(200, T, F, p) == p
            assert p > lr(F, T, F, p) > lr(F + 1, T, F, p) > lr(F + Q, T, F, p) == FLOOR
    tie = (5, 7, 100)
    assert plateau(4445, [tie] * 4) == 800
    assert plateau(4445, [tie] * 3 + [(5, 7, 101)] * 4) == 1250
    assert plateau(4445, [tie] + [(4, 200, 32000)] * 3) == 800
    assert schedule(4445, 800)["qatStepsInclusive"] == [801, 1067]
    assert eval_count(466) == 0 and schedule(467)["F"] == 350
    assert fit_epochs(300, 1, 1, 1) == 300
    assert fit_epochs(300, 1, 1, 6300 - budget(40) - 1) == 40
    assert fit_epochs(300, 1, 1, 6300 - budget(40)) is None
    for T, stop in ((466, None), (4445, 650), (4445, 801), (4445, 3350)):
        try:
            schedule(T, stop)
        except ValueError:
            continue
        raise AssertionError("invalid input accepted")
    print("LOCAL PASS budgets, cadence, strict plateau, LR continuity, ceilings and invalid inputs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--epochs", "-E", type=int)
    source.add_argument("--T", "--steps", type=int)
    source.add_argument("--self-test", action="store_true")
    parser.add_argument("--stop", type=int, help="hypothetical last floating update F")
    parser.add_argument("--fit", nargs=3, type=float, metavar=("STEP_S","DEV_S","INTEGER_S"),
                        help="with --epochs, fit the largest multiple of 10 within 6300 seconds")
    args = parser.parse_args()
    if args.self_test:
        if args.fit or args.stop is not None or not __debug__:
            parser.error("run --self-test alone without Python optimization flags")
        return self_test()
    E = args.epochs
    try:
        if args.fit:
            if E is None or E <= 0:
                parser.error("--fit requires a positive --epochs limit")
            E = fit_epochs(E, *args.fit)
            if E is None:
                parser.error("no schedulable multiple of 10 fits the time budget")
        row = schedule(budget(E) if E is not None else args.T, args.stop)
    except ValueError as exc:
        parser.error(str(exc))
    if args.fit:
        a, b, c = args.fit
        row["projectedSecondsNoEarlyStop"] = row["T"] * a + row["maxFloatEvaluations"] * b + c
    print(json.dumps({"status":"LOCAL", "E":E, **row}, allow_nan=False))


if __name__ == "__main__":
    main()
