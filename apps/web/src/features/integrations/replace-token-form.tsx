"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { replaceToken } from "./actions";
import { TokenField } from "./token-field";

interface ReplaceTokenFormProps {
  slug: string;
  id: string;
  target: string;
}

/** For a token that expired. The repository stays the same. */
export function ReplaceTokenForm({ slug, id, target }: ReplaceTokenFormProps) {
  const [token, setToken] = useState("");
  const [saved, setSaved] = useState(false);
  const { run, error, pending } = useChange();
  return (
    <details className="basis-full text-sm">
      <summary className="w-fit cursor-pointer text-accent">
        Replace token<span className="sr-only"> for {target}</span>
      </summary>
      <form
        className="flex flex-col gap-4 pt-4"
        onSubmit={(event) => {
          event.preventDefault();
          setSaved(false);
          run(
            () => replaceToken(slug, id, token),
            () => {
              setSaved(true);
              setToken("");
            },
          );
        }}
      >
        <TokenField label="New token" value={token} onChange={setToken} />
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="info">The new token works and is saved.</Notice>}
        <div>
          <Button type="submit" variant="secondary" disabled={pending}>
            {pending ? "Asking GitHub…" : "Save token"}
          </Button>
        </div>
      </form>
    </details>
  );
}
