export type SandboxReport = {
  samples?: {time: string; latency: number; carried_forward?: boolean}[];
  windows?: ScoreWindow[];
  decision?: DecisionCode;
  incident_id: string;
  cutoff: string;
  uncertain: boolean;
  next_observation: string;
  candidates: {service: string; mechanism: string; rank_points: number; support: string[]; counter: string[]}[];
  evidence: {id: string; service: string; time: string; message: string; event_time?: string; excluded_from_scoring?: string}[];
};

export type DecisionCode = "no_matches" | "nonpositive" | "tie" | "ranked";
type ScoreWindow = Pick<SandboxReport,"cutoff"|"uncertain"|"candidates"|"next_observation"> & {decision:DecisionCode; visible_evidence_ids?: string[]; excluded_evidence?: Record<string,string>};

export function observationWindow(report: SandboxReport, index: number) {
  const window = report.windows?.[index] ?? report;
  const snapshot = report.windows?.[index];
  const visible = snapshot?.visible_evidence_ids ? new Set(snapshot.visible_evidence_ids) : null;
  const evidence = report.evidence.filter(row => visible ? visible.has(row.id) : Date.parse(row.time) <= Date.parse(window.cutoff))
    .map(row => snapshot?.excluded_evidence ? {...row, excluded_from_scoring: snapshot.excluded_evidence[row.id]} : row);
  return {...window, evidence};
}

export const INVESTIGATION_TIMEOUT_MS = 12000;

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function timestamp(value: unknown): boolean {
  return typeof value === "string" && Number.isFinite(Date.parse(value));
}

export function readSandboxReport(value: unknown): SandboxReport {
  if (!record(value) || typeof value.incident_id !== "string" || !value.incident_id
      || !timestamp(value.cutoff) || typeof value.uncertain !== "boolean"
      || typeof value.next_observation !== "string" || !Array.isArray(value.evidence)
      || !Array.isArray(value.candidates)) {
    throw new Error("The Python API returned an incomplete investigation.");
  }
  const cutoff = Date.parse(value.cutoff as string);
  const evidence = new Set<string>();
  for (const row of value.evidence) {
    if (!record(row) || typeof row.id !== "string" || evidence.has(row.id)
        || !timestamp(row.time) || Date.parse(row.time as string) > cutoff
        || typeof row.service !== "string" || typeof row.message !== "string") {
      throw new Error("The Python API returned invalid evidence.");
    }
    evidence.add(row.id);
  }
  function validateCandidates(items:unknown[], uncertain:boolean, boundary:number) {
    const allowed = new Set((value as SandboxReport).evidence.filter(row => Date.parse(row.time) <= boundary).map(row => row.id));
    const references = (ids: unknown) => Array.isArray(ids) && ids.every(id => allowed.has(id));
    if ((!uncertain && !items.length) || items.some(item =>
      !record(item) || typeof item.service !== "string" || typeof item.mechanism !== "string"
      || !references(item.support) || !references(item.counter)
      || item.rank_points !== (item.support as unknown[]).length - (item.counter as unknown[]).length)) {
      throw new Error("The Python API returned invalid ranked explanations.");
    }
  }
  validateCandidates(value.candidates,value.uncertain,cutoff);
  if (value.samples !== undefined && (!Array.isArray(value.samples) || value.samples.some(sample =>
    !record(sample) || !timestamp(sample.time) || Date.parse(sample.time as string) > cutoff
    || typeof sample.latency !== "number" || !Number.isFinite(sample.latency) || sample.latency < 0))) {
    throw new Error("The Python API returned invalid telemetry.");
  }
  if (value.windows !== undefined) {
    if (!Array.isArray(value.windows) || !Array.isArray(value.samples) || value.windows.length !== value.samples.length) {
      throw new Error("The Python API returned mismatched observation windows.");
    }
    const samples = value.samples;
    value.windows.forEach((window, index) => {
      if (!record(window) || window.cutoff !== samples[index].time || !Array.isArray(window.candidates)
          || typeof window.uncertain !== "boolean" || typeof window.next_observation !== "string"
          || !["no_matches","nonpositive","tie","ranked"].includes(String(window.decision))
          || window.uncertain !== (window.decision !== "ranked")) {
        throw new Error("The Python API returned invalid observation windows.");
      }
      validateCandidates(window.candidates,window.uncertain,Date.parse(samples[index].time));
    });
  }
  return value as SandboxReport;
}
