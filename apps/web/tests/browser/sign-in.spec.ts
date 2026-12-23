import { expect, test } from "@playwright/test";
import { signInAnew } from "./people";

test("signing in and out", async ({ page, context }) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  await signInAnew(page, "alice");
  await expect(page).toHaveURL("/");

  const cookies = await context.cookies("http://localhost:3000");
  const session = cookies.find(({ name }) => name === "rag_session");
  expect(session).toMatchObject({ httpOnly: true, sameSite: "Lax" });
  expect(session!.value).toHaveLength(43); // A random ID, not a token.
  expect(cookies.map(({ name }) => name)).toEqual(["rag_session"]);
  // Access tokens start with this. The page's source must not contain one.
  expect(await page.content()).not.toContain("eyJ");

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();

  // The old ID is worthless, and the login server asks for the password again.
  await context.addCookies([session!]);
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in" }).click();
  await expect(page.getByLabel("Username or email")).toBeVisible();
  expect(problems).toEqual([]);
});

test("a sign-in that was not started here is refused", async ({ page }) => {
  await page.goto("/auth/callback?code=stolen&state=forged");
  await expect(page.getByRole("alert").filter({ hasText: "not completed" })).toBeVisible();
});

test("other websites cannot sign someone out", async ({ request }) => {
  const reply = await request.post("/auth/sign-out", {
    headers: { Origin: "https://evil.example" },
    maxRedirects: 0,
  });
  expect(reply.status()).toBe(403);
});

test("pages carry a strict content policy", async ({ page }) => {
  for (const path of ["/", "/status", "/does-not-exist"]) {
    const reply = await page.goto(path);
    const policy = reply!.headers()["content-security-policy"]!;
    expect(policy).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic';/);
    expect(policy).not.toContain("unsafe");
    expect(await page.locator("script:not([nonce])").count()).toBe(0);
  }
});
