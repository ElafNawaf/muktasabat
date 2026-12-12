"use client";

import type { SecuritySettings } from "@/lib/actions";
import { SignupSecurity } from "./SignupSecurity";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState, useTransition } from "react";

import {
  changeUserRole,
  deleteUser,
  toggleUserActive,
  updateRolePermissions,
  updateRoleScope,
  type RolePermissions,
} from "@/lib/actions";
import {
  adminRevokeSessions,
  adminSendResetLink,
  makeSuperAdmin,
  sendUserLinks,
} from "@/lib/account-actions";
import { formatDate } from "@/lib/format";
import {
  MODULE_IDS,
  PERMISSION_ACTIONS,
  type ModuleId,
  type PermissionAction,
  type Role,
} from "@/lib/types";

import { ConfirmDialog } from "@/components/Modal";
import {
  FilterBar,
  FilterClearButton,
  FilterResultMeta,
  FilterSearch,
} from "@/components/EntityFilterBar";
import { usePermissions } from "@/components/PermissionsProvider";
import { InviteUserModal } from "./InviteUserModal";
import { ReinviteModal } from "./ReinviteModal";
import { SetPasswordModal } from "./SetPasswordModal";
import { reinviteAllUsers, type ReinviteResult } from "@/lib/actions";
import { loadRecommendedRoles, type PermMatrix, type RecommendedRole } from "@/lib/workflow-actions";
import { RoleRecommendation } from "./RoleRecommendation";
import { UserPermissionsModal } from "./UserPermissionsModal";
import { WorkflowsAdmin } from "./WorkflowsAdmin";
import { useQuery } from "@/lib/use-query";

export type AdminUserRow = {
  id: number;
  username: string;
  email: string;
  role: string;
  is_active_user: boolean;
  created_at: string;
  is_super_admin?: boolean;
  email_verified?: boolean;
  last_login_at?: string | null;
};

const MODULE_ICON: Record<ModuleId, string> = {
  dashboard: "space_dashboard",
  management_contracts: "handshake",
  company: "apartment",
  owner_portal: "key",
  data: "database",
  properties: "domain",
  contracts: "description",
  payments: "payments",
  owners: "group",
  agents: "support_agent",
  tenants: "person",
  expenses: "receipt_long",
  maintenance: "handyman",
  hr: "badge",
  users: "admin_panel_settings",
  website: "language",
  support: "support",
};

type Tab = "users" | "roles" | "workflows";

