"use server";

import { getOrganization } from "@/features/organizations/queries";
import { noContent } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { idSegment } from "@/lib/api-client/id-segment";
import { callApi } from "@/lib/api-client/session-client";
import { integrationSchema } from "./types";

export async function connectPractice(slug: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const json = { provider: "fake" };
    await callApi({ method: "POST", path: "/integrations", tenantId, json, schema: integrationSchema });
    return undefined;
  });
}

export async function removeIntegration(slug: string, id: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const path = `/integrations/${idSegment(id)}` as const;
    await callApi({ method: "DELETE", path, tenantId, schema: noContent });
    return undefined;
  });
}
