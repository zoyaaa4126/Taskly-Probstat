import os
import json
import threading
import time
import smtplib
import html
from email.message import EmailMessage
import pymysql
from pymysql.cursors import DictCursor
from datetime import date, datetime
import pymysql
from pymysql.cursors import DictCursor

from flask import (
    Flask, render_template, request,
    jsonify, send_from_directory
)

from pywebpush import webpush, WebPushException
import pymysql
from pymysql.cursors import DictCursor


# =====================================================
# KONFIGURASI APLIKASI
# =====================================================

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

STATUS = [
    "Belum Dikerjakan",
    "Sedang Dikerjakan",
    "Selesai"
]

KESULITAN = [
    "",
    "Sangat Mudah",
    "Mudah",
    "Sedang",
    "Sulit",
    "Sangat Sulit"
]


# =====================================================
# DATABASE
# =====================================================

def db_connection():
    return pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password="",
        database="taskly",
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True
    )


SAMPLE_COURSES = [
    "Probabilitas dan Statistika",
    "Pemrograman Web",
    "UI/UX",
    "Etika Profesi",
    "Jaringan Komputer",
    "Basis Data",
    "Struktur Data",
    "Kecerdasan Buatan",
    "Kalkulus"
]


SAMPLE = [
    {
        "id": 1,
        "nama": "Tugas Analisis Data",
        "mata_kuliah": "Probabilitas dan Statistika",
        "deskripsi": "Mengerjakan analisis data",
        "tanggal_pemberian": "2026-11-01",
        "deadline": "2026-12-06",
        "kesulitan": 4,
        "status": 0,
        "tanggal_selesai": None
    },
    {
        "id": 2,
        "nama": "Laporan Praktikum",
        "mata_kuliah": "Pemrograman Web",
        "deskripsi": "Menyusun laporan praktikum",
        "tanggal_pemberian": "2026-11-01",
        "deadline": "2026-12-05",
        "kesulitan": 4,
        "status": 1,
        "tanggal_selesai": None
    },
    {
        "id": 3,
        "nama": "Desain Prototype",
        "mata_kuliah": "UI/UX",
        "deskripsi": "Membuat prototype aplikasi",
        "tanggal_pemberian": "2026-11-01",
        "deadline": "2026-12-07",
        "kesulitan": 4,
        "status": 1,
        "tanggal_selesai": None
    },
    {
        "id": 4,
        "nama": "Esai Etika Profesi TI",
        "mata_kuliah": "Etika Profesi",
        "deskripsi": "Menulis esai",
        "tanggal_pemberian": "2026-11-01",
        "deadline": "2026-12-10",
        "kesulitan": 3,
        "status": 0,
        "tanggal_selesai": None
    },
    {
        "id": 5,
        "nama": "Presentasi Basis Data",
        "mata_kuliah": "Basis Data",
        "deskripsi": "Menyiapkan presentasi",
        "tanggal_pemberian": "2026-11-01",
        "deadline": "2026-12-12",
        "kesulitan": 2,
        "status": 2,
        "tanggal_selesai": "2026-12-01"
    }
]


memory_data = [dict(x) for x in SAMPLE]
memory_courses = list(SAMPLE_COURSES)
memory_mode = False


def use_database():
    global memory_mode

    try:
        with db_connection() as conn:
            with conn.cursor() as cur:

                cur.execute("""
                    CREATE TABLE IF NOT EXISTS mata_kuliah (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        nama VARCHAR(150) NOT NULL UNIQUE
                    )
                """)

                cur.execute("""
                    CREATE TABLE IF NOT EXISTS tugas (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        nama VARCHAR(150) NOT NULL,
                        mata_kuliah VARCHAR(150) NOT NULL,
                        deskripsi TEXT,
                        tanggal_pemberian DATE NOT NULL,
                        deadline DATE NOT NULL,
                        kesulitan INT NOT NULL,
                        status INT NOT NULL DEFAULT 0,
                        tanggal_selesai DATE NULL
                    )
                """)

                cur.execute(
                    "SELECT COUNT(*) AS total FROM mata_kuliah"
                )

                if cur.fetchone()["total"] == 0:
                    for course in SAMPLE_COURSES:
                        cur.execute(
                            "INSERT IGNORE INTO mata_kuliah (nama) VALUES (%s)",
                            (course,)
                        )

        memory_mode = False
        return True

    except Exception as e:
        print("Database tidak tersedia:", e)
        memory_mode = True
        return False


