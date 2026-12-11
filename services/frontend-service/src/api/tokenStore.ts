import type { Role } from "./types";

interface Stored {
  access: string | null;
  refresh: string | null;
  role: Role | null;
}

const KEY = "cartord.session";
const empty: Stored = { access: null, refresh: null, role: null };
type StorageKind = "sessionStorage" | "localStorage";

let cache: Stored | null = null;
let storageKind: StorageKind = "sessionStorage";

function readStored(kind: StorageKind): Stored | null {
  try {
    const raw = window[kind].getItem(KEY);
    return raw ? { ...empty, ...(JSON.parse(raw) as Partial<Stored>) } : null;
  } catch {
    return null;
  }
}

function removeStored(kind: StorageKind) {
  try {
    window[kind].removeItem(KEY);
  } catch {
    // Storage may be disabled by the browser.
  }
}

function read(): Stored {
  if (cache) return cache;
  const session = readStored("sessionStorage");
  const remembered = session?.access ? null : readStored("localStorage");
  storageKind = remembered?.access ? "localStorage" : "sessionStorage";
  cache = session?.access ? session : remembered?.access ? remembered : empty;
  return cache;
}

export const tokenStore = {
  get: (): Stored => read(),
  set(next: Stored, remember?: boolean) {
    if (remember === undefined) read();
    else storageKind = remember ? "localStorage" : "sessionStorage";

    cache = next;
    removeStored(storageKind === "localStorage" ? "sessionStorage" : "localStorage");
    try {
      window[storageKind].setItem(KEY, JSON.stringify(next));
    } catch {
      // The signed-in session can continue in memory.
    }
  },
  clear() {
    cache = empty;
    storageKind = "sessionStorage";
    removeStored("sessionStorage");
    removeStored("localStorage");
  },
};

export function extractTokens(data: unknown): { access: string | null; refresh: string | null } {
  const response = data && typeof data === "object" ? (data as Record<string, unknown>) : {};
  const nested = response.tokens;
  const tokens =
    nested && typeof nested === "object" ? (nested as Record<string, unknown>) : response;
  const access = tokens.access_token ?? tokens.accessToken ?? tokens.token;
  const refresh = tokens.refresh_token ?? tokens.refreshToken;
  return {
    access: typeof access === "string" ? access : null,
    refresh: typeof refresh === "string" ? refresh : null,
  };
}
