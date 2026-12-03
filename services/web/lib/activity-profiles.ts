export const activityProfiles = {
  demo: { inactivity_seconds: 10, resting_seconds: 8, phone_seconds: 3 },
  shift: { inactivity_seconds: 60, resting_seconds: 30, phone_seconds: 3 },
};

export function selectedProfile(values: Record<string, number>) {
  for (const name of ["demo", "shift"] as const) {
    if (Object.entries(activityProfiles[name]).every(([key, value]) => values[key] === value)) {
      return name;
    }
  }
  return "custom";
}
