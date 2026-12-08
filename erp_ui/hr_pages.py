"""HR & Payroll module pages — IFS Chemicals ERP."""

from datetime import date, datetime
import pandas as pd
import streamlit as st
from erp_ui import form_flow as ff
from application import data_gateway as db
from erp_ui.helpers import std_page_header, money_input, sticky_page_tabs, render_dataframe_html_table


def uid():
    u = st.session_state.get("user")
    return u["id"] if u else None


def _is_admin() -> bool:
    u = st.session_state.get("user") or {}
    return str(u.get("role") or "").strip().lower() == "admin"


def fmt(v):
    return f"Rs. {float(v or 0):,.2f}"


def _payroll_edit_row(l: dict) -> dict:
    """One editable payroll line — operator columns (no Tax / EOBI / SS)."""
    basic = float(l.get("basic_salary") or 0)
    allw = float(l.get("allowances") or 0)
    ot = float(l.get("overtime") or 0)
    bonus = float(l.get("bonus") or 0)
    adv = float(l.get("advance_recovery") or 0)
    loan = float(l.get("loan_recovery") or 0)
    other = float(l.get("other_deductions") or 0)
    absent_ded = float(l.get("absent_deduction") or 0)
    # Keep statutory amounts for save/preserve; not shown in the grid
    tax = float(l.get("tax_deduction") or 0)
    eobi = float(l.get("eobi") or 0)
    ss = float(l.get("social_security") or 0)
    gross = float(l.get("gross_salary") or (basic + allw + ot + bonus))
    ded = float(l.get("total_deductions") or (tax + eobi + ss + adv + loan + other + absent_ded))
    net = float(l.get("net_salary") or (gross - ded))
    paid = (l.get("paid_status") or "") == "paid"
    return {
        "line_id": int(l["id"]),
        "Employee": l.get("employee_name") or "—",
        "Code": l.get("emp_code") or "—",
        "Department": (l.get("department_name") or "").strip() or "Unassigned",
        "Present": float(l.get("days_present") or 0),
        "Absent": float(l.get("days_absent") or 0),
        "OT Hrs": float(l.get("overtime_hrs") or 0),
        "Basic": basic,
        "Allowances": allw,
        "Overtime": ot,
        "Bonus": bonus,
        "Gross": gross,
        "Advance": adv,
        "Loan": loan,
        "Other Ded.": other,
        "Absent Ded.": absent_ded,
        "Total Ded.": ded,
        "Net": net,
        "Paid": "PAID" if paid else "",
        "_paid": paid,
        "_voucher": l.get("payment_document_no") or "",
        "_tax": tax,
        "_eobi": eobi,
        "_ss": ss,
    }


def _payroll_edit_column_config():
    """Compact columns so the department grid fits without horizontal scroll."""
    num = dict(width="small", format="%.2f")
    day = dict(width="small", format="%.1f", min_value=0.0, step=0.5)
    return {
        "line_id": None,
        "Department": None,
        "Code": None,
        "Gross": None,
        "Total Ded.": None,
        "_tax": None,
        "_eobi": None,
        "_ss": None,
        "_paid": None,
        "_voucher": None,
        "Employee": st.column_config.TextColumn("Employee", disabled=True, width="small"),
        "Present": st.column_config.NumberColumn("Pres", **day),
        "Absent": st.column_config.NumberColumn(
            "Abs",
            help="Unpaid days (LWP). Leave is paid — mark attendance as Leave, not Absent.",
            **day,
        ),
        "OT Hrs": st.column_config.NumberColumn("OT h", **day),
        "Basic": st.column_config.NumberColumn("Basic", min_value=0.0, step=100.0, **num),
        "Allowances": st.column_config.NumberColumn("Allw", min_value=0.0, step=100.0, **num),
        "Overtime": st.column_config.NumberColumn("OT $", min_value=0.0, step=100.0, **num),
        "Bonus": st.column_config.NumberColumn("Bonus", min_value=0.0, step=100.0, **num),
        "Advance": st.column_config.NumberColumn(
            "Adv",
            min_value=0.0,
            step=100.0,
            help="This month's advance recovery — not full outstanding.",
            **num,
        ),
        "Loan": st.column_config.NumberColumn(
            "Loan",
            min_value=0.0,
            step=100.0,
            help="This month's loan installment — not full outstanding.",
            **num,
        ),
        "Other Ded.": st.column_config.NumberColumn("Oth", min_value=0.0, step=50.0, **num),
        "Absent Ded.": st.column_config.NumberColumn(
            "LWP",
            disabled=True,
            help="Auto: Basic ÷ month days × Absent.",
            **num,
        ),
        "Net": st.column_config.NumberColumn("Net", disabled=True, **num),
        "Paid": st.column_config.TextColumn("Paid", disabled=True, width="small"),
    }


_PAYROLL_EDIT_VISIBLE_COLS = (
    "Employee",
    "Present",
    "Absent",
    "OT Hrs",
    "Basic",
    "Allowances",
    "Overtime",
    "Bonus",
    "Advance",
    "Loan",
    "Other Ded.",
    "Absent Ded.",
    "Net",
    "Paid",
)


_PAYROLL_EDIT_CMP_COLS = (
    "Present", "Absent", "OT Hrs", "Basic", "Allowances", "Overtime", "Bonus",
    "Advance", "Loan", "Other Ded.",
)


def _payroll_edit_row_payload(r) -> dict:
    """Build update_payroll_lines_bulk payload from an Edit Lines grid row."""
    return {
        "line_id": int(r["line_id"]),
        "basic_salary": float(r.get("Basic") or 0),
        "allowances": float(r.get("Allowances") or 0),
        "overtime": float(r.get("Overtime") or 0),
        "bonus": float(r.get("Bonus") or 0),
        "tax_deduction": float(r.get("_tax") or 0),
        "eobi": float(r.get("_eobi") or 0),
        "social_security": float(r.get("_ss") or 0),
        "advance_recovery": float(r.get("Advance") or 0),
        "loan_recovery": float(r.get("Loan") or 0),
        "other_deductions": float(r.get("Other Ded.") or 0),
        "days_present": float(r.get("Present") or 0),
        "days_absent": float(r.get("Absent") or 0),
        "overtime_hrs": float(r.get("OT Hrs") or 0),
    }


def _payroll_recalc_edit_df(df: pd.DataFrame, year: int | None = None, month: int | None = None) -> pd.DataFrame:
    """Live Gross / Total Ded. / Net (and OT amount from hours when OT Hrs > 0).

    Absent Ded. = Basic ÷ calendar days × Absent (leave is paid, not deducted).
    """
    if df is None or df.empty:
        return df
    out = df.copy()
    for i in out.index:
        basic = float(out.at[i, "Basic"] or 0)
        ot_hrs = float(out.at[i, "OT Hrs"] or 0)
        if year and month and ot_hrs > 0 and hasattr(db, "calc_overtime_amount"):
            try:
                out.at[i, "Overtime"] = float(
                    db.calc_overtime_amount(basic, int(year), int(month), ot_hrs) or 0
                )
            except Exception:
                pass
        allw = float(out.at[i, "Allowances"] or 0)
        ot = float(out.at[i, "Overtime"] or 0)
        bonus = float(out.at[i, "Bonus"] or 0)
        gross = round(basic + allw + ot + bonus, 2)
        adv = float(out.at[i, "Advance"] or 0)
        loan = float(out.at[i, "Loan"] or 0)
        other = float(out.at[i, "Other Ded."] or 0)
        days_absent = float(out.at[i, "Absent"] or 0)
        absent_ded = 0.0
        if year and month and hasattr(db, "calc_absent_deduction"):
            try:
                absent_ded = float(
                    db.calc_absent_deduction(basic, int(year), int(month), days_absent) or 0
                )
            except Exception:
                absent_ded = float(out.at[i, "Absent Ded."] or 0) if "Absent Ded." in out.columns else 0.0
        elif "Absent Ded." in out.columns:
            absent_ded = float(out.at[i, "Absent Ded."] or 0)
        tax = float(out.at[i, "_tax"] or 0) if "_tax" in out.columns else 0.0
        eobi = float(out.at[i, "_eobi"] or 0) if "_eobi" in out.columns else 0.0
        ss = float(out.at[i, "_ss"] or 0) if "_ss" in out.columns else 0.0
        ded = round(tax + eobi + ss + adv + loan + other + absent_ded, 2)
        out.at[i, "Gross"] = gross
        if "Absent Ded." in out.columns:
            out.at[i, "Absent Ded."] = absent_ded
        out.at[i, "Total Ded."] = ded
        out.at[i, "Net"] = round(gross - ded, 2)
    return out


def _payroll_overlay_paid_from_db(df: pd.DataFrame, lines_by_id: dict) -> pd.DataFrame:
    """Force Paid / _paid / _voucher from DB so Streamlit editor cache cannot hide PAID."""
    if df is None or df.empty or "line_id" not in df.columns:
        return df
    out = df.copy()
    for i in out.index:
        lid = int(out.at[i, "line_id"])
        meta = lines_by_id.get(lid) or {}
        paid = (meta.get("paid_status") or "") == "paid"
        out.at[i, "Paid"] = "PAID" if paid else ""
        if "_paid" in out.columns:
            out.at[i, "_paid"] = paid
        if "_voucher" in out.columns:
            out.at[i, "_voucher"] = meta.get("payment_document_no") or ""
    return out


def _payroll_clear_edit_live_state(pid: int) -> None:
    """Drop Edit Lines live grids / editors so Paid status reloads from DB for every employee."""
    ff.clear_session_prefix(f"pr_edit_live_{pid}", f"pr_tab_editor_{pid}")
    ff.clear_keys(f"pr_edit_src_sig_{pid}")


def _sep_stay_on_line(pid: int, line_id: int) -> dict:
    """Session keys so Save remounts the same payroll + employee (not the first row)."""
    pid = int(pid)
    lid = int(line_id)
    return {
        f"pr_sep_keep_line_v3_{pid}": lid,
        f"pr_sep_line_pending_v3_{pid}": lid,
        "pr_sep_stay_pid": pid,
        "hr_pay_tab": "Single employee pay",
    }



