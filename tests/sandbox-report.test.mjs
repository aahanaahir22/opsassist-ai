import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { readSandboxReport } from "../lib/sandbox-report.ts";

const sample = JSON.parse(readFileSync(new URL("../lib/checkout-sample-diagnosis.json", import.meta.url)));
test("the recorded fixture returns the checkout hypothesis and reproducible evidence links", () => {
  const report = readSandboxReport(sample);
  assert.equal(report.incident_id, "recorded-checkout");
  assert.equal(report.candidates[0].mechanism, "connection pool exhaustion");
  assert.equal(report.candidates[0].rank_points, report.candidates[0].support.length - report.candidates[0].counter.length);
  assert.equal(report.samples.at(-1).latency, 1240);
});
test("the report boundary rejects missing evidence, future events and invalid telemetry", () => {
  const missing = structuredClone(sample);
  missing.candidates[0].support.push("missing");
  assert.throws(() => readSandboxReport(missing), /ranked explanations/);
  const future = structuredClone(sample);
  future.evidence[0].time = "2099-01-01T00:00:00Z";
  assert.throws(() => readSandboxReport(future), /invalid evidence/);
  const invalid = structuredClone(sample);
  invalid.samples[0].latency = -1;
  assert.throws(() => readSandboxReport(invalid), /invalid telemetry/);
  assert.throws(() => readSandboxReport({}), /incomplete investigation/);
});

test("moving the cutoff hides future logs and rewinds the scored diagnosis", async () => {
  const {observationWindow} = await import("../lib/sandbox-report.ts");
  const report = readSandboxReport(sample);
  const start = observationWindow(report,0);
  assert.equal(start.cutoff,report.samples[0].time);
  assert.equal(start.evidence.length,0);
  assert.equal(start.decision,"no_matches");
  const last = observationWindow(report,report.samples.length-1);
  assert.equal(last.cutoff,report.samples.at(-1).time);
  assert.equal(last.evidence.at(-1).time,"2026-08-29T09:43:18Z");
  assert.equal(last.decision,"ranked");
  const tampered = structuredClone(sample);
  tampered.windows[0].candidates = tampered.candidates;
  assert.throws(()=>readSandboxReport(tampered),/invalid ranked explanations/);
});
