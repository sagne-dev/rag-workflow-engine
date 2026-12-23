import { type Browser, expect, type Page, test } from "@playwright/test";
import { accept, changeRole, invite, open } from "./members";
import { createOrganization } from "./organizations";
import { signIn } from "./people";
import { report, saveAction, setUp } from "./requests";

const main = (page: Page) => page.getByRole("main");
const requestsLink = (page: Page) =>
  page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Requests/ });

/** Alice owns an organization in which problems can be reported, and Bob belongs to it. */
async function twoPeople(browser: Browser, role: string) {
  const [alice, bob] = await Promise.all([open(browser, "alice"), open(browser, "bob")]);
  const address = await createOrganization(alice, "Requests");
  await setUp(alice, address);
  await accept(bob, address, await invite(alice, address, "bob@example.test", role));
  return { alice, bob, address };
}

test("a request is approved by someone else, then sent", async ({ browser }) => {
  const { alice, bob, address } = await twoPeople(browser, "Member");

  // Bob asks, and cannot decide about it.
  await report(bob, address, "The door is stuck", "Ask for approval");
  await expect(main(bob)).toContainText("Waiting for approval");
  await expect(bob.getByRole("button", { name: "Withdraw request" })).toBeVisible();
  await expect(bob.getByRole("button", { name: /Approve|Reject/ })).toHaveCount(0);

  // Alice is told, sees exactly what is sent, and approves.
  await alice.goto(`${address}/requests`);
  await expect(requestsLink(alice)).toHaveText("Requests1 waiting for you");
  await alice.getByRole("link", { name: "Waiting for you", exact: true }).click();
  await alice.getByRole("link", { name: "The door is stuck" }).click();
  await expect(main(alice)).toContainText("Practice (sends nothing)");
  await expect(main(alice)).toContainText("Priority: high");
  await alice.getByRole("button", { name: "Approve and send" }).click();
  // Without reloading: the page keeps itself current.
  await expect(main(alice)).toContainText("This was practice.", { timeout: 25_000 });
  await expect(alice.getByRole("button", { name: "Approve and send" })).toHaveCount(0);
  await expect(requestsLink(alice)).toHaveText("Requests");
  await bob.reload();
  await expect(main(bob)).toContainText("TEST-");
});

test("a rejected request is not sent, and a withdrawn one cannot be approved", async ({ browser }) => {
  const { alice, bob, address } = await twoPeople(browser, "Member");
  await report(bob, address, "Rejected one", "Ask for approval");
  await alice.goto(bob.url());
  await alice.getByRole("button", { name: "Reject" }).click();
  await alice.getByRole("dialog").getByRole("button", { name: "Reject" }).click();
  await expect(main(alice)).toContainText("Nothing was sent.");
  await report(bob, address, "Withdrawn one", "Ask for approval");
  await alice.goto(bob.url());
  await expect(alice.getByRole("button", { name: "Approve and send" })).toBeVisible();
  await bob.getByRole("button", { name: "Withdraw request" }).click();
  await bob.getByRole("dialog").getByRole("button", { name: "Withdraw request" }).click();
  await expect(main(bob)).toContainText("Withdrawn");
  await alice.getByRole("button", { name: "Approve and send" }).click();
  await expect(main(alice).getByText("Withdrawn", { exact: true })).toBeVisible();
});

test("owners decide whether admins approve, and viewers have no part in it", async ({ browser }) => {
  const { alice, bob, address } = await twoPeople(browser, "Admin");
  await report(alice, address, "From the owner", "Ask for approval");
  const fromOwner = alice.url();
  await bob.goto(`${address}/settings`);
  await expect(bob.getByLabel("“Report a problem” leads to")).toBeVisible();
  await expect(bob.getByLabel("Admins may approve too")).toHaveCount(0);
  await bob.goto(fromOwner);
  await expect(main(bob)).toContainText("Waiting for approval");
  await expect(bob.getByRole("button", { name: "Approve and send" })).toHaveCount(0);
  await alice.goto(`${address}/settings`);
  await alice.getByLabel("Admins may approve too").check();
  await saveAction(alice);
  await bob.reload();
  await expect(bob.getByRole("button", { name: "Approve and send" })).toBeVisible();

  await alice.goto(`${address}/members`);
  await changeRole(alice, "bob@example.test", "Viewer");
  for (const path of [`${address}/requests`, `${address}/requests/new/report_problem`, fromOwner]) {
    expect((await bob.goto(path))!.status()).toBe(404);
  }
});

test("someone alone can do without approval, until the connection is removed", async ({ page }) => {
  await signIn(page, "carol");
  const address = await createOrganization(page, "Alone");
  await page.goto(`${address}/requests`);
  await expect(main(page)).toContainText("Nothing can be requested yet.");
  await setUp(page, address);
  await page.getByLabel("Requests need approval").uncheck();
  await saveAction(page);
  await report(page, address, "Sent at once", "Send");
  await expect(main(page)).toContainText("This was practice.", { timeout: 25_000 });

  await page.goto(`${address}/settings`);
  await page.getByRole("button", { name: "Remove Practice (sends nothing)" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page.getByText("Nothing is connected yet.")).toBeVisible();
  expect((await page.goto(`${address}/requests/new/report_problem`))!.status()).toBe(404);
  await page.goto(`${address}/requests`);
  await expect(page.getByRole("link", { name: "Sent at once" })).toBeVisible();
});

test("AI fills in the form, and a person sends it", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page, "Requests");
  await setUp(page, address);
  await page.goto(`${address}/requests`);
  await page.getByRole("link", { name: "Report a problem" }).click();
  await page.getByLabel(/own words/).fill("The heating is off. This is urgent.");
  await page.getByRole("button", { name: "Fill in the form" }).click();
  await expect(page.getByText("Check every field before you send it.")).toBeVisible();
  await expect(page.getByLabel("Title")).toHaveValue("The heating is off.");
  await expect(page.getByLabel("Priority")).toHaveValue("high");
  await page.getByLabel("Title").fill("Heating off in room 4");
  await page.getByRole("button", { name: "Ask for approval" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Heating off in room 4" })).toBeVisible();
  await expect(main(page)).toContainText("Waiting for approval");
});
