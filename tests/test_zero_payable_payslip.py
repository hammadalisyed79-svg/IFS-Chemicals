"""A payslip with payable 0 (salary fully taken by the loan) can be posted."""
from __future__ import annotations

import os
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import database as db  # noqa: E402
import db_hr as hr  # noqa: E402


def _cleanup(path: Path) -> None:
    db.reset_runtime_state()
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{path}{suffix}") if suffix else path
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


def test_post_kind_allows_salary_fully_recovered():
    assert hr.payroll_line_post_kind({"gross_salary": 25000, "net_salary": 0, "loan_recovery": 25000}) == "recovery"
    assert hr.payroll_line_post_kind({"Gross": 25000, "Net": 0}) == "recovery"
    assert hr.payroll_line_post_kind({"gross_salary": 25000, "net_salary": 5000}) == "pay"
    assert hr.payroll_line_post_kind({"gross_salary": 25000, "net_salary": -100}) == "reject_negative"
    assert hr.payroll_line_post_kind({"gross_salary": 0, "net_salary": 0}) == "reject_empty"


def test_zero_payable_payslip_posts_salary_and_loan_without_cash():
    path = Path(tempfile.gettempdir()) / f"erp_zero_pay_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            eid = int(conn.execute(
                """INSERT INTO employees(code, full_name, basic_salary, is_active, employment_status)
                   VALUES('EMP-Z1','Loan Full',25000,1,'active')"""
            ).lastrowid)
            conn.execute(
                """INSERT INTO employee_loans(
                       document_no, employee_id, issue_date, amount, installments,
                       monthly_installment, recovered_amount, outstanding_amount,
                       reason, status
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                ("LON-Z1", eid, "2026-11-01", 25000.0, 1, 25000.0, 0.0, 25000.0, "test", "issued"),
            )
            pay_id = int(conn.execute(
                """INSERT INTO payroll_runs(
                       document_no, payroll_month, payroll_year, run_date, status,
                       total_gross, total_deductions, total_net
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("PAY-Z1", 11, 2026, "2026-11-30", "draft", 25000, 25000, 0),
            ).lastrowid)
            line_id = int(conn.execute(
                """INSERT INTO payroll_lines(
                       payroll_id, employee_id, basic_salary, gross_salary,
                       loan_recovery, total_deductions, net_salary, paid_status
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                (pay_id, eid, 25000, 25000, 25000, 25000, 0, "unpaid"),
            ).lastrowid)
            if not conn.execute("SELECT 1 FROM chart_of_accounts WHERE code='100180'").fetchone():
                gid = conn.execute("SELECT id FROM account_groups LIMIT 1").fetchone()[0]
                conn.execute(
                    "INSERT INTO chart_of_accounts(code, name, account_group_id, is_active) VALUES(?,?,?,1)",
                    ("100180", "ADVANCE PAYMENTS", gid),
                )

        res = hr.pay_payroll_line(line_id, None, "cash", "2026-11-30")
        assert res["recoveries_sealed"] is True
        assert res["amount"] == 0
        assert res["payment_mode"] == "recovery"

        with db.get_connection() as conn:
            paid = conn.execute(
                "SELECT paid_status, paid_amount, payment_mode FROM payroll_lines WHERE id=?",
                (line_id,),
            ).fetchone()
            assert paid[0] == "paid"
            assert float(paid[1] or 0) == 0
            assert paid[2] == "recovery"
            assert conn.execute("SELECT COUNT(*) FROM cash_payments").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM bank_payments").fetchone()[0] == 0
            gl = conn.execute(
                """SELECT a.code, g.debit, g.credit
                   FROM general_ledger g
                   JOIN chart_of_accounts a ON a.id=g.account_id
                   WHERE g.reference_type='payroll_line_accrual' AND g.reference_id=?
                   ORDER BY a.code, g.debit DESC""",
                (line_id,),
            ).fetchall()
            by_code = {}
            for code, debit, credit in gl:
                bucket = by_code.setdefault(code, {"dr": 0.0, "cr": 0.0})
                bucket["dr"] += float(debit or 0)
                bucket["cr"] += float(credit or 0)
            assert by_code["6200"]["dr"] == 25000
            assert by_code["100180"]["cr"] == 25000
            assert "2150" not in by_code
            loan = conn.execute(
                "SELECT outstanding_amount, status FROM employee_loans WHERE document_no='LON-Z1'"
            ).fetchone()
            assert float(loan[0] or 0) == 0
            assert loan[1] == "closed"
    finally:
        _cleanup(path)
