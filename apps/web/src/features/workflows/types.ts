import { z } from "zod";
import { providerSchema } from "@/features/integrations/types";

export const actionKeySchema = z.enum(["report_problem"]);
export type ActionKey = z.infer<typeof actionKeySchema>;

const destinationSchema = z.object({ provider: providerSchema, target: z.string() });

export const actionSchema = z.object({
  key: actionKeySchema,
  name: z.string(),
  description: z.string(),
  destination: destinationSchema.nullable(),
  integration_id: z.uuid().nullable(),
  approval_required: z.boolean(),
  admins_can_approve: z.boolean(),
});
export type WorkflowAction = z.infer<typeof actionSchema>;

/** The settings of an action. Only what is present changes. */
export type ActionSettings = Partial<
  Pick<WorkflowAction, "integration_id" | "approval_required" | "admins_can_approve">
>;

export const PRIORITIES = ["low", "normal", "high"] as const;
export type Priority = (typeof PRIORITIES)[number];

const reportProblemSchema = z.object({
  title: z.string(),
  description: z.string(),
  priority: z.enum(PRIORITIES),
});
export type ReportProblem = z.infer<typeof reportProblemSchema>;

/** A form that AI filled in. Nobody has sent it yet. */
export const draftSchema = z.object({ input: reportProblemSchema });

const statusSchema = z.enum([
  "waiting",
  "queued",
  "running",
  "succeeded",
  "failed",
  "unclear",
  "rejected",
  "cancelled",
  "expired",
]);
export type RunStatus = z.infer<typeof statusSchema>;

const stepSchema = z.enum(["approve", "reject", "cancel", "check"]);
export type RunStep = z.infer<typeof stepSchema>;

const personSchema = z.object({ id: z.uuid(), name: z.string().nullable() });
export type Person = z.infer<typeof personSchema>;

export const runSummarySchema = z.object({
  id: z.uuid(),
  action: actionKeySchema,
  title: z.string(),
  status: statusSchema,
  requested_by: personSchema,
  created_at: z.string(),
});
export type RunSummary = z.infer<typeof runSummarySchema>;

export const runSchema = runSummarySchema.extend({
  ticket: z.object({ title: z.string(), body: z.string(), labels: z.array(z.string()) }),
  destination: destinationSchema,
  approval_required: z.boolean(),
  error_code: z.string().nullable(),
  decided_by: personSchema.nullable(),
  decided_at: z.string().nullable(),
  finished_at: z.string().nullable(),
  expires_at: z.string(),
  external_id: z.string().nullable(),
  // It becomes a link, so nothing but a website is accepted.
  external_url: z.url({ protocol: /^https$/ }).nullable(),
  allowed: z.array(stepSchema),
});
export type Run = z.infer<typeof runSchema>;

export const RUN_VIEWS = ["mine", "to_decide", "all"] as const;
export const runViewSchema = z.enum(RUN_VIEWS);
export type RunView = z.infer<typeof runViewSchema>;

export const STATUS_LABELS: Record<RunStatus, string> = {
  waiting: "Waiting for approval",
  queued: "About to be sent",
  running: "Being sent",
  succeeded: "Sent",
  failed: "Failed",
  unclear: "Unclear",
  rejected: "Rejected",
  cancelled: "Withdrawn",
  expired: "Expired",
};

export function isOnItsWay(status: RunStatus): boolean {
  return status === "queued" || status === "running";
}

const FAILURES: Record<string, string> = {
  NO_ANSWER: "The other service did not answer after several tries.",
  DESTINATION_CHANGED: "The action was changed to lead somewhere else after this was requested.",
  REQUESTER_NOT_ALLOWED: "Whoever requested this may no longer send requests.",
  PROVIDER_NOT_AVAILABLE: "This kind of connection is not available here.",
  TOKEN_REFUSED: "GitHub no longer accepts the token. An owner or admin can replace it in the settings.",
  TOKEN_NOT_ALLOWED: "The GitHub token may not create issues. It needs “Issues: read and write”.",
  TOKEN_UNREADABLE: "The stored GitHub token cannot be read. An owner or admin has to enter it again.",
  REPOSITORY_NOT_FOUND: "The repository no longer exists, or the GitHub token may not see it.",
  REPOSITORY_PUBLIC: "The repository is public, so everyone could have read the ticket.",
  REPOSITORY_MOVED: "The repository has a new name or owner. It has to be connected again.",
  REPOSITORY_ARCHIVED: "The repository is archived and accepts no new issues.",
  ISSUES_OFF: "Issues are switched off in the repository.",
  TICKET_REFUSED: "GitHub did not accept the ticket.",
};

export function describeRunFailure(code: string | null): string {
  return (code && FAILURES[code]) || "The other service did not accept it.";
}

export function nameOf(person: Person, userId: string): string {
  return person.id === userId ? "you" : (person.name ?? "a former member");
}
