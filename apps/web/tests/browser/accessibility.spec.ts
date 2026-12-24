import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test, type TestInfo } from "@playwright/test";
import { upload, uploadText } from "./documents";
import { createOrganization } from "./organizations";
import { signIn } from "./people";
import { report, setUp } from "./requests";

const PHONE = { width: 360, height: 740 };
const DESKTOP = { width: 1280, height: 800 };

/** Checks the open page in both color schemes and sizes, and keeps pictures of it. */
async function check(page: Page, name: string, info: TestInfo): Promise<void> {
  for (const [size, viewport] of Object.entries({ phone: PHONE, desktop: DESKTOP })) {
    await page.setViewportSize(viewport);
    for (const colorScheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme });
      const scan = new AxeBuilder({ page });
      // The second scheme changes nothing but colors.
      if (colorScheme === "dark") scan.withRules("color-contrast");
      const { violations } = await scan.analyze();
      const problems = violations.map(({ id, nodes }) => `${id}: ${nodes[0]!.html}`);
      expect.soft(problems, `${name}, ${size}, ${colorScheme}`).toEqual([]);
      await page.screenshot({ path: info.outputPath(`${name}-${size}-${colorScheme}.png`) });
    }
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect.soft(overflow, `${name}, ${size}: scrolls sideways`).toBeLessThanOrEqual(0);
  }
}

// Split by area, so that they run at the same time.
test("signing in, starting, invitations and missing pages are accessible", async ({ page }, info) => {
  await page.goto("/");
  await check(page, "sign-in", info);
  await signIn(page, "alice");
  await check(page, "start", info);
  await page.goto("/invite#not-a-real-token");
  await check(page, "invite", info);
  await page.goto("/o/there-is-no-such-place");
  await check(page, "not-found", info);
});

test("documents are accessible", async ({ page }, info) => {
  await signIn(page, "alice");
  await createOrganization(page, "Brightwater Museum");
  await uploadText(page, "visitor-handbook.txt", "The museum opens at nine.");
  await upload(page, {
    name: `a-${"very-".repeat(30)}long-name.pdf`,
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.7 broken"),
  });
  await expect(page.getByText("This PDF is damaged")).toBeVisible({ timeout: 25_000 });
  await check(page, "documents", info);
  await page.getByRole("button", { name: "Delete visitor-handbook.txt" }).click();
  await check(page, "delete", info);
});

test("the chat is accessible", async ({ page }, info) => {
  await signIn(page, "alice");
  const address = await createOrganization(page, "Brightwater Museum");
  await page.goto(`${address}/chat`);
  await check(page, "chat-empty", info);
  await page.goto(`${address}/documents`);
  await uploadText(
    page,
    "visitor-handbook.txt",
    "The museum opens at nine from Tuesday to Sunday. Groups of ten or more must book a week ahead.",
  );
  await page.goto(`${address}/chat`);
  const question = page.getByLabel("Your question");
  await question.fill("zzzz qqqq");
  await question.press("Enter");
  await expect(page.getByText("Not in your documents")).toBeVisible();
  await question.fill("When does the museum open?");
  await question.press("Enter");
  await expect(page.getByRole("blockquote")).toBeVisible();
  await expect(page.getByRole("log").getByRole("article")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Ask", exact: true })).toBeVisible();
  await check(page, "chat", info);
  await page.goto(`${address}/chat/history`);
  await check(page, "history", info);
});

test("members and settings are accessible", async ({ page }, info) => {
  await signIn(page, "alice");
  const address = await createOrganization(page, "Brightwater Museum");
  await page.goto(`${address}/members`);
  await page.getByLabel("Email address").fill("bob@example.test");
  await page.getByRole("button", { name: "Create link" }).click();
  await expect(page.getByLabel("Invitation link")).toBeVisible();
  await check(page, "members", info);
  await setUp(page, address);
  await check(page, "settings", info);
});

test("requests are accessible", async ({ page }, info) => {
  await signIn(page, "alice");
  const address = await createOrganization(page, "Brightwater Museum");
  await setUp(page, address);
  await page.goto(`${address}/requests/new/report_problem`);
  await check(page, "new-request", info);
  await report(page, address, `The door ${"very".repeat(20)} is stuck`, "Ask for approval");
  await check(page, "request", info);
  await page.getByRole("button", { name: "Withdraw request" }).click();
  await check(page, "withdraw", info);
  await page.goto(`${address}/requests`);
  await expect(page.getByRole("link", { name: "The door" })).toBeVisible();
  await check(page, "requests", info);
});

test("usage is accessible", async ({ page }, info) => {
  await signIn(page, "alice");
  const address = await createOrganization(page, "Brightwater Museum");
  await uploadText(page, "visitor-handbook.txt", "The museum opens at nine.");
  await page.goto(`${address}/usage`);
  await page.getByText("Show as a table").click();
  await expect(page.getByRole("table", { name: "Use per day" })).toBeVisible();
  await check(page, "usage", info);
});
