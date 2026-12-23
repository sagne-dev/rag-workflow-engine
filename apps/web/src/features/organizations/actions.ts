"use server";

import { redirect } from "next/navigation";
import { getCurrentUser } from "@/features/auth/current-user";
import { noContent } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { callApi, SignedOutError } from "@/lib/api-client/session-client";
import { getOrganization } from "./queries";
import { organizationSchema } from "./types";

export async function createOrganization(name: string, slug: string): Promise<ActionResult> {
  const result = await forAction(() =>
    callApi({ method: "POST", path: "/tenants", json: { name, slug }, schema: organizationSchema }),
  );
  if (!result.ok) return result;
  redirect(`/o/${result.value.slug}/documents`);
}

export async function renameOrganization(slug: string, name: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id } = await getOrganization(slug);
    const path = `/tenants/${id}` as const;
    await callApi({ method: "PATCH", path, json: { name }, schema: organizationSchema });
    return undefined;
  });
}

/** Ends the user's own membership. */
export async function leaveOrganization(slug: string): Promise<ActionResult> {
  const result = await forAction(async () => {
    const { id } = await getOrganization(slug);
    const user = await getCurrentUser();
    if (!user) throw new SignedOutError();
    const path = `/tenants/${id}/members/${user.id}` as const;
    await callApi({ method: "DELETE", path, schema: noContent });
    return undefined;
  });
  if (!result.ok) return result;
  redirect("/");
}
