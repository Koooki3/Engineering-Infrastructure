"""Run a deterministic toy optimization contrast in a new directory."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns


def optimize(momentum, steps):
    started = perf_counter_ns()
    x, velocity, updates = 4.0, 0.0, 0
    start = x * x
    for _ in range(steps):
        velocity = momentum * velocity + 2 * x
        next_x = x - 0.1 * velocity
        updates += int(next_x != x)
        x = next_x
    return {"start": start, "end": x * x, "updates": updates, "work": updates,
            "elapsed_seconds": (perf_counter_ns() - started) / 1e9,
            "resolved_config": {"momentum": str(momentum), "steps": str(steps)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for plan and results")
    parser.add_argument("--audited", action="store_true", help="include execution and measurement checks")
    args = parser.parse_args()
    directory = args.directory
    directory.mkdir(parents=True, exist_ok=False)
    protocol = "x0=4; loss=x^2; gradient=2x; lr=0.1; steps=4; same target access"
    plan = {
        "hypothesis": "Momentum improves the fixed-step quadratic objective.",
        "alternative": "The apparent gain comes from extra updates or a changed objective.",
        "prediction": "Momentum beats both zero-momentum and no-op at four updates.",
        "decision": "Retain momentum for this toy objective if the contrast supports it.",
        "protocol": protocol, "direction": "min", "margin": 0.01, "noop_tolerance": 0,
    }
    if args.audited:
        plan.update({
            "measurement": {"unit": "squared objective", "absolute_error": 0},
            "execution_audit": {
                "allowed_differences": ["momentum", "steps"],
                "expected": {
                    "baseline": {"momentum": "0", "steps": "4"},
                    "noop": {"momentum": "0", "steps": "0"},
                    "candidate": {"momentum": "0.5", "steps": "4"},
                    "ablation": {"momentum": "0", "steps": "4"},
                },
            },
            "performance": {"basis": "work", "work_unit": "effective updates"},
        })
    plan_path = directory / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    arms = {}
    for name, momentum, steps in (("baseline", 0, 4), ("noop", 0, 0),
                                  ("candidate", 0.5, 4), ("ablation", 0, 4)):
        arm = optimize(momentum, steps)
        if not args.audited:
            arm = {key: arm[key] for key in ("start", "end", "updates")}
        arms[name] = dict(arm, protocol=protocol)
    result = {"plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(), "arms": arms}
    (directory / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
