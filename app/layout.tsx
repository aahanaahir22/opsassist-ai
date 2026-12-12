import type { Metadata } from "next";
import "./globals.css";
import { OpsAssistAuthProvider } from "./auth-provider";

const base = process.env.GITHUB_PAGES === "true" ? "/opsassist-ai" : "";
export const metadata: Metadata = {
  title: "OpsAssist AI — Evidence-Backed Incident Intelligence",
  description: "Investigate synthetic incidents, inspect cited evidence, simulate remediations, approve safe actions and verify recovery.",
  icons: {
    icon: base + "/opsassist-pulse.svg",
    shortcut: base + "/opsassist-pulse.svg",
  },
  other: process.env.NODE_ENV === "development"
    ? { "codex-preview": "development" }
    : undefined,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body style={{"--evidence-art": `url('${base}/art/evidence-prism.webp')`} as React.CSSProperties}><OpsAssistAuthProvider>{children}</OpsAssistAuthProvider></body></html>;
}
