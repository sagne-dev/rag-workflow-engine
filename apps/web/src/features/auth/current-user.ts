import "server-only";
import { cache } from "react";
import { z } from "zod";
import { callApi, SignedOutError } from "@/lib/api-client/session-client";

const userSchema = z.object({
  id: z.uuid(),
  email: z.string(),
  email_verified: z.boolean(),
  display_name: z.string().nullable(),
});

export type User = z.infer<typeof userSchema>;

/** The signed-in user, or null. */
export const getCurrentUser = cache(async (): Promise<User | null> => {
  try {
    return await callApi({ path: "/auth/me", schema: userSchema });
  } catch (error) {
    if (error instanceof SignedOutError) return null;
    throw error;
  }
});
