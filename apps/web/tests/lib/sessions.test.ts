// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";
import { IDLE_LIMIT, type KeyValueStore, Sessions, type Tokens, TOTAL_LIMIT } from "@/lib/auth/sessions";

const KEY = Buffer.alloc(32, 7);
const HOUR = 3_600_000;

class MemoryStore implements KeyValueStore {
  readonly entries = new Map<string, { value: string; endsAt: number }>();

  constructor(private readonly now: () => number) {}

  private current(key: string) {
    const entry = this.entries.get(key);
    return entry && entry.endsAt > this.now() ? entry.value : null;
  }
  async get(key: string) {
    return this.current(key);
  }
  async set(key: string, value: string, ttl: number, only?: "new" | "existing") {
    const exists = this.current(key) !== null; // In one step, as in Redis.
    if ((only === "new" && exists) || (only === "existing" && !exists)) return false;
    this.entries.set(key, { value, endsAt: this.now() + ttl });
    return true;
  }
  async extend(key: string, ttl: number) {
    const entry = this.entries.get(key);
    if (entry) entry.endsAt = this.now() + ttl;
  }
  async delete(key: string) {
    this.entries.delete(key);
  }
}

let time: number;
let store: MemoryStore;
const now = () => time;
const tokens = (name: string): Tokens => ({
  accessToken: `access-${name}`,
  accessExpiresAt: time + HOUR / 4,
  refreshToken: `refresh-${name}`,
  idToken: `id-${name}`,
});
const sessionsWith = (renew: (token: string) => Promise<Tokens | null>, key = KEY) =>
  new Sessions({ store, key, renew, now });
const neverRenew = vi.fn(async () => {
  throw new Error("must not renew");
});

beforeEach(() => {
  time = 1_000_000;
  store = new MemoryStore(now);
});

describe("Sessions", () => {
  it("returns the token of a session and nothing for an unknown ID", async () => {
    const sessions = sessionsWith(neverRenew);
    const id = await sessions.create(tokens("a"));
    expect(await sessions.accessToken(id)).toBe("access-a");
    expect(await sessions.accessToken("unknown")).toBeNull();
  });

  it("stores neither the session ID nor any token in readable form", async () => {
    const id = await sessionsWith(neverRenew).create(tokens("a"));
    const stored = JSON.stringify([...store.entries]);
    for (const secret of [id, "access-a", "refresh-a", "id-a"]) expect(stored).not.toContain(secret);
  });

  it("rejects entries that were swapped or sealed with another key", async () => {
    const sessions = sessionsWith(neverRenew);
    const alice = await sessions.create(tokens("alice"));
    const bob = await sessions.create(tokens("bob"));
    const [aliceKey, bobKey] = [...store.entries.keys()];
    store.entries.set(aliceKey!, store.entries.get(bobKey!)!);
    expect(await sessions.accessToken(alice)).toBeNull();
    expect(await sessionsWith(neverRenew, Buffer.alloc(32, 8)).accessToken(bob)).toBeNull();
  });

  it("renews an expiring token once, even for simultaneous requests", async () => {
    const renew = vi.fn(async () => tokens("b"));
    const sessions = sessionsWith(renew);
    const id = await sessions.create(tokens("a"));
    time += HOUR / 4 - 10_000;
    const results = await Promise.all([1, 2, 3, 4].map(() => sessions.accessToken(id)));
    expect(results).toEqual(Array(4).fill("access-b"));
    expect(renew).toHaveBeenCalledExactlyOnceWith("refresh-a");
  });

  it("ends the session when the login server refuses to renew it", async () => {
    const sessions = sessionsWith(async () => null);
    const id = await sessions.create(tokens("a"));
    time += HOUR;
    expect(await sessions.accessToken(id)).toBeNull();
    expect(store.entries.size).toBe(0);
  });

  it("keeps the session when the login server cannot be reached", async () => {
    let reachable = false;
    const sessions = sessionsWith(async () => {
      if (!reachable) throw new Error("offline");
      return tokens("b");
    });
    const id = await sessions.create(tokens("a"));
    time += HOUR;
    await expect(sessions.accessToken(id)).rejects.toThrow("offline");
    reachable = true;
    expect(await sessions.accessToken(id)).toBe("access-b");
  });

  it("does not bring back a session that was ended during renewal", async () => {
    const sessions: Sessions = sessionsWith(async () => {
      await sessions.end(id);
      return tokens("b");
    });
    const id = await sessions.create(tokens("a"));
    time += HOUR;
    expect(await sessions.accessToken(id)).toBeNull();
    expect(store.entries.size).toBe(0);
  });

  it("ends after 8 idle hours, but not while in use", async () => {
    const sessions = sessionsWith(async () => tokens("b"));
    const used = await sessions.create(tokens("a"));
    const idle = await sessions.create(tokens("a"));
    time += IDLE_LIMIT - HOUR;
    expect(await sessions.accessToken(used)).toBe("access-b");
    time += 2 * HOUR;
    expect(await sessions.accessToken(used)).toBe("access-b");
    expect(await sessions.accessToken(idle)).toBeNull();
  });

  it("ends after 24 hours even in constant use", async () => {
    const sessions = sessionsWith(async () => tokens("b"));
    const id = await sessions.create(tokens("a"));
    for (let used = HOUR; used < TOTAL_LIMIT; used += HOUR) {
      time += HOUR;
      expect(await sessions.accessToken(id)).toBe("access-b");
    }
    time += HOUR;
    expect(await sessions.accessToken(id)).toBeNull();
  });

  it("returns the ID token when it ends", async () => {
    const sessions = sessionsWith(neverRenew);
    const id = await sessions.create(tokens("a"));
    expect(await sessions.end(id)).toBe("id-a");
    expect(await sessions.accessToken(id)).toBeNull();
  });
});
