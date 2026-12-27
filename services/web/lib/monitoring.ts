export const qualityAdvice = {
  small: "Move the camera closer or tighten the framing.",
  blurred: "Check focus, motion and lighting.",
  missing: "Check the viewing angle and face visibility.",
  multiple: "Separate overlapping people in the frame.",
  uncertain: "Improve lighting or use a more direct view.",
  error: "Check the worker and face model.",
};
export type Quality = Record<keyof typeof qualityAdvice | "usable", number>;

export function qualitySummary(counts: Quality) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  const issues = (Object.keys(qualityAdvice) as (keyof typeof qualityAdvice)[])
    .filter(key => counts[key] > 0)
    .sort((a,b) => counts[b] - counts[a]);
  return { total, issues };
}

export const reasons: Record<string,string> = {
  wrong_activity: "Incorrect activity",
  wrong_person: "Incorrect identity",
  duplicate: "Duplicate alert",
  insufficient_evidence: "Insufficient evidence",
};

const descriptions: Record<string,string> = {
  phone_use: "Repeated phone detections near a wrist or nose met the support rule.",
  inactivity: "Median body movement stayed below the configured limit. Seated work can also look still.",
  resting: "Low motion coincided with a low head position or sideways torso. This does not establish sleep.",
  extended_interaction: "Two nearby tracks stayed still. Proximity alone cannot establish a conversation.",
};

export function explain(row: {activity:string; started_at:string; ended_at:string; threshold_seconds?:number|null; synthetic:boolean}) {
  if (row.synthetic) return "Generated demonstration event. No measured rule evidence.";
  const seconds = (Date.parse(row.ended_at) - Date.parse(row.started_at)) / 1000;
  const timing = row.threshold_seconds == null ? "Threshold unavailable" : "Threshold " + row.threshold_seconds + " s";
  return (descriptions[row.activity] ?? "Review the evidence.") + " Observed " + seconds.toFixed(1) + " s · " + timing;
}
