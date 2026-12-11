import os
import re
import json
import time
import html
import hashlib
import secrets
import smtplib
import threading
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from functools import wraps

import pymysql
from pymysql.cursors import DictCursor

from flask import (
    Flask, render_template, request, jsonify,
    send_from_directory, session, redirect
)
from werkzeug.security import generate_password_hash, check_password_hash
from pywebpush import webpush, WebPushException

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


# =====================================================
# KONFIGURASI
# =====================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path):
    """Baca file .env sederhana (KEY=VALUE). Tidak menimpa variabel yang sudah ada."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key, value = key.strip(), value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                os.environ.setdefault(key, value)
    except FileNotFoundError:
        pass


load_dotenv(os.path.join(BASE_DIR, ".env"))


def load_secret_key():
    """SECRET_KEY dari environment; kalau tidak ada, dibuat sekali lalu disimpan di .secret_key."""
    key = os.getenv("SECRET_KEY")
    if key:
        return key

    path = os.path.join(BASE_DIR, ".secret_key")
    try:
        with open(path, encoding="utf-8") as f:
            saved = f.read().strip()
            if saved:
                return saved
    except FileNotFoundError:
        pass

    key = secrets.token_hex(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key)
    return key


app = Flask(__name__)
app.secret_key = load_secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Isi COOKIE_SECURE=1 di server (HTTPS). Biarkan kosong untuk localhost.
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)

try:
    APP_TZ = ZoneInfo(os.getenv("APP_TZ", "Asia/Jakarta")) if ZoneInfo else None
except Exception:  # tzdata belum terpasang
    APP_TZ = None


def today():
    """Tanggal hari ini menurut zona waktu aplikasi (default WIB), bukan zona server."""
    return datetime.now(APP_TZ).date() if APP_TZ else date.today()


SAMPLE_COURSES = [
    "Probabilitas dan Statistika",
    "Pemrograman Web",
    "UI/UX",
    "Etika Profesi",
    "Jaringan Komputer",
    "Basis Data",
    "Struktur Data",
    "Kecerdasan Buatan",
    "Kalkulus",
]

DEFAULT_SETTINGS = {
    "enabled": True,
    "email": "",
    "days_before": 3,
    "every": 1,
    "unit": "hari",
}


# =====================================================
# DATABASE
# =====================================================

def db_connection():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "taskly"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
    )


SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nama VARCHAR(100) NOT NULL,
        email VARCHAR(190) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mata_kuliah (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NULL,
        nama VARCHAR(150) NOT NULL,
        UNIQUE KEY uq_mk_user_nama (user_id, nama),
        CONSTRAINT fk_mk_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tugas (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NULL,
        nama VARCHAR(150) NOT NULL,
        mata_kuliah VARCHAR(150) NOT NULL,
        deskripsi TEXT,
        tanggal_pemberian DATE NOT NULL,
        deadline DATE NOT NULL,
        kesulitan INT NOT NULL,
        status INT NOT NULL DEFAULT 0,
        tanggal_selesai DATE NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        KEY idx_tugas_user (user_id),
        CONSTRAINT fk_tugas_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_settings (
        user_id INT PRIMARY KEY,
        enabled TINYINT NOT NULL DEFAULT 1,
        email VARCHAR(190) NOT NULL DEFAULT '',
        days_before INT NOT NULL DEFAULT 3,
        every_n INT NOT NULL DEFAULT 1,
        unit VARCHAR(10) NOT NULL DEFAULT 'hari',
        CONSTRAINT fk_set_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS push_subscriptions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        endpoint_hash CHAR(64) NOT NULL UNIQUE,
        endpoint TEXT NOT NULL,
        p256dh VARCHAR(255) NOT NULL,
        auth VARCHAR(255) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        KEY idx_push_user (user_id),
        CONSTRAINT fk_push_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS reminder_log (
        user_id INT NOT NULL,
        log_key VARCHAR(100) NOT NULL,
        sent_at BIGINT NOT NULL,
        PRIMARY KEY (user_id, log_key),
        CONSTRAINT fk_log_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
]


def _column_exists(cur, table, column):
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    return cur.fetchone()["n"] > 0


def _migrate_legacy(cur):
    """Tabel lama (versi satu pengguna) tidak punya user_id. Tambahkan tanpa menghapus data."""
    if not _column_exists(cur, "tugas", "user_id"):
        cur.execute("ALTER TABLE tugas ADD COLUMN user_id INT NULL, ADD INDEX idx_tugas_user (user_id)")
        try:
            cur.execute(
                "ALTER TABLE tugas ADD CONSTRAINT fk_tugas_user "
                "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE"
            )
        except pymysql.MySQLError as e:
            print("FK tugas dilewati:", e)

    if not _column_exists(cur, "mata_kuliah", "user_id"):
        # Hapus UNIQUE lama di kolom nama saja (nama harus unik per user, bukan global).
        cur.execute(
            """
            SELECT index_name FROM information_schema.statistics
            WHERE table_schema = DATABASE() AND table_name = 'mata_kuliah'
              AND non_unique = 0 AND index_name <> 'PRIMARY'
            GROUP BY index_name
            HAVING COUNT(*) = 1 AND MAX(column_name) = 'nama'
            """
        )
        for row in cur.fetchall():
            cur.execute("ALTER TABLE mata_kuliah DROP INDEX `%s`" % row["index_name"].replace("`", ""))

        cur.execute("ALTER TABLE mata_kuliah ADD COLUMN user_id INT NULL")
        cur.execute("ALTER TABLE mata_kuliah ADD UNIQUE KEY uq_mk_user_nama (user_id, nama)")
        try:
            cur.execute(
                "ALTER TABLE mata_kuliah ADD CONSTRAINT fk_mk_user "
                "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE"
            )
        except pymysql.MySQLError as e:
            print("FK mata_kuliah dilewati:", e)


def init_db():
    """Buat tabel yang belum ada dan migrasikan tabel lama. Aman dijalankan berkali-kali."""
    with db_connection() as conn:
        with conn.cursor() as cur:
            for statement in SCHEMA:
                cur.execute(statement)
            _migrate_legacy(cur)


_db_ready = False
_db_lock = threading.Lock()


def ensure_db():
    global _db_ready
    if _db_ready:
        return
    with _db_lock:
        if not _db_ready:
            init_db()
            _db_ready = True


@app.before_request
def _prepare():
    ensure_db()


# =====================================================
# AUTENTIKASI
# =====================================================

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DUMMY_HASH = generate_password_hash("tidak-dipakai")

_attempts = {}
_attempts_lock = threading.Lock()
MAX_ATTEMPTS = 8
WINDOW_SECONDS = 600


def _rate_key(email):
    return f"{request.remote_addr}|{email}"


def _is_blocked(key):
    now = time.time()
    with _attempts_lock:
        recent = [t for t in _attempts.get(key, []) if now - t < WINDOW_SECONDS]
        _attempts[key] = recent
        return len(recent) >= MAX_ATTEMPTS


def _register_failure(key):
    with _attempts_lock:
        _attempts.setdefault(key, []).append(time.time())


def current_user_id():
    return session.get("uid")


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user_id():
            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "Sesi berakhir. Silakan login kembali.",
                    "login": True,
                }), 401
            return redirect("/login")
        return view(*args, **kwargs)
    return wrapper


@app.before_request
def csrf_guard():
    # Header kustom tidak bisa dikirim lintas situs tanpa izin CORS, jadi ini menahan CSRF.
    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and request.path.startswith("/api/")
        and request.headers.get("X-Requested-With") != "XMLHttpRequest"
    ):
        return jsonify({"error": "Permintaan tidak valid."}), 400


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def get_user(uid):
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nama, email FROM users WHERE id=%s", (uid,))
            return cur.fetchone()


def create_user(nama, email, password):
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM users")
            is_first = cur.fetchone()["n"] == 0

            cur.execute(
                "INSERT INTO users (nama, email, password_hash) VALUES (%s,%s,%s)",
                (nama, email, generate_password_hash(password)),
            )
            uid = cur.lastrowid

            if is_first:
                # Data lama (sebelum ada login) diserahkan ke akun pertama.
                cur.execute("UPDATE tugas SET user_id=%s WHERE user_id IS NULL", (uid,))
                cur.execute("UPDATE mata_kuliah SET user_id=%s WHERE user_id IS NULL", (uid,))

            cur.executemany(
                "INSERT IGNORE INTO mata_kuliah (user_id, nama) VALUES (%s,%s)",
                [(uid, c) for c in SAMPLE_COURSES],
            )
            return uid


@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/login")
def login_page():
    if current_user_id():
        return redirect("/")
    return render_template("login.html")


@app.post("/api/auth/register")
def api_register():
    data = request.get_json(silent=True) or {}
    nama = str(data.get("nama", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not nama or len(nama) > 100:
        raise ValueError("Nama wajib diisi (maksimal 100 karakter).")
    if not EMAIL_RE.match(email) or len(email) > 190:
        raise ValueError("Alamat email tidak valid.")
    if len(password) < 8:
        raise ValueError("Password minimal 8 karakter.")
    if len(password) > 128:
        raise ValueError("Password terlalu panjang.")

    try:
        uid = create_user(nama, email, password)
    except pymysql.err.IntegrityError:
        return jsonify({"ok": False, "error": "Email sudah terdaftar. Silakan login."}), 409

    session.clear()
    session["uid"] = uid
    session.permanent = True
    return jsonify({"ok": True})


@app.post("/api/auth/login")
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    key = _rate_key(email)
    if _is_blocked(key):
        return jsonify({
            "ok": False,
            "error": "Terlalu banyak percobaan. Coba lagi dalam 10 menit.",
        }), 429

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, password_hash FROM users WHERE email=%s", (email,))
            row = cur.fetchone()

    valid = check_password_hash(row["password_hash"] if row else DUMMY_HASH, password)
    if not row or not valid:
        _register_failure(key)
        return jsonify({"ok": False, "error": "Email atau password salah."}), 401

    session.clear()
    session["uid"] = row["id"]
    session.permanent = True
    return jsonify({"ok": True})


@app.post("/api/auth/logout")
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/me")
@login_required
def api_me():
    user = get_user(current_user_id())
    if not user:
        session.clear()
        return jsonify({"error": "Sesi berakhir. Silakan login kembali.", "login": True}), 401
    return jsonify(user)


# =====================================================
# DATA TUGAS (semua query dibatasi user_id)
# =====================================================

def normalize_task(row):
    item = dict(row)

    for key in ("tanggal_pemberian", "deadline", "tanggal_selesai"):
        value = item.get(key)
        if isinstance(value, (date, datetime)):
            item[key] = value.isoformat()
        elif value is not None:
            item[key] = str(value)

    item.pop("user_id", None)
    item.pop("created_at", None)
    return item


def get_tasks(uid):
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM tugas WHERE user_id=%s ORDER BY deadline ASC, id ASC",
                (uid,),
            )
            rows = cur.fetchall()
    return [normalize_task(r) for r in rows]


def validate_task(data):
    required = ["nama", "mata_kuliah", "tanggal_pemberian", "deadline", "kesulitan", "status"]

    if any(not str(data.get(k, "")).strip() for k in required):
        raise ValueError("Lengkapi semua kolom wajib.")

    date.fromisoformat(data["tanggal_pemberian"])
    date.fromisoformat(data["deadline"])

    if data["deadline"] < data["tanggal_pemberian"]:
        raise ValueError("Deadline tidak boleh sebelum tanggal pemberian.")

    if not 1 <= int(data["kesulitan"]) <= 5:
        raise ValueError("Nilai kesulitan tidak valid.")

    if not 0 <= int(data["status"]) <= 2:
        raise ValueError("Status tidak valid.")


def save_task(uid, data, task_id=None):
    """Simpan tugas milik uid. Mengembalikan id, atau None kalau tugas bukan milik user."""
    status = int(data["status"])
    values = (
        str(data["nama"]).strip()[:150],
        str(data["mata_kuliah"]).strip()[:150],
        data.get("deskripsi", ""),
        data["tanggal_pemberian"],
        data["deadline"],
        int(data["kesulitan"]),
        status,
    )

    with db_connection() as conn:
        with conn.cursor() as cur:
            if task_id:
                cur.execute(
                    "SELECT id FROM tugas WHERE id=%s AND user_id=%s",
                    (task_id, uid),
                )
                if not cur.fetchone():
                    return None

                cur.execute(
                    """
                    UPDATE tugas
                    SET nama=%s, mata_kuliah=%s, deskripsi=%s,
                        tanggal_pemberian=%s, deadline=%s, kesulitan=%s, status=%s,
                        tanggal_selesai = CASE
                            WHEN %s = 2 THEN COALESCE(tanggal_selesai, %s)
                            ELSE NULL
                        END
                    WHERE id=%s AND user_id=%s
                    """,
                    values + (status, today().isoformat(), task_id, uid),
                )
                return task_id

            cur.execute(
                """
                INSERT INTO tugas (
                    user_id, nama, mata_kuliah, deskripsi,
                    tanggal_pemberian, deadline, kesulitan, status, tanggal_selesai
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (uid,) + values + (today().isoformat() if status == 2 else None,),
            )
            return cur.lastrowid


