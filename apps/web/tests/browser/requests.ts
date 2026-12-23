import { expect, type Page } from "@playwright/test";

/** Connects the practice ticket system and leads "Report a problem" to it. */
export async function setUp(page: Page, address: string): Promise<void> {
  await page.goto(`${address}/settings`);
  await page.getByRole("button", { name: "Add practice connection" }).click();
  await expect(page.getByRole("list", { name: "Connections" })).toContainText("Practice");
  await page.getByLabel("“Report a problem” leads to").selectOption({ label: "Practice (sends nothing)" });
  await saveAction(page);
}

export async function saveAction(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Save action" }).click();
  await expect(page.getByText("The settings are saved.")).toBeVisible();
}

export async function report(page: Page, address: string, title: string, button: string): Promise<void> {
  await page.goto(`${address}/requests`);
  await page.getByRole("link", { name: "Report a problem" }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Description").fill("It should open.\nIt does not.");
  await page.getByLabel("Priority").selectOption("High");
  await page.getByRole("button", { name: button }).click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
}
