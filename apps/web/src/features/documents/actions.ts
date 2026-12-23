"use server";

import { getOrganization } from "@/features/organizations/queries";
import { noContent } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { idSegment } from "@/lib/api-client/id-segment";
import { callApi } from "@/lib/api-client/session-client";
import { documentSchema } from "./types";

export async function deleteDocument(slug: string, id: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const path = `/documents/${idSegment(id)}` as const;
    await callApi({ method: "DELETE", path, tenantId, schema: noContent });
    return undefined;
  });
}

export async function reprocessDocument(slug: string, id: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const path = `/documents/${idSegment(id)}/reprocess` as const;
    await callApi({ method: "POST", path, tenantId, schema: documentSchema });
    return undefined;
  });
}