# =====================================================
# DATA TUGAS
# =====================================================

def normalize_task(row):
    item = dict(row)

    for key in (
        "tanggal_pemberian",
        "deadline",
        "tanggal_selesai"
    ):
        value = item.get(key)

        if isinstance(value, (date, datetime)):
            item[key] = value.isoformat()
        elif value is not None:
            item[key] = str(value)

    return item


def get_tasks():
    if use_database():
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM tugas ORDER BY deadline ASC"
                )
                rows = cur.fetchall()

        return [normalize_task(r) for r in rows]

    return [normalize_task(r) for r in memory_data]


def validate_task(data):
    required = [
        "nama",
        "mata_kuliah",
        "tanggal_pemberian",
        "deadline",
        "kesulitan",
        "status"
    ]

    if any(
        not str(data.get(k, "")).strip()
        for k in required
    ):
        raise ValueError("Lengkapi semua kolom wajib.")

    date.fromisoformat(data["tanggal_pemberian"])
    date.fromisoformat(data["deadline"])

    if data["deadline"] < data["tanggal_pemberian"]:
        raise ValueError(
            "Deadline tidak boleh sebelum tanggal pemberian."
        )

    if not 1 <= int(data["kesulitan"]) <= 5:
        raise ValueError("Nilai kesulitan tidak valid.")

    if not 0 <= int(data["status"]) <= 2:
        raise ValueError("Status tidak valid.")


def save_task(data, task_id=None):
    values = (
        data["nama"],
        data["mata_kuliah"],
        data.get("deskripsi", ""),
        data["tanggal_pemberian"],
        data["deadline"],
        int(data["kesulitan"]),
        int(data["status"])
    )

    if use_database():
        with db_connection() as conn:
            with conn.cursor() as cur:

                if task_id:
                    cur.execute("""
                        UPDATE tugas
                        SET nama=%s,
                            mata_kuliah=%s,
                            deskripsi=%s,
                            tanggal_pemberian=%s,
                            deadline=%s,
                            kesulitan=%s,
                            status=%s,
                            tanggal_selesai=
                            CASE
                                WHEN %s=2
                                THEN COALESCE(tanggal_selesai,CURDATE())
                                ELSE NULL
                            END
                        WHERE id=%s
                    """, values + (
                        int(data["status"]),
                        task_id
                    ))

                else:
                    cur.execute("""
                        INSERT INTO tugas (
                            nama,
                            mata_kuliah,
                            deskripsi,
                            tanggal_pemberian,
                            deadline,
                            kesulitan,
                            status,
                            tanggal_selesai
                        )
                        VALUES (
                            %s,%s,%s,%s,%s,%s,%s,
                            IF(%s=2,CURDATE(),NULL)
                        )
                    """, values + (
                        int(data["status"]),
                    ))

                    return cur.lastrowid

        return task_id

    if task_id:
        for row in memory_data:
            if row["id"] == int(task_id):
                row.update(dict(zip(
                    [
                        "nama",
                        "mata_kuliah",
                        "deskripsi",
                        "tanggal_pemberian",
                        "deadline",
                        "kesulitan",
                        "status"
                    ],
                    values
                )))

                row["tanggal_selesai"] = (
                    date.today().isoformat()
                    if int(data["status"]) == 2
                    else None
                )

                break

        return int(task_id)

    new_id = max(
        [x["id"] for x in memory_data],
        default=0
    ) + 1

    memory_data.append(dict(
        zip(
            [
                "nama",
                "mata_kuliah",
                "deskripsi",
                "tanggal_pemberian",
                "deadline",
                "kesulitan",
                "status"
            ],
            values
        ),
        id=new_id,
        tanggal_selesai=(
            date.today().isoformat()
            if int(data["status"]) == 2
            else None
        )
    ))

    return new_id