# =====================================================
# PERHITUNGAN PRIORITAS
# =====================================================

def priority_info(task, tasks):
    if int(task["status"]) == 2:
        return None

    remaining = (date.fromisoformat(task["deadline"]) - today()).days

    deadline_factor = max(0, min(1, (30 - remaining) / 30))
    difficulty_factor = max(0, min(1, int(task["kesulitan"]) / 5))
    other_factor = max(
        0,
        min(1, (sum(int(t["status"]) != 2 for t in tasks) - 1) / 5),
    )

    score = round(
        (deadline_factor * 0.5 + difficulty_factor * 0.3 + other_factor * 0.2) * 100
    )

    category = "Tinggi" if score >= 70 else "Sedang" if score >= 40 else "Rendah"

    return {**task, "sisa_hari": remaining, "skor": score, "kategori": category}


def dashboard_data(uid):
    tasks = get_tasks(uid)

    active = [priority_info(t, tasks) for t in tasks if int(t["status"]) != 2]
    active.sort(key=lambda x: (-x["skor"], x["deadline"]))

    done = sum(int(t["status"]) == 2 for t in tasks)
    in_progress = sum(int(t["status"]) == 1 for t in tasks)
    todo = sum(int(t["status"]) == 0 for t in tasks)

    soon = sum(
        (date.fromisoformat(t["deadline"]) - today()).days <= 7 and int(t["status"]) != 2
        for t in tasks
    )

    return {
        "tasks": tasks,
        "priorities": active,
        "total": len(tasks),
        "done": done,
        "high": sum(x["kategori"] == "Tinggi" for x in active),
        "soon": soon,
        "in_progress": in_progress,
        "todo": todo,
        "percent": round(done / len(tasks) * 100) if tasks else 0,
        "upcoming": sorted(active, key=lambda x: x["deadline"])[:5],
        "memory_mode": False,
    }


