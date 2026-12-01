export type SandboxReport = {
  samples?: {time: string; latency: number}[];
  incident_id: string;
  cutoff: string;
  uncertain: boolean;
  next_observation: string;
  candidates: {service: string; mechanism: string; rank_points: number; support: string[]; counter: string[]}[];
  evidence: {id: string; service: string; time: string; message: string}[];
};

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
  const references = (ids: unknown) => Array.isArray(ids) && ids.every(id => evidence.has(id));
  if ((!value.uncertain && !value.candidates.length) || value.candidates.some(item =>
    !record(item) || typeof item.service !== "string" || typeof item.mechanism !== "string"
    || !Number.isInteger(item.rank_points) || !references(item.support) || !references(item.counter))) {
    throw new Error("The Python API returned invalid ranked explanations.");
  }
  if (value.samples !== undefined && (!Array.isArray(value.samples) || value.samples.some(sample =>
    !record(sample) || !timestamp(sample.time) || Date.parse(sample.time as string) > cutoff
    || typeof sample.latency !== "number" || !Number.isFinite(sample.latency) || sample.latency < 0))) {
    throw new Error("The Python API returned invalid telemetry.");
  }
  return value as SandboxReport;
}
