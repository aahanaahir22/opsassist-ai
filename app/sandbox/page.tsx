"use client";
import Link from "next/link";
import {Activity, ArrowUpRight, Play, Radio, ScanLine} from "lucide-react";
import { investigationHref, runtimeProfile } from "@/lib/runtime-profile";
import {Trace} from "./trace";
import drills from "@/lib/service-drill-examples.json";
import release from "@/data/evaluation/review-release.json";
import recorded from "@/lib/checkout-sample-diagnosis.json";
import {readSandboxReport, observationWindow, INVESTIGATION_TIMEOUT_MS, type SandboxReport} from "@/lib/sandbox-report";
import "./workspace.css";
import { useRef, useState } from "react";
import { OpsAssistApi, type Simulation, type Verification } from "@/lib/opsassist-api";
import { useOpsAssistAuth } from "../auth-provider";

const stats = release.benchmarks.paired_drills;

export default function Sandbox() {
  const auth = useOpsAssistAuth();
  const api = new OpsAssistApi(auth.getAccessToken);
  const durable = runtimeProfile === "durable";
  const [liveReport, setReport] = useState<SandboxReport>();
  const [exampleId, setExampleId] = useState("");
  const example = drills.find(item => item.case.id === exampleId);
  const visibleDrill = liveReport ? undefined : example;
  const report: SandboxReport = liveReport ?? (visibleDrill?.report ?? recorded) as SandboxReport;
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
  const decisive = liveReport && report.windows?.findIndex(window => window.decision === "ranked");
  const selected = selectedIndex ?? (typeof decisive === "number" && decisive >= 0 ? decisive : Math.max(0, (report.samples?.length ?? 1) - 1));
  const inspection = observationWindow(report, selected);
  const newestLog = inspection.evidence.at(-1);
  function citation(id: string) {
    const row = inspection.evidence.find(item => item.id === id);
    const label = row ? row.service + " · " + row.message.slice(0, 70) + " · " + utc(row.time) : id;
    return <a key={id} href={"#log-"+id} title={id} onClick={() => document.getElementById("log-"+id)?.focus()}>{label}</a>;
  }
  const utc = (time: string) => new Date(time).toISOString().slice(11, 19) + " UTC";
  const explanation = {
    no_matches: "Abstained because no log matched a diagnostic rule.",
    nonpositive: "Abstained because the leading candidate has zero or negative points.",
    tie: "Abstained because multiple candidates share the highest score.",
    ranked: "Ranked because one candidate has a positive score and leads outright.",
  };
  const [investigating, setInvestigating] = useState(false);
  const [investigationError, setInvestigationError] = useState("");
  const investigation = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [simulation, setSimulation] = useState<Simulation>();
  const [capacity, setCapacity] = useState("28");
  const [runbooks,setRunbooks] = useState<string[]>([]);
  const [audit,setAudit] = useState<string[]>([]);
  const [approval, setApproval] = useState("");
  const [execution, setExecution] = useState("");
  const [verification, setVerification] = useState<Verification>();
  async function run(task: () => Promise<void>) {
    setBusy(true); setError("");
    try { await task(); } catch(e) { setError(e instanceof Error ? e.message : "Service unavailable"); }
    finally { setBusy(false); }
  }
  async function investigate() {
    if (investigation.current) return;
    const request = new AbortController();
    const deadline = AbortSignal.timeout(INVESTIGATION_TIMEOUT_MS);
    const signal = AbortSignal.any([request.signal, deadline]);
    investigation.current = request;
    setInvestigating(true);
    setInvestigationError("");
    setError("");
    setExampleId("");
    setRunbooks([]); setAudit([]); setReport(undefined); setSelectedIndex(null); setSimulation(undefined); setApproval(""); setExecution(""); setVerification(undefined);
    try {
      let payload: unknown;
      if (durable) {
        const incident = await api.launchFresh(signal);
        const details = await api.investigate(incident.id, signal);
        payload = details.diagnosis;
      } else {
        const response = await fetch("/api/sandbox", {method:"POST", signal});
        if (!response.ok) throw new Error(`The Python API returned HTTP ${response.status}.`);
        payload = await response.json();
      }
      signal.throwIfAborted();
      setReport(readSandboxReport(payload));
      setSelectedIndex(null);
    } catch (e) {
      if (request.signal.aborted) return;
      setInvestigationError(deadline.aborted
        ? "The Python API didn’t respond within 12 seconds. It may still be starting."
        : e instanceof TypeError ? "The browser couldn’t reach the Python API."
        : "The live investigation could not be loaded.");
    } finally {
      investigation.current = null;
      setInvestigating(false);
    }
  }
  return <main className="incident-desk">
    <nav className="desk-nav"><Link href="/" className="desk-brand"><Activity aria-hidden="true"/>OpsAssist <b>AI</b></Link><Link href="/">Explore sample replay <ArrowUpRight size={16}/></Link></nav>
    <div className="desk-body">
    <section className="desk-proof-strip" aria-label="Measured engineering results">
      <div><b>{stats.runs} HTTP drills</b><span>{stats.correct_faults}/{stats.fault_runs} fault diagnoses · previously {stats.baseline.correct_faults}/{stats.fault_runs} on the same inputs</span></div>
      <div><label htmlFor="drill-example">Inspect captured evidence</label>
      <select id="drill-example" disabled={busy || investigating} value={liveReport ? "live" : exampleId} onChange={e=>{
        setReport(undefined); setExampleId(e.target.value); setSelectedIndex(null); setInvestigationError(""); setError("");
      }}><option value="">Recorded checkout timeline</option>{liveReport && <option value="live" disabled>Current live investigation</option>}{drills.map(item=><option key={item.case.id} value={item.case.id}>{item.title}</option>)}</select></div>
      <Link href="/engineering/opsassist-proof.zip" prefetch={false} download>Download code + raw evidence</Link>
    </section>
    <header className="desk-hero"><div className="desk-intro">
      <div className="desk-eyebrow"><Radio size={17}/> Investigation sandbox</div>
      <h1>Trace the<br/><em>incident.</em></h1>
      <p>Run a synthetic checkout workload. Follow the latency spike to the service logs and inspect the evidence behind each diagnosis.</p>
      {runtimeProfile === "static" ? <Link className="desk-run" href={investigationHref}>Run a fresh investigation</Link> :
        <button className="desk-run" disabled={busy || investigating || (durable && auth.configured && !auth.authenticated)} onClick={investigate}><Play size={16} fill="currentColor"/>{investigating ? "Running investigation…" : investigationError ? "Retry investigation" : "Run investigation"}</button>}
      {investigating && <button className="desk-secondary" type="button" onClick={()=>{investigation.current?.abort();setInvestigationError("Stopped waiting. The server may still finish the run.")}}>Cancel live run</button>}
      {liveReport && <button className="desk-secondary" disabled={busy} onClick={()=>{setReport(undefined);setSelectedIndex(null)}}>Back to recorded sample</button>}
      {durable && auth.configured && !auth.authenticated && <button type="button" onClick={() => void auth.login()}>Sign in for protected workflows</button>}
      <small role="status">{liveReport ? "Live Python API · synthetic workload"
        : investigating ? "Waiting for the Python API · recorded sample remains available"
        : visibleDrill ? "Captured HTTP drill · controlled conditions"
        : "Recorded sample · synthetic checkout incident"}</small>
    </div>
    {visibleDrill ? <section className="trace-panel" aria-label="Captured checkout HTTP requests">
      <div className="trace-top"><span><i/>Checkout HTTP requests</span><small>CAPTURED DRILL</small></div>
      <h2 className="drill-title">{visibleDrill.title}</h2>
      <p>Measured loopback responses from the local checkout service.</p>
      <ul className="drill-requests">{visibleDrill.case.http_statuses.map((status, index)=>
        <li key={index}><span>Request {index+1}</span><b>HTTP {status}</b><span>{visibleDrill.case.request_ms[index].toFixed(2)} ms</span></li>
      )}</ul>
      <p><b>Expected</b> {visibleDrill.case.expected?.join(" · ") ?? "Healthy checkout"}</p>
    </section> : report.samples?.length ?
      <Trace key={report.incident_id} samples={report.samples} recorded={!liveReport} index={selected} setIndex={setSelectedIndex}/> :
      <section className="trace-panel">This run returned no checkout latency samples.</section>}
    </header>
    <Link className="desk-proof" href="/engineering">Engineering evidence &amp; failure cases ↗</Link>
    {investigationError && <div className="desk-alert" role="alert"><p>{investigationError} You’re viewing the recorded sample.</p><a href="#investigation-results">Inspect recorded evidence</a></div>}
    {error && <p className="desk-alert" role="alert">{error} You can still explore the recorded sample.</p>}
    <section className="desk-results" id="investigation-results"><div className="desk-eyebrow"><ScanLine size={17}/>{liveReport ? "Live diagnosis" : visibleDrill ? "Captured drill diagnosis" : "Recorded diagnosis"}</div>
      <h2>{inspection.uncertain ? "Evidence is inconclusive" : "Ranked explanations"}</h2>
      <p className="desk-id">Incident {report.incident_id} · cutoff <time dateTime={inspection.cutoff}>{utc(inspection.cutoff)}</time></p>
      <p className="desk-scoring">Each unique rule-matching log adds +1. Matching recovery evidence for the same failure and instance subtracts 1. Historical logs marked below contribute zero. A winner must score above zero and lead outright. These rule weights have no probability interpretation.</p>
      {!report.windows && !visibleDrill && <p>The API provided a single diagnosis at the final cutoff. Scrubbing changes the chart only.</p>}
      {liveReport && inspection.cutoff !== report.cutoff && <p><button onClick={() => setSelectedIndex((report.samples?.length ?? 1) - 1)}>Inspect latest observation</button></p>}
      <p className="desk-id">{inspection.evidence.length} logs at this cutoff · {newestLog ? "latest log "+utc(newestLog.time) : "no logs yet"}</p>
      {inspection.decision && <p>{explanation[inspection.decision]}</p>}
      {inspection.candidates.length > 0 && <ol>{inspection.candidates.map((candidate,index)=><li key={candidate.service+candidate.mechanism}>
      <strong>{index + 1}. {candidate.service} · {candidate.mechanism}</strong>
      <p>{candidate.support.length} × (+1) + {candidate.counter.length} × (−1) = {candidate.rank_points} {candidate.rank_points === 1 ? "point" : "points"}</p>
      <p>Supporting logs {candidate.support.map(citation)}</p>
      <p>Counter-signals {candidate.counter.length ? candidate.counter.map(citation) : "None observed for this service."}</p>
      </li>)}</ol>}
      {!liveReport && !visibleDrill && inspection.evidence.some(row=>row.service === "provider") && <aside className="desk-next"><b>Alternative examined: payment provider outage</b>
        The <a href={'#log-'+recorded.evidence.find(row=>row.service === "payment")?.id}>payment timeout</a> was downstream of checkout. A <a href={'#log-'+recorded.evidence.find(row=>row.service === "provider")?.id}>successful provider probe</a> weakens this alternative. One probe cannot rule out a partial outage.
      </aside>}
      <aside className="desk-next"><b>Next observation</b>{inspection.next_observation}</aside><h2>Observed service logs</h2>
      {!inspection.evidence.length && <p>No service logs arrived by this observation.</p>}
      <ul className="desk-logs">{inspection.evidence.map(e=><li id={'log-'+e.id} key={e.id} tabIndex={-1}><time title={e.time}>{new Date(e.time).toISOString().slice(11,19)} UTC</time><b>{e.service}</b><code>{e.message}{e.excluded_from_scoring && <small className="desk-excluded">
        Excluded from scoring · {e.excluded_from_scoring === "stale_source_time" ? "source event older than five minutes" : "message describes a previous pod or container"}
        {e.event_time && <> · source <time dateTime={e.event_time}>{utc(e.event_time)}</time></>}
      </small>}</code></li>)}</ul>
      {durable && liveReport && inspection.cutoff === report.cutoff && !report.uncertain && <section><h2>Simulated remediation</h2><p>Review the pool evidence and rollback preconditions before approval.</p>
      <button disabled={busy} onClick={()=>run(async()=>setRunbooks((await api.searchKnowledge(report.candidates[0].mechanism,["checkout"])).map(row=>row.document_id+" · "+row.section)))}>Retrieve runbooks</button>
      <ul>{runbooks.map((r,i)=><li key={i}>{r}</li>)}</ul>
      <button disabled={busy || !!simulation} onClick={()=>run(async()=>setSimulation(await api.simulate(report.incident_id)))}>Simulate rollback</button>
      <label>Pool capacity <input type="number" min="1" max="200" value={capacity} onChange={event => setCapacity(event.target.value)} /></label>
      <button disabled={busy || !!approval || !Number.isInteger(Number(capacity)) || Number(capacity) < 1 || Number(capacity) > 200} onClick={() => run(async () => setSimulation(await api.simulate(report.incident_id, Number(capacity))))}>Simulate pool change</button>
      {simulation && <section aria-label="Simulation details">
      <h3>{simulation.action.target_service} · {simulation.action.action_type.replaceAll("_", " ")}</h3>
      <p>Investigation revision {simulation.investigation_revision}</p>
      <ul>{Object.entries(simulation.action.parameters).map(([name,value]) => <li key={name}>{name.replaceAll("_"," ")} · {String(value)}</li>)}</ul>
      <p>Affects {simulation.blast_radius.join(", ")} · {simulation.expected_downtime_seconds} seconds estimated downtime</p>
      <p>{simulation.estimate_label}</p>
      <h4>Assumptions and preconditions</h4><ul>{[...simulation.assumptions,...simulation.preconditions].map(item => <li key={item}>{item}</li>)}</ul>
      <h4>Verification thresholds</h4><ul>{Object.entries(simulation.verification_thresholds).map(([name,value]) => <li key={name}>{name.replaceAll("_"," ")} · {value}</li>)}</ul>
      </section>}
      {simulation && <button disabled={busy || !!approval} onClick={()=>run(async()=>setApproval((await api.approve(report.incident_id, simulation.id)).id))}>Approve simulated change</button>}
      {approval && <button disabled={busy || !!execution} onClick={()=>run(async()=>setExecution((await api.execute(report.incident_id, simulation!.id, approval)).id))}>Execute in simulator</button>}
      {execution && <button disabled={busy} onClick={()=>run(async()=>{setVerification(await api.verify(report.incident_id,execution))})}>Verify recovery</button>}
      {verification && <><p role="status">{verification.state} · {verification.windows_observed}/{verification.windows_required} observed windows</p>
      <ul>{Object.entries(verification.conditions).map(([check, passed]) => <li key={check}>{check.replaceAll("_", " ")} · {passed ? "Pass" : "Pending or failed"}</li>)}</ul>
      <ol>{verification.observed_windows.map(window => <li key={window.simulator_tick}>{utc(new Date(window.observed_at * 1000).toISOString())} · {window.latency_p95_ms} ms p95 · {window.error_rate_pct.toFixed(1)}% errors · {window.pool_occupancy_pct.toFixed(1)}% pool occupancy</li>)}</ol></>}
      <button disabled={busy} onClick={()=>run(async()=>setAudit((await api.audit(report.incident_id)).map(row=>row.event_type)))}>Read persisted audit</button>
      <ul>{audit.map((r,i)=><li key={i}>{r}</li>)}</ul></section>}
    </section></div></main>;
}
