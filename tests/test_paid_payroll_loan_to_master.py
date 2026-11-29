"""Paid salary loan_recovery must reduce the loan master without a second GL."""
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


def test_paid_payroll_loan_gap_attaches_to_master_without_double_apply():
    path = Path(tempfile.gettempdir()) / f"erp_loan_paid_gap_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            cur = conn.execute(
                """INSERT INTO employees(code, full_name, basic_salary, is_active, employment_status)
                   VALUES('EMP-A0516','Nawaz Gap',200000,1,'active')"""
            )
            eid = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO employee_loans(
                       document_no, employee_id, issue_date, amount, installments,
                       monthly_installment, recovered_amount, outstanding_amount,
                       reason, status
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                ("LON-0003", eid, "2026-08-20", 400000.0, 3, 133333.33,
                 266700.0, 133300.0, "test", "issued"),
            )
            loan_id = int(conn.execute(
                "SELECT id FROM employee_loans WHERE document_no='LON-0003'"
            ).fetchone()[0])
            conn.execute(
                """INSERT INTO loan_installments(
                       loan_id, installment_no, due_date, amount, recovered,
                       recovered_date, cash_document_no
                   ) VALUES(?,?,?,?,1,?,?)""",
                (loan_id, 1, "2026-10-05", 266700.0, "2026-10-05", "CR-T1"),
            )
            conn.execute(
                """INSERT INTO loan_installments(
                       loan_id, installment_no, due_date, amount, recovered
                   ) VALUES(?,?,?,?,0)""",
                (loan_id, 2, "2026-11-04", 133300.0),
            )
            cur = conn.execute(
                """INSERT INTO payroll_runs(
                       document_no, payroll_month, payroll_year, run_date, status,
                       total_gross, total_deductions, total_net
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("PAY-0066", 9, 2026, "2026-09-07", "draft", 200000, 199999.33, 0.67),
            )
            pay66 = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO payroll_lines(
                       payroll_id, employee_id, basic_salary, gross_salary,
                       advance_recovery, loan_recovery, total_deductions, net_salary,
                       paid_status, paid_amount, paid_date
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (pay66, eid, 200000, 200000, 100000, 86666.0, 199999.33, 0.67,
                 "paid", 0.67, "2026-10-20"),
            )
            cur = conn.execute(
                """INSERT INTO payroll_runs(
                       document_no, payroll_month, payroll_year, run_date, status,
                       total_gross, total_deductions, total_net
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("PAY-0067", 10, 2026, "2026-11-02", "draft", 200000, 199999.71, 0.29),
            )
            pay67 = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO payroll_lines(
                       payroll_id, employee_id, basic_salary, gross_salary,
                       advance_recovery, loan_recovery, total_deductions, net_salary,
                       paid_status, paid_amount, paid_date
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (pay67, eid, 200000, 200000, 0, 45161.0, 199999.71, 0.29,
                 "paid", 0.29, "2026-11-29"),
            )

        first = hr.apply_paid_payroll_loan_recoveries_to_master(eid)
        assert abs(first["applied_total"] - 131827.0) < 0.02, first
        assert abs(first["loan_outstanding"] - 1473.0) < 0.02, first

        second = hr.apply_paid_payroll_loan_recoveries_to_master(eid)
        assert abs(second["applied_total"] - 0.0) < 0.02, second
        assert abs(second["loan_outstanding"] - 1473.0) < 0.02, second

        with db.get_connection() as conn:
            ln = dict(conn.execute(
                """SELECT recovered_amount, outstanding_amount, status
                   FROM employee_loans WHERE id=?""",
                (loan_id,),
            ).fetchone())
            assert abs(float(ln["recovered_amount"]) - 398527.0) < 0.02, ln
            assert abs(float(ln["outstanding_amount"]) - 1473.0) < 0.02, ln
            on66 = float(conn.execute(
                """SELECT COALESCE(SUM(amount),0) FROM loan_installments
                   WHERE loan_id=? AND payroll_id=? AND recovered=1""",
                (loan_id, pay66),
            ).fetchone()[0] or 0)
            on67 = float(conn.execute(
                """SELECT COALESCE(SUM(amount),0) FROM loan_installments
                   WHERE loan_id=? AND payroll_id=? AND recovered=1""",
                (loan_id, pay67),
            ).fetchone()[0] or 0)
            assert abs(on66 - 86666.0) < 0.02, on66
            assert abs(on67 - 45161.0) < 0.02, on67
    finally:
        _cleanup(path)
