import { createSupabaseBrowserClient } from "@/lib/supabase/client"

// ---------------------------------------------------------------------------
// Human-readable error messages by HTTP status / network cause.
// Technical detail is logged to the console only — never shown to the user.
// ---------------------------------------------------------------------------
export type ApiErrorCause =
  | "unauthenticated"   // 401
  | "forbidden"         // 403
  | "no_workspace"      // 422 missing X-Workspace-Id
  | "server_error"      // 5xx
  | "network"           // fetch threw (offline / CORS / DNS)
  | "unknown"

export interface ApiError {
  cause: ApiErrorCause
  /** Safe, human-readable sentence to display in the UI. */
  message: string
  /** Technical detail — log this, never render it. */
  detail: string
}

/**
 * Converts a failed Response (or a thrown error) into a structured ApiError.
 *
 * Usage — after a fetch:
 *   if (!res.ok) {
 *     const err = await classifyApiError(res)
 *     console.error("[API]", err.detail)
 *     setError(err.message)
 *     return
 *   }
 *
 * Usage — in a catch block:
 *   } catch (e) {
 *     const err = classifyNetworkError(e)
 *     console.error("[API]", err.detail)
 *     setError(err.message)
 *   }
 */
export async function classifyApiError(res: Response, context = ""): Promise<ApiError> {
  let bodyText = ""
  try {
    bodyText = await res.text()
  } catch {
    // ignore body read errors
  }
  const detail = `${context ? context + " " : ""}HTTP ${res.status} ${res.statusText} — ${bodyText.slice(0, 300)}`

  if (res.status === 401) {
    return { cause: "unauthenticated", message: "Please sign in again.", detail }
  }
  if (res.status === 403) {
    return { cause: "forbidden", message: "You do not have access.", detail }
  }
  if (res.status === 422) {
    // Treat a missing workspace header (common 422 from our backend) specially
    if (bodyText.includes("workspace") || bodyText.includes("Workspace")) {
      return { cause: "no_workspace", message: "Choose a workspace first.", detail }
    }
  }
  if (res.status >= 500) {
    return { cause: "server_error", message: "Server error — please try again.", detail }
  }
  return { cause: "unknown", message: "Something went wrong — please try again.", detail }
}

export function classifyNetworkError(err: unknown, context = ""): ApiError {
  const raw = err instanceof Error ? err.message : String(err)
  const detail = `${context ? context + " " : ""}Network error — ${raw}`
  return { cause: "network", message: "Cannot reach the server — check your connection.", detail }
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? ""
const WORKSPACE_STORAGE_KEY = "handoff-workspace-id"

let redirectingOn401 = false

export function getStoredWorkspaceId(): string {
  if (typeof window === "undefined") return ""
  return window.localStorage.getItem(WORKSPACE_STORAGE_KEY) ?? ""
}

export function setStoredWorkspaceId(id: string): void {
  if (typeof window === "undefined") return
  if (id) {
    window.localStorage.setItem(WORKSPACE_STORAGE_KEY, id)
  } else {
    window.localStorage.removeItem(WORKSPACE_STORAGE_KEY)
  }
}

export function resetAuthRedirectGuard(): void {
  redirectingOn401 = false
}

export async function apiFetch(
  path: string,
  init: RequestInit = {}
): Promise<Response> {
  if (!API_BASE_URL) {
    throw new Error("Backend API URL is not configured.")
  }

  const headers = new Headers(init.headers)
  if (!headers.has("Content-Type") && init.body && typeof init.body === "string") {
    headers.set("Content-Type", "application/json")
  }

  const supabase = createSupabaseBrowserClient()
  if (supabase) {
    const { data } = await supabase.auth.getSession()
    const token = data.session?.access_token
    if (token) {
      headers.set("Authorization", `Bearer ${token}`)
    }
  }

  const needsWorkspaceHeader =
    !path.startsWith("/me") && !path.startsWith("/workspaces")
  const workspaceId = getStoredWorkspaceId()
  if (needsWorkspaceHeader && workspaceId && !headers.has("X-Workspace-Id")) {
    headers.set("X-Workspace-Id", workspaceId)
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    credentials: "include",
  })

  if (response.status === 401 && typeof window !== "undefined") {
    if (
      !redirectingOn401 &&
      !window.location.pathname.startsWith("/login") &&
      !window.location.pathname.startsWith("/signup")
    ) {
      redirectingOn401 = true
      if (supabase) {
        await supabase.auth.signOut().catch(() => {})
      }
      const next = encodeURIComponent(window.location.pathname)
      window.location.replace(`/login?session_expired=1&next=${next}`)
    }
  }

  return response
}
