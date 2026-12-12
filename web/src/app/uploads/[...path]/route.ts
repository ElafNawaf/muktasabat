import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { API_BASE, TOKEN_COOKIE } from "@/lib/api";

/**
 * Serves files stored on the API's local upload volume (used when S3 is not
 * available) at https://muktasabat.com/uploads/… — the API container has no
 * public port, so Next.js proxies these reads.
 *
 * `private/…` (job-application CVs) is never served here; staff download CVs
 * through the authenticated /api/cms/cv/[id] route.
 *
 * Website media, property photos, avatars and logos are public. Every other file
 * (lease / payment attachments, receipts, property documents, maintenance and support
 * files) is only served to a signed-in, approved account — the API checks the token.
 */
export async function GET(_req: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const parts = path ?? [];
  if (
    parts.length === 0 ||
    parts[0] === "private" ||
    parts.some((p) => p === ".." || p === "." || p.includes("\\") || p.startsWith("."))
  ) {
    return new NextResponse("Not found", { status: 404 });
  }
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  const res = await fetch(`${API_BASE}/uploads/${parts.map(encodeURIComponent).join("/")}`, {
    cache: "no-store",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok || !res.body) return new NextResponse("Not found", { status: 404, headers: { "Cache-Control": "no-store" } });
  const type = res.headers.get("content-type") || "application/octet-stream";
  // SVG / HTML could run script in our origin — never render them inline.
  const inline = /^(image\/(png|jpe?g|webp|gif)|video\/(mp4|webm))$/i.test(type);
  return new NextResponse(res.body, {
    headers: {
      "Content-Type": type,
      "Cache-Control": res.headers.get("cache-control") || "private, no-store",
      "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox",
      "X-Content-Type-Options": "nosniff",
      // Documents (PDF/Word/Excel) download instead of rendering inline.
      ...(inline ? {} : { "Content-Disposition": "attachment" }),
    },
  });
}
