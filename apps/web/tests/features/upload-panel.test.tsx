import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { uploadFile } from "@/features/documents/upload";
import { UploadPanel } from "@/features/documents/upload-panel";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
vi.mock("@/features/documents/upload", () => ({ uploadFile: vi.fn() }));

const send = vi.mocked(uploadFile);

afterEach(cleanup);

beforeEach(() => {
  send.mockReset();
  send.mockResolvedValue();
  render(<UploadPanel slug="acme" maxMegabytes={1} />);
});

function choose(name: string, size: number) {
  const file = new File([new Uint8Array(size)], name);
  fireEvent.change(screen.getByLabelText("Files to upload"), { target: { files: [file] } });
}

test("a file at the limit is sent", async () => {
  choose("fits.txt", 1024 * 1024);
  await screen.findByText("Uploaded");
  expect(send).toHaveBeenCalledOnce();
});

test("a file over the limit is explained without being sent", async () => {
  choose("huge.txt", 1024 * 1024 + 1);
  await screen.findByText("The file is larger than 1 MB.");
  expect(send).not.toHaveBeenCalled();
});
