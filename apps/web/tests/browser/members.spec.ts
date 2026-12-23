import { type Browser, expect, type Page, test } from "@playwright/test";
import { uploadText } from "./documents";
import { createOrganization } from "./organizations";
import { type Person, signIn } from "./people";

async function open(browser: Browser, person: Person): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, person);
  return page;
}

async function invite(page: Page, address: string, email: string, role: string): Promise<string> {
  await page.goto(`${address}/members`);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Role", { exact: true }).selectOption(role);
  await page.getByRole("button", { name: "Create link" }).click();
  return page.getByLabel("Invitation link").inputValue();
}

async function changeRole(page: Page, email: string, role: string): Promise<void> {
  await page.getByLabel(`Role of ${email}`).selectOption(role);
  const save = page.getByRole("button", { name: `Save role of ${email}` });
  await save.click();
  await expect(save).toHaveCount(0);
}

test("each role sees and may do only its part", async ({ browser }) => {
  test.setTimeout(80_000);
  const [alice, bob] = await Promise.all([open(browser, "alice"), open(browser, "bob")]);
  const address = await createOrganization(alice, "Roles");
  await uploadText(alice, "from-alice.txt", "Alice wrote this sentence.");
  const link = await invite(alice, address, "bob@example.test", "Viewer");
  await expect(alice.getByRole("heading", { name: "Open invitations" })).toBeVisible();

  await bob.goto(link);
  expect(bob.url()).not.toContain("#"); // The secret does not stay in the address bar.
  await bob.getByRole("button", { name: "Accept invitation" }).click();
  await expect(bob).toHaveURL(`${address}/chat`);

  // A viewer reads.
  const navigation = bob.getByRole("navigation", { name: "Main" });
  await expect(navigation.getByRole("link")).toHaveText(["Chat", "Documents", "Settings"]);
  await navigation.getByRole("link", { name: "Documents" }).click();
  await expect(bob.getByText("from-alice.txt")).toBeVisible();
  await expect(bob.getByRole("button", { name: "Upload files" })).toHaveCount(0);
  await expect(bob.getByRole("button", { name: /^(Delete|Process)/ })).toHaveCount(0);
  expect((await bob.goto(`${address}/members`))!.status()).toBe(404);
  await bob.goto(`${address}/settings`);
  await expect(bob.getByRole("button", { name: "Save name" })).toHaveCount(0);
  const refused = await bob.request.post(`/api${address}/documents`, {
    headers: { Origin: "http://localhost:3000" },
    multipart: { file: { name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("hello") } },
  });
  expect(refused.status()).toBe(403);

  // A member also uploads, and deletes only what is theirs.
  await alice.reload();
  await changeRole(alice, "bob@example.test", "Member");
  await bob.goto(`${address}/documents`);
  await uploadText(bob, "from-bob.txt", "Bob wrote this sentence.");
  await expect(bob.getByRole("button", { name: "Delete from-bob.txt" })).toBeVisible();
  await expect(bob.getByRole("button", { name: "Delete from-alice.txt" })).toHaveCount(0);

  // An admin manages documents, members and viewers, but no owners or admins.
  await changeRole(alice, "bob@example.test", "Admin");
  await bob.reload();
  await expect(bob.getByRole("button", { name: "Delete from-alice.txt" })).toBeVisible();
  await bob.getByRole("link", { name: "Members" }).click();
  await expect(bob.getByLabel("Role", { exact: true }).getByRole("option")).toHaveText([
    "Member",
    "Viewer",
  ]);
  await expect(bob.getByRole("button", { name: "Remove alice@example.test" })).toHaveCount(0);

  // Whoever is removed loses access at once.
  await alice.getByRole("button", { name: "Remove bob@example.test" }).click();
  await alice.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(alice.getByText("bob@example.test")).toHaveCount(0);
  expect((await bob.goto(`${address}/documents`))!.status()).toBe(404);
});

test("an invitation works only for the invited address and until it is cancelled", async ({
  browser,
}) => {
  const [alice, bob] = await Promise.all([open(browser, "alice"), open(browser, "bob")]);
  const address = await createOrganization(alice);
  const alert = bob.getByRole("main").getByRole("alert");

  await bob.goto(await invite(alice, address, "someone@example.test", "Member"));
  await bob.getByRole("button", { name: "Accept invitation" }).click();
  await expect(alert).toContainText("different email address");

  const link = await invite(alice, address, "bob@example.test", "Member");
  await alice.getByRole("button", { name: "Cancel invitation of bob@example.test" }).click();
  await alice.getByRole("dialog").getByRole("button", { name: "Cancel invitation" }).click();
  await expect(alice.getByText("bob@example.test", { exact: true })).toHaveCount(1); // In the link box.
  await bob.goto("/");
  await bob.goto(link);
  await bob.getByRole("button", { name: "Accept invitation" }).click();
  await expect(alert).toContainText("not valid");
});

test("renaming, and leaving only when an owner remains", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page, "Old name");
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("New name");
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(page.getByText("The new name is saved.")).toBeVisible();
  await expect(page.getByRole("banner")).toContainText("New name");
  await page.getByRole("button", { name: "Leave organization" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Leave organization" }).click();
  await expect(dialog.getByRole("alert")).toContainText("at least one owner");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page).toHaveURL(`${address}/settings`);
});