# =====================================================
# PERHITUNGAN PRIORITAS
# =====================================================

def priority_info(task, tasks):
    if int(task["status"]) == 2:
        return None

    today = date.today()
    deadline = date.fromisoformat(task["deadline"])
    remaining = (deadline - today).days

    deadline_factor = max(
        0,
        min(1, (30 - remaining) / 30)
    )

    difficulty_factor = max(
        0,
        min(1, int(task["kesulitan"]) / 5)
    )

    other_factor = max(
        0,
        min(
            1,
            (
                sum(
                    int(t["status"]) != 2
                    for t in tasks
                ) - 1
            ) / 5
        )
    )

    score = round(
        (
            deadline_factor * 0.5
            + difficulty_factor * 0.3
            + other_factor * 0.2
        ) * 100
    )

    category = (
        "Tinggi" if score >= 70
        else "Sedang" if score >= 40
        else "Rendah"
    )

    return {
        **task,
        "sisa_hari": remaining,
        "skor": score,
        "kategori": category
    }


def dashboard_data():
    tasks = get_tasks()

    active = [
        priority_info(t, tasks)
        for t in tasks
        if int(t["status"]) != 2
    ]

    active.sort(
        key=lambda x: (-x["skor"], x["deadline"])
    )

    done = sum(
        int(t["status"]) == 2
        for t in tasks
    )

    in_progress = sum(
        int(t["status"]) == 1
        for t in tasks
    )

    todo = sum(
        int(t["status"]) == 0
        for t in tasks
    )

    soon = sum(
        (
            date.fromisoformat(t["deadline"])
            - date.today()
        ).days <= 7
        and int(t["status"]) != 2
        for t in tasks
    )

    return {
        "tasks": tasks,
        "priorities": active,
        "total": len(tasks),
        "done": done,
        "high": sum(
            x["kategori"] == "Tinggi"
            for x in active
        ),
        "soon": soon,
        "in_progress": in_progress,
        "todo": todo,
        "percent": (
            round(done / len(tasks) * 100)
            if tasks else 0
        ),
        "upcoming": sorted(
            active,
            key=lambda x: x["deadline"]
        )[:5],
        "memory_mode": memory_mode
    }


# =====================================================
# HALAMAN UTAMA
# =====================================================

@app.route("/")
def index():
    return render_template("index.html")


# =====================================================
# API MATA KULIAH
# =====================================================

