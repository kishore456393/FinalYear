import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import "./workspace.css";

export const metadata: Metadata = {
  title: { default: "Workplace Activity", template: "%s · Workplace Activity" },
  description: "Manager workspace for workplace activity monitoring.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
