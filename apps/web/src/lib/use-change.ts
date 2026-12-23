"use client";

import { useState, useTransition } from "react";
import type { ActionResult } from "./api-client/for-action";

const LOST = "The connection was lost. Check your network and try again.";

/** Runs a server action and keeps its error message and whether it is still running. */
export function useChange() {
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();

  function run<T>(change: () => Promise<ActionResult<T>>, onDone?: (value: T) => void) {
    startTransition(async () => {
      setError(undefined);
      let result: ActionResult<T>;
      try {
        result = await change();
      } catch (thrown) {
        // Redirects travel as errors with a digest and belong to Next.js.
        if (thrown instanceof Error && "digest" in thrown) throw thrown;
        result = { ok: false, error: LOST };
      }
      startTransition(() => {
        if (!result.ok) setError(result.error);
        else onDone?.(result.value);
      });
    });
  }

  return { run, error, pending };
}
