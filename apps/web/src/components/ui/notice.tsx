import type { ReactNode } from "react";

/** A message about what just happened. Errors are announced to screen readers at once. */
export function Notice({ tone, children }: { tone: "error" | "info"; children: ReactNode }) {
  return (
    <p
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-md border px-3 py-2 text-sm ${
        tone === "error" ? "border-danger text-danger" : "border-border bg-panel"
      }`}
    >
      {children}
    </p>
  );
}
