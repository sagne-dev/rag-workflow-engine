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

// Browsers scroll by whole pixels, so an edge can miss by a fraction of one.
const ENTIRELY = { ratio: 0.98 };

test("the menu shows the current page on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await signIn(page, "alice");
  const address = await createOrganization(page);
  const menu = page.getByRole("navigation", { name: "Main" });
  const settings = menu.getByRole("link", { name: "Settings" });
  const documents = menu.getByRole("link", { name: "Documents" });

  await page.goto(`${address}/settings`);
  await expect(settings).toBeInViewport(ENTIRELY);
  await expect(documents).not.toBeInViewport(ENTIRELY); // The menu is wider than the phone.

  await page.goto(`${address}/documents`);
  await expect(documents).toBeInViewport(ENTIRELY);
  await page.goBack();
  await expect(settings).toBeInViewport(ENTIRELY);

  // Turning the phone.
  await page.setViewportSize({ width: 640, height: 320 });
  await page.setViewportSize({ width: 320, height: 640 });
  await expect(settings).toBeInViewport(ENTIRELY);
});
