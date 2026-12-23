import type { Metadata } from "next";
import { getCurrentUser } from "@/features/auth/current-user";
import { SignOutButton } from "@/features/auth/sign-out-button";
import { AcceptInvitation } from "@/features/invitations/accept-invitation";

export const metadata: Metadata = { title: "Invitation" };

export default async function InvitePage() {
  const user = await getCurrentUser();
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-5 px-6 py-16">
      <h1 className="text-2xl font-semibold">You have been invited to an organization</h1>
      <AcceptInvitation email={user?.email} />
      {user && (
        <div>
          <SignOutButton />
        </div>
      )}
    </main>
  );
}
