import { expect, type Page } from "@playwright/test";

/** Uploads a text file on the documents page and waits until it can be asked about. */
export async function uploadText(page: Page, name: string, content: string): Promise<void> {
  await page
    .getByLabel("Files to upload")
    .setInputFiles({ name, mimeType: "text/plain", buffer: Buffer.from(content) });
  const document = page.getByRole("main").getByRole("listitem").filter({ hasText: name });
  await expect(document.filter({ hasText: "Ready" })).toBeVisible({ timeout: 25_000 });
}