def _render_single_employee_edit_pay(
    *,
    pid: int,
    pr: dict,
    py: int,
    pm: int,
    mdays: int,
    can_post_row: bool,
    pmode_edit: str,
    pay_date_edit,
    bank_id_edit,
    print_edit_key: str,
) -> None:
    """Professional single-employee salary edit + pay desk (balances + form)."""
    from html import escape

    lines = list(pr.get("lines") or [])
    if not lines:
        st.info("No employees on this payroll.")
        return

    st.markdown(
        """
<style>
.sep-pay-wrap {
  border: 1px solid #e2e8f0; border-radius: 12px; background: #fff;
  padding: 14px 16px 16px; margin: 4px 0 8px 0;
}
.sep-pay-head {
  display: flex; justify-content: space-between; align-items: flex-start;
  gap: 12px; margin-bottom: 10px; flex-wrap: wrap;
}
.sep-pay-title { font-size: 1.05rem; font-weight: 700; color: #0f172a; margin: 0; }
.sep-pay-sub { font-size: 0.8rem; color: #64748b; margin: 2px 0 0 0; }
.sep-badge {
  display: inline-block; padding: 4px 10px; border-radius: 999px;
  font-size: 0.72rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase;
}
.sep-badge-paid { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }
.sep-badge-unpaid { background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
.sep-kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 0 0 12px 0; }
@media (max-width: 900px) { .sep-kpi-row { grid-template-columns: repeat(2, 1fr); } }
.sep-kpi {
  border: 1px solid #e2e8f0; border-radius: 10px; background: #f8fafc;
  padding: 10px 12px; min-height: 64px;
}
.sep-kpi-lbl {
  font-size: 0.68rem; font-weight: 700; text-transform: uppercase;
  letter-spacing: .04em; color: #64748b; margin: 0 0 4px 0;
}
.sep-kpi-val { font-size: 1.05rem; font-weight: 700; color: #0f172a; margin: 0; }
.sep-kpi-hint { font-size: 0.7rem; color: #94a3b8; margin: 2px 0 0 0; }
.sep-section-lbl {
  font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
  letter-spacing: .05em; color: #64748b; margin: 10px 0 6px 0;
}
.sep-preview {
  margin: 10px 0 8px 0; padding: 10px 12px; border-radius: 8px;
  background: #f1f5f9; border: 1px solid #e2e8f0;
  font-size: 0.9rem; color: #0f172a;
}
</style>
        """,
        unsafe_allow_html=True,
    )

    # --- Employee list (picker) ---
    unpaid_n = sum(1 for l in lines if (l.get("paid_status") or "") != "paid")
    paid_n = len(lines) - unpaid_n
    sorted_lines = sorted(
        lines,
        key=lambda x: (
            (x.get("department_name") or "").upper(),
            (x.get("employee_name") or "").upper(),
        ),
    )
    line_by_id = {int(l["id"]): l for l in sorted_lines}
    id_order = list(line_by_id.keys())

    def _emp_label(lid: int) -> str:
        l = line_by_id.get(int(lid)) or {}
        paid = (l.get("paid_status") or "") == "paid"
        status = "PAID" if paid else "UNPAID"
        return (
            f"{l.get('employee_name', '—')} ({l.get('emp_code', '')}) — "
            f"{(l.get('department_name') or 'Unassigned')} — {status} — "
            f"Net {fmt(l.get('net_salary'))}"
        )

    st.markdown(
        f"<div class='sep-pay-wrap'>"
        f"<div class='sep-pay-head'>"
        f"<div><p class='sep-pay-title'>Single employee pay desk</p>"
        f"<p class='sep-pay-sub'>Select from the list · edit amounts · save or post one voucher. "
        f"Unpaid <b>{unpaid_n}</b> · Paid <b>{paid_n}</b></p></div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    pick_key = f"pr_sep_line_id_v3_{pid}"
    keep_key = f"pr_sep_keep_line_v3_{pid}"
    pending_key = f"pr_sep_line_pending_v3_{pid}"
    search_key = f"pr_sep_emp_q_{pid}"

    def _coerce_line_id(raw):
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    q = st.text_input(
        "Find employee",
        key=search_key,
        placeholder="Type name, code, or department…",
        help="Filters the list below. Selection stays on the same person after save.",
    )
    needle = (q or "").strip().lower()

    def _match(lid: int) -> bool:
        if not needle:
            return True
        l = line_by_id.get(int(lid)) or {}
        blob = " ".join(
            [
                str(l.get("employee_name") or ""),
                str(l.get("emp_code") or ""),
                str(l.get("department_name") or ""),
            ]
        ).lower()
        return needle in blob

    filtered = [lid for lid in id_order if _match(lid)]
    pending_val = _coerce_line_id(st.session_state.pop(pending_key, None))
    widget_val = _coerce_line_id(st.session_state.get(pick_key))
    kept_val = _coerce_line_id(st.session_state.get(keep_key))
    if pending_val in line_by_id:
        current = pending_val
    elif widget_val in line_by_id:
        current = widget_val
    elif kept_val in line_by_id:
        current = kept_val
    else:
        current = None

    # Keep current employee visible even if the search filter would hide them
    if current is not None and current not in filtered:
        filtered = [current] + filtered
    if not filtered:
        filtered = list(id_order)

    if current in filtered:
        if _coerce_line_id(st.session_state.get(pick_key)) != current:
            st.session_state[pick_key] = current
    elif _coerce_line_id(st.session_state.get(pick_key)) not in filtered:
        st.session_state[pick_key] = filtered[0]

    sel_id = st.selectbox(
        "Employee list",
        filtered,
        format_func=_emp_label,
        key=pick_key,
        help="Edit and pay one person. Department grids stay on Edit Lines.",
    )
    sel_id = _coerce_line_id(sel_id)
    if sel_id not in line_by_id:
        sel_id = filtered[0]
    st.session_state[keep_key] = int(sel_id)
    line = line_by_id[int(sel_id)]
    line_paid = (line.get("paid_status") or "") == "paid"
    eid = int(line.get("employee_id") or 0)
    rate = (
        db.overtime_hourly_rate(float(line.get("basic_salary") or 0), py, pm)
        if py and pm else 0
    )

    ctx = {}
    if eid:
        try:
            ctx = db.get_employee_advance_context(eid) or {}
        except Exception:
            ctx = {}
    adv_out = float(ctx.get("advance_outstanding") or 0)
    loan_out = float(ctx.get("loan_outstanding") or 0)
    led_bal = float(ctx.get("ledger_balance") or 0)
    net_now = float(line.get("net_salary") or 0)

    badge = (
        "<span class='sep-badge sep-badge-paid'>Already paid</span>"
        if line_paid
        else "<span class='sep-badge sep-badge-unpaid'>Ready to pay</span>"
    )
    join_show = str(line.get("joining_date") or "").strip()[:10] or "—"
    st.markdown(
        f"<div style='display:flex;justify-content:space-between;align-items:center;"
        f"gap:8px;margin:4px 0 10px 0;flex-wrap:wrap'>"
        f"<div style='font-size:1.02rem;font-weight:700;color:#0f172a'>"
        f"{escape(str(line.get('employee_name') or '—'))} "
        f"<span style='color:#64748b;font-weight:600;font-size:0.9rem'>"
        f"`{escape(str(line.get('emp_code') or ''))}` · "
        f"{escape(str(line.get('department_name') or 'Unassigned'))}"
        f" · Joined {escape(join_show)}</span></div>"
        f"{badge}</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"<div class='sep-kpi-row'>"
        f"<div class='sep-kpi'><p class='sep-kpi-lbl'>Total advance</p>"
        f"<p class='sep-kpi-val'>{escape(fmt(adv_out))}</p>"
        f"<p class='sep-kpi-hint'>Outstanding (all advances)</p></div>"
        f"<div class='sep-kpi'><p class='sep-kpi-lbl'>Total loan</p>"
        f"<p class='sep-kpi-val'>{escape(fmt(loan_out))}</p>"
        f"<p class='sep-kpi-hint'>Outstanding (all loans)</p></div>"
        f"<div class='sep-kpi'><p class='sep-kpi-lbl'>Ledger balance</p>"
        f"<p class='sep-kpi-val'>{escape(fmt(led_bal))}</p>"
        f"<p class='sep-kpi-hint'>+ employee owes · − company owes</p></div>"
        f"<div class='sep-kpi'><p class='sep-kpi-lbl'>Net this month</p>"
        f"<p class='sep-kpi-val'>{escape(fmt(net_now))}</p>"
        f"<p class='sep-kpi-hint'>After this payroll recoveries</p></div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        f"OT rate **{fmt(rate)}**/hr (Basic ÷ {mdays} ÷ 6). "
        f"This month’s Advance recovery {fmt(line.get('advance_recovery'))} · "
        f"Loan recovery {fmt(line.get('loan_recovery'))}."
    )

    # Mid-month resign / final settlement — only when they actually left.
    # Month-end leaving_date on a still-active joiner is leftover picker default, not an exit.
    leave_raw = str(line.get("leaving_date") or "").strip()[:10]
    leave_default = None
    if leave_raw:
        try:
            leave_default = date.fromisoformat(leave_raw)
        except ValueError:
            leave_default = None
    period_end = date(py, pm, mdays) if py and pm else date.today()
    period_start = date(py, pm, 1) if py and pm else date.today()
    emp_status = str(line.get("employment_status") or "").strip().lower()
    status_left = emp_status in ("left", "resigned", "terminated")
    if leave_default == period_end and not status_left:
        leave_default = None
        leave_raw = ""
    is_partial = bool(leave_default and leave_default < period_end)

    settle = {}
    if eid and hasattr(db, "employee_final_settlement_status"):
        try:
            settle = db.employee_final_settlement_status(eid) or {}
        except Exception:
            settle = {}
    settle_clear = bool(settle.get("clear"))

    def _clamp_in_month(d: date) -> date:
        if d < period_start:
            return period_start
        if d > period_end:
            return period_end
        return d

    lw1, lw2, lw3, lw4 = st.columns([1.3, 1.1, 1.0, 1.2])
    lw1.markdown(
        f"<div style='padding-top:4px'><p style='margin:0;font-size:0.8rem;color:#64748b'>Date of joining</p>"
        f"<p style='margin:0;font-weight:700;color:#0f172a'>{escape(join_show)}</p></div>",
        unsafe_allow_html=True,
    )
    try:
        join_d_chk = date.fromisoformat(join_show) if join_show and join_show != "—" else None
    except ValueError:
        join_d_chk = None
    if join_d_chk and py and pm and join_d_chk > period_end:
        st.warning(
            f"Joining date **{join_show}** is after this payroll month "
            f"({period_start}–{period_end}). Attendance refresh still pulls saved marks, "
            "but fix **Joining Date** on the employee master so pro-rata is correct."
        )
    elif join_d_chk and period_start < join_d_chk <= period_end:
        payable = (period_end - join_d_chk).days + 1
        st.info(
            f"Joined **{join_show}**. This month's salary is **{join_show} to {period_end}** "
            f"({payable} days from join, not the full {mdays}). "
            "Days before joining are not absent and are not paid. "
            f"Pay = Basic / {mdays} x Present."
        )
    set_leaving = lw2.checkbox(
        "Set last working day",
        value=bool(leave_default) or status_left,
        key=f"pr_sep_set_leave_v2_{pid}_{sel_id}",
        help="Only for resign / final pay. Do not set this for a new joiner.",
    )
    leaving_pick = None
    if set_leaving:
        leave_ui_default = _clamp_in_month(leave_default or min(date.today(), period_end))
        leaving_pick = lw2.date_input(
            "Last working day (resign / final pay)",
            value=leave_ui_default,
            min_value=period_start,
            max_value=period_end,
            key=f"pr_sep_leaving_v2_{pid}_{sel_id}",
            help="Set when the employee leaves mid-month. Salary becomes Basic / days x Present (paid leave included).",
        )
    mark_left = lw3.checkbox(
        "Mark employment as left",
        value=status_left,
        key=f"pr_sep_mark_left_v2_{pid}_{sel_id}",
        help="Blocked until employee ledger balance is NIL (final settlement clear).",
        disabled=not settle_clear,
    )
    if set_leaving and settle:
        if settle_clear:
            st.success(settle.get("message") or "Final settlement clear — ledger NIL.")
        else:
            st.warning(settle.get("message") or "Final settlement not done until ledger balance is NIL.")
    if mark_left and not settle_clear:
        st.caption("Clear ledger to NIL before marking left (recover advance/loan and pay final salary).")
    if lw4.button("Apply final settlement", key=f"pr_sep_apply_leave_{pid}_{sel_id}", use_container_width=True):
        try:
            if not set_leaving:
                raise ValueError("Tick **Set last working day** only when the employee is actually leaving.")
            if not leaving_pick:
                raise ValueError("Pick the last working day.")
            # Close employment only when ledger is NIL; leaving date may still be set for pro-rata
            do_mark_left = bool(mark_left) and settle_clear
            if do_mark_left and hasattr(db, "assert_final_settlement_clear"):
                db.assert_final_settlement_clear(eid)
            payload = {
                "leaving_date": str(leaving_pick),
            }
            if do_mark_left:
                payload["employment_status"] = "left"
                payload["is_active"] = 0
            # Preserve required identity fields for update_employee_hr
            emp = db.get_employee_hr(eid) or {}
            db.update_employee_hr(eid, {
                "code": emp.get("code") or line.get("emp_code"),
                "full_name": emp.get("full_name") or line.get("employee_name"),
                "father_name": emp.get("father_name"),
                "cnic": emp.get("cnic"),
                "date_of_birth": emp.get("date_of_birth"),
                "gender": emp.get("gender"),
                "marital_status": emp.get("marital_status"),
                "phone": emp.get("phone"),
                "mobile": emp.get("mobile"),
                "email": emp.get("email"),
                "address": emp.get("address"),
                "department_id": emp.get("department_id"),
                "designation_id": emp.get("designation_id"),
                "manager_id": emp.get("manager_id"),
                "joining_date": emp.get("joining_date"),
                "confirmation_date": emp.get("confirmation_date"),
                "leaving_date": str(leaving_pick),
                "employment_status": payload.get("employment_status", emp.get("employment_status") or "active"),
                "basic_salary": emp.get("basic_salary") or line.get("basic_salary") or 0,
                "bank_account": emp.get("bank_account"),
                "department_name": emp.get("department_name") or line.get("department_name"),
                "designation_name": emp.get("designation_name"),
                "is_active": payload.get("is_active", emp.get("is_active", 1)),
            }, uid())
            db.refresh_payroll_attendance_days(pid, user_id=uid())
            _payroll_clear_edit_live_state(pid)
            keep_sel = _sep_stay_on_line(pid, sel_id)
            if do_mark_left:
                ff.action_done(
                    f"Final settlement complete through **{leaving_pick}** — ledger NIL, marked left.",
                    retain=keep_sel,
                )
            else:
                msg = f"Last working day set to **{leaving_pick}** (pro-rata refreshed). "
                if not settle_clear:
                    msg += (
                        settle.get("message")
                        or "Final settlement not done until ledger balance is NIL."
                    )
                else:
                    msg += "Ledger is NIL — tick **Mark employment as left** to close."
                ff.action_done(msg, retain=keep_sel)
        except Exception as e:
            st.error(str(e))
    if set_leaving and (is_partial or leave_default or leaving_pick):
        st.info(
            f"Final pay through **{leave_raw or leaving_pick}**: "
            "Basic is pro-rated as Basic / month days x (Present + paid leave). "
            "Future weekly offs after the last working day are not counted."
        )

    if line_paid:
        st.warning(
            f"**Already paid** — voucher `{line.get('payment_document_no') or '—'}` "
            f"on {str(line.get('paid_date') or '')[:10] or '—'}. "
            "Amounts are locked."
        )
        sf1, sf2, _sf3 = st.columns([1.2, 1.2, 2])
        if sf1.button("Print voucher", key=f"pr_single_print_{pid}", use_container_width=True):
            st.session_state[print_edit_key] = int(line["id"])
            st.rerun()
        if _is_admin():
            if sf2.button("Admin unlock", key=f"pr_single_unlock_{pid}", use_container_width=True):
                try:
                    db.rollback_payroll_line_payment(
                        int(line["id"]), uid(), "Admin unlock from single-employee form",
                    )
                    _payroll_clear_edit_live_state(pid)
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        else:
            sf2.caption("🔒 Locked — admin unlock only")
        st.markdown("</div>", unsafe_allow_html=True)
        return

    with st.form(f"payroll_sep_edit_{pid}_{sel_id}"):
        st.markdown("<p class='sep-section-lbl'>Earnings</p>", unsafe_allow_html=True)
        e1, e2, e3, e4 = st.columns(4)
        # Keys include line id so switching employees / attendance refresh remount from DB
        _fk = f"{pid}_{sel_id}"
        with e1:
            basic = money_input(
                "Basic Salary",
                value=float(line.get("basic_salary") or 0),
                min_value=0.0,
                key=f"pr_sep_basic_{_fk}",
            )
        with e2:
            allowances = money_input(
                "Allowances",
                value=float(line.get("allowances") or 0),
                min_value=0.0,
                key=f"pr_sep_allw_{_fk}",
            )
        with e3:
            overtime = money_input(
                "Overtime",
                value=float(line.get("overtime") or 0),
                min_value=0.0,
                key=f"pr_sep_ot_{_fk}",
            )
        with e4:
            bonus = money_input(
                "Bonus",
                value=float(line.get("bonus") or 0),
                min_value=0.0,
                key=f"pr_sep_bonus_{_fk}",
            )

        st.markdown(
            "<p class='sep-section-lbl'>Deductions this month "
            "(recoveries reduce outstanding)</p>",
            unsafe_allow_html=True,
        )
        d1, d2, d3, d4 = st.columns(4)
        with d1:
            adv = money_input(
                "Advance recovery (this month)",
                value=float(line.get("advance_recovery") or 0),
                min_value=0.0,
                key=f"pr_sep_adv_{_fk}",
                help=f"Total advance outstanding: {fmt(adv_out)}",
            )
        with d2:
            loan = money_input(
                "Loan recovery (this month)",
                value=float(line.get("loan_recovery") or 0),
                min_value=0.0,
                key=f"pr_sep_loan_{_fk}",
                help=(
                    f"Total loan outstanding: {fmt(loan_out)}. "
                    "You can recover the full remaining balance anytime "
                    "(other draft months are adjusted automatically)."
                ),
            )
        with d3:
            other = money_input(
                "Other deductions",
                value=float(line.get("other_deductions") or 0),
                min_value=0.0,
                key=f"pr_sep_other_{_fk}",
            )
        with d4:
            leave_ded_saved = float(line.get("absent_deduction") or 0)
            try:
                leave_ded_calc = float(
                    db.calc_absent_deduction(
                        float(line.get("basic_salary") or 0), py, pm,
                        float(line.get("days_absent") or 0),
                    ) or 0
                )
            except Exception:
                leave_ded_calc = leave_ded_saved
            st.metric(
                "Absent / leave deduction",
                fmt(leave_ded_saved),
                help=(
                    f"LWP auto: Basic ÷ {mdays} × Days Absent "
                    f"(= {fmt(leave_ded_calc)} from current Basic/Absent). "
                    "Paid Leave is not deducted — mark attendance as Leave, not Absent."
                ),
            )

        st.markdown("<p class='sep-section-lbl'>Attendance & overtime</p>", unsafe_allow_html=True)
        a1, a2, a3, a4 = st.columns(4)
        days_present = a1.number_input(
            "Days Present",
            min_value=0.0,
            value=float(line.get("days_present") or 0),
            step=0.5,
            key=f"pr_sep_dp_{_fk}",
        )
        days_absent = a2.number_input(
            "Days Absent",
            min_value=0.0,
            value=float(line.get("days_absent") or 0),
            step=0.5,
            key=f"pr_sep_da_{_fk}",
            help="Unpaid days (LWP). Paid leave must be marked Leave in attendance, not Absent.",
        )
        ot_hrs = a3.number_input(
            "Overtime Hours",
            min_value=0.0,
            value=float(line.get("overtime_hrs") or 0),
            step=0.5,
            key=f"pr_sep_oth_{_fk}",
        )
        derive_hrs = a4.checkbox(
            "Derive hrs from OT amt",
            value=False,
            help="Keep Overtime amount and reverse-calculate hours",
            key=f"pr_sep_derive_{_fk}",
        )

        preview_gross = round(
            float(basic or 0) + float(allowances or 0)
            + float(overtime or 0) + float(bonus or 0),
            2,
        )
        leave_raw_now = str(line.get("leaving_date") or "").strip()[:10]
        partial_now = False
        if leave_raw_now and py and pm:
            try:
                leave_d_now = date.fromisoformat(leave_raw_now)
                month_end_now = date(py, pm, mdays)
                if leave_d_now < month_end_now or status_left:
                    partial_now = True
            except ValueError:
                partial_now = False
        if join_d_chk and py and pm and date(py, pm, 1) < join_d_chk <= date(py, pm, mdays):
            partial_now = True
        try:
            if partial_now and hasattr(db, "calc_earned_basic"):
                earned = float(
                    db.calc_earned_basic(float(basic or 0), py, pm, float(days_present or 0)) or 0
                )
                preview_gross = round(
                    earned + float(allowances or 0) + float(overtime or 0) + float(bonus or 0),
                    2,
                )
                leave_ded_prev = 0.0
            else:
                leave_ded_prev = float(
                    db.calc_absent_deduction(
                        float(basic or 0), py, pm, float(days_absent or 0),
                    ) or 0
                )
        except Exception:
            leave_ded_prev = float(line.get("absent_deduction") or 0)
        preview_ded = round(
            float(line.get("tax_deduction") or 0)
            + float(line.get("eobi") or 0)
            + float(line.get("social_security") or 0)
            + float(adv or 0) + float(loan or 0) + float(other or 0)
            + float(leave_ded_prev or 0),
            2,
        )
        preview_net = round(preview_gross - preview_ded, 2)
        st.markdown(
            f"<div class='sep-preview'><b>Preview</b> · "
            f"Gross {escape(fmt(preview_gross))} · "
            f"Absent/LWP {escape(fmt(leave_ded_prev))} · "
            f"Deductions {escape(fmt(preview_ded))} · "
            f"Net <b>{escape(fmt(preview_net))}</b></div>",
            unsafe_allow_html=True,
        )

        b_save, b_pay = st.columns(2)
        do_save = b_save.form_submit_button("Save this employee", use_container_width=True)
        can_pay_here = can_post_row and (pmode_edit == "cash" or bank_id_edit)
        post_lbl = (
            "Save & post cash voucher"
            if pmode_edit == "cash"
            else "Save & post bank voucher"
        )
        do_pay = False
        if can_pay_here:
            do_pay = b_pay.form_submit_button(
                post_lbl, type="primary", use_container_width=True,
            )
        else:
            b_pay.caption("Set payment date / mode above to post.")

        if do_save or do_pay:
            payload = {
                "basic_salary": basic,
                "allowances": allowances,
                "overtime": overtime,
                "bonus": bonus,
                "tax_deduction": float(line.get("tax_deduction") or 0),
                "eobi": float(line.get("eobi") or 0),
                "social_security": float(line.get("social_security") or 0),
                "advance_recovery": adv,
                "loan_recovery": loan,
                "other_deductions": other,
                "days_present": days_present,
                "days_absent": days_absent,
                "overtime_hrs": ot_hrs,
            }
            try:
                fresh = next(
                    (
                        x for x in (db.get_payroll_run(pid) or {}).get("lines") or []
                        if int(x["id"]) == int(line["id"])
                    ),
                    None,
                )
                if fresh and (fresh.get("paid_status") or "") == "paid":
                    raise ValueError(
                        f"Already paid ({fresh.get('payment_document_no') or '—'})."
                    )
                db.update_payroll_line(
                    line["id"],
                    payload,
                    uid(),
                    sync_ot=("from_amount" if derive_hrs else None),
                )
                # Remount form fields from DB. Keep employee picker via pending retain.
                # Prefixes clear all line-specific keys (pr_sep_dp_{pid}_{sel_id}, …).
                form_prefixes = (
                    f"pr_sep_basic_{pid}",
                    f"pr_sep_allw_{pid}",
                    f"pr_sep_ot_{pid}",
                    f"pr_sep_bonus_{pid}",
                    f"pr_sep_adv_{pid}",
                    f"pr_sep_loan_{pid}",
                    f"pr_sep_other_{pid}",
                    f"pr_sep_dp_{pid}",
                    f"pr_sep_da_{pid}",
                    f"pr_sep_oth_{pid}",
                    f"pr_sep_derive_{pid}",
                )
                keep_sel = _sep_stay_on_line(pid, line["id"])
                if do_pay:
                    after = next(
                        (
                            x for x in (db.get_payroll_run(pid) or {}).get("lines") or []
                            if int(x["id"]) == int(line["id"])
                        ),
                        None,
                    )
                    kind = db.payroll_line_post_kind(after or {})
                    if kind == "reject_negative":
                        raise ValueError(
                            "Saved, but net is negative — "
                            "deductions are higher than salary. Lower Advance/Loan, then post again."
                        )
                    if kind == "reject_empty":
                        raise ValueError(
                            "Saved, but there is no salary to post."
                        )
                    if kind == "pay" and pmode_edit == "bank" and not bank_id_edit:
                        raise ValueError("Select bank account.")
                    res = db.post_and_pay_payroll_line(
                        int(line["id"]),
                        uid(),
                        pmode_edit,
                        str(pay_date_edit),
                        bank_id_edit,
                    )
                    st.session_state[print_edit_key] = int(line["id"])
                    _payroll_clear_edit_live_state(pid)
                    if res.get("recoveries_sealed"):
                        done = (
                            f"**{res['document_no']}** — "
                            f"{res['employee']} saved and posted. "
                            "Payable is 0, so no cash or bank voucher."
                        )
                    else:
                        done = (
                            f"**{res['document_no']}** — "
                            f"{res['employee']} saved & paid. "
                            "Still on this pay desk — voucher ready below."
                        )
                    ff.action_done(done, prefixes=form_prefixes, retain=keep_sel)
                else:
                    _payroll_clear_edit_live_state(pid)
                    ff.action_done(
                        "Payroll line updated — still on this employee. "
                        "Adjust more or use **Save & post voucher** when ready.",
                        prefixes=form_prefixes,
                        retain=keep_sel,
                    )
            except Exception as e:
                err = str(e)
                if "already paid" in err.lower():
                    st.warning(err)
                else:
                    st.error(err)

    st.markdown("</div>", unsafe_allow_html=True)

def _payroll_edit_df_changed(a: pd.DataFrame, b: pd.DataFrame, cols) -> bool:
    if a is None or b is None or len(a) != len(b):
        return True
    try:
        left = a.set_index("line_id")
        right = b.set_index("line_id")
    except Exception:
        return True
    if set(left.index) != set(right.index):
        return True
    for lid in left.index:
        for col in cols:
            try:
                if abs(float(left.at[lid, col] or 0) - float(right.at[lid, col] or 0)) > 0.009:
                    return True
            except Exception:
                return True
    return False


def _payroll_lines_df(lines):
    """Payroll grid — earnings, recoveries, and net (operator-facing columns)."""
    rows = []
    for r in lines:
        rows.append({
            "Employee": r.get("employee_name") or r.get("full_name") or "—",
            "Code": r.get("emp_code") or r.get("code") or "—",
            "Basic": float(r.get("basic_salary") or 0),
            "Allowances": float(r.get("allowances") or 0),
            "Overtime": float(r.get("overtime") or 0),
            "Bonus": float(r.get("bonus") or 0),
            "Gross": float(r.get("gross_salary") or 0),
            "Advance Rec.": float(r.get("advance_recovery") or 0),
            "Loan Rec.": float(r.get("loan_recovery") or 0),
            "Other Ded.": float(r.get("other_deductions") or 0)
                + float(r.get("tax_deduction") or 0)
                + float(r.get("eobi") or 0)
                + float(r.get("social_security") or 0)
                + float(r.get("absent_deduction") or 0),
            "Total Ded.": float(r.get("total_deductions") or 0),
            "Net Salary": float(r.get("net_salary") or 0),
            "Paid": (r.get("paid_status") or "unpaid").title(),
            "Voucher": r.get("payment_document_no") or "—",
        })
    return pd.DataFrame(rows)


def _payroll_lines_detail_df(lines):
    """Full payroll breakdown including tax/EOBI/SS and attendance."""
    rows = []
    for r in lines:
        rows.append({
            "Employee": r.get("employee_name") or r.get("full_name") or "—",
            "Code": r.get("emp_code") or r.get("code") or "—",
            "Basic": float(r.get("basic_salary") or 0),
            "Allowances": float(r.get("allowances") or 0),
            "Overtime": float(r.get("overtime") or 0),
            "Bonus": float(r.get("bonus") or 0),
            "Gross": float(r.get("gross_salary") or 0),
            "Tax": float(r.get("tax_deduction") or 0),
            "EOBI": float(r.get("eobi") or 0),
            "SS": float(r.get("social_security") or 0),
            "Advance Rec.": float(r.get("advance_recovery") or 0),
            "Loan Rec.": float(r.get("loan_recovery") or 0),
            "Absent Ded.": float(r.get("absent_deduction") or 0),
            "Other Ded.": float(r.get("other_deductions") or 0),
            "Total Ded.": float(r.get("total_deductions") or 0),
            "Net Salary": float(r.get("net_salary") or 0),
            "Paid": (r.get("paid_status") or "unpaid").title(),
            "Voucher": r.get("payment_document_no") or "—",
            "Present": float(r.get("days_present") or 0),
            "Absent": float(r.get("days_absent") or 0),
            "OT Hrs": float(r.get("overtime_hrs") or 0),
        })
    return pd.DataFrame(rows)


def export_df(df, name, title=None):
    if df is not None and not df.empty:
        from erp_ui.report_print import report_toolbar
        from erp_ui.report_profiles import report_layout
        lbl = title or name.replace("_", " ").title()
        report_toolbar(df, lbl, name, key_prefix=f"hr_{name}", layout=report_layout(lbl))


_MONTH_ABBR = (
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)


def _payroll_period_label(month, year):
    try:
        m = int(month or 0)
        y = int(year or 0)
    except (TypeError, ValueError):
        return "—"
    if 1 <= m <= 12 and y:
        return f"{_MONTH_ABBR[m]} {y}"
    return f"{month}/{year}" if month or year else "—"


def _payroll_run_ym(run) -> str | None:
    try:
        y = int((run or {}).get("payroll_year") or 0)
        m = int((run or {}).get("payroll_month") or 0)
    except (TypeError, ValueError):
        return None
    if y and 1 <= m <= 12:
        return f"{y:04d}-{m:02d}"
    return None


def _ym_period_label(ym: str | None) -> str:
    if not ym or len(ym) < 7:
        return "—"
    try:
        return _payroll_period_label(int(ym[5:7]), int(ym[:4]))
    except (TypeError, ValueError):
        return ym


def _filter_runs_by_working_month(runs, *, allow_unset: bool = True):
    """If a working salary month is locked, keep only matching runs."""
    from erp_ui.user_prefs import get_hr_working_salary_month

    locked = get_hr_working_salary_month()
    if not locked:
        return list(runs or []), None
    matched = [r for r in (runs or []) if _payroll_run_ym(r) == locked]
    if matched:
        return matched, locked
    if allow_unset:
        # Locked month has no matching run in this list — show empty + warn upstream
        return [], locked
    return list(runs or []), locked


def _sync_payroll_run_select_key(key: str, runs, label_fn) -> None:
    """Keep Streamlit selectbox on a valid option after filter / refresh."""
    if not runs:
        st.session_state.pop(key, None)
        return
    labels = [label_fn(r) for r in runs]
    cur = st.session_state.get(key)
    if cur not in labels:
        st.session_state[key] = labels[0]


def _render_working_salary_month_bar(runs) -> None:
    """Lock payroll work to one salary month (persists across page refresh)."""
    from erp_ui.user_prefs import (
        clear_hr_working_salary_month,
        get_hr_working_salary_month,
        set_hr_working_salary_month,
    )

    locked = get_hr_working_salary_month()
    # Unique months from available runs (newest first)
    seen = []
    for r in runs or []:
        ym = _payroll_run_ym(r)
        if ym and ym not in seen:
            seen.append(ym)
    if not seen and not locked:
        return

    opt_labels = []
    opt_map = {}
    for ym in seen:
        lbl = _ym_period_label(ym)
        # Prefer draft doc hint when available
        draft = next(
            (
                r for r in (runs or [])
                if _payroll_run_ym(r) == ym and (r.get("status") or "") == "draft"
            ),
            None,
        )
        if draft:
            tip = f"{lbl} — {draft.get('document_no')} [DRAFT]"
        else:
            any_r = next((r for r in (runs or []) if _payroll_run_ym(r) == ym), None)
            tip = f"{lbl} — {(any_r or {}).get('document_no') or ym}"
        opt_labels.append(tip)
        opt_map[tip] = ym

    if locked and locked not in seen:
        orphan = f"{_ym_period_label(locked)} (locked — no open run)"
        opt_labels.insert(0, orphan)
        opt_map[orphan] = locked

    default_ix = 0
    if locked:
        for i, tip in enumerate(opt_labels):
            if opt_map.get(tip) == locked:
                default_ix = i
                break

    # Align widget before render if we just set lock elsewhere
    wkey = "hr_working_salary_pick"
    if opt_labels and st.session_state.get(wkey) not in opt_labels:
        st.session_state[wkey] = opt_labels[default_ix]

    bg = "#fef3c7" if locked else "#f8fafc"
    border = "#f59e0b" if locked else "#e2e8f0"
    st.markdown(
        f"<div style='margin:0 0 12px 0;padding:12px 14px;background:{bg};"
        f"border:1px solid {border};border-radius:8px'>"
        f"<div style='font-size:0.95rem;font-weight:700;color:#0f172a;margin:0 0 2px 0'>"
        f"Working salary month</div>"
        f"<div style='font-size:0.8rem;color:#64748b;line-height:1.35;margin:0 0 8px 0'>"
        f"Lock the month you are paying so a page refresh cannot switch you to another "
        f"open draft (e.g. Aug vs Sep). Saved to your account."
        f"</div></div>",
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns([2.4, 1.0, 1.0])
    if not opt_labels:
        c1.caption("No payroll periods available.")
        return
    pick = c1.selectbox(
        "Salary month",
        opt_labels,
        index=min(default_ix, len(opt_labels) - 1),
        key=wkey,
        label_visibility="collapsed",
    )
    if c2.button("Set / Lock", type="primary", key="hr_working_salary_set", use_container_width=True):
        ym = opt_map.get(pick)
        set_hr_working_salary_month(ym)
        # Force draft selectors onto this month after lock
        for k in ("pr_sep_run", "pr_edit_run", "hr_pay_process_sel", "hr_pay_slips_sel"):
            st.session_state.pop(k, None)
        st.rerun()
    if c3.button("Clear lock", key="hr_working_salary_clear", use_container_width=True):
        clear_hr_working_salary_month()
        for k in ("pr_sep_run", "pr_edit_run", "hr_pay_process_sel", "hr_pay_slips_sel", wkey):
            st.session_state.pop(k, None)
        st.rerun()

    if locked:
        st.info(
            f"Locked to **{_ym_period_label(locked)}** — "
            f"Edit Lines / Single employee pay / Process show this month only. "
            f"Click **Clear lock** to work another open month."
        )


def _payroll_status_badge(status: str) -> str:
    from html import escape
    s = (status or "").strip().lower()
    cls = {
        "draft": "inv-badge-draft",
        "approved": "inv-badge-pending",
        "posted": "inv-badge-approved",
        "paid": "inv-badge-approved",
        "closed": "inv-badge-approved",
        "cancelled": "inv-badge-cancelled",
    }.get(s, "inv-badge-draft")
    label = (status or "—").strip().upper() or "—"
    return f'<span class="inv-badge {cls}">{escape(label)}</span>'


def _payroll_runs_view(runs):
    """Operator-facing register rows (no raw DB id / audit columns)."""
    out = []
    for r in runs or []:
        notes = (r.get("notes") or "").strip()
        if len(notes) > 60:
            notes = notes[:57] + "…"
        out.append({
            "Document": r.get("document_no") or "—",
            "Period": _payroll_period_label(r.get("payroll_month"), r.get("payroll_year")),
            "Run Date": (str(r.get("run_date") or "")[:10] or "—"),
            "Status": (r.get("status") or "").upper(),
            "Gross": float(r.get("total_gross") or 0),
            "Deductions": float(r.get("total_deductions") or 0),
            "Net": float(r.get("total_net") or 0),
            "Notes": notes or "—",
            "_id": r.get("id"),
            "_status": (r.get("status") or "").lower(),
            "_year": int(r.get("payroll_year") or 0),
            "_month": int(r.get("payroll_month") or 0),
            "_sort": (
                int(r.get("payroll_year") or 0),
                int(r.get("payroll_month") or 0),
                int(r.get("id") or 0),
            ),
        })
    out.sort(key=lambda x: x["_sort"], reverse=True)
    return out


def require_hr(action="view"):
    user = st.session_state.get("user")
    if not db.user_can_hr(user, action):
        st.error("Access denied. HR / Admin permission required.")
        st.stop()


def _emp_opts(exclude_id=None):
    rows = db.get_employees_hr()
    if exclude_id:
        rows = [r for r in rows if r["id"] != exclude_id]
    return {f"{r['code']} - {r['full_name']}": r["id"] for r in rows}


def _dept_opts():
    return {f"{r['code']} - {r['name']}": r["id"] for r in db.get_departments()}


def _desig_opts():
    return {f"{r['code']} - {r['name']}": r["id"] for r in db.get_designations()}


EMPLOYMENT_STATUSES = [
    "active", "probation", "confirmed", "resigned", "terminated", "left", "inactive",
]


def page_hr_employees():
    from html import escape

    require_hr("view")
    peek = st.session_state.get("hr_emp_tab") or "Employee List"
    std_page_header(
        "Employees",
        title="Employee Master",
        status="register" if peek == "Employee List" else None,
        status_kind="shell" if peek == "Employee List" else "invoice",
    )
    f1, f2, f3 = st.columns([2, 1.2, 1])
    search = f1.text_input("Search", placeholder="Code, name, CNIC, mobile…")
    active_for_depts = db.get_employees_hr(active_only=False) if hasattr(db, "get_employees_hr") else []
    depts = sorted({
        (r.get("department_name") or r.get("department") or "Unassigned")
        for r in active_for_depts
        if r.get("is_active")
    }, key=str.upper)
    dept_filter = f2.selectbox(
        "Department",
        ["All departments"] + depts,
        key="hr_emp_dept_filter",
    )
    status_filter = f3.selectbox(
        "Show",
        ["Active only", "Inactive only", "All"],
        key="hr_emp_active_filter",
    )
    tab = sticky_page_tabs(["Employee List", "Add Employee", "Edit / View"], "hr_emp_tab")
    if status_filter == "Active only":
        rows = db.get_employees_hr(search=search or None, active_only=True)
    else:
        rows = db.get_employees_hr(search=search or None, active_only=False)
        if status_filter == "Inactive only":
            rows = [r for r in rows if not r.get("is_active")]
    if dept_filter != "All departments":
        rows = [
            r for r in rows
            if (r.get("department_name") or r.get("department") or "Unassigned") == dept_filter
        ]
    rows = sorted(
        rows,
        key=lambda r: (
            (r.get("department_name") or r.get("department") or "Unassigned").upper(),
            (r.get("full_name") or "").upper(),
            r.get("code") or "",
        ),
    )
    if tab == "Employee List":
        if rows:
            active_n = sum(1 for r in rows if r.get("is_active"))
            inactive_n = len(rows) - active_n
            k1, k2, k3, k4 = st.columns(4, gap="small")
            k1.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>In View</p>"
                f"<p class='txn-kpi-val'>{len(rows):,}</p></div>",
                unsafe_allow_html=True,
            )
            k2.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Active</p>"
                f"<p class='txn-kpi-val'>{active_n:,}</p></div>",
                unsafe_allow_html=True,
            )
            k3.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Inactive</p>"
                f"<p class='txn-kpi-val'>{inactive_n:,}</p></div>",
                unsafe_allow_html=True,
            )
            k4.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Department</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{dept_filter}</p></div>",
                unsafe_allow_html=True,
            )
            ths = "".join(
                f"<th>{h}</th>"
                for h in ("Department", "Code", "Name", "Designation", "Joining", "Service", "Mobile", "Status")
            )
            body = []
            svc_all = db.report_employee_service(active_only=False)
            svc_by_code = {str(r.get("code") or ""): r for r in svc_all}
            for r in rows:
                active = bool(r.get("is_active"))
                badge = (
                    '<span class="inv-badge inv-badge-approved">Active</span>'
                    if active
                    else '<span class="inv-badge inv-badge-cancelled">Inactive</span>'
                )
                join_d = str(r.get("joining_date") or "").strip()[:10] or "—"
                svc = (svc_by_code.get(str(r.get("code") or "")) or {}).get("service") or "—"
                body.append(
                    "<tr>"
                    f"<td>{escape(str(r.get('department_name') or '—'))}</td>"
                    f"<td>{escape(str(r.get('code') or ''))}</td>"
                    f"<td>{escape(str(r.get('full_name') or ''))}</td>"
                    f"<td>{escape(str(r.get('designation_name') or '—'))}</td>"
                    f"<td>{escape(join_d)}</td>"
                    f"<td>{escape(str(svc))}</td>"
                    f"<td>{escape(str(r.get('mobile') or '—'))}</td>"
                    f"<td class='txn-status-cell'>{badge}</td>"
                    "</tr>"
                )
            st.markdown(
                '<div class="txn-reg-wrap"><table class="txn-reg-table">'
                f"<thead><tr>{ths}</tr></thead><tbody>{''.join(body)}</tbody></table></div>",
                unsafe_allow_html=True,
            )
            cols = [
                "code", "full_name", "department_name", "designation_name",
                "joining_date", "service_years", "service_months", "service",
                "mobile", "employment_status", "basic_salary", "is_active",
            ]
            export_rows = [
                svc_by_code[str(r.get("code") or "")]
                for r in rows
                if str(r.get("code") or "") in svc_by_code
            ]
            df = pd.DataFrame(export_rows)
            df = df[[c for c in cols if c in df.columns]]
            export_df(df, "employee_list", "Employee List")
        else:
            st.markdown(
                '<div class="erp-empty-state"><p>No employees yet.</p></div>',
                unsafe_allow_html=True,
            )
            if st.button("Add Employee", type="primary", key="hr_emp_empty_cta"):
                st.session_state["hr_emp_tab"] = "Add Employee"
                st.rerun()
    elif tab == "Add Employee":
        if not db.user_can_hr(st.session_state.user, "add"):
            st.warning("You do not have permission to add employees.")
            return
        fid = "hr_emp_add"
        gen = ff.form_generation(fid)
        wk = lambda n: ff.widget_key(fid, n)
        with st.form(f"add_emp_hr_{gen}"):
            c1, c2 = st.columns(2)
            code = c1.text_input("Employee Code", db.next_code("EMP", "employees"), key=wk("code"))
            name = c1.text_input("Employee Name *", key=wk("name"))
            father = c1.text_input("Father Name", key=wk("father"))
            cnic = c2.text_input("CNIC", key=wk("cnic"))
            dob = c2.date_input("Date of Birth", value=None, key=wk("dob"))
            gender = c1.selectbox("Gender", ["", "Male", "Female", "Other"], key=wk("gender"))
            marital = c2.selectbox(
                "Marital Status", ["", "Single", "Married", "Divorced", "Widowed"], key=wk("marital"),
            )
            mobile = c1.text_input("Mobile Number", key=wk("mobile"))
            email = c2.text_input("Email", key=wk("email"))
            phone = c1.text_input("Phone", key=wk("phone"))
            address = st.text_area("Address", key=wk("address"))
            depts = _dept_opts()
            desigs = _desig_opts()
            mgrs = _emp_opts()
            dept = st.selectbox("Department", [""] + list(depts.keys()), key=wk("dept"))
            desig = st.selectbox("Designation", [""] + list(desigs.keys()), key=wk("desig"))
            mgr = st.selectbox("Reporting Manager", [""] + list(mgrs.keys()), key=wk("mgr"))
            c3, c4 = st.columns(2)
            joining = c3.date_input("Joining Date", value=date.today(), key=wk("join"))
            confirm = c4.date_input("Confirmation Date", value=None, key=wk("confirm"))
            status = st.selectbox(
                "Employment Status",
                EMPLOYMENT_STATUSES,
                key=wk("status"),
            )
            basic = money_input("Basic Salary", value=0.0, min_value=0.0, key=wk("basic"))
            bank = st.text_input("Bank Account", key=wk("bank"))
            if st.form_submit_button("Save Employee") and name:
                dept_id = depts.get(dept) if dept else None
                desig_id = desigs.get(desig) if desig else None
                dept_name = dept.split(" - ", 1)[-1] if dept else None
                desig_name = desig.split(" - ", 1)[-1] if desig else None
                db.add_employee_hr({
                    "code": code, "full_name": name, "father_name": father, "cnic": cnic,
                    "date_of_birth": str(dob) if dob else None, "gender": gender or None,
                    "marital_status": marital or None, "mobile": mobile, "phone": phone,
                    "email": email, "address": address, "department_id": dept_id,
                    "designation_id": desig_id, "manager_id": mgrs.get(mgr) if mgr else None,
                    "joining_date": str(joining), "confirmation_date": str(confirm) if confirm else None,
                    "employment_status": status, "basic_salary": basic, "bank_account": bank,
                    "department_name": dept_name, "designation_name": desig_name,
                }, uid())
                ff.action_done(
                    f"Employee **{name}** saved successfully. Form cleared for the next entry.",
                    form_id=fid,
                )
    elif tab == "Edit / View":
        if not rows:
            return
        pick_key = "hr_emp_edit_sel_id"
        pending_key = "hr_emp_edit_pending_id"
        emp_ids = [int(r["id"]) for r in rows]
        emp_lbl = {int(r["id"]): f"{r['code']} - {r['full_name']}" for r in rows}
        pending_eid = st.session_state.pop(pending_key, None)
        try:
            pending_eid = int(pending_eid) if pending_eid is not None else None
        except (TypeError, ValueError):
            pending_eid = None
        if pending_eid in emp_lbl:
            st.session_state[pick_key] = pending_eid
        elif st.session_state.get(pick_key) not in emp_ids:
            st.session_state[pick_key] = emp_ids[0]
        eid = st.selectbox(
            "Select Employee",
            emp_ids,
            format_func=lambda i: emp_lbl.get(int(i), str(i)),
            key=pick_key,
        )
        eid = int(eid)
        emp = db.get_employee_hr(eid)
        join_raw_hdr = str(emp.get("joining_date") or "").strip()[:10]
        leave_raw_hdr = str(emp.get("leaving_date") or "").strip()[:10]
        svc_lbl = "—"
        try:
            svc_rows = db.report_employee_service(active_only=False, as_of_date=str(date.today()))
            emp_code = str(emp.get("code") or "")
            for sr in svc_rows or []:
                if str(sr.get("code") or "") == emp_code:
                    svc_lbl = str(sr.get("service") or "—")
                    break
        except Exception:
            svc_lbl = "—"
        st.markdown(
            f"<div style='margin:2px 0 10px 0;padding:8px 12px;border-radius:8px;"
            f"background:#f8fafc;border:1px solid #e2e8f0;font-size:0.92rem;color:#0f172a'>"
            f"<b>Date of joining:</b> {escape(join_raw_hdr or '—')}"
            f" &nbsp;·&nbsp; <b>Service:</b> {escape(svc_lbl)}"
            + (f" &nbsp;·&nbsp; <b>Left:</b> {escape(leave_raw_hdr)}" if leave_raw_hdr else "")
            + f"</div>",
            unsafe_allow_html=True,
        )
        settle_edit = {}
        if hasattr(db, "employee_final_settlement_status"):
            try:
                settle_edit = db.employee_final_settlement_status(eid) or {}
            except Exception:
                settle_edit = {}
        if settle_edit:
            if settle_edit.get("clear"):
                st.success(settle_edit.get("message") or "Final settlement clear — ledger NIL.")
            else:
                st.warning(settle_edit.get("message") or "Final settlement not done until ledger is NIL.")
        if db.user_can_hr(st.session_state.user, "edit"):
            with st.form("edit_emp_hr"):
                c1, c2 = st.columns(2)
                code = c1.text_input("Code", value=emp["code"])
                name = c1.text_input("Name", value=emp["full_name"])
                father = c1.text_input("Father Name", value=emp.get("father_name") or "")
                cnic = c2.text_input("CNIC", value=emp.get("cnic") or "")
                mobile = c1.text_input("Mobile", value=emp.get("mobile") or emp.get("phone") or "")
                email = c2.text_input("Email", value=emp.get("email") or "")
                address = st.text_area("Address", value=emp.get("address") or "")
                depts = _dept_opts()
                desigs = _desig_opts()
                mgrs = _emp_opts(exclude_id=eid)
                dept_keys = list(depts.keys()) or [""]
                desig_keys = list(desigs.keys()) or [""]
                dept_idx = next((i for i, k in enumerate(dept_keys) if depts.get(k) == emp.get("department_id")), 0)
                desig_idx = next((i for i, k in enumerate(desig_keys) if desigs.get(k) == emp.get("designation_id")), 0)
                dept = st.selectbox("Department", dept_keys, index=min(dept_idx, len(dept_keys) - 1))
                desig = st.selectbox("Designation", desig_keys, index=min(desig_idx, len(desig_keys) - 1))
                cur_status = (emp.get("employment_status") or "active").strip().lower()
                status_opts = list(EMPLOYMENT_STATUSES)
                if cur_status and cur_status not in status_opts:
                    status_opts.append(cur_status)
                status_idx = status_opts.index(cur_status) if cur_status in status_opts else 0
                status = st.selectbox(
                    "Employment status",
                    status_opts,
                    index=status_idx,
                )
                join_raw = str(emp.get("joining_date") or "").strip()[:10]
                join_val = None
                if join_raw:
                    try:
                        join_val = date.fromisoformat(join_raw)
                    except ValueError:
                        join_val = None
                conf_raw = str(emp.get("confirmation_date") or "").strip()[:10]
                conf_val = None
                if conf_raw:
                    try:
                        conf_val = date.fromisoformat(conf_raw)
                    except ValueError:
                        conf_val = None
                j1, j2 = st.columns(2)
                joining = j1.date_input(
                    "Joining Date",
                    value=join_val,
                    key="hr_emp_edit_joining",
                    help="From old payroll (JoineOn) when imported — required for mid-month joiners.",
                )
                confirm = j2.date_input(
                    "Confirmation Date",
                    value=conf_val,
                    key="hr_emp_edit_confirm",
                )
                leave_raw = str(emp.get("leaving_date") or "").strip()[:10]
                leave_val = None
                if leave_raw:
                    try:
                        leave_val = date.fromisoformat(leave_raw)
                    except ValueError:
                        leave_val = None
                set_leaving = st.checkbox(
                    "Set leaving / last working day",
                    value=bool(leave_val),
                    key="hr_emp_edit_set_leaving",
                    help="Required for mid-month final salary (Basic ÷ days × Present).",
                )
                leaving = None
                if set_leaving:
                    leaving = st.date_input(
                        "Leaving / last working day",
                        value=leave_val or date.today(),
                        key="hr_emp_edit_leaving",
                    )
                basic = money_input("Basic Salary", value=float(emp.get("basic_salary") or 0), min_value=0.0, key="hr_emp_edit_basic")
                bank = st.text_input("Bank Account", value=emp.get("bank_account") or "")
                active = st.checkbox(
                    "Active (uncheck to inactivate — employee stays in master, hidden from payroll by default)",
                    value=bool(emp.get("is_active", 1)),
                )
                if st.form_submit_button("Update"):
                    leave_out = str(leaving) if set_leaving and leaving else None
                    if status in ("left", "resigned", "terminated") and leave_out:
                        active = False
                    db.update_employee_hr(eid, {
                        "code": code, "full_name": name, "father_name": father, "cnic": cnic,
                        "mobile": mobile, "email": email, "address": address,
                        "department_id": depts.get(dept), "designation_id": desigs.get(desig),
                        "employment_status": status, "basic_salary": basic, "bank_account": bank,
                        "leaving_date": leave_out,
                        "joining_date": str(joining) if joining else None,
                        "confirmation_date": str(confirm) if confirm else None,
                        "department_name": dept.split(" - ", 1)[-1] if dept else None,
                        "designation_name": desig.split(" - ", 1)[-1] if desig else None,
                        "is_active": int(active),
                    }, uid())
                    ff.action_done(
                        "Updated."
                        + (" Employee is now **inactive**." if not active else " Employee is **active**."),
                        retain={
                            "hr_emp_edit_pending_id": int(eid),
                            "hr_emp_tab": "Edit / View",
                        },
                    )
        st.markdown("**Leave Balances**")
        st.caption(
            f"Date of joining: **{join_raw_hdr or '—'}** · Service: **{svc_lbl}**"
            + (f" · Left: **{leave_raw_hdr}**" if leave_raw_hdr else "")
        )
        bals = db.get_leave_balances(eid)
        if bals:
            show = pd.DataFrame([{
                "Type": b["leave_type_name"],
                "Allocated": b.get("allocated", 0),
                "Used": b.get("used", 0),
                "Balance": b.get("balance", 0),
            } for b in bals])
            render_dataframe_html_table(show)
        else:
            st.caption("No leave balance records for this year.")
        if db.user_can_hr(st.session_state.user, "edit"):
            with st.expander("Allocate / allow leave"):
                st.caption("Leave starts at **0** until HR allocates days.")
                ltypes = db.get_leave_types()
                yr = st.number_input("Year", min_value=2020, max_value=2035,
                                     value=date.today().year, key=f"emp_lv_yr_{eid}")
                for lt in ltypes:
                    cur = next((b for b in bals if b["leave_type_id"] == lt["id"]), None)
                    c1, c2, c3 = st.columns([2, 1, 1])
                    c1.write(f"**{lt['name']}**" + ("" if lt.get("is_paid") else " (unpaid)"))
                    if lt.get("days_per_year"):
                        c1.caption(f"Standard policy: {lt['days_per_year']} days/year")
                    days = c2.number_input(
                        "Allocate days", min_value=0.0,
                        value=float(cur["allocated"] if cur else 0),
                        key=f"emp_lv_{eid}_{lt['id']}",
                    )
                    if c3.button("Save", key=f"emp_lv_save_{eid}_{lt['id']}"):
                        try:
                            db.allocate_leave(eid, lt["id"], days, int(yr), uid(), mode="set")
                            ff.action_done(
                                f"{lt['name']} allocation updated.",
                                retain={
                                    "hr_emp_edit_pending_id": int(eid),
                                    "hr_emp_tab": "Edit / View",
                                },
                            )
                        except Exception as ex:
                            st.error(str(ex))
                if st.button("Apply standard policy (CL/SL/AL)", key=f"emp_lv_std_{eid}"):
                    try:
                        db.apply_standard_leave_allocation(eid, int(yr), uid())
                        ff.action_done("Standard leave policy applied.")
                    except Exception as ex:
                        st.error(str(ex))
        st.markdown("**Salary Structure**")
        st.caption(
            "Housing / Transport / Medical / Other roll into the payroll **Allowances** column. "
            "Variable pay above basic is **Overtime** (Basic ÷ month days ÷ 6 × hours), not allowance."
        )
        with st.form("sal_struct"):
            ss = db.get_salary_structure(eid) or {}
            c1, c2, c3 = st.columns(3)
            with c1:
                b = money_input("Basic", value=float(ss.get("basic_salary") or emp.get("basic_salary") or 0), min_value=0.0, key="hr_ss_basic")
            with c2:
                h = money_input("Housing Allowance", value=float(ss.get("housing_allowance") or 0), min_value=0.0, key="hr_ss_house")
            with c3:
                t = money_input("Transport Allowance", value=float(ss.get("transport_allowance") or 0), min_value=0.0, key="hr_ss_trans")
            with c1:
                m = money_input("Medical Allowance", value=float(ss.get("medical_allowance") or 0), min_value=0.0, key="hr_ss_med")
            with c2:
                o = money_input("Other Allowance", value=float(ss.get("other_allowance") or 0), min_value=0.0, key="hr_ss_other")
            if st.form_submit_button("Save Salary Structure") and db.user_can_hr(st.session_state.user, "edit"):
                db.save_salary_structure({
                    "employee_id": eid, "basic_salary": b, "housing_allowance": h,
                    "transport_allowance": t, "medical_allowance": m, "other_allowance": o,
                    "effective_from": str(date.today()),
                }, uid())
                ff.action_done("Salary structure saved.")


