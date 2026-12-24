import { randomUUID } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";

const MAILBOX = "http://127.0.0.1:8025/api/v1";
// Remembers the invented person, so that `returns` can run after a restore.
const REMEMBERED = ".playwright/rehearsal-person.json";

interface Person {
  email: string;
  password: string;
  organization: string;
}

test("signs up, confirms the address, and uploads a file", async ({ page }) => {
  const id = randomUUID().slice(0, 8);
  const person: Person = {
    email: `${id}@rag.test`,
    password: randomUUID(),
    organization: `Rehearsal ${id}`,
  };
  const refused: string[] = [];
  page.on("console", (message) => message.type() === "error" && refused.push(message.text()));

  await page.goto("/");
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Register" }).click();
  await page.getByRole("textbox", { name: "Email" }).fill(person.email);
  await page.getByRole("textbox", { name: "Password", exact: true }).fill(person.password);
  await page.getByRole("textbox", { name: "Confirm password" }).fill(person.password);
  await page.getByRole("textbox", { name: "First name" }).fill("Rehearsal");
  await page.getByRole("textbox", { name: "Last name" }).fill("Person");
  await page.getByRole("button", { name: "Register" }).click();
  await expect(page.getByText(/verify your email/i).first()).toBeVisible();
  await page.goto(await confirmationLink(person.email));

  await page.getByLabel("Name", { exact: true }).fill(person.organization);
  await page.getByRole("button", { name: /create/i }).click();
  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByLabel("Files to upload").setInputFiles({
    name: "kept.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(`Kept text ${id}`),
  });
  await expect(page.getByText("Uploaded", { exact: true })).toBeVisible();
  expect(refused).toEqual([]);
  writeFileSync(REMEMBERED, JSON.stringify(person));
});

test("returns to the same organization and file", async ({ page }) => {
  test.skip(!existsSync(REMEMBERED));
  const person = JSON.parse(readFileSync(REMEMBERED, "utf8")) as Person;
  await signIn(page, person);
  await page.getByRole("link", { name: person.organization }).click();
  await page.getByRole("link", { name: "Documents" }).click();
  await expect(page.getByText("kept.txt", { exact: true })).toBeVisible();
});

async function signIn(page: Page, { email, password }: Person) {
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByRole("textbox", { name: "Email" }).fill(email);
  await page.getByRole("textbox", { name: "Password", exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
}

async function confirmationLink(email: string): Promise<string> {
  let link: string | undefined;
  await expect(async () => {
    const query = new URLSearchParams({ query: `to:${email}` });
    const { messages } = await (await fetch(`${MAILBOX}/search?${query}`)).json();
    const { Text } = await (await fetch(`${MAILBOX}/message/${messages[0].ID}`)).json();
    link = /https:\/\/login\.rag\.test\S+/.exec(Text)?.[0];
    expect(link).toBeDefined();
  }).toPass({ timeout: 15_000 });
  return link!;
}
