import "server-only";
import { callApi } from "@/lib/api-client/session-client";
import { integrationListSchema } from "./types";

export function listIntegrations(tenantId: string) {
  return callApi({ path: "/integrations", tenantId, schema: integrationListSchema });
}
