"use client";

import { useState, useTransition } from "react";

import { purgeUnverified, updateSecuritySettings, type SecuritySettings } from "@/lib/actions";

/** Users page: who may create an account, and clean-up of sign-ups that never confirmed. */
export function SignupSecurity({ initial, unverified, locale }: { initial: SecuritySettings; unverified: number; locale: string }) {
  const ar = locale === "ar";
  const t = (a: string, e: string) => (ar ? a : e);
  const [s, setS] = useState(initial);
  const [domains, setDomains] = useState(initial.allowed_email_domains ?? "");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, start] = useTransition();

  const save = (next: SecuritySettings) =>
    start(async () => {
      const r = await updateSecuritySettings(next);
      if (r.ok) {
        setS(r.data);
        setMsg({ ok: true, text: t("تم الحفظ", "Saved") });
      } else setMsg({ ok: false, text: r.error });
    });

  const purge = () => {
    if (!window.confirm(t(
      `حذف ${unverified} حساب سجّل ذاتياً ولم يدخل النظام قط ولم تُحدد له صلاحية؟ لا يمكن التراجع.`,
      `Delete ${unverified} self-registered account(s) that never signed in and have no role? This can't be undone.`,
    ))) return;
    start(async () => {
      const r = await purgeUnverified();
      setMsg(r.ok ? { ok: true, text: t(`حُذف ${r.data.removed} حساب`, `Removed ${r.data.removed} account(s)`) } : { ok: false, text: r.error });
    });
  };

  return (
    <section className="card su-sec" aria-labelledby="su-sec-h">
      <div className="su-sec-main">
        <span className="ms" aria-hidden>{s.allow_self_registration ? "lock_open" : "lock"}</span>
        <div>
          <h3 id="su-sec-h">{t("إنشاء الحسابات", "Account sign-up")}</h3>
          <p>
            {s.allow_self_registration
              ? t("مفتوح: يمكن لأي شخص التسجيل، ويبقى بلا صلاحية حتى توافق عليه.", "Open: anyone can sign up; they get no access until you approve them.")
              : t("بالدعوة فقط: لا يمكن إنشاء حساب إلا من هنا عبر «دعوة مستخدم».", "Invitation only: accounts are created here with “Invite user”.")}
          </p>
        </div>
        <div className="rs-seg" role="radiogroup" aria-label={t("إنشاء الحسابات", "Account sign-up")}>
          <button type="button" role="radio" aria-checked={!s.allow_self_registration} className={!s.allow_self_registration ? "is-on" : ""}
            disabled={pending} onClick={() => save({ ...s, allow_self_registration: false })}>{t("بالدعوة فقط", "Invitation only")}</button>
          <button type="button" role="radio" aria-checked={s.allow_self_registration} className={s.allow_self_registration ? "is-on" : ""}
            disabled={pending} onClick={() => save({ ...s, allow_self_registration: true })}>{t("مفتوح", "Open")}</button>
        </div>
      </div>
      {s.allow_self_registration && (
        <form className="su-sec-row" onSubmit={(e) => { e.preventDefault(); save({ ...s, allowed_email_domains: domains.trim() || null }); }}>
          <label htmlFor="su-dom">{t("نطاقات البريد المسموحة (اختياري)", "Allowed email domains (optional)")}</label>
          <input id="su-dom" className="input" dir="ltr" placeholder="muktasabat.com, mrc.sa" value={domains} maxLength={500}
            onChange={(e) => setDomains(e.target.value)} />
          <button className="btn btn-secondary btn-sm" disabled={pending}>{t("حفظ", "Save")}</button>
        </form>
      )}
      {unverified > 0 && (
        <div className="su-sec-row">
          <span>{t(`${unverified} حساب سجّل ذاتياً ولم يدخل النظام قط (بلا صلاحية)`, `${unverified} self-registered account(s) never signed in (no role)`)}</span>
          <button type="button" className="btn btn-danger btn-sm" disabled={pending} onClick={purge}>{t("حذفها", "Delete them")}</button>
        </div>
      )}
      {msg && <p className={msg.ok ? "su-ok" : "su-err"} role="status">{msg.text}</p>}
    </section>
  );
}
