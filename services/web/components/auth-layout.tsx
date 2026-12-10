import type { ReactNode } from "react";
import { Aperture } from "lucide-react";
import { ThemeSwitch } from "./workspace-ui";
import { Brand } from "./brand";

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="login">
      <aside className="login-cover" aria-label="Workplace Activity">
        <Brand />
        <div className="camera-diagram" aria-hidden="true">
          <div className="camera-grid" />
          <div className="camera-frame" />
          <div className="camera-ring camera-ring-outer" />
          <div className="camera-ring camera-ring-inner" />
          <Aperture className="camera-center" />
        </div>
        <p className="cover-caption">Manager workspace</p>
      </aside>
      <section className="login-content" aria-labelledby="auth-heading">
        <div className="auth-theme"><ThemeSwitch /></div>
        <div className="login-box">
          <div className="login-mobile-brand"><Brand /></div>
          {children}
        </div>
      </section>
    </main>
  );
}
