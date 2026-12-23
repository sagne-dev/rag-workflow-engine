import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";
import { takeAttempt } from "@/lib/auth/cookies";
import { finishSignIn } from "@/lib/auth/oidc";
import { startSession } from "@/lib/auth/session";

export async function GET(request: NextRequest) {
  let target = "/?problem=sign-in";
  const attempt = await takeAttempt();
  if (attempt) {
    try {
      await startSession(await finishSignIn(request.nextUrl.search, attempt));
      target = attempt.returnPath;
    } catch (error) {
      // The name only: messages can contain codes or tokens.
      console.error("Sign-in failed:", error instanceof Error ? error.name : "unknown");
    }
  }
  redirect(target);
}
