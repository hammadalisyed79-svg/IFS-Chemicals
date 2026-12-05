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


def _seed_paid_draft_loan(conn, *, code, name, doc, payroll_no, recovered, outstanding, loan_on_sheet, month=9):
    cur = conn.execute(
        """INSERT INTO employees(code, full_name, basic_salary, is_active, employment_status)
           VALUES(?,?,200000,1,'active')""",
        (code, name),
    )
    eid = int(cur.lastrowid)
    conn.execute(
        """INSERT INTO employee_loans(
               document_no, employee_id, issue_date, amount, installments,
               monthly_installment, recovered_amount, outstanding_amount,
               reason, status
           ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (doc, eid, "2026-08-20", recovered + outstanding, 2, outstanding,
         recovered, outstanding, "test", "issued"),
    )
    loan_id = int(conn.execute(
        "SELECT id FROM employee_loans WHERE document_no=?", (doc,)
    ).fetchone()[0])
    cur = conn.execute(
        """INSERT INTO payroll_runs(
               document_no, payroll_month, payroll_year, run_date, status,
               total_gross, total_deductions, total_net
           ) VALUES(?,?,?,?,?,?,?,?)""",
        (payroll_no, month, 2026, f"2026-{month:02d}-07", "draft", 200000, loan_on_sheet, 200000 - loan_on_sheet),
    )
    pid = int(cur.lastrowid)
    conn.execute(
        """INSERT INTO payroll_lines(
               payroll_id, employee_id, basic_salary, gross_salary,
               advance_recovery, loan_recovery, total_deductions, net_salary,
               paid_status, paid_amount, paid_date
           ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (pid, eid, 200000, 200000, 0, loan_on_sheet, loan_on_sheet, 200000 - loan_on_sheet,
         "paid", 200000 - loan_on_sheet, "2026-10-20"),
    )
    return eid, loan_id, pid


def test_cash_undo_does_not_unhook_paid_salary_loan():
    path = Path(tempfile.gettempdir()) / f"erp_loan_undo_paid_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            eid, loan_id, pid = _seed_paid_draft_loan(
                conn, code="EMP-U1", name="Undo Paid", doc="LON-U1",
                payroll_no="PAY-U1", recovered=0.0, outstanding=10000.0, loan_on_sheet=4000.0,
            )
            conn.execute(
                """INSERT INTO loan_installments(
                       loan_id, installment_no, due_date, amount, recovered,
                       recovered_date, payroll_id
                   ) VALUES(?,?,?,?,1,?,?)""",
                (loan_id, 1, "2026-09-07", 4000.0, "2026-09-07", pid),
            )
            conn.execute(
                "UPDATE employee_loans SET recovered_amount=4000, outstanding_amount=6000 WHERE id=?",
                (loan_id,),
            )
            undone = hr._undo_draft_payroll_loan_recoveries_for_loan(conn, loan_id)
            assert pid not in undone
            inst = dict(conn.execute(
                """SELECT recovered, payroll_id, amount FROM loan_installments
                   WHERE loan_id=? AND COALESCE(recovered,0)=1""",
                (loan_id,),
            ).fetchone())
            assert int(inst["recovered"]) == 1
            assert int(inst["payroll_id"]) == pid
            out = float(conn.execute(
                "SELECT outstanding_amount FROM employee_loans WHERE id=?", (loan_id,),
            ).fetchone()[0])
            assert abs(out - 6000.0) < 0.02, out
            assert eid
    finally:
        _cleanup(path)


def test_cash_undo_still_unhooks_unpaid_draft_loan():
    path = Path(tempfile.gettempdir()) / f"erp_loan_undo_unpaid_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            eid, loan_id, pid = _seed_paid_draft_loan(
                conn, code="EMP-U2", name="Undo Unpaid", doc="LON-U2",
                payroll_no="PAY-U2", recovered=0.0, outstanding=10000.0, loan_on_sheet=4000.0,
            )
            conn.execute(
                "UPDATE payroll_lines SET paid_status='unpaid', paid_amount=0, paid_date=NULL WHERE payroll_id=?",
                (pid,),
            )
            conn.execute(
                """INSERT INTO loan_installments(
                       loan_id, installment_no, due_date, amount, recovered,
                       recovered_date, payroll_id
                   ) VALUES(?,?,?,?,1,?,?)""",
                (loan_id, 1, "2026-09-07", 4000.0, "2026-09-07", pid),
            )
            conn.execute(
                "UPDATE employee_loans SET recovered_amount=4000, outstanding_amount=6000 WHERE id=?",
                (loan_id,),
            )
            undone = hr._undo_draft_payroll_loan_recoveries_for_loan(conn, loan_id)
            assert pid in undone
            still = conn.execute(
                """SELECT COUNT(*) FROM loan_installments
                   WHERE loan_id=? AND payroll_id=? AND COALESCE(recovered,0)=1""",
                (loan_id, pid),
            ).fetchone()[0]
            assert still == 0
            out = float(conn.execute(
                "SELECT outstanding_amount FROM employee_loans WHERE id=?", (loan_id,),
            ).fetchone()[0])
            assert abs(out - 10000.0) < 0.02, out
            assert eid
    finally:
        _cleanup(path)


