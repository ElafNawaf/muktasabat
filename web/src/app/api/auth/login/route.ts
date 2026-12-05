import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { API_BASE, REFRESH_COOKIE, TOKEN_COOKIE } from "@/lib/api";
import { forwardHeaders } from "@/lib/forward";

export async function POST(req: Request) {
  const body = (await req.json()) as { username?: string; password?: string };
  if (!body.username || !body.password) {
    return NextResponse.json({ error: "Missing credentials" }, { status: 400 });
  }

  // FastAPI's /auth/login is OAuth2-form-encoded
  const form = new URLSearchParams();
  form.set("username", body.username);
  form.set("password", body.password);

  const headers = await forwardHeaders(req);
  headers.set("Content-Type", "application/x-www-form-urlencoded");

  const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: "POST",
    headers,
    body: form.toString(),
    cache: "no-store",
  });

  if (res.status === 403 || res.status === 429) {
    const err = (await res.json().catch(() => ({}))) as { detail?: unknown };
    const message = typeof err.detail === "string" ? err.detail : "Sign-in blocked";
    return NextResponse.json({ error: message, code: res.status === 429 ? "locked" : "blocked" }, { status: res.status });
  }
  if (!res.ok) {
    const status = res.status === 401 ? 401 : res.status >= 500 ? 502 : res.status;
    const message =
      res.status === 401
        ? "Invalid username or password"
        : "Sign-in failed (server error). Check that the API is running.";
    return NextResponse.json({ error: message }, { status });
  }

  const data = (await res.json()) as {
    access_token: string;
    refresh_token: string;
    user: { id: number; username: string; role: string; email: string };
  };

  const cookieStore = await cookies();
  const isProd = process.env.NODE_ENV === "production";
  cookieStore.set(TOKEN_COOKIE, data.access_token, {
    httpOnly: true,
    sameSite: "lax",
    secure: isProd,
    path: "/",
    maxAge: 60 * 60 * 8, // 8 hours
  });
  cookieStore.set(REFRESH_COOKIE, data.refresh_token, {
    httpOnly: true,
    sameSite: "lax",
    secure: isProd,
    path: "/",
    maxAge: 60 * 60 * 24 * 30, // 30 days
  });

  return NextResponse.json({ user: data.user });
}
