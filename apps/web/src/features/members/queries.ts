import "server-only";
import { listAll, pageOf } from "@/lib/api-client/pages";
import { callApi } from "@/lib/api-client/session-client";
import { invitationSchema, memberSchema } from "./types";

export const MEMBERS_PER_PAGE = 50;

export function listMembers(tenantId: string, page: number) {
  const query = new URLSearchParams({
    limit: String(MEMBERS_PER_PAGE),
    offset: String((page - 1) * MEMBERS_PER_PAGE),
  });
  return callApi({ path: `/tenants/${tenantId}/members?${query}`, schema: pageOf(memberSchema) });
}

export function listInvitations(tenantId: string) {
  return listAll(`/tenants/${tenantId}/invitations`, invitationSchema);
}
