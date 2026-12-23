import "server-only";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { PATH_HEADER } from "@/lib/auth/path-header";
import { ApiError } from "./client";
import { SignedOutError } from "./session-client";

/**
 * Data for a page. Without a session the visitor signs in and comes back; things that do
 * not exist or belong to others look the same.
 */
export async function forPage<T>(data: Promise<T>): Promise<T> {
  try {
    return await data;
  } catch (error) {
    if (error instanceof SignedOutError) redirect(await signInPath());
    if (error instanceof ApiError && [403, 404, 422].includes(error.status)) notFound();
    throw error;
  }
}

export async function signInPath(): Promise<string> {
  const path = (await headers()).get(PATH_HEADER) ?? "/";
  return `/?${new URLSearchParams({ return_to: path })}`;
}
