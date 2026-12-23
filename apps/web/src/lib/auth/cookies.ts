import "server-only";
import { cookies } from "next/headers";
import { z } from "zod";
import { getConfig, usesHttps } from "@/lib/config";
import type { SignInAttempt } from "./oidc";
import { seal, unseal } from "./seal";
import { TOTAL_LIMIT } from "./sessions";

const ATTEMPT_SECONDS = 10 * 60;
const ATTEMPT_PURPOSE = "sign-in-attempt";

const attemptSchema = z.object({
  state: z.string(),
  nonce: z.string(),
  codeVerifier: z.string(),
  returnPath: z.string(),
  expiresAt: z.number(),
});

// With "__Host-", browsers refuse the cookie from subdomains and over http.
const name = (base: string) => (usesHttps() ? `__Host-${base}` : base);
const sessionCookie = () => name("rag_session");
const attemptCookie = () => name("rag_sign_in");

const options = (maxAge: number) =>
  ({ httpOnly: true, secure: usesHttps(), sameSite: "lax", path: "/", maxAge }) as const;

export async function readSessionId(): Promise<string | undefined> {
  return (await cookies()).get(sessionCookie())?.value;
}

export async function writeSessionId(id: string): Promise<void> {
  (await cookies()).set(sessionCookie(), id, options(TOTAL_LIMIT / 1_000));
}

export async function clearSessionId(): Promise<void> {
  (await cookies()).set(sessionCookie(), "", options(0));
}

export async function writeAttempt(attempt: SignInAttempt, returnPath: string): Promise<void> {
  const value = { ...attempt, returnPath, expiresAt: Date.now() + ATTEMPT_SECONDS * 1_000 };
  const sealed = seal(value, getConfig().SESSION_ENCRYPTION_KEY, ATTEMPT_PURPOSE);
  (await cookies()).set(attemptCookie(), sealed, options(ATTEMPT_SECONDS));
}

/** Each attempt can be used once. */
export async function takeAttempt(): Promise<z.infer<typeof attemptSchema> | null> {
  const jar = await cookies();
  const sealed = jar.get(attemptCookie())?.value;
  if (!sealed) return null;
  jar.set(attemptCookie(), "", options(0));
  const key = getConfig().SESSION_ENCRYPTION_KEY;
  const attempt = attemptSchema.safeParse(unseal(sealed, key, ATTEMPT_PURPOSE));
  return attempt.success && attempt.data.expiresAt > Date.now() ? attempt.data : null;
}
