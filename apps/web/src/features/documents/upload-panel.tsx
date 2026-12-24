"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { uploadFile } from "./upload";

interface Upload {
  key: number;
  name: string;
  progress: number;
  state: "waiting" | "sending" | "done" | "failed";
  error?: string;
}

export function UploadPanel({ slug, maxMegabytes }: { slug: string; maxMegabytes: number }) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const nextKey = useRef(0);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [dragging, setDragging] = useState(false);

  function update(key: number, change: Partial<Upload>) {
    setUploads((all) => all.map((item) => (item.key === key ? { ...item, ...change } : item)));
  }

  function add(files: FileList | null) {
    const added = [...(files ?? [])].map((file) => ({ file, key: nextKey.current++ }));
    setUploads((all) => [
      ...all.filter(({ state }) => state !== "done"),
      ...added.map(({ file, key }) => ({ key, name: file.name, progress: 0, state: "waiting" as const })),
    ]);
    for (const { file, key } of added) {
      // One after another: large files would only slow each other down.
      queue.current = queue.current.then(async () => {
        update(key, { state: "sending" });
        try {
          // Asked before sending: the API may refuse a large file by closing the
          // connection, and the browser then cannot tell why.
          if (file.size > maxMegabytes * 1024 * 1024) {
            throw new Error(`The file is larger than ${maxMegabytes} MB.`);
          }
          await uploadFile(slug, file, (progress) => update(key, { progress }));
          update(key, { state: "done", progress: 1 });
          router.refresh();
        } catch (error) {
          update(key, { state: "failed", error: (error as Error).message });
        }
      });
    }
  }

  return (
    <section aria-label="Upload" className="flex flex-col gap-3">
      <div
        className={`flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-dashed p-4 ${
          dragging ? "border-accent bg-panel" : "border-control"
        }`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          add(event.dataTransfer.files);
        }}
      >
        <input
          ref={input}
          type="file"
          multiple
          accept=".pdf,.txt,.md"
          aria-label="Files to upload"
          className="hidden"
          onChange={(event) => {
            add(event.target.files);
            event.target.value = ""; // So the same file can be chosen again.
          }}
        />
        <Button onClick={() => input.current?.click()}>Upload files</Button>
        <p className="text-sm text-muted">or drop them here. PDF or text files, up to {maxMegabytes} MB each.</p>
      </div>
      {uploads.length > 0 && (
        <ul aria-live="polite" className="flex flex-col gap-2 text-sm">
          {uploads.map(({ key, name, state, progress, error }) => (
            <li key={key} className="flex flex-col gap-1">
              <div className="flex justify-between gap-4">
                <span className="min-w-0 truncate">{name}</span>
                <span className={state === "failed" ? "text-danger" : "text-muted"}>
                  {state === "waiting" && "Waiting"}
                  {state === "sending" && (progress < 1 ? "Uploading" : "Checking")}
                  {state === "done" && "Uploaded"}
                  {state === "failed" && "Not uploaded"}
                </span>
              </div>
              {state === "sending" && (
                <progress
                  value={progress}
                  aria-label={`Upload of ${name}`}
                  className="h-1.5 w-full accent-accent"
                />
              )}
              {error && <p className="text-danger">{error}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
