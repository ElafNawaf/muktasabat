import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PresenceTracker } from "@/components/hr/PresenceTracker";
import { PermissionsProvider } from "@/components/PermissionsProvider";
import { api } from "@/lib/api";
import { requireAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";

/** Private screen: keep it out of search results (the public website is what should rank). */
export const metadata: Metadata = { robots: { index: false, follow: false } };


export default async function AppLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const user = await requireAuth(locale);
  // Property owners have their own scoped portal; staff screens are not for them.
  if (user.role === "owner") redirect(`/${locale}/owner`);
  if (user.role === "tenant") redirect(`/${locale}/tenant`);
  // Self-registered, no role yet: nothing to see until an administrator assigns one.
  if (user.role === "pending") redirect(`/${locale}/pending`);
  // /auth/me carries the effective matrix (role + per-user overrides);
  // fall back to the role's matrix for older API builds.
  const myPermissions = user.permissions
    ? (user.permissions as Role["permissions"])
    : (await api.get<Role[]>("/api/v1/roles")).find((r) => r.code === user.role)?.permissions ?? {};

  return (
    <PermissionsProvider role={user.role} permissions={myPermissions}>
      <AppShell
        user={{
          username: user.username,
          role: user.role,
          full_name: locale === "ar" ? user.full_name_ar || user.full_name : user.full_name || user.full_name_ar,
          avatar_url: user.avatar_url,
          is_super_admin: !!user.is_super_admin,
        }}
      >
        {process.env.DEMO_MODE === "1" && (
          <div className="demo-banner" role="note">
            <span className="ms ms-sm" aria-hidden>science</span>
            {locale === "ar"
              ? "نسخة تجريبية: البيانات وهمية للعرض، ولا تُرسل منها أي رسائل. النظام الفعلي على muktasabat.com"
              : "Demo copy: dummy data for showing features; no emails are sent. The live system is muktasabat.com"}
          </div>
        )}
        {children}
        <PresenceTracker />
      </AppShell>
    </PermissionsProvider>
  );
}
