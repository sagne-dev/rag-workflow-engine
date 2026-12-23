import { Suspense } from "react";
import { connection } from "next/server";
import { getSystemStatus } from "@/features/system-status/get-system-status";
import { SystemStatusView } from "@/features/system-status/system-status-view";

async function CurrentSystemStatus() {
  await connection(); // Check on every request, never at build time.
  return <SystemStatusView status={await getSystemStatus()} />;
}

export default function HomePage() {
  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <h1 className="text-2xl font-semibold">Knowledge & Workflow Engine</h1>
      <p className="mt-2 text-muted">
        The foundation is running. Sign-in and documents are not built yet.
      </p>
      <Suspense fallback={<p className="mt-10 text-muted">Checking services…</p>}>
        <CurrentSystemStatus />
      </Suspense>
    </main>
  );
}