def page_designations():
    from html import escape

    require_hr("view")
    peek = st.session_state.get("desig_tab") or "List"
    std_page_header(
        "Employees",
        title="Designation Master",
        status="register" if peek == "List" else None,
        status_kind="shell" if peek == "List" else "invoice",
    )
    tab = sticky_page_tabs(["List", "Add", "Edit / Delete"], "desig_tab")
    rows = db.get_designations(active_only=False)
    if tab == "List":
        if rows:
            active_n = sum(1 for r in rows if r.get("is_active"))
            k1, k2 = st.columns(2, gap="small")
            k1.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Designations</p>"
                f"<p class='txn-kpi-val'>{len(rows):,}</p></div>",
                unsafe_allow_html=True,
            )
            k2.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Active</p>"
                f"<p class='txn-kpi-val'>{active_n:,}</p></div>",
                unsafe_allow_html=True,
            )
            ths = "".join(f"<th>{h}</th>" for h in ("Code", "Name", "Active"))
            body = []
            for r in rows:
                badge = (
                    '<span class="inv-badge inv-badge-approved">Active</span>'
                    if r.get("is_active")
                    else '<span class="inv-badge inv-badge-cancelled">Inactive</span>'
                )
                body.append(
                    "<tr>"
                    f"<td>{escape(str(r.get('code') or ''))}</td>"
                    f"<td>{escape(str(r.get('name') or ''))}</td>"
                    f"<td class='txn-status-cell'>{badge}</td>"
                    "</tr>"
                )
            st.markdown(
                '<div class="txn-reg-wrap"><table class="txn-reg-table">'
                f"<thead><tr>{ths}</tr></thead><tbody>{''.join(body)}</tbody></table></div>",
                unsafe_allow_html=True,
            )
    elif tab == "Add":
        if db.user_can_hr(st.session_state.user, "add"):
            with st.form("add_desig"):
                code = st.text_input("Code", db.next_code("DSG", "designations"))
                name = st.text_input("Designation Name")
                if st.form_submit_button("Save") and name:
                    db.add_designation({"code": code, "name": name}, uid())
                    st.rerun()
    elif tab == "Edit / Delete":
        if rows and db.user_can_hr(st.session_state.user, "edit"):
            sel = st.selectbox("Select", [f"{r['code']} - {r['name']}" for r in rows])
            did = next(r["id"] for r in rows if sel.startswith(r["code"]))
            d = db.get_designation(did)
            with st.form("edit_desig"):
                code = st.text_input("Code", value=d["code"])
                name = st.text_input("Name", value=d["name"])
                active = st.checkbox("Active", value=bool(d.get("is_active", 1)))
                if st.form_submit_button("Update"):
                    db.update_designation(did, {"code": code, "name": name, "is_active": int(active)}, uid())
                    st.rerun()


def page_attendance():
    require_hr("view")
    peek = st.session_state.get("hr_att_tab") or "Daily Entry"
    std_page_header(
        "Attendance",
        status="register" if peek == "Attendance Register" else None,
        status_kind="shell" if peek == "Attendance Register" else "invoice",
    )
    tab = sticky_page_tabs(["Daily Entry", "Attendance Register", "Overtime Report"], "hr_att_tab")
    emps = _emp_opts()
    if tab == "Daily Entry":
        if not emps:
            st.warning("Add employees first.")
            return
        att_date = st.date_input("Date", value=date.today())
        if db.user_can_hr(st.session_state.user, "add"):
            st.markdown("**Mark attendance for all employees**")
            records = []
            for label, eid in emps.items():
                c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
                c1.write(label)
                status = c2.selectbox("Status", db.ATTENDANCE_STATUSES, key=f"att_st_{eid}_{att_date}")
                late = c3.number_input("Late (mins)", value=0.0, key=f"att_late_{eid}_{att_date}")
                ot = c4.number_input("OT (hrs)", value=0.0, key=f"att_ot_{eid}_{att_date}")
                records.append({"employee_id": eid, "status": status, "late_mins": late, "overtime_hrs": ot})
            if st.button("Save Daily Attendance"):
                db.bulk_save_attendance(str(att_date), records, uid())
                ff.action_done("Attendance saved.")
    elif tab == "Attendance Register":
        c1, c2 = st.columns(2)
        fd = c1.date_input("From", value=date.today().replace(day=1))
        td = c2.date_input("To", value=date.today())
        rows = db.get_attendance(str(fd), str(td))
        if rows:
            render_dataframe_html_table(pd.DataFrame(rows))
            export_df(pd.DataFrame(rows), "attendance_register")
    elif tab == "Overtime Report":
        c1, c2 = st.columns(2)
        fd = c1.date_input("OT From", value=date.today().replace(day=1), key="ot_from")
        td = c2.date_input("OT To", value=date.today(), key="ot_to")
        ot_rows = db.report_overtime(str(fd), str(td))
        if ot_rows:
            render_dataframe_html_table(pd.DataFrame(ot_rows))


def page_leave():
    require_hr("view")
    peek = st.session_state.get("leave_tab") or "Leave Requests"
    std_page_header(
        "Leave Management",
        status="register" if peek == "Leave Requests" else None,
        status_kind="shell" if peek == "Leave Requests" else "invoice",
    )
    tab = sticky_page_tabs(["Leave Requests", "New Request", "Approvals", "Allocate Leaves"], "leave_tab")
    if tab == "Leave Requests":
        rows = db.get_leave_requests()
        if rows:
            pending_n = sum(1 for r in rows if (r.get("status") or "").lower() == "pending")
            k1, k2 = st.columns(2, gap="small")
            k1.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Requests</p>"
                f"<p class='txn-kpi-val'>{len(rows):,}</p></div>",
                unsafe_allow_html=True,
            )
            k2.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Pending</p>"
                f"<p class='txn-kpi-val'>{pending_n:,}</p></div>",
                unsafe_allow_html=True,
            )
            from erp_ui.list_paging import page_slice
            view = page_slice(rows, "leave_req_pg", default_size=50)
            render_dataframe_html_table(pd.DataFrame(view))
            export_df(pd.DataFrame(rows), "leave_report")
        else:
            st.markdown(
                '<div class="erp-empty-state"><p>No leave requests yet.</p></div>',
                unsafe_allow_html=True,
            )
            if st.button("New Leave Request", type="primary", key="leave_empty_cta"):
                st.session_state["leave_tab"] = "New Request"
                st.rerun()
    elif tab == "New Request":
        emps = _emp_opts()
        ltypes = {lt["name"]: lt for lt in db.get_leave_types()}
        if emps and ltypes and db.user_can_hr(st.session_state.user, "add"):
            with st.form("leave_req"):
                emp = st.selectbox("Employee", list(emps.keys()))
                lt_name = st.selectbox("Leave Type", list(ltypes.keys()))
                lt = ltypes[lt_name]
                eid = emps[emp]
                bals = {b["leave_type_id"]: b for b in db.get_leave_balances(eid)}
                bal = bals.get(lt["id"])
                if lt.get("is_paid"):
                    if bal and float(bal.get("allocated") or 0) > 0:
                        st.info(
                            f"Available: **{float(bal.get('balance') or 0):g}** day(s) "
                            f"(allocated {float(bal.get('allocated') or 0):g}, used {float(bal.get('used') or 0):g})"
                        )
                    else:
                        st.warning("No leave allocated for this type. HR must allocate leave first.")
                else:
                    st.caption("Unpaid leave — no allocation required.")
                c1, c2 = st.columns(2)
                fd = c1.date_input("From Date")
                td = c2.date_input("To Date")
                days = (td - fd).days + 1
                st.caption(f"Days: {days}")
                reason = st.text_input("Reason")
                if st.form_submit_button("Submit Request"):
                    db.save_leave_request({
                        "employee_id": eid, "leave_type_id": lt["id"],
                        "from_date": str(fd), "to_date": str(td), "days": days, "reason": reason,
                    }, uid())
                    ff.action_done("Leave request submitted.")
    elif tab == "Approvals":
        pending = db.get_leave_requests(status="pending")
        if pending and db.user_can_hr(st.session_state.user, "approve"):
            for r in pending:
                st.write(f"**{r['document_no']}** — {r['employee_name']} — {r['leave_type_name']} ({r['days']} days)")
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"appr_lv_{r['id']}"):
                    db.approve_leave_request(r["id"], uid(), True)
                    st.rerun()
                if c2.button("Reject", key=f"rej_lv_{r['id']}"):
                    db.approve_leave_request(r["id"], uid(), False)
                    st.rerun()
        elif not pending:
            st.info("No pending leave requests.")
    elif tab == "Allocate Leaves":
        if not db.user_can_hr(st.session_state.user, "edit"):
            st.info("You need HR edit permission to allocate leave.")
        else:
            st.markdown("**Allocate leave allowance**")
            st.caption(
                "New employees start with **0 allocated** days. Set allowances here before leave can be taken "
                "(except unpaid leave)."
            )
            yr = st.number_input("Year", min_value=2020, max_value=2035, value=date.today().year, key="lv_alloc_yr")
            emps = _emp_opts()
            ltypes = db.get_leave_types()
            scope = st.radio("Apply to", ["One employee", "All active employees"], horizontal=True, key="lv_alloc_scope")
            if scope == "One employee":
                if not emps:
                    st.warning("Add employees first.")
                else:
                    emp_lbl = st.selectbox("Employee", list(emps.keys()), key="lv_alloc_emp")
                    eid = emps[emp_lbl]
                    st.markdown("**Set allocation by leave type**")
                    for lt in ltypes:
                        bals = {b["leave_type_id"]: b for b in db.get_leave_allocation_register(int(yr), eid)}
                        cur = bals.get(lt["id"])
                        c1, c2, c3 = st.columns([2, 1, 1])
                        c1.write(f"**{lt['name']}**")
                        if lt.get("days_per_year"):
                            c1.caption(f"Policy default: {lt['days_per_year']} days")
                        val = c2.number_input(
                            "Days", min_value=0.0, value=float(cur["allocated"] if cur else 0),
                            key=f"lv_alloc_{eid}_{lt['id']}",
                        )
                        if c3.button("Set", key=f"lv_set_{eid}_{lt['id']}"):
                            try:
                                db.allocate_leave(eid, lt["id"], val, int(yr), uid(), mode="set")
                                ff.action_done(f"Updated {lt['name']}.")
                            except Exception as ex:
                                st.error(str(ex))
                    if st.button("Apply standard policy for this employee", key="lv_std_one"):
                        try:
                            db.apply_standard_leave_allocation(eid, int(yr), uid())
                            ff.action_done("Standard policy applied (CL 10, SL 10, AL 14).")
                        except Exception as ex:
                            st.error(str(ex))
            else:
                st.markdown("Apply **standard policy** from leave type master to every active employee:")
                st.caption("Casual 10, Sick 10, Annual 14 days (paid types only).")
                if st.button("Apply standard policy to all employees", type="primary", key="lv_std_all"):
                    try:
                        n = db.apply_standard_leave_allocation_all(int(yr), uid())
                        ff.action_done(f"Standard leave applied to {n} employee(s).")
                    except Exception as ex:
                        st.error(str(ex))
            st.divider()
            reg = db.get_leave_allocation_register(int(yr))
            if reg:
                df = pd.DataFrame([{
                    "Employee": r["employee_name"],
                    "Leave Type": r["leave_type_name"],
                    "Allocated": r.get("allocated", 0),
                    "Used": r.get("used", 0),
                    "Balance": r.get("balance", 0),
                } for r in reg])
                render_dataframe_html_table(df)
                export_df(df, f"leave_allocation_{yr}")
            else:
                st.info("No leave balance records for this year yet.")


