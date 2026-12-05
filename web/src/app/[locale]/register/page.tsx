import type { Metadata } from "next";

import { API_BASE } from "@/lib/api";

import { RegisterScreen } from "./RegisterScreen";

/** Private screen: keep it out of search results (the public website is what should rank). */
export const metadata: Metadata = { robots: { index: false, follow: false } };
export const dynamic = "force-dynamic";

async function signupOpen(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/v1/auth/registration-status`, { cache: "no-store" });
    return res.ok ? Boolean(((await res.json()) as { open?: boolean }).open) : false;
  } catch {
    return false;
  }
}

export default async function RegisterPage() {
  return <RegisterScreen open={await signupOpen()} />;
}
