import type { Metadata } from "next";
import { getSystemStatus } from "@/features/system-status/get-system-status";
import { SystemStatusView } from "@/features/system-status/system-status-view";

export const metadata: Metadata = { title: "System status" };

export default async function StatusPage() {
  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <SystemStatusView status={await getSystemStatus()} />
    </main>
  );
}
