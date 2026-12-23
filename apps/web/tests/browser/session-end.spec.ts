import { expect, test } from "@playwright/test";
import { createOrganization } from "./organizations";
import { signIn } from "./people";

test("an ended session is explained, and signing in leads back", async ({ page, context }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page);
  await page.goto(`${address}/chat`);
  await context.clearCookies(); // As if the session had run out.

  const question = page.getByLabel("Your question");
  await question.fill("Who are you?");
  await question.press("Enter");
  // The page notices as well, and asks to sign in with this page as the way back.
  await expect(page).toHaveURL(`/?return_to=${encodeURIComponent(`${address}/chat`)}`);
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();

  for (const path of ["/chat", "/documents", "/members", "/settings"]) {
    await page.goto(address + path);
    await expect(page).toHaveURL(`/?return_to=${encodeURIComponent(address + path)}`);
  }
  const reply = await page.request.post(`/api${address}/chat`, {
    headers: { Origin: "http://localhost:3000" },
    data: { question: "Who are you?" },
  });
  expect(reply.status()).toBe(401);
});
