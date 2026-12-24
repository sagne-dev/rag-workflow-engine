import { expect, test } from "@playwright/test";
import { uploadText } from "./documents";
import { accept, invite, open } from "./members";
import { createOrganization } from "./organizations";

test("owners see what was used, and members do not", async ({ browser }) => {
  const alice = await open(browser, "alice");
  const address = await createOrganization(alice);
  await alice.getByRole("link", { name: "Usage" }).click();
  await expect(alice.getByRole("heading", { level: 1 })).toHaveText(/^Usage in /);
  await expect(alice.getByText("AI was not used in this month.")).toBeVisible();

  await alice.goto(`${address}/documents`);
  await uploadText(alice, "hours.txt", "The office opens at nine.");
  await alice.goto(`${address}/usage`);
  const types = alice.getByRole("table", { name: "Cost by type of use" });
  await expect(types.getByRole("row", { name: /Preparing documents/ })).toContainText("1");
  await expect(alice.getByText("1 of 1,000 documents")).toBeVisible();
  await alice.getByText("Show as a table").click();
  await expect(alice.getByRole("table", { name: "Use per day" }).getByRole("row")).toHaveCount(2);

  const now = alice.url();
  await alice.getByRole("navigation", { name: "Month" }).getByRole("link").click();
  await expect(alice).not.toHaveURL(now);
  await expect(alice.getByText("AI was not used in this month.")).toBeVisible();

  const bob = await open(browser, "bob");
  await accept(bob, address, await invite(alice, address, "bob@example.test", "member"));
  await expect(bob.getByRole("link", { name: "Documents" })).toBeVisible();
  await expect(bob.getByRole("link", { name: "Usage" })).toHaveCount(0);
  await bob.goto(`${address}/usage`);
  await expect(bob.getByRole("heading", { level: 1 })).not.toHaveText(/Usage/);
});
