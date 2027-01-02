const oauthRedirectKey = "cartord.oauth.redirect";

export function getRedirectTarget(value: unknown): string | null {
  let target: string | null = null;
  if (typeof value === "string") target = value;
  else if (value && typeof value === "object") {
    const location = value as Record<string, unknown>;
    if (typeof location.pathname === "string") target = `${location.pathname}${typeof location.search === "string" ? location.search : ""}${typeof location.hash === "string" ? location.hash : ""}`;
  }
  if (!target || !target.startsWith("/") || target.startsWith("//") || /[\\\u0000-\u001f]/.test(target)) return null;
  try {
    const url = new URL(target, window.location.origin);
    if (url.origin !== window.location.origin || ["/signin", "/auth/google/callback"].includes(url.pathname)) return null;
    return `${url.pathname}${url.search}${url.hash}`;
  } catch { return null; }
}

export function rememberOAuthRedirect(target: string | null) {
  try {
    if (target) sessionStorage.setItem(oauthRedirectKey, JSON.stringify({ target, expires: Date.now() + 30 * 60 * 1000 }));
    else sessionStorage.removeItem(oauthRedirectKey);
  } catch {}
}

export function consumeOAuthRedirect(): string | null {
  try {
    const stored = sessionStorage.getItem(oauthRedirectKey);
    sessionStorage.removeItem(oauthRedirectKey);
    if (!stored) return null;
    const value = JSON.parse(stored);
    return typeof value.expires === "number" && value.expires > Date.now() ? getRedirectTarget(value.target) : null;
  } catch { return null; }
}
