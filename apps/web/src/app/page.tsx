import { redirect } from "next/navigation";
import { getCurrentUser } from "@/features/auth/current-user";
import { SignInPanel } from "@/features/auth/sign-in-panel";
import { SignOutButton } from "@/features/auth/sign-out-button";
import { safeReturnPath } from "@/lib/auth/return-path";
import { single } from "@/lib/search-params";

export default async function HomePage({ searchParams }: PageProps<"/">) {
  const params = await searchParams;
  const returnPath = safeReturnPath(single(params.return_to));
  const user = await getCurrentUser();
  if (!user) return <SignInPanel returnPath={returnPath} problem={single(params.problem)} />;
  if (returnPath !== "/") redirect(returnPath);
  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <h1 className="text-2xl font-semibold">Welcome, {user.display_name ?? user.email}</h1>
      <SignOutButton />
    </main>
  );
}
