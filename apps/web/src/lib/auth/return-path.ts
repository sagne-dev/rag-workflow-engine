const BASE = "http://return-path.invalid";

/** The path if it stays on this website, otherwise "/". Prevents open redirects. */
export function safeReturnPath(value: string | null | undefined): string {
  if (!value?.startsWith("/")) return "/";
  try {
    const url = new URL(value, BASE);
    // Rebuilding the path also defuses "//host" and "/\host".
    const path = `${url.pathname}${url.search}`;
    return url.origin === BASE && !path.startsWith("//") ? path : "/";
  } catch {
    return "/";
  }
}
