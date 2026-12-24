import "server-only";
import { z } from "zod";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

const secureUrl = z.url({ protocol: /^https?$/ }).refine((value) => {
  const url = new URL(value);
  return url.protocol === "https:" || LOCAL_HOSTS.has(url.hostname);
}, "must use https, except on this computer");

const configSchema = z.object({
  API_BASE_URL: z.url().default("http://127.0.0.1:8000"),
  WEB_ORIGIN: secureUrl.default("http://localhost:3000").transform((v) => new URL(v).origin),
  AUTH_ISSUER_URL: secureUrl,
  AUTH_CLIENT_ID: z.string().min(1),
  AUTH_CLIENT_SECRET: z.string().min(1),
  SESSION_ENCRYPTION_KEY: z
    .string()
    .transform((value) => Buffer.from(value, "base64"))
    .refine((key) => key.length === 32, "must be 32 bytes in base64"),
  REDIS_URL: z.string().min(1),
  /** The same value as the API's, which has the last word. */
  MAX_UPLOAD_SIZE_MB: z.coerce.number().int().positive().default(20),
});

export type Config = z.infer<typeof configSchema>;

let cached: Config | undefined;

/** Read on first use, not on import, so that building needs no secrets. */
export function getConfig(): Config {
  if (cached) return cached;
  const result = configSchema.safeParse(process.env);
  if (!result.success) {
    // Names only: the values are secrets.
    const problems = result.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`);
    throw new Error(
      `Invalid web settings. Run "npm --prefix apps/web run setup". ${problems.join("; ")}`,
    );
  }
  return (cached = result.data);
}

export function usesHttps(): boolean {
  return getConfig().WEB_ORIGIN.startsWith("https:");
}
