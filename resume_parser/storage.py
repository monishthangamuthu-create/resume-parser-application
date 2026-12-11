"""Local account and saved-work storage for Resume Parser Application."""

from __future__ import annotations

from datetime import datetime, timezone
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import uuid

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("RESUME_PARSER_DB", ROOT / "data" / "resume_parser.db"))
HASH_ITERATIONS = 600_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _database(db_path: str | Path | None = None):
    connection = _connect(db_path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db(db_path: str | Path | None = None) -> None:
    with _database(db_path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            member_id TEXT PRIMARY KEY,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            full_name TEXT NOT NULL,
            password_salt BLOB NOT NULL,
            password_hash BLOB NOT NULL,
            created_at TEXT NOT NULL,
            email_verified INTEGER NOT NULL DEFAULT 1,
            retention_days INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS workspaces (
            work_id TEXT PRIMARY KEY,
            member_id TEXT NOT NULL REFERENCES accounts(member_id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('in_progress','completed','archived')),
            records_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS workspaces_owner_updated
            ON workspaces(member_id, updated_at DESC);
        CREATE TABLE IF NOT EXISTS auth_tokens (
            token_hash TEXT PRIMARY KEY, member_id TEXT NOT NULL REFERENCES accounts(member_id) ON DELETE CASCADE,
            token_type TEXT NOT NULL CHECK(token_type IN ('verify','reset')), expires_at TEXT NOT NULL, consumed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT, member_id TEXT NOT NULL REFERENCES accounts(member_id) ON DELETE CASCADE,
            work_id TEXT, event_type TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(accounts)")}
        if "email_verified" not in columns:
            db.execute("ALTER TABLE accounts ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1")
        if "retention_days" not in columns:
            db.execute("ALTER TABLE accounts ADD COLUMN retention_days INTEGER NOT NULL DEFAULT 0")


def _password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS, dklen=32)


def create_account(full_name: str, email: str, password: str, db_path: str | Path | None = None, email_verified: bool = True) -> dict:
    full_name = " ".join(full_name.split()).strip()
    email = email.strip().casefold()
    if len(full_name) < 2:
        raise ValueError("Enter your name.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid email address.")
    if len(password) < 10:
        raise ValueError("Use a password with at least 10 characters.")
    salt = secrets.token_bytes(16)
    digest = _password_digest(password, salt)
    created = _now()
    with _database(db_path) as db:
        for _ in range(5):
            member_id = "RPA-" + secrets.token_hex(4).upper()
            try:
                db.execute(
                    "INSERT INTO accounts(member_id,email,full_name,password_salt,password_hash,created_at,email_verified) VALUES(?,?,?,?,?,?,?)",
                    (member_id, email, full_name, salt, digest, created, int(email_verified)),
                )
                return {"member_id": member_id, "email": email, "full_name": full_name, "created_at": created}
            except sqlite3.IntegrityError as exc:
                if "email" in str(exc).lower():
                    raise ValueError("An account with that email already exists. Sign in instead.") from exc
        raise RuntimeError("Could not allocate a member ID. Please try again.")


def authenticate(login: str, password: str, db_path: str | Path | None = None) -> dict | None:
    login = login.strip()
    if not login or not password:
        return None
    with _database(db_path) as db:
        row = db.execute(
            "SELECT member_id,email,full_name,password_salt,password_hash,created_at,email_verified FROM accounts WHERE email=? COLLATE NOCASE OR member_id=? COLLATE NOCASE",
            (login.casefold(), login.upper()),
        ).fetchone()
    if row is None:
        return None
    if not hmac.compare_digest(_password_digest(password, row["password_salt"]), row["password_hash"]):
        return None
    if not row["email_verified"]:
        return None
    return {key: row[key] for key in ("member_id", "email", "full_name", "created_at")}


def delete_account(member_id: str, password: str, db_path: str | Path | None = None) -> bool:
    user = authenticate(member_id, password, db_path)
    if user is None:
        return False
    with _database(db_path) as db:
        db.execute("DELETE FROM accounts WHERE member_id=?", (member_id,))
    return True


def save_workspace(member_id: str, title: str, status: str, records: list[dict], work_id: str | None = None, db_path: str | Path | None = None) -> str:
    if status not in {"in_progress", "completed", "archived"}:
        raise ValueError("Unsupported work status.")
    title = " ".join((title or "").split()).strip()[:120] or "Untitled resume batch"
    encoded = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    now = _now()
    with _database(db_path) as db:
        if work_id:
            result = db.execute(
                "UPDATE workspaces SET title=?,status=?,records_json=?,updated_at=?,completed_at=? WHERE work_id=? AND member_id=?",
                (title, status, encoded, now, now if status == "completed" else None, work_id, member_id),
            )
            if result.rowcount != 1:
                raise ValueError("Saved work was not found for this account.")
            return work_id
        work_id = uuid.uuid4().hex
        db.execute(
            "INSERT INTO workspaces(work_id,member_id,title,status,records_json,created_at,updated_at,completed_at) VALUES(?,?,?,?,?,?,?,?)",
            (work_id, member_id, title, status, encoded, now, now, now if status == "completed" else None),
        )
        return work_id


def list_workspaces(member_id: str, db_path: str | Path | None = None) -> list[dict]:
    with _database(db_path) as db:
        rows = db.execute(
            "SELECT work_id,title,status,records_json,created_at,updated_at,completed_at FROM workspaces WHERE member_id=? ORDER BY updated_at DESC",
            (member_id,),
        ).fetchall()
    return [{**{key: row[key] for key in ("work_id", "title", "status", "created_at", "updated_at", "completed_at")},
             "records": json.loads(row["records_json"])} for row in rows]


def get_workspace(member_id: str, work_id: str, db_path: str | Path | None = None) -> dict | None:
    return next((work for work in list_workspaces(member_id, db_path) if work["work_id"] == work_id), None)


def create_auth_token(member_id: str, token_type: str, hours: int = 1, db_path: str | Path | None = None) -> str:
    if token_type not in {"verify", "reset"}:
        raise ValueError("Unsupported account token type.")
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    from datetime import timedelta
    expires = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat(timespec="seconds")
    with _database(db_path) as db:
        db.execute("INSERT INTO auth_tokens(token_hash,member_id,token_type,expires_at) VALUES(?,?,?,?)", (digest, member_id, token_type, expires))
    return token


def consume_auth_token(token: str, token_type: str, db_path: str | Path | None = None) -> str | None:
    digest = hashlib.sha256(token.encode()).hexdigest()
    now = _now()
    with _database(db_path) as db:
        row = db.execute("SELECT member_id FROM auth_tokens WHERE token_hash=? AND token_type=? AND consumed_at IS NULL AND expires_at>?", (digest, token_type, now)).fetchone()
        if row is None:
            return None
        db.execute("UPDATE auth_tokens SET consumed_at=? WHERE token_hash=?", (now, digest))
        return row["member_id"]


def set_email_verified(member_id: str, db_path: str | Path | None = None) -> None:
    with _database(db_path) as db:
        db.execute("UPDATE accounts SET email_verified=1 WHERE member_id=?", (member_id,))


def reset_password(member_id: str, password: str, db_path: str | Path | None = None) -> None:
    if len(password) < 10:
        raise ValueError("Use a password with at least 10 characters.")
    salt = secrets.token_bytes(16)
    with _database(db_path) as db:
        db.execute("UPDATE accounts SET password_salt=?,password_hash=? WHERE member_id=?", (salt, _password_digest(password, salt), member_id))


def account_info(member_id: str, db_path: str | Path | None = None) -> dict | None:
    with _database(db_path) as db:
        row = db.execute("SELECT member_id,email,full_name,created_at,email_verified,retention_days FROM accounts WHERE member_id=?", (member_id,)).fetchone()
    return dict(row) if row else None


def find_account_by_email(email: str, db_path: str | Path | None = None) -> dict | None:
    with _database(db_path) as db:
        row = db.execute("SELECT member_id,email FROM accounts WHERE email=? COLLATE NOCASE", (email.strip(),)).fetchone()
    return dict(row) if row else None


def set_retention(member_id: str, days: int, db_path: str | Path | None = None) -> None:
    if days not in {0, 30, 90, 180, 365}:
        raise ValueError("Choose a supported retention period.")
    with _database(db_path) as db:
        db.execute("UPDATE accounts SET retention_days=? WHERE member_id=?", (days, member_id))


def purge_expired_completed(member_id: str, db_path: str | Path | None = None) -> int:
    account = account_info(member_id, db_path)
    if not account or not account["retention_days"]:
        return 0
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=account["retention_days"])).isoformat(timespec="seconds")
    with _database(db_path) as db:
        result = db.execute("DELETE FROM workspaces WHERE member_id=? AND status='completed' AND completed_at IS NOT NULL AND completed_at<?", (member_id, cutoff))
        count = result.rowcount
    if count:
        log_event(member_id, None, "retention_purge", db_path)
    return count


def delete_workspace(member_id: str, work_id: str, db_path: str | Path | None = None) -> bool:
    with _database(db_path) as db:
        result = db.execute("DELETE FROM workspaces WHERE member_id=? AND work_id=?", (member_id, work_id))
    if result.rowcount:
        log_event(member_id, work_id, "work_deleted", db_path)
    return bool(result.rowcount)


def log_event(member_id: str, work_id: str | None, event_type: str, db_path: str | Path | None = None) -> None:
    with _database(db_path) as db:
        db.execute("INSERT INTO audit_events(member_id,work_id,event_type,created_at) VALUES(?,?,?,?)", (member_id, work_id, event_type, _now()))


def list_events(member_id: str, limit: int = 50, db_path: str | Path | None = None) -> list[dict]:
    with _database(db_path) as db:
        rows = db.execute("SELECT event_type,work_id,created_at FROM audit_events WHERE member_id=? ORDER BY event_id DESC LIMIT ?", (member_id, limit)).fetchall()
    return [dict(row) for row in rows]


def export_account_data(member_id: str, db_path: str | Path | None = None) -> dict:
    info = account_info(member_id, db_path)
    if info is None:
        raise ValueError("Account was not found.")
    return {"format": "resume-parser-account-export-v1", "account": info,
            "workspaces": list_workspaces(member_id, db_path), "audit_events": list_events(member_id, 1000, db_path)}


def import_account_workspaces(member_id: str, payload: dict, db_path: str | Path | None = None) -> int:
    if payload.get("format") != "resume-parser-account-export-v1" or not isinstance(payload.get("workspaces"), list):
        raise ValueError("This backup format is not supported.")
    count = 0
    for work in payload["workspaces"]:
        if not isinstance(work, dict) or not isinstance(work.get("records"), list):
            continue
        save_workspace(member_id, str(work.get("title") or "Restored work"), work.get("status") if work.get("status") in {"in_progress", "completed", "archived"} else "in_progress", work["records"], db_path=db_path)
        count += 1
    log_event(member_id, None, "backup_restored", db_path)
    return count
