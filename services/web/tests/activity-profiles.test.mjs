import assert from "node:assert/strict";
import test from "node:test";
import { activityProfiles, selectedProfile } from "../lib/activity-profiles.ts";

test("saved windows identify demo, shift and manually adjusted settings", () => {
  const custom = { ...activityProfiles.shift, inactivity_seconds: 22 };
  assert.equal(selectedProfile(custom), "custom");
  const demo = { ...custom, ...activityProfiles.demo };
  assert.deepEqual(demo, { inactivity_seconds: 10, resting_seconds: 8, phone_seconds: 3 });
  assert.equal(selectedProfile(demo), "demo");
  assert.equal(selectedProfile(activityProfiles.shift), "shift");
});
