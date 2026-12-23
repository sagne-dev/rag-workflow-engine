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
const secret = ensure("WEB_CLIENT_SECRET", "base64url", "The web app's password at the local login server.");
ensure("INTEGRATION_ENCRYPTION_KEY", "base64", "Encrypts the GitHub tokens that organizations enter. Do not lose or change it.");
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

/** Returns the setting from the root .env, adding a random one if it has no value. */
function ensure(name, encoding, comment) {
  const text = readFileSync(rootEnv, "utf8");
  const existing = new RegExp(`^${name}=[ \\t]*(\\S+)`, "m").exec(text)?.[1];
  if (existing) return existing;
  const value = randomBytes(32).toString(encoding);
  const empty = new RegExp(`^${name}=[ \\t]*$`, "m");
  if (empty.test(text)) {
    writeFileSync(rootEnv, text.replace(empty, () => `${name}=${value}`));
  } else {
    appendFileSync(rootEnv, `${text.endsWith("\n") ? "" : "\n"}\n# ${comment}\n${name}=${value}\n`);
  }
  console.log(`Added ${name} to .env.`);
  return value;
}
