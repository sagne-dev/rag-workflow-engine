"use server";

import { getOrganization } from "@/features/organizations/queries";
import { noContent } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { idSegment } from "@/lib/api-client/id-segment";
import { callApi } from "@/lib/api-client/session-client";
import { integrationSchema } from "./types";

// The API asks GitHub twice, and waits up to 10 seconds each time.
const GITHUB_TIMEOUT = 25_000;

export async function connectPractice(slug: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const json = { provider: "fake" };
    await callApi({ method: "POST", path: "/integrations", tenantId, json, schema: integrationSchema });
    return undefined;
  });
}

/** The token goes to the API and is never sent back. */
export async function connectGitHub(
  slug: string,
  repository: string,
  token: string,
): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const json = { provider: "github", repository, token };
    await callApi({
      method: "POST",
      path: "/integrations",
      tenantId,
      json,
      schema: integrationSchema,
      timeout: GITHUB_TIMEOUT,
    });
    return undefined;
  });
}

export async function replaceToken(slug: string, id: string, token: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const path = `/integrations/${idSegment(id)}/token` as const;
    await callApi({
      method: "PUT",
      path,
      tenantId,
      json: { token },
      schema: noContent,
      timeout: GITHUB_TIMEOUT,
    });
    return undefined;
  });
}

export async function removeIntegration(slug: string, id: string): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const path = `/integrations/${idSegment(id)}` as const;
    await callApi({ method: "DELETE", path, tenantId, schema: noContent });
    return undefined;
  });
}
