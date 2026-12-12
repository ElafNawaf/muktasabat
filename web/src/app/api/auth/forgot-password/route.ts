import { NextResponse } from "next/server";

import { API_BASE } from "@/lib/api";
import { forwardHeaders } from "@/lib/forward";

export async function POST(req: Request) {
  const body = (await req.json()) as { email?: string; locale?: string };
  if (!body.email) {
    return NextResponse.json({ error: "Email required" }, { status: 400 });
  }

  const headers = await forwardHeaders(req);
  headers.set("Content-Type", "application/json");

  const res = await fetch(`${API_BASE}/api/v1/auth/forgot-password`, {
    method: "POST",
    headers,
    body: JSON.stringify({ email: body.email, locale: body.locale }),
    cache: "no-store",
  });

  const data = await res.json().catch(() => ({}));
  if (res.status === 422) return NextResponse.json({ error: "Enter a valid email address" }, { status: 400 });
  if (res.status === 429) return NextResponse.json({ error: "Too many requests. Please wait and try again." }, { status: 429 });
  if (!res.ok) {
    return NextResponse.json({ error: "Request failed" }, { status: 502 });
  }

  return NextResponse.json(data);
}
