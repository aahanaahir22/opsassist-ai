"use client";

import dynamic from "next/dynamic";
import { useState, type ComponentProps } from "react";
import { services, statusFor } from "@/lib/checkout-topology";
import type AnimatedTopology from "./animated-topology";

const Graph = dynamic(() => import("./animated-topology"), {
  ssr: false,
  loading: () => <p role="status">Loading animated topology…</p>,
});

export function Universe(props: ComponentProps<typeof AnimatedTopology>) {
  const [animated, setAnimated] = useState(false);
  return <div className="topology-view">
    {animated && <div className="topology-animation"><Graph {...props}/></div>}
    <div className="topology-services">
      <button onClick={() => setAnimated(current => !current)}>
        {animated ? "Hide animated topology" : "Open animated topology"}
      </button>
      <ul aria-label="Service topology status">
        {services.map(service => <li key={service.id}>
          <button aria-pressed={props.selected === service.id} onClick={() => props.onSelect(service.id)}>
            {service.name} · {statusFor(service.id, props.phase, props.simulated)}
          </button>
        </li>)}
      </ul>
    </div>
  </div>;
}
