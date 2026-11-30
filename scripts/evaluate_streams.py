"""Seeded stress test for univariate telemetry. No LLM or network calls."""
import argparse
import json
import random
from collections import Counter
from statistics import fmean, median, pstdev

SPLITS = {"train": (113, 120), "validation": (331, 40), "test": (559, 60)}
SHAPES = ("healthy", "spike", "drift", "plateau", "healthy_noisy")


def scenarios(split):
    seed, count = SPLITS[split]
    for index in range(count):
        rng = random.Random((seed << 16) + index)
        shape = SHAPES[index % len(SHAPES)]
        onset = rng.randrange(26, 39)
        center, noise = rng.uniform(50, 250), rng.uniform(1, 8)
        gain = rng.uniform(2, 6) * noise
        trace = []
        for t in range(52):
            age = t - onset
            shift = 0
            if shape == "spike" and age == 0:
                shift = gain
            elif shape == "plateau" and age >= 0:
                shift = gain
            elif shape == "drift" and age >= 0:
                shift = gain * age / 8
            value = center + shift + rng.gauss(0, noise * (1.5 if shape == "healthy_noisy" else 1))
            trace.append(None if rng.random() < .04 else value)
        yield shape, onset, trace


def evaluate(split):
    counts = {name: Counter() for name in ("rolling_z", "rolling_mad")}
    for shape, onset, trace in scenarios(split):
        for method, totals in counts.items():
            history = []
            for t, value in enumerate(trace):
                if value is None:
                    continue
                if len(history) >= 12:
                    window = history[-20:]
                    if method == "rolling_z":
                        location, scale = fmean(window), pstdev(window)
                    else:
                        location = median(window)
                        scale = 1.4826 * median(abs(x - location) for x in window)
                    alarm = value > location + 3 * scale
                    positive = (shape == "spike" and t == onset) or (shape in {"drift", "plateau"} and t >= onset)
                    totals["tp" if alarm and positive else "fp" if alarm else "fn" if positive else "tn"] += 1
                history.append(value)
    result = {}
    for name, c in counts.items():
        tp, fp, fn, tn = (c[k] for k in ("tp", "fp", "fn", "tn"))
        result[name] = {**c, "precision": tp / (tp + fp), "recall": tp / (tp + fn),
                        "f1": 2 * tp / (2 * tp + fp + fn), "false_positive_rate": fp / (fp + tn)}
    return {"split": split, "seed": SPLITS[split][0], "scenarios": SPLITS[split][1], "methods": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, required=True)
    print(json.dumps(evaluate(parser.parse_args().split), indent=2))
