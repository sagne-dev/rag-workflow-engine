import { readFileSync } from "node:fs";
import path from "node:path";
import { type BrowserContext, expect, type Page } from "@playwright/test";

const realm = JSON.parse(
  readFileSync(path.join(__dirname, "../../../../infra/keycloak/realm.json"), "utf8"),
) as { users: { username: string; credentials: { value: string }[] }[] };

export type Person = "alice" | "bob" | "carol";

function password(person: Person): string {
  const user = realm.users.find(({ username }) => username === person);
  if (!user) throw new Error(`${person} is not in realm.json`);
  return user.credentials[0]!.value;
}

type Cookies = Awaited<ReturnType<BrowserContext["cookies"]>>;
const signedIn = new Map<Person, Cookies>();

/**
 * Starts as a signed-in person. Tests that run one after another share the session to save
 * time, so tests that sign out must use `signInAnew`.
 */
export async function signIn(page: Page, person: Person): Promise<void> {
  const cookies = signedIn.get(person);
  if (!cookies) {
    await signInAnew(page, person);
    signedIn.set(person, await page.context().cookies());
    return;
  }
  await page.context().addCookies(cookies);
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

/** Signs in through the login server's own page. */
export async function signInAnew(page: Page, person: Person, startAt = "/"): Promise<void> {
  await page.goto(startAt);
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByLabel("Username or email").fill(person);
  await page.getByRole("textbox", { name: "Password" }).fill(password(person));
  await page.getByRole("button", { name: "Sign In" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}
