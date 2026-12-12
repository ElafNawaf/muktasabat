import { NextResponse } from "next/server";

import { API_BASE } from "@/lib/api";
import { forwardHeaders } from "@/lib/forward";

export async function POST(req: Request) {
  const body = (await req.json()) as {
    username?: string;
    email?: string;
    password?: string;
    website?: string;
    elapsed_ms?: number;
  };
  if (!body.username || !body.email || !body.password) {
    return NextResponse.json({ error: "Missing fields" }, { status: 400 });
  }

  const fwd = await forwardHeaders(req);
  fwd.set("Content-Type", "application/json");

  const reg = await fetch(`${API_BASE}/api/v1/auth/register`, {
    method: "POST",
    headers: fwd,
    body: JSON.stringify({
      username: body.username,
      email: body.email,
      password: body.password,
      website: body.website ?? null,
      elapsed_ms: typeof body.elapsed_ms === "number" ? body.elapsed_ms : null,
    }),
    cache: "no-store",
  });

  if (reg.status === 409) {
    const err = (await reg.json().catch(() => ({}))) as { detail?: string | string[] };
    const detail = Array.isArray(err.detail) ? err.detail.join(", ") : err.detail || "Conflict";
    return NextResponse.json({ error: detail }, { status: 409 });
  }

  if ([400, 403, 422, 429].includes(reg.status)) {
    const err = (await reg.json().catch(() => ({}))) as { detail?: unknown };
    const detail = typeof err.detail === "string" ? err.detail : reg.status === 422 ? "Check the form fields" : "Registration failed";
    return NextResponse.json({ error: detail }, { status: reg.status });
  }
  if (!reg.ok) {
    return NextResponse.json({ error: "Registration failed" }, { status: 500 });
  }

  // Email verification gate: do not auto-login. Frontend shows "check your email"
  // and the user activates by clicking the SES link → /verify-email?token=…
  return NextResponse.json({ registered: true, email: body.email });
}
