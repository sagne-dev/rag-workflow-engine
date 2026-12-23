import "server-only";
import { cache } from "react";
import { getConfig } from "@/lib/config";
import { clearSessionId, readSessionId, writeSessionId } from "./cookies";
import { renewTokens } from "./oidc";
import { redisStore } from "./redis-store";
import { Sessions, type Tokens } from "./sessions";

const getSessions = () =>
  new Sessions({
    store: redisStore,
    key: getConfig().SESSION_ENCRYPTION_KEY,
    renew: renewTokens,
  });

/** The signed-in user's access token, or null. Never pass it to a client component. */
export const getAccessToken = cache(async (): Promise<string | null> => {
  const id = await readSessionId();
  return id ? getSessions().accessToken(id) : null;
});

/** Always a new ID, so an ID planted in the browser beforehand is worthless. */
export async function startSession(tokens: Tokens): Promise<void> {
  const previous = await readSessionId();
  await writeSessionId(await getSessions().create(tokens));
  if (previous) await getSessions().end(previous);
}

export async function endSession(): Promise<string | undefined> {
  const id = await readSessionId();
  await clearSessionId();
  return id ? getSessions().end(id) : undefined;
}