# =====================================================
# HALAMAN UTAMA
# =====================================================

@app.route("/")
@login_required
def index():
    user = get_user(current_user_id())
    if not user:
        session.clear()
        return redirect("/login")
    return render_template("index.html", user=user)


# =====================================================
# API MATA KULIAH
# =====================================================

@app.get("/api/courses")
@login_required
def get_courses():
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nama FROM mata_kuliah WHERE user_id=%s ORDER BY nama",
                (current_user_id(),),
            )
            return jsonify(cur.fetchall())


@app.post("/api/courses")
@login_required
def add_course():
    data = request.get_json(silent=True) or {}
    nama = str(data.get("nama", "")).strip()[:150]

    if not nama:
        return jsonify({"error": "Nama mata kuliah wajib diisi"}), 400

    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO mata_kuliah (user_id, nama) VALUES (%s,%s)",
                    (current_user_id(), nama),
                )
    except pymysql.err.IntegrityError:
        return jsonify({"error": "Mata kuliah sudah tersedia"}), 409

    return jsonify({"message": "Mata kuliah berhasil ditambahkan"}), 201


@app.put("/api/courses/<int:course_id>")
@login_required
def update_course(course_id):
    uid = current_user_id()
    data = request.get_json(silent=True) or {}
    nama = str(data.get("nama", "")).strip()[:150]

    if not nama:
        return jsonify({"error": "Nama mata kuliah wajib diisi"}), 400

    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT nama FROM mata_kuliah WHERE id=%s AND user_id=%s",
                    (course_id, uid),
                )
                course = cur.fetchone()
                if not course:
                    return jsonify({"error": "Mata kuliah tidak ditemukan"}), 404

                cur.execute(
                    "UPDATE mata_kuliah SET nama=%s WHERE id=%s AND user_id=%s",
                    (nama, course_id, uid),
                )
                cur.execute(
                    "UPDATE tugas SET mata_kuliah=%s WHERE mata_kuliah=%s AND user_id=%s",
                    (nama, course["nama"], uid),
                )
    except pymysql.err.IntegrityError:
        return jsonify({"error": "Nama mata kuliah sudah digunakan"}), 409

    return jsonify({"message": "Mata kuliah berhasil diperbarui"})


