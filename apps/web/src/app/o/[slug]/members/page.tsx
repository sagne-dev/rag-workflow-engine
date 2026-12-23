import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { LocalTime } from "@/components/ui/local-time";
import { Pagination } from "@/components/ui/pagination";
import { getCurrentUser } from "@/features/auth/current-user";
import { InviteForm } from "@/features/members/invite-form";
import { listInvitations, listMembers, MEMBERS_PER_PAGE } from "@/features/members/queries";
import { CancelInvitationButton, RemoveMemberButton } from "@/features/members/remove-buttons";
import { RoleForm } from "@/features/members/role-form";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may, ROLE_LABELS } from "@/features/organizations/types";
import { forPage, signInPath } from "@/lib/api-client/for-page";
import { pageNumber } from "@/lib/search-params";

export const metadata: Metadata = { title: "Members" };

export default async function MembersPage({
  params,
  searchParams,
}: PageProps<"/o/[slug]/members">) {
  const organization = await getOrganizationForPage((await params).slug);
  if (!may(organization, "members:view")) notFound();
  const user = (await getCurrentUser()) ?? redirect(await signInPath());
  const page = pageNumber((await searchParams).page);
  const mayManage = may(organization, "members:manage");
  const [members, invitations] = await forPage(
    Promise.all([
      listMembers(organization.id, page),
      mayManage ? listInvitations(organization.id) : [],
    ]),
  );
  const { slug, manageable_roles: roles } = organization;
  const row = "flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3";

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-10 px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold">Members</h1>
        <ul className="divide-y divide-border border-y border-border">
          {members.items.map((member) => {
            const isSelf = member.user_id === user.id;
            const manageable = mayManage && !isSelf && roles.includes(member.role);
            return (
              <li key={member.user_id} className={row}>
                <div className="min-w-0 flex-1 basis-56">
                  <p className="font-medium wrap-anywhere">
                    {member.display_name ?? member.email}
                    {isSelf && <span className="font-normal text-muted"> (you)</span>}
                  </p>
                  {member.display_name && (
                    <p className="text-sm text-muted wrap-anywhere">{member.email}</p>
                  )}
                </div>
                {manageable ? (
                  <div className="flex flex-wrap items-center gap-3">
                    <RoleForm slug={slug} member={member} roles={roles} />
                    <RemoveMemberButton slug={slug} id={member.user_id} email={member.email} />
                  </div>
                ) : (
                  <p className="text-sm text-muted">{ROLE_LABELS[member.role]}</p>
                )}
              </li>
            );
          })}
        </ul>
        <Pagination
          page={page}
          perPage={MEMBERS_PER_PAGE}
          total={members.total}
          href={(toPage) => `/o/${slug}/members?page=${toPage}`}
        />
      </div>
      {mayManage && <InviteForm slug={slug} roles={roles} />}
      {invitations.length > 0 && (
        <section aria-labelledby="invitations" className="flex flex-col gap-4">
          <h2 id="invitations" className="text-lg font-semibold">
            Open invitations
          </h2>
          <ul className="divide-y divide-border border-y border-border">
            {invitations.map(({ id, email, role, expires_at }) => (
              <li key={id} className={row}>
                <div className="min-w-0 flex-1 basis-56">
                  <p className="font-medium wrap-anywhere">{email}</p>
                  <p className="text-sm text-muted">
                    {ROLE_LABELS[role]} · Valid until <LocalTime value={expires_at} />
                  </p>
                </div>
                {roles.includes(role) && <CancelInvitationButton slug={slug} id={id} email={email} />}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
