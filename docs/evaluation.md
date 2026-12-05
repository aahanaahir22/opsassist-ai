# Evaluation

The public evaluation endpoint and engineering review use `data/evaluation/review-release.json`. Rebuild the reviewed snapshot with `python scripts/build_evaluation_release.py`. The paired drills and ten-case challenge are separate studies with separate denominators. The earlier `scripts/evaluate_all.py` output in `data/evaluation/latest.json` is an archived fixture regression check with label-informed ranking; its ranking, citation, and retrieval figures do not measure current performance.

The compact dataset is intended to prove reproducibility and exercise failure paths. It is not statistically representative of production incidents. Root-cause labels in this first dataset are used to validate the ranking workflow; future work should add noisy multi-fault incidents, blinded labels and confidence calibration.