@app.delete("/api/courses/<int:course_id>")
@login_required
def delete_course(course_id):
    uid = current_user_id()

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT nama FROM mata_kuliah WHERE id=%s AND user_id=%s",
                (course_id, uid),
            )
            course = cur.fetchone()
            if not course:
                return jsonify({"error": "Mata kuliah tidak ditemukan"}), 404

            cur.execute(
                "SELECT COUNT(*) AS total FROM tugas WHERE mata_kuliah=%s AND user_id=%s",
                (course["nama"], uid),
            )
            if cur.fetchone()["total"] > 0:
                return jsonify({"error": "Mata kuliah masih digunakan oleh tugas"}), 409

            cur.execute(
                "DELETE FROM mata_kuliah WHERE id=%s AND user_id=%s",
                (course_id, uid),
            )

    return jsonify({"message": "Mata kuliah berhasil dihapus"})


# =====================================================
# API DASHBOARD DAN TUGAS
# =====================================================

@app.get("/api/dashboard")
@login_required
def api_dashboard():
    return jsonify(dashboard_data(current_user_id()))


@app.get("/api/tasks")
@login_required
def api_tasks():
    return jsonify(get_tasks(current_user_id()))


@app.post("/api/tasks")
@login_required
def api_add_task():
    data = request.get_json(force=True)
    validate_task(data)
    new_id = save_task(current_user_id(), data)
    return jsonify({"ok": True, "id": new_id})


