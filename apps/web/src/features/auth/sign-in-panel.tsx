import { buttonClass } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";

const PROBLEMS: Record<string, string> = {
  "sign-in": "Sign-in was not completed. Please try again.",
  unavailable: "The login server cannot be reached. Try again in a moment.",
};

export function SignInPanel({ returnPath, problem }: { returnPath: string; problem?: string }) {
  const href = `/auth/sign-in?${new URLSearchParams({ return_to: returnPath })}`;
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-6 py-16">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight text-balance">
          Answers from your documents, with the quotes to prove it
        </h1>
        <p className="mt-3 text-muted">
          Sign in to search your organization&apos;s documents and ask questions about them.
        </p>
      </div>
      {problem && PROBLEMS[problem] && <Notice tone="error">{PROBLEMS[problem]}</Notice>}
      {/* A plain link: this address leads to another website and must not be preloaded. */}
      <a href={href} className={`${buttonClass()} self-start`}>
        Sign in
      </a>
    </main>
  );
}
