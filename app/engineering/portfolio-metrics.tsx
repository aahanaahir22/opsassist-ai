"use client";

import { useState } from "react";
import data from "@/public/engineering/portfolio-metrics.json";

const versions = { reference: "Current rules", candidate: "Experimental rules" };
const splitLabels = { test: "Test", development: "Development", validation: "Validation" };
const totals = {
  cases: 0, answerable: 0, answered: 0, top1_hits: 0, correct_answers: 0,
  healthy: 0, healthy_false_diagnoses: 0, appropriate_abstentions: 0,
};
const dimensions = {
  split: [...new Set(data.cells.map(row => row.split))],
  family: [...new Set(data.cells.map(row => row.family))].sort(),
  freshness: [...new Set(data.cells.map(row => row.freshness))].sort(),
};

type Dimension = keyof typeof dimensions;
const filters: { key: Dimension; label: string; all: string }[] = [
  { key: "split", label: "Dataset split", all: "All splits" },
  { key: "family", label: "Incident family", all: "All families" },
  { key: "freshness", label: "Source freshness", all: "All freshness classes" },
];

function ratio(numerator: number, denominator: number) {
  return denominator
    ? `${numerator}/${denominator} (${Math.round(100 * numerator / denominator)}%)`
    : "No eligible cases";
}

export function PortfolioMetrics({ csv, json, raw }: { csv: string; json: string; raw: string }) {
  const [selection, setSelection] = useState({ split: "test", family: "", freshness: "" });
  const [ranker, setRanker] = useState("");
  const matching = data.cells.filter(cell => filters.every(({ key }) =>
    !selection[key] || cell[key] === selection[key]));
  const ranks = (Object.keys(versions) as (keyof typeof versions)[])
    .filter(name => !ranker || name === ranker)
    .map(name => ({
      name,
      ...matching.filter(cell => cell.ranker === name).reduce((acc, row) => ({
        cases: acc.cases + row.cases,
        answerable: acc.answerable + row.answerable,
        answered: acc.answered + row.answered,
        top1_hits: acc.top1_hits + row.top1_hits,
        correct_answers: acc.correct_answers + row.correct_answers,
        healthy: acc.healthy + row.healthy,
        healthy_false_diagnoses: acc.healthy_false_diagnoses + row.healthy_false_diagnoses,
        appropriate_abstentions: acc.appropriate_abstentions + row.appropriate_abstentions,
      }), totals),
    }));

  return (
    <section id="diagnosis-metrics" aria-labelledby="portfolio-metrics">
      <h2 id="portfolio-metrics">Diagnosis benchmark</h2>
      <p>{data.manifest.cases} project-authored incidents in {data.manifest.groups} scenario groups.
        The current rules and an experimental candidate saw the same logged observations.
        The experiment shares vocabulary with the corpus and awaits independent validation.</p>
      <div className="review-filters">
        {filters.map(({ key, label, all }) => (
          <label key={key}>{label}
            <select value={selection[key]} onChange={event =>
              setSelection({ ...selection, [key]: event.target.value })}>
              <option value="">{all}</option>
              {dimensions[key].map(option => <option key={option} value={option}>
                {key === "split" ? splitLabels[option as keyof typeof splitLabels] : option}
              </option>)}
            </select>
          </label>
        ))}
        <label>Ranker
          <select value={ranker} onChange={event => setRanker(event.target.value)}>
            <option value="">Compare both</option>
            {Object.entries(versions).map(([key, label]) =>
              <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
      </div>
      <p role="status">{ranks[0].cases} incidents match these filters.</p>
      {ranks[0].cases > 0 && (
        <div className="review-table">
          <table>
            <caption>Results by ranker for the selected incidents</caption>
            <thead>
              <tr><th scope="col">Metric</th>{ranks.map(row =>
                <th key={row.name} scope="col">{versions[row.name]}</th>)}</tr>
            </thead>
            <tbody>
              <tr><th scope="row">Correct first choice</th>{ranks.map(row =>
                <td key={row.name}>{ratio(row.top1_hits, row.answerable)}</td>)}</tr>
              <tr><th scope="row">Answer coverage</th>{ranks.map(row =>
                <td key={row.name}>{ratio(row.answered, row.cases)}</td>)}</tr>
              <tr><th scope="row">Correct among answers</th>{ranks.map(row =>
                <td key={row.name}>{ratio(row.correct_answers, row.answered)}</td>)}</tr>
              <tr><th scope="row">Appropriate abstentions</th>{ranks.map(row =>
                <td key={row.name}>{ratio(row.appropriate_abstentions, row.cases - row.answerable)}</td>)}</tr>
              <tr><th scope="row">False diagnoses on healthy runs</th>{ranks.map(row =>
                <td key={row.name}>{ratio(row.healthy_false_diagnoses, row.healthy)}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}
      <p>The synthetic incident cutoff was <time dateTime={data.case_cutoff}>{data.case_cutoff.slice(0, 10)}</time>.
        The SQL batch received {data.observation_counts.input} observations and counted separately
        the {data.observation_counts.duplicate} duplicates and {data.observation_counts.stale_source_time} stale source events.
        The live sandbox uses the current rules.</p>
      <div className="review-links">
        <a href={csv} download>Download SQL results (CSV)</a>
        <a href={json} download>Download metrics and manifest (JSON)</a>
        <a href={raw} download>Download per-case test results (JSON)</a>
      </div>
    </section>
  );
}
