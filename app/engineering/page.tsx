import Link from "next/link";
import release from "@/data/evaluation/review-release.json";
import { investigationHref } from "@/lib/runtime-profile";
import drill from "@/public/engineering/service-drills.json";
import historicalStress from "@/public/engineering/stress.json";
import currentStress from "@/public/engineering/stress-reviewed.json";
import holdout from "@/public/engineering/checkout-holdout.json";
import candidateLoad from "@/public/engineering/lifecycle-candidate.json";
import load from "@/public/engineering/lifecycle.json";
import "./review.css";

export const metadata = {title:"Engineering evidence · OpsAssist AI"};
const base = process.env.NEXT_PUBLIC_OPSASSIST_PROFILE === "static" ? "/opsassist-ai" : "";
const freshness = release.benchmarks.paired_drills;
const cases = release.benchmarks.challenge;
const file = (name:string) => base+"/engineering/"+name;
export default function EngineeringReview(){
  return <main className="review"><article><nav><Link href="/">OpsAssist AI</Link><Link href={investigationHref}>Open investigation sandbox ↗</Link></nav>
    <header><small>ENGINEERING REVIEW</small><h1>What the evidence supports.</h1>
    <p>The public investigator ranks five recognizable failure mechanisms from timestamped service logs. A separate benchmark scores its answers against labels the investigator never receives.</p></header>
    <section><h2>How a diagnosis is made</h2><p>A Python function generates a bounded checkout workload, collects its logs and passes them to the ranker with an observation cutoff. Later events are excluded. The latency chart plots metrics from that run; the ranking itself uses log text.</p>
    <p>Each matching observation adds one point after deduplicating identical service, timestamp and message triples. Matching recovery evidence can subtract a point. The published benchmark snapshot uses the reviewed ranker revision shown below. Tied leaders, a nonpositive leading score, or no matching signal produce an abstention. Each candidate links to its observations. These points describe rule matches; they have no calibrated probability interpretation.</p>
    <p>The rule pipeline makes each decision reproducible with ordinary Python. The public path makes zero model calls and uses zero model tokens. Hosting and compute costs per request are unmeasured. The recorded workspace illustrates a broader agent workflow; no comparison has established a benefit from eleven agents.</p></section>
    <section><h2>Historical replay fix</h2>
    <p>The current ranker preserves source event timestamps and service-scoped event IDs when the collector supplies them. A retry only votes once. Events older than five minutes at the selected cutoff stay visible but do not vote. The legacy text rule excludes explicit previous-pod or previous-container OOM messages.</p>
    <div className="review-grid">
      <div><b>{freshness.baseline.correct_faults} → {freshness.correct_faults}</b>Correct diagnoses out of {freshness.fault_runs} fault runs</div>
      <div><b>{freshness.baseline.false_positives} → {freshness.false_positives}</b>False alerts out of {freshness.healthy_runs} healthy runs</div>
      <div><b>{freshness.baseline.abstentions} → {freshness.abstentions}</b>Abstentions across {freshness.runs} runs</div>
    </div>
    <p>Both rankers saw the same fresh HTTP drill logs. The earlier ranker is frozen at revision {freshness.baseline_revision}. These paired results test replay handling. Opaque failures still cause abstentions. Unmarked stale text without source metadata can still mislead the ranker.</p>
    <div className="review-links"><a href={file("freshness-drills.json")}>Paired results and timings ↗</a> <a href={file("freshness-logs.zip")}>Captured inputs</a></div></section>
    <section><h2>Ten held-out incidents</h2><div className="review-grid"><div><b>{cases.top1_hits}/{cases.answerable}</b>Correct first choice on answerable cases</div><div><b>{cases.answered}/{cases.n}</b>Cases answered</div><div><b>{cases.correct_among_answered}/{cases.answered}</b>Correct among answers given</div></div>
    <p>Two cases were labeled for abstention. The system also abstained on three answerable cases. It missed an expired certificate described as “peer validity ended yesterday.” This small, authored challenge shares vocabulary with the rules and cannot establish accuracy on production incidents.</p><a href={file("diagnosis.json")}>Inspect every prediction and label ↗</a></section>
    <section><h2>When the evidence changes</h2><p>These six controlled variations all have the same underlying checkout pool failure. They are a sensitivity test, separate from the held-out score.</p>
    {historicalStress.map((row, index)=><details key={row.case}><summary>{row.case}<span>{row.outcome} → {currentStress[index].outcome}</span></summary><p><strong>Archived · {row.observed}.</strong> {row.explanation}</p><p><strong>Reviewed · {currentStress[index].observed}.</strong> {currentStress[index].explanation}</p></details>)}
    <p>In this archived baseline, the timestamp-shifted retry produced a wrong memory-exhaustion diagnosis. Two observations can describe one historical event. Event identity and source-clock quality are open engineering problems here.</p><a href={file("stress.json")}>Inspect stress-test output ↗</a></section>
    <section><h2>Checkout holdout</h2><p>{holdout.top1_hits}/{holdout.answerable} correct first choices on answerable cases. The ranker answered {holdout.answered}/{holdout.n} cases. Opaque pool failures and paraphrased certificate errors still caused abstentions. This is an authored synthetic challenge with separate labels.</p><a href={file("checkout-holdout.json")}>Review predictions and labels ↗</a></section>
    <section><h2>Original service-drill benchmark</h2>
    <p>A local HTTP checkout service emitted these logs and request timings during controlled drills. Two concurrent clients made four checkout requests per run. The runner checked that the actual HTTP responses matched the injected condition before scoring the diagnosis.</p>
    <div className="review-grid">
      <div><b>{drill.correct_faults}/{drill.fault_runs}</b>Faults diagnosed correctly</div>
      <div><b>{drill.abstentions}/{drill.runs}</b>Runs with abstention</div>
      <div><b>{drill.false_positives}/{drill.healthy_runs}</b>False alerts on healthy runs</div>
    </div>
    <p>Pool timeouts and provider throttling were recognized. Opaque errors caused abstentions. Replayed historical errors misled the ranker in {drill.wrong_fault_diagnoses} fault runs. The same noise also triggered false alerts on healthy traffic. These runs repeat five controlled conditions, so the rates describe this drill.</p>
    <p>File ingestion and ranking took {drill.ingest_and_rank_p95_ms} ms p95 over {drill.runs} exports on {drill.environment.system} {drill.environment.architecture} with Python {drill.environment.python}. Full HTTP request timings are reported separately. Inference used no model tokens.</p>
    <div className="review-links"><a href={file("service-drills.json")}>Raw scores and timings ↗</a> <a href={file("opsassist-proof.zip")}>Download code and evidence</a> <a href={file("drill-logs.zip")}>Download emitted logs</a></div></section>
    <section><h2>What passed on PostgreSQL</h2><p>{load.completed_incidents.length} simulated incident lifecycles ran with {load.concurrency} concurrent clients against disposable PostgreSQL 16.2. Diagnosis p95 was {load.operations.diagnose.p95_ms} ms across {load.operations.diagnose.n} calls. Each lifecycle sent two execution requests with the same idempotency key and checked for one committed execution audit event. This measures local staging latency.</p><a href={file("lifecycle.json")}>Read operation counts and latency distributions ↗</a></section>
    <section><h2>Protected workflow candidate</h2><p>{candidateLoad.completed_incidents.length} local PostgreSQL checkouts passed with {candidateLoad.concurrency} concurrent clients. Each made repeated execution and verification requests; audit contained one event for each transition. Candidate diagnosis p95 was {candidateLoad.operations.diagnose.p95_ms} ms across {candidateLoad.operations.diagnose.n} calls.</p><a href={file("lifecycle-candidate.json")}>Download candidate lifecycle output ↗</a></section>
    <section><h2>Reproduce the review</h2><p>Clone the repository and run these commands with Python 3.12. Both run offline using the standard library.</p>
    <pre>python scripts/evaluate_diagnosis.py test --checkout-holdout{"\n"}python scripts/evaluate_evidence_quality.py</pre>
    <div className="review-links"><a href={file("release.json")}>Download benchmark summary</a><a href="https://github.com/aahanaahir22/opsassist-ai">Upstream GitHub repository ↗</a></div><p>Published benchmark snapshot: {release.dataset_version} · source {release.source_revision.slice(0, 7)}. The report includes the sample counts, reproduction commands and raw output names.</p></section>
    <section><h2>Three-minute architecture walkthrough</h2>
    <p><b>0:00–0:45 · Observe.</b> Run a fresh investigation. Follow the latency trace, then open a supporting log. Explain which data updates the chart and which data affects the decision.</p>
    <p><b>0:45–1:30 · Trace the decision.</b> Show the cutoff, one candidate and its evidence references. Show how an equal score triggers abstention. A successful provider probe describes one request and cannot rule out every provider fault.</p>
    <p><b>1:30–2:15 · Challenge it.</b> Open the retried historical message above. Explain how its changed timestamp gave an old failure two votes. Compare that result with the exact-duplicate case.</p>
    <p><b>2:15–3:00 · Defend the boundary.</b> Show the PostgreSQL retry results. Explain why public diagnosis is disposable and why approval, execution and recovery verification are restricted to the persistent staging workflow.</p></section>
  </article></main>;
}
