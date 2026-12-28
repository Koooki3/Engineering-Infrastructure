"""Run a deterministic toy optimization contrast in a new directory."""
import argparse
import hashlib
import json
from pathlib import Path


def optimize(momentum, steps):
    x, velocity, updates = 4.0, 0.0, 0
    start = x * x
    for _ in range(steps):
        velocity = momentum * velocity + 2 * x
        next_x = x - 0.1 * velocity
        updates += int(next_x != x)
        x = next_x
    return {"start": start, "end": x * x, "updates": updates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for plan and results")
    directory = parser.parse_args().directory
    directory.mkdir(parents=True, exist_ok=False)
    protocol = "x0=4; loss=x^2; gradient=2x; lr=0.1; steps=4; same target access"
    plan = {
        "hypothesis": "Momentum improves the fixed-step quadratic objective.",
        "alternative": "The apparent gain comes from extra updates or a changed objective.",
        "prediction": "Momentum beats both zero-momentum and no-op at four updates.",
        "decision": "Retain momentum for this toy objective if the contrast supports it.",
        "protocol": protocol, "direction": "min", "margin": 0.01, "noop_tolerance": 0,
    }
    plan_path = directory / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    arms = {}
    for name, momentum, steps in (("baseline", 0, 4), ("noop", 0, 0),
                                  ("candidate", 0.5, 4), ("ablation", 0, 4)):
        arms[name] = dict(optimize(momentum, steps), protocol=protocol)
    result = {"plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(), "arms": arms}
    (directory / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