def _ensure_hr_schema():
    """Apply HR DB upgrades (e.g. per-employee payment columns) on each payroll page load."""
    with db.get_connection() as conn:
        import db_hr as hrmod
        hrmod.apply_hr(conn, db)


def _print_salary_voucher(line_id, key_prefix: str):
    """Show / auto-print salary payment voucher for signatures."""
    import streamlit.components.v1 as components
    from erp_ui.document_print import salary_payment_voucher_html

    html = salary_payment_voucher_html(int(line_id))
    if not html:
        st.warning("Voucher not available — pay the employee first.")
        return
    with st.expander("Salary payment voucher (signature copy)", expanded=True):
        st.caption(
            "A4 portrait · top half page. Signatures: Prepared By · Checked By · "
            "Approved By · Received by (Employee)."
        )
        components.html(html, height=700, scrolling=True)
        b1, b2 = st.columns(2)
        b1.download_button(
            "Download HTML",
            html.encode("utf-8"),
            f"salary_voucher_{line_id}.html",
            "text/html",
            key=f"{key_prefix}_dl_{line_id}",
        )
        if b2.button("Open print dialog", key=f"{key_prefix}_pr_{line_id}"):
            components.html(
                html.replace(
                    "</body>",
                    "<script>window.onload=function(){window.print();}</script></body>",
                ),
                height=0,
            )


def _render_employee_cash_payments(pid, pr):
    """Pay Desk — negotiate done on Edit Lines; pay one employee + voucher; close month."""
    from html import escape
    from collections import OrderedDict

    status = (pr.get("status") or "").strip().lower()
    can_pay = db.user_can_hr(st.session_state.user, "post") or db.user_can_hr(st.session_state.user, "add")
    closed = status == "closed"

    st.markdown("### Pay Desk — counter")
    st.caption(
        "Once **Post cash/bank voucher** marks an employee **PAID**, the line is locked. "
        "Only an **admin** can unlock / undo that payment."
    )
    if closed:
        st.success(
            f"Month **closed**"
            + (f" on {str(pr.get('closed_at') or '')[:16]}" if pr.get("closed_at") else "")
            + ". Payments and edits are locked."
        )
    elif status not in ("draft", "approved", "posted", "paid"):
        st.warning(
            f"Payroll is **{(status or '').upper()}**. "
            "Generate or approve a payroll first."
        )
        return
    if status in ("draft", "approved"):
        st.info(
            "Payroll is still **draft** — you can **Pay & voucher** one employee at a time "
            "(auto posts that employee’s salary + cash). Or use **Edit Lines → Post & voucher**. "
            "No need to Post whole sheet first."
        )
    if not can_pay and not closed:
        st.info("You need HR **post** or **add** permission to record salary payments.")
        return

    lines = list(pr.get("lines") or [])
    unpaid_due = [
        l for l in lines
        if l.get("paid_status") != "paid"
        and db.payroll_line_post_kind(l) in ("pay", "recovery")
    ]
    paid_n = sum(1 for l in lines if l.get("paid_status") == "paid")
    unpaid_n = len(unpaid_due)
    paid_amt = sum(float(l.get("net_salary") or 0) for l in lines if l.get("paid_status") == "paid")
    unpaid_amt = sum(float(l.get("net_salary") or 0) for l in unpaid_due)
    adv_sum = sum(float(l.get("advance_recovery") or 0) for l in lines)
    loan_sum = sum(float(l.get("loan_recovery") or 0) for l in lines)

    k1, k2, k3, k4, k5, k6 = st.columns(6, gap="small")
    k1.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Employees</p>"
        f"<p class='txn-kpi-val'>{len(lines):,}</p></div>",
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Paid</p>"
        f"<p class='txn-kpi-val'>{paid_n:,}</p></div>",
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Unpaid</p>"
        f"<p class='txn-kpi-val'>{unpaid_n:,}</p></div>",
        unsafe_allow_html=True,
    )
    k4.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Unpaid Net</p>"
        f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(unpaid_amt))}</p></div>",
        unsafe_allow_html=True,
    )
    k5.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Advance Rec.</p>"
        f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(adv_sum))}</p></div>",
        unsafe_allow_html=True,
    )
    k6.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Loan Rec.</p>"
        f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(loan_sum))}</p></div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "**Counter flow:** employee arrives → open their row → lower Advance/Loan if they request "
        "less deduction → **Save adjust** (GL updates) → **Pay & voucher** (cash + print) → next person. "
        "When unpaid = 0 → **Close month**."
    )

    # --- Close month / reopen ---
    cl1, cl2 = st.columns([2, 2])
    if not closed and unpaid_n == 0 and status in ("draft", "posted", "paid") and can_pay:
        if cl1.button(
            "Close month (final)",
            type="primary",
            key=f"pr_close_month_{pid}",
            help="Locks all payments and edits for this payroll month.",
        ):
            try:
                db.close_payroll_month(pid, uid())
                ff.action_done("Payroll month closed. No further payments or undos until reopened.")
            except Exception as e:
                st.error(str(e))
    elif not closed and unpaid_n > 0:
        cl1.caption(f"**Close month** unlocks when all **{unpaid_n}** unpaid salary(ies) are paid.")
    if closed and db.user_can_hr(st.session_state.user, "approve"):
        with cl2.expander("Reopen month (admin)"):
            reason = st.text_input("Reason", key=f"pr_reopen_reason_{pid}")
            if st.button("Reopen closed month", key=f"pr_reopen_{pid}"):
                try:
                    db.reopen_payroll_month(pid, uid(), reason)
                    ff.action_done("Month reopened — status back to paid.")
                except Exception as e:
                    st.error(str(e))

    if closed:
        # Still allow reprinting vouchers
        paid_lines = [l for l in lines if l.get("paid_status") == "paid"]
        if paid_lines:
            pick = {
                f"{l.get('employee_name')} ({l.get('emp_code')}) — {l.get('payment_document_no') or '—'}": int(l["id"])
                for l in paid_lines
            }
            sel = st.selectbox("Reprint voucher", list(pick.keys()), key=f"pr_reprint_closed_{pid}")
            if st.button("Show voucher", key=f"pr_show_closed_{pid}"):
                st.session_state[f"pr_print_line_{pid}"] = pick[sel]
            if st.session_state.get(f"pr_print_line_{pid}"):
                _print_salary_voucher(st.session_state[f"pr_print_line_{pid}"], f"pr_v_{pid}")
        return

    c1, c2, c3 = st.columns([1.2, 1.2, 2])
    pay_date = c1.date_input(
        "Payment date",
        value=date.today(),
        key=f"pr_pay_date_v2_{pid}",
        help="Cash/bank voucher date — defaults to today (not payroll run date).",
    )
    pmode = c2.radio("Mode", ["cash", "bank"], horizontal=True, key=f"pr_pay_mode_{pid}")
    pay_filter = c3.selectbox(
        "Show",
        ["Unpaid only", "All employees", "Paid only"],
        key=f"pr_pay_filter_{pid}",
    )
    search = st.text_input(
        "Find employee",
        placeholder="Name or code…",
        key=f"pr_pay_search_{pid}",
    )

    if pmode == "cash" and db.is_cash_day_closed(str(pay_date)):
        st.warning(
            f"Cash book for **{pay_date}** is closed — change date or reopen in **Finance → Cash Book**."
        )
    bank_id = None
    if pmode == "bank":
        bank_accts = [
            a for a in db.get_accounts()
            if (a.get("account_type") or "").lower() in ("bank", "asset")
            and str(a.get("code") or "").startswith("11")
        ] or [a for a in db.get_accounts() if a.get("is_active")]
        bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
        if bank_opts:
            bank_id = bank_opts[st.selectbox("Bank account", list(bank_opts.keys()), key=f"pr_bank_{pid}")]
        else:
            st.warning("Add a bank account in Chart of Accounts first.")

    if unpaid_due and (pmode == "cash" or (pmode == "bank" and bank_id)):
        with st.expander(f"Pay all unpaid ({len(unpaid_due)}) — use with care"):
            st.caption("Prefer paying one-by-one so each employee gets a signature voucher.")
            if st.button(
                f"Confirm pay all via {pmode}",
                key=f"pr_pay_all_{pid}",
            ):
                try:
                    docs = db.pay_payroll(pid, uid(), pmode, str(pay_date), bank_id)
                    _payroll_clear_edit_live_state(pid)
                    ff.action_done(f"Paid {len(docs)} employee(s). Print vouchers from Paid list.")
                except Exception as e:
                    st.error(str(e))

    view = lines
    if pay_filter == "Unpaid only":
        view = [l for l in view if l.get("paid_status") != "paid"]
    elif pay_filter == "Paid only":
        view = [l for l in view if l.get("paid_status") == "paid"]
    q = (search or "").strip().lower()
    if q:
        view = [
            l for l in view
            if q in (l.get("employee_name") or "").lower()
            or q in (l.get("emp_code") or "").lower()
            or q in (l.get("payment_document_no") or "").lower()
            or q in (l.get("department_name") or "").lower()
        ]

    if not view:
        st.info("No employees match this payment filter.")
        return

    # Group by department
    by_dept = OrderedDict()
    for l in sorted(
        view,
        key=lambda x: (
            (x.get("department_name") or "Unassigned").upper(),
            (x.get("employee_name") or "").upper(),
        ),
    ):
        dept = (l.get("department_name") or "").strip() or "Unassigned"
        by_dept.setdefault(dept, []).append(l)

    print_key = f"pr_print_line_{pid}"
    if st.session_state.get(print_key):
        _print_salary_voucher(st.session_state[print_key], f"pr_v_{pid}")
        if st.button("Hide voucher preview", key=f"pr_hide_v_{pid}"):
            st.session_state.pop(print_key, None)
            st.rerun()

    for dept, dept_lines in by_dept.items():
        d_net = sum(float(l.get("net_salary") or 0) for l in dept_lines)
        d_unpaid = sum(
            1 for l in dept_lines
            if l.get("paid_status") != "paid"
            and db.payroll_line_post_kind(l) in ("pay", "recovery")
        )
        with st.expander(
            f"{dept}  ·  {len(dept_lines)} staff  ·  Net {fmt(d_net)}  ·  Unpaid {d_unpaid}",
            expanded=(pay_filter == "Unpaid only" and d_unpaid > 0) or len(by_dept) <= 3,
        ):
            for line in dept_lines:
                lid = int(line["id"])
                paid = (line.get("paid_status") or "") == "paid"
                net = float(line.get("net_salary") or 0)
                a1, a2, a3, a4 = st.columns([3.2, 1.1, 1.3, 1.1])
                badge = "PAID" if paid else ("NIL" if net <= 0.009 else "UNPAID")
                a1.markdown(
                    f"**{line.get('employee_name')}** `{line.get('emp_code')}` · "
                    f"Present {float(line.get('days_present') or 0):.1f} · "
                    f"Adv {fmt(line.get('advance_recovery'))} · "
                    f"Loan {fmt(line.get('loan_recovery'))} · "
                    f"Net **{fmt(net)}** · {badge}"
                    + (
                        f" · `{line.get('payment_document_no')}`"
                        if paid and line.get("payment_document_no") else ""
                    )
                )
                if paid:
                    if a2.button("Print voucher", key=f"pr_pv_{lid}"):
                        st.session_state[print_key] = lid
                        st.rerun()
                    if _is_admin():
                        if a3.button("Admin unlock / undo", key=f"pr_unpay_{lid}"):
                            try:
                                db.rollback_payroll_line_payment(
                                    lid, uid(), "Admin unlock paid voucher",
                                )
                                _payroll_clear_edit_live_state(pid)
                                st.rerun()
                            except Exception as e:
                                st.error(str(e))
                    else:
                        a3.caption("🔒 Locked")
                elif db.payroll_line_post_kind(line) in ("pay", "recovery"):
                    kind = db.payroll_line_post_kind(line)
                    if kind == "recovery":
                        label = "Post payslip"
                    else:
                        label = "Pay & voucher" if pmode == "cash" else "Pay bank & voucher"
                    if a3.button(label, type="primary", key=f"pr_pay_{lid}"):
                        try:
                            if kind == "pay" and pmode == "bank" and not bank_id:
                                raise ValueError("Select bank account.")
                            res = db.pay_payroll_line(lid, uid(), pmode, str(pay_date), bank_id)
                            st.session_state[print_key] = lid
                            _payroll_clear_edit_live_state(pid)
                            if res.get("recoveries_sealed"):
                                ff.action_done(
                                    f"**{res['document_no']}** — {res['employee']} posted. "
                                    "Payable is 0, so no cash or bank voucher."
                                )
                            else:
                                ff.action_done(
                                    f"**{res['document_no']}** paid — print voucher for signature."
                                )
                        except Exception as e:
                            st.error(str(e))
                    show_adj = a4.checkbox(
                        "Adjust",
                        key=f"pr_adj_show_{lid}",
                        help="Lower Advance / Loan / Other before paying",
                    )
                    if show_adj:
                        g = float(line.get("gross_salary") or 0)
                        tax = float(line.get("tax_deduction") or 0)
                        eobi = float(line.get("eobi") or 0)
                        ss = float(line.get("social_security") or 0)
                        x1, x2, x3, x4 = st.columns(4)
                        new_adv = x1.number_input(
                            "Advance",
                            min_value=0.0,
                            value=float(line.get("advance_recovery") or 0),
                            step=100.0,
                            key=f"pr_adj_adv_{lid}",
                        )
                        new_loan = x2.number_input(
                            "Loan",
                            min_value=0.0,
                            value=float(line.get("loan_recovery") or 0),
                            step=100.0,
                            key=f"pr_adj_loan_{lid}",
                        )
                        new_other = x3.number_input(
                            "Other ded.",
                            min_value=0.0,
                            value=float(line.get("other_deductions") or 0),
                            step=100.0,
                            key=f"pr_adj_oth_{lid}",
                        )
                        preview_net = round(
                            g - tax - eobi - ss - float(new_adv) - float(new_loan) - float(new_other),
                            2,
                        )
                        x4.metric("Net after adjust", fmt(preview_net))
                        if st.button(
                            "Save adjust (GL)",
                            key=f"pr_adj_save_{lid}",
                            type="secondary",
                        ):
                            try:
                                res = db.adjust_unpaid_payroll_line(
                                    lid,
                                    {
                                        "advance_recovery": new_adv,
                                        "loan_recovery": new_loan,
                                        "other_deductions": new_other,
                                    },
                                    uid(),
                                )
                                if res.get("changed"):
                                    ff.action_done(
                                        f"**{res['employee']}** adjusted — "
                                        f"Net {fmt(res.get('old_net'))} → **{fmt(res['net_salary'])}**. "
                                        f"Now click **Pay & voucher**."
                                    )
                                else:
                                    st.info("No change in deductions.")
                            except Exception as e:
                                st.error(str(e))
                else:
                    a2.caption("No net pay")
                    if a3.button("Mark settled (nil)", key=f"pr_nil_{lid}"):
                        try:
                            db.settle_payroll_line_adjustment(
                                lid, uid(), note="Nil net — no cash", payment_date=str(pay_date),
                            )
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))


