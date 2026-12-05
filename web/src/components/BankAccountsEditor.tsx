"use client";

import { useEffect, useState } from "react";

import { bankBuildings, type BankBuilding } from "@/lib/actions";
import type { BankAccount } from "@/lib/types";

const BANKS: Record<string, string> = {
  "10": "البنك الأهلي السعودي", "15": "بنك البلاد", "20": "بنك الرياض", "30": "البنك العربي الوطني",
  "45": "البنك السعودي الأول", "55": "البنك السعودي الفرنسي", "60": "بنك الجزيرة", "65": "البنك السعودي للاستثمار",
  "80": "مصرف الراجحي", "05": "مصرف الإنماء", "90": "بنك الخليج الدولي", "95": "بنك الإمارات دبي الوطني", "36": "دويتشه بنك",
};

export const normIban = (v: string) => v.replace(/[\s-]+/g, "").toUpperCase();

export function ibanValid(raw: string): boolean {
  const v = normIban(raw);
  if (!/^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$/.test(v)) return false;
  if (v.startsWith("SA") && v.length !== 24) return false;
  const moved = v.slice(4) + v.slice(0, 4);
  let rem = 0;
  for (const ch of moved) {
    const n = parseInt(ch, 36);
    for (const d of String(n)) rem = (rem * 10 + Number(d)) % 97;
  }
  return rem === 1;
}

const bankOf = (iban: string) => {
  const v = normIban(iban);
  return v.startsWith("SA") && v.length >= 6 ? BANKS[v.slice(4, 6)] ?? null : null;
};

const spaced = (v: string) => normIban(v).replace(/(.{4})/g, "$1 ").trim();

/** Accounts from an owner/agent record; falls back to the single legacy IBAN. */
export function initialAccounts(rec?: { bank_accounts?: BankAccount[]; iban?: string | null; bank_name?: string | null } | null): BankAccount[] {
  if (rec?.bank_accounts?.length) return rec.bank_accounts.map((a) => ({ ...a, building_ids: [...(a.building_ids ?? [])] }));
  if (rec?.iban) return [{ iban: rec.iban, bank_name: rec.bank_name ?? null, is_default: true, building_ids: [] }];
  return [];
}

/** Returns an error message, or null when every account is valid. */
export function accountsError(list: BankAccount[], ar: boolean): string | null {
  const seen = new Set<string>();
  for (const [i, a] of list.entries()) {
    const v = normIban(a.iban);
    if (!v) return ar ? `أدخل رقم الآيبان للحساب ${i + 1}` : `Enter the IBAN of account ${i + 1}`;
    if (!ibanValid(v)) return ar ? `رقم الآيبان للحساب ${i + 1} غير صحيح` : `Account ${i + 1}: invalid IBAN`;
    if (seen.has(v)) return ar ? "الآيبان مكرر" : "Duplicate IBAN";
    seen.add(v);
  }
  return null;
}

export function cleanAccounts(list: BankAccount[]): BankAccount[] {
  const def = Math.max(0, list.findIndex((a) => a.is_default));
  return list.map((a, i) => ({
    ...(a.id ? { id: a.id } : {}),
    iban: normIban(a.iban),
    bank_name: a.bank_name?.trim() || bankOf(a.iban),
    label: a.label?.trim() || null,
    account_holder: a.account_holder?.trim() || null,
    is_default: i === def,
    building_ids: a.building_ids,
  }));
}

