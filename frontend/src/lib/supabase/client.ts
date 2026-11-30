import { createBrowserClient } from "@supabase/ssr"

export function normalizeSupabaseUrl(raw?: string): string | null {
  const trimmed = raw?.trim()
  if (!trimmed) return null
  return trimmed.replace(/\/rest\/v1\/?$/i, "").replace(/\/+$/, "")
}

export function createSupabaseBrowserClient() {
  const url = normalizeSupabaseUrl(process.env.NEXT_PUBLIC_SUPABASE_URL)
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY?.trim()
  if (!url || !anonKey) {
    return null
  }
  return createBrowserClient(url, anonKey)
}
