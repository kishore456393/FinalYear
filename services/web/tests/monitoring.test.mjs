import test from "node:test";
import assert from "node:assert/strict";
import {explain,qualitySummary} from "../lib/monitoring.ts";
import {exportCsv} from "../lib/report.ts";

test("camera guidance ranks causes without counting usable samples as failures",()=>{
  assert.deepEqual(qualitySummary({small:8,usable:9,missing:1,blurred:0}),{total:18,issues:["small","missing"]});
});

test("alert rationale uses stored timing and distinguishes synthetic records",()=>{
  const row = {activity:"extended_interaction",started_at:"2026-01-01T00:00:00Z",ended_at:"2026-01-01T00:01:31Z",threshold_seconds:90};
  assert.match(explain(row),/91.0 s · Threshold 90 s/);
  assert.match(explain({...row,threshold_seconds:null}),/unavailable/);
  assert.match(explain({...row,synthetic:true}),/Generated/);
  const csv=exportCsv([{...row, camera:"A",identity:"B",status:"rejected",rule_fired_at:row.ended_at,event_id:"id",severity:"needs_review",partner_identity:"C",rejection_reason:"wrong_activity"}]);
  assert.ok(csv.includes('"C","90","wrong_activity"'));
});
