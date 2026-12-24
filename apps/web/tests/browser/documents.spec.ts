import { expect, test } from "@playwright/test";
import { upload } from "./documents";
import { createOrganization } from "./organizations";
import { signIn } from "./people";

const text = (content: string) => Buffer.from(content);

test("uploading, watching, filtering and deleting documents", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page);

  await upload(page, [
    { name: "handbook.txt", mimeType: "text/plain", buffer: text("The office opens at nine.") },
    { name: "broken.pdf", mimeType: "application/pdf", buffer: text("%PDF-1.7 nothing here") },
    { name: "picture.png", mimeType: "image/png", buffer: text("not a document") },
  ]);
  const uploads = page.getByRole("region", { name: "Upload" }).getByRole("listitem");
  await expect(uploads.filter({ hasText: "picture.png" })).toContainText("Not uploaded");

  const documents = page.getByRole("main").getByRole("listitem");
  const handbook = documents.filter({ hasText: "Uploaded by you" }).filter({ hasText: "handbook" });
  // Without reloading: the page keeps itself current.
  await expect(handbook).toContainText("Ready", { timeout: 25_000 });
  await expect(documents.filter({ hasText: "This PDF is damaged" })).toHaveCount(1, { timeout: 25_000 });

  await page.getByRole("link", { name: "Failed" }).click();
  await expect(page).toHaveURL(`${address}/documents?status=failed`);
  await expect(handbook).toHaveCount(0);

  await page.getByRole("link", { name: "All" }).click();
  await page.getByRole("button", { name: "Delete handbook.txt" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(handbook).toHaveCount(1);
  await page.getByRole("button", { name: "Delete handbook.txt" }).click();
  await dialog.getByRole("button", { name: "Delete" }).click();
  await expect(handbook).toHaveCount(0);
});

test("large files arrive whole, and too large ones are explained", async ({ page }) => {
  await signIn(page, "alice");
  await createOrganization(page);
  const megabytes = (count: number) => Buffer.alloc(count * 1024 * 1024, "word ");

  // More than the 10 MB at which Next.js would cut off a request seen by its proxy.
  await upload(page, { name: "large.txt", mimeType: "text/plain", buffer: megabytes(15) });
  await expect(page.getByText("15 MB")).toBeVisible({ timeout: 20_000 });
  await upload(page, { name: "huge.txt", mimeType: "text/plain", buffer: megabytes(21) });
  const panel = page.getByRole("region", { name: "Upload" });
  await expect(panel).toContainText("Not uploaded", { timeout: 20_000 });
  await expect(panel).toContainText("The file is larger than 20 MB.");
});

test("uploads from other websites are refused", async ({ page }) => {
  await signIn(page, "alice");
  const address = await createOrganization(page);
  const reply = await page.request.post(`/api${address}/documents`, {
    headers: { Origin: "https://evil.example" },
    multipart: { file: { name: "a.txt", mimeType: "text/plain", buffer: text("hello") } },
  });
  expect(reply.status()).toBe(403);
});
