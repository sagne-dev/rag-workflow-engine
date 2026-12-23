const STORAGE_KEY = "invitation";

/**
 * The secret follows the "#", which browsers keep to themselves, so it does not end up in
 * the logs of any server.
 */
export function invitationLink(origin: string, token: string): string {
  return `${origin}/invite#${token}`;
}

/** The secret of the opened link. It is remembered in this tab while signing in. */
export function readInvitation(): string | null {
  return window.location.hash.slice(1) || window.sessionStorage.getItem(STORAGE_KEY);
}

/** Moves the secret out of the address bar, where others could see it. */
export function rememberInvitation(): void {
  const token = window.location.hash.slice(1);
  if (!token) return;
  window.sessionStorage.setItem(STORAGE_KEY, token);
  window.history.replaceState(window.history.state, "", window.location.pathname);
}

export function forgetInvitation(): void {
  window.sessionStorage.removeItem(STORAGE_KEY);
}
