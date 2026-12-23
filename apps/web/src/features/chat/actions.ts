"use server";

import { redirect } from "next/navigation";
import { getOrganization } from "@/features/organizations/queries";
import { noContent } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { idSegment } from "@/lib/api-client/id-segment";
import { callApi } from "@/lib/api-client/session-client";

/** Deletes the conversation and leaves its page. */
export async function deleteConversation(slug: string, id: string): Promise<ActionResult> {
  const result = await forAction(async () => {
    const organization = await getOrganization(slug);
    const path = `/conversations/${idSegment(id)}` as const;
    await callApi({ method: "DELETE", path, tenantId: organization.id, schema: noContent });
    return organization.slug;
  });
  if (!result.ok) return result;
  redirect(`/o/${result.value}/chat`);
}