def page_payroll():
    from html import escape

    require_hr("view")
    _ensure_hr_schema()
    peek = st.session_state.get("hr_pay_tab") or "Payroll Runs"
    std_page_header(
        "Payroll",
        title="Payroll Processing",
        status="register" if peek == "Payroll Runs" else None,
        status_kind="shell" if peek == "Payroll Runs" else "invoice",
    )
    tab = sticky_page_tabs(
        [
            "Payroll Runs",
            "Generate Payroll",
            "Process / Pay",
            "Edit Lines",
            "Single employee pay",
            "Salary Slips",
        ],
        "hr_pay_tab",
    )
    # Working month lock — visible on all payroll tabs when any runs exist
    _all_pay_runs = db.get_payroll_runs() or []
    if _all_pay_runs:
        _render_working_salary_month_bar(_all_pay_runs)

    if tab == "Payroll Runs":
        runs = _all_pay_runs
        if not runs:
            st.markdown(
                '<div class="erp-empty-state"><p>No payroll runs yet.</p></div>',
                unsafe_allow_html=True,
            )
            if st.button("Generate Payroll", type="primary", key="pay_empty_cta"):
                st.session_state["hr_pay_tab"] = "Generate Payroll"
                st.rerun()
            return

        years = sorted({int(r.get("payroll_year") or 0) for r in runs if r.get("payroll_year")}, reverse=True)
        f1, f2, f3 = st.columns([1.1, 1.2, 2.0])
        year_opts = ["All years"] + [str(y) for y in years]
        year_lbl = f1.selectbox("Year", year_opts, key="hr_pay_year_filter")
        status_lbl = f2.selectbox(
            "Status",
            ["All", "Draft", "Approved", "Posted", "Paid"],
            key="hr_pay_status_filter",
        )
        search = f3.text_input(
            "Search",
            placeholder="Document / notes…",
            key="hr_pay_search",
        )

        view_rows = _payroll_runs_view(runs)
        if year_lbl != "All years":
            y = int(year_lbl)
            view_rows = [r for r in view_rows if r.get("_year") == y]
        if status_lbl != "All":
            want = status_lbl.lower()
            view_rows = [r for r in view_rows if r.get("_status") == want]
        q = (search or "").strip().lower()
        if q:
            view_rows = [
                r for r in view_rows
                if q in (r.get("Document") or "").lower()
                or q in (r.get("Notes") or "").lower()
                or q in (r.get("Period") or "").lower()
                or q in (r.get("Status") or "").lower()
            ]

        draft_n = sum(1 for r in view_rows if r.get("_status") == "draft")
        appr_n = sum(1 for r in view_rows if r.get("_status") == "approved")
        posted_n = sum(1 for r in view_rows if r.get("_status") == "posted")
        paid_n = sum(1 for r in view_rows if r.get("_status") == "paid")
        tot_gross = sum(float(r.get("Gross") or 0) for r in view_rows)
        tot_ded = sum(float(r.get("Deductions") or 0) for r in view_rows)
        tot_net = sum(float(r.get("Net") or 0) for r in view_rows)

        k1, k2, k3, k4, k5 = st.columns(5, gap="small")
        k1.markdown(
            f"<div class='txn-kpi-card'><p class='txn-kpi'>Runs</p>"
            f"<p class='txn-kpi-val'>{len(view_rows):,}</p></div>",
            unsafe_allow_html=True,
        )
        k2.markdown(
            f"<div class='txn-kpi-card'><p class='txn-kpi'>Draft / Approved</p>"
            f"<p class='txn-kpi-val'>{draft_n + appr_n:,}</p></div>",
            unsafe_allow_html=True,
        )
        k3.markdown(
            f"<div class='txn-kpi-card'><p class='txn-kpi'>Posted</p>"
            f"<p class='txn-kpi-val'>{posted_n:,}</p></div>",
            unsafe_allow_html=True,
        )
        k4.markdown(
            f"<div class='txn-kpi-card'><p class='txn-kpi'>Paid</p>"
            f"<p class='txn-kpi-val'>{paid_n:,}</p></div>",
            unsafe_allow_html=True,
        )
        k5.markdown(
            f"<div class='txn-kpi-card'><p class='txn-kpi'>Net (filtered)</p>"
            f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_net))}</p></div>",
            unsafe_allow_html=True,
        )

        if not view_rows:
            st.info("No payroll runs match these filters.")
            return

        from erp_ui.list_paging import page_slice
        page = page_slice(view_rows, "hr_pay_runs_pg", default_size=40)
        show_cols = ["Document", "Period", "Run Date", "Status", "Gross", "Deductions", "Net", "Notes"]
        ths = "".join(f"<th>{escape(h)}</th>" for h in show_cols)
        body = []
        for r in page:
            body.append(
                "<tr>"
                f"<td><strong>{escape(str(r.get('Document') or '—'))}</strong></td>"
                f"<td>{escape(str(r.get('Period') or '—'))}</td>"
                f"<td>{escape(str(r.get('Run Date') or '—'))}</td>"
                f"<td class='txn-status-cell'>{_payroll_status_badge(r.get('Status'))}</td>"
                f"<td style='text-align:right'>{escape(fmt(r.get('Gross')))}</td>"
                f"<td style='text-align:right'>{escape(fmt(r.get('Deductions')))}</td>"
                f"<td style='text-align:right'><strong>{escape(fmt(r.get('Net')))}</strong></td>"
                f"<td>{escape(str(r.get('Notes') or '—'))}</td>"
                "</tr>"
            )
        st.markdown(
            '<div class="txn-reg-wrap"><table class="txn-reg-table">'
            f"<thead><tr>{ths}</tr></thead><tbody>{''.join(body)}</tbody>"
            "</table></div>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"Filtered totals — Gross {fmt(tot_gross)} · Deductions {fmt(tot_ded)} · Net {fmt(tot_net)}"
        )

        export_cols = ["Document", "Period", "Run Date", "Status", "Gross", "Deductions", "Net", "Notes"]
        export_df(
            pd.DataFrame([{c: r.get(c) for c in export_cols} for r in view_rows]),
            "payroll_register",
            title="Payroll Register",
        )
    elif tab == "Generate Payroll":
        if db.user_can_hr(st.session_state.user, "add"):
            st.caption(
                "Create one salary run for a calendar month. "
                "OT hours from attendance → **Overtime** = Basic ÷ month days ÷ 6 × hours. "
                "**Advance Rec.** / **Loan Rec.** are separate. "
                "Edit lines or OT on **Edit Lines**."
            )
            c1, c2, c3 = st.columns([1, 1, 1.4])
            month = c1.number_input("Month", 1, 12, date.today().month, key="pay_gen_month")
            year = c2.number_input("Year", 2020, 2035, date.today().year, key="pay_gen_year")
            c3.markdown(
                f"<div class='txn-kpi-card' style='margin-top:1.55rem'><p class='txn-kpi'>Period</p>"
                f"<p class='txn-kpi-val' style='font-size:1.15rem'>"
                f"{escape(_payroll_period_label(month, year))}</p></div>",
                unsafe_allow_html=True,
            )
            existing = db.get_payroll_for_period(int(month), int(year))
            if existing:
                st.warning(
                    f"Payroll already exists for **{_payroll_period_label(month, year)}**: "
                    f"**{existing['document_no']}** ({(existing.get('status') or '').upper()}). "
                    "Use **Add missing active employees** for new joiners, or rollback below to regenerate."
                )
                miss_info = None
                try:
                    miss_info = db.list_missing_active_employees_for_payroll(existing["id"])
                except Exception:
                    miss_info = None
                miss_n = len((miss_info or {}).get("missing") or [])
                if (existing.get("status") or "").lower() == "draft" and db.user_can_hr(
                    st.session_state.user, "add"
                ):
                    if miss_n:
                        names = ", ".join(
                            f"{m.get('code')} {m.get('full_name')}"
                            for m in (miss_info.get("missing") or [])[:8]
                        )
                        more = f" (+{miss_n - 8} more)" if miss_n > 8 else ""
                        st.info(
                            f"**{miss_n}** active employee(s) not on this run yet: {names}{more}."
                        )
                        if st.button(
                            f"Add missing active employees ({miss_n})",
                            type="primary",
                            key="pay_gen_add_missing",
                        ):
                            try:
                                res = db.add_missing_employees_to_payroll(
                                    existing["id"], uid()
                                )
                                sample = ", ".join(
                                    f"{e.get('code')} {e.get('name')}"
                                    for e in (res.get("employees") or [])[:6]
                                )
                                more_a = (
                                    f" (+{res['added'] - 6} more)"
                                    if res.get("added", 0) > 6 else ""
                                )
                                ff.action_done(
                                    f"Added **{res.get('added', 0)}** employee(s) to "
                                    f"**{res.get('document_no')}**: {sample}{more_a}. "
                                    "Open **Edit Lines** or **Single employee pay**."
                                )
                            except Exception as e:
                                st.error(str(e))
                    else:
                        st.caption("All active employees are already on this payroll run.")
                can_rb_gen = (
                    db.user_can_hr(st.session_state.user, "delete")
                    or db.user_can_hr(st.session_state.user, "add")
                )
                if can_rb_gen:
                    gen_reason = st.text_input(
                        "Rollback reason",
                        key="pay_gen_rb_reason",
                        placeholder="Required to remove this payroll run",
                    )
                    if st.button("Rollback generated payroll", type="secondary", key="pay_gen_rb"):
                        try:
                            db.rollback_generated_payroll(existing["id"], uid(), gen_reason)
                            ff.action_done(f"Removed **{existing['document_no']}**. "
                                "Advance/loan recoveries restored. You can generate payroll again.")
                        except Exception as e:
                            st.error(str(e))
            if st.button("Generate Monthly Payroll", type="primary"):
                try:
                    pid = db.generate_payroll(int(month), int(year), uid())
                    ff.action_done(f"Payroll generated (ID {pid}).")
                except Exception as e:
                    st.error(str(e))
        elif db.user_can_hr(st.session_state.user, "view"):
            st.info("You need HR add permission to generate payroll.")
    elif tab == "Process / Pay":
        runs = [r for r in (db.get_payroll_runs() or []) if r["status"] in ("draft", "approved", "posted", "paid", "closed")]
        runs, locked_ym = _filter_runs_by_working_month(runs)
        if locked_ym and not runs:
            st.warning(
                f"No payroll run for locked month **{_ym_period_label(locked_ym)}**. "
                "Clear the lock or generate that month’s payroll."
            )
        elif not runs:
            st.info("No payroll runs to process.")
        else:
            runs_sorted = sorted(
                runs,
                key=lambda r: (int(r.get("payroll_year") or 0), int(r.get("payroll_month") or 0), int(r.get("id") or 0)),
                reverse=True,
            )

            def _proc_lbl(r):
                return (
                    f"{r['document_no']} — {_payroll_period_label(r['payroll_month'], r['payroll_year'])} "
                    f"[{(r.get('status') or '').upper()}]"
                )

            _sync_payroll_run_select_key("hr_pay_process_sel", runs_sorted, _proc_lbl)
            sel = st.selectbox(
                "Payroll run",
                [_proc_lbl(r) for r in runs_sorted],
                key="hr_pay_process_sel",
            )
            pid = next(r["id"] for r in runs_sorted if r["document_no"] in sel)
            pr = db.get_payroll_run(pid)
            if not pr or not pr.get("lines"):
                st.warning("No payroll lines found for this run.")
            else:
                period = _payroll_period_label(pr["payroll_month"], pr["payroll_year"])
                status_u = (pr.get("status") or "").upper()
                paid_n = sum(1 for l in pr["lines"] if l.get("paid_status") == "paid")
                adv_sum = sum(float(l.get("advance_recovery") or 0) for l in pr["lines"])
                loan_sum = sum(float(l.get("loan_recovery") or 0) for l in pr["lines"])
                st.markdown(
                    f"**{escape(pr['document_no'])}** · {escape(period)} · "
                    f"{_payroll_status_badge(pr.get('status'))} · "
                    f"Paid {paid_n}/{len(pr['lines'])}",
                    unsafe_allow_html=True,
                )
                steps = ["draft", "approved", "posted", "paid", "closed"]
                st.progress((steps.index(pr["status"]) + 1) / len(steps) if pr["status"] in steps else 0.2)

                m1, m2, m3, m4, m5, m6 = st.columns(6, gap="small")
                m1.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Gross</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(pr['total_gross']))}</p></div>",
                    unsafe_allow_html=True,
                )
                m2.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Advance Rec.</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(adv_sum))}</p></div>",
                    unsafe_allow_html=True,
                )
                m3.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Loan Rec.</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(loan_sum))}</p></div>",
                    unsafe_allow_html=True,
                )
                m4.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>All Deductions</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(pr['total_deductions']))}</p></div>",
                    unsafe_allow_html=True,
                )
                m5.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Net</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(pr['total_net']))}</p></div>",
                    unsafe_allow_html=True,
                )
                m6.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Staff</p>"
                    f"<p class='txn-kpi-val'>{len(pr['lines']):,}</p></div>",
                    unsafe_allow_html=True,
                )
                st.caption(
                    "Advance Rec. and Loan Rec. are separate recoveries (from HR → Advance / Loan). "
                    "All Deductions also includes tax / EOBI / SS / other."
                )

                st.markdown("##### Workflow")
                st.caption(
                    "Prefer **Edit Lines → Post & voucher** per employee (no whole-sheet rollback). "
                    "Or **Post to GL** for remaining unpaid, then Pay Desk. "
                    "Each pay prints a cash voucher for signature."
                )
                c1, c2, c3 = st.columns(3)
                if pr["status"] == "draft" and db.user_can_hr(st.session_state.user, "approve"):
                    if c1.button("Approve Payroll", type="primary", key=f"pr_approve_{pid}"):
                        try:
                            db.approve_payroll(pid, uid())
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))
                    st.caption("Need amount changes first? Open **Edit Lines** (draft only).")
                if pr["status"] == "approved" and db.user_can_hr(st.session_state.user, "approve"):
                    if c1.button("Unapprove → Edit", key=f"unapprove_pr_{pid}"):
                        try:
                            db.unapprove_payroll(pid, uid())
                            ff.action_done("Returned to draft. Open **Edit Lines** to modify payroll.")
                        except Exception as e:
                            st.error(str(e))
                if pr["status"] in ("draft", "approved") and db.user_can_hr(st.session_state.user, "post"):
                    if c2.button("Post to GL", type="primary", key=f"pr_post_{pid}"):
                        try:
                            db.post_payroll_gl(pid, uid())
                            ff.action_done("Posted to general ledger.")
                        except Exception as e:
                            st.error(str(e))
                if db.payroll_gl_posted(pid):
                    st.caption(f"GL accrual posted — ref: payroll / {pr['document_no']}")

                st.markdown("##### Salary sheet")
                st.caption(
                    "**Allowances** = fixed housing + transport + medical + other from salary structure "
                    "(not extra pay). **Overtime** = Basic ÷ days in month (28/29/30/31) ÷ 6 × OT hours. "
                    "Gross = Basic + Allowances + Overtime + Bonus. Advance / Loan Rec. are recoveries."
                )
                render_dataframe_html_table(_payroll_lines_df(pr["lines"]))
                with st.expander("Full breakdown (Tax / EOBI / SS / attendance)", expanded=False):
                    render_dataframe_html_table(_payroll_lines_detail_df(pr["lines"]))
                export_df(
                    _payroll_lines_detail_df(pr["lines"]),
                    f"payroll_lines_{pr['document_no']}",
                    title=f"Payroll Lines {pr['document_no']}",
                )

                st.divider()
                _render_employee_cash_payments(pid, pr)

                if pr["status"] in ("draft", "posted", "paid") and db.user_can_hr(st.session_state.user, "post"):
                    st.divider()
                    with st.expander("Rollback posted GL / payments", expanded=False):
                        rb_reason = st.text_input(
                            "Reason (required)",
                            key=f"pr_rb_reason_{pid}",
                            placeholder="e.g. Wrong amounts — re-post after correction",
                        )
                        rb_label = (
                            "Rollback payment & GL voucher"
                            if pr["status"] == "paid"
                            else "Rollback GL voucher"
                        )
                        if st.button(rb_label, type="secondary", key=f"pr_rb_{pid}"):
                            try:
                                db.rollback_payroll_gl(pid, uid(), rb_reason)
                                ff.action_done(
                                    "Payroll GL reversed. Status is **approved** — unapprove to edit lines, "
                                    "then post again when ready."
                                )
                            except Exception as e:
                                st.error(str(e))

                can_rb_gen = (
                    db.user_can_hr(st.session_state.user, "delete")
                    or db.user_can_hr(st.session_state.user, "add")
                )
                if can_rb_gen:
                    with st.expander("Delete generated payroll (full rollback)", expanded=False):
                        st.caption(
                            "Removes this payroll completely (lines, GL vouchers, advance/loan recoveries). "
                            f"Then regenerate for **{period}** on **Generate Payroll**."
                        )
                        del_reason = st.text_input(
                            "Delete reason (required)",
                            key=f"pr_del_reason_{pid}",
                            placeholder="e.g. Wrong month generated — regenerate",
                        )
                        if st.button("Rollback generated payroll", type="secondary", key=f"pr_del_{pid}"):
                            try:
                                doc = pr["document_no"]
                                db.rollback_generated_payroll(pid, uid(), del_reason)
                                ff.action_done(
                                    f"Deleted **{doc}** ({period}). GL reversed if posted. "
                                    "Open **Generate Payroll** to create a new run."
                                )
                            except Exception as e:
                                st.error(str(e))
    elif tab == "Edit Lines":
        runs = [r for r in db.get_payroll_runs() if r["status"] == "draft"]
        runs, locked_ym = _filter_runs_by_working_month(runs)
        if locked_ym and not runs:
            st.warning(
                f"No draft payroll for locked month **{_ym_period_label(locked_ym)}**. "
                "Clear the lock, unapprove that month, or generate it."
            )
        elif not runs:
            st.info(
                "No draft payroll to edit. **Unapprove** an approved payroll on **Process / Pay**, "
                "or generate a new payroll run."
            )
        elif not db.user_can_hr(st.session_state.user, "edit"):
            st.info("You need HR edit permission to modify payroll lines.")
        else:
            def _edit_lbl(r):
                return (
                    f"{r['document_no']} — {_payroll_period_label(r['payroll_month'], r['payroll_year'])}"
                )

            _sync_payroll_run_select_key("pr_edit_run", runs, _edit_lbl)
            sel = st.selectbox(
                "Draft Payroll",
                [_edit_lbl(r) for r in runs],
                key="pr_edit_run",
            )
            pid = next(r["id"] for r in runs if r["document_no"] in sel)
            pr = db.get_payroll_run(pid)
            if not pr or not pr.get("lines"):
                st.warning("No payroll lines found.")
            else:
                from html import escape

                py = int(pr.get("payroll_year") or 0)
                pm = int(pr.get("payroll_month") or 0)
                mdays = db.days_in_month(py, pm) if py and pm else 30
                period_lbl = _payroll_period_label(pm, py)

                st.markdown(
                    f"<div style='display:flex;flex-wrap:wrap;gap:12px 28px;align-items:baseline;"
                    f"margin:0 0 10px 0;padding:12px 16px;background:#f8fafc;"
                    f"border:1px solid #e2e8f0;border-radius:10px'>"
                    f"<div><div style='font-size:0.7rem;text-transform:uppercase;letter-spacing:0.05em;"
                    f"color:#64748b'>Period</div>"
                    f"<div style='font-size:1.15rem;font-weight:700;color:#0f172a'>"
                    f"{escape(period_lbl)}</div></div>"
                    f"<div style='color:#64748b;font-size:0.9rem;max-width:48rem'>"
                    f"Edit amounts → <b>Save</b> → use the <b>payment desk</b> under each department "
                    f"to post one employee (cash/bank voucher, no whole-sheet Post). "
                    f"OT = Basic ÷ {mdays} ÷ 6 × hours. "
                    f"Lower Loan/Advance for partial recovery.</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    """
                    <style>
                    div[class*="st-key-pr_tab_editor_"] [data-testid="stDataFrame"]
                      [role="row"]:nth-child(even) [role="gridcell"] {
                      background-color: #e8eef5 !important;
                    }
                    div[class*="st-key-pr_tab_editor_"] [data-testid="stDataFrame"]
                      [role="row"]:nth-child(odd) [role="gridcell"] {
                      background-color: #ffffff !important;
                    }
                    div[class*="st-key-pr_tab_editor_"] [data-testid="stDataFrame"] {
                      font-size: 0.78rem !important;
                    }
                    div[class*="st-key-pr_tab_editor_"] [data-testid="stDataFrame"]
                      [role="columnheader"],
                    div[class*="st-key-pr_tab_editor_"] [data-testid="stDataFrame"]
                      [role="gridcell"] {
                      padding-left: 4px !important;
                      padding-right: 4px !important;
                    }
                    </style>
                    """,
                    unsafe_allow_html=True,
                )

                if pr.get("status") == "draft":
                    b1, b2, b3, b4 = st.columns(4)
                    if b1.button(
                        "Recalc OT from hours",
                        key=f"pr_ot_from_hrs_{pid}",
                        help="Overtime pay = Basic / month days / 6 × OT Hrs",
                        use_container_width=True,
                    ):
                        try:
                            n = db.sync_payroll_overtime(pid, mode="from_hours", user_id=uid())
                            ff.action_done(f"Recalculated overtime for **{n}** line(s) from OT hours.")
                        except Exception as e:
                            st.error(str(e))
                    if b2.button(
                        "Refresh Present from attendance",
                        key=f"pr_refresh_att_{pid}",
                        help="Re-pull Present / Absent / OT from saved attendance only. "
                             "Holidays count as Present only if the employee has at least one work day.",
                        use_container_width=True,
                    ):
                        try:
                            res = db.refresh_payroll_attendance_days(pid, user_id=uid())
                            # Remount single-employee pay fields from refreshed DB values
                            att_form_prefixes = (
                                f"pr_sep_basic_{pid}",
                                f"pr_sep_allw_{pid}",
                                f"pr_sep_ot_{pid}",
                                f"pr_sep_bonus_{pid}",
                                f"pr_sep_adv_{pid}",
                                f"pr_sep_loan_{pid}",
                                f"pr_sep_other_{pid}",
                                f"pr_sep_dp_{pid}",
                                f"pr_sep_da_{pid}",
                                f"pr_sep_oth_{pid}",
                                f"pr_sep_derive_{pid}",
                            )
                            if isinstance(res, dict):
                                n = res.get("updated", 0)
                                miss = int(res.get("no_attendance") or 0)
                                names = res.get("no_attendance_names") or []
                                msg = f"Refreshed attendance for **{n}** line(s)."
                                if miss:
                                    sample = ", ".join(names[:8])
                                    more = f" (+{miss - 8} more)" if miss > 8 else ""
                                    msg += (
                                        f" **{miss}** staff have **no saved attendance** "
                                        f"in this period (Present=0): {sample}{more}. "
                                        "Open **HR → Attendance → Employee Wise**, then **Save period**."
                                    )
                                skipped = int(res.get("date_skipped_with_att") or 0)
                                if skipped:
                                    sn = ", ".join(res.get("date_skipped_with_att_names") or [])
                                    msg += (
                                        f" **{skipped}** had attendance but joining/leaving "
                                        f"outside this month — pulled marks anyway: {sn}. "
                                        "Fix **Joining Date** on the employee master if wrong."
                                    )
                                ff.action_done(msg, prefixes=att_form_prefixes)
                            else:
                                ff.action_done(
                                    f"Refreshed attendance for **{res}** line(s).",
                                    prefixes=att_form_prefixes,
                                )
                        except Exception as e:
                            st.error(str(e))
                    if b3.button(
                        "Fill hours from OT amount",
                        key=f"pr_ot_from_amt_{pid}",
                        help="For prior months already paid: reverse-calc OT hours from Overtime amount",
                        use_container_width=True,
                    ):
                        try:
                            n = db.sync_payroll_overtime(pid, mode="from_amount", user_id=uid())
                            ff.action_done(f"Filled OT hours for **{n}** line(s) from overtime amounts.")
                        except Exception as e:
                            st.error(str(e))
                    miss_n = 0
                    try:
                        miss_n = len(
                            (db.list_missing_active_employees_for_payroll(pid).get("missing") or [])
                        )
                    except Exception:
                        miss_n = 0
                    if b4.button(
                        f"Add missing employees ({miss_n})",
                        key=f"pr_add_missing_{pid}",
                        help="Append active employees who joined after this payroll was generated. "
                             "Draft only; existing lines unchanged.",
                        use_container_width=True,
                        disabled=miss_n == 0,
                    ):
                        try:
                            res = db.add_missing_employees_to_payroll(pid, uid())
                            sample = ", ".join(
                                f"{e.get('code')} {e.get('name')}"
                                for e in (res.get("employees") or [])[:6]
                            )
                            more_a = (
                                f" (+{res['added'] - 6} more)"
                                if res.get("added", 0) > 6 else ""
                            )
                            ff.action_done(
                                f"Added **{res.get('added', 0)}** employee(s): {sample}{more_a}."
                            )
                        except Exception as e:
                            st.error(str(e))
                    salary_drift_n = 0
                    try:
                        salary_drift_n = len(
                            (db.list_payroll_salary_drifts(pid).get("drifts") or [])
                        )
                    except Exception:
                        salary_drift_n = 0
                    la1, la2 = st.columns(2)
                    if la1.button(
                        "Reset Loan/Advance to monthly installments",
                        key=f"pr_refresh_loan_adv_{pid}",
                        help="Undo full-balance recoveries on this draft and re-apply one installment "
                             "per loan/advance (from HR → Employee Loans / Advances).",
                        type="primary",
                        use_container_width=True,
                    ):
                        try:
                            n = db.refresh_payroll_loan_advance_recoveries(pid, user_id=uid())
                            ff.action_done(
                                f"Reset loan/advance recoveries for **{n}** line(s) to "
                                "**one installment this month**. Edit Loan/Advance lower if needed, then Save."
                            )
                        except Exception as e:
                            st.error(str(e))
                    salary_btn_label = (
                        f"Sync salaries from employee master ({salary_drift_n})"
                        if salary_drift_n
                        else "Sync salaries from employee master"
                    )
                    if la2.button(
                        salary_btn_label,
                        key=f"pr_sync_salaries_{pid}",
                        help="Pull latest Basic / Allowances from HR → Employees (Edit) onto unpaid "
                             "lines. Recalculates OT and absent deduction. Paid employees are skipped.",
                        type="primary" if salary_drift_n else "secondary",
                        use_container_width=True,
                        disabled=salary_drift_n == 0,
                    ):
                        try:
                            res = db.refresh_payroll_salaries(pid, user_id=uid())
                            n = int(res.get("updated") or 0)
                            names = []
                            for e in (res.get("employees") or [])[:8]:
                                old_b = e.get("old_basic")
                                new_b = e.get("new_basic")
                                names.append(
                                    f"{e.get('code')} {e.get('name')} "
                                    f"({fmt(old_b)} → {fmt(new_b)})"
                                )
                            sample = ", ".join(names)
                            more = (
                                f" (+{n - 8} more)"
                                if n > 8 else ""
                            )
                            skipped = int(res.get("skipped_paid") or 0)
                            msg = (
                                f"Synced **{n}** salary change(s) from employee master "
                                f"onto this month's payroll: {sample}{more}."
                            )
                            if skipped:
                                msg += f" **{skipped}** already-paid line(s) left unchanged."
                            salary_form_prefixes = (
                                f"pr_sep_basic_{pid}",
                                f"pr_sep_allw_{pid}",
                                f"pr_sep_ot_{pid}",
                                f"pr_sep_bonus_{pid}",
                                f"pr_sep_adv_{pid}",
                                f"pr_sep_loan_{pid}",
                                f"pr_sep_other_{pid}",
                                f"pr_sep_dp_{pid}",
                                f"pr_sep_da_{pid}",
                                f"pr_sep_oth_{pid}",
                                f"pr_sep_derive_{pid}",
                            )
                            _payroll_clear_edit_live_state(pid)
                            ff.action_done(msg, prefixes=salary_form_prefixes)
                        except Exception as e:
                            st.error(str(e))
                    st.caption(
                        "**Loan / Advance columns = this month's deduction only** (installment), "
                        "not the full outstanding. Full balance lives under **HR → Employee Loans**. "
                        "At the counter you can still lower the amount before Pay & voucher. "
                        "**Add missing employees** pulls new Active joiners into this draft. "
                        "**Sync salaries** updates Basic (increase or decrease) after "
                        "**HR → Employees → Edit**, then recalculates OT / absent / net. "
                        "Already-paid employees are skipped. "
                        "**Mid-month joiners:** Present / Absent count from joining date only "
                        "(not the full 28–31 days). Days before join are not marked absent."
                    )
                edit_rows = [_payroll_edit_row(l) for l in pr["lines"]]
                edit_df = pd.DataFrame(edit_rows)
                edit_df = edit_df.sort_values(
                    ["Department", "Employee"], kind="stable"
                ).reset_index(drop=True)

                depts = sorted(edit_df["Department"].unique().tolist())
                tot_gross = float(edit_df["Gross"].sum())
                tot_net = float(edit_df["Net"].sum())
                tot_adv = float(edit_df["Advance"].sum())
                tot_loan = float(edit_df["Loan"].sum())
                tot_absent = float(edit_df["Absent Ded."].sum()) if "Absent Ded." in edit_df.columns else 0.0
                tot_ded = float(edit_df["Total Ded."].sum()) if "Total Ded." in edit_df.columns else 0.0

                # Payment status from live DB lines (authoritative paid_status)
                lines_all = list(pr.get("lines") or [])
                paid_lines = [l for l in lines_all if (l.get("paid_status") or "") == "paid"]
                unpaid_lines = [l for l in lines_all if (l.get("paid_status") or "") != "paid"]
                unpaid_ready = [
                    l for l in unpaid_lines if float(l.get("net_salary") or 0) > 0.009
                ]
                unpaid_nil = [
                    l for l in unpaid_lines if float(l.get("net_salary") or 0) <= 0.009
                ]
                n_staff = len(lines_all)
                n_paid = len(paid_lines)
                n_ready = len(unpaid_ready)
                n_nil = len(unpaid_nil)
                paid_net = sum(float(l.get("net_salary") or 0) for l in paid_lines)
                remain_net = sum(float(l.get("net_salary") or 0) for l in unpaid_ready)
                pct_paid = round(100.0 * n_paid / n_staff, 1) if n_staff else 0.0
                pct_cash = (
                    round(100.0 * paid_net / (paid_net + remain_net), 1)
                    if (paid_net + remain_net) > 0.009
                    else (100.0 if n_paid and not n_ready else 0.0)
                )

                st.markdown(
                    "<div style='font-size:0.72rem;font-weight:700;text-transform:uppercase;"
                    "letter-spacing:0.05em;color:#64748b;margin:4px 0 6px 0'>"
                    "Payroll payment overview</div>",
                    unsafe_allow_html=True,
                )
                k1, k2, k3, k4, k5, k6 = st.columns(6, gap="small")
                k1.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Staff</p>"
                    f"<p class='txn-kpi-val'>{n_staff:,}</p>"
                    f"<p style='margin:2px 0 0;font-size:0.7rem;color:#94a3b8'>"
                    f"{len(depts)} departments</p></div>",
                    unsafe_allow_html=True,
                )
                k2.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Paid</p>"
                    f"<p class='txn-kpi-val' style='color:#047857'>{n_paid:,}</p>"
                    f"<p style='margin:2px 0 0;font-size:0.7rem;color:#94a3b8'>"
                    f"{escape(fmt(paid_net))} paid</p></div>",
                    unsafe_allow_html=True,
                )
                k3.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Unpaid (ready)</p>"
                    f"<p class='txn-kpi-val' style='color:#b91c1c'>{n_ready:,}</p>"
                    f"<p style='margin:2px 0 0;font-size:0.7rem;color:#94a3b8'>"
                    f"Cash still due</p></div>",
                    unsafe_allow_html=True,
                )
                k4.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Remaining net</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem;color:#b91c1c'>"
                    f"{escape(fmt(remain_net))}</p>"
                    f"<p style='margin:2px 0 0;font-size:0.7rem;color:#94a3b8'>"
                    f"To pay this month</p></div>",
                    unsafe_allow_html=True,
                )
                k5.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Nil / blocked</p>"
                    f"<p class='txn-kpi-val'>{n_nil:,}</p>"
                    f"<p style='margin:2px 0 0;font-size:0.7rem;color:#94a3b8'>"
                    f"Net ≤ 0 — fix Advance/Loan</p></div>",
                    unsafe_allow_html=True,
                )
                k6.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Progress</p>"
                    f"<p class='txn-kpi-val'>{pct_paid:.0f}%</p>"
                    f"<p style='margin:2px 0 0;font-size:0.7rem;color:#94a3b8'>"
                    f"Staff paid · {pct_cash:.0f}% of cash</p></div>",
                    unsafe_allow_html=True,
                )

                s1, s2, s3, s4, s5, s6 = st.columns(6, gap="small")
                s1.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Gross</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_gross))}</p></div>",
                    unsafe_allow_html=True,
                )
                s2.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Total deductions</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_ded))}</p></div>",
                    unsafe_allow_html=True,
                )
                s3.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Advance (month)</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_adv))}</p></div>",
                    unsafe_allow_html=True,
                )
                s4.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Loan (month)</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_loan))}</p></div>",
                    unsafe_allow_html=True,
                )
                s5.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Absent / LWP</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_absent))}</p></div>",
                    unsafe_allow_html=True,
                )
                s6.markdown(
                    f"<div class='txn-kpi-card'><p class='txn-kpi'>Sheet net</p>"
                    f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(tot_net))}</p></div>",
                    unsafe_allow_html=True,
                )

                # Department-wise pay status for decision making
                dept_rows = []
                for dept in depts:
                    d_lines = [
                        l for l in lines_all
                        if ((l.get("department_name") or "").strip() or "Unassigned") == dept
                    ]
                    d_paid = [l for l in d_lines if (l.get("paid_status") or "") == "paid"]
                    d_ready = [
                        l for l in d_lines
                        if (l.get("paid_status") or "") != "paid"
                        and float(l.get("net_salary") or 0) > 0.009
                    ]
                    d_nil = [
                        l for l in d_lines
                        if (l.get("paid_status") or "") != "paid"
                        and float(l.get("net_salary") or 0) <= 0.009
                    ]
                    d_gross = sum(float(l.get("gross_salary") or 0) for l in d_lines)
                    d_net = sum(float(l.get("net_salary") or 0) for l in d_lines)
                    d_paid_net = sum(float(l.get("net_salary") or 0) for l in d_paid)
                    d_remain = sum(float(l.get("net_salary") or 0) for l in d_ready)
                    if len(d_paid) == len(d_lines) and d_lines:
                        status = "ALL PAID"
                    elif not d_paid and d_ready:
                        status = "NOT STARTED"
                    elif d_ready:
                        status = "IN PROGRESS"
                    elif d_nil and not d_ready:
                        status = "NIL ONLY"
                    else:
                        status = "—"
                    dept_rows.append({
                        "Department": dept,
                        "Staff": len(d_lines),
                        "Paid": len(d_paid),
                        "Unpaid": len(d_ready),
                        "Nil": len(d_nil),
                        "Gross": d_gross,
                        "Sheet net": d_net,
                        "Paid net": d_paid_net,
                        "Remaining": d_remain,
                        "Status": status,
                    })
                if dept_rows:
                    with st.expander(
                        f"Department pay status — remaining cash {fmt(remain_net)} "
                        f"· {n_ready} unpaid ready · {n_paid}/{n_staff} paid",
                        expanded=True,
                    ):
                        st.caption(
                            "**Remaining** = unpaid staff with net > 0 (cash still to issue). "
                            "**Nil** = unpaid with net ≤ 0 (lower Advance/Loan or skip). "
                            "Use each department desk below, or **Single employee pay**."
                        )
                        dept_df = pd.DataFrame(dept_rows)[
                            [
                                "Department",
                                "Staff",
                                "Paid",
                                "Unpaid",
                                "Nil",
                                "Remaining",
                                "Status",
                            ]
                        ]
                        st.dataframe(
                            dept_df,
                            use_container_width=True,
                            hide_index=True,
                            column_config={
                                "Department": st.column_config.TextColumn("Dept", width="small"),
                                "Staff": st.column_config.NumberColumn(width="small"),
                                "Paid": st.column_config.NumberColumn(width="small"),
                                "Unpaid": st.column_config.NumberColumn(width="small"),
                                "Nil": st.column_config.NumberColumn(width="small"),
                                "Remaining": st.column_config.NumberColumn(
                                    "Remaining", format="%.2f", width="small",
                                ),
                                "Status": st.column_config.TextColumn(width="small"),
                            },
                        )
                        if n_ready == 0 and n_nil == 0 and n_paid == n_staff and n_staff:
                            st.success(
                                f"All **{n_staff}** salaries paid "
                                f"({fmt(paid_net)}). Sheet can be closed on **Process / Pay**."
                            )
                        elif n_ready:
                            st.info(
                                f"**{n_ready}** salary(ies) still due — "
                                f"**{fmt(remain_net)}** cash/bank remaining. "
                                f"{n_nil} nil/blocked · {n_paid} already paid."
                            )


                f1, f2 = st.columns([2, 1])
                dept_filter = f1.selectbox(
                    "Show department",
                    ["All departments"] + depts,
                    key=f"pr_edit_dept_{pid}",
                )
                expand_all = f2.toggle(
                    "Expand all sections",
                    value=True,
                    key=f"pr_edit_expand_{pid}",
                )

                can_post_row = (
                    db.user_can_hr(st.session_state.user, "post")
                    or db.user_can_hr(st.session_state.user, "add")
                )
                pay_date_edit = None
                pmode_edit = "cash"
                bank_id_edit = None
                if can_post_row:
                    st.markdown(
                        "<div class='pr-pay-toolbar'>"
                        "<div class='pr-pay-toolbar-title'>Payment desk</div>"
                        "<div class='pr-pay-toolbar-hint'>"
                        "Save the grid first if you edited amounts. "
                        "Post one employee under each department below, "
                        "or use the <b>Single employee pay</b> tab to edit and pay one person. "
                        "Already-paid staff are marked — the sheet stays draft for the rest."
                        "</div></div>",
                        unsafe_allow_html=True,
                    )
                    pc1, pc2, pc3 = st.columns([1.1, 1.0, 2.2], gap="small")
                    pay_date_edit = pc1.date_input(
                        "Payment date",
                        value=date.today(),
                        key=f"pr_edit_pay_date_v2_{pid}",
                        help="Cash/bank voucher date — defaults to today (not payroll run date).",
                    )
                    pmode_edit = pc2.radio(
                        "Mode", ["cash", "bank"], horizontal=True, key=f"pr_edit_pay_mode_{pid}",
                    )
                    if pmode_edit == "cash" and db.is_cash_day_closed(str(pay_date_edit)):
                        st.warning(
                            f"Cash book for **{pay_date_edit}** is closed — "
                            "change date or reopen in **Finance → Cash Book**."
                        )
                    if pmode_edit == "bank":
                        bank_accts = [
                            a for a in db.get_accounts()
                            if (a.get("account_type") or "").lower() in ("bank", "asset")
                            and str(a.get("code") or "").startswith("11")
                        ] or [a for a in db.get_accounts() if a.get("is_active")]
                        bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
                        if bank_opts:
                            bank_id_edit = bank_opts[
                                pc3.selectbox(
                                    "Bank account", list(bank_opts.keys()),
                                    key=f"pr_edit_bank_{pid}",
                                )
                            ]
                        else:
                            st.warning("Add a bank account in Chart of Accounts first.")

                print_edit_key = f"pr_edit_print_line_{pid}"

                st.markdown(
                    """
<style>
.pr-pay-toolbar {
  margin: 0 0 10px 0;
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}
.pr-pay-toolbar-title {
  font-size: 0.95rem;
  font-weight: 700;
  color: #0f172a;
  margin: 0 0 2px 0;
}
.pr-pay-toolbar-hint {
  font-size: 0.8rem;
  color: #64748b;
  line-height: 1.35;
}
.pr-desk {
  margin-top: 10px;
  padding: 12px 14px;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
}
.pr-desk-label {
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
  margin: 0 0 8px 0;
}
.pr-desk-net {
  font-size: 1.05rem;
  font-weight: 700;
  color: #0f172a;
  padding-top: 1.55rem;
}
.pr-desk-meta {
  font-size: 0.78rem;
  color: #64748b;
  margin-top: 6px;
}
</style>
                    """,
                    unsafe_allow_html=True,
                )

                if st.session_state.get(print_edit_key):
                    _print_salary_voucher(st.session_state[print_edit_key], f"pr_edit_v_{pid}")
                    if st.button("Hide voucher preview", key=f"pr_edit_hide_v_{pid}"):
                        st.session_state.pop(print_edit_key, None)
                        st.rerun()

                show_depts = depts if dept_filter == "All departments" else [dept_filter]
                col_cfg = _payroll_edit_column_config()
                edited_by_dept = {}
                need_live_rerun = False

                # Reset live grids when underlying payroll lines change (refresh / reload)
                src_sig = tuple(
                    (
                        int(edit_df.at[i, "line_id"]),
                        bool(edit_df.at[i, "_paid"]) if "_paid" in edit_df.columns else False,
                        str(edit_df.at[i, "_voucher"] or "") if "_voucher" in edit_df.columns else "",
                        round(float(edit_df.at[i, "Basic"] or 0), 2),
                        round(float(edit_df.at[i, "Advance"] or 0), 2),
                        round(float(edit_df.at[i, "Loan"] or 0), 2),
                        round(float(edit_df.at[i, "OT Hrs"] or 0), 2),
                        round(float(edit_df.at[i, "Overtime"] or 0), 2),
                        round(float(edit_df.at[i, "Present"] or 0), 1),
                        round(float(edit_df.at[i, "Net"] or 0), 2),
                    )
                    for i in edit_df.index
                )
                sig_key = f"pr_edit_src_sig_{pid}"
                if st.session_state.get(sig_key) != src_sig:
                    st.session_state[sig_key] = src_sig
                    for k in list(st.session_state.keys()):
                        if str(k).startswith(f"pr_edit_live_{pid}_") or str(k).startswith(
                            f"pr_tab_editor_{pid}_"
                        ):
                            del st.session_state[k]

                for di, dept in enumerate(show_depts):
                    dept_df = edit_df[edit_df["Department"] == dept].copy().reset_index(drop=True)
                    safe_dept = "".join(c if c.isalnum() else "_" for c in str(dept))[:40]
                    live_key = f"pr_edit_live_{pid}_{safe_dept}"
                    line_meta = {
                        int(l["id"]): l for l in (pr.get("lines") or [])
                    }
                    # Remount editor when any paid lock changes so Paid column cannot stay blank
                    paid_fp = sum(
                        1 for _, r in dept_df.iterrows() if bool(r.get("_paid"))
                    )
                    editor_key = f"pr_tab_editor_{pid}_{safe_dept}_p{paid_fp}"

                    if live_key not in st.session_state:
                        st.session_state[live_key] = dept_df.copy()
                    else:
                        live = st.session_state[live_key]
                        if set(live["line_id"].astype(int)) != set(dept_df["line_id"].astype(int)):
                            st.session_state[live_key] = dept_df.copy()
                        else:
                            st.session_state[live_key] = _payroll_overlay_paid_from_db(
                                live, line_meta,
                            )

                    working = _payroll_overlay_paid_from_db(
                        _payroll_recalc_edit_df(
                            st.session_state[live_key], year=py, month=pm,
                        ),
                        line_meta,
                    )
                    n_emp = len(working)
                    d_gross = float(working["Gross"].sum())
                    d_net = float(working["Net"].sum())
                    header = (
                        f"{dept}  ·  {n_emp} staff  ·  Gross {fmt(d_gross)}  ·  Net {fmt(d_net)}"
                    )
                    with st.expander(header, expanded=expand_all or di == 0):
                        ed_height = min(420, 72 + max(n_emp, 1) * 35)
                        edited_raw = st.data_editor(
                            working,
                            column_config=col_cfg,
                            column_order=list(_PAYROLL_EDIT_VISIBLE_COLS),
                            hide_index=True,
                            use_container_width=True,
                            num_rows="fixed",
                            height=ed_height,
                            key=editor_key,
                        )
                        recalc = _payroll_overlay_paid_from_db(
                            _payroll_recalc_edit_df(edited_raw, year=py, month=pm),
                            line_meta,
                        )
                        editable_changed = _payroll_edit_df_changed(
                            working, edited_raw, _PAYROLL_EDIT_CMP_COLS,
                        )
                        derived_stale = _payroll_edit_df_changed(
                            edited_raw, recalc,
                            ("Gross", "Total Ded.", "Net", "Overtime", "Absent Ded."),
                        )
                        st.session_state[live_key] = recalc
                        edited_by_dept[dept] = recalc
                        if editable_changed and derived_stale:
                            if editor_key in st.session_state:
                                del st.session_state[editor_key]
                            need_live_rerun = True

                        # Payment desk under the grid (no side button column)
                        can_desk = can_post_row and (pmode_edit == "cash" or bank_id_edit)
                        if can_desk:
                            unpaid_opts = {}
                            paid_opts = {}
                            for _, r in recalc.iterrows():
                                lid = int(r["line_id"])
                                meta = line_meta.get(lid) or {}
                                code = str(r.get("Code") or meta.get("emp_code") or "")
                                name = str(
                                    r.get("Employee")
                                    or meta.get("employee_name")
                                    or meta.get("full_name")
                                    or f"#{lid}"
                                )
                                label = f"{name} · {code}".strip(" ·")
                                net_v = float(r.get("Net") or meta.get("net_salary") or 0)
                                gross_v = float(r.get("Gross") or meta.get("gross_salary") or 0)
                                is_paid = (
                                    bool(r.get("_paid"))
                                    or (meta.get("paid_status") or "") == "paid"
                                )
                                kind = db.payroll_line_post_kind({
                                    "net_salary": net_v, "gross_salary": gross_v,
                                })
                                if is_paid:
                                    paid_opts[label] = lid
                                elif kind == "pay":
                                    unpaid_opts[f"{label}  —  {fmt(net_v)}"] = {
                                        "id": lid, "net": net_v, "name": name,
                                    }
                                elif kind == "recovery":
                                    unpaid_opts[f"{label}  —  payable 0"] = {
                                        "id": lid, "net": 0.0, "name": name, "recovery": True,
                                    }

                            n_paid = len(paid_opts)
                            n_ready = len(unpaid_opts)
                            n_neg = sum(
                                1 for _, r in recalc.iterrows()
                                if not (
                                    bool(r.get("_paid"))
                                    or ((line_meta.get(int(r["line_id"])) or {}).get("paid_status") or "") == "paid"
                                )
                                and float(r.get("Net") or 0) < -0.009
                            )
                            st.markdown(
                                f"<div class='pr-desk'>"
                                f"<div class='pr-desk-label'>Pay / print — {escape(str(dept))}</div>"
                                f"<div class='pr-desk-meta'>"
                                f"Ready to post: <b>{n_ready}</b> &nbsp;·&nbsp; "
                                f"Already paid: <b>{n_paid}</b>"
                                + (
                                    f" &nbsp;·&nbsp; Negative net: <b>{n_neg}</b> "
                                    f"(deductions higher than salary)"
                                    if n_neg else ""
                                )
                                + f"</div></div>",
                                unsafe_allow_html=True,
                            )

                            if unpaid_opts:
                                d1, d2, d3 = st.columns([3.2, 1.2, 1.4], gap="small")
                                pick = d1.selectbox(
                                    "Employee to post",
                                    list(unpaid_opts.keys()),
                                    key=f"pr_desk_pick_{pid}_{safe_dept}",
                                )
                                sel = unpaid_opts[pick]
                                d2.markdown(
                                    f"<div class='pr-desk-net'>{escape(fmt(sel['net']))}</div>",
                                    unsafe_allow_html=True,
                                )
                                post_lbl = (
                                    "Post payslip"
                                    if sel.get("recovery")
                                    else (
                                        "Post cash voucher"
                                        if pmode_edit == "cash"
                                        else "Post bank voucher"
                                    )
                                )
                                if d3.button(
                                    post_lbl,
                                    type="primary",
                                    key=f"pr_desk_post_{pid}_{safe_dept}",
                                    use_container_width=True,
                                ):
                                    try:
                                        if not sel.get("recovery") and pmode_edit == "bank" and not bank_id_edit:
                                            raise ValueError("Select bank account.")
                                        # Persist live grid amounts first — desk shows grid Net,
                                        # but pay reads the database (unsaved Loan/Advance caused
                                        # a payable that did not match the sheet).
                                        row_live = recalc.loc[
                                            recalc["line_id"].astype(int) == int(sel["id"])
                                        ]
                                        if not row_live.empty:
                                            db.update_payroll_lines_bulk(
                                                [_payroll_edit_row_payload(row_live.iloc[0])],
                                                uid(),
                                            )
                                        res = db.post_and_pay_payroll_line(
                                            int(sel["id"]), uid(), pmode_edit,
                                            str(pay_date_edit), bank_id_edit,
                                        )
                                        st.session_state[print_edit_key] = int(sel["id"])
                                        _payroll_clear_edit_live_state(pid)
                                        if res.get("recoveries_sealed"):
                                            ff.action_done(
                                                f"**{res['document_no']}** — "
                                                f"{res['employee']} posted. "
                                                "Payable is 0 (salary taken by loan or advance). "
                                                "No cash or bank voucher."
                                            )
                                        else:
                                            ff.action_done(
                                                f"**{res['document_no']}** — "
                                                f"{res['employee']} paid. "
                                                "Voucher ready to print. "
                                                "Other employees stay on this draft.",
                                            )
                                    except Exception as e:
                                        st.error(str(e))
                            else:
                                st.caption("All staff in this department are paid, or have no salary to post.")

                            if paid_opts:
                                if _is_admin():
                                    p1, p2, p3 = st.columns([3.2, 1.1, 1.1], gap="small")
                                else:
                                    p1, p2, p3 = st.columns([3.2, 1.1, 1.1], gap="small")
                                paid_pick = p1.selectbox(
                                    "Paid employee (locked)",
                                    list(paid_opts.keys()),
                                    key=f"pr_desk_paid_{pid}_{safe_dept}",
                                )
                                if p2.button(
                                    "Print voucher",
                                    key=f"pr_desk_print_{pid}_{safe_dept}",
                                    use_container_width=True,
                                ):
                                    st.session_state[print_edit_key] = int(paid_opts[paid_pick])
                                    st.rerun()
                                if _is_admin():
                                    if p3.button(
                                        "Admin unlock",
                                        key=f"pr_desk_undo_{pid}_{safe_dept}",
                                        use_container_width=True,
                                        help="Admin only — reverse cash/bank voucher and reopen line for edit.",
                                    ):
                                        try:
                                            db.rollback_payroll_line_payment(
                                                int(paid_opts[paid_pick]),
                                                uid(),
                                                "Admin unlock from Edit Lines",
                                            )
                                            _payroll_clear_edit_live_state(pid)
                                            st.rerun()
                                        except Exception as e:
                                            st.error(str(e))
                                else:
                                    p3.caption("🔒 Admin only")

                if need_live_rerun:
                    st.rerun()

                if edited_by_dept:
                    edited = pd.concat(edited_by_dept.values(), ignore_index=True)
                else:
                    edited = _payroll_recalc_edit_df(edit_df.copy(), year=py, month=pm)

                prev_gross = float(edited["Gross"].sum())
                prev_ded = float(edited["Total Ded."].sum())
                prev_net = float(edited["Net"].sum())
                st.markdown(
                    f"<div style='text-align:right;margin:8px 0 4px;padding:10px 14px;"
                    f"background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px'>"
                    f"<span style='color:#64748b;font-size:0.8rem'>Live totals · "
                    f"{len(edited)} employees in view</span><br>"
                    f"<span style='font-size:1.05rem;font-weight:600;color:#0f172a'>"
                    f"Gross {escape(fmt(prev_gross))} &nbsp;·&nbsp; "
                    f"Deductions {escape(fmt(prev_ded))} &nbsp;·&nbsp; "
                    f"Net {escape(fmt(prev_net))}</span></div>",
                    unsafe_allow_html=True,
                )

                c1, c2 = st.columns([1, 3])
                if c1.button("Save all changes", type="primary", key=f"pr_tab_save_{pid}"):
                    # Compare against full original set; only persist edited departments' rows
                    orig = edit_df.set_index("line_id")
                    cur = edited.set_index("line_id")
                    updates = []
                    for lid in cur.index:
                        if bool(orig.at[lid, "_paid"]) if "_paid" in orig.columns else False:
                            continue
                        changed = False
                        for col in _PAYROLL_EDIT_CMP_COLS:
                            if abs(float(cur.at[lid, col] or 0) - float(orig.at[lid, col] or 0)) > 0.009:
                                changed = True
                                break
                        if not changed:
                            continue
                        updates.append(_payroll_edit_row_payload(cur.loc[lid]))
                    if not updates:
                        st.warning("No changes to save.")
                    else:
                        try:
                            n = db.update_payroll_lines_bulk(updates, uid())
                            ff.action_done(
                                f"Updated **{n}** payroll line(s). "
                                "Where OT Hrs > 0, Overtime was recalculated from the formula. "
                                "Use the **payment desk** under each department to post one employee."
                            )
                        except Exception as e:
                            st.error(str(e))
                c2.caption(
                    "Saves the departments currently shown — choose **All departments** if you edited more than one. "
                    "Paid rows are skipped. When OT Hrs > 0, Overtime recalculates on save."
                )
                with st.expander("Partial loan / advance recovery & GL (how it works)"):
                    st.markdown(
                        """
**Example — Hafiz Zaman wants Loan Rs. 5,000 this month (not full installment)**

1. Change the **Loan** cell to `5000` and click **Save all changes**.
2. Backend updates the loan ledger immediately (draft):
   - This month recovers **Rs. 5,000** only
   - Outstanding increases by the shortfall (full installment − 5,000)
   - Shortfall is added to the **next unpaid installment** → next month’s payroll picks it up
3. **Advance** works the same way if you edit that column.

**GL when you Post payroll** (not on draft save):

| Entry | Account | Dr / Cr |
|---|---|---|
| Gross salary | 6200 Salary expense | Debit |
| Advance recovery | 100180 Advance payments | Credit |
| Loan recovery | 100180 Advance payments (same as advance) | Credit |
| Net pay | 2150 Salary payable | Credit |
| Tax / EOBI / SS | only if amounts &gt; 0 | Credit |

- **No separate loan GL** — loans use **100180** like advances (issue + recovery).
- Draft edits do **not** post GL; posting uses the **saved line amounts** (so 5,000 loan hits 100180, not the full installment).
- **Pay salary** later: Debit 2150 / Credit Cash or Bank for net only (recoveries already cleared receivable).
                        """
                    )

    elif tab == "Single employee pay":
        runs = [r for r in db.get_payroll_runs() if r["status"] == "draft"]
        runs, locked_ym = _filter_runs_by_working_month(runs)
        if locked_ym and not runs:
            st.warning(
                f"No draft payroll for locked month **{_ym_period_label(locked_ym)}**. "
                "Clear the lock, unapprove that month, or generate it."
            )
        elif not runs:
            st.info(
                "No draft payroll. **Unapprove** on **Process / Pay**, or generate a new run. "
                "Department-wise grids stay on **Edit Lines**."
            )
        elif not db.user_can_hr(st.session_state.user, "edit"):
            st.info("You need HR edit permission to modify payroll lines.")
        else:
            def _sep_lbl(r):
                return (
                    f"{r['document_no']} — {_payroll_period_label(r['payroll_month'], r['payroll_year'])}"
                )

            stay_pid = st.session_state.pop("pr_sep_stay_pid", None)
            if stay_pid:
                try:
                    stay_pid = int(stay_pid)
                except (TypeError, ValueError):
                    stay_pid = None
                match = next((r for r in runs if int(r["id"]) == stay_pid), None)
                if match:
                    st.session_state["pr_sep_run"] = _sep_lbl(match)
            _sync_payroll_run_select_key("pr_sep_run", runs, _sep_lbl)
            sel = st.selectbox(
                "Draft Payroll",
                [_sep_lbl(r) for r in runs],
                key="pr_sep_run",
            )
            pid = next(r["id"] for r in runs if r["document_no"] in sel)
            pr = db.get_payroll_run(pid)
            if not pr or not pr.get("lines"):
                st.warning("No payroll lines found.")
            else:
                py = int(pr.get("payroll_year") or 0)
                pm = int(pr.get("payroll_month") or 0)
                mdays = db.days_in_month(py, pm) if py and pm else 30
                can_post_row = (
                    db.user_can_hr(st.session_state.user, "post")
                    or db.user_can_hr(st.session_state.user, "add")
                )
                pay_date_edit = None
                pmode_edit = "cash"
                bank_id_edit = None
                if can_post_row:
                    st.markdown(
                        "<div style='margin:0 0 10px 0;padding:12px 14px;background:#f8fafc;"
                        "border:1px solid #e2e8f0;border-radius:8px'>"
                        "<div style='font-size:0.95rem;font-weight:700;color:#0f172a;margin:0 0 2px 0'>"
                        "Payment settings</div>"
                        "<div style='font-size:0.8rem;color:#64748b;line-height:1.35'>"
                        "Set date and mode, then edit one employee below and "
                        "<b>Save</b> or <b>Save &amp; post voucher</b>. "
                        "Department grids remain on <b>Edit Lines</b>."
                        "</div></div>",
                        unsafe_allow_html=True,
                    )
                    pc1, pc2, pc3 = st.columns([1.1, 1.0, 2.2], gap="small")
                    pay_date_edit = pc1.date_input(
                        "Payment date",
                        value=date.today(),
                        key=f"pr_sep_pay_date_v2_{pid}",
                        help="Cash/bank voucher date — defaults to today (not payroll run date).",
                    )
                    pmode_edit = pc2.radio(
                        "Mode", ["cash", "bank"], horizontal=True, key=f"pr_sep_pay_mode_{pid}",
                    )
                    if pmode_edit == "cash" and db.is_cash_day_closed(str(pay_date_edit)):
                        st.warning(
                            f"Cash book for **{pay_date_edit}** is closed — "
                            "change date or reopen in **Finance → Cash Book**."
                        )
                    if pmode_edit == "bank":
                        bank_accts = [
                            a for a in db.get_accounts()
                            if (a.get("account_type") or "").lower() in ("bank", "asset")
                            and str(a.get("code") or "").startswith("11")
                        ] or [a for a in db.get_accounts() if a.get("is_active")]
                        bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
                        if bank_opts:
                            bank_id_edit = bank_opts[
                                pc3.selectbox(
                                    "Bank account", list(bank_opts.keys()),
                                    key=f"pr_sep_bank_{pid}",
                                )
                            ]
                        else:
                            st.warning("Add a bank account in Chart of Accounts first.")

                print_sep_key = f"pr_sep_print_line_{pid}"
                _render_single_employee_edit_pay(
                    pid=pid,
                    pr=pr,
                    py=py,
                    pm=pm,
                    mdays=mdays,
                    can_post_row=can_post_row,
                    pmode_edit=pmode_edit,
                    pay_date_edit=pay_date_edit,
                    bank_id_edit=bank_id_edit,
                    print_edit_key=print_sep_key,
                )
                if st.session_state.get(print_sep_key):
                    _print_salary_voucher(st.session_state[print_sep_key], f"pr_sep_v_{pid}")
                    if st.button("Hide voucher preview", key=f"pr_sep_hide_v_{pid}"):
                        st.session_state.pop(print_sep_key, None)
                        st.rerun()

    elif tab == "Salary Slips":
        runs = db.get_payroll_runs() or []
        runs, locked_ym = _filter_runs_by_working_month(runs)
        if locked_ym and not runs:
            st.warning(
                f"No payroll for locked month **{_ym_period_label(locked_ym)}**. "
                "Clear the lock to browse other periods."
            )
        elif runs:
            runs_sorted = sorted(
                runs,
                key=lambda r: (int(r.get("payroll_year") or 0), int(r.get("payroll_month") or 0), int(r.get("id") or 0)),
                reverse=True,
            )

            def _slip_lbl(r):
                return (
                    f"{r['document_no']} — {_payroll_period_label(r['payroll_month'], r['payroll_year'])} "
                    f"[{(r.get('status') or '').upper()}]"
                )

            _sync_payroll_run_select_key("hr_pay_slips_sel", runs_sorted, _slip_lbl)
            sel = st.selectbox(
                "Payroll for slips",
                [_slip_lbl(r) for r in runs_sorted],
                key="hr_pay_slips_sel",
            )
            pid = next(r["id"] for r in runs_sorted if r["document_no"] in sel)
            pr = db.get_payroll_run(pid)
            if pr and pr.get("lines"):
                for line in pr["lines"]:
                    with st.expander(f"{line['employee_name']} — Net: {fmt(line['net_salary'])}"):
                        st.write(f"Basic: {fmt(line['basic_salary'])} | Allowances: {fmt(line['allowances'])}")
                        st.write(f"Overtime: {fmt(line['overtime'])} | Gross: {fmt(line['gross_salary'])}")
                        st.write(f"Deductions: {fmt(line['total_deductions'])} | Net: {fmt(line['net_salary'])}")
                        st.write(f"Bank: {line.get('bank_account') or '—'}")
                export_df(_payroll_lines_df(pr["lines"]), f"salary_sheet_{pr['document_no']}")
        else:
            st.info("No payroll runs yet.")


def _advance_register_rows(employee_id=None):
    """Salary advances only (100% from selected salary month)."""
    rows = []
    for r in db.get_advances(employee_id=employee_id) or []:
        months = int(r.get("recovery_months") or 1)
        sm = (r.get("salary_month") or "").strip()
        if sm and len(sm) >= 7:
            try:
                sm_lbl = date(int(sm[:4]), int(sm[5:7]), 1).strftime("%b %Y")
            except ValueError:
                sm_lbl = sm
        else:
            sm_lbl = "Next salary"
        outstanding = float(r.get("effective_outstanding") if r.get("effective_outstanding") is not None
                            else r.get("outstanding_amount") or 0)
        recovered = float(r.get("effective_recovered") if r.get("effective_recovered") is not None
                          else r.get("recovered_amount") or 0)
        status = (r.get("display_status") or r.get("status") or "").upper()
        rows.append({
            "Document": r.get("document_no"),
            "Employee": r.get("employee_name"),
            "Posting date": r.get("request_date"),
            "Salary month": sm_lbl,
            "Voucher": r.get("payment_document_no") or "—",
            "Amount": float(r.get("amount") or 0),
            "Recovery": "100% salary month" if months <= 1 else f"{months} months",
            "Recovered": recovered,
            "Outstanding": outstanding,
            "Status": status,
            "Reason": r.get("reason") or "",
            "_sort": r.get("request_date") or "",
            "_id": r.get("id"),
            "_emp_key": f"{(r.get('employee_name') or '').lower()} {(r.get('document_no') or '').lower()}",
        })
    rows.sort(key=lambda x: (x.get("_sort") or "", x.get("Document") or ""), reverse=True)
    return rows


def _loan_register_rows(employee_id=None):
    """Employee loans only (installment recovery)."""
    rows = []
    for r in db.get_loans(employee_id=employee_id) or []:
        inst = int(r.get("installments") or 1)
        outstanding = float(r.get("effective_outstanding") if r.get("effective_outstanding") is not None
                            else r.get("outstanding_amount") or 0)
        recovered = float(r.get("effective_recovered") if r.get("effective_recovered") is not None
                          else r.get("recovered_amount") or 0)
        status = (r.get("display_status") or r.get("status") or "").upper()
        rows.append({
            "Document": r.get("document_no"),
            "Employee": r.get("employee_name"),
            "Posting date": r.get("issue_date"),
            "Voucher": r.get("payment_document_no") or "—",
            "Amount": float(r.get("amount") or 0),
            "Installments": inst,
            "Monthly": float(r.get("monthly_installment") or 0),
            "Recovered": recovered,
            "Outstanding": outstanding,
            "Status": status,
            "Reason": r.get("reason") or "",
            "_sort": r.get("issue_date") or "",
            "_id": r.get("id"),
            "_emp_key": f"{(r.get('employee_name') or '').lower()} {(r.get('document_no') or '').lower()}",
        })
    rows.sort(key=lambda x: (x.get("_sort") or "", x.get("Document") or ""), reverse=True)
    return rows


def _render_hr_payment_register(
    *,
    kind: str,
    show_cols: list,
    filter_prefix: str,
    page_key: str,
    empty_tab_key: str,
    empty_cta_label: str,
    report_title: str,
    report_filename: str,
    toolbar_prefix: str,
    outstanding_fn=None,
    outstanding_heading: str = "",
):
    """Shared employee filter + list + PDF for Advance or Loan register."""
    emps = _emp_opts()
    emp_labels = ["All employees"] + list(emps.keys())
    f1, f2, f3 = st.columns([2.2, 1.4, 1.2])
    emp_lbl = f1.selectbox("Employee", emp_labels, key=f"{filter_prefix}_emp_filter")
    search = f2.text_input("Search", placeholder="Name / document / reason…", key=f"{filter_prefix}_search")
    status_lbl = f3.selectbox(
        "Status",
        ["All", "Pending", "Approved", "Issued", "Closed", "Rejected"],
        key=f"{filter_prefix}_status_filter",
    )
    emp_id = None if emp_lbl == "All employees" else emps.get(emp_lbl)
    rows = _advance_register_rows(employee_id=emp_id) if kind == "advance" else _loan_register_rows(employee_id=emp_id)

    q = (search or "").strip().lower()
    if q:
        rows = [
            r for r in rows
            if q in (r.get("_emp_key") or "")
            or q in (r.get("Reason") or "").lower()
            or q in (r.get("Status") or "").lower()
            or q in (r.get("Document") or "").lower()
        ]
    if status_lbl != "All":
        want = status_lbl.lower()
        rows = [r for r in rows if (r.get("Status") or "").lower() == want]

    show_all = [{k: r.get(k) for k in show_cols} for r in rows]
    df_all = pd.DataFrame(show_all) if show_all else pd.DataFrame(columns=show_cols)

    if not rows:
        st.markdown(
            f'<div class="erp-empty-state"><p>No {kind}s for this filter.</p></div>',
            unsafe_allow_html=True,
        )
        if emp_lbl == "All employees" and not q and status_lbl == "All":
            if st.button(empty_cta_label, type="primary", key=f"{filter_prefix}_empty_cta"):
                st.session_state[empty_tab_key] = (
                    "New Request" if kind == "advance" else "New Loan"
                )
                st.rerun()
        return

    tot_amt = sum(float(r.get("Amount") or 0) for r in rows)
    tot_out = sum(float(r.get("Outstanding") or 0) for r in rows)
    tot_rec = sum(float(r.get("Recovered") or 0) for r in rows)
    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Records", f"{len(rows):,}")
    k2.metric("Total Amount", fmt(tot_amt))
    k3.metric("Recovered", fmt(tot_rec))
    k4.metric("Outstanding", fmt(tot_out))

    from erp_ui.list_paging import page_slice
    view = page_slice(rows, page_key, default_size=40)
    show = [{k: r.get(k) for k in show_cols} for r in view]
    render_dataframe_html_table(pd.DataFrame(show))

    from erp_ui.report_print import report_toolbar
    emp_part = "all"
    if emp_lbl != "All employees":
        emp_part = (emp_lbl.split(" - ")[0] if " - " in emp_lbl else emp_lbl).replace(" ", "_")
    report_toolbar(
        df_all,
        title=report_title,
        filename=f"{report_filename}_{emp_part}",
        period=str(date.today()),
        filters={
            "Employee": emp_lbl,
            "Status": status_lbl,
            "Search": search or "—",
        },
        summary={
            "Records": f"{len(rows):,}",
            "Total Amount": fmt(tot_amt),
            "Recovered": fmt(tot_rec),
            "Outstanding": fmt(tot_out),
        },
        key_prefix=toolbar_prefix,
        layout="landscape",
    )

    if outstanding_fn and emp_lbl == "All employees" and not q and status_lbl == "All":
        out = outstanding_fn() or []
        if out:
            st.markdown(f"**{outstanding_heading}**")
            render_dataframe_html_table(pd.DataFrame(out))


def page_advances():
    """Salary advances only — recovered 100% from next salary."""
    require_hr("view")
    peek = st.session_state.get("hr_adv_tab") or "Advance List"
    std_page_header(
        "Employee Advances",
        status="register" if peek == "Advance List" else None,
        status_kind="shell" if peek == "Advance List" else "invoice",
    )
    st.caption(
        "**Salary Advance** — cash on **posting date**, recovered **100%** from the chosen "
        "**salary month** payroll (dates can differ — e.g. cash 6 Sep, salary month August). "
        "If cash is **returned next day**, settle under **Approve / Issue → Settle cash return**. "
        "For installment loans use **HR → Loan**."
    )
    tab = sticky_page_tabs(["Advance List", "New Request", "Approve / Issue"], "hr_adv_tab")
    if tab == "Advance List":
        _render_hr_payment_register(
            kind="advance",
            show_cols=["Document", "Employee", "Posting date", "Salary month", "Voucher", "Amount", "Recovery",
                       "Recovered", "Outstanding", "Status", "Reason"],
            filter_prefix="hr_adv",
            page_key="hr_adv_list_pg",
            empty_tab_key="hr_adv_tab",
            empty_cta_label="New Advance Request",
            report_title="Employee Advances",
            report_filename="employee_advances",
            toolbar_prefix="hr_adv_list",
            outstanding_fn=db.report_outstanding_advances,
            outstanding_heading="Outstanding Salary Advances",
        )
    elif tab == "New Request":
        from html import escape
        import calendar as _cal

        emps = _emp_opts()
        if not emps:
            st.info("No active employees.")
            return
        if not db.user_can_hr(st.session_state.user, "add"):
            st.warning("You do not have permission to create requests.")
            return

        st.markdown(
            "<div style='margin:0 0 12px 0;padding:10px 14px;background:#eff6ff;"
            "border:1px solid #bfdbfe;border-radius:8px;color:#1e3a8a;font-size:0.88rem'>"
            "Recovered <b>100%</b> from the selected <b>salary month</b> payroll. "
            "Posting date is when cash is given (GL) — it may be after that salary month."
            "</div>",
            unsafe_allow_html=True,
        )

        emp_lbl = st.selectbox("Employee", list(emps.keys()), key="hr_adv_emp")
        eid = emps[emp_lbl]
        ctx = None
        try:
            ctx = db.get_employee_advance_context(eid)
        except Exception:
            ctx = None
        if ctx:
            k1, k2, k3, k4 = st.columns(4, gap="small")
            k1.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Basic salary</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['basic_salary']))}</p></div>",
                unsafe_allow_html=True,
            )
            k2.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Ledger balance</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['ledger_balance']))}</p></div>",
                unsafe_allow_html=True,
            )
            k3.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Advance outstanding</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['advance_outstanding']))}</p></div>",
                unsafe_allow_html=True,
            )
            k4.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Loan outstanding</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['loan_outstanding']))}</p></div>",
                unsafe_allow_html=True,
            )
            st.caption(
                "Ledger balance: positive = employee owes company; negative = company owes employee."
            )

        today = date.today()
        # Default salary month = previous calendar month (cash in Sept → August salary)
        def_y, def_m = today.year, today.month - 1
        if def_m < 1:
            def_m, def_y = 12, def_y - 1

        with st.form("adv_req"):
            r1, r2, r3 = st.columns([1.2, 1.1, 1.4], gap="medium")
            with r1:
                amt = money_input("Amount", value=0.0, min_value=0.0, key="hr_adv_amt")
            with r2:
                post_date = st.date_input(
                    "Posting date",
                    value=today,
                    help="Date cash / bank is given (GL posting date).",
                    key="hr_adv_post_date",
                )
            with r3:
                sal_year = st.number_input(
                    "Salary year",
                    min_value=2020, max_value=2035, value=def_y, step=1,
                    key="hr_adv_sal_year",
                )
                sal_month = st.selectbox(
                    "Salary month",
                    list(range(1, 13)),
                    index=def_m - 1,
                    format_func=lambda m: f"{m:02d} — {_cal.month_name[m]}",
                    help="Payroll month this advance is deducted from (can differ from posting date).",
                    key="hr_adv_sal_month",
                )
            st.caption(
                f"Example: posting date **{today.strftime('%d %b %Y')}**, "
                f"salary month **{_cal.month_name[def_m]} {def_y}** — cash today, recover from that payroll."
            )
            reason = st.text_area("Reason", height=80, key="hr_adv_reason")
            if st.form_submit_button("Submit", type="primary"):
                try:
                    if float(amt or 0) <= 0:
                        raise ValueError("Enter an amount greater than zero.")
                    salary_month = f"{int(sal_year):04d}-{int(sal_month):02d}"
                    db.save_advance({
                        "employee_id": eid,
                        "amount": amt,
                        "recovery_months": 1,
                        "request_date": str(post_date),
                        "salary_month": salary_month,
                        "reason": reason,
                    }, uid())
                    ff.action_done(
                        f"Salary advance submitted — posting **{post_date}**, "
                        f"recover from **{_cal.month_name[int(sal_month)]} {int(sal_year)}** payroll."
                    )
                except Exception as e:
                    st.error(str(e))
    elif tab == "Approve / Issue":
        from erp_ui.document_print import document_print_toolbar

        pending = db.get_advances(status="pending") or []
        approved = db.get_advances(status="approved") or []

        print_info = st.session_state.get("last_adv_print")
        if print_info and print_info.get("id"):
            st.success(
                f"Voucher **{print_info.get('document_no')}** ready — print for signature."
            )
            document_print_toolbar(
                "Payment Voucher",
                int(print_info["id"]),
                key_prefix="hr_adv_issue_print",
                vch_source=print_info.get("vch_source"),
            )
            if st.button("Clear print preview", key="hr_adv_print_clear"):
                st.session_state.pop("last_adv_print", None)
                st.rerun()
            st.divider()

        if db.user_can_hr(st.session_state.user, "approve"):
            st.subheader("Pending approval")
            if not pending:
                st.caption("Nothing pending.")
            for r in pending:
                sm = (r.get("salary_month") or "").strip()
                sm_lbl = sm if sm else "next salary"
                st.write(
                    f"**{r['document_no']}** — {r['employee_name']} — {fmt(r['amount'])} "
                    f"· posting {r.get('request_date')} · salary month **{sm_lbl}**"
                )
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"adv_a_{r['id']}"):
                    db.approve_advance(r["id"], uid(), True)
                    st.rerun()
                if c2.button("Reject", key=f"adv_r_{r['id']}"):
                    db.approve_advance(r["id"], uid(), False)
                    st.rerun()
        if db.user_can_hr(st.session_state.user, "post"):
            st.subheader("Ready to issue")
            if not approved:
                st.caption("Nothing to issue.")
            else:
                pmode = st.radio(
                    "Issue payment mode", ["cash", "bank"], horizontal=True,
                    key="hr_adv_issue_mode",
                )
                bank_id = None
                if pmode == "bank":
                    bank_accts = [
                        a for a in db.get_accounts()
                        if (a.get("account_type") or "").lower() in ("bank", "asset")
                        and str(a.get("code") or "").startswith("11")
                    ] or [a for a in db.get_accounts() if a.get("is_active")]
                    bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
                    if bank_opts:
                        bank_id = bank_opts[st.selectbox(
                            "Bank account", list(bank_opts.keys()), key="hr_adv_issue_bank",
                        )]
                    else:
                        st.warning("Add a bank account first.")
                for r in approved:
                    sm = (r.get("salary_month") or "").strip()
                    sm_lbl = sm if sm else "next salary"
                    st.write(
                        f"**{r['document_no']}** — {r['employee_name']} — {fmt(r['amount'])} "
                        f"· posting {r.get('request_date')} · salary month **{sm_lbl}**"
                    )
                    if st.button("Issue Advance", key=f"adv_i_{r['id']}"):
                        try:
                            if pmode == "bank" and not bank_id:
                                raise ValueError("Select bank account.")
                            res = db.issue_advance(
                                r["id"], uid(), payment_mode=pmode, bank_account_id=bank_id,
                            )
                            retain = None
                            if res.get("payment_id"):
                                retain = {
                                    "last_adv_print": {
                                        "id": res["payment_id"],
                                        "vch_source": res.get("vch_source"),
                                        "document_no": res.get("payment_document_no"),
                                        "adv_no": res.get("document_no"),
                                    }
                                }
                            msg = (
                                f"**{res['document_no']}** issued — "
                                f"cash book voucher **{res['payment_document_no']}** "
                                f"({fmt(res['amount'])}). Print voucher above."
                            )
                            sync = res.get("payroll_sync") or {}
                            if sync.get("synced"):
                                msg += (
                                    f" Synced to draft **{sync.get('payroll_no')}** — "
                                    f"Advance recovery now **{fmt(sync.get('advance_recovery'))}** "
                                    f"(net **{fmt(sync.get('net_salary'))}**)."
                                )
                            ff.action_done(msg, retain=retain)
                        except Exception as e:
                            st.error(str(e))

            # Reprint for already-issued advances (list empties after issue)
            issued = [
                r for r in (db.get_advances(status="issued") or [])
                if (r.get("payment_document_no") or "").strip()
            ][:20]
            if issued:
                st.subheader("Reprint issued vouchers")
                pick = {
                    f"{r['document_no']} · {r.get('payment_document_no')} · "
                    f"{r['employee_name']} · {fmt(r['amount'])}": r
                    for r in issued
                }
                sel = st.selectbox(
                    "Issued advance", list(pick.keys()), key="hr_adv_reprint_sel",
                )
                if st.button("Print voucher", key="hr_adv_reprint_btn", type="primary"):
                    row = pick[sel]
                    vch = db.resolve_cash_bank_voucher(row.get("payment_document_no"))
                    if not vch:
                        st.error("Cash/bank voucher not found for this advance.")
                    else:
                        st.session_state["last_adv_print"] = {
                            "id": vch["id"],
                            "vch_source": vch["vch_source"],
                            "document_no": vch["document_no"],
                            "adv_no": row.get("document_no"),
                        }
                        st.rerun()

            # Cash returned next day — close without payroll recovery
            open_issued = []
            if hasattr(db, "list_advances_for_cash_return"):
                open_issued = db.list_advances_for_cash_return() or []
            else:
                open_issued = [
                    r for r in (db.get_advances(status="issued") or [])
                    if float(r.get("effective_outstanding") or r.get("outstanding_amount") or 0) > 0.01
                ]
            if open_issued:
                st.subheader("Settle cash return")
                st.caption(
                    "Employee returned the advance cash (same/next day). "
                    "Posts a **Cash Receipt**, clears Employee Advance GL, closes the advance, "
                    "and removes it from draft payroll recovery. "
                    "Cash day for the return date must be **open**."
                )
                settle_pick = {
                    f"{r['document_no']} · {r['employee_name']} · "
                    f"out {fmt(r.get('effective_outstanding') or r.get('outstanding_amount'))}"
                    + (f" · {r.get('status')}" if (r.get('status') or '') != 'issued' else ""): r
                    for r in open_issued
                }
                settle_sel = st.selectbox(
                    "Issued advance to settle",
                    list(settle_pick.keys()),
                    key="hr_adv_settle_sel",
                )
                s1, s2, s3 = st.columns([1.1, 1.0, 1.4])
                ret_date = s1.date_input(
                    "Return date",
                    value=date.today(),
                    key="hr_adv_settle_date",
                )
                settle_mode = s2.radio(
                    "Receive as", ["cash", "bank"], horizontal=True,
                    key="hr_adv_settle_mode",
                )
                settle_bank_id = None
                if settle_mode == "bank":
                    bank_accts = [
                        a for a in db.get_accounts()
                        if (a.get("account_type") or "").lower() in ("bank", "asset")
                        and str(a.get("code") or "").startswith("11")
                    ] or [a for a in db.get_accounts() if a.get("is_active")]
                    bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
                    if bank_opts:
                        settle_bank_id = bank_opts[st.selectbox(
                            "Bank account", list(bank_opts.keys()), key="hr_adv_settle_bank",
                        )]
                settle_notes = s3.text_input(
                    "Notes (optional)",
                    value="Cash returned next day",
                    key="hr_adv_settle_notes",
                )
                if st.button(
                    "Settle cash return & close",
                    type="primary",
                    key="hr_adv_settle_btn",
                    use_container_width=True,
                ):
                    try:
                        if settle_mode == "bank" and not settle_bank_id:
                            raise ValueError("Select bank account.")
                        row = settle_pick[settle_sel]
                        res = db.settle_advance_cash_return(
                            row["id"],
                            uid(),
                            return_date=str(ret_date),
                            payment_mode=settle_mode,
                            bank_account_id=settle_bank_id,
                            notes=settle_notes,
                        )
                        retain = None
                        if res.get("receipt_id"):
                            retain = {
                                "last_adv_print": {
                                    "id": res["receipt_id"],
                                    "vch_source": res.get("vch_source"),
                                    "document_no": res.get("settlement_document_no"),
                                    "adv_no": res.get("document_no"),
                                }
                            }
                        msg = (
                            f"**{res['document_no']}** settled — "
                            f"receipt **{res['settlement_document_no']}** "
                            f"({fmt(res['amount'])}) on {res.get('return_date')}. "
                            "Advance closed."
                        )
                        sync = res.get("payroll_sync") or {}
                        if sync.get("synced"):
                            msg += (
                                f" Draft **{sync.get('payroll_no')}** recovery updated "
                                f"(advance now **{fmt(sync.get('advance_recovery'))}**)."
                            )
                        ff.action_done(msg, retain=retain)
                    except Exception as e:
                        st.error(str(e))


def page_loans():
    """Employee loans — same process as Advance: request → approve → issue (cash/bank) → print."""
    require_hr("view")
    from html import escape
    from erp_ui.document_print import document_print_toolbar

    peek = st.session_state.get("hr_loan_tab") or "Loan List"
    # Migrate old tab label if still in session
    if peek == "New Loan":
        peek = "New Request"
        st.session_state["hr_loan_tab"] = peek
    std_page_header(
        "Employee Loans",
        status="register" if peek == "Loan List" else None,
        status_kind="shell" if peek == "Loan List" else "invoice",
    )
    st.caption(
        "**Employee Loan** — cash/bank on posting date, recovered from salary in **monthly installments**. "
        "For one-time salary advances use **HR → Advance**."
    )
    tab = sticky_page_tabs(["Loan List", "New Request", "Approve / Issue"], "hr_loan_tab")
    if tab == "Loan List":
        _render_hr_payment_register(
            kind="loan",
            show_cols=["Document", "Employee", "Posting date", "Voucher", "Amount", "Installments", "Monthly",
                       "Recovered", "Outstanding", "Status", "Reason"],
            filter_prefix="hr_loan",
            page_key="hr_loan_list_pg",
            empty_tab_key="hr_loan_tab",
            empty_cta_label="New Loan Request",
            report_title="Employee Loans",
            report_filename="employee_loans",
            toolbar_prefix="hr_loan_list",
            outstanding_fn=db.report_outstanding_loans,
            outstanding_heading="Outstanding Loans",
        )
        open_loans = []
        if hasattr(db, "list_loans_for_cash_recovery"):
            open_loans = db.list_loans_for_cash_recovery() or []
        if open_loans and db.user_can_hr(st.session_state.user, "post"):
            st.subheader("Cash / bank loan recovery")
            st.caption(
                "Employee paid the installment **in cash** (not deducted from salary). "
                "This posts a **Cash Receipt**, credits account **100180**, reduces loan outstanding, "
                "shows a credit on **Employee Ledger**, and lowers draft payroll **Loan recovery** "
                "so salary is not deducted twice. Do **not** also enter a separate cash-book receipt. "
                "Cash day for the receipt date must be **open**."
            )
            loan_pick = {
                f"{r['document_no']} · {r['employee_name']} · "
                f"out {fmt(r.get('effective_outstanding'))} · "
                f"inst {fmt(r.get('monthly_installment'))}": r
                for r in open_loans
            }
            loan_sel = st.selectbox(
                "Issued loan",
                list(loan_pick.keys()),
                key="hr_loan_cash_sel",
            )
            row = loan_pick[loan_sel]
            out_now = float(row.get("effective_outstanding") or 0)
            inst_now = float(row.get("monthly_installment") or 0)
            default_pay = inst_now if 0.01 < inst_now <= out_now else out_now
            c1, c2, c3, c4 = st.columns([1.1, 1.1, 1.0, 1.4])
            rec_date = c1.date_input(
                "Receipt date",
                value=date.today(),
                key="hr_loan_cash_date",
            )
            rec_amt = c2.number_input(
                "Amount received",
                min_value=0.0,
                max_value=float(out_now),
                value=float(default_pay),
                step=100.0,
                key="hr_loan_cash_amt",
                help=f"Outstanding {fmt(out_now)}. Monthly installment {fmt(inst_now)}.",
            )
            rec_mode = c3.radio(
                "Receive as", ["cash", "bank"], horizontal=True,
                key="hr_loan_cash_mode",
            )
            rec_bank_id = None
            if rec_mode == "bank":
                bank_accts = [
                    a for a in db.get_accounts()
                    if (a.get("account_type") or "").lower() in ("bank", "asset")
                    and str(a.get("code") or "").startswith("11")
                ] or [a for a in db.get_accounts() if a.get("is_active")]
                bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
                if bank_opts:
                    rec_bank_id = bank_opts[st.selectbox(
                        "Bank account", list(bank_opts.keys()), key="hr_loan_cash_bank",
                    )]
            rec_notes = c4.text_input(
                "Notes (optional)",
                value="Loan recovery in cash",
                key="hr_loan_cash_notes",
            )
            if st.button(
                "Post cash recovery to ledger",
                type="primary",
                key="hr_loan_cash_btn",
                use_container_width=True,
            ):
                try:
                    if rec_mode == "bank" and not rec_bank_id:
                        raise ValueError("Select bank account.")
                    res = db.settle_loan_cash_recovery(
                        row["id"],
                        uid(),
                        amount=float(rec_amt),
                        return_date=str(rec_date),
                        payment_mode=rec_mode,
                        bank_account_id=rec_bank_id,
                        notes=rec_notes,
                    )
                    msg = (
                        f"**{res['document_no']}** — receipt **{res['settlement_document_no']}** "
                        f"({fmt(res['amount'])}) on {res.get('return_date')}. "
                        f"Outstanding now **{fmt(res.get('outstanding'))}**."
                    )
                    sync = res.get("payroll_sync") or {}
                    if sync.get("synced"):
                        msg += (
                            f" Draft **{sync.get('payroll_no')}** Loan recovery now "
                            f"**{fmt(sync.get('loan_recovery'))}**."
                        )
                    ff.action_done(msg, retain={"hr_loan_tab": "Loan List"})
                except Exception as e:
                    st.error(str(e))
    elif tab == "New Request":
        emps = _emp_opts()
        if not emps:
            st.info("No active employees.")
            return
        if not db.user_can_hr(st.session_state.user, "add"):
            st.warning("You do not have permission to create loans.")
            return

        st.markdown(
            "<div style='margin:0 0 12px 0;padding:10px 14px;background:#eff6ff;"
            "border:1px solid #bfdbfe;border-radius:8px;color:#1e3a8a;font-size:0.88rem'>"
            "Cash / bank is given on <b>posting date</b> (GL + cash book). "
            "Each payroll recovers one installment until the loan is cleared."
            "</div>",
            unsafe_allow_html=True,
        )

        emp_lbl = st.selectbox("Employee", list(emps.keys()), key="hr_loan_emp")
        eid = emps[emp_lbl]
        ctx = None
        try:
            ctx = db.get_employee_advance_context(eid)
        except Exception:
            ctx = None
        if ctx:
            k1, k2, k3, k4 = st.columns(4, gap="small")
            k1.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Basic salary</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['basic_salary']))}</p></div>",
                unsafe_allow_html=True,
            )
            k2.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Ledger balance</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['ledger_balance']))}</p></div>",
                unsafe_allow_html=True,
            )
            k3.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Advance outstanding</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['advance_outstanding']))}</p></div>",
                unsafe_allow_html=True,
            )
            k4.markdown(
                f"<div class='txn-kpi-card'><p class='txn-kpi'>Loan outstanding</p>"
                f"<p class='txn-kpi-val' style='font-size:1.05rem'>{escape(fmt(ctx['loan_outstanding']))}</p></div>",
                unsafe_allow_html=True,
            )
            st.caption(
                "Ledger balance: positive = employee owes company; negative = company owes employee."
            )

        today = date.today()
        import math

        plan = st.radio(
            "Installment plan",
            ["By number of months", "By fixed monthly amount"],
            horizontal=True,
            key="hr_loan_plan",
            help="Months: split loan equally. Amount: e.g. Rs 10,000 every payroll until cleared.",
        )
        r1, r2, r3 = st.columns([1.2, 1.1, 1.2], gap="medium")
        with r1:
            amt = money_input("Loan amount", value=0.0, min_value=0.0, key="hr_loan_amt")
        with r2:
            post_date = st.date_input(
                "Posting date",
                value=today,
                help="Date cash / bank is given (GL posting date).",
                key="hr_loan_post_date",
            )
        with r3:
            if plan.startswith("By number"):
                inst = st.number_input(
                    "Installments (months)",
                    min_value=1, max_value=60, value=12, step=1,
                    key="hr_loan_inst",
                )
                monthly_amt = (
                    round(float(amt or 0) / max(int(inst), 1), 2)
                    if float(amt or 0) > 0 else 0.0
                )
                last_amt = monthly_amt
            else:
                monthly_amt = money_input(
                    "Monthly recovery",
                    value=0.0,
                    min_value=0.0,
                    key="hr_loan_monthly",
                    help="Fixed amount recovered each payroll (e.g. 10000).",
                )
                if float(amt or 0) > 0 and float(monthly_amt or 0) > 0:
                    inst = max(1, int(math.ceil(float(amt) / float(monthly_amt) - 1e-9)))
                    last_amt = round(float(amt) - float(monthly_amt) * (inst - 1), 2)
                else:
                    inst = 0
                    last_amt = 0.0

        if float(amt or 0) > 0 and int(inst or 0) > 0 and float(monthly_amt or 0) > 0:
            if abs(float(last_amt) - float(monthly_amt)) < 0.02:
                st.caption(
                    f"Recovery **{fmt(monthly_amt)}** / month × **{int(inst)}** payrolls "
                    f"(from posting **{post_date}**)."
                )
            else:
                st.caption(
                    f"**{int(inst)}** payrolls: **{fmt(monthly_amt)}** / month, "
                    f"last installment **{fmt(last_amt)}** (from posting **{post_date}**)."
                )
        else:
            st.caption("Enter loan amount and installment plan to see recovery schedule.")

        reason = st.text_area("Reason", height=80, key="hr_loan_reason")
        if st.button("Submit", type="primary", key="hr_loan_submit"):
            try:
                if float(amt or 0) <= 0:
                    raise ValueError("Enter an amount greater than zero.")
                payload = {
                    "employee_id": eid,
                    "amount": amt,
                    "issue_date": str(post_date),
                    "reason": reason,
                }
                if plan.startswith("By number"):
                    payload["installment_mode"] = "months"
                    payload["installments"] = int(inst)
                else:
                    if float(monthly_amt or 0) <= 0:
                        raise ValueError("Enter a monthly recovery amount greater than zero.")
                    if float(monthly_amt) > float(amt):
                        raise ValueError("Monthly recovery cannot exceed the loan amount.")
                    payload["installment_mode"] = "amount"
                    payload["monthly_installment"] = float(monthly_amt)
                db.save_loan(payload, uid())
                ff.action_done(
                    f"Loan request submitted — posting **{post_date}**, "
                    f"**{fmt(monthly_amt)}**/mo × **{int(inst)}** installments. "
                    "Approve & issue next."
                )
            except Exception as e:
                st.error(str(e))
    elif tab == "Approve / Issue":
        pending = db.get_loans(status="pending") or []
        approved = db.get_loans(status="approved") or []

        print_info = st.session_state.get("last_loan_print")
        if print_info and print_info.get("id"):
            st.success(
                f"Voucher **{print_info.get('document_no')}** ready — print for signature."
            )
            document_print_toolbar(
                "Payment Voucher",
                int(print_info["id"]),
                key_prefix="hr_loan_issue_print",
                vch_source=print_info.get("vch_source"),
            )
            if st.button("Clear print preview", key="hr_loan_print_clear"):
                st.session_state.pop("last_loan_print", None)
                st.rerun()
            st.divider()

        if db.user_can_hr(st.session_state.user, "approve"):
            st.subheader("Pending approval")
            if not pending:
                st.caption("Nothing pending.")
            for r in pending:
                st.write(
                    f"**{r['document_no']}** — {r['employee_name']} — {fmt(r['amount'])} "
                    f"· posting {r.get('issue_date')} · "
                    f"{int(r.get('installments') or 1)} installments "
                    f"({fmt(r.get('monthly_installment'))}/mo)"
                )
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"ln_a_{r['id']}"):
                    db.approve_loan(r["id"], uid(), True)
                    st.rerun()
                if c2.button("Reject", key=f"ln_r_{r['id']}"):
                    db.approve_loan(r["id"], uid(), False)
                    st.rerun()
        if db.user_can_hr(st.session_state.user, "post"):
            st.subheader("Ready to issue")
            if not approved:
                st.caption("Nothing to issue.")
            else:
                pmode = st.radio(
                    "Issue payment mode", ["cash", "bank"], horizontal=True,
                    key="hr_loan_issue_mode",
                )
                bank_id = None
                if pmode == "bank":
                    bank_accts = [
                        a for a in db.get_accounts()
                        if (a.get("account_type") or "").lower() in ("bank", "asset")
                        and str(a.get("code") or "").startswith("11")
                    ] or [a for a in db.get_accounts() if a.get("is_active")]
                    bank_opts = {f"{a['code']} - {a['name']}": a["id"] for a in bank_accts}
                    if bank_opts:
                        bank_id = bank_opts[st.selectbox(
                            "Bank account", list(bank_opts.keys()), key="hr_loan_issue_bank",
                        )]
                    else:
                        st.warning("Add a bank account first.")
                for r in approved:
                    st.write(
                        f"**{r['document_no']}** — {r['employee_name']} — {fmt(r['amount'])} "
                        f"· posting {r.get('issue_date')} · "
                        f"{int(r.get('installments') or 1)} installments "
                        f"({fmt(r.get('monthly_installment'))}/mo)"
                    )
                    if st.button("Issue Loan", key=f"ln_i_{r['id']}"):
                        try:
                            if pmode == "bank" and not bank_id:
                                raise ValueError("Select bank account.")
                            res = db.issue_loan(
                                r["id"], uid(), payment_mode=pmode, bank_account_id=bank_id,
                            )
                            retain = None
                            if res.get("payment_id"):
                                retain = {
                                    "last_loan_print": {
                                        "id": res["payment_id"],
                                        "vch_source": res.get("vch_source"),
                                        "document_no": res.get("payment_document_no"),
                                        "loan_no": res.get("document_no"),
                                    }
                                }
                            ff.action_done(
                                f"**{res['document_no']}** issued — "
                                f"cash book voucher **{res['payment_document_no']}** "
                                f"({fmt(res['amount'])}). Print voucher above.",
                                retain=retain,
                            )
                        except Exception as e:
                            st.error(str(e))

            issued = [
                r for r in (db.get_loans(status="issued") or [])
                if (r.get("payment_document_no") or "").strip()
            ][:20]
            if issued:
                st.subheader("Reprint issued vouchers")
                pick = {
                    f"{r['document_no']} · {r.get('payment_document_no')} · "
                    f"{r['employee_name']} · {fmt(r['amount'])}": r
                    for r in issued
                }
                sel = st.selectbox(
                    "Issued loan", list(pick.keys()), key="hr_loan_reprint_sel",
                )
                if st.button("Print voucher", key="hr_loan_reprint_btn", type="primary"):
                    row = pick[sel]
                    vch = db.resolve_cash_bank_voucher(row.get("payment_document_no"))
                    if not vch:
                        st.error("Cash/bank voucher not found for this loan.")
                    else:
                        st.session_state["last_loan_print"] = {
                            "id": vch["id"],
                            "vch_source": vch["vch_source"],
                            "document_no": vch["document_no"],
                            "loan_no": row.get("document_no"),
                        }
                        st.rerun()


def page_expense_claims():
    require_hr("view")
    peek = st.session_state.get("exp_claim_tab") or "Claims"
    std_page_header(
        "Expense Claims",
        status="register" if peek == "Claims" else None,
        status_kind="shell" if peek == "Claims" else "invoice",
    )
    tab = sticky_page_tabs(["Claims", "New Claim", "Approve / Reimburse"], "exp_claim_tab")
    if tab == "Claims":
        rows = db.get_expense_claims()
        if rows:
            render_dataframe_html_table(pd.DataFrame(rows))
    elif tab == "New Claim":
        emps = _emp_opts()
        if emps and db.user_can_hr(st.session_state.user, "add"):
            with st.form("exp_claim"):
                emp = st.selectbox("Employee", list(emps.keys()))
                claim_date = st.date_input("Claim Date", value=date.today())
                desc = st.text_input("Description")
                amt = money_input("Amount", value=0.0, min_value=0.0, key="hr_exp_amt")
                if st.form_submit_button("Submit Claim"):
                    db.save_expense_claim({
                        "employee_id": emps[emp], "claim_date": str(claim_date),
                        "description": desc, "amount": amt,
                    }, uid())
                    st.rerun()
    elif tab == "Approve / Reimburse":
        if db.user_can_hr(st.session_state.user, "approve"):
            for r in db.get_expense_claims(status="pending"):
                st.write(f"**{r['document_no']}** — {r['employee_name']} — {fmt(r['amount'])} — {r['description']}")
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"ex_a_{r['id']}"):
                    db.approve_expense_claim(r["id"], uid(), True)
                    st.rerun()
                if c2.button("Reject", key=f"ex_r_{r['id']}"):
                    db.approve_expense_claim(r["id"], uid(), False)
                    st.rerun()
        if db.user_can_hr(st.session_state.user, "post"):
            for r in db.get_expense_claims(status="approved"):
                if not r.get("reimbursed") and st.button(f"Reimburse {r['document_no']}", key=f"ex_p_{r['id']}"):
                    db.reimburse_expense_claim(r["id"], uid())
                    st.rerun()


def page_employee_ledger():
    from erp_ui.helpers import render_ledger_summary_table

    require_hr("view")
    std_page_header("Employee Ledger", status="posted", status_kind="shell")
    st.caption(
        "Debit = advance/loan issued or salary paid. Credit = salary recoveries, "
        "**cash loan recovery**, advance cash return, and net salary accrued. "
        "Closing = outstanding advance + loan − unpaid salary. "
        "To book cash loan recovery: **HR → Employee Loans → Cash / bank loan recovery** "
        "(do not deduct the same amount again on payroll)."
    )
    emps = _emp_opts()
    if not emps:
        st.info("Add employees first.")
        return
    c1, c2, c3 = st.columns(3)
    emp_lbl = c1.selectbox("Employee", list(emps.keys()), key="emp_ledger_sel")
    fd = c2.date_input("From", value=None, key="emp_ledger_from")
    td = c3.date_input("To", value=None, key="emp_ledger_to")
    emp, entries = db.get_employee_ledger(
        emps[emp_lbl],
        str(fd) if fd else None,
        str(td) if td else None,
    )
    if not emp:
        st.info("Employee not found.")
        return
    closing = float(entries[-1]["balance"]) if entries else 0.0
    join_d = str(emp.get("joining_date") or "").strip()[:10] or "—"
    st.subheader(f"{emp.get('full_name') or emp.get('code')}")
    st.caption(f"Date of joining: **{join_d}** · Code: `{emp.get('code') or '—'}`")
    ctx = None
    try:
        ctx = db.get_employee_advance_context(emp["id"])
    except Exception:
        ctx = None
    adv_out = float((ctx or {}).get("advance_outstanding") or 0)
    loan_out = float((ctx or {}).get("loan_outstanding") or 0)
    if ctx is None:
        adv_out = sum(
            float(a.get("effective_outstanding") or a.get("outstanding_amount") or 0)
            for a in db.get_advances(employee_id=emp["id"]) or []
            if (a.get("display_status") or a.get("status") or "").lower() == "issued"
        )
        loan_out = sum(
            float(l.get("effective_outstanding") or l.get("outstanding_amount") or 0)
            for l in db.get_loans(employee_id=emp["id"]) or []
            if (l.get("display_status") or l.get("status") or "").lower() == "issued"
        )
    k1, k2, k3 = st.columns(3, gap="small")
    k1.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Outstanding Advance</p>"
        f"<p class='txn-kpi-val'>{fmt(adv_out)}</p></div>",
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Outstanding Loan</p>"
        f"<p class='txn-kpi-val'>{fmt(loan_out)}</p></div>",
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"<div class='txn-kpi-card'><p class='txn-kpi'>Ledger Balance</p>"
        f"<p class='txn-kpi-val'>{fmt(closing)}</p></div>",
        unsafe_allow_html=True,
    )
    if len(entries) > 1:
        df = pd.DataFrame(entries)[["date", "ref", "description", "debit", "credit", "balance"]]
        df.columns = ["Date", "Ref", "Description", "Debit", "Credit", "Balance"]
        render_ledger_summary_table(entries)
        export_df(df, "employee_ledger", f"Employee Ledger - {emp.get('full_name')}")
    else:
        st.info("No ledger entries in this period.")


def page_hr_reports():
    require_hr("view")
    std_page_header("Reports Center", title="HR Reports", status="register", status_kind="shell")
    report = st.selectbox("Report", [
        "Employee List", "Employee Service Report", "Employee Ledger", "Attendance Report", "Leave Report", "Overtime Report",
        "Payroll Register", "Department Salary Cost", "Outstanding Advances",
        "Outstanding Loans", "Left / No Attendance Outstanding",
        "Left / Unpaid Salary Outstanding", "Employee History",
    ])
    if report == "Employee Ledger":
        page_employee_ledger()
        return
    if report == "Employee List":
        only_active = st.checkbox("Active only", value=True, key="hr_rpt_emp_active")
        df = pd.DataFrame(db.report_employee_list(active_only=only_active))
        if df.empty:
            st.info("No employees match the filters.")
        else:
            show_cols = [
                c for c in (
                    "code", "full_name", "department_name", "designation_name",
                    "joining_date", "service_years", "service_months", "service",
                    "mobile", "is_active",
                ) if c in df.columns
            ]
            render_dataframe_html_table(df[show_cols])
            export_df(df, "employees", "Employee List")
    elif report == "Employee Service Report":
        c1, c2, c3 = st.columns([1.2, 1.2, 1.6])
        as_of = c1.date_input("Service as of", value=date.today(), key="hr_rpt_svc_asof")
        only_active = c2.checkbox("Active only", value=True, key="hr_rpt_svc_active")
        depts = _dept_opts()
        dept_lbl = c3.selectbox(
            "Department",
            ["All departments"] + list(depts.keys()),
            key="hr_rpt_svc_dept",
        )
        dept_id = None if dept_lbl == "All departments" else depts.get(dept_lbl)
        rows = db.report_employee_service(
            active_only=only_active,
            as_of_date=str(as_of),
            department_id=dept_id,
        )
        df = pd.DataFrame(rows)
        if df.empty:
            st.info("No employees match the filters.")
        else:
            show_cols = [
                c for c in (
                    "code", "full_name", "department_name", "designation_name",
                    "joining_date", "leaving_date", "service_years", "service_months",
                    "service", "employment_status", "basic_salary", "is_active",
                ) if c in df.columns
            ]
            render_dataframe_html_table(df[show_cols])
            export_df(df, "employee_service", "Employee Service Report")
    elif report == "Attendance Report":
        c1, c2 = st.columns(2)
        fd, td = c1.date_input("From", value=date.today().replace(day=1)), c2.date_input("To", value=date.today())
        df = pd.DataFrame(db.report_attendance(str(fd), str(td)))
        render_dataframe_html_table(df)
        export_df(df, "attendance")
    elif report == "Leave Report":
        df = pd.DataFrame(db.report_leave())
        render_dataframe_html_table(df)
        export_df(df, "leave")
    elif report == "Overtime Report":
        c1, c2 = st.columns(2)
        fd, td = c1.date_input("From", key="r_ot_f"), c2.date_input("To", key="r_ot_t")
        df = pd.DataFrame(db.report_overtime(str(fd), str(td)))
        render_dataframe_html_table(df)
    elif report == "Payroll Register":
        df = pd.DataFrame(db.report_payroll_register())
        render_dataframe_html_table(df)
        export_df(df, "payroll_register")
    elif report == "Department Salary Cost":
        runs = db.get_payroll_runs()
        if runs:
            sel = st.selectbox("Payroll Period", [f"{r['document_no']} — {r['payroll_month']}/{r['payroll_year']}" for r in runs])
            pid = next(r["id"] for r in runs if r["document_no"] in sel)
            df = pd.DataFrame(db.report_dept_salary_cost(pid))
            render_dataframe_html_table(df)
            export_df(df, "dept_salary_cost")
    elif report == "Outstanding Advances":
        df = pd.DataFrame(db.report_outstanding_advances())
        render_dataframe_html_table(df)
    elif report == "Outstanding Loans":
        df = pd.DataFrame(db.report_outstanding_loans())
        render_dataframe_html_table(df)
    elif report == "Left / No Attendance Outstanding":
        today = date.today()
        prev_m = 12 if today.month == 1 else today.month - 1
        prev_y = today.year - 1 if today.month == 1 else today.year
        prev_start = date(prev_y, prev_m, 1)
        prev_end = date(prev_y, prev_m, db.days_in_month(prev_y, prev_m))
        c1, c2, c3, c4 = st.columns([1.1, 1.1, 1.1, 1.1])
        fd = c1.date_input("Attendance from", value=prev_start, key="hr_rpt_left_fd")
        td = c2.date_input("Attendance to", value=prev_end, key="hr_rpt_left_td")
        include_left = c3.checkbox("Include left / inactive", value=True, key="hr_rpt_left_left")
        include_no_att = c4.checkbox("Include no attendance", value=True, key="hr_rpt_left_noatt")
        st.caption(
            "Staff who have left, or have no attendance in this period, but still show "
            "advance, loan, or unpaid salary. Balance + means the employee owes the company."
        )
        rows = db.report_left_or_no_attendance_outstanding(
            str(fd), str(td),
            include_left=include_left,
            include_no_attendance=include_no_att,
        )
        df = pd.DataFrame(rows)
        if df.empty:
            st.info("No staff match — either they attended, or their ledger is already NIL.")
        else:
            emp_owes = float(df.loc[df["ledger_balance"] > 0, "ledger_balance"].sum()) if "ledger_balance" in df.columns else 0
            co_owes = float((-df.loc[df["ledger_balance"] < 0, "ledger_balance"]).sum()) if "ledger_balance" in df.columns else 0
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Staff", len(df))
            k2.metric("Employee owes", f"{emp_owes:,.2f}")
            k3.metric("Company owes", f"{co_owes:,.2f}")
            k4.metric(
                "Advance + loan",
                f"{float(df['advance_outstanding'].sum() + df['loan_outstanding'].sum()):,.2f}",
            )
            show_cols = [
                c for c in (
                    "code", "full_name", "department_name", "employment_status",
                    "joining_date", "leaving_date", "last_attendance", "attendance_days",
                    "reason", "advance_outstanding", "loan_outstanding", "unpaid_salary",
                    "ledger_balance", "who_owes",
                ) if c in df.columns
            ]
            view = df[show_cols].rename(columns={
                "code": "Code",
                "full_name": "Name",
                "department_name": "Department",
                "employment_status": "Status",
                "joining_date": "Joined",
                "leaving_date": "Left date",
                "last_attendance": "Last attendance",
                "attendance_days": "Days marked",
                "reason": "Reason",
                "advance_outstanding": "Advance",
                "loan_outstanding": "Loan",
                "unpaid_salary": "Unpaid salary",
                "ledger_balance": "Balance",
                "who_owes": "Who owes",
            })
            render_dataframe_html_table(view)
            export_df(df, "left_no_attendance_outstanding", "Left / No Attendance Outstanding")
    elif report == "Left / Unpaid Salary Outstanding":
        today = date.today()
        prev_m = 12 if today.month == 1 else today.month - 1
        prev_y = today.year - 1 if today.month == 1 else today.year
        prev_start = date(prev_y, prev_m, 1)
        prev_end = date(prev_y, prev_m, db.days_in_month(prev_y, prev_m))
        c1, c2, c3, c4 = st.columns([1.1, 1.1, 1.1, 1.1])
        fd = c1.date_input("Salary month from", value=prev_start, key="hr_rpt_unpaid_fd")
        td = c2.date_input("Salary month to", value=prev_end, key="hr_rpt_unpaid_td")
        include_left = c3.checkbox("Include left / inactive", value=True, key="hr_rpt_unpaid_left")
        include_unpaid = c4.checkbox("Include salary not credited", value=True, key="hr_rpt_unpaid_sal")
        st.caption(
            "Staff who have left, or whose salary in this period was not credited "
            "to their account, but still show advance, loan, or unpaid salary. "
            "Balance + means the employee owes the company."
        )
        rows = db.report_left_or_unpaid_salary_outstanding(
            str(fd), str(td),
            include_left=include_left,
            include_unpaid_salary=include_unpaid,
        )
        df = pd.DataFrame(rows)
        if df.empty:
            st.info("No staff match — salary is credited, or their ledger is already NIL.")
        else:
            emp_owes = float(df.loc[df["ledger_balance"] > 0, "ledger_balance"].sum()) if "ledger_balance" in df.columns else 0
            co_owes = float((-df.loc[df["ledger_balance"] < 0, "ledger_balance"]).sum()) if "ledger_balance" in df.columns else 0
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Staff", len(df))
            k2.metric("Employee owes", f"{emp_owes:,.2f}")
            k3.metric("Company owes", f"{co_owes:,.2f}")
            k4.metric(
                "Unpaid salary",
                f"{float(df['unpaid_salary'].sum()) if 'unpaid_salary' in df.columns else 0:,.2f}",
            )
            show_cols = [
                c for c in (
                    "code", "full_name", "department_name", "employment_status",
                    "joining_date", "leaving_date", "bank_account",
                    "reason", "advance_outstanding", "loan_outstanding",
                    "unpaid_in_period", "unpaid_salary", "unpaid_periods",
                    "ledger_balance", "who_owes",
                ) if c in df.columns
            ]
            view = df[show_cols].rename(columns={
                "code": "Code",
                "full_name": "Name",
                "department_name": "Department",
                "employment_status": "Status",
                "joining_date": "Joined",
                "leaving_date": "Left date",
                "bank_account": "Bank account",
                "reason": "Reason",
                "advance_outstanding": "Advance",
                "loan_outstanding": "Loan",
                "unpaid_in_period": "Uncredited this period",
                "unpaid_salary": "Unpaid salary",
                "unpaid_periods": "Unpaid months",
                "ledger_balance": "Balance",
                "who_owes": "Who owes",
            })
            render_dataframe_html_table(view)
            export_df(df, "left_unpaid_salary_outstanding", "Left / Unpaid Salary Outstanding")
    elif report == "Employee History":
        emps = _emp_opts()
        if emps:
            emp = st.selectbox("Employee", list(emps.keys()))
            hist = db.report_employee_history(emps[emp])
            st.json(hist)