@app.route("/api/courses", methods=["GET"])
def get_courses():
    if not use_database():
        return jsonify([
            {"id": i + 1, "nama": name}
            for i, name in enumerate(memory_courses)
        ])

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, nama
                FROM mata_kuliah
                ORDER BY nama
            """)
            courses = cur.fetchall()

    return jsonify(courses)


@app.route("/api/courses", methods=["POST"])
def add_course():
    data = request.get_json() or {}
    nama = str(data.get("nama", "")).strip()

    if not nama:
        return jsonify({
            "error": "Nama mata kuliah wajib diisi"
        }), 400

    if not use_database():
        if nama.lower() in [
            x.lower() for x in memory_courses
        ]:
            return jsonify({
                "error": "Mata kuliah sudah tersedia"
            }), 409

        memory_courses.append(nama)

        return jsonify({
            "message": "Mata kuliah berhasil ditambahkan"
        }), 201

    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO mata_kuliah (nama) VALUES (%s)",
                    (nama,)
                )

        return jsonify({
            "message": "Mata kuliah berhasil ditambahkan"
        }), 201

    except pymysql.err.IntegrityError:
        return jsonify({
            "error": "Mata kuliah sudah tersedia"
        }), 409


@app.route("/api/courses/<int:course_id>", methods=["PUT"])
def update_course(course_id):
    data = request.get_json() or {}
    nama = str(data.get("nama", "")).strip()

    if not nama:
        return jsonify({
            "error": "Nama mata kuliah wajib diisi"
        }), 400

    if not use_database():
        if not 1 <= course_id <= len(memory_courses):
            return jsonify({
                "error": "Mata kuliah tidak ditemukan"
            }), 404

        old_name = memory_courses[course_id - 1]

        if nama.lower() in [
            x.lower()
            for i, x in enumerate(memory_courses)
            if i != course_id - 1
        ]:
            return jsonify({
                "error": "Nama mata kuliah sudah digunakan"
            }), 409

        memory_courses[course_id - 1] = nama

        for task in memory_data:
            if task.get("mata_kuliah") == old_name:
                task["mata_kuliah"] = nama

        return jsonify({
            "message": "Mata kuliah berhasil diperbarui"
        })

    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT nama FROM mata_kuliah WHERE id=%s",
                    (course_id,)
                )

                course = cur.fetchone()

                if not course:
                    return jsonify({
                        "error": "Mata kuliah tidak ditemukan"
                    }), 404

                old_name = course["nama"]

                cur.execute(
                    "UPDATE mata_kuliah SET nama=%s WHERE id=%s",
                    (nama, course_id)
                )

                cur.execute(
                    "UPDATE tugas SET mata_kuliah=%s WHERE mata_kuliah=%s",
                    (nama, old_name)
                )

        return jsonify({
            "message": "Mata kuliah berhasil diperbarui"
        })

    except pymysql.err.IntegrityError:
        return jsonify({
            "error": "Nama mata kuliah sudah digunakan"
        }), 409


@app.route("/api/courses/<int:course_id>", methods=["DELETE"])
def delete_course(course_id):
    if not use_database():
        if not 1 <= course_id <= len(memory_courses):
            return jsonify({
                "error": "Mata kuliah tidak ditemukan"
            }), 404

        course_name = memory_courses[course_id - 1]

        if any(
            task.get("mata_kuliah") == course_name
            for task in memory_data
        ):
            return jsonify({
                "error": "Mata kuliah masih digunakan oleh tugas"
            }), 409

        memory_courses.pop(course_id - 1)

        return jsonify({
            "message": "Mata kuliah berhasil dihapus"
        })

    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT nama FROM mata_kuliah WHERE id=%s",
                (course_id,)
            )

            course = cur.fetchone()

            if not course:
                return jsonify({
                    "error": "Mata kuliah tidak ditemukan"
                }), 404

            cur.execute(
                "SELECT COUNT(*) AS total FROM tugas WHERE mata_kuliah=%s",
                (course["nama"],)
            )

            total = cur.fetchone()["total"]

            if total > 0:
                return jsonify({
                    "error": "Mata kuliah masih digunakan oleh tugas"
                }), 409

            cur.execute(
                "DELETE FROM mata_kuliah WHERE id=%s",
                (course_id,)
            )

    return jsonify({
        "message": "Mata kuliah berhasil dihapus"
    })


# =====================================================
# API DASHBOARD DAN TUGAS
# =====================================================

@app.get("/api/dashboard")
def api_dashboard():
    return jsonify(dashboard_data())


@app.get("/api/tasks")
def api_tasks():
    return jsonify(get_tasks())


@app.post("/api/tasks")
def api_add_task():
    data = request.get_json(force=True)
    validate_task(data)

    new_id = save_task(data)

    return jsonify({
        "ok": True,
        "id": new_id
    })


@app.put("/api/tasks/<int:task_id>")
def api_update_task(task_id):
    data = request.get_json(force=True)
    validate_task(data)

    save_task(data, task_id)

    return jsonify({"ok": True})


@app.patch("/api/tasks/<int:task_id>/done")
def api_done_task(task_id):
    if use_database():
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE tugas
                    SET status=2,
                        tanggal_selesai=CURDATE()
                    WHERE id=%s
                """, (task_id,))
    else:
        for row in memory_data:
            if row["id"] == task_id:
                row["status"] = 2
                row["tanggal_selesai"] = date.today().isoformat()

    return jsonify({"ok": True})


@app.delete("/api/tasks/<int:task_id>")
def api_delete_task(task_id):
    if use_database():
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM tugas WHERE id=%s",
                    (task_id,)
                )
    else:
        memory_data[:] = [
            x for x in memory_data
            if x["id"] != task_id
        ]

    return jsonify({"ok": True})


# =====================================================
# WEB PUSH NOTIFICATION
# =====================================================

VAPID_PRIVATE_FILE = os.path.join(
    BASE_DIR,
    "vapid_private.pem"
)

