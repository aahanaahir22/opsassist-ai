import { checkoutSnapshot } from "./checkout-snapshot";

export type ServiceStatus = "healthy" | "degraded" | "critical";
export type ServiceNode = {
  id: string;
  name: string;
  short: string;
  position: [number, number, number];
};

export const services: ServiceNode[] = [
  { id: "gateway", name: "API Gateway", short: "GW", position: [-4.5, 1.2, 0] },
  {
    id: "auth",
    name: "Authentication",
    short: "AU",
    position: [-2.4, 2.5, -0.5],
  },
  {
    id: "checkout",
    name: "Checkout Service",
    short: "CO",
    position: [-1.6, 0, 0.5],
  },
  {
    id: "payment",
    name: "Payment Service",
    short: "PY",
    position: [1.1, 1.5, 0],
  },
  {
    id: "inventory",
    name: "Inventory Service",
    short: "IN",
    position: [1.1, -1.4, -0.5],
  },
  {
    id: "postgres",
    name: "PostgreSQL",
    short: "DB",
    position: [4.2, 1.5, 0.2],
  },
  { id: "redis", name: "Redis", short: "RD", position: [3.8, -1.4, 0] },
  {
    id: "queue",
    name: "Message Queue",
    short: "MQ",
    position: [-1.3, -2.5, -0.7],
  },
  {
    id: "notify",
    name: "Notification",
    short: "NT",
    position: [-4, -1.7, -0.2],
  },
  {
    id: "provider",
    name: "Payment Provider",
    short: "EX",
    position: [4.7, 0, -1],
  },
];

export const edges = [
  ["gateway", "auth"],
  ["gateway", "checkout"],
  ["checkout", "payment"],
  ["checkout", "inventory"],
  ["checkout", "postgres"],
  ["checkout", "redis"],
  ["payment", "postgres"],
  ["payment", "provider"],
  ["inventory", "postgres"],
  ["checkout", "queue"],
  ["queue", "notify"],
];

export function statusFor(
  id: string,
  phase: number,
  simulated = false,
): ServiceStatus {
  if (simulated || phase === 0 || phase >= 6) return "healthy";
  if (id === "checkout") return checkoutSnapshot(phase, []).health;
  if (id === "postgres")
    return phase >= 2 ? "critical" : "degraded";
  if (id === "payment" || id === "queue")
    return phase >= 2 ? "degraded" : "healthy";
  return "healthy";
}
