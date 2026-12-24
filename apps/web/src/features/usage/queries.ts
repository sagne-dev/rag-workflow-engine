import "server-only";
import { callApi } from "@/lib/api-client/session-client";
import { usageSummarySchema } from "./types";

export function getUsage(tenantId: string, month: string) {
  const query = new URLSearchParams({ month });
  return callApi({ path: `/usage/summary?${query}`, tenantId, schema: usageSummarySchema });
}