VAPID_PUBLIC_FILE = os.path.join(
    BASE_DIR,
    "vapid_public.txt"
)

SUBS_FILE = os.path.join(
    BASE_DIR,
    "subscriptions.json"
)

VAPID_SUBJECT = os.getenv(
    "VAPID_SUBJECT",
    "mailto:kamu@example.com"
)

subs_lock = threading.Lock()

SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
COURSES_FILE = os.path.join(BASE_DIR, "courses.json")
LOG_FILE = os.path.join(BASE_DIR, "reminder_log.json")
EMAIL_FILE = os.path.join(BASE_DIR, "email_config.json")
DEFAULT_SETTINGS = {"enabled": False, "email": "", "days_before": 3, "every": 1, "unit": "hari"}
DEFAULT_COURSES = ["Probabilitas dan Statistika", "Pemrograman Web", "UI/UX", "Etika Profesi", "Jaringan Komputer", "Basis Data", "Struktur Data", "Kecerdasan Buatan", "Kalkulus"]
check_lock = threading.Lock()

def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default

def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def get_settings():
    return {**DEFAULT_SETTINGS, **read_json(SETTINGS_FILE, {})}

def deadline_color(d):
    days = (date.fromisoformat(d) - date.today()).days
    return "#ffd0d0" if days <= 2 else ("#ffe066" if days <= 5 else "#e4f4e3")

def send_email(to, items):
    cfg = read_json(EMAIL_FILE, {})
    user = os.getenv("SMTP_USER") or cfg.get("user")
    password = os.getenv("SMTP_PASSWORD") or cfg.get("password")
    if not user or not password:
        raise ValueError("Akun pengirim belum diatur di email_config.json.")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = f"Pengingat Taskly: {len(items)} tugas", user, to
    msg.set_content("\n".join(f"{n} ({c}) - DEADLINE {d}: {l}" for n, c, d, l in items))
    rows = "".join(
        f"<p><b>{html.escape(n)}</b> ({html.escape(c)})<br>"
        f"<mark style='background:{deadline_color(d)};font-size:16px'><b>Deadline {d} - {l}</b></mark></p>"
        for n, c, d, l in items)
    msg.add_alternative(rows, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)

@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify({"ok": False, "error": str(e)}), 400

@app.route("/api/settings", methods=["GET", "PUT"])
def api_settings():
    if request.method == "PUT":
        d = request.get_json(force=True)
        new = {"enabled": bool(d.get("enabled")), "email": str(d.get("email", "")).strip(),
               "days_before": int(d.get("days_before", 3)), "every": int(d.get("every", 1)),
               "unit": d.get("unit", "hari")}
        if new["days_before"] < 0 or new["every"] < 1 or new["unit"] not in ("menit", "jam", "hari"):
            raise ValueError("Angka pengingat tidak valid.")
        if new["enabled"] and new["email"] and "@" not in new["email"]:
            raise ValueError("Alamat email tidak valid.")
        write_json(SETTINGS_FILE, new)
        write_json(LOG_FILE, {})
    return jsonify(get_settings())

@app.route("/api/courses", methods=["GET", "POST", "DELETE"])
def api_courses():
    courses = read_json(COURSES_FILE, DEFAULT_COURSES[:])
    if request.method != "GET":
        name = str(request.get_json(force=True).get("nama", "")).strip()[:120]
        if not name:
            raise ValueError("Nama mata kuliah wajib diisi.")
        if request.method == "DELETE":
            courses = [c for c in courses if c != name]
        elif name.lower() not in [c.lower() for c in courses]:
            courses.append(name)
        write_json(COURSES_FILE, courses)
    return jsonify(courses)

@app.post("/api/email/test")
def api_email_test():
    to = get_settings()["email"]
    if not to:
        raise ValueError("Isi dan simpan alamat email dulu.")
    try:
        send_email(to, [("Contoh tugas", "Tes Taskly", date.today().isoformat(), "ini email percobaan")])
    except (smtplib.SMTPException, OSError) as e:
        raise ValueError(f"Email gagal dikirim: {e}")
    return jsonify({"ok": True})

