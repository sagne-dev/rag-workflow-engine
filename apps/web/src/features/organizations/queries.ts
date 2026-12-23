import "server-only";
import { notFound } from "next/navigation";
import { cache } from "react";
import { ApiError } from "@/lib/api-client/client";
import { forPage } from "@/lib/api-client/for-page";
import { listAll } from "@/lib/api-client/pages";
import { type Organization, organizationSchema } from "./types";

export const listOrganizations = cache(() => listAll("/tenants", organizationSchema));

/** The organization in the address, if the signed-in user belongs to it. */
export async function getOrganizationForPage(slug: string): Promise<Organization> {
  const organizations = await forPage(listOrganizations());
  return organizations.find((organization) => organization.slug === slug) ?? notFound();
}

/** The same for actions and route handlers, which must not trust the address either. */
export async function getOrganization(slug: string): Promise<Organization> {
  const organization = (await listOrganizations()).find((item) => item.slug === slug);
  if (!organization) {
    throw new ApiError(403, "TENANT_ACCESS_DENIED", "You no longer have access to this organization.");
  }
  return organization;
}
