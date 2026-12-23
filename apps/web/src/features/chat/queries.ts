import "server-only";
import { idSegment } from "@/lib/api-client/id-segment";
import { pageOf } from "@/lib/api-client/pages";
import { callApi } from "@/lib/api-client/session-client";
import { conversationDetailSchema, conversationSchema } from "./types";

/** The most recently used first. */
export function listConversations(tenantId: string, limit: number, page = 1) {
  const query = new URLSearchParams({ limit: String(limit), offset: String((page - 1) * limit) });
  return callApi({
    path: `/conversations?${query}`,
    tenantId,
    schema: pageOf(conversationSchema),
  });
}

export async function getConversation(tenantId: string, id: string) {
  const path = `/conversations/${idSegment(id)}` as const;
  return callApi({ path, tenantId, schema: conversationDetailSchema });
}
