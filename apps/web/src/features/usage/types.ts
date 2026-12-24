import { z } from "zod";

const totals = {
  calls: z.number(),
  input_tokens: z.number(),
  output_tokens: z.number(),
  cost_usd: z.number(),
  unpriced_calls: z.number(),
};

const daySchema = z.object({ day: z.iso.date(), ...totals });
export type DayUsage = z.infer<typeof daySchema>;

const modelSchema = z.object({
  operation: z.string(),
  provider: z.string(),
  model: z.string(),
  ...totals,
});
export type ModelUsage = z.infer<typeof modelSchema>;

export const usageSummarySchema = z.object({
  month: z.string(),
  resets_at: z.string(),
  budget_usd: z.number(),
  spent_usd: z.number(),
  unpriced_calls: z.number(),
  days: z.array(daySchema),
  models: z.array(modelSchema),
  storage: z.object({
    used_bytes: z.number(),
    limit_bytes: z.number(),
    documents: z.number(),
    document_limit: z.number(),
  }),
});
export type UsageSummary = z.infer<typeof usageSummarySchema>;

const OPERATIONS: Record<string, string> = {
  embedding: "Preparing documents",
  query_embedding: "Searching",
  answer: "Answering questions",
  follow_up: "Understanding follow-up questions",
  draft: "Filling in request forms",
};

export function describeOperation(operation: string): string {
  return OPERATIONS[operation] ?? operation;
}
