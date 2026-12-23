// Creates the web app's local settings with random secrets. Never overwrites a value.
import { randomBytes } from "node:crypto";
import { appendFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const rootEnv = fileURLToPath(new URL("../../../.env", import.meta.url));
const webEnv = fileURLToPath(new URL("../.env.local", import.meta.url));

if (!existsSync(rootEnv)) {
  console.error("First copy .env.example to .env in the project folder.");
  process.exit(1);
}
const text = readFileSync(rootEnv, "utf8");
let secret = /^WEB_CLIENT_SECRET=(.+)$/m.exec(text)?.[1]?.trim();
if (!secret) {
  secret = randomBytes(32).toString("base64url");
  appendFileSync(
    rootEnv,
    `${text.endsWith("\n") ? "" : "\n"}\n# The web app's password at the local login server.\nWEB_CLIENT_SECRET=${secret}\n`,
  );
  console.log("Added WEB_CLIENT_SECRET to .env.");
}
if (existsSync(webEnv)) {
  console.log("apps/web/.env.local already exists; left unchanged.");
} else {
  const example = readFileSync(new URL("../.env.example", import.meta.url), "utf8");
  const settings = example
    .replace(/^AUTH_CLIENT_SECRET=.*$/m, `AUTH_CLIENT_SECRET=${secret}`)
    .replace(/^SESSION_ENCRYPTION_KEY=.*$/m, `SESSION_ENCRYPTION_KEY=${randomBytes(32).toString("base64")}`);
  writeFileSync(webEnv, settings, { mode: 0o600 });
  console.log("Created apps/web/.env.local.");
}