def test_apply_all_employees_seals_paid_loan_and_advance_gaps():
    path = Path(tempfile.gettempdir()) / f"erp_loan_apply_all_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            e1, loan1, _p1 = _seed_paid_draft_loan(
                conn, code="EMP-A1", name="All One", doc="LON-A1",
                payroll_no="PAY-A1", recovered=0.0, outstanding=5000.0, loan_on_sheet=1200.0,
                month=9,
            )
            e2, loan2, _p2 = _seed_paid_draft_loan(
                conn, code="EMP-A2", name="All Two", doc="LON-A2",
                payroll_no="PAY-A2", recovered=0.0, outstanding=8000.0, loan_on_sheet=800.0,
                month=10,
            )
            cur = conn.execute(
                """INSERT INTO employees(code, full_name, basic_salary, is_active, employment_status)
                   VALUES('EMP-A3','All Three',50000,1,'active')"""
            )
            e3 = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO employee_advances(
                       document_no, employee_id, request_date, amount, recovered_amount,
                       outstanding_amount, monthly_recovery, status
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("ADV-A3", e3, "2026-09-01", 3000.0, 0.0, 3000.0, 1500.0, "issued"),
            )
            cur = conn.execute(
                """INSERT INTO payroll_runs(
                       document_no, payroll_month, payroll_year, run_date, status,
                       total_gross, total_deductions, total_net
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("PAY-A3", 11, 2026, "2026-11-07", "draft", 50000, 1500, 48500),
            )
            p3 = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO payroll_lines(
                       payroll_id, employee_id, basic_salary, gross_salary,
                       advance_recovery, loan_recovery, total_deductions, net_salary,
                       paid_status, paid_amount, paid_date
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (p3, e3, 50000, 50000, 1500.0, 0, 1500, 48500, "paid", 48500, "2026-10-20"),
            )

        result = hr.apply_paid_payroll_recoveries_for_all_employees()
        assert result["scanned"] == 3, result
        assert result["employees_adjusted"] == 3, result
        assert abs(result["loan_total"] - 2000.0) < 0.02, result
        assert abs(result["advance_total"] - 1500.0) < 0.02, result

        with db.get_connection() as conn:
            o1 = float(conn.execute(
                "SELECT outstanding_amount FROM employee_loans WHERE id=?", (loan1,),
            ).fetchone()[0])
            o2 = float(conn.execute(
                "SELECT outstanding_amount FROM employee_loans WHERE id=?", (loan2,),
            ).fetchone()[0])
            o3 = float(conn.execute(
                "SELECT outstanding_amount FROM employee_advances WHERE document_no='ADV-A3'",
            ).fetchone()[0])
            assert abs(o1 - 3800.0) < 0.02, o1
            assert abs(o2 - 7200.0) < 0.02, o2
            assert abs(o3 - 1500.0) < 0.02, o3
            assert e1 and e2
    finally:
        _cleanup(path)


def test_salary_before_loan_issue_does_not_clear_the_loan():
    """A 2022 salary deduction must not wipe a loan paid out in 2026."""
    path = Path(tempfile.gettempdir()) / f"erp_loan_preissue_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            cur = conn.execute(
                """INSERT INTO employees(code, full_name, basic_salary, is_active, employment_status)
                   VALUES('EMP-A0030','Atizaz',60000,1,'active')"""
            )
            eid = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO employee_loans(
                       document_no, employee_id, issue_date, amount, installments,
                       monthly_installment, recovered_amount, outstanding_amount,
                       reason, status
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                ("LON-0072", eid, "2026-11-26", 50000.0, 10, 5000.0, 0.0, 50000.0, "Loan Paid to", "issued"),
            )
            cur = conn.execute(
                """INSERT INTO payroll_runs(
                       document_no, payroll_month, payroll_year, run_date, status,
                       total_gross, total_deductions, total_net
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("PAY-0001", 1, 2022, "2022-01-31", "paid", 74800, 59820, 14980),
            )
            pay_id = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO payroll_lines(
                       payroll_id, employee_id, basic_salary, gross_salary,
                       advance_recovery, loan_recovery, total_deductions, net_salary,
                       paid_status, paid_amount, paid_date
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (pay_id, eid, 40800, 74800, 25820, 34000, 59820, 14980,
                 "paid", 14980, "2022-01-31"),
            )
        result = hr.apply_paid_payroll_loan_recoveries_to_master(eid)
        assert abs(result["applied_total"]) < 0.02, result
        assert abs(result["loan_outstanding"] - 50000.0) < 0.02, result
    finally:
        _cleanup(path)


def test_old_salary_does_not_clear_a_later_advance():
    path = Path(tempfile.gettempdir()) / f"erp_adv_preissue_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            hr.apply_hr(conn, db)
            cur = conn.execute(
                """INSERT INTO employees(code, full_name, basic_salary, is_active, employment_status)
                   VALUES('EMP-T1','Advance Guard',60000,1,'active')"""
            )
            eid = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO employee_advances(
                       document_no, employee_id, request_date, amount,
                       recovery_months, monthly_recovery, recovered_amount, outstanding_amount,
                       reason, status
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                ("ADV-T1", eid, "2026-11-21", 35000.0, 1, 35000.0, 0.0, 35000.0, "Adv Nov", "issued"),
            )
            cur = conn.execute(
                """INSERT INTO payroll_runs(
                       document_no, payroll_month, payroll_year, run_date, status,
                       total_gross, total_deductions, total_net
                   ) VALUES(?,?,?,?,?,?,?,?)""",
                ("PAY-0002", 2, 2022, "2022-02-28", "paid", 40800, 30800, 10000),
            )
            pay_id = int(cur.lastrowid)
            conn.execute(
                """INSERT INTO payroll_lines(
                       payroll_id, employee_id, basic_salary, gross_salary,
                       advance_recovery, loan_recovery, total_deductions, net_salary,
                       paid_status, paid_amount, paid_date
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (pay_id, eid, 40800, 40800, 30800, 0, 30800, 10000, "paid", 10000, "2022-02-28"),
            )
        result = hr.apply_paid_payroll_advance_recoveries_to_master(eid)
        assert abs(result["applied_total"]) < 0.02, result
        assert abs(result["advance_outstanding"] - 35000.0) < 0.02, result
    finally:
        _cleanup(path)
