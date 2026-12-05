"use client";

import { useEffect, useState } from "react";
import replay from "@/lib/checkout-replay.json";

const { samples, logs } = replay;
const peak = Math.max(...samples.map((sample) => sample.latency));
const clock = (timestamp: string) => timestamp.slice(11, 19);

export function IncidentReplay() {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const sample = samples[index];
  const events = logs.filter((log) => log.timestamp <= sample.time);

  useEffect(() => {
    if (!playing) return;
    const nextIndex = index + 1;
    const timer = window.setTimeout(() => {
      setIndex(nextIndex);
      if (nextIndex === samples.length - 1) setPlaying(false);
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [index, playing]);

  return (
    <section className="incident-replay" aria-label="Checkout incident replay">
      <header>Recorded telemetry excerpt <span>UTC</span></header>
      <h2>Checkout latency</h2>
      <p><strong>{sample.latency.toLocaleString("en-US")} ms</strong> p95 at {clock(sample.time)}</p>
      <div className="sample-bars" aria-hidden="true">
        {samples.map((point, i) => (
          <i key={point.time} style={{ height: i <= index ? (100 * point.latency / peak) + "%" : "2px" }} />
        ))}
      </div>
      <label>Observation {index + 1} of {samples.length}
        <input aria-label="Select telemetry observation" type="range" min={0} max={samples.length - 1} value={index}
          onChange={(event) => { setPlaying(false); setIndex(Number(event.target.value)); }} />
      </label>
      <button type="button" onClick={() => {
        if (index === samples.length - 1) setIndex(0);
        setPlaying(!playing);
      }}>{playing ? "Pause replay" : index === samples.length - 1 ? "Replay from start" : "Play replay"}</button>
      <details><summary>Service logs ({events.length})</summary>
        {events.length ? events.map((event) => <p key={event.id}><b>{clock(event.timestamp)} · {event.service_id}</b><br/>{event.message}</p>)
          : <p>No log entries by this observation.</p>}
      </details>
    </section>
  );
}
