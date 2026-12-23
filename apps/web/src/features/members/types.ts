import { z } from "zod";
import { roleSchema } from "@/features/organizations/types";

export const memberSchema = z.object({
  user_id: z.uuid(),
  email: z.string(),
  display_name: z.string().nullable(),
  role: roleSchema,
});
export type Member = z.infer<typeof memberSchema>;

export const invitationSchema = z.object({
  id: z.uuid(),
  email: z.string(),
  role: roleSchema,
  expires_at: z.string(),
});
export type Invitation = z.infer<typeof invitationSchema>;

export const createdInvitationSchema = invitationSchema.extend({ token: z.string() });
export type CreatedInvitation = z.infer<typeof createdInvitationSchema>;
