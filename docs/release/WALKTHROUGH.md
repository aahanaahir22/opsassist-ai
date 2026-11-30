# 105-second recording script

Recording gate: record the final walkthrough only when one deployed, authenticated persistent sandbox has passed the entire lifecycle. The preview can demonstrate diagnosis today. The full lifecycle has been verified on isolated local PostgreSQL. Do not combine these into a single incident recording.

| Time | Operator action | Narration |
|---|---|---|
| 0–12 s | Open Investigate a fresh incident on the persistent staging build. | “Checkout is timing out. Can we distinguish local contention from a provider outage using the observations available so far?” |
| 12–27 s | Run investigation. Keep incident ID and UTC cutoff visible. | “This starts a synthetic workload. Each finding refers to a log visible by this cutoff.” |
| 27–48 s | Follow a supporting evidence link and inspect the provider probe. | “A failed pool acquisition supports local contention. The provider returned 200 on this probe. That weakens a blanket provider-outage explanation but cannot establish that every provider request succeeded.” |
| 48–60 s | Show the ranked candidate. Only now reveal the simulator settings from fresh.py. | “The simulator generated demand above a bounded checkout pool. The diagnostic function received the observed messages. When signals are inconclusive, it can abstain.” |
| 60–76 s | Retrieve runbooks, then simulate a rollback. | “These runbooks inform the operator. The proposed action affects a simulator.” |
| 76–93 s | Approve, execute, and verify. Show the actual returned status. | “Approval, execution and verification are separate server transitions. Verification checks fresh simulated request batches.” |
| 93–105 s | Read persisted audit and show the matching incident ID. | “The audit records this run. The benchmark dashboard shows how often the same diagnostic rules answered correctly on a separate small challenge.” |

If the sampled run is ambiguous, show the abstention and next requested observation. Stop there. If verification fails, show the failed state. Do not substitute footage from a different run.
