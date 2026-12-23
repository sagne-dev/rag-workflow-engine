import "server-only";
import { pageOf } from "@/lib/api-client/pages";
import { callApi } from "@/lib/api-client/session-client";
import { type DocumentStatus, documentSchema } from "./types";

export const DOCUMENTS_PER_PAGE = 25;

export function listDocuments(tenantId: string, page: number, status?: DocumentStatus) {
  const query = new URLSearchParams({
    limit: String(DOCUMENTS_PER_PAGE),
    offset: String((page - 1) * DOCUMENTS_PER_PAGE),
    ...(status && { status }),
  });
  return callApi({ path: `/documents?${query}`, tenantId, schema: pageOf(documentSchema) });
}
