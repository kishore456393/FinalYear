# Web service rules
- Next.js (App Router) + TypeScript strict + Tailwind + shadcn/ui; TanStack Query for data; Recharts for charts.
- Manager-only: all pages behind auth; store tokens in httpOnly cookies, never localStorage.
- Live alerts via SSE/WebSocket; live video via HLS/WebRTC from MediaMTX.
- Faces blurred by default; reveal identity only on confirmed event detail (and log it via API).
- Review queue: Confirm / Reject / Reassign identity, which feeds back to the API.
- PWA manifest + web push for alerts. Accessible, responsive, no secrets in client bundle.
