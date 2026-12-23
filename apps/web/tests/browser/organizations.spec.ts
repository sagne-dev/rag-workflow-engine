import { expect, test } from "@playwright/test";
import { createOrganization } from "./organizations";
import { signIn, signInAnew } from "./people";

test("an organization is invisible to people outside it", async ({ browser }) => {
  const alice = await (await browser.newContext()).newPage();
  const bob = await (await browser.newContext()).newPage();
  await signIn(alice, "alice");
  const address = await createOrganization(alice, "Secret project");
  await signIn(bob, "bob");
  for (const path of ["", "/chat", "/documents", "/members", "/settings"]) {
    const reply = await bob.goto(address + path);
    expect(reply!.status(), path).toBe(404);
    expect(await bob.content()).not.toContain("Secret project");
  }
});

test("a visitor signs in and arrives at the page they opened", async ({ page }) => {
  await signInAnew(page, "alice");
  const address = await createOrganization(page);
  await page.getByRole("button", { name: "Sign out" }).click();
  await signInAnew(page, "alice", `${address}/settings`);
  await expect(page).toHaveURL(`${address}/settings`);
});

test("a taken address is explained without losing the input", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page);
  await page.goto("/");
  await page.getByLabel("Name").fill("Second");
  await page.getByLabel("Web address").fill(address.slice("/o/".length));
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toBeVisible();
  await expect(page.getByLabel("Name")).toHaveValue("Second");
});
