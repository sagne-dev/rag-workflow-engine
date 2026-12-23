import { expect, type Page } from "@playwright/test";

/** Creates an organization through the website and returns its address. */
export async function createOrganization(page: Page, name = "Browser test"): Promise<string> {
  const slug = `browser-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
  await page.goto("/");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Web address").fill(slug);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page).toHaveURL(`/o/${slug}/documents`);
  return `/o/${slug}`;
}
