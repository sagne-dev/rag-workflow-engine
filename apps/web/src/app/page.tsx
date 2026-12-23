import { redirect } from "next/navigation";
import { getCurrentUser } from "@/features/auth/current-user";
import { SignInPanel } from "@/features/auth/sign-in-panel";
import { SignOutButton } from "@/features/auth/sign-out-button";
import { CreateOrganizationForm } from "@/features/organizations/create-organization-form";
import { OrganizationList } from "@/features/organizations/organization-list";
import { listOrganizations } from "@/features/organizations/queries";
import { forPage } from "@/lib/api-client/for-page";
import { safeReturnPath } from "@/lib/auth/return-path";
import { single } from "@/lib/search-params";

export default async function HomePage({ searchParams }: PageProps<"/">) {
  const params = await searchParams;
  const returnPath = safeReturnPath(single(params.return_to));
  const user = await getCurrentUser();
  if (!user) return <SignInPanel returnPath={returnPath} problem={single(params.problem)} />;
  if (returnPath !== "/") redirect(returnPath);
  const organizations = await forPage(listOrganizations());
  return (
    <main className="mx-auto flex max-w-xl flex-col gap-10 px-6 py-12">
      <div className="flex items-center justify-between gap-4 text-sm text-muted">
        <span className="min-w-0 truncate">{user.email}</span>
        <SignOutButton />
      </div>
      {organizations.length > 0 && (
        <section className="flex flex-col gap-4">
          <h1 className="text-2xl font-semibold">Your organizations</h1>
          <OrganizationList organizations={organizations} />
        </section>
      )}
      <section className="flex flex-col gap-4">
        {organizations.length > 0 ? (
          <h2 className="text-lg font-semibold">Create another organization</h2>
        ) : (
          <>
            <h1 className="text-2xl font-semibold">Create your organization</h1>
            <p className="text-muted">
              Joining an existing one? Ask an owner or admin for an invitation link.
            </p>
          </>
        )}
        <CreateOrganizationForm />
      </section>
    </main>
  );
}
