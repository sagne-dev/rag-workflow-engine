import { expect, type Page } from "@playwright/test";

interface TestFile {
  name: string;
  mimeType: string;
  buffer: Buffer;
}

/**
 * Chooses files the way people do. The button opens nothing until the page's code has
 * loaded, while files set directly would be lost without a trace.
 */
export async function upload(page: Page, files: TestFile | TestFile[]): Promise<void> {
  await expect(async () => {
    const [chooser] = await Promise.all([
      page.waitForEvent("filechooser", { timeout: 1_000 }),
      page.getByRole("button", { name: "Upload files" }).click(),
    ]);
    await chooser.setFiles(files);
  }).toPass();
}

/** Uploads a text file on the documents page and waits until it can be asked about. */
export async function uploadText(page: Page, name: string, content: string): Promise<void> {
  await upload(page, { name, mimeType: "text/plain", buffer: Buffer.from(content) });
  const document = page.getByRole("main").getByRole("listitem").filter({ hasText: name });
  await expect(document.filter({ hasText: "Ready" })).toBeVisible({ timeout: 25_000 });
}
