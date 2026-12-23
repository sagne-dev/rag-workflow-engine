"use server";

import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { callApi } from "@/lib/api-client/session-client";
import { organizationSchema } from "@/features/organizations/types";

/** Joins the organization and returns its address. */
export async function acceptInvitation(token: string): Promise<ActionResult<string>> {
  return forAction(async () => {
    const { slug } = await callApi({
      method: "POST",
      path: "/invitations/accept",
      json: { token },
      schema: organizationSchema,
    });
    return slug;
  });
}