@app.put("/api/tasks/<int:task_id>")
@login_required
def api_update_task(task_id):
    data = request.get_json(force=True)
    validate_task(data)

    if save_task(current_user_id(), data, task_id) is None:
        return jsonify({"ok": False, "error": "Tugas tidak ditemukan."}), 404

    return jsonify({"ok": True})


@app.patch("/api/tasks/<int:task_id>/done")
@login_required
def api_done_task(task_id):
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tugas SET status=2, tanggal_selesai=%s WHERE id=%s AND user_id=%s",
                (today().isoformat(), task_id, current_user_id()),
            )
    return jsonify({"ok": True})


@app.delete("/api/tasks/<int:task_id>")
@login_required
def api_delete_task(task_id):
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM tugas WHERE id=%s AND user_id=%s",
                (task_id, current_user_id()),
            )
    return jsonify({"ok": True})


# =====================================================
# PENGATURAN PENGINGAT (per user)
# =====================================================

def get_settings(uid):
    settings = dict(DEFAULT_SETTINGS)

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM user_settings WHERE user_id=%s", (uid,))
            row = cur.fetchone()

    if row:
        settings.update({
            "enabled": bool(row["enabled"]),
            "email": row["email"],
            "days_before": row["days_before"],
            "every": row["every_n"],
            "unit": row["unit"],
        })
    return settings