export function BankAccountsEditor({
  value,
  onChange,
  holder,
  locale,
}: {
  value: BankAccount[];
  onChange: (v: BankAccount[]) => void;
  holder?: { kind: "owners" | "agents"; id: number } | null;
  locale: string;
}) {
  const ar = locale.startsWith("ar");
  const t = (a: string, e: string) => (ar ? a : e);
  const [buildings, setBuildings] = useState<BankBuilding[] | null>(null);

  useEffect(() => {
    if (!holder) return;
    let live = true;
    bankBuildings(holder.kind, holder.id).then((r) => live && setBuildings(r.ok ? r.data : []));
    return () => {
      live = false;
    };
  }, [holder?.kind, holder?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const patch = (i: number, p: Partial<BankAccount>) => onChange(value.map((a, j) => (j === i ? { ...a, ...p } : a)));
  const add = () => onChange([...value, { iban: "", bank_name: null, label: null, is_default: value.length === 0, building_ids: [] }]);
  const remove = (i: number) => {
    const next = value.filter((_, j) => j !== i);
    if (next.length && !next.some((a) => a.is_default)) next[0] = { ...next[0], is_default: true };
    onChange(next);
  };
  const makeDefault = (i: number) => onChange(value.map((a, j) => ({ ...a, is_default: j === i })));
  // A building belongs to one account: picking it here moves it from any other account.
  const toggle = (i: number, bid: number) =>
    onChange(
      value.map((a, j) => {
        const has = a.building_ids.includes(bid);
        if (j === i) return { ...a, building_ids: has ? a.building_ids.filter((x) => x !== bid) : [...a.building_ids, bid] };
        return has ? { ...a, building_ids: a.building_ids.filter((x) => x !== bid) } : a;
      }),
    );
  const bname = (b: BankBuilding) => (ar ? b.name_ar : b.name_en) || b.name;

  return (
    <div className="bnk">
      <div className="bnk-head">
        <div>
          <div className="bnk-title">{t("الحسابات البنكية (الآيبان)", "Bank accounts (IBAN)")}</div>
          <div className="bnk-sub">
            {t(
              "اربط كل آيبان بالعقارات التي تُحوَّل إيجاراتها إليه. العقار غير المربوط يُحوَّل إلى الحساب الافتراضي.",
              "Link each IBAN to the properties whose rent goes to it. Unlinked properties use the default account.",
            )}
          </div>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={add}>
          <span className="ms ms-sm" aria-hidden>add</span>
          {t("إضافة آيبان", "Add IBAN")}
        </button>
      </div>

      {value.length === 0 && (
        <button type="button" className="bnk-empty" onClick={add}>
          {t("لا توجد حسابات بنكية بعد — أضف أول آيبان", "No bank accounts yet — add the first IBAN")}
        </button>
      )}

      {value.map((a, i) => {
        const v = normIban(a.iban);
        const bad = v.length >= 6 && !ibanValid(v);
        const ok = v.length >= 15 && ibanValid(v);
        const detected = bankOf(v);
        return (
          <div key={a.id ?? `n${i}`} className={`bnk-card${a.is_default ? " is-default" : ""}`}>
            <div className="bnk-row bnk-top">
              <span className="bnk-num">{t(`الحساب ${i + 1}`, `Account ${i + 1}`)}</span>
              <div className="bnk-actions">
                <label className="bnk-default">
                  <input type="radio" name="bnk-default" checked={a.is_default} onChange={() => makeDefault(i)} />
                  {t("الحساب الافتراضي", "Default account")}
                </label>
                <button type="button" className="btn btn-ghost btn-sm bnk-del" onClick={() => remove(i)} aria-label={t("حذف الحساب", "Remove account")}>
                  <span className="ms ms-sm" aria-hidden>delete</span>
                </button>
              </div>
            </div>
            <div className="bnk-row">
              <div className="field" style={{ flex: "1 1 100%", margin: 0 }}>
                <label>
                  IBAN {ok && <span className="bnk-ok" aria-label={t("صحيح", "Valid")}>✓</span>}
                </label>
                <input
                  className={`input input-mono${bad ? " input-error" : ""}`}
                  value={spaced(a.iban)}
                  onChange={(e) => {
                    const iban = normIban(e.target.value).slice(0, 34);
                    const prevAuto = bankOf(a.iban);
                    const bank_name = !a.bank_name || a.bank_name === prevAuto ? bankOf(iban) ?? a.bank_name : a.bank_name;
                    patch(i, { iban, bank_name });
                  }}
                  placeholder="SA00 0000 0000 0000 0000 0000"
                  dir="ltr"
                  inputMode="text"
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={bad}
                />
                {bad && <small className="bnk-err">{t("رقم آيبان غير صحيح", "Invalid IBAN")}</small>}
              </div>
            </div>
            <div className="bnk-row">
              <div className="field" style={{ flex: 1, margin: 0 }}>
                <label>{t("البنك", "Bank")}</label>
                <input className="input" value={a.bank_name ?? ""} placeholder={detected ?? ""} maxLength={100}
                  onChange={(e) => patch(i, { bank_name: e.target.value })} />
              </div>
              <div className="field" style={{ flex: 1, margin: 0 }}>
                <label>{t("وصف الحساب (اختياري)", "Label (optional)")}</label>
                <input className="input" value={a.label ?? ""} maxLength={100}
                  placeholder={t("مثال: حساب عمارة الياسمين", "e.g. Al-Yasmin building account")}
                  onChange={(e) => patch(i, { label: e.target.value })} />
              </div>
            </div>
            <div className="bnk-bld">
              <div className="bnk-bld-label">{t("العقارات المربوطة بهذا الحساب", "Properties paid into this account")}</div>
              {!holder ? (
                <div className="bnk-hint">{t("احفظ أولاً، ثم اربط العقارات بالحساب.", "Save first, then link properties to this account.")}</div>
              ) : buildings === null ? (
                <div className="bnk-hint">…</div>
              ) : buildings.length === 0 ? (
                <div className="bnk-hint">{t("لا توجد عقارات مرتبطة بعد.", "No properties linked yet.")}</div>
              ) : (
                <div className="bnk-chips">
                  {buildings.map((b) => {
                    const on = a.building_ids.includes(b.id);
                    const elsewhere = !on && value.some((x, j) => j !== i && x.building_ids.includes(b.id));
                    return (
                      <button key={b.id} type="button" aria-pressed={on}
                        className={`bnk-chip${on ? " on" : ""}${elsewhere ? " elsewhere" : ""}`}
                        title={elsewhere ? t("مربوط بحساب آخر — اضغط للنقل", "Linked to another account — click to move") : undefined}
                        onClick={() => toggle(i, b.id)}>
                        {on && <span className="ms ms-sm" aria-hidden>check</span>}
                        {bname(b)}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Read-only card for profile pages. */
export function BankAccountsCard({ accounts, locale, fallback, onEdit }: { accounts?: BankAccount[]; locale: string; fallback?: { iban?: string | null; bank_name?: string | null }; onEdit?: () => void }) {
  const ar = locale.startsWith("ar");
  const t = (a: string, e: string) => (ar ? a : e);
  const list = accounts?.length ? accounts : fallback?.iban ? [{ iban: fallback.iban, bank_name: fallback.bank_name ?? null, is_default: true, building_ids: [] } as BankAccount] : [];
  return (
    <section className="card tp2-card">
      <div className="bnk-card-head">
        <h3 className="bd-h3">{list.length > 1 ? t("الحسابات البنكية", "Bank accounts") : t("الحساب البنكي", "Bank account")}</h3>
        {onEdit && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={onEdit}>
            <span className="ms ms-sm" aria-hidden>add_card</span>{t("إضافة / ربط آيبان", "Add / link IBAN")}
          </button>
        )}
      </div>
      {list.length === 0 ? (
        <p className="text-sec">—</p>
      ) : (
        <ul className="bnk-view">
          {list.map((a, i) => (
            <li key={a.id ?? i}>
              <div className="bnk-view-top">
                <strong>{a.label || a.bank_name || t("حساب", "Account")}</strong>
                {a.is_default && list.length > 1 && <span className="badge badge-neutral">{t("افتراضي", "Default")}</span>}
              </div>
              {a.label && a.bank_name && <div className="text-sec">{a.bank_name}</div>}
              <div dir="ltr" className="mono bnk-view-iban">{spaced(a.iban)}</div>
              {(a.building_names?.length ?? 0) > 0 ? (
                <div className="bnk-chips">
                  {a.building_names!.map((b) => (
                    <span key={b.id} className="bnk-chip on static">{(ar ? b.name_ar : b.name_en) || b.name}</span>
                  ))}
                </div>
              ) : list.length > 1 ? (
                <small className="text-sec">{a.is_default ? t("يستقبل إيجارات العقارات غير المربوطة", "Receives rent of unlinked properties") : t("غير مربوط بعقار", "Not linked to a property")}</small>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
