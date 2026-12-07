import os
import json
import threading
import time
from datetime import date, datetime
from flask import Flask, render_template, request, jsonify, send_from_directory
from pywebpush import webpush, WebPushException

app = Flask(__name__)

STATUS = ["Belum Dikerjakan", "Sedang Dikerjakan", "Selesai"]
KESULITAN = ["", "Sangat Mudah", "Mudah", "Sedang", "Sulit", "Sangat Sulit"]

# Contoh data dipakai jika MySQL belum dikonfigurasi/tersedia.
SAMPLE = [
    {"id": 1, "nama": "Tugas Analisis Data", "mata_kuliah": "Probabilitas dan Statistika",
     "deskripsi": "Mengerjakan analisis data", "tanggal_pemberian": "2026-11-01",
     "deadline": "2026-12-06", "kesulitan": 4, "status": 0, "tanggal_selesai": None},
    {"id": 2, "nama": "Laporan Praktikum", "mata_kuliah": "Pemrograman Web",
     "deskripsi": "Menyusun laporan praktikum", "tanggal_pemberian": "2026-11-01",
     "deadline": "2026-12-05", "kesulitan": 4, "status": 1, "tanggal_selesai": None},
    {"id": 3, "nama": "Desain Prototype", "mata_kuliah": "UI/UX",
     "deskripsi": "Membuat prototype aplikasi", "tanggal_pemberian": "2026-11-01",
     "deadline": "2026-12-07", "kesulitan": 4, "status": 1, "tanggal_selesai": None},
    {"id": 4, "nama": "Esai Etika Profesi TI", "mata_kuliah": "Etika Profesi",
     "deskripsi": "Menulis esai", "tanggal_pemberian": "2026-11-01",
     "deadline": "2026-12-10", "kesulitan": 3, "status": 0, "tanggal_selesai": None},
    {"id": 5, "nama": "Presentasi Basis Data", "mata_kuliah": "Basis Data",
     "deskripsi": "Menyiapkan presentasi", "tanggal_pemberian": "2026-11-01",
     "deadline": "2026-12-12", "kesulitan": 2, "status": 2, "tanggal_selesai": "2026-12-01"},
]

memory_data = [dict(x) for x in SAMPLE]
memory_mode = False

def db_connection():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "taskly"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True
    )

def use_database():
    global memory_mode
    if memory_mode:
        return False
    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return True
    except Exception:
        memory_mode = True
        return False

def get_tasks():
    if use_database():
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM tugas ORDER BY deadline ASC")
                rows = cur.fetchall()
        return [normalize_task(r) for r in rows]
    return [normalize_task(r) for r in memory_data]

def normalize_task(row):
    item = dict(row)
    for key in ("tanggal_pemberian", "deadline", "tanggal_selesai"):
        value = item.get(key)
        if isinstance(value, (date, datetime)):
            item[key] = value.isoformat()
        elif value is not None:
            item[key] = str(value)
    return item

def save_task(data, task_id=None):
    values = (
        data["nama"], data["mata_kuliah"], data.get("deskripsi", ""),
        data["tanggal_pemberian"], data["deadline"], int(data["kesulitan"]),
        int(data["status"])
    )
    if use_database():
        with db_connection() as conn:
            with conn.cursor() as cur:
                if task_id:
                    cur.execute("""
                        UPDATE tugas SET nama=%s, mata_kuliah=%s, deskripsi=%s,
                        tanggal_pemberian=%s, deadline=%s, kesulitan=%s, status=%s,
                        tanggal_selesai=CASE WHEN %s=2 THEN COALESCE(tanggal_selesai,CURDATE()) ELSE NULL END
                        WHERE id=%s
                    """, values + (int(data["status"]), task_id))
                else:
                    cur.execute("""
                        INSERT INTO tugas
                        (nama,mata_kuliah,deskripsi,tanggal_pemberian,deadline,kesulitan,status,tanggal_selesai)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,IF(%s=2,CURDATE(),NULL))
                    """, values + (int(data["status"]),))
                    return cur.lastrowid
        return task_id
    if task_id:
        for row in memory_data:
            if row["id"] == int(task_id):
                row.update(dict(zip(
                    ["nama","mata_kuliah","deskripsi","tanggal_pemberian","deadline","kesulitan","status"],
                    values
                )))
                row["tanggal_selesai"] = date.today().isoformat() if int(data["status"]) == 2 else None
                break
        return int(task_id)
    new_id = max([x["id"] for x in memory_data], default=0) + 1
    memory_data.append(dict(zip(
        ["nama","mata_kuliah","deskripsi","tanggal_pemberian","deadline","kesulitan","status"],
        values
    ), id=new_id, tanggal_selesai=date.today().isoformat() if int(data["status"]) == 2 else None))
    return new_id

def priority_info(task, tasks):
    if int(task["status"]) == 2:
        return None
    today = date.today()
    deadline = date.fromisoformat(task["deadline"])
    remaining = (deadline - today).days
    # Skor heuristik awal: 50% kedekatan deadline, 30% kesulitan, 20% beban tugas aktif lainnya.
    deadline_factor = max(0, min(1, (30 - remaining) / 30))
    difficulty_factor = max(0, min(1, int(task["kesulitan"]) / 5))
    other_factor = max(0, min(1, (sum(int(t["status"]) != 2 for t in tasks) - 1) / 5))
    score = round((deadline_factor * .5 + difficulty_factor * .3 + other_factor * .2) * 100)
    category = "Tinggi" if score >= 70 else ("Sedang" if score >= 40 else "Rendah")
    return {**task, "sisa_hari": remaining, "skor": score, "kategori": category}

