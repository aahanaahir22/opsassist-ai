"""Compare rolling and frozen-on-alert baselines; assume one-minute synthetic observations."""
import json
from statistics import fmean, pstdev
from evaluate_streams import scenarios


def evaluate(freeze):
    events = hits = positive = detected = false_starts = healthy = 0
    delays = []
    for shape, onset, trace in scenarios("test"):
        history = []
        active = False
        first = None
        for t, value in enumerate(trace):
            if value is None:
                continue
            if len(history) < 12:
                history.append(value)
                continue
            window = history[-20:]
            alarm = value > fmean(window) + 3 * pstdev(window)
            label = shape == "spike" and t == onset or shape in {"plateau","drift"} and t >= onset
            positive += label
            detected += alarm and label
            healthy += not label
            false_starts += alarm and not active and not label
            if alarm and label and first is None:
                first = t - onset
            if not (freeze and alarm):
                history.append(value)
            active = alarm
        if shape in {"spike","plateau","drift"}:
            events += 1
            if first is not None:
                hits += 1
                delays.append(first)
    return dict(events=events, events_detected=hits, observed_positive_points=positive, detected_points=detected,
                point_recall=detected/positive, false_alert_starts=false_starts, healthy_observed_minutes=healthy,
                false_starts_per_healthy_hour=false_starts/(healthy/60), mean_minutes_to_detection_among_hits=fmean(delays))


if __name__ == "__main__":
    print(json.dumps({name:evaluate(freeze) for name,freeze in [("rolling",False),("freeze_during_alert",True)]},indent=2))
