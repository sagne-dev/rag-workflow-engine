import Link from "next/link";

export default function NotFoundPage() {
  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-3 text-muted">
        It may have been deleted, or you may not have access to it.
      </p>
      <Link href="/" className="mt-6 inline-block text-accent underline underline-offset-4">
        Go to the start page
      </Link>
    </main>
  );
}
