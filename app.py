from flask import (Flask, render_template, request, redirect, url_for,
<<<<<<< HEAD
                   session, flash, abort, Response, send_from_directory)
=======
                   session, flash, abort, Response, send_from_directory, g, has_app_context)
>>>>>>> 6b727c8 (logo fixed & username and password fixed)
from werkzeug.security import generate_password_hash, check_password_hash
import csv
import io
import json
import os
import re
import secrets
import sqlite3
import math
from collections import Counter
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

app = Flask(__name__)
# On Render (or any host) set a SECRET_KEY environment variable. The fallback is only for local use.
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",                         # stops other sites from posting as the logged-in user
    SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),   # Render sets RENDER=true and serves over HTTPS
)
<<<<<<< HEAD
DB_PATH = Path(__file__).with_name("internmatch.db")
=======
BUNDLED_DB = Path(__file__).with_name("internmatch.db")
# Where the database file lives. By default it sits next to app.py, which is fine on your own
# computer. On a host whose disk is wiped on every deploy/restart (e.g. Render free plan),
# every account created after the last deploy would disappear. To keep accounts safe, attach a
# persistent disk and set the DATABASE_PATH environment variable to a file on it,
# for example /var/data/internmatch.db
DB_PATH = Path(os.environ.get("DATABASE_PATH") or BUNDLED_DB)
if DB_PATH != BUNDLED_DB and not DB_PATH.exists():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if BUNDLED_DB.exists():                       # first start only: copy the bundled data across once
        import shutil
        shutil.copyfile(BUNDLED_DB, DB_PATH)

# PERMANENT storage (free): set the DATABASE_URL environment variable to a Postgres connection
# string (for example from a free Neon database). Accounts, saved internships and the tracker
# are then kept in that database and survive every restart and redeploy.
# Without DATABASE_URL the app uses the SQLite file above, exactly as before.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = bool(DATABASE_URL)
if USE_PG:
    try:
        import psycopg2
    except ImportError as exc:                    # pragma: no cover
        raise RuntimeError("DATABASE_URL is set, so psycopg2-binary must be installed "
                           "(pip install -r requirements.txt)") from exc
    DB_ERROR = (sqlite3.Error, psycopg2.Error)
    DB_INTEGRITY_ERROR = (sqlite3.IntegrityError, psycopg2.IntegrityError)
else:
    DB_ERROR = sqlite3.Error
    DB_INTEGRITY_ERROR = sqlite3.IntegrityError
>>>>>>> 6b727c8 (logo fixed & username and password fixed)

ADMIN_EMAIL = "admin@internmatch.demo"   # the admin account is created automatically
ADMIN_NAME = "Admin"
# Default admin password. Override it by setting the ADMIN_PASSWORD environment variable.
# If ADMIN_PASSWORD is set, the admin password is reset to it every time the app starts
# (handy if you forget the password).
DEFAULT_ADMIN_PASSWORD = "admin123"
PER_PAGE = 6                             # internships shown per page
LEVELS = ["Beginner", "Intermediate", "Advanced"]
STATUSES = ["Applied", "Interview", "Offer", "Rejected"]   # application tracker columns

# How the match score is built (weights in percent). A part is skipped when it does not
# apply (for example no preferred skills listed), and the rest are re-scaled to 100%.
WEIGHTS = {"Required skills": 50, "Preferred skills": 15, "Interests": 15,
           "Location": 10, "Qualification": 10}
STOP_WORDS = {"and", "the", "for", "with", "intern", "internship", "development", "developer"}


# ---------------------------------------------------------------- database
class PgRow:
    """A result row that works like sqlite3.Row: row["name"], row[0], row.keys(), dict(row)."""
    __slots__ = ("_idx", "_vals")

    def __init__(self, idx, vals):
        self._idx, self._vals = idx, tuple(vals)

    def __getitem__(self, key):
        return self._vals[self._idx[key]] if isinstance(key, str) else self._vals[key]

    def keys(self):
        return list(self._idx)

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)


class PgResult:
    def __init__(self, rows):
        self._rows, self._pos = rows, 0

    def fetchone(self):
        if self._pos < len(self._rows):
            self._pos += 1
            return self._rows[self._pos - 1]
        return None

    def fetchall(self):
        rest, self._pos = self._rows[self._pos:], len(self._rows)
        return rest

    def __iter__(self):
        return iter(self.fetchall())


