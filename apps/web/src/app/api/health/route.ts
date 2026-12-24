import { getSystemStatus } from "@/features/system-status/get-system-status";

/** For monitoring: 200 if the web app, API, database, and Redis work, otherwise 503. */
export async function GET(): Promise<Response> {
  const status = await getSystemStatus();
  const ready =
    status.api === "ok" && Object.values(status.checks).every((check) => check === "ok");
  return Response.json(
    { status: ready ? "ready" : "not_ready" },
    { status: ready ? 200 : 503, headers: { "Cache-Control": "no-store" } },
  );
}
