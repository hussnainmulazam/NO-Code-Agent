import { NextResponse } from "next/server"
import { createSupabaseServerClient } from "@/lib/supabase/server"

function safeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/home"
  }
  return raw
}

export async function GET(request: Request) {
  const { searchParams, origin } = new URL(request.url)
  const code = searchParams.get("code")
  const error = searchParams.get("error")
  const errorDescription = searchParams.get("error_description")
  const nextPath = safeNextPath(searchParams.get("next"))

  if (error) {
    const errorParam = encodeURIComponent(errorDescription || error)
    return NextResponse.redirect(`${origin}/login?error=${errorParam}`)
  }

  if (code) {
    const supabase = await createSupabaseServerClient()
    if (supabase) {
      const { error: exchangeError } = await supabase.auth.exchangeCodeForSession(code)
      if (!exchangeError) {
        return NextResponse.redirect(`${origin}${nextPath}`)
      }
      const desc = encodeURIComponent(exchangeError.message || "exchange_failed")
      return NextResponse.redirect(`${origin}/login?error=${desc}`)
    }
  }

  return NextResponse.redirect(`${origin}/login?error=oauth_callback_failed`)
}