export function UsersClient({
  users,
  roles,
  meId,
  meUsername,
  meIsSuper,
  security,
  locale,
}: {
  users: AdminUserRow[];
  roles: Role[];
  meId: number;
  meUsername: string;
  meIsSuper: boolean;
  security: SecuritySettings;
  locale: string;
}) {
  const t = useTranslations("usersPage");
  const tCommon = useTranslations("common");
  const tPerms = useTranslations("perms");
  const { can } = usePermissions();
  const canDeleteUser = can("users", "delete");

  const [tab, setTab] = useState<Tab>("users");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmDel, setConfirmDel] = useState<AdminUserRow | null>(null);
  const [notice, setNotice] = useState<{ text: string; link?: string } | null>(null);
  const [, start] = useTransition();
  const [reinvite, setReinvite] = useState<ReinviteResult | null>(null);
  const [reinviting, setReinviting] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [linking, setLinking] = useState<"invite" | "reset" | null>(null);
  const [setPwUser, setSetPwUser] = useState<AdminUserRow | null>(null);
  const [confirmSuper, setConfirmSuper] = useState<AdminUserRow | null>(null);
  const [permUser, setPermUser] = useState<AdminUserRow | null>(null);
  const [recommended, setRecommended] = useState<Record<string, RecommendedRole> | null>(null);
  useEffect(() => {
    if (tab === "roles" && !recommended) loadRecommendedRoles().then((r) => r.ok && setRecommended(r.data));
  }, [tab, recommended]);
  const hasSuper = users.some((u) => u.is_super_admin);
  // The first super admin is picked by the built-in `admin` account; after
  // that only the current super admin can hand it over.
  const canAssignSuper = meIsSuper || (!hasSuper && meUsername === "admin");
  const superUser = users.find((u) => u.is_super_admin) ?? null;
  const superCandidates = users.filter((u) => u.role === "admin" && u.is_active_user && !u.is_super_admin);
  const [superPick, setSuperPick] = useState<number | "">("");
  const toggleSelected = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const sendLinks = (kind: "invite" | "reset") => {
    if (selected.size === 0) return;
    setError(null);
    setNotice(null);
    setLinking(kind);
    start(async () => {
      const res = await sendUserLinks(Array.from(selected), kind);
      setLinking(null);
      if (!res.ok) return setError(res.error);
      setSelected(new Set());
      setReinvite(res.data);
    });
  };
  const doMakeSuper = () => {
    if (!confirmSuper) return;
    const target = confirmSuper;
    setError(null);
    setBusyId(target.id);
    start(async () => {
      const res = await makeSuperAdmin(target.id);
      setBusyId(null);
      setConfirmSuper(null);
      if (!res.ok) return setError(res.error);
      setNotice({ text: t("superAdminSet", { username: target.username }) });
    });
  };

  // Local mirror of roles so the matrix updates immediately on toggle while the
  // server action runs in the background. revalidatePath then re-fetches.
  const [rolesState, setRolesState] = useState(roles);
  const [selectedRoleCode, setSelectedRoleCode] = useState<string>(roles[0]?.code ?? "");
  const [savingRole, setSavingRole] = useState(false);

  const filtered = users.filter((u) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      u.username.toLowerCase().includes(q) ||
      (u.email ?? "").toLowerCase().includes(q) ||
      u.role.toLowerCase().includes(q)
    );
  });

  // Deep link from Approvals / the sign-up email: /users?q=<username> or ?q=pending
  const qs = useQuery();
  useEffect(() => { if (qs.q) setSearch(qs.q); }, [qs.q]);
  const pendingCount = users.filter((u) => u.role === "pending" && u.is_active_user).length;

  const filtersActive = search.trim() !== "";
  const clearFilters = () => setSearch("");

  const userRoles: { code: string; label: string }[] = useMemo(
    () =>
      rolesState.map((r) => ({
        code: r.code,
        label: locale === "ar" ? r.label_ar : r.label_en,
      })),
    [rolesState, locale],
  );

  const onChangeRole = (u: AdminUserRow, role: string) => {
    if (role === u.role) return;
    setError(null);
    setBusyId(u.id);
    start(async () => {
      const res = await changeUserRole(
        u.id,
        role as "admin" | "manager" | "viewer" | "owner",
      );
      setBusyId(null);
      if (!res.ok) setError(res.error);
    });
  };

  const onSendReset = (u: AdminUserRow) => {
    setError(null);
    setNotice(null);
    setBusyId(u.id);
    start(async () => {
      const res = await adminSendResetLink(u.id);
      setBusyId(null);
      if (!res.ok) return setError(res.error);
      setNotice({
        text: t("resetSent", { email: u.email }),
        link: res.data.debug_reset_url ? `/${locale}${res.data.debug_reset_url}` : undefined,
      });
    });
  };

  const onRevokeSessions = (u: AdminUserRow) => {
    setError(null);
    setNotice(null);
    setBusyId(u.id);
    start(async () => {
      const res = await adminRevokeSessions(u.id);
      setBusyId(null);
      if (!res.ok) return setError(res.error);
      setNotice({ text: t("sessionsRevoked", { username: u.username }) });
    });
  };

  const onToggle = (u: AdminUserRow) => {
    setError(null);
    setBusyId(u.id);
    start(async () => {
      const res = await toggleUserActive(u.id);
      setBusyId(null);
      if (!res.ok) setError(res.error);
    });
  };

  const doDeleteUser = () => {
    if (!confirmDel) return;
    const target = confirmDel;
    setError(null);
    setBusyId(target.id);
    start(async () => {
      const res = await deleteUser(target.id);
      setBusyId(null);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setConfirmDel(null);
    });
  };

  const fmtDate = (iso: string) => formatDate(iso, locale);

  const counts = {
    total: users.length,
    admins: users.filter((u) => u.role === "admin").length,
    active: users.filter((u) => u.is_active_user).length,
    inactive: users.filter((u) => !u.is_active_user).length,
  };

  // Save role permissions. Never call this from inside a state updater: React may
  // replay updaters while the page refreshes, which caused an endless save loop
  // (2026-11-18). Rapid toggles are coalesced into one save per role.
  const pendingRoles = useRef<Map<string, Role>>(new Map());
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const flushing = useRef(false);
  const flushRoles = async () => {
    if (flushing.current) return;
    flushing.current = true;
    try {
      while (pendingRoles.current.size > 0) {
        const batch = Array.from(pendingRoles.current.values());
        pendingRoles.current.clear();
        for (const r of batch) {
          const res = await updateRolePermissions(r.code, r.permissions as RolePermissions);
          if (!res.ok) setError(res.error);
        }
      }
    } finally {
      flushing.current = false;
      setSavingRole(false);
    }
  };
  const persistRole = (next: Role) => {
    if (next.system) return;
    pendingRoles.current.set(next.code, next);
    setSavingRole(true);
    setError(null);
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => { void flushRoles(); }, 400);
  };
  const applyRole = (next: Role) => {
    setRolesState((prev) => prev.map((r) => (r.code === next.code ? next : r)));
    persistRole(next);
  };

  const togglePerm = (code: string, mod: ModuleId, action: PermissionAction) => {
    const r = rolesState.find((x) => x.code === code);
    if (!r || r.system) return;
    const cur = (r.permissions[mod] && r.permissions[mod]![action]) || 0;
    applyRole({
      ...r,
      permissions: { ...r.permissions, [mod]: { ...(r.permissions[mod] ?? {}), [action]: cur ? 0 : 1 } },
    });
  };

  const toggleAllForModule = (code: string, mod: ModuleId, allOn: boolean) => {
    const r = rolesState.find((x) => x.code === code);
    if (!r || r.system) return;
    const filled = Object.fromEntries(PERMISSION_ACTIONS.map((a) => [a, allOn ? 0 : 1])) as Record<PermissionAction, 0 | 1>;
    applyRole({ ...r, permissions: { ...r.permissions, [mod]: filled } });
  };

  const selectedRole = rolesState.find((r) => r.code === selectedRoleCode) ?? rolesState[0];

  return (
    <div className="page screen-enter">
      <div className="page-header">
        <div>
          <h2 className="page-title">{t("title")}</h2>
          <div className="page-subtitle">{t("subtitle")}</div>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            disabled={reinviting}
            onClick={async () => {
              const ar = locale === "ar";
              if (!window.confirm(ar ? "إرسال دعوة جديدة (اسم المستخدم ورابط تعيين كلمة المرور) لكل المستخدمين ما عدا admin؟" : "Send a fresh invitation (username + set-password link) to every user except admin?")) return;
              setReinviting(true);
              const r = await reinviteAllUsers();
              setReinviting(false);
              if (r.ok) setReinvite(r.data);
              else window.alert(r.error);
            }}
          >
            <span className="ms">forward_to_inbox</span> {locale === "ar" ? (reinviting ? "جارٍ الإرسال…" : "إعادة إرسال الدعوات") : reinviting ? "Sending…" : "Re-send invitations"}
          </button>
          <button className="btn btn-primary" onClick={() => setInviteOpen(true)}>
            <span className="ms">person_add</span> {t("inviteUser")}
          </button>
        </div>
      </div>

      <div className="tabs" style={{ marginBottom: 16 }}>
        <button
          className={"tab" + (tab === "users" ? " active" : "")}
          onClick={() => setTab("users")}
        >
          <span className="ms ms-sm">group</span> {t("usersTab")}
          <span className="tab-count">{users.length}</span>
        </button>
        <button
          className={"tab" + (tab === "roles" ? " active" : "")}
          onClick={() => setTab("roles")}
        >
          <span className="ms ms-sm">shield_person</span> {t("rolesTab")}
          <span className="tab-count">{rolesState.length}</span>
        </button>
        <button
          className={"tab" + (tab === "workflows" ? " active" : "")}
          onClick={() => setTab("workflows")}
        >
          <span className="ms ms-sm">account_tree</span> {locale === "ar" ? "مسارات الاعتماد" : "Approval workflows"}
        </button>
      </div>

      {error && (
        <div
          className="badge badge-danger"
          style={{ padding: "8px 12px", fontSize: 12, marginBottom: 12 }}
        >
          {error}
        </div>
      )}

      {!hasSuper && (
        <div className="card super-setup" role="region" aria-label={t("superSetupTitle")}>
          <span className="ms super-setup-icon" aria-hidden>verified_user</span>
          <div style={{ flex: 1, minWidth: 220 }}>
            <strong>{t("superSetupTitle")}</strong>
            <div className="text-sec">{canAssignSuper ? t("superSetupHint") : t("superNoneNote")}</div>
          </div>
          {canAssignSuper && (
            <div className="super-setup-pick">
              <select
                className="select"
                value={superPick}
                onChange={(e) => setSuperPick(e.target.value ? Number(e.target.value) : "")}
                aria-label={t("superSetupPick")}
              >
                <option value="">{t("superSetupPick")}</option>
                {superCandidates.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.username}
                    {u.id === meId ? ` (${t("you")})` : ""} — {u.email.endsWith(".invalid") ? "—" : u.email}
                  </option>
                ))}
              </select>
              <button
                className="btn btn-primary"
                disabled={superPick === ""}
                onClick={() => {
                  const target = users.find((u) => u.id === superPick);
                  if (target) setConfirmSuper(target);
                }}
              >
                {t("makeSuperAdmin")}
              </button>
            </div>
          )}
        </div>
      )}
      {hasSuper && superUser && (
        <div className="super-current text-sec">
          <span className="ms ms-sm" aria-hidden>verified_user</span>
          {t("superCurrent", { username: superUser.username })}
          {meIsSuper && <span> · {t("superHandoverHint")}</span>}
        </div>
      )}

      {notice && (
        <div
          className="badge badge-success"
          role="status"
          style={{ padding: "8px 12px", fontSize: 12, marginBottom: 12, gap: 6 }}
        >
          <span className="ms ms-sm">check_circle</span>
          {notice.text}
          {notice.link && (
            <a className="mono" href={notice.link} style={{ marginInlineStart: 6 }}>
              {notice.link}
            </a>
          )}
        </div>
      )}

      {tab === "users" && (
        <>
          <div className="kpi-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
            <Kpi icon="group" label={t("total")} value={String(counts.total)} />
            <Kpi
              icon="admin_panel_settings"
              label={t("admins")}
              value={String(counts.admins)}
            />
            <Kpi
              icon="check_circle"
              label={t("active")}
              value={String(counts.active)}
              variant="success"
            />
            <Kpi
              icon="block"
              label={t("inactive")}
              value={String(counts.inactive)}
              variant={counts.inactive > 0 ? "warning" : undefined}
            />
          </div>

          {pendingCount > 0 && (
            <div className="us-pending" role="status">
              <span className="ms" aria-hidden>person_alert</span>
              <div>
                <b>{locale === "ar" ? `${pendingCount} حساب جديد بانتظار تحديد الصلاحية` : `${pendingCount} new account${pendingCount > 1 ? "s" : ""} waiting for a role`}</b>
                <span>{locale === "ar" ? "لا يرى هؤلاء أي بيانات حتى تختار لهم دورًا من عمود الدور." : "They can't see any data until you pick a role for them in the Role column."}</span>
              </div>
              <button className="btn btn-secondary btn-sm" onClick={() => setSearch("pending")}>{locale === "ar" ? "عرضهم" : "Show them"}</button>
            </div>
          )}

          <SignupSecurity
            initial={security}
            unverified={users.filter((u) => u.role === "pending" && !u.last_login_at && Date.now() - new Date(u.created_at).getTime() > 3600_000).length}
            locale={locale}
          />

          <FilterBar
            trailing={
              <>
                <FilterResultMeta
                  showing={filtered.length}
                  total={users.length}
                  label={tCommon("showingResults", { showing: filtered.length, total: users.length })}
                />
                {filtersActive && (
                  <FilterClearButton label={tCommon("clearFilters")} onClick={clearFilters} />
                )}
              </>
            }
            search={
              <FilterSearch
                value={search}
                onChange={setSearch}
                placeholder={tCommon("search") + "…"}
              />
            }
          />

          {filtered.length === 0 ? (
            <div
              className="card text-sec"
              style={{ padding: 40, textAlign: "center", fontSize: 13 }}
            >
              {tCommon("noResults")}
            </div>
          ) : (
            <>
            {(() => {
              const selectable = filtered.filter((u) => u.id !== meId && u.is_active_user).map((u) => u.id);
              const allOn = selectable.length > 0 && selectable.every((id) => selected.has(id));
              return (
                <div className={"bulk-bar" + (selected.size ? " is-on" : "")} role="region" aria-label={t("bulkActions")}>
                  <label className="bulk-all">
                    <input
                      type="checkbox"
                      checked={allOn}
                      onChange={() =>
                        setSelected(allOn ? new Set() : new Set([...Array.from(selected), ...selectable]))
                      }
                      aria-label={t("selectAllShown")}
                    />
                    {selected.size ? t("selectedCount", { count: selected.size }) : t("selectUsersHint")}
                  </label>
                  <div style={{ flex: 1 }} />
                  <button className="btn btn-secondary btn-sm" disabled={!selected.size || linking !== null} onClick={() => sendLinks("invite")}>
                    <span className="ms ms-sm">forward_to_inbox</span>
                    {linking === "invite" ? "…" : t("sendInvitation")}
                  </button>
                  <button className="btn btn-secondary btn-sm" disabled={!selected.size || linking !== null} onClick={() => sendLinks("reset")}>
                    <span className="ms ms-sm">lock_reset</span>
                    {linking === "reset" ? "…" : t("sendResetLinks")}
                  </button>
                  {selected.size > 0 && (
                    <button className="btn btn-ghost btn-sm" onClick={() => setSelected(new Set())}>
                      {t("clearSelection")}
                    </button>
                  )}
                </div>
              );
            })()}
            <div className="card card-tight ulist">
              <table className="tbl ulist-tbl" data-nocards>
                <thead>
                  <tr>
                    <th className="ulist-check" aria-label={t("bulkActions")} />
                    <th>{t("usersTab")}</th>
                    <th>{t("roles")}</th>
                    <th>{locale === "ar" ? "الحالة" : "Status"}</th>
                    <th>{t("createdAt")}</th>
                    <th aria-label="actions" />
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((u) => {
                    const isMe = u.id === meId;
                    const isBusy = busyId === u.id;
                    const role = rolesState.find((r) => r.code === u.role);
                    const color = role?.color ?? "#6B7280";
                    const initials = u.username.slice(0, 2).toUpperCase();
                    return (
                      <tr
                        key={u.id}
                        className={[u.is_active_user ? "" : "is-off", selected.has(u.id) ? "is-selected" : ""].join(" ").trim() || undefined}
                      >
                        <td className="ulist-check">
                          {!isMe && u.is_active_user && (
                            <input
                              type="checkbox"
                              checked={selected.has(u.id)}
                              onChange={() => toggleSelected(u.id)}
                              aria-label={t("selectUser", { username: u.username })}
                            />
                          )}
                        </td>
                        <td>
                          <div className="ulist-who">
                            <span className="ulist-av" style={{ ["--c" as string]: color }}>{initials}</span>
                            <span className="ulist-id">
                              <strong>
                                {u.username}
                                {isMe && <span className="badge badge-neutral ulist-me">{t("you")}</span>}
                                {u.is_super_admin && (
                                  <span className="badge badge-primary super-badge" title={t("superAdminHint")}>
                                    <span className="ms ms-sm">verified_user</span> {t("superAdmin")}
                                  </span>
                                )}
                              </strong>
                              <small dir="ltr">{u.email.endsWith(".invalid") ? (locale === "ar" ? "بدون بريد — أضفه لدعوته" : "No email yet — add one to invite") : u.email}</small>
                            </span>
                          </div>
                        </td>
                        <td>
                          <span className="ulist-role" style={{ ["--c" as string]: color }}>
                            <select
                              value={u.role}
                              onChange={(e) => onChangeRole(u, e.target.value)}
                              disabled={isBusy || isMe}
                              aria-label={t("roles")}
                            >
                              {userRoles.map((r) => (
                                <option key={r.code} value={r.code}>
                                  {r.label}
                                </option>
                              ))}
                            </select>
                          </span>
                        </td>
                        <td>
                          <span className={"badge " + (u.is_active_user ? "badge-success" : "badge-neutral")}>
                            <span className="dot" />
                            {u.is_active_user ? t("active") : t("inactive")}
                          </span>
                        </td>
                        <td className="text-sec">{fmtDate(u.created_at)}</td>
                        <td>
                          <div className="ulist-actions">
                            <button
                              className={"btn btn-sm " + (u.is_active_user ? "btn-ghost" : "btn-secondary")}
                              onClick={() => onToggle(u)}
                              disabled={isBusy || isMe}
                            >
                              <span className="ms ms-sm">{u.is_active_user ? "block" : "check"}</span>
                              {u.is_active_user ? t("deactivate") : t("activate")}
                            </button>
                            {u.is_active_user && !isMe && (
                              <>
                                <button
                                  className="icon-btn"
                                  title={t("sendResetLink")}
                                  aria-label={t("sendResetLink")}
                                  onClick={() => onSendReset(u)}
                                  disabled={isBusy}
                                >
                                  <span className="ms ms-sm">lock_reset</span>
                                </button>
                                <button
                                  className="icon-btn"
                                  title={t("signOutEverywhere")}
                                  aria-label={t("signOutEverywhere")}
                                  onClick={() => onRevokeSessions(u)}
                                  disabled={isBusy}
                                >
                                  <span className="ms ms-sm">devices_off</span>
                                </button>
                                {u.role !== "admin" && u.role !== "owner" && u.role !== "tenant" && (
                                  <button
                                    className="icon-btn"
                                    title={locale === "ar" ? "صلاحيات خاصة بالمستخدم" : "Personal permissions"}
                                    aria-label={locale === "ar" ? "صلاحيات خاصة بالمستخدم" : "Personal permissions"}
                                    onClick={() => setPermUser(u)}
                                    disabled={isBusy}
                                  >
                                    <span className="ms ms-sm">tune</span>
                                  </button>
                                )}
                                <button
                                  className="icon-btn"
                                  title={t("setPassword")}
                                  aria-label={t("setPassword")}
                                  onClick={() => setSetPwUser(u)}
                                  disabled={isBusy}
                                >
                                  <span className="ms ms-sm">password</span>
                                </button>
                                {canAssignSuper && u.role === "admin" && !u.is_super_admin && (
                                  <button
                                    className="icon-btn"
                                    title={t("makeSuperAdmin")}
                                    aria-label={t("makeSuperAdmin")}
                                    onClick={() => setConfirmSuper(u)}
                                    disabled={isBusy}
                                  >
                                    <span className="ms ms-sm">verified_user</span>
                                  </button>
                                )}
                              </>
                            )}
                            {isMe && canAssignSuper && u.role === "admin" && !u.is_super_admin && (
                              <button className="btn btn-sm btn-secondary" onClick={() => setConfirmSuper(u)} disabled={isBusy}>
                                <span className="ms ms-sm">verified_user</span> {t("makeMeSuperAdmin")}
                              </button>
                            )}
                            {canDeleteUser && !isMe && (
                              <button
                                className="icon-btn icon-btn--danger"
                                title={tCommon("delete")}
                                aria-label={tCommon("delete")}
                                onClick={() => setConfirmDel(u)}
                                disabled={isBusy}
                              >
                                <span className="ms ms-sm">delete</span>
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            </>
          )}
        </>
      )}

      {tab === "roles" && selectedRole && (
        <div className="roles-layout">
          <aside className="card card-tight" style={{ padding: 8 }}>
            <div
              style={{
                fontSize: 11,
                color: "var(--color-text-secondary)",
                padding: "8px 12px 4px",
                textTransform: "uppercase",
                letterSpacing: 0.5,
              }}
            >
              {t("roles")}
            </div>
            {rolesState.map((r) => {
              const userCount = users.filter((u) => u.role === r.code).length;
              const isSel = r.code === selectedRoleCode;
              return (
                <button
                  key={r.code}
                  className={"role-row" + (isSel ? " sel" : "")}
                  onClick={() => setSelectedRoleCode(r.code)}
                  style={isSel ? { borderInlineStartColor: r.color } : undefined}
                >
                  <div
                    className="role-swatch"
                    style={{ background: r.color }}
                    aria-hidden
                  />
                  <div style={{ flex: 1, minWidth: 0, textAlign: "start" }}>
                    <div style={{ fontWeight: 600, fontSize: 13 }}>
                      {locale === "ar" ? r.label_ar : r.label_en}
                      {r.system && (
                        <span
                          className="badge"
                          style={{
                            marginInlineStart: 8,
                            fontSize: 10,
                            padding: "2px 6px",
                          }}
                        >
                          {t("system")}
                        </span>
                      )}
                    </div>
                    <div className="text-sec" style={{ fontSize: 11 }}>
                      {userCount} {userCount === 1 ? t("oneUser") : t("manyUsers")}
                    </div>
                  </div>
                </button>
              );
            })}
          </aside>

          <section className="role-detail" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="card" style={{ padding: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
                <div
                  style={{
                    width: 56,
                    height: 56,
                    borderRadius: 14,
                    background: `linear-gradient(135deg, ${selectedRole.color}, ${selectedRole.color}cc)`,
                    boxShadow: `0 8px 24px -10px ${selectedRole.color}80`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <span className="ms" style={{ fontSize: 26, color: "#fff" }}>
                    shield
                  </span>
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 16 }}>
                    {locale === "ar" ? selectedRole.label_ar : selectedRole.label_en}
                    {selectedRole.system && (
                      <span
                        className="badge"
                        style={{ marginInlineStart: 10, fontSize: 10, padding: "2px 6px" }}
                      >
                        {t("system")}
                      </span>
                    )}
                  </div>
                  <div className="text-sec" style={{ fontSize: 12.5 }}>
                    {locale === "ar"
                      ? selectedRole.description_ar ?? ""
                      : selectedRole.description_en ?? ""}
                  </div>
                </div>
                <div style={{ textAlign: "end" }}>
                  <div style={{ fontSize: 22, fontWeight: 600, color: selectedRole.color }}>
                    {users.filter((u) => u.role === selectedRole.code).length}
                  </div>
                  <div className="text-sec" style={{ fontSize: 11 }}>
                    {t("users")}
                  </div>
                </div>
              </div>
            </div>

            {!["admin", "owner", "tenant", "pending"].includes(selectedRole.code) && (
              <div className={`card rs-scope ${selectedRole.data_scope === "assigned" ? "is-on" : ""}`}>
                <span className="ms" aria-hidden>{selectedRole.data_scope === "assigned" ? "domain" : "public"}</span>
                <div>
                  <b>{locale === "ar" ? "نطاق البيانات" : "Data scope"}</b>
                  <p className="text-sec">
                    {selectedRole.data_scope === "assigned"
                      ? (locale === "ar" ? "يرى المستخدمون بهذا الدور العقارات المسندة إليهم فقط (الموظف المسؤول في بيانات العقار) وكل ما يرتبط بها: الوحدات والعقود والمستأجرين والملاك والدفعات والمصروفات والصيانة والتجديد." : "Users with this role see only the properties assigned to them (the property's responsible employee) and everything linked: units, leases, tenants, owners, payments, expenses, maintenance and renewals.")
                      : (locale === "ar" ? "يرى المستخدمون بهذا الدور كل السجلات التي تسمح بها صلاحياتهم." : "Users with this role see every record their permissions allow.")}
                  </p>
                </div>
                <div className="rs-seg" role="radiogroup" aria-label={locale === "ar" ? "نطاق البيانات" : "Data scope"}>
                  {(["assigned", "all"] as const).map((v) => (
                    <button key={v} type="button" role="radio" aria-checked={(selectedRole.data_scope ?? "all") === v}
                      className={(selectedRole.data_scope ?? "all") === v ? "is-on" : ""}
                      onClick={() => {
                        if ((selectedRole.data_scope ?? "all") === v) return;
                        setRolesState((prev) => prev.map((r) => (r.code === selectedRole.code ? { ...r, data_scope: v } : r)));
                        start(async () => { const res = await updateRoleScope(selectedRole.code, v); if (!res.ok) setError(res.error); });
                      }}>
                      {v === "assigned" ? (locale === "ar" ? "العقارات المسندة فقط" : "Assigned properties only") : (locale === "ar" ? "كل السجلات" : "All records")}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {!selectedRole.system && recommended?.[selectedRole.code] && (
              <RoleRecommendation
                locale={locale}
                current={selectedRole.permissions as PermMatrix}
                rec={recommended[selectedRole.code]}
                moduleLabel={(m) => tCommon(`modules.${m}`)}
                actionLabel={(a) => tPerms(a)}
                busy={savingRole}
                onApply={(perms) => {
                  applyRole({ ...selectedRole, permissions: perms as Role["permissions"] });
                }}
              />
            )}

            <div className="card card-tight">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  padding: "12px 16px",
                  borderBottom: "1px solid var(--color-border)",
                }}
              >
                <div>
                  <div style={{ fontWeight: 600, fontSize: 13 }}>{t("matrixTitle")}</div>
                  <div className="text-sec" style={{ fontSize: 11.5 }}>
                    {selectedRole.system ? t("matrixHintSystem") : t("matrixHint")}
                    {savingRole && !selectedRole.system && (
                      <span style={{ marginInlineStart: 8 }}>· {t("saving")}</span>
                    )}
                  </div>
                </div>
                {selectedRole.system && (
                  <span
                    className="badge"
                    style={{ alignSelf: "center", fontSize: 11, padding: "4px 10px" }}
                  >
                    <span className="ms ms-sm">lock</span> {t("readOnly")}
                  </span>
                )}
              </div>

              <div className="tbl-wrap">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th style={{ width: 220 }}>{t("module")}</th>
                      {PERMISSION_ACTIONS.map((a) => (
                        <th key={a} style={{ textAlign: "center" }}>
                          {tPerms(a)}
                        </th>
                      ))}
                      <th style={{ textAlign: "center", width: 72 }}>{t("all")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {MODULE_IDS.map((mod) => {
                      const cell = selectedRole.permissions[mod] ?? {};
                      const granted = PERMISSION_ACTIONS.filter((a) => cell[a]).length;
                      const allOn = granted === PERMISSION_ACTIONS.length;
                      return (
                        <tr key={mod}>
                          <td>
                            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                              <span className="ms" style={{ color: selectedRole.color }}>
                                {MODULE_ICON[mod]}
                              </span>
                              <div>
                                <div style={{ fontWeight: 500 }}>{tCommon(`modules.${mod}`)}</div>
                                <div className="text-sec" style={{ fontSize: 11 }}>
                                  {granted}/{PERMISSION_ACTIONS.length} {t("granted")}
                                </div>
                              </div>
                            </div>
                          </td>
                          {PERMISSION_ACTIONS.map((a) => {
                            const on = !!cell[a];
                            return (
                              <td key={a} style={{ textAlign: "center" }}>
                                <button
                                  type="button"
                                  className="icon-btn"
                                  disabled={selectedRole.system}
                                  onClick={() => togglePerm(selectedRole.code, mod, a)}
                                  aria-label={`${tPerms(a)} ${tCommon(`modules.${mod}`)}`}
                                  style={
                                    on
                                      ? {
                                          background: selectedRole.color + "1F",
                                          color: selectedRole.color,
                                          borderColor: selectedRole.color + "55",
                                        }
                                      : undefined
                                  }
                                >
                                  <span className="ms ms-sm">{on ? "check" : "remove"}</span>
                                </button>
                              </td>
                            );
                          })}
                          <td style={{ textAlign: "center" }}>
                            <button
                              type="button"
                              className="icon-btn"
                              disabled={selectedRole.system}
                              onClick={() =>
                                toggleAllForModule(selectedRole.code, mod, allOn)
                              }
                              aria-label={`${t("all")} ${tCommon(`modules.${mod}`)}`}
                              style={
                                allOn
                                  ? {
                                      background: selectedRole.color + "1F",
                                      color: selectedRole.color,
                                      borderColor: selectedRole.color + "55",
                                    }
                                  : undefined
                              }
                            >
                              <span className="ms ms-sm">{allOn ? "select_all" : "deselect"}</span>
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
      )}

      {tab === "workflows" && <WorkflowsAdmin locale={locale} moduleLabel={(m) => tCommon(`modules.${m}`)} />}

      <UserPermissionsModal
        user={permUser}
        locale={locale}
        roleLabel={(code) => {
          const r = rolesState.find((x) => x.code === code);
          return r ? (locale === "ar" ? r.label_ar : r.label_en) : code;
        }}
        moduleLabel={(m) => tCommon(`modules.${m}`)}
        actionLabel={(a) => tPerms(a)}
        onClose={() => setPermUser(null)}
      />
      <ReinviteModal result={reinvite} locale={locale} onClose={() => setReinvite(null)} />
      <SetPasswordModal
        user={setPwUser}
        locale={locale}
        onClose={() => setSetPwUser(null)}
        onDone={(text) => {
          setSetPwUser(null);
          setNotice({ text });
        }}
      />
      <ConfirmDialog
        open={confirmSuper !== null}
        onClose={() => setConfirmSuper(null)}
        onConfirm={doMakeSuper}
        title={t("makeSuperAdmin")}
        message={
          confirmSuper
            ? meIsSuper && confirmSuper.id !== meId
              ? t("handoverConfirm", { username: confirmSuper.username })
              : t("superConfirm", { username: confirmSuper.username })
            : ""
        }
        confirmLabel={t("makeSuperAdmin")}
        cancelLabel={tCommon("cancel")}
        loading={busyId === confirmSuper?.id}
      />
      {inviteOpen && (
        <InviteUserModal
          open={inviteOpen}
          onClose={() => setInviteOpen(false)}
          roles={rolesState}
          locale={locale}
        />
      )}

      <ConfirmDialog
        open={Boolean(confirmDel)}
        onClose={() => {
          setConfirmDel(null);
          setError(null);
        }}
        onConfirm={doDeleteUser}
        title={t("deleteTitle")}
        message={error ?? t("deleteMessage", { username: confirmDel?.username ?? "" })}
        confirmLabel={tCommon("delete")}
        cancelLabel={tCommon("cancel")}
        destructive
        loading={busyId === confirmDel?.id}
      />
    </div>
  );
}

function Kpi({
  icon,
  label,
  value,
  variant,
}: {
  icon: string;
  label: string;
  value: string;
  variant?: "success" | "warning" | "danger";
}) {
  return (
    <div className={"kpi" + (variant ? ` ${variant}` : "")}>
      <div className="kpi-head">
        <div className="kpi-icon">
          <span className="ms">{icon}</span>
        </div>
      </div>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
    </div>
  );
}
