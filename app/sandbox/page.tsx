"use client";
import Link from "next/link";
import {Activity, ArrowUpRight, Play, Radio, ScanLine} from "lucide-react";
import {Trace} from "./trace";
import recorded from "@/lib/checkout-sample-diagnosis.json";
import {readSandboxReport, INVESTIGATION_TIMEOUT_MS, type SandboxReport} from "@/lib/sandbox-report";
import "./workspace.css";
import { useRef, useState } from "react";
import { OpsAssistApi } from "@/lib/opsassist-api";
import { useOpsAssistAuth } from "../auth-provider";

export default function Sandbox() {
  const auth = useOpsAssistAuth();
  const api = new OpsAssistApi(auth.getAccessToken);
  const durable = Boolean(process.env.NEXT_PUBLIC_API_BASE_URL);
  const [liveReport, setReport] = useState<SandboxReport>();
  const report = liveReport ?? recorded;
  const [investigating, setInvestigating] = useState(false);
  const [investigationError, setInvestigationError] = useState("");
  const investigation = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [simulation, setSimulation] = useState("");
  const [runbooks,setRunbooks] = useState<string[]>([]);
  const [audit,setAudit] = useState<string[]>([]);
  const [approval, setApproval] = useState("");
  const [execution, setExecution] = useState("");
  const [verification, setVerification] = useState("");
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
    setRunbooks([]); setAudit([]); setReport(undefined); setSimulation(""); setApproval(""); setExecution(""); setVerification("");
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
    <div className="desk-body"><header className="desk-hero"><div className="desk-intro">
      <div className="desk-eyebrow"><Radio size={17}/> Investigation sandbox</div>
      <h1>Trace the<br/><em>incident.</em></h1>
      <p>Run a synthetic checkout workload. Follow the latency spike to the service logs and inspect the evidence behind each diagnosis.</p>
      <button className="desk-run" disabled={busy || investigating} onClick={investigate}><Play size={16} fill="currentColor"/>{investigating ? "Running investigation…" : "Run investigation"}</button>
      {investigating && <button className="desk-secondary" type="button" onClick={()=>investigation.current?.abort()}>Cancel live run</button>}
      {liveReport && <button className="desk-secondary" disabled={busy} onClick={()=>setReport(undefined)}>Back to recorded sample</button>}
      <small role="status">{liveReport ? "Live Python API · synthetic workload"
        : investigating ? "Waiting for the Python API · recorded sample remains available"
        : "Recorded sample · synthetic checkout incident"}</small>
    </div>
    {report.samples?.length ?
      <Trace key={report.incident_id} samples={report.samples} recorded={!liveReport}/> :
      <section className="trace-panel">This run returned no checkout latency samples.</section>}
    </header>
    <Link className="desk-proof" href="/engineering">Engineering evidence &amp; failure cases ↗</Link>
    {investigationError && <div className="desk-alert" role="alert"><p>{investigationError} You’re viewing the recorded sample.</p><a href="#investigation-results">Inspect recorded evidence</a></div>}
    {error && <p className="desk-alert" role="alert">{error} You can still explore the recorded sample.</p>}
    <section className="desk-results" id="investigation-results"><div className="desk-eyebrow"><ScanLine size={17}/>{liveReport ? "Live diagnosis" : "Recorded diagnosis"}</div>
      <h2>{report.uncertain ? "Evidence is inconclusive" : "Ranked explanations"}</h2>
      <p className="desk-id">Incident {report.incident_id} · observations through <time dateTime={report.cutoff}>{report.cutoff}</time></p>
      <p className="desk-scoring">Rank points = matching observations − healthy observations from the same service. Evidence ties or insufficient support can produce an abstention. Points are rule weights, without a calibrated probability.</p>
      {report.candidates.length > 0 && <ol>{report.candidates.map((candidate,index)=><li key={candidate.service+candidate.mechanism}>
      <strong>{index + 1}. {candidate.service} · {candidate.mechanism}</strong>
      <p>{candidate.rank_points} {candidate.rank_points === 1 ? "point" : "points"} · {candidate.support.length} supporting − {candidate.counter.length} counter</p>
      <p>Supporting logs {candidate.support.map(id=><a key={id} href={'#log-'+id}>{id.slice(0,8)} </a>)}</p>
      <p>Counter-signals {candidate.counter.length ? candidate.counter.map(id=><a key={id} href={'#log-'+id}>{id.slice(0,8)} </a>) : "None observed for this service."}</p>
      </li>)}</ol>}
      {!liveReport && <aside className="desk-next"><b>Alternative examined: payment provider outage</b>
        The <a href={'#log-'+recorded.evidence.find(row=>row.service === "payment")?.id}>payment timeout</a> was downstream of checkout. A <a href={'#log-'+recorded.evidence.find(row=>row.service === "provider")?.id}>successful provider probe</a> weakens this alternative. One probe cannot rule out a partial outage.
      </aside>}
      <aside className="desk-next"><b>Next observation</b>{report.next_observation}</aside><h2>Observed service logs</h2>
      <ul className="desk-logs">{report.evidence.map(e=><li id={'log-'+e.id} key={e.id}><time title={e.time}>{new Date(e.time).toISOString().slice(11,19)} UTC</time><b>{e.service}</b><code>{e.message}</code></li>)}</ul>
      {durable && liveReport && !report.uncertain && <section><h2>Simulated remediation</h2><p>Review the pool evidence and rollback preconditions before approval.</p>
      <button disabled={busy} onClick={()=>run(async()=>setRunbooks((await api.searchKnowledge(report.candidates[0].mechanism,["checkout"])).map(row=>row.document_id+" · "+row.section)))}>Retrieve runbooks</button>
      <ul>{runbooks.map((r,i)=><li key={i}>{r}</li>)}</ul>
      <button disabled={busy || !!simulation} onClick={()=>run(async()=>setSimulation((await api.simulate(report.incident_id)).id))}>Simulate rollback</button>
      {simulation && <button disabled={busy || !!approval} onClick={()=>run(async()=>setApproval((await api.approve(report.incident_id, simulation)).id))}>Approve simulated rollback</button>}
      {approval && <button disabled={busy || !!execution} onClick={()=>run(async()=>setExecution((await api.execute(report.incident_id, simulation, approval)).id))}>Execute in simulator</button>}
      {execution && <button disabled={busy} onClick={()=>run(async()=>{const v=await api.verify(report.incident_id,execution);setVerification(v.state+" · "+v.windows_observed+" observed windows")})}>Verify recovery</button>}
      <p role="status">{verification}</p>
      <button disabled={busy} onClick={()=>run(async()=>setAudit((await api.audit(report.incident_id)).map(row=>row.event_type)))}>Read persisted audit</button>
      <ul>{audit.map((r,i)=><li key={i}>{r}</li>)}</ul></section>}
    </section></div></main>;
}
