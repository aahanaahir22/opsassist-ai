export const runtimeProfile = process.env.NEXT_PUBLIC_OPSASSIST_PROFILE === "static"
  ? "static"
  : process.env.NEXT_PUBLIC_OPSASSIST_PROFILE === "durable"
    ? "durable"
    : "disposable";

export const investigationHref = runtimeProfile === "static"
  ? "https://opsassist-ai-fawn.vercel.app/sandbox"
  : "/sandbox";
