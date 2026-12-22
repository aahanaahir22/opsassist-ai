# External-data replay and independent pilot

## Observed result (22 December 2026)

The existing deterministic ranker and the evaluator-only candidate both ran unchanged on the fixed 2k HDFS and 2k Blue Gene/L samples from [Loghub](https://github.com/logpai/loghub). The data come from real computing systems; the replay is offline, not new customer traffic. Input bytes were verified against the source Git blob IDs. Raw messages, machine identifiers and anomaly tags were not published.

| Dataset | Records | Nonempty 5-minute windows | Current answered | Experimental answered |
|---|---:|---:|---:|---:|
| HDFS | 2,000 | 305 | 0 | 0 |
| BGL | 2,000 | 831 | 0 | 0 |

Both rankers abstained in all 1,136 windows; none of their five targeted mechanism patterns matched. This is a coverage failure on out-of-domain logs, **not** a claim of correct root-cause diagnosis. The BGL severity-only triage baseline flagged 190 windows, 95 of which contained an anomaly tag (95 TP, 95 FP, 641 TN, 0 FN). Precision was 50%; recall was 100% against the dataset's *window-level anomaly tags*, not causal labels. HDFS has no causal labels supplied here. Results are sample-specific, with sparse historical windows and no independent SRE adjudication.

Reproduce from the repository root (Python standard library only):

```sh
curl --fail --location -o /tmp/HDFS_2k.log https://raw.githubusercontent.com/logpai/loghub/master/HDFS/HDFS_2k.log
curl --fail --location -o /tmp/BGL_2k.log https://raw.githubusercontent.com/logpai/loghub/master/BGL/BGL_2k.log
python scripts/evaluate_loghub.py --hdfs /tmp/HDFS_2k.log --bgl /tmp/BGL_2k.log --output /tmp/loghub-replay.json
```

The script rejects changed data blobs; no raw log messages are written to the report. See [measured output](evidence/loghub-replay.json).

Data attribution: Jieming Zhu, Shilin He, Pinjia He, Jinyang Liu, Michael R. Lyu. *Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics*, ISSRE 2023. Used for research evaluation under the [Loghub research terms](https://github.com/logpai/loghub#license).

## Independent pilot

Invite 3–5 consenting developers who did not build the ranker. Ask them to inspect the public demo and (separately, offline) bring a redacted log window from a service they are authorized to share, with a separately recorded cause or "insufficient evidence." Freeze logs and labels before ranking. Run the current and candidate without labels; record supported diagnosis, appropriate abstention, disagreement, time to investigate, and task completion. Share only aggregate results; exclude user, hostname, token and account identifiers. No customer incidents, paid services or live remediation. Do not equate demo visits with incident diagnosis.

Status: no external pilot sessions observed as of the recorded replay. Independent coverage and accuracy remain unverified.