_INSERT_OR_IGNORE = re.compile(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", re.I)


def to_postgres_sql(sql, params):
    """The app's queries are written for SQLite; this turns them into Postgres form."""
    if _INSERT_OR_IGNORE.search(sql):
        sql = _INSERT_OR_IGNORE.sub("INSERT INTO", sql).rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    sql = sql.replace("%", "%%")                              # a literal % must be doubled for psycopg2
    sql = re.sub(r"\bLIKE\b", "ILIKE", sql, flags=re.I)        # SQLite's LIKE ignores case, Postgres' does not
    if isinstance(params, dict):
        sql = re.sub(r":([A-Za-z_]\w*)", r"%(\1)s", sql)       # :name  ->  %(name)s
    else:
        sql = sql.replace("?", "%s")                          # ?  ->  %s
    return sql, params


class PgDB:
    """Small wrapper so the rest of the app can keep using `with get_db() as db: db.execute(...)`."""

    def __init__(self, dsn, shared=False):
        self.conn = psycopg2.connect(dsn, connect_timeout=10)
        self.shared = shared          # shared = one connection reused for the whole web request

    def execute(self, sql, params=()):
        sql, params = to_postgres_sql(sql, params)
        cur = self.conn.cursor()
        try:
            cur.execute(sql, params)
            if cur.description:
                idx = {d[0]: i for i, d in enumerate(cur.description)}
                return PgResult([PgRow(idx, r) for r in cur.fetchall()])
            return PgResult([])
        finally:
            cur.close()

    def executemany(self, sql, seq):
        sql, _ = to_postgres_sql(sql, ())
        cur = self.conn.cursor()
        try:
            cur.executemany(sql, list(seq))
        finally:
            cur.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            self.conn.rollback() if exc_type else self.conn.commit()
        finally:
            if not self.shared:
                self.conn.close()
        return False


def get_db():
    if USE_PG:
        if has_app_context():          # inside a web request: open the connection once and reuse it
            db = g.get("_pg")
            if db is None or db.conn.closed:
                db = g._pg = PgDB(DATABASE_URL, shared=True)
            return db
        return PgDB(DATABASE_URL)      # start-up work outside a request
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.teardown_appcontext
def close_shared_db(exc=None):
    db = g.pop("_pg", None)
    if db is not None and not db.conn.closed:
        db.conn.close()


def add_column_if_missing(db, table, column, definition):
    """Lets an older internmatch.db keep working after we add new columns."""
    if USE_PG:
        db.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {definition}")
        return
    columns = [r["name"] for r in db.execute(f"PRAGMA table_info({table})")]
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def ensure_admin(db):
    """Make sure the admin account exists and really is an admin.

    - No admin yet  -> create it with the default (or ADMIN_PASSWORD) password.
    - Admin exists  -> make sure is_admin=1; only change the password when
                       the ADMIN_PASSWORD environment variable is set.
    """
    env_password = os.environ.get("ADMIN_PASSWORD")
    row = db.execute("SELECT id FROM users WHERE email=?", (ADMIN_EMAIL,)).fetchone()
    if row is None:
        db.execute(
            "INSERT INTO users (name, email, password, is_admin, created_at) VALUES (?, ?, ?, 1, ?)",
            (ADMIN_NAME, ADMIN_EMAIL,
             generate_password_hash(env_password or DEFAULT_ADMIN_PASSWORD),
             date.today().isoformat()))
    else:
        db.execute("UPDATE users SET is_admin=1 WHERE id=?", (row["id"],))
        if env_password:
            db.execute("UPDATE users SET password=? WHERE id=?",
                       (generate_password_hash(env_password), row["id"]))


PG_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
        qualification TEXT DEFAULT '', skills TEXT DEFAULT '', interests TEXT DEFAULT '',
        location TEXT DEFAULT '', is_admin INTEGER DEFAULT 0, created_at TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS internships (
        id SERIAL PRIMARY KEY, title TEXT NOT NULL, company TEXT NOT NULL, domain TEXT NOT NULL,
        skills TEXT NOT NULL, location TEXT NOT NULL, level TEXT NOT NULL, description TEXT NOT NULL,
        apply_url TEXT DEFAULT '#', deadline TEXT DEFAULT '', preferred_skills TEXT DEFAULT '',
        qualification TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS saved (
        user_id INTEGER NOT NULL REFERENCES users(id), internship_id INTEGER NOT NULL REFERENCES internships(id),
        UNIQUE(user_id, internship_id))""",
    """CREATE TABLE IF NOT EXISTS applications (
        user_id INTEGER NOT NULL, internship_id INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Applied',
        notes TEXT DEFAULT '', updated_at TEXT DEFAULT '', UNIQUE(user_id, internship_id))""",
]


def import_bundled_sqlite(db):
    """First start on a brand-new Postgres database only: bring over the accounts and data that are
    in the bundled internmatch.db, so nobody has to register again. Never runs once data exists."""
    if not BUNDLED_DB.exists():
        return
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] or \
       db.execute("SELECT COUNT(*) FROM internships").fetchone()[0]:
        return
    src = sqlite3.connect(BUNDLED_DB)
    src.row_factory = sqlite3.Row
    try:
        for table in ("users", "internships", "saved", "applications"):
            try:
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
            except sqlite3.Error:
                continue
            if not rows:
                continue
            target = {r[0] for r in db.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = ? AND table_schema = current_schema()", (table,))}
            cols = [c for c in rows[0].keys() if c in target]
            db.executemany(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                [tuple(r[c] for c in cols) for r in rows])
        for table in ("users", "internships"):          # next new id must come after the imported ones
            db.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                       f"(SELECT COALESCE(MAX(id), 0) + 1 FROM {table}), false)")
    finally:
        src.close()


def init_db():
    with get_db() as db:
        if USE_PG:
            db.execute("SELECT pg_advisory_xact_lock(472911)")    # several workers may start together
            for statement in PG_SCHEMA:
                db.execute(statement)
        else:
          db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            qualification TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            interests TEXT DEFAULT '',
            location TEXT DEFAULT '',
            is_admin INTEGER DEFAULT 0,
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS internships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            domain TEXT NOT NULL,
            skills TEXT NOT NULL,
            location TEXT NOT NULL,
            level TEXT NOT NULL,
            description TEXT NOT NULL,
            apply_url TEXT DEFAULT '#',
            deadline TEXT DEFAULT '',
            preferred_skills TEXT DEFAULT '',
            qualification TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS saved (
            user_id INTEGER NOT NULL,
            internship_id INTEGER NOT NULL,
            UNIQUE(user_id, internship_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(internship_id) REFERENCES internships(id)
        );
        CREATE TABLE IF NOT EXISTS applications (
            user_id INTEGER NOT NULL,
            internship_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Applied',
            notes TEXT DEFAULT '',
            updated_at TEXT DEFAULT '',
            UNIQUE(user_id, internship_id)
        );
        """)
        # Upgrade an old database (made before these columns existed)
        add_column_if_missing(db, "users", "is_admin", "INTEGER DEFAULT 0")
        add_column_if_missing(db, "users", "created_at", "TEXT DEFAULT ''")
        add_column_if_missing(db, "internships", "deadline", "TEXT DEFAULT ''")
        add_column_if_missing(db, "internships", "preferred_skills", "TEXT DEFAULT ''")
        add_column_if_missing(db, "internships", "qualification", "TEXT DEFAULT ''")
        add_column_if_missing(db, "users", "seen_internship_id", "INTEGER")
        if USE_PG:
            import_bundled_sqlite(db)
        ensure_admin(db)

        count = db.execute("SELECT COUNT(*) FROM internships").fetchone()[0]
        if count == 0:
            def due(days):
                return (date.today() + timedelta(days=days)).isoformat()
            sample = [
                ("Python Developer Intern", "CodeCraft Labs", "Software Development", "python,sql,git", "Remote", "Beginner", "Work on small Python applications, APIs and database tasks.", "#", due(30)),
                ("Frontend Developer Intern", "PixelSpring", "Web Development", "html,css,javascript,bootstrap", "Bengaluru", "Beginner", "Build responsive pages and improve user interfaces.", "#", due(45)),
                ("Data Analyst Intern", "InsightWorks", "Data Science", "python,excel,sql,power bi", "Remote", "Beginner", "Clean datasets and create simple reports and visualisations.", "#", due(20)),
                ("Java Backend Intern", "NexGen Systems", "Software Development", "java,spring,sql,git", "Hyderabad", "Intermediate", "Assist with backend services and database integration.", "#", due(60)),
                ("Cybersecurity Intern", "SecurePath", "Cybersecurity", "networking,linux,python,security", "Pune", "Beginner", "Learn security basics and help document vulnerability checks.", "#", due(5)),
                ("UI/UX Design Intern", "BrightCanvas", "Design", "figma,wireframing,prototyping,design", "Mumbai", "Beginner", "Create wireframes and prototypes for student-focused products.", "#", due(40)),
                ("Full Stack Web Intern", "LaunchPad Tech", "Web Development", "html,css,javascript,python,flask,sql", "Remote", "Intermediate", "Build and test features across frontend and backend.", "#", due(50)),
                ("Machine Learning Intern", "DataNest", "Data Science", "python,pandas,numpy,machine learning", "Chennai", "Intermediate", "Prepare datasets and experiment with beginner ML models.", "#", due(35)),
                ("Android App Intern", "AppOrbit", "Mobile Development", "java,kotlin,android,git", "Pune", "Beginner", "Fix bugs and build small screens for an Android app.", "#", due(25)),
                ("DevOps Intern", "CloudLeaf", "Cloud & DevOps", "linux,git,docker,aws", "Remote", "Intermediate", "Help set up build pipelines and simple cloud servers.", "#", due(15)),
            ]
            db.executemany("""INSERT INTO internships
                (title, company, domain, skills, location, level, description, apply_url, deadline)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", sample)
            extras = {  # nice-to-have skills and accepted qualifications for the sample data
                "Python Developer Intern": ("flask,pandas", ""),
                "Frontend Developer Intern": ("git,react", ""),
                "Data Analyst Intern": ("tableau,statistics", "BCA, B.Sc, B.Tech, MCA"),
                "Java Backend Intern": ("docker,junit", "B.Tech, BCA, MCA"),
                "Machine Learning Intern": ("scikit-learn,statistics", "B.Tech, B.Sc, M.Tech, MCA"),
                "Full Stack Web Intern": ("git,react", ""),
                "DevOps Intern": ("python,kubernetes", "B.Tech, BCA, MCA"),
            }
            for title, (pref, qual) in extras.items():
                db.execute("UPDATE internships SET preferred_skills=?, qualification=? WHERE title=?",
                           (pref, qual, title))
        # students who existed before notifications: do not flood them with "new" roles
        db.execute("""UPDATE users SET seen_internship_id =
                      (SELECT COALESCE(MAX(id), 0) FROM internships)
                      WHERE seen_internship_id IS NULL""")


init_db()


# ---------------------------------------------------------------- helpers
def back(default_endpoint):
    """Go back to the page the form was sent from, but only if it is on this same site."""
    ref = request.referrer
    if ref:
        from urllib.parse import urlparse
        if urlparse(ref).netloc == request.host:
            return redirect(ref)
    return redirect(url_for(default_endpoint))


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def student_required(fn):
    """Student pages. The admin has its own console, so send the admin there."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("is_admin"):
            return redirect(url_for("admin"))
        return fn(*args, **kwargs)
    return login_required(wrapper)


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        with get_db() as db:
            user = db.execute("SELECT is_admin FROM users WHERE id=?",
                              (session["user_id"],)).fetchone()
        if not user:                       # account was deleted: end the old session
            session.clear()
            flash("Please log in again.", "warning")
            return redirect(url_for("login"))
        if not user["is_admin"]:
            flash("Only the admin account can open that page.", "danger")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return login_required(wrapper)


def skill_order(text):
    """'Python, SQL, python' -> ['python', 'sql'] (lowercase, no repeats, same order)."""
    seen, result = set(), []
    for s in (text or "").split(","):
        s = s.strip().lower()
        if s and s not in seen:
            seen.add(s)
            result.append(s)
    return result


def skill_list(text):
    return set(skill_order(text))


def score_internship(student_skills, internship_skills):
    """Skills-only score (kept for simple use). The full score is match_details()."""
    required = skill_list(internship_skills)
    if not required:
        return 0, []
    matched = sorted(student_skills & required)
    return round(len(matched) / len(required) * 100), matched


def _words(text):
    return set(re.findall(r"[a-z]{3,}", (text or "").lower())) - STOP_WORDS


def _tokens(text):
    return [t.strip().lower() for t in re.split(r"[,/;]", text or "") if t.strip()]


def interest_fit(interests, item):
    phrases = _tokens(interests)
    if not phrases:
        return None
    haystack = f"{item['domain']} {item['title']}".lower()
    if any(p in haystack or item["domain"].lower() in p for p in phrases):
        return 100
    return 50 if _words(" ".join(phrases)) & _words(haystack) else 0


def location_fit(student_location, place):
    loc, place = (student_location or "").strip().lower(), (place or "").strip().lower()
    if not loc:
        return None
    return 100 if ("remote" in place or loc in place or place in loc) else 0


def qualification_fit(student_q, required_q):
    required = [t.replace(".", "").replace(" ", "") for t in _tokens(required_q)]
    mine = [t.replace(".", "").replace(" ", "") for t in _tokens(student_q)]
    if not required or "any" in required or not mine:
        return None
    return 100 if any(m in r or r in m for m in mine for r in required) else 0


def match_label(score):
    if score >= 80:
        return "Excellent match"
    if score >= 60:
        return "Good match"
    if score >= 40:
        return "Fair match"
    return "Low match"


def tier_of(score):
    return "high" if score >= 60 else "mid" if score >= 40 else "low"


def match_details(user, item):
    """Weighted match between one student and one internship.

    Parts: required skills 50, preferred skills 15, interests 15, location 10,
    qualification 10. Parts that do not apply are left out and the rest re-scaled.
    """
    mine = skill_list(user["skills"])
    required = skill_list(item["skills"])
    matched = sorted(mine & required)
    preferred = skill_list(item["preferred_skills"])
    parts = {
        "Required skills": round(len(matched) / len(required) * 100) if required else 0,
        "Preferred skills": round(len(mine & preferred) / len(preferred) * 100) if preferred else None,
        "Interests": interest_fit(user["interests"], item),
        "Location": location_fit(user["location"], item["location"]),
        "Qualification": qualification_fit(user["qualification"], item["qualification"]),
    }
    used = [(k, WEIGHTS[k], v) for k, v in parts.items() if v is not None]
    total = sum(w for _, w, _ in used)
    score = round(sum(w * v for _, w, v in used) / total) if total else 0
    return {"score": score, "matched": matched,
            "parts": [{"label": k, "weight": round(w / total * 100), "pct": v} for k, w, v in used],
            "skipped": [k for k, v in parts.items() if v is None]}


def days_left(deadline):
    if not deadline:
        return None
    try:
        return (datetime.strptime(deadline, "%Y-%m-%d").date() - date.today()).days
    except ValueError:
        return None


def deadline_info(deadline):
    left = days_left(deadline)
    if left is None:
        return "No deadline", "plain"
    if left < 0:
        return "Closed", "bad"
    if left == 0:
        return "Last day today", "warn"
    if left <= 7:
        return f"{left} day{'s' if left != 1 else ''} left", "warn"
    pretty = datetime.strptime(deadline, "%Y-%m-%d").strftime("%d %b %Y")
    return f"Apply by {pretty}", "plain"


def build_card(item, user, saved_ids, tracked=None):
    """Packs one internship + its match details so templates stay simple."""
    detail = match_details(user, item)
    score, matched = detail["score"], detail["matched"]
    required = skill_order(item["skills"])
    missing = [s for s in required if s not in matched]
    mine = skill_list(user["skills"])
    loc = (user["location"] or "").strip().lower()
    place = item["location"].strip().lower()
    loc_match = bool(loc) and (loc in place or place in loc)
    label, tone = deadline_info(item["deadline"])
    return {
        "item": item,
        "score": score,
        "tier": tier_of(score),
        "label": match_label(score),
        "parts": detail["parts"],
        "skipped": detail["skipped"],
        "matched": matched,
        "required": required,
        "missing": missing,
        "preferred": [(s, s in mine) for s in skill_order(item["preferred_skills"])],
        "saved": item["id"] in saved_ids,
        "status": (tracked or {}).get(item["id"]),
        "loc_match": loc_match,
        "deadline_label": label,
        "deadline_tone": tone,
        "has_link": bool(item["apply_url"]) and item["apply_url"].strip() not in ("", "#"),
    }


def open_internships(db):
    """Internships that have no deadline or a deadline that has not passed."""
    return db.execute("""SELECT * FROM internships
        WHERE deadline IS NULL OR deadline = '' OR deadline >= ?
        ORDER BY id DESC""", (date.today().isoformat(),)).fetchall()


def saved_ids_for(db, user_id):
    return {r["internship_id"] for r in db.execute(
        "SELECT internship_id FROM saved WHERE user_id=?", (user_id,)).fetchall()}


def tracked_for(db, user_id):
    """{internship_id: status} for the student's application tracker."""
    return {r["internship_id"]: r["status"] for r in db.execute(
        "SELECT internship_id, status FROM applications WHERE user_id=?", (user_id,))}


def completeness(user):
    """Profile progress in percent: qualification, skills, interests, location."""
    return sum(1 for f in (user["qualification"], user["skills"],
                           user["interests"], user["location"]) if f) * 25


def safe_cell(value):
    """Stops spreadsheet programs from running text that starts with = + - @"""
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def csv_response(filename, header, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(x) for x in row])
    return Response(buffer.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


def read_listing_form():
    keys = ["title", "company", "domain", "skills", "location", "level", "description"]
    data = {k: request.form.get(k, "").strip() for k in keys}
    data["preferred_skills"] = request.form.get("preferred_skills", "").strip()
    data["qualification"] = request.form.get("qualification", "").strip()
    data["apply_url"] = request.form.get("apply_url", "").strip() or "#"
    data["deadline"] = request.form.get("deadline", "").strip()
    problem = None
    if not all(data[k] for k in keys):
        problem = "Please fill in every required field."
    elif data["deadline"] and days_left(data["deadline"]) is None:
        problem = "Deadline must be a valid date."
    return data, problem


# ---------------------------------------------------------------- public pages
# ---------------------------------------------------------------- installable app (PWA)
# These two routes are public (no login needed) so Chrome can read them before anyone signs in.
@app.route("/manifest.json")
def web_manifest():
    """Web App Manifest: tells Android Chrome the name, icons and colours for "Install app"."""
    manifest = {
        "id": "/",
        "name": "InternMatch",
        "short_name": "InternMatch",
        "description": "Find internships that fit your skills. Match scores, skill gaps and an application tracker.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
<<<<<<< HEAD
        "background_color": "#f2f8ff",     # splash screen colour (the app's light background)
        "theme_color": "#2563eb",          # browser bar colour (the app's brand blue)
        "icons": [
            {"src": url_for("static", filename="icons/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": url_for("static", filename="icons/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": url_for("static", filename="icons/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
=======
        "background_color": "#241a6b",     # splash screen colour (matches the new logo's navy-purple)
        "theme_color": "#2563eb",          # browser bar colour (the app's brand blue)
        "icons": [
            {"src": url_for("static", filename="icons/icon-192.png", v=2), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": url_for("static", filename="icons/icon-512.png", v=2), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": url_for("static", filename="icons/icon-maskable-512.png", v=2), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
>>>>>>> 6b727c8 (logo fixed & username and password fixed)
        ],
    }
    resp = Response(json.dumps(manifest, indent=2), mimetype="application/manifest+json")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/sw.js")
def service_worker():
    """Served from the site root so it can control every page. Never cached, so updates apply at once."""
    resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


@app.route("/")
def home():
    if session.get("is_admin"):
        return redirect(url_for("admin"))
    with get_db() as db:
        rows = open_internships(db)
        stats = {"open": len(rows),
                 "domains": len({r["domain"] for r in rows}),
                 "students": db.execute("SELECT COUNT(*) FROM users WHERE is_admin=0").fetchone()[0]}
    return render_template("home.html", stats=stats)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter all details. Password must be at least 6 characters.", "danger")
            return render_template("register.html")
        if email == ADMIN_EMAIL:
            flash("That email is reserved. Please use a different email.", "danger")
            return render_template("register.html")
        try:
            with get_db() as db:
                db.execute(
                    """INSERT INTO users (name, email, password, is_admin, created_at, seen_internship_id)
                       VALUES (?, ?, ?, ?, ?, (SELECT COALESCE(MAX(id), 0) FROM internships))""",
                    (name, email, generate_password_hash(password),
                     0, date.today().isoformat()))
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
        except DB_INTEGRITY_ERROR:
            flash("That email is already registered.", "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    role = "admin" if request.values.get("role") == "admin" else "student"
    if session.get("user_id"):
        return redirect(url_for("admin") if session.get("is_admin") else url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            # Admin accounts only work on the Admin tab. Student accounts only on the Student tab.
            if role == "admin" and not user["is_admin"]:
                flash("This is a student account. Admin login does not accept it. Use the Student tab.", "danger")
                return render_template("login.html", role=role)
            if role == "student" and user["is_admin"]:
                flash("This is an admin account. Student login does not accept it. Use the Admin tab.", "danger")
                return render_template("login.html", role=role)
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["is_admin"] = bool(user["is_admin"])
            return redirect(url_for("admin") if user["is_admin"] else url_for("dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html", role=role)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


# ---------------------------------------------------------------- student pages
@app.route("/profile", methods=["GET", "POST"])
@student_required
def profile():
    with get_db() as db:
        if request.method == "POST":
            db.execute("""UPDATE users SET qualification=?, skills=?, interests=?, location=?
                          WHERE id=?""",
                       (request.form.get("qualification", "").strip(),
                        request.form.get("skills", "").strip(),
                        request.form.get("interests", "").strip(),
                        request.form.get("location", "").strip(),
                        session["user_id"]))
            flash("Your profile has been updated.", "success")
            return redirect(url_for("dashboard"))
        user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        all_skills = Counter(s for r in db.execute("SELECT skills FROM internships")
                             for s in skill_order(r["skills"]))
    suggestions = [s for s, _ in all_skills.most_common(18)]
    return render_template("profile.html", user=user, suggestions=suggestions)


@app.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current = request.form.get("current", "")
        new = request.form.get("new", "")
        confirm = request.form.get("confirm", "")
        with get_db() as db:
            user = db.execute("SELECT password FROM users WHERE id=?",
                              (session["user_id"],)).fetchone()
            if not check_password_hash(user["password"], current):
                flash("Your current password is not correct.", "danger")
            elif len(new) < 6:
                flash("The new password must be at least 6 characters.", "danger")
            elif new != confirm:
                flash("The two new passwords do not match.", "danger")
            else:
                db.execute("UPDATE users SET password=? WHERE id=?",
                           (generate_password_hash(new), session["user_id"]))
                flash("Password changed.", "success")
                return redirect(url_for("dashboard"))
    return render_template("password.html")


@app.route("/dashboard")
@student_required
def dashboard():
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        rows = open_internships(db)
        saved_ids = saved_ids_for(db, session["user_id"])
        tracked = tracked_for(db, session["user_id"])
    student_skills = skill_list(user["skills"])
    cards = [build_card(r, user, saved_ids, tracked) for r in rows]
    cards.sort(key=lambda c: (c["score"], c["loc_match"]), reverse=True)

    # Deadline watch: saved internships (not yet applied to) closing within 7 days
    closing = sorted(
        (c for c in cards if c["saved"] and not c["status"]
         and 0 <= (days_left(c["item"]["deadline"]) if days_left(c["item"]["deadline"]) is not None else -1) <= 7),
        key=lambda c: c["item"]["deadline"])
    pipeline = Counter(tracked.values())

    # Skills that show up most often as "missing" in the open internships
    gaps = Counter(s for c in cards for s in c["missing"]).most_common(5)
    filled = sum(1 for f in (user["qualification"], user["skills"],
                             user["interests"], user["location"]) if f)
    return render_template(
        "dashboard.html", user=user, cards=cards[:6], top=cards[:5], gaps=gaps,
        skill_count=len(student_skills), open_count=len(cards),
        saved_count=len(saved_ids), best=cards[0]["score"] if cards else 0,
        completeness=filled * 25, closing=closing, pipeline=pipeline,
        applied_count=len(tracked), statuses=STATUSES)


@app.route("/internships")
@student_required
def internships():
    q = request.args.get("q", "").strip()
    domain = request.args.get("domain", "").strip()
    location = request.args.get("location", "").strip()
    level = request.args.get("level", "").strip()
    sort = request.args.get("sort", "match")
    min_match = min(max(request.args.get("min", 0, type=int), 0), 100)
    page = max(request.args.get("page", 1, type=int), 1)

    sql = "SELECT * FROM internships WHERE (deadline IS NULL OR deadline = '' OR deadline >= ?)"
    params = [date.today().isoformat()]
    if q:
        sql += " AND (title LIKE ? OR company LIKE ? OR domain LIKE ? OR location LIKE ? OR skills LIKE ?)"
        params += [f"%{q}%"] * 5
    for column, value in (("domain", domain), ("location", location), ("level", level)):
        if value:
            sql += f" AND {column} = ?"
            params.append(value)

    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        rows = db.execute(sql, params).fetchall()
        saved_ids = saved_ids_for(db, session["user_id"])
        tracked = tracked_for(db, session["user_id"])
        domains = [r[0] for r in db.execute("SELECT DISTINCT domain FROM internships ORDER BY domain")]
        locations = [r[0] for r in db.execute("SELECT DISTINCT location FROM internships ORDER BY location")]

    student_skills = skill_list(user["skills"])
    cards = [build_card(r, user, saved_ids, tracked) for r in rows]
    if min_match:
        cards = [c for c in cards if c["score"] >= min_match]
    if sort == "new":
        cards.sort(key=lambda c: c["item"]["id"], reverse=True)
    elif sort == "deadline":
        cards.sort(key=lambda c: (days_left(c["item"]["deadline"]) is None,
                                  days_left(c["item"]["deadline"]) or 0))
    else:
        cards.sort(key=lambda c: (c["score"], c["loc_match"]), reverse=True)

    total = len(cards)
    pages = max(math.ceil(total / PER_PAGE), 1)
    page = min(page, pages)
    shown = cards[(page - 1) * PER_PAGE: page * PER_PAGE]
    filters = {"q": q, "domain": domain, "location": location, "level": level, "sort": sort,
               "min": min_match or ""}
    return render_template("internships.html", cards=shown, total=total, page=page,
                           pages=pages, filters=filters, domains=domains,
                           locations=locations, levels=LEVELS,
                           has_filters=any([q, domain, location, level, min_match]))


@app.route("/save/<int:internship_id>", methods=["POST"])
@student_required
def save_internship(internship_id):
    with get_db() as db:
        exists = db.execute("SELECT id FROM internships WHERE id=?", (internship_id,)).fetchone()
        if exists:
            db.execute("INSERT OR IGNORE INTO saved (user_id, internship_id) VALUES (?, ?)",
                       (session["user_id"], internship_id))
    flash("Saved. You can find it on your Saved page.", "success")
    return back("dashboard")


@app.route("/unsave/<int:internship_id>", methods=["POST"])
@student_required
def unsave_internship(internship_id):
    with get_db() as db:
        db.execute("DELETE FROM saved WHERE user_id=? AND internship_id=?",
                   (session["user_id"], internship_id))
    flash("Removed from your saved list.", "info")
    return back("saved")


@app.route("/saved")
@student_required
def saved():
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        rows = db.execute("""SELECT i.* FROM internships i JOIN saved s
            ON i.id=s.internship_id WHERE s.user_id=? ORDER BY i.title""",
            (session["user_id"],)).fetchall()
        tracked = tracked_for(db, session["user_id"])
    student_skills = skill_list(user["skills"])
    ids = {r["id"] for r in rows}
    cards = [build_card(r, user, ids, tracked) for r in rows]
    return render_template("saved.html", cards=cards)


# ---- application tracker + one-click skill add
@app.route("/tracker")
@student_required
def tracker():
    with get_db() as db:
        rows = db.execute("""SELECT a.status, a.notes, a.updated_at, i.* FROM applications a
            JOIN internships i ON i.id = a.internship_id
            WHERE a.user_id=? ORDER BY a.updated_at DESC, i.title""",
            (session["user_id"],)).fetchall()
        saved_rows = db.execute("""SELECT i.* FROM internships i JOIN saved s ON i.id=s.internship_id
            WHERE s.user_id=? AND i.id NOT IN (SELECT internship_id FROM applications WHERE user_id=?)
            ORDER BY i.title""", (session["user_id"], session["user_id"])).fetchall()
    columns = {st: [r for r in rows if r["status"] == st] for st in STATUSES}
    return render_template("tracker.html", columns=columns, saved_rows=saved_rows,
                           total=len(rows), statuses=STATUSES, deadline_info=deadline_info)


@app.route("/track/<int:internship_id>", methods=["POST"])
@student_required
def track_internship(internship_id):
    status = request.form.get("status", "Applied")
    if status not in STATUSES:
        status = "Applied"
    notes = request.form.get("notes")
    with get_db() as db:
        if not db.execute("SELECT id FROM internships WHERE id=?", (internship_id,)).fetchone():
            abort(404)
        db.execute("""INSERT INTO applications (user_id, internship_id, status, notes, updated_at)
                      VALUES (?, ?, ?, ?, ?)
                      ON CONFLICT(user_id, internship_id) DO UPDATE SET
                        status=excluded.status, updated_at=excluded.updated_at""",
                   (session["user_id"], internship_id, status, (notes or "").strip(),
                    date.today().isoformat()))
        if notes is not None:
            db.execute("UPDATE applications SET notes=? WHERE user_id=? AND internship_id=?",
                       (notes.strip()[:500], session["user_id"], internship_id))
    flash(f"Marked as {status.lower()}. Track it on your Tracker page.", "success")
    return back("tracker")


@app.route("/track/<int:internship_id>/remove", methods=["POST"])
@student_required
def untrack_internship(internship_id):
    with get_db() as db:
        db.execute("DELETE FROM applications WHERE user_id=? AND internship_id=?",
                   (session["user_id"], internship_id))
    flash("Removed from your tracker.", "info")
    return back("tracker")


@app.route("/skills/add", methods=["POST"])
@student_required
def add_skill():
    new = request.form.get("skill", "").strip().lower()
    if new:
        with get_db() as db:
            user = db.execute("SELECT skills FROM users WHERE id=?", (session["user_id"],)).fetchone()
            skills = skill_order(user["skills"])
            if new not in skills:
                skills.append(new)
                db.execute("UPDATE users SET skills=? WHERE id=?",
                           (", ".join(skills), session["user_id"]))
        flash(f"Added “{new}” to your skills. Your match scores are updated.", "success")
    return back("profile")


# ---- notifications (deadline reminders + new strong matches)
def notifications_for(db, user):
    saved = saved_ids_for(db, user["id"])
    tracked = tracked_for(db, user["id"])
    seen = user["seen_internship_id"] or 0
    deadlines, fresh = [], []
    for r in open_internships(db):
        left = days_left(r["deadline"])
        if r["id"] in saved and r["id"] not in tracked and left is not None and 0 <= left <= 7:
            when = "today" if left == 0 else f"in {left} day{'s' if left != 1 else ''}"
            deadlines.append({"icon": "⏰", "tone": "warn", "id": r["id"], "sort": left, "q": r["title"],
                              "title": f"{r['title']} closes {when}",
                              "sub": f"{r['company']} · you saved it but have not applied yet"})
        elif r["id"] > seen:
            score = match_details(user, r)["score"]
            if score >= 60:
                fresh.append({"icon": "✨", "tone": "good", "id": r["id"], "sort": -score, "q": r["title"],
                              "title": f"New {score}% match: {r['title']}",
                              "sub": f"{r['company']} · {r['location']}"})
    return sorted(deadlines, key=lambda n: n["sort"]) + sorted(fresh, key=lambda n: n["sort"])


@app.context_processor
def inject_notification_count():
    if session.get("user_id") and not session.get("is_admin"):
        try:
            with get_db() as db:
                user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
                if user:
                    return {"notif_count": len(notifications_for(db, user))}
        except DB_ERROR:
            pass
    return {"notif_count": 0}


@app.route("/notifications")
@student_required
def notifications():
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        items = notifications_for(db, user)
        # opening this page marks the current internships as seen
        db.execute("UPDATE users SET seen_internship_id=(SELECT COALESCE(MAX(id), 0) FROM internships) WHERE id=?",
                   (session["user_id"],))
    return render_template("notifications.html", items=items)


# ---------------------------------------------------------------- admin pages
def status_of(deadline):
    left = days_left(deadline)
    if left is None:
        return "No deadline"
    return "Closed" if left < 0 else "Open"


@app.route("/admin")
@admin_required
def admin():
    today = date.today()
    week_ago = (today - timedelta(days=7)).isoformat()
    with get_db() as db:
        users = db.execute("SELECT * FROM users WHERE is_admin=0").fetchall()
        rows = db.execute("SELECT * FROM internships ORDER BY id DESC").fetchall()
        app_total = db.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
        popular = db.execute("""SELECT i.id, i.title, i.company, COUNT(*) AS n FROM (
                 SELECT internship_id, user_id FROM saved UNION
                 SELECT internship_id, user_id FROM applications) x
               JOIN internships i ON i.id = x.internship_id
               GROUP BY i.id ORDER BY n DESC LIMIT 5""").fetchall()
    closed = [r for r in rows if status_of(r["deadline"]) == "Closed"]
    soon = sorted((r for r in rows if r["deadline"] and 0 <= (days_left(r["deadline"]) or -1) <= 7),
                  key=lambda r: r["deadline"])
    no_skills = sum(1 for u in users if not u["skills"])
    return render_template(
        "admin.html", students=len(users),
        new_week=sum(1 for u in users if u["created_at"] and u["created_at"] >= week_ago),
        no_skills=no_skills,
        avg_complete=round(sum(completeness(u) for u in users) / len(users)) if users else 0,
        total=len(rows), open_count=len(rows) - len(closed), closed_count=len(closed),
        soon=soon, recent=rows[:5], app_total=app_total, popular=popular)


@app.route("/admin/internships")
@admin_required
def admin_internships():
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "all")
    sql, params = "SELECT * FROM internships", []
    if q:
        sql += " WHERE title LIKE ? OR company LIKE ? OR domain LIKE ?"
        params = [f"%{q}%"] * 3
    with get_db() as db:
        rows = db.execute(sql + " ORDER BY id DESC", params).fetchall()
    with get_db() as db:
        interest = {r[0]: r[1] for r in db.execute(
            """SELECT internship_id, COUNT(DISTINCT user_id) FROM (
                 SELECT internship_id, user_id FROM saved
                 UNION SELECT internship_id, user_id FROM applications) x
               GROUP BY internship_id""")}
    everything = [{"item": r, "status": status_of(r["deadline"]),
                   "interest": interest.get(r["id"], 0)} for r in rows]
    counts = {"all": len(everything),
              "open": sum(1 for x in everything if x["status"] != "Closed"),
              "closed": sum(1 for x in everything if x["status"] == "Closed")}
    if show == "open":
        listings = [x for x in everything if x["status"] != "Closed"]
    elif show == "closed":
        listings = [x for x in everything if x["status"] == "Closed"]
    else:
        show, listings = "all", everything
    return render_template("admin_internships.html", listings=listings, q=q,
                           show=show, counts=counts)


def rank_candidates(db, internship):
    """Students ranked by how well they match one internship."""
    required = skill_order(internship["skills"])
    saved = {r[0] for r in db.execute("SELECT user_id FROM saved WHERE internship_id=?", (internship["id"],))}
    applied = {r["user_id"]: r["status"] for r in db.execute(
        "SELECT user_id, status FROM applications WHERE internship_id=?", (internship["id"],))}
    out = []
    for u in db.execute("SELECT * FROM users WHERE is_admin=0").fetchall():
        d = match_details(u, internship)
        score, matched = d["score"], d["matched"]
        out.append({"user": u, "score": score, "matched": matched,
                    "missing": [s for s in required if s not in matched],
                    "tier": tier_of(score),
                    "saved": u["id"] in saved, "status": applied.get(u["id"])})
    out.sort(key=lambda c: (c["status"] is not None, c["saved"], c["score"]), reverse=True)
    return out


@app.route("/admin/internships/<int:internship_id>/candidates")
@admin_required
def admin_candidates(internship_id):
    with get_db() as db:
        item = db.execute("SELECT * FROM internships WHERE id=?", (internship_id,)).fetchone()
        if not item:
            abort(404)
        people = rank_candidates(db, item)
    return render_template("admin_candidates.html", item=item, people=people,
                           strong=sum(1 for p in people if p["score"] >= 60),
                           interested=sum(1 for p in people if p["saved"] or p["status"]))


@app.route("/admin/internships/<int:internship_id>/candidates.csv")
@admin_required
def export_candidates(internship_id):
    with get_db() as db:
        item = db.execute("SELECT * FROM internships WHERE id=?", (internship_id,)).fetchone()
        if not item:
            abort(404)
        people = rank_candidates(db, item)
    return csv_response(f"candidates-{internship_id}.csv",
        ["Name", "Email", "Match %", "Matched skills", "Missing skills", "Saved", "Application status"],
        [(p["user"]["name"], p["user"]["email"], p["score"], ", ".join(p["matched"]),
          ", ".join(p["missing"]), "Yes" if p["saved"] else "", p["status"] or "") for p in people])


@app.route("/admin/internships/new", methods=["GET", "POST"])
@admin_required
def admin_new():
    form = {}
    if request.method == "POST":
        form, problem = read_listing_form()
        if problem:
            flash(problem, "danger")
        else:
            with get_db() as db:
                db.execute("""INSERT INTO internships
                    (title, company, domain, skills, location, level, description, apply_url, deadline,
                     preferred_skills, qualification)
                    VALUES (:title, :company, :domain, :skills, :location, :level,
                            :description, :apply_url, :deadline, :preferred_skills, :qualification)""", form)
            flash("Internship added.", "success")
            return redirect(url_for("admin_internships"))
    return render_template("admin_new.html", item=form, levels=LEVELS)


@app.route("/admin/edit/<int:internship_id>", methods=["GET", "POST"])
@admin_required
def edit_internship(internship_id):
    with get_db() as db:
        row = db.execute("SELECT * FROM internships WHERE id=?", (internship_id,)).fetchone()
        if not row:
            abort(404)
        if request.method == "POST":
            form, problem = read_listing_form()
            if problem:
                flash(problem, "danger")
                row = {**form, "id": internship_id}
            else:
                form["id"] = internship_id
                db.execute("""UPDATE internships SET title=:title, company=:company,
                    domain=:domain, skills=:skills, location=:location, level=:level,
                    description=:description, apply_url=:apply_url, deadline=:deadline,
                    preferred_skills=:preferred_skills, qualification=:qualification
                    WHERE id=:id""", form)
                flash("Internship updated.", "success")
                return redirect(url_for("admin_internships"))
    return render_template("admin_edit.html", item=row, levels=LEVELS)


@app.route("/admin/internships/<int:internship_id>/reopen", methods=["POST"])
@admin_required
def reopen_internship(internship_id):
    new_deadline = (date.today() + timedelta(days=30)).isoformat()
    with get_db() as db:
        db.execute("UPDATE internships SET deadline=? WHERE id=?", (new_deadline, internship_id))
    flash(f"Deadline moved to {new_deadline}. Students can see it again.", "success")
    return back("admin_internships")


@app.route("/admin/delete/<int:internship_id>", methods=["POST"])
@admin_required
def delete_internship(internship_id):
    with get_db() as db:
        db.execute("DELETE FROM saved WHERE internship_id=?", (internship_id,))
        db.execute("DELETE FROM applications WHERE internship_id=?", (internship_id,))
        db.execute("DELETE FROM internships WHERE id=?", (internship_id,))
    flash("Internship deleted.", "info")
    return redirect(url_for("admin_internships"))


@app.route("/admin/internships/delete-closed", methods=["POST"])
@admin_required
def delete_closed():
    today = date.today().isoformat()
    with get_db() as db:
        ids = [r["id"] for r in db.execute(
            "SELECT id FROM internships WHERE deadline IS NOT NULL AND deadline != '' AND deadline < ?",
            (today,))]
        for i in ids:
            db.execute("DELETE FROM saved WHERE internship_id=?", (i,))
            db.execute("DELETE FROM applications WHERE internship_id=?", (i,))
            db.execute("DELETE FROM internships WHERE id=?", (i,))
    flash(f"Deleted {len(ids)} closed internship{'s' if len(ids) != 1 else ''}.", "info")
    return redirect(url_for("admin_internships"))


@app.route("/admin/students")
@admin_required
def admin_students():
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "all")
    sql, params = "SELECT * FROM users WHERE is_admin=0", []
    if q:
        sql += " AND (name LIKE ? OR email LIKE ?)"
        params = [f"%{q}%", f"%{q}%"]
    with get_db() as db:
        users = db.execute(sql + " ORDER BY name", params).fetchall()
    rows = [{"user": u, "skills": skill_order(u["skills"]), "done": completeness(u)} for u in users]
    counts = {"all": len(rows),
              "noskills": sum(1 for r in rows if not r["skills"]),
              "incomplete": sum(1 for r in rows if r["done"] < 100)}
    if show == "noskills":
        rows = [r for r in rows if not r["skills"]]
    elif show == "incomplete":
        rows = [r for r in rows if r["done"] < 100]
    else:
        show = "all"
    return render_template("admin_students.html", students=rows, q=q, show=show, counts=counts)


@app.route("/admin/students/<int:user_id>")
@admin_required
def admin_student(user_id):
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id=? AND is_admin=0", (user_id,)).fetchone()
        if not user:
            abort(404)
        rows = open_internships(db)
    skills = skill_list(user["skills"])
    cards = [build_card(r, user, set()) for r in rows]
    cards.sort(key=lambda c: (c["score"], c["loc_match"]), reverse=True)
    return render_template("admin_student.html", user=user, skills=skill_order(user["skills"]),
                           done=completeness(user), top=cards[:5])


@app.route("/admin/students/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def admin_reset_password(user_id):
    temp = secrets.token_urlsafe(6)
    with get_db() as db:
        user = db.execute("SELECT name FROM users WHERE id=? AND is_admin=0", (user_id,)).fetchone()
        if not user:
            abort(404)
        db.execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(temp), user_id))
    flash(f"Temporary password for {user['name']}: {temp}  (shown once). "
          "Give it to the student and ask them to change it after logging in.", "success")
    return redirect(url_for("admin_student", user_id=user_id))


@app.route("/admin/students/<int:user_id>/delete", methods=["POST"])
@admin_required
def admin_delete_student(user_id):
    with get_db() as db:
        user = db.execute("SELECT name FROM users WHERE id=? AND is_admin=0", (user_id,)).fetchone()
        if not user:
            abort(404)
        db.execute("DELETE FROM saved WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM applications WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM users WHERE id=?", (user_id,))
    flash(f"Student account for {user['name']} was deleted.", "info")
    return redirect(url_for("admin_students"))


@app.route("/admin/insights")
@admin_required
def admin_insights():
    with get_db() as db:
        rows = open_internships(db)
        users = db.execute("SELECT skills FROM users WHERE is_admin=0").fetchall()
    n = len(users)
    wanted = Counter(s for r in rows for s in skill_order(r["skills"]))
    have = Counter(s for u in users for s in skill_order(u["skills"]))
    domains = Counter(r["domain"] for r in rows)

    def bars(counter, limit=8):
        top = counter.most_common(limit)
        biggest = top[0][1] if top else 1
        return [{"name": k, "n": v, "pct": round(v / biggest * 100)} for k, v in top]

    gaps = []
    for skill, need in wanted.most_common():
        owners = have.get(skill, 0)
        if n and owners / n < 0.5:
            gaps.append({"name": skill, "need": need, "have": owners,
                         "pct": round(owners / n * 100)})
    return render_template("admin_insights.html", students=n, open_count=len(rows),
                           wanted=bars(wanted), common=bars(have), domains=bars(domains, 10),
                           gaps=gaps[:8])


@app.route("/admin/export/students.csv")
@admin_required
def export_students():
    with get_db() as db:
        users = db.execute("SELECT * FROM users WHERE is_admin=0 ORDER BY name").fetchall()
    return csv_response("students.csv",
        ["Name", "Email", "Qualification", "Location", "Interests", "Skills", "Joined"],
        [(u["name"], u["email"], u["qualification"], u["location"], u["interests"],
          u["skills"], u["created_at"]) for u in users])


@app.route("/admin/export/internships.csv")
@admin_required
def export_internships():
    with get_db() as db:
        rows = db.execute("SELECT * FROM internships ORDER BY id").fetchall()
    return csv_response("internships.csv",
        ["Title", "Company", "Domain", "Skills", "Location", "Level", "Deadline", "Apply link", "Status"],
        [(r["title"], r["company"], r["domain"], r["skills"], r["location"], r["level"],
          r["deadline"], r["apply_url"], status_of(r["deadline"])) for r in rows])


# ---------------------------------------------------------------- accuracy test (admin)
# A small hand-labelled test set: 5 demo students x 7 internships = 35 pairs.
# "relevant" is a human judgement of which roles each student should be matched with.
EVAL_INTERNSHIPS = [
    {"title": "Python Developer Intern", "domain": "Software Development", "skills": "python,sql,git"},
    {"title": "Frontend Developer Intern", "domain": "Web Development", "skills": "html,css,javascript,bootstrap"},
    {"title": "Data Analyst Intern", "domain": "Data Science", "skills": "python,excel,sql,power bi"},
    {"title": "Java Backend Intern", "domain": "Software Development", "skills": "java,spring,sql,git"},
    {"title": "UI/UX Design Intern", "domain": "Design", "skills": "figma,wireframing,prototyping,design"},
    {"title": "Full Stack Web Intern", "domain": "Web Development", "skills": "html,css,javascript,python,flask,sql"},
    {"title": "DevOps Intern", "domain": "Cloud & DevOps", "skills": "linux,git,docker,aws"},
]
EVAL_STUDENTS = [
    {"name": "Web beginner", "skills": "html, css, javascript, bootstrap, git", "interests": "web development", "relevant": {1, 5}},
    {"name": "Data beginner", "skills": "python, sql, excel, pandas", "interests": "data science", "relevant": {0, 2}},
    {"name": "Java learner", "skills": "java, spring, sql, git", "interests": "software development", "relevant": {3}},
    {"name": "Designer", "skills": "figma, wireframing, prototyping, design", "interests": "design", "relevant": {4}},
    {"name": "Cloud beginner", "skills": "linux, git, docker, aws", "interests": "cloud & devops", "relevant": {6}},
]


def run_evaluation(threshold):
    tp = fp = fn = tn = 0
    grid = []
    for st in EVAL_STUDENTS:
        user = {"skills": st["skills"], "interests": st["interests"], "location": "", "qualification": ""}
        row = []
        for i, it in enumerate(EVAL_INTERNSHIPS):
            item = {**it, "preferred_skills": "", "qualification": "", "location": "Remote"}
            score = match_details(user, item)["score"]
            predicted, expected = score >= threshold, i in st["relevant"]
            tp += predicted and expected
            fp += predicted and not expected
            fn += (not predicted) and expected
            tn += (not predicted) and not expected
            row.append({"score": score, "predicted": predicted, "expected": expected,
                        "correct": predicted == expected})
        grid.append({"name": st["name"], "cells": row})
    total = tp + fp + fn + tn
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "total": total,
            "accuracy": round((tp + tn) / total * 100, 1), "precision": round(precision * 100, 1),
            "recall": round(recall * 100, 1), "f1": round(f1 * 100, 1), "grid": grid}


@app.route("/admin/evaluation")
@admin_required
def admin_evaluation():
    threshold = min(max(request.args.get("t", 55, type=int), 10), 95)
    result = run_evaluation(threshold)
    sweep = [dict(t=t, **{k: run_evaluation(t)[k] for k in ("accuracy", "precision", "recall", "f1")})
             for t in range(40, 85, 5)]
    return render_template("admin_evaluation.html", r=result, t=threshold, sweep=sweep,
                           internships=EVAL_INTERNSHIPS, positives=sum(len(x["relevant"]) for x in EVAL_STUDENTS))


if __name__ == "__main__":
    app.run(debug=True)
