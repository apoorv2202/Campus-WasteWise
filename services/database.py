from __future__ import annotations

import sqlite3
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.environ.get('CAMPUS_WASTEWISE_DB', DATA_DIR / "campus_wastewise.db"))
UPLOAD_DIR = DATA_DIR / "uploads"

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, username TEXT NOT NULL UNIQUE,
 email TEXT UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('STUDENT','CLEANER','AUTHORITY')),
 active INTEGER NOT NULL DEFAULT 1, must_change_password INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS student_profiles (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), student_id TEXT NOT NULL UNIQUE,
 department TEXT NOT NULL, year_of_study TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cleaner_profiles (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), employee_id TEXT NOT NULL UNIQUE,
 phone TEXT, assigned_zone TEXT NOT NULL DEFAULT 'Unassigned', requested_zone TEXT
);
CREATE TABLE IF NOT EXISTS authority_profiles (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), staff_id TEXT UNIQUE,
 department TEXT, title TEXT, phone TEXT
);
CREATE TABLE IF NOT EXISTS bins (
 id INTEGER PRIMARY KEY, bin_code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, location TEXT NOT NULL,
 zone TEXT NOT NULL DEFAULT 'Campus', latitude REAL NOT NULL, longitude REAL NOT NULL,
 capacity_litres REAL, waste_category TEXT NOT NULL DEFAULT 'General waste', fill_percentage REAL NOT NULL DEFAULT 0,
 data_source TEXT NOT NULL DEFAULT 'Illustrative', active INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS bin_readings (
 id INTEGER PRIMARY KEY, bin_id INTEGER NOT NULL REFERENCES bins(id), distance REAL, fill_percentage REAL NOT NULL,
 status TEXT NOT NULL, data_source TEXT NOT NULL, recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS complaints (
 id INTEGER PRIMARY KEY, complaint_code TEXT NOT NULL UNIQUE, student_id INTEGER NOT NULL REFERENCES users(id),
 location TEXT NOT NULL, custom_location TEXT, bin_id INTEGER REFERENCES bins(id), category TEXT NOT NULL,
 description TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'Medium', status TEXT NOT NULL DEFAULT 'Reported',
 current_cleaner_id INTEGER REFERENCES users(id), deadline TEXT, submission_key TEXT UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS complaint_attachments (
 id INTEGER PRIMARY KEY, complaint_id INTEGER NOT NULL REFERENCES complaints(id), uploaded_by INTEGER NOT NULL REFERENCES users(id),
 file_path TEXT NOT NULL, attachment_type TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS assignments (
 id INTEGER PRIMARY KEY, complaint_id INTEGER NOT NULL REFERENCES complaints(id), cleaner_id INTEGER NOT NULL REFERENCES users(id),
 assigned_by INTEGER NOT NULL REFERENCES users(id), assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 assignment_status TEXT NOT NULL DEFAULT 'Active', reassignment_reason TEXT
);
CREATE TABLE IF NOT EXISTS complaint_history (
 id INTEGER PRIMARY KEY, complaint_id INTEGER NOT NULL REFERENCES complaints(id), previous_status TEXT,
 new_status TEXT NOT NULL, changed_by INTEGER NOT NULL REFERENCES users(id), notes TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS resolution_attempts (
 id INTEGER PRIMARY KEY, complaint_id INTEGER NOT NULL REFERENCES complaints(id), cleaner_id INTEGER NOT NULL REFERENCES users(id),
 resolution_notes TEXT NOT NULL, resolved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS resolution_feedback (
 id INTEGER PRIMARY KEY, resolution_attempt_id INTEGER NOT NULL REFERENCES resolution_attempts(id),
 student_id INTEGER NOT NULL REFERENCES users(id), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
 feedback TEXT, verification_result TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(resolution_attempt_id, student_id)
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY, recipient_id INTEGER NOT NULL REFERENCES users(id), complaint_id INTEGER REFERENCES complaints(id),
 title TEXT NOT NULL, message TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS validation_feedback (
 id INTEGER PRIMARY KEY, validation_user_code TEXT NOT NULL, user_category TEXT NOT NULL, feature_tested TEXT NOT NULL,
 ease_of_use INTEGER NOT NULL CHECK(ease_of_use BETWEEN 1 AND 5), usefulness INTEGER NOT NULL CHECK(usefulness BETWEEN 1 AND 5),
 feedback_received TEXT NOT NULL, problem_encountered TEXT, suggested_improvement TEXT, issue_identified TEXT,
 improvement_made TEXT, implementation_date TEXT, retest_result TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_logs (
 id INTEGER PRIMARY KEY, actor_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL,
 entity_type TEXT NOT NULL, entity_id TEXT, details TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS registration_codes (
 id INTEGER PRIMARY KEY,
 role TEXT NOT NULL CHECK(role IN ('CLEANER','AUTHORITY')),
 code_hash TEXT NOT NULL UNIQUE,
 created_by INTEGER REFERENCES users(id),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 expires_at TEXT NOT NULL,
 max_uses INTEGER NOT NULL DEFAULT 1 CHECK(max_uses > 0),
 use_count INTEGER NOT NULL DEFAULT 0,
 active INTEGER NOT NULL DEFAULT 1,
 revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_complaints_student ON complaints(student_id, created_at);
CREATE INDEX IF NOT EXISTS idx_complaints_cleaner ON complaints(current_cleaner_id, status);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status, priority);
CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications(recipient_id, is_read);
CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT OR IGNORE INTO app_meta(key,value) VALUES('session_epoch',lower(hex(randomblob(16))));
CREATE TABLE IF NOT EXISTS announcements (
 id INTEGER PRIMARY KEY, author_id INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, message TEXT NOT NULL,
 priority TEXT NOT NULL CHECK(priority IN ('Normal','Important','Urgent')),
 lifecycle TEXT NOT NULL CHECK(lifecycle IN ('Draft','Live','Archived')) DEFAULT 'Draft',
 publish_at TEXT, expires_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_announcements_visibility ON announcements(lifecycle,publish_at,expires_at);
"""


class ClosingConnection(sqlite3.Connection):
    """SQLite context manager that also closes the handle on block exit."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    db_path = Path(path) if path else DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path, timeout=15, factory=ClosingConnection)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 15000")
    return con


def init_db(path: str | Path | None = None) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / "complaints").mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / "resolutions").mkdir(parents=True, exist_ok=True)
    with connect(path) as con:
        con.executescript(SCHEMA)
        _ensure_columns(con)
        seed_bins(con)


def _ensure_columns(con: sqlite3.Connection) -> None:
    """Additive migrations; never rebuild or discard existing records."""
    migrations = {
        'cleaner_profiles': {'requested_zone': 'TEXT'},
        'complaints': {'submission_key': 'TEXT'},
        'registration_codes': {'revoked_at': 'TEXT'},
    }
    for table, columns in migrations.items():
        existing={row['name'] for row in con.execute(f'PRAGMA table_info({table})')}
        for column, definition in columns.items():
            if column not in existing:
                con.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')
    con.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_complaints_submission_key ON complaints(submission_key) WHERE submission_key IS NOT NULL')


def seed_bins(con: sqlite3.Connection) -> None:
    rows = [
        ('BIN-001','North Gate','Main Entrance',12.9248,77.4997,35,'General waste',85),
        ('BIN-002','Canteen East','College Canteen',12.9238,77.4995,50,'Wet waste',65),
        ('BIN-003','Library Walk','Central Library',12.9235,77.4978,40,'Dry waste',38),
        ('BIN-004','Sports Court','Sports Complex',12.9225,77.4984,45,'Recyclable waste',76),
        ('BIN-005','Academic Block A','Academic Block',12.9245,77.4989,40,'General waste',20),
        ('BIN-006','Residence North','Hostel A',12.9232,77.4982,50,'Wet waste',45),
        ('BIN-007','Residence East','Hostel B',12.9241,77.4985,50,'General waste',45),
        ('BIN-008','Residence South','Hostel C',12.9228,77.4992,50,'Dry waste',92),
    ]
    con.executemany("""INSERT OR IGNORE INTO bins
      (bin_code,name,location,latitude,longitude,capacity_litres,waste_category,fill_percentage,data_source)
      VALUES(?,?,?,?,?,?,?,?, 'Illustrative demo')""", rows)


def log_audit(con: sqlite3.Connection, actor_id: int, action: str, entity_type: str, entity_id=None, details='') -> None:
    con.execute("INSERT INTO audit_logs(actor_id,action,entity_type,entity_id,details) VALUES(?,?,?,?,?)",
                (actor_id, action, entity_type, str(entity_id) if entity_id is not None else None, details))


def record_complaint_update(con: sqlite3.Connection, recipient_id: int, title: str, message: str, complaint_id: int | None = None) -> None:
    """Internal compatibility journal; no email, push, or announcement delivery."""
    con.execute("INSERT INTO notifications(recipient_id,complaint_id,title,message) VALUES(?,?,?,?)",
                (recipient_id, complaint_id, title, message))


def record_role_update(con: sqlite3.Connection, role: str, title: str, message: str, complaint_id: int | None = None) -> None:
    users = con.execute("SELECT id FROM users WHERE role=? AND active=1", (role,)).fetchall()
    for user in users:
        record_complaint_update(con, user['id'], title, message, complaint_id)
