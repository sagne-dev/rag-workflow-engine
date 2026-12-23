"use server";

import { redirect } from "next/navigation";
import { callApi } from "@/lib/api-client/session-client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { organizationSchema } from "./types";

export async function createOrganization(name: string, slug: string): Promise<ActionResult> {
  const result = await forAction(() =>
    callApi({ method: "POST", path: "/tenants", json: { name, slug }, schema: organizationSchema }),
  );
  if (!result.ok) return result;
  redirect(`/o/${result.value.slug}/documents`);
}
