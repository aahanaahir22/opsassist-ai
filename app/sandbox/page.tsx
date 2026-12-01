"use client";
import Link from "next/link";
import {Activity, ArrowUpRight, Play, Radio, ScanLine} from "lucide-react";
import {Trace, type Sample} from "./trace";
import recorded from "@/lib/checkout-replay.json";
import "./workspace.css";
import { useState } from "react";
import { OpsAssistApi } from "@/lib/opsassist-api";
import { useOpsAssistAuth } from "../auth-provider";

type Report = {
  samples?: Sample[]; incident_id: string; cutoff: string; uncertain: boolean; next_observation: string;
  candidates: {service: string; mechanism: string; rank_points: number; support: string[]; counter: string[]}[];
  evidence: {id: string; service: string; time: string; message: string}[];
};
export default function Sandbox() {
  const auth = useOpsAssistAuth();
  const api = new OpsAssistApi(auth.getAccessToken);
  const durable = Boolean(process.env.NEXT_PUBLIC_API_BASE_URL);
  const [report, setReport] = useState<Report>();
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
    setRunbooks([]); setAudit([]); setReport(undefined); setSimulation(""); setApproval(""); setExecution(""); setVerification("");
    if (durable) {
      const incident = await api.launchFresh();
      const details = await api.investigate(incident.id);
      if (!details.diagnosis) throw new Error("Backend returned no evidence packet.");
      setReport(details.diagnosis as Report);
    } else {
      const response = await fetch("/api/sandbox", {method:"POST",signal:AbortSignal.timeout(15000)});
      if (!response.ok) throw new Error("The investigation service is unavailable.");
      setReport(await response.json());
    }
  }
  return <main className="incident-desk">
    <nav className="desk-nav"><Link href="/" className="desk-brand"><Activity aria-hidden="true"/>OpsAssist <b>AI</b></Link><Link href="/">Explore sample replay <ArrowUpRight size={16}/></Link></nav>
    <div className="desk-body"><header className="desk-hero"><div className="desk-intro">
      <div className="desk-eyebrow"><Radio size={17}/> Investigation sandbox</div>
      <h1>Trace the<br/><em>incident.</em></h1>
      <p>Run a synthetic checkout workload. Follow the latency spike to the service logs and inspect the evidence behind each diagnosis.</p>
      <button className="desk-run" disabled={busy} onClick={()=>run(investigate)}><Play size={16} fill="currentColor"/>{busy ? "Working…" : "Run investigation"}</button>
      <small role="status">{report ? "Live Python API · synthetic workload"
        : busy ? "Running synthetic workload on the Python API…"
        : "Synthetic sample · run investigation to use the live Python API"}</small>
    </div>
    {report && !report.samples?.length ? <section className="trace-panel">This run returned no checkout latency samples.</section> :
      <Trace key={report?.incident_id || "recorded"} samples={report?.samples || recorded.samples} recorded={!report}/>}
    </header>
    <Link className="desk-proof" href="/engineering">Engineering evidence &amp; failure cases ↗</Link>
    {error && <p className="desk-alert" role="alert">{error} You can still explore the recorded sample.</p>}
    {!report && <section className="desk-empty"><ScanLine size={30}/><div><h2>Investigation results</h2><p>{busy ? "Waiting for observations from the server…" : "Run an investigation to see its ranked explanations and timestamped service logs."}</p></div></section>}
    {report && <section className="desk-results"><div className="desk-eyebrow"><ScanLine size={17}/> Diagnosis</div><h2>{report.uncertain ? "Evidence is inconclusive" : "Ranked explanations"}</h2>
      <p className="desk-id">Incident {report.incident_id} · observations through <time>{report.cutoff}</time></p>
      <ol>{report.candidates.map(c=><li key={c.service+c.mechanism}><strong>{c.service} · {c.mechanism}</strong>
      <p>Supporting logs {c.support.map(id=><a key={id} href={'#log-'+id}>{id.slice(0,8)} </a>)}</p>
      {c.counter.length>0 && <p>Contradicting logs {c.counter.map(id=><a key={id} href={'#log-'+id}>{id.slice(0,8)} </a>)}</p>}</li>)}</ol>
      <aside className="desk-next"><b>Next observation</b>{report.next_observation}</aside><h2>Observed service logs</h2>
      <ul className="desk-logs">{report.evidence.map(e=><li id={'log-'+e.id} key={e.id}><time title={e.time}>{new Date(e.time).toISOString().slice(11,19)} UTC</time><b>{e.service}</b><code>{e.message}</code></li>)}</ul>
      {durable && !report.uncertain && <section><h2>Simulated remediation</h2><p>Review the pool evidence and rollback preconditions before approval.</p>
      <button disabled={busy} onClick={()=>run(async()=>setRunbooks((await api.searchKnowledge(report.candidates[0].mechanism,["checkout"])).map(row=>row.document_id+" · "+row.section)))}>Retrieve runbooks</button>
      <ul>{runbooks.map((r,i)=><li key={i}>{r}</li>)}</ul>
      <button disabled={busy || !!simulation} onClick={()=>run(async()=>setSimulation((await api.simulate(report.incident_id)).id))}>Simulate rollback</button>
      {simulation && <button disabled={busy || !!approval} onClick={()=>run(async()=>setApproval((await api.approve(report.incident_id, simulation)).id))}>Approve simulated rollback</button>}
      {approval && <button disabled={busy || !!execution} onClick={()=>run(async()=>setExecution((await api.execute(report.incident_id, simulation, approval)).id))}>Execute in simulator</button>}
      {execution && <button disabled={busy} onClick={()=>run(async()=>{const v=await api.verify(report.incident_id,execution);setVerification(v.state+" · "+v.windows_observed+" observed windows")})}>Verify recovery</button>}
      <p role="status">{verification}</p>
      <button disabled={busy} onClick={()=>run(async()=>setAudit((await api.audit(report.incident_id)).map(row=>row.event_type)))}>Read persisted audit</button>
      <ul>{audit.map((r,i)=><li key={i}>{r}</li>)}</ul></section>}
    </section>}</div></main>;
}
