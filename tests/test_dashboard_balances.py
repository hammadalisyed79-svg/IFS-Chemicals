"""BI dashboard cash/bank/AR/AP must match Cash Book, Bank Book, and party ledgers."""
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
import db_commercial as comm  # noqa: E402


def _cleanup(path: Path) -> None:
    db.reset_runtime_state()
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{path}{suffix}") if suffix else path
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


def _gid(conn) -> int:
    row = conn.execute("SELECT id FROM account_groups WHERE group_type='asset' LIMIT 1").fetchone()
    return int(row[0])


def test_dashboard_cash_uses_live_cash_opening_not_legacy_1000():
    path = Path(tempfile.gettempdir()) / f"erp_dash_cash_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            gid = _gid(conn)
            conn.execute(
                """INSERT INTO chart_of_accounts(
                       code, name, account_group_id, opening_balance, current_balance, is_active
                   ) VALUES(?,?,?,?,?,1)""",
                ("000000", "CASH A/C", gid, 282369.0, 0, ),
            )
            conn.execute(
                "UPDATE chart_of_accounts SET opening_balance=0 WHERE code='1000'"
            )
            conn.execute(
                """INSERT INTO cash_receipts(document_no, receipt_date, description, amount)
                   VALUES(?,?,?,?)""",
                ("CR-T1", "2026-11-29", "test in", 50000.0),
            )
            conn.execute(
                """INSERT INTO cash_payments(document_no, payment_date, description, amount)
                   VALUES(?,?,?,?)""",
                ("CP-T1", "2026-11-29", "test out", 10000.0),
            )
            cash = comm._cash_balance_as_of(conn, "2026-11-29")
        assert abs(cash - 322369.0) < 0.02, cash
    finally:
        _cleanup(path)


def test_dashboard_bank_uses_habib_opening_not_legacy_11xx():
    path = Path(tempfile.gettempdir()) / f"erp_dash_bank_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            gid = _gid(conn)
            conn.execute(
                """INSERT INTO chart_of_accounts(
                       code, name, account_group_id, opening_balance, current_balance, is_active
                   ) VALUES(?,?,?,?,?,1)""",
                ("100068", "BANK AL HABIB LTD A/C NO. 27227", gid, 7_000_000.0, 0),
            )
            habib_id = int(conn.execute(
                "SELECT id FROM chart_of_accounts WHERE code='100068'"
            ).fetchone()[0])
            conn.execute(
                """INSERT INTO bank_receipts(document_no, receipt_date, description, amount, account_id)
                   VALUES(?,?,?,?,?)""",
                ("BR-T1", "2026-11-29", "in", 100_000.0, habib_id),
            )
            bank = comm._bank_balance_as_of(conn, "2026-11-29")
        assert abs(bank - 7_100_000.0) < 0.02, bank
    finally:
        _cleanup(path)


def test_dashboard_receivables_use_ledger_not_stale_current_balance():
    path = Path(tempfile.gettempdir()) / f"erp_dash_ar_{uuid.uuid4().hex}.db"
    os.environ["IFS_DB_PATH"] = str(path)
    db.DB_PATH = path
    db.reset_runtime_state()
    db.init_db()
    try:
        with db.get_connection() as conn:
            conn.execute(
                """INSERT INTO customers(code, name, opening_balance, current_balance, is_active)
                   VALUES(?,?,?,?,1)""",
                ("100014", "RAEES WAZIRABAD", 3_524_550.56, 9_999_999.0),
            )
            conn.execute(
                """INSERT INTO suppliers(code, name, opening_balance, current_balance, is_active)
                   VALUES(?,?,?,?,1)""",
                ("200002", "HORIZON PAPER", -359_317.01, 0.0),
            )
            net = db.net_dual_role_party_balances(conn)
        assert abs(net["total_receivables"] - 3_524_550.56) < 0.02, net
        assert abs(net["total_payables"] - 359_317.01) < 0.02, net
    finally:
        _cleanup(path)
