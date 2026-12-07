import assert from "node:assert/strict";
import test from "node:test";
import { cameraArea, departmentCameras } from "../lib/camera-groups.ts";

test("department shows every camera assigned across its legacy areas", () => {
  const department = { areas: [{ id: "east", name: "East" }, { id: "west", name: "West" }] };
  const east = { id: "phone-1", area_id: "east" };
  const west = { id: "phone-2", area_id: "west" };
  assert.deepEqual(departmentCameras(department, [east, { id: "other", area_id: "outside" }, west]), [east, west]);
});

test("camera assignment reuses a location and requests creation only for an empty department", () => {
  const legacy = { id: "east", name: "East" };
  const main = { id: "main", name: "Main" };
  assert.equal(cameraArea({ areas: [] }), undefined);
  assert.equal(cameraArea({ areas: [legacy] }), legacy);
  assert.equal(cameraArea({ areas: [legacy, main] }), main);
});
