import type { Metadata } from "next";
import { LeaveButton } from "@/features/organizations/leave-button";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { RenameForm } from "@/features/organizations/rename-form";
import { may, ROLE_LABELS } from "@/features/organizations/types";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage({ params }: PageProps<"/o/[slug]/settings">) {
  const organization = await getOrganizationForPage((await params).slug);
  const { name, slug, role } = organization;
  return (
    <div className="mx-auto flex w-full max-w-xl flex-col gap-10 px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">Settings</h1>
        {may(organization, "tenant:update") && <RenameForm slug={slug} name={name} />}
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
          <dt className="text-muted">Web address</dt>
          <dd className="wrap-anywhere">{slug}</dd>
          <dt className="text-muted">Your role</dt>
          <dd>{ROLE_LABELS[role]}</dd>
        </dl>
      </div>
      <section aria-labelledby="leave" className="flex flex-col items-start gap-3">
        <h2 id="leave" className="text-lg font-semibold">
          Leave this organization
        </h2>
        <p className="text-sm text-muted">
          An organization always keeps at least one owner. As the only owner, make someone else an
          owner first.
        </p>
        <LeaveButton slug={slug} name={name} />
      </section>
    </div>
  );
}
