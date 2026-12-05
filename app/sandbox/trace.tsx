"use client";
export type Sample = {time:string; latency:number; carried_forward?:boolean};
const clock = (t:string) => new Date(t).toISOString().slice(11,19);
export function Trace({samples, recorded, index, setIndex}:{samples:Sample[]; recorded:boolean; index:number; setIndex:(index:number)=>void}) {
  const current = samples[index];
  const ceiling = Math.max(100, Math.ceil(Math.max(...samples.map(s=>s.latency))/100)*100);
  const x=(i:number)=>12+356*i/Math.max(1,samples.length-1);
  const y=(n:number)=>130-116*n/ceiling;
  const points=samples.map((s,i)=>[x(i),y(s.latency)].join(",")).join(" ");
  return <section className="trace-panel" aria-label="Checkout latency chart">
    <div className="trace-top"><span><i/>Checkout trace</span><small>{recorded?"RECORDED SAMPLE":"THIS RUN"}</small></div>
    <div className="trace-reading"><strong>{current.latency.toLocaleString("en-US")}</strong><span>ms</span></div>
    <div className="trace-sub">{current.carried_forward ? "Last observed p95 carried forward · " : "p95 latency "}<time dateTime={current.time}>{clock(current.time)} UTC</time></div>
    <svg className="trace-plot" viewBox="0 0 380 150" role="img" aria-label={'Checkout latency up to '+ceiling+' milliseconds'}>
      <defs><linearGradient id="trace-fill" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#fe815e" stopOpacity=".5"/><stop offset="1" stopColor="#fe815e" stopOpacity="0"/></linearGradient></defs>
      {[14,52,91,130].map(h=><path key={h} d={`M0 ${h} H380`} stroke="#584c59" strokeDasharray="2 5"/>)}
      <polygon points={`12,130 ${points} 368,130`} fill="url(#trace-fill)"/>
      <polyline points={points} fill="none" stroke="#ff9978" strokeWidth="3" strokeLinejoin="round"/>
      <line x1={x(index)} x2={x(index)} y1={y(current.latency)} y2="130" stroke="#edff99" strokeDasharray="3 3"/>
      {samples.map((s,i)=><circle key={s.time} cx={x(i)} cy={y(s.latency)} r={i===index?5:3} fill={i===index?"#e7ff9d":"#ff9978"}/>)}
    </svg>
    <div className="trace-shortcuts">
      <button type="button" onClick={() => setIndex(0)}>Start</button>
      <button type="button" onClick={() => setIndex(samples.findIndex(sample => sample.latency === Math.max(...samples.map(row => row.latency))))}>Peak</button>
      <button type="button" onClick={() => setIndex(samples.length - 1)}>Latest</button>
    </div>
    <label className="trace-scrub">Inspect observation <span>{index+1} / {samples.length}</span><input aria-label="Inspect latency observation" type="range" min="0" max={samples.length-1} value={index} onChange={e=>setIndex(+e.target.value)}/></label>
  </section>;
}