@app.route("/api/settings", methods=["GET", "PUT"])
@login_required
def api_settings():
    uid = current_user_id()

    if request.method == "PUT":
        d = request.get_json(force=True)
        new = {
            "enabled": bool(d.get("enabled")),
            "email": str(d.get("email", "")).strip().lower(),
            "days_before": int(d.get("days_before", 3)),
            "every": int(d.get("every", 1)),
            "unit": d.get("unit", "hari"),
        }

        if new["days_before"] < 0 or new["days_before"] > 60:
            raise ValueError("Jumlah hari pengingat harus 0 sampai 60.")
        if new["every"] < 1 or new["every"] > 999 or new["unit"] not in ("menit", "jam", "hari"):
            raise ValueError("Angka pengingat tidak valid.")
        if new["email"] and (not EMAIL_RE.match(new["email"]) or len(new["email"]) > 190):
            raise ValueError("Alamat email tidak valid.")

        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO user_settings (user_id, enabled, email, days_before, every_n, unit)
                    VALUES (%s,%s,%s,%s,%s,%s)
                    ON DUPLICATE KEY UPDATE
                        enabled=VALUES(enabled), email=VALUES(email),
                        days_before=VALUES(days_before), every_n=VALUES(every_n),
                        unit=VALUES(unit)
                    """,
                    (uid, int(new["enabled"]), new["email"], new["days_before"],
                     new["every"], new["unit"]),
                )
                cur.execute("DELETE FROM reminder_log WHERE user_id=%s", (uid,))

    return jsonify(get_settings(uid))


def deadline_color(d):
    days = (date.fromisoformat(d) - today()).days
    return "#ffd0d0" if days <= 2 else ("#ffe066" if days <= 5 else "#e4f4e3")


def send_email(to, items):
    cfg = {}
    try:
        with open(os.path.join(BASE_DIR, "email_config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (FileNotFoundError, ValueError):
        pass

    user = os.getenv("SMTP_USER") or cfg.get("user")
    password = os.getenv("SMTP_PASSWORD") or cfg.get("password")
    if not user or not password:
        raise ValueError("Akun pengirim email belum diatur di server (SMTP_USER dan SMTP_PASSWORD).")

    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = f"Pengingat Taskly: {len(items)} tugas", user, to
    msg.set_content("\n".join(f"{n} ({c}) - DEADLINE {d}: {l}" for n, c, d, l in items))
    rows = "".join(
        f"<p><b>{html.escape(n)}</b> ({html.escape(c)})<br>"
        f"<mark style='background:{deadline_color(d)};font-size:16px'><b>Deadline {d} - {l}</b></mark></p>"
        for n, c, d, l in items
    )
    msg.add_alternative(rows, subtype="html")

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)


@app.post("/api/email/test")
@login_required
def api_email_test():
    uid = current_user_id()
    to = get_settings(uid)["email"] or (get_user(uid) or {}).get("email", "")
    if not to:
        raise ValueError("Isi dan simpan alamat email dulu.")
    try:
        send_email(to, [("Contoh tugas", "Tes Taskly", today().isoformat(), "ini email percobaan")])
    except (smtplib.SMTPException, OSError) as e:
        raise ValueError(f"Email gagal dikirim: {e}")
    return jsonify({"ok": True})


# =====================================================
# WEB PUSH (per user)
# =====================================================

VAPID_PRIVATE_FILE = os.getenv("VAPID_PRIVATE_FILE") or os.path.join(BASE_DIR, "vapid_private.pem")
VAPID_PUBLIC_FILE = os.getenv("VAPID_PUBLIC_FILE") or os.path.join(BASE_DIR, "vapid_public.txt")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:kamu@example.com")


def _endpoint_hash(endpoint):
    return hashlib.sha256(endpoint.encode("utf-8")).hexdigest()


def send_push(uid, title, body, tag=None):
    """Kirim push ke semua perangkat milik uid. Langganan yang sudah kedaluwarsa dihapus."""
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT endpoint_hash, endpoint, p256dh, auth FROM push_subscriptions WHERE user_id=%s",
                (uid,),
            )
            subs = cur.fetchall()

            sent = 0
            for sub in subs:
                try:
                    webpush(
                        subscription_info={
                            "endpoint": sub["endpoint"],
                            "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
                        },
                        data=json.dumps({"title": title, "body": body, "tag": tag}),
                        vapid_private_key=VAPID_PRIVATE_FILE,
                        vapid_claims={"sub": VAPID_SUBJECT},
                        ttl=86400,
                    )
                    sent += 1
                except WebPushException as e:
                    status = e.response.status_code if e.response is not None else None
                    if status in (404, 410):
                        cur.execute(
                            "DELETE FROM push_subscriptions WHERE endpoint_hash=%s",
                            (sub["endpoint_hash"],),
                        )
                    else:
                        print("Push gagal:", e)
                except Exception as e:
                    print("Push error:", e)
            return sent


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory("static", "sw.js", mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/api/push/public-key")
@login_required
def api_push_key():
    with open(VAPID_PUBLIC_FILE, encoding="utf-8") as f:
        return jsonify({"key": f.read().strip()})


@app.post("/api/push/subscribe")
@login_required
def api_push_subscribe():
    sub = request.get_json(force=True)
    keys = sub.get("keys") or {}
    endpoint = sub.get("endpoint")

    if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
        return jsonify({"ok": False, "error": "Subscription tidak valid."}), 400

    with db_connection() as conn:
        with conn.cursor() as cur:
            # Satu browser hanya milik satu akun: kalau ganti akun, langganan pindah.
            cur.execute(
                """
                INSERT INTO push_subscriptions (user_id, endpoint_hash, endpoint, p256dh, auth)
                VALUES (%s,%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE
                    user_id=VALUES(user_id), endpoint=VALUES(endpoint),
                    p256dh=VALUES(p256dh), auth=VALUES(auth)
                """,
                (current_user_id(), _endpoint_hash(endpoint), endpoint,
                 keys["p256dh"], keys["auth"]),
            )
    return jsonify({"ok": True})


@app.post("/api/push/unsubscribe")
@login_required
def api_push_unsubscribe():
    endpoint = (request.get_json(silent=True) or {}).get("endpoint")
    if endpoint:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM push_subscriptions WHERE endpoint_hash=%s AND user_id=%s",
                    (_endpoint_hash(endpoint), current_user_id()),
                )
    return jsonify({"ok": True})


@app.post("/api/push/test")
@login_required
def api_push_test():
    sent = send_push(
        current_user_id(),
        "🔔 Tes Taskly",
        "Kalau ini muncul, Web Push sudah jalan!",
        "test",
    )
    return jsonify({"ok": True, "sent": sent})


# =====================================================
# PENGINGAT DEADLINE
# =====================================================

UNIT_SECONDS = {"menit": 60, "jam": 3600, "hari": 86400}


def check_deadlines(uid, force=False):
    """Kirim pengingat untuk satu user. Mengembalikan jumlah tugas yang dikirim lewat email."""
    cfg = get_settings(uid)
    if not cfg["enabled"] and not force:
        return 0

    now = time.time()
    gap = cfg["every"] * UNIT_SECONDS[cfg["unit"]]
    to_email = cfg["email"]

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT log_key, sent_at FROM reminder_log WHERE user_id=%s", (uid,))
            log = {r["log_key"]: r["sent_at"] for r in cur.fetchall()}

    due, items, pushes = [], [], []

    for t in get_tasks(uid):
        remaining = (date.fromisoformat(t["deadline"]) - today()).days
        key = f"{t['id']}:{t['deadline']}"

        if int(t["status"]) == 2 or remaining > cfg["days_before"]:
            continue

        label = (
            f"terlambat {-remaining} hari" if remaining < 0
            else "HARI INI" if remaining == 0
            else f"{remaining} hari lagi"
        )
        item = (t["nama"], t["mata_kuliah"], t["deadline"], label)

        # Deadline hari ini: push tiap 1 jam. Email mengikuti pengaturan user.
        push_gap = 3600 if remaining == 0 else gap

        if force or now - log.get("push:" + key, 0) >= push_gap:
            pushes.append(item)
            due.append("push:" + key)

        if to_email and (force or now - log.get(key, 0) >= gap):
            items.append(item)
            due.append(key)

    if not due:
        return 0

    for n, c, d, label in pushes:
        send_push(uid, f"\u23f0 {n}", f"{c}: deadline {d}, {label}", f"{n}:{d}")

    emailed = 0
    if items:
        try:
            send_email(to_email, items)
            emailed = len(items)
        except Exception as e:
            print(f"Email gagal (user {uid}):", e)
            due = [k for k in due if k.startswith("push:")]

    if due:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO reminder_log (user_id, log_key, sent_at) VALUES (%s,%s,%s)
                    ON DUPLICATE KEY UPDATE sent_at=VALUES(sent_at)
                    """,
                    [(uid, k, int(now)) for k in due],
                )

    return emailed