def load_subs():
    try:
        with open(SUBS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return []


def save_subs(subs):
    with open(SUBS_FILE, "w", encoding="utf-8") as f:
        json.dump(subs, f)


def send_push(title, body, tag=None):
    with subs_lock:
        alive = []

        for sub in load_subs():
            try:
                webpush(
                    subscription_info=sub,
                    data=json.dumps({
                        "title": title,
                        "body": body,
                        "tag": tag
                    }),
                    vapid_private_key=VAPID_PRIVATE_FILE,
                    vapid_claims={
                        "sub": VAPID_SUBJECT
                    },
                    ttl=86400
                )

                alive.append(sub)

            except WebPushException as e:
                status = (
                    e.response.status_code
                    if e.response is not None
                    else None
                )

                if status in (404, 410):
                    print(
                        "Subscription kedaluwarsa, dihapus."
                    )
                    continue

                print("Push gagal:", e)
                alive.append(sub)

            except Exception as e:
                print("Push error:", e)
                alive.append(sub)

        save_subs(alive)


@app.route("/sw.js")
def service_worker():
    return send_from_directory(
        "static",
        "sw.js",
        mimetype="application/javascript"
    )


@app.get("/api/push/public-key")
def api_push_key():
    with open(VAPID_PUBLIC_FILE) as f:
        return jsonify({
            "key": f.read().strip()
        })


@app.post("/api/push/subscribe")
def api_push_subscribe():
    sub = request.get_json(force=True)

    if not sub.get("endpoint") or "keys" not in sub:
        return jsonify({
            "ok": False,
            "error": "Subscription tidak valid."
        }), 400

    with subs_lock:
        subs = [
            s for s in load_subs()
            if s["endpoint"] != sub["endpoint"]
        ]

        subs.append({
            "endpoint": sub["endpoint"],
            "keys": sub["keys"]
        })

        save_subs(subs)

    return jsonify({"ok": True})


@app.post("/api/push/test")
def api_push_test():
    send_push(
        "🔔 Tes Taskly",
        "Kalau ini muncul, Web Push sudah jalan!",
        "test"
    )

    return jsonify({"ok": True})
def check_deadlines(force=False):
    cfg = get_settings()
    if not cfg["enabled"]:
        return 0
    with check_lock:
        today, now = date.today(), time.time()
        gap = cfg["every"] * {"menit": 60, "jam": 3600, "hari": 86400}[cfg["unit"]]
        log = read_json(LOG_FILE, {})
        due, items, pushes = [], [], []
        for t in get_tasks():
            remaining = (date.fromisoformat(t["deadline"]) - today).days
            key = f"{t['id']}:{t['deadline']}"
            if int(t["status"]) == 2 or remaining > cfg["days_before"]:
                continue
            label = f"terlambat {-remaining} hari" if remaining < 0 else ("HARI INI" if remaining == 0 else f"{remaining} hari lagi")
            item = (t["nama"], t["mata_kuliah"], t["deadline"], label)
            # Deadline hari ini: push tiap 1 jam. Email tetap ikut pengaturan user.
            push_gap = 3600 if remaining == 0 else gap
            if force or now - log.get("push:" + key, 0) >= push_gap:
                pushes.append(item)
                due.append("push:" + key)
            if cfg["email"] and (force or now - log.get(key, 0) >= gap):
                items.append(item)
                due.append(key)
        if not due:
            return 0
        for n, c, d, label in pushes:
            send_push(f"\u23f0 {n}", f"{c}: deadline {d}, {label}", f"{n}:{d}")
        if items:
            try:
                send_email(cfg["email"], items)
            except Exception as e:
                print("Email gagal:", e)
        log.update({k: now for k in due})
        write_json(LOG_FILE, log)
        return len(items)


def deadline_watcher():
    while True:
        try:
            check_deadlines()

        except Exception as e:
            print("Watcher error:", e)
        time.sleep(60)


@app.post("/api/push/deadline-now")
def api_push_deadline_now():
    return jsonify({"ok": True, "sent": check_deadlines(force=True)})

if __name__ == "__main__":

    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(
            target=deadline_watcher,
            daemon=True
        ).start()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
