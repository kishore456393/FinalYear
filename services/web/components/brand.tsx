import { Aperture } from "lucide-react";

export function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true"><Aperture size={23} strokeWidth={1.8} /></span>
      <span>Workplace Activity</span>
    </div>
  );
}
