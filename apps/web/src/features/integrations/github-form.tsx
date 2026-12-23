"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { connectGitHub } from "./actions";
import { TokenField } from "./token-field";

export function GitHubForm({ slug }: { slug: string }) {
  const [repository, setRepository] = useState("");
  const [token, setToken] = useState("");
  const [connected, setConnected] = useState("");
  const { run, error, pending } = useChange();
  return (
    <form
      aria-labelledby="github"
      className="flex flex-col gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        setConnected("");
        run(
          () => connectGitHub(slug, repository, token),
          () => {
            setConnected(repository);
            setRepository("");
            setToken("");
          },
        );
      }}
    >
      <div className="flex flex-col gap-2">
        <h3 id="github" className="font-semibold">
          Connect GitHub Issues
        </h3>
        <p className="text-sm text-muted">
          In GitHub, open Settings, Developer settings, Personal access tokens, Fine-grained tokens.
          Create one for this repository only, with the permission “Issues: read and write”. The
          repository has to be private.
        </p>
      </div>
      <Field label="Repository" hint="For example acme/support.">
        {(ids) => (
          <input
            {...ids}
            className={controlClass}
            value={repository}
            onChange={(event) => setRepository(event.target.value.trim())}
            pattern="[A-Za-z0-9\-]+/[A-Za-z0-9._\-]+"
            title="owner/name"
            maxLength={140}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            required
          />
        )}
      </Field>
      <TokenField label="Token" value={token} onChange={setToken} />
      {error && <Notice tone="error">{error}</Notice>}
      {connected && <Notice tone="info">{connected} is connected.</Notice>}
      <div>
        <Button type="submit" variant="secondary" disabled={pending}>
          {pending ? "Asking GitHub…" : "Connect"}
        </Button>
      </div>
    </form>
  );
}
