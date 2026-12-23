import { expect, test } from "@playwright/test";
import { uploadText } from "./documents";
import { createOrganization } from "./organizations";
import { signIn } from "./people";

test("asking, checking quotes, following up and deleting", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page);
  await page.getByRole("link", { name: "Chat" }).click();
  await expect(page.getByText("No document is ready yet")).toBeVisible();

  await page.getByRole("link", { name: "Upload a document" }).click();
  await uploadText(page, "handbook.txt", "The office opens at nine. Visitors need a badge.");
  await page.getByRole("link", { name: "Chat" }).click();

  const question = page.getByLabel("Your question");
  await question.fill("When does the office open?");
  await question.press("Enter");
  await expect(page).toHaveURL(new RegExp(`${address}/chat/[0-9a-f-]{36}#latest$`));
  const turns = page.getByRole("log").getByRole("article");
  await expect(turns).toHaveCount(1);
  await expect(turns.first().getByRole("blockquote")).toHaveText("The office opens at nine.");
  await expect(turns.first().getByRole("figure")).toContainText("handbook.txt");
  await expect(turns.first()).toBeFocused();

  await question.fill("Do visitors need a badge?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(turns).toHaveCount(2);
  await expect(turns.last().getByRole("blockquote")).toBeVisible();
  await expect(question).toHaveValue("");

  // Reopened from the list, the conversation is as it was.
  const conversation = page.url().split("#")[0]!;
  await page.getByRole("link", { name: "New conversation" }).click();
  await expect(page).toHaveURL(`${address}/chat`);
  await page.getByLabel("Recent conversations").getByRole("link").first().click();
  await expect(page).toHaveURL(conversation);
  await expect(turns).toHaveCount(2);

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("button", { name: "Delete handbook.txt" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("No documents yet")).toBeVisible();
  await page.goto(conversation);
  await expect(page.getByText("Source deleted.").first()).toBeVisible();
  await expect(page.getByRole("blockquote")).toHaveCount(0);

  await page.getByRole("button", { name: "Delete conversation" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete conversation" }).click();
  await expect(page).toHaveURL(`${address}/chat`);
  expect((await page.goto(conversation))!.status()).toBe(404);
});

test("a question without an answer, and one that cannot be sent", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page);
  await page.goto(`${address}/chat`);
  const question = page.getByLabel("Your question");

  await question.fill("x".repeat(2001));
  await question.press("Enter");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("2000 characters");
  await expect(question).toHaveValue("x".repeat(2001));

  await page.route("**/api/o/*/chat", (route) => route.abort());
  await question.fill("Is anyone there?");
  await question.press("Enter");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("connection was lost");
  await expect(question).toHaveValue("Is anyone there?");
  await page.unroute("**/api/o/*/chat");

  await question.press("Enter");
  await expect(page.getByText("Not in your documents")).toBeVisible();
});
