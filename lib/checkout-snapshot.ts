export const CHECKOUT_SLO_MS = 250;

export const checkoutFrames = [
  {time:"09:40:00", latency:186, errors:0.4, pool:58, title:"Healthy baseline", detail:"Checkout is within its latency objective."},
  {time:"09:42:14", latency:318, errors:2.4, pool:79, title:"Change point detected", detail:"Checkout latency exceeds its objective and pool occupancy rises."},
  {time:"09:42:31", latency:318, errors:2.4, pool:79, title:"Signals correlated", detail:"The most recent metric sample is carried forward."},
  {time:"09:43:18", latency:892, errors:8.8, pool:98, title:"Evidence converged", detail:"The pool timeout, downstream payment error, and provider probe are visible."},
  {time:"09:44:02", latency:1240, errors:13.2, pool:100, title:"Action simulated", detail:"Recorded rollback simulation."},
  {time:"09:45:19", latency:624, errors:6.1, pool:74, title:"Action approved", detail:"Recorded approval step."},
  {time:"09:46:40", latency:204, errors:0.8, pool:61, title:"Recovery verified", detail:"Recorded synthetic recovery, with checkout back within its objective."},
] as const;

export function checkoutSnapshot(index:number, logs:ReadonlyArray<{timestamp:string}>) {
  const frame = checkoutFrames[index];
  const health = frame.latency <= CHECKOUT_SLO_MS ? "healthy" : frame.latency >= 500 ? "critical" : "degraded";
  return {
    ...frame, health,
    state: index === 0 ? "Baseline" : index === checkoutFrames.length - 1 ? "Recovered" : "Active incident",
    logCount: logs.filter(log => log.timestamp.slice(11,19) <= frame.time).length,
    metrics: checkoutFrames.slice(0,index+1).map(item => ({...item,t:item.time})),
  } as const;
}
