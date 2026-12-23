import { z } from "zod";

export const providerSchema = z.enum(["github", "fake"]);
export type Provider = z.infer<typeof providerSchema>;

export const integrationSchema = z.object({
  id: z.uuid(),
  provider: providerSchema,
  target: z.string(),
});
export type Integration = z.infer<typeof integrationSchema>;

export const integrationListSchema = z.object({
  items: z.array(integrationSchema),
  available_providers: z.array(providerSchema),
});

/** Where something is sent, in words. */
export function describeDestination(to: { provider: Provider; target: string }): string {
  return to.provider === "github" ? `GitHub Issues in ${to.target}` : "Practice (sends nothing)";
}
