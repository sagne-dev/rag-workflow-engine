import { Button } from "@/components/ui/button";

/** An ordinary form, so signing out works even if scripts do not. */
export function SignOutButton() {
  return (
    <form action="/auth/sign-out" method="post">
      <Button type="submit" variant="quiet">
        Sign out
      </Button>
    </form>
  );
}
