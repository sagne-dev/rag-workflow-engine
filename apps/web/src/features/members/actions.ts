"use server";

import { getOrganization } from "@/features/organizations/queries";
import type { Role } from "@/features/organizations/types";
import { noContent } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { idSegment } from "@/lib/api-client/id-segment";
import { callApi } from "@/lib/api-client/session-client";
import { type CreatedInvitation, createdInvitationSchema, memberSchema } from "./types";

export async function changeRole(slug: string, userId: string, role: Role): Promise<ActionResult> {
  return forAction(async () => {
    const { id } = await getOrganization(slug);
    const path = `/tenants/${id}/members/${idSegment(userId)}` as const;
    await callApi({ method: "PATCH", path, json: { role }, schema: memberSchema });
    return undefined;
  });
}

export async function removeMember(slug: string, userId: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id } = await getOrganization(slug);
    const path = `/tenants/${id}/members/${idSegment(userId)}` as const;
    await callApi({ method: "DELETE", path, schema: noContent });
    return undefined;
  });
}

/** The reply holds the secret of the invitation, which cannot be read again later. */
export async function invite(
  slug: string,
  email: string,
  role: Role,
): Promise<ActionResult<CreatedInvitation>> {
  return forAction(async () => {
    const { id } = await getOrganization(slug);
    return callApi({
      method: "POST",
      path: `/tenants/${id}/invitations`,
      json: { email, role },
      schema: createdInvitationSchema,
    });
  });
}

export async function cancelInvitation(
  slug: string,
  invitationId: string,
): Promise<ActionResult> {
  return forAction(async () => {
    const { id } = await getOrganization(slug);
    const path = `/tenants/${id}/invitations/${idSegment(invitationId)}` as const;
    await callApi({ method: "DELETE", path, schema: noContent });
    return undefined;
  });
}
