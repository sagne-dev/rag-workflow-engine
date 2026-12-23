import { z } from "zod";
import { ApiUnavailableError, sendToApi } from "@/lib/api-client/client";

const readinessSchema = z.object({
  status: z.enum(["ready", "not_ready"]),
  checks: z.record(z.string(), z.enum(["ok", "unavailable"])),
});

export type SystemStatus =
  | { api: "ok"; checks: z.infer<typeof readinessSchema>["checks"] }
  | { api: "unavailable" };

export async function getSystemStatus(): Promise<SystemStatus> {
  try {
    const { checks } = await sendToApi({
      path: "/health/ready",
      schema: readinessSchema,
      acceptStatuses: [503],
    });
    return { api: "ok", checks };
  } catch (error) {
    if (error instanceof ApiUnavailableError) return { api: "unavailable" };
    throw error;
  }
}
