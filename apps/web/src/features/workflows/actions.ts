"use server";

import { redirect } from "next/navigation";
import { getOrganization } from "@/features/organizations/queries";
import { ApiError } from "@/lib/api-client/client";
import { type ActionResult, forAction } from "@/lib/api-client/for-action";
import { idSegment } from "@/lib/api-client/id-segment";
import { callApi } from "@/lib/api-client/session-client";
import {
  type ActionKey,
  actionKeySchema,
  actionSchema,
  type ActionSettings,
  draftSchema,
  type ReportProblem,
  runSchema,
  type RunStep,
} from "./types";

// As long as an answer in the chat may take.
const AI_TIMEOUT = 3 * 60_000;

const EXPLANATIONS: Record<string, string> = {
  VALIDATION_ERROR:
    "Check the form. The title needs one line of 3 to 120 characters, and text copied from " +
    "elsewhere can contain invisible characters that are not accepted.",
  IDEMPOTENCY_KEY_REUSED:
    "This form was already sent before your last change. You find it under Requests.",
};

/** Lets AI fill in the form. This creates no request. */
export async function draftProblem(
  slug: string,
  text: string,
): Promise<ActionResult<ReportProblem>> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const { input } = await callApi({
      method: "POST",
      path: "/workflows/report_problem/draft",
      tenantId,
      json: { text },
      schema: draftSchema,
      timeout: AI_TIMEOUT,
    });
    return input;
  });
}

/** `key` belongs to one opened form: sending it again leads to the same request. */
export async function submitRequest(
  slug: string,
  action: ActionKey,
  input: ReportProblem,
  key: string,
): Promise<ActionResult> {
  const result = await forAction(async () => {
    const organization = await getOrganization(slug);
    try {
      const { id } = await callApi({
        method: "POST",
        path: "/workflow-runs",
        tenantId: organization.id,
        json: { action, input, idempotency_key: key },
        schema: runSchema,
      });
      return `/o/${organization.slug}/requests/${id}`;
    } catch (error) {
      const explanation = error instanceof ApiError && EXPLANATIONS[error.code];
      throw explanation ? new ApiError(error.status, error.code, explanation) : error;
    }
  });
  if (!result.ok) return result;
  redirect(result.value);
}

const STEPS: ReadonlySet<string> = new Set<RunStep>(["approve", "reject", "cancel", "check"]);

export async function takeStep(slug: string, id: string, step: RunStep): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    // The type is only a promise: anyone can call a server action with anything.
    if (!STEPS.has(step)) throw new ApiError(404, "NOT_FOUND", "This is not possible.");
    const path = `/workflow-runs/${idSegment(id)}/${step}` as const;
    await callApi({ method: "POST", path, tenantId, schema: runSchema });
    return undefined;
  });
}

export async function updateAction(
  slug: string,
  action: ActionKey,
  settings: ActionSettings,
): Promise<ActionResult> {
  return forAction(async () => {
    const { id: tenantId } = await getOrganization(slug);
    const key = actionKeySchema.safeParse(action);
    if (!key.success) throw new ApiError(404, "NOT_FOUND", "There is no such action.");
    const path = `/workflows/${key.data}` as const;
    await callApi({ method: "PATCH", path, tenantId, json: settings, schema: actionSchema });
    return undefined;
  });
}
