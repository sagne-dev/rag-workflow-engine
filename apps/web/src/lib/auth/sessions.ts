import { createHash, randomBytes } from "node:crypto";
import { setTimeout as sleep } from "node:timers/promises";
import { z } from "zod";
import { seal, unseal } from "./seal";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
export const IDLE_LIMIT = 8 * HOUR;
export const TOTAL_LIMIT = 24 * HOUR;

/** Renew a little early, so a token does not expire on its way to the API. */
const RENEW_BEFORE = 30_000;
const LOCK_LIFETIME = 15_000;
const WAIT_LIMIT = 12_000;
const WAIT_STEP = 100;

const tokensSchema = z.object({
  accessToken: z.string(),
  accessExpiresAt: z.number(),
  refreshToken: z.string().optional(),
  idToken: z.string().optional(),
});
const sessionSchema = tokensSchema.extend({ endsAt: z.number() });

export type Tokens = z.infer<typeof tokensSchema>;
type Session = z.infer<typeof sessionSchema>;

/** The few Redis operations sessions need. */
export interface KeyValueStore {
  get(key: string): Promise<string | null>;
  /** Returns false if `only` prevented writing. */
  set(key: string, value: string, ttl: number, only?: "new" | "existing"): Promise<boolean>;
  extend(key: string, ttl: number): Promise<void>;
  delete(key: string): Promise<void>;
}

interface Dependencies {
  store: KeyValueStore;
  key: Buffer;
  /** Returns null if the login server no longer accepts the refresh token. */
  renew: (refreshToken: string) => Promise<Tokens | null>;
  now?: () => number;
}

/**
 * Keeps login tokens on the server. The browser only gets a random session ID, of which
 * the store sees a hash: reading the store gives neither tokens nor usable sessions.
 */
export class Sessions {
  private readonly now: () => number;

  constructor(private readonly deps: Dependencies) {
    this.now = deps.now ?? Date.now;
  }

  async create(tokens: Tokens): Promise<string> {
    const id = randomBytes(32).toString("base64url");
    await this.write(id, { ...tokens, endsAt: this.now() + TOTAL_LIMIT }, "new");
    return id;
  }

  /** A valid access token, renewed if necessary, or null if the session has ended. */
  async accessToken(id: string): Promise<string | null> {
    const giveUpAt = performance.now() + WAIT_LIMIT;
    for (;;) {
      const session = await this.read(id);
      if (!session) return null;
      if (session.accessExpiresAt - this.now() > RENEW_BEFORE) {
        await this.deps.store.extend(storeKey(id), this.lifetime(session));
        return session.accessToken;
      }
      // Pages load several things at once, but a refresh token may work only once.
      const lock = `${storeKey(id)}:renewing`;
      if (await this.deps.store.set(lock, "1", LOCK_LIFETIME, "new")) {
        try {
          return await this.renew(id);
        } finally {
          await this.deps.store.delete(lock);
        }
      }
      if (performance.now() > giveUpAt) throw new Error("Renewing the session took too long");
      await sleep(WAIT_STEP);
    }
  }

  /** Ends the session and returns its ID token, which the login server wants to see. */
  async end(id: string): Promise<string | undefined> {
    const session = await this.read(id);
    await this.deps.store.delete(storeKey(id));
    return session?.idToken;
  }

  private async renew(id: string): Promise<string | null> {
    // Read again: someone else may have renewed it just before we got the lock.
    const session = await this.read(id);
    if (!session) return null;
    if (session.accessExpiresAt - this.now() > RENEW_BEFORE) return session.accessToken;
    const tokens = session.refreshToken ? await this.deps.renew(session.refreshToken) : null;
    if (!tokens) {
      await this.deps.store.delete(storeKey(id));
      return null;
    }
    const renewed: Session = {
      ...tokens,
      refreshToken: tokens.refreshToken ?? session.refreshToken,
      idToken: tokens.idToken ?? session.idToken,
      endsAt: session.endsAt,
    };
    // "existing": signing out during the renewal must not bring the session back.
    return (await this.write(id, renewed, "existing")) ? renewed.accessToken : null;
  }

  private async read(id: string): Promise<Session | null> {
    const sealed = await this.deps.store.get(storeKey(id));
    if (!sealed) return null;
    const session = sessionSchema.safeParse(unseal(sealed, this.deps.key, storeKey(id)));
    return session.success && session.data.endsAt > this.now() ? session.data : null;
  }

  private write(id: string, session: Session, only: "new" | "existing"): Promise<boolean> {
    const sealed = seal(session, this.deps.key, storeKey(id));
    return this.deps.store.set(storeKey(id), sealed, this.lifetime(session), only);
  }

  private lifetime(session: Session): number {
    return Math.max(1, Math.min(IDLE_LIMIT, session.endsAt - this.now()));
  }
}

function storeKey(id: string): string {
  return `web:session:${createHash("sha256").update(id).digest("hex")}`;
}
