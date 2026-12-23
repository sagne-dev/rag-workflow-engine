import "server-only";
import { setTimeout as sleep } from "node:timers/promises";
import { createClient } from "redis";
import { getConfig } from "@/lib/config";
import type { KeyValueStore } from "./sessions";

const CONNECT_LIMIT = 3_000;

function connect() {
  const client = createClient({
    url: getConfig().REDIS_URL,
    // Fail at once while disconnected, instead of letting pages hang.
    disableOfflineQueue: true,
    socket: { connectTimeout: CONNECT_LIMIT, reconnectStrategy: (n) => Math.min(n * 200, 2_000) },
  });
  client.on("error", (error: Error) => console.error("Redis connection failed:", error.name));
  return { client, ready: client.connect() };
}

// Survives reloads of this module during development.
const shared = globalThis as typeof globalThis & { __redis?: ReturnType<typeof connect> };

async function getClient() {
  const { client, ready } = (shared.__redis ??= connect());
  if (!client.isReady) await Promise.race([ready, sleep(CONNECT_LIMIT)]);
  return client;
}

export const redisStore: KeyValueStore = {
  async get(key) {
    return (await getClient()).get(key);
  },
  async set(key, value, ttl, only) {
    const condition = only && ({ new: "NX", existing: "XX" } as const)[only];
    const reply = await (await getClient()).set(key, value, {
      expiration: { type: "PX", value: ttl },
      ...(condition && { condition }),
    });
    return reply !== null;
  },
  async extend(key, ttl) {
    await (await getClient()).pExpire(key, ttl);
  },
  async delete(key) {
    await (await getClient()).del(key);
  },
};
