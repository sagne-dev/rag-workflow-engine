import { type Browser, expect, type Page } from "@playwright/test";
import { type Person, signIn } from "./people";

/** A separate browser window for each person. */
export async function open(browser: Browser, person: Person): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, person);
  return page;
}

export async function invite(
  page: Page,
  address: string,
  email: string,
  role: string,
): Promise<string> {
  await page.goto(`${address}/members`);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Role", { exact: true }).selectOption(role);
  await page.getByRole("button", { name: "Create link" }).click();
  return page.getByLabel("Invitation link").inputValue();
}

export async function accept(page: Page, address: string, link: string): Promise<void> {
  await page.goto(link);
  await expect(page).not.toHaveURL(/#/); // The secret does not stay in the address bar.
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page).toHaveURL(`${address}/chat`);
}

export async function changeRole(page: Page, email: string, role: string): Promise<void> {
  await page.getByLabel(`Role of ${email}`).selectOption(role);
  const save = page.getByRole("button", { name: `Save role of ${email}` });
  await save.click();
  await expect(save).toHaveCount(0);
}
