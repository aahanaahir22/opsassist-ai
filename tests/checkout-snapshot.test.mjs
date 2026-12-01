import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {checkoutSnapshot,CHECKOUT_SLO_MS,checkoutFrames} from "../lib/checkout-snapshot.ts";

const {logs} = JSON.parse(readFileSync(new URL("../lib/checkout-replay.json",import.meta.url)));
test("one replay observation controls health, last chart point, and available logs",()=>{
 for(let i=0;i<checkoutFrames.length;i++){
  const s = checkoutSnapshot(i,logs);
  assert.equal(s.health==="healthy",s.latency<=CHECKOUT_SLO_MS);
  assert.equal(s.metrics.at(-1).latency,s.latency);
  assert.equal(s.metrics.length,i+1);
 }
 assert.equal(checkoutSnapshot(0,logs).logCount,0);
 assert.equal(checkoutSnapshot(2,logs).logCount,1);
 assert.equal(checkoutSnapshot(3,logs).logCount,4);
 assert.equal(checkoutSnapshot(4,logs).latency,1240);
 assert.equal(checkoutSnapshot(6,logs).state,"Recovered");
});