def run_all_reminders():
    """Dipanggil oleh run_reminders.py (Scheduled task). Memproses semua user yang pengingatnya aktif."""
    ensure_db()

    conn = db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('taskly_reminders', 0) AS got")
            if not cur.fetchone()["got"]:
                print("Pengingat lain masih berjalan, dilewati.")
                return 0

            cur.execute(
                """
                SELECT u.id FROM users u
                LEFT JOIN user_settings s ON s.user_id = u.id
                WHERE COALESCE(s.enabled, 1) = 1
                """
            )
            user_ids = [r["id"] for r in cur.fetchall()]

            cur.execute(
                "DELETE FROM reminder_log WHERE sent_at < %s",
                (int(time.time()) - 60 * 86400,),
            )

        emails = 0
        for uid in user_ids:
            try:
                emails += check_deadlines(uid)
            except Exception as e:
                print(f"Pengingat user {uid} gagal:", e)

        print(f"[{datetime.now(APP_TZ):%Y-%m-%d %H:%M}] {len(user_ids)} user diperiksa, {emails} tugas dikirim lewat email.")
        return len(user_ids)
    finally:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT RELEASE_LOCK('taskly_reminders')")
        finally:
            conn.close()


@app.post("/api/push/deadline-now")
@login_required
def api_push_deadline_now():
    return jsonify({"ok": True, "sent": check_deadlines(current_user_id(), force=True)})


# Nama yang dicari uWSGI di alwaysdata.
application = app


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
