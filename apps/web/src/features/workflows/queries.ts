import "server-only";
import { z } from "zod";
import { idSegment } from "@/lib/api-client/id-segment";
import { pageOf } from "@/lib/api-client/pages";
import { callApi } from "@/lib/api-client/session-client";
import { actionSchema, runSchema, runSummarySchema, type RunView } from "./types";

export const RUNS_PER_PAGE = 25;

export function listActions(tenantId: string) {
  return callApi({ path: "/workflows", tenantId, schema: z.array(actionSchema) });
}

export function listRuns(tenantId: string, view: RunView, page: number, limit = RUNS_PER_PAGE) {
  const query = new URLSearchParams({
    view,
    limit: String(limit),
    offset: String((page - 1) * limit),
  });
  return callApi({ path: `/workflow-runs?${query}`, tenantId, schema: pageOf(runSummarySchema) });
}

/** How many requests wait for a decision of the signed-in user. */
export async function countToDecide(tenantId: string): Promise<number> {
  return (await listRuns(tenantId, "to_decide", 1, 1)).total;
}

export async function getRun(tenantId: string, id: string) {
  return callApi({ path: `/workflow-runs/${idSegment(id)}`, tenantId, schema: runSchema });
}
