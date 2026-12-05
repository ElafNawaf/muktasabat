import { NoAccess } from "@/components/NoAccess";
import { getTranslations } from "next-intl/server";

import { Topbar } from "@/components/Topbar";
import { api } from "@/lib/api";
import { requireAuth } from "@/lib/auth";
import type { SecuritySettings } from "@/lib/actions";
import type { Role } from "@/lib/types";

import { UsersClient, type AdminUserRow } from "./UsersClient";

export default async function UsersPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const t = await getTranslations("usersPage");
  const me = await requireAuth(locale);
  if (me.role !== "admin") return <NoAccess locale={locale} title={t("title")} user={me} />;

  const [users, roles, security] = await Promise.all([
    api.get<AdminUserRow[]>("/api/v1/auth/admin/users"),
    api.get<Role[]>("/api/v1/roles"),
    api.get<SecuritySettings>("/api/v1/auth/admin/security-settings").catch(() => ({ allow_self_registration: false, allowed_email_domains: null })),
  ]);

  return (
    <>
      <Topbar title={t("title")} user={me} />
      <UsersClient
        users={users}
        roles={roles}
        meId={me.id}
        meUsername={me.username}
        meIsSuper={!!me.is_super_admin}
        security={security}
        locale={locale}
      />
    </>
  );
}
