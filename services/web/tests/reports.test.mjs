import assert from "node:assert/strict";
import test from "node:test";
import {
  allFilters,
  filterEvents,
  localDay,
  exportCsv,
  byHour,
} from "../lib/report.ts";
const row = {
  event_id: "e",
  employee_id: "p",
  camera_id: "c",
  activity: "phone_use",
  status: "new",
  rule_fired_at: "2026-11-29T23:30:00Z",
  started_at: "2026-11-29T23:29:57Z",
  ended_at: "2026-11-29T23:30:00Z",
  confidence: 0.8,
  identity_confidence: null,
  identity: "  =SUM(1,2)",
  camera: 'Gate "A"',
  synthetic: false,
  severity: "alert",
};
test("report includes both date boundaries and applies all filters", () => {
  const day = localDay(row.rule_fired_at);
  const f = {
    from: day,
    to: day,
    activity: "phone_use",
    employee: "p",
    camera: "c",
    status: "new",
  };
  assert.deepEqual(filterEvents([row, { ...row, camera_id: "other" }], f), [
    row,
  ]);
  assert.equal(
    byHour([row]).reduce((n, v) => n + v.count, 0),
    1,
  );
  assert.equal(
    filterEvents([row], { ...allFilters, employee: "unknown" }).length,
    0,
  );
});
test("CSV preserves commas and quotes while neutralizing spreadsheet formulas", () => {
  for (const symbol of ["=", "+", "-", "@"]) {
    const output = exportCsv([{ ...row, identity: "  " + symbol + "1,2" }]);
    assert.ok(output.includes("\"'  " + symbol + '1,2"'));
    assert.ok(output.includes('"Gate ""A"""'));
  }
});

test("location filters match a single supporting view and CSV keeps the primary camera", () => {
  const event = {...row, views:[
    {department_id:"d",department:"Studio",area_id:"a",area:"East",camera_id:"c",camera:row.camera,is_primary:true},
    {department_id:"d",department:"Studio",area_id:"b",area:"West",camera_id:"side",camera:"Side",is_primary:false}
  ]};
  assert.deepEqual(filterEvents([event],{...allFilters,department:"d",area:"b",camera:"side"}),[event]);
  assert.deepEqual(filterEvents([event],{...allFilters,department:"d",area:"a",camera:"side"}),[]);
  assert.ok(exportCsv([event]).includes('"Studio","East","2","Gate ""A"""'));
});
