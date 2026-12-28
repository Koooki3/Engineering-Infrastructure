"""Review a recorded, optional engineering contrast experiment. Python 3.9+."""
import argparse
from decimal import Decimal, DecimalException, localcontext
import hashlib
import json
import math
from pathlib import Path


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError("invalid JSON constant: " + value)


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_float=Decimal, parse_constant=invalid_constant)


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("expected finite number")
    try:
        result = Decimal(str(value))
        finite = (result.is_finite() and math.isfinite(float(result))
                  and (not result or float(result) != 0)
                  and len(result.as_tuple().digits) <= 1100)
    except (OverflowError, ValueError) as exc:
        raise ValueError("number out of range") from exc
    if not finite:
        raise ValueError("expected finite number")
    return result


def difference(left, right):
    return number(left - right)


def json_number(value):
    if value == value.to_integral_value():
        return int(value)
    return float(value)


def review(plan, results, plan_hash):
    if results["plan_sha256"] != plan_hash:
        raise ValueError("plan fingerprint changed")
    if plan["direction"] not in ("min", "max"):
        raise ValueError("direction must be min or max")
    margin = number(plan["margin"])
    drift = number(plan["noop_tolerance"])
    if margin <= 0 or drift < 0:
        raise ValueError("invalid margin or tolerance")
    for field in ("hypothesis", "alternative", "prediction", "decision", "protocol"):
        if not isinstance(plan[field], str) or not plan[field].strip():
            raise ValueError("missing plan field: " + field)
    arms = results["arms"]
    if set(arms) != {"baseline", "noop", "candidate", "ablation"}:
        raise ValueError("require baseline, noop, candidate and ablation")
    start = None
    scores = {}
    work = {}
    for name, arm in arms.items():
        if arm["protocol"] != plan["protocol"]:
            raise ValueError("protocol or information access differs: " + name)
        initial, final = number(arm["start"]), number(arm["end"])
        if start is None:
            start = initial
        if initial != start:
            raise ValueError("initial objective differs: " + name)
        updates = arm["updates"]
        if type(updates) is not int or updates < 0:
            raise ValueError("updates must be a nonnegative integer: " + name)
        work[name] = updates
        scores[name] = final
    if work["noop"] != 0 or abs(difference(scores["noop"], start)) > drift:
        raise ValueError("no-op changed work or objective beyond tolerance")
    if not (work["baseline"] == work["candidate"] == work["ablation"] > 0):
        raise ValueError("active arms must perform equal positive effective updates")
    sign = 1 if plan["direction"] == "max" else -1
    gains = {name: sign * difference(scores["candidate"], scores[name])
             for name in ("baseline", "noop", "ablation")}
    gains["initial"] = sign * difference(scores["candidate"], start)
    if any(gain < -margin for gain in gains.values()):
        verdict = "CONTRADICTED"
    elif all(gain > margin for gain in gains.values()):
        verdict = "SUPPORTED_IN_THIS_CONTRAST"
    else:
        verdict = "INCONCLUSIVE"
    return {"verdict": verdict, "candidate_advantage": {k: json_number(v) for k, v in gains.items()},
            "candidate_advantage_exact": {k: str(v) for k, v in gains.items()},
            "updates": work,
            "scope": "recorded contrast only; verify protocol, work and timing independently"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    try:
        raw = args.plan.read_bytes()
        with localcontext() as context:
            context.prec = 2200
            report = review(parse(raw), parse(args.results.read_bytes()), hashlib.sha256(raw).hexdigest())
    except (OSError, ValueError, KeyError, TypeError, DecimalException) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