def dashboard_data():
    tasks = get_tasks()
    active = [priority_info(t, tasks) for t in tasks if int(t["status"]) != 2]
    active.sort(key=lambda x: (-x["skor"], x["deadline"]))
    done = sum(int(t["status"]) == 2 for t in tasks)
    in_progress = sum(int(t["status"]) == 1 for t in tasks)
    todo = sum(int(t["status"]) == 0 for t in tasks)
    soon = sum((date.fromisoformat(t["deadline"]) - date.today()).days <= 7 and int(t["status"]) != 2 for t in tasks)
    return {
        "tasks": tasks, "priorities": active, "total": len(tasks), "done": done,
        "high": sum(x["kategori"] == "Tinggi" for x in active), "soon": soon,
        "in_progress": in_progress, "todo": todo,
        "percent": round(done / len(tasks) * 100) if tasks else 0,
        "upcoming": sorted(active, key=lambda x: x["deadline"])[:5],
        "memory_mode": not use_database()
    }

@app.route("/")
def index():
    return render_template("index.html")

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
    return jsonify({"ok": True, "id": new_id})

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
                cur.execute("UPDATE tugas SET status=2,tanggal_selesai=CURDATE() WHERE id=%s", (task_id,))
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
                cur.execute("DELETE FROM tugas WHERE id=%s", (task_id,))
    else:
        memory_data[:] = [x for x in memory_data if x["id"] != task_id]
    return jsonify({"ok": True})

def validate_task(data):
    required = ["nama", "mata_kuliah", "tanggal_pemberian", "deadline", "kesulitan", "status"]
    if any(not str(data.get(k, "")).strip() for k in required):
        raise ValueError("Lengkapi semua kolom wajib.")
    date.fromisoformat(data["tanggal_pemberian"])
    date.fromisoformat(data["deadline"])
    if data["deadline"] < data["tanggal_pemberian"]:
        raise ValueError("Deadline tidak boleh sebelum tanggal pemberian.")
    if not 1 <= int(data["kesulitan"]) <= 5 or not 0 <= int(data["status"]) <= 2:
        raise ValueError("Nilai kesulitan atau status tidak valid.")

# ===================== WEB PUSH =====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VAPID_PRIVATE_FILE = os.path.join(BASE_DIR, "vapid_private.pem")
VAPID_PUBLIC_FILE = os.path.join(BASE_DIR, "vapid_public.txt")
SUBS_FILE = os.path.join(BASE_DIR, "subscriptions.json")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:kamu@example.com")  # ganti dengan emailmu
subs_lock = threading.Lock()
notified = set()  # (id_tugas, tanggal) supaya tidak spam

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
                    data=json.dumps({"title": title, "body": body, "tag": tag}),
                    vapid_private_key=VAPID_PRIVATE_FILE,
                    vapid_claims={"sub": VAPID_SUBJECT},
                    ttl=86400,
                )
                alive.append(sub)
            except WebPushException as e:
                status = e.response.status_code if e.response is not None else None
                if status in (404, 410):
                    print("Subscription kedaluwarsa, dihapus.")
                    continue
                print("Push gagal:", e)
                alive.append(sub)
            except Exception as e:
                print("Push error:", e)
                alive.append(sub)
        save_subs(alive)

@app.route("/sw.js")
def service_worker():
    return send_from_directory("static", "sw.js", mimetype="application/javascript")

@app.get("/api/push/public-key")
def api_push_key():
    with open(VAPID_PUBLIC_FILE) as f:
        return jsonify({"key": f.read().strip()})

@app.post("/api/push/subscribe")
def api_push_subscribe():
    sub = request.get_json(force=True)
    if not sub.get("endpoint") or "keys" not in sub:
        return jsonify({"ok": False, "error": "Subscription tidak valid."}), 400
    with subs_lock:
        subs = [s for s in load_subs() if s["endpoint"] != sub["endpoint"]]
        subs.append({"endpoint": sub["endpoint"], "keys": sub["keys"]})
        save_subs(subs)
    return jsonify({"ok": True})

@app.post("/api/push/test")
def api_push_test():
    send_push("\U0001F514 Tes Taskly", "Kalau ini muncul, Web Push sudah jalan!", "test")
    return jsonify({"ok": True})
def check_deadlines():
    today = date.today()
    sent = 0
    for t in get_tasks():
        if int(t["status"]) == 2:
            continue
        remaining = (date.fromisoformat(t["deadline"]) - today).days
        if remaining > 1:
            continue
        key = (t["id"], today.isoformat())
        if key in notified:
            continue
        if remaining < 0:
            msg = f"Terlambat {-remaining} hari"
        elif remaining == 0:
            msg = "Deadline HARI INI!"
        else:
            msg = "Deadline besok"
        send_push(f"\u23f0 {t['nama']}", f"{t['mata_kuliah']} \u00b7 {msg}", f"{t['id']}:{today}")
        notified.add(key)
        sent += 1
    return sent

def deadline_watcher():
    while True:
        try:
            if not load_subs():
                time.sleep(60)
                continue
            check_deadlines()
        except Exception as e:
            print("Watcher error:", e)
        time.sleep(900)

@app.post("/api/push/deadline-now")
def api_push_deadline_now():
    notified.clear()  # reset supaya bisa dikirim ulang
    return jsonify({"ok": True, "sent": check_deadlines()})

if __name__ == "__main__":
    # Guard ini mencegah watcher jalan dobel karena reloader debug Flask
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Thread(target=deadline_watcher, daemon=True).start()
    app.run(debug=True)