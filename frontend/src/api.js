import { API_BASE } from "./taskOptions";

const CODE_KEY = "accessCode";

// The access code lives in localStorage. Storage can throw (private mode, storage turned
// off), so each access is wrapped: the worst case is that the person is simply signed out.
export function getAccessCode() {
  try {
    return localStorage.getItem(CODE_KEY);
  } catch {
    return null;
  }
}

export function saveAccessCode(code) {
  try {
    localStorage.setItem(CODE_KEY, code);
  } catch {
    /* nothing to do: the person will be asked for their code next time */
  }
}

export function clearAccessCode() {
  try {
    localStorage.removeItem(CODE_KEY);
  } catch {
    /* nothing to do */
  }
}

// Tidy a typed or pasted code: drop spaces, dashes and anything else that isn't a letter or digit,
// capitalise, and group in fours: "abcd efgh..." -> "ABCD-EFGH-...".
export function formatAccessCode(input) {
  const raw = (input || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
  return raw.match(/.{1,4}/g)?.join("-") ?? "";
}

// Every request to the backend goes through here, so the access code is added in this one place.
//
// options.accessCode (optional) overrides the stored code: pass a code to check it, or null to
// send none (public routes like creating a guest). With it set, a 401 is the caller's to handle.
export async function apiFetch(path, options = {}) {
  const { accessCode, ...init } = options;
  const explicit = accessCode !== undefined;
  const code = explicit ? accessCode : getAccessCode();

  const headers = new Headers(init.headers);
  if (code) headers.set("Authorization", `Bearer ${code}`);

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (res.status === 401 && code && !explicit) {
    // The stored code isn't valid any more: forget it and start over from the home screen.
    clearAccessCode();
    window.location.reload();
    // Never settle, so callers don't try to use the error body while the page reloads.
    return new Promise(() => {});
  }
  return res;
}