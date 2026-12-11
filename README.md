# Taskly Web

Aplikasi pengelolaan dan prioritas tugas mahasiswa (Flask, MySQL, HTML/CSS/JS). Mendukung banyak pengguna: setiap orang punya akun, tugas, mata kuliah, dan pengaturan pengingat sendiri.

## Menjalankan di komputer sendiri

```bash
python -m pip install -r requirements.txt
```

1. Jalankan MySQL (Laragon/XAMPP) dan buat database kosong bernama `taskly`.
2. Jalankan aplikasi:
   ```bash
   python app.py
   ```
3. Buka `http://127.0.0.1:5000`, klik **Daftar**, lalu mulai memakai.

Semua tabel dibuat otomatis saat aplikasi pertama kali dijalankan. `database.sql` hanya cadangan jika ingin membuat tabel manual.

Koneksi database default: host `127.0.0.1`, user `root`, password kosong, database `taskly`. Ubah lewat environment variable `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, atau tulis di file `.env` (satu `KEY=VALUE` per baris, jangan di-commit).

## Konfigurasi (.env atau environment variable)

| Variabel | Fungsi |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | Koneksi MySQL |
| `SECRET_KEY` | Kunci penanda sesi login. Kalau kosong dibuat otomatis di `.secret_key` |
| `COOKIE_SECURE=1` | Wajib di server HTTPS agar cookie login hanya dikirim lewat HTTPS |
| `APP_TZ` | Zona waktu untuk hitungan deadline (default `Asia/Jakarta`) |
| `VAPID_SUBJECT` | Email kontak untuk Web Push, format `mailto:email@contoh.com` |
| `SMTP_USER`, `SMTP_PASSWORD` | Akun Gmail pengirim email pengingat (pakai App Password) |

Notifikasi push butuh `vapid_private.pem` dan `vapid_public.txt` (buat dengan `python gen_vapid.py`). Jangan commit `vapid_private.pem`.

## Pengingat otomatis

Pengingat dikirim oleh `run_reminders.py`, yang memeriksa semua pengguna sekaligus. Jalankan secara berkala (bukan sebagai proses yang menggantung):

```bash
python run_reminders.py
```

Di alwaysdata, daftarkan sebagai **Scheduled task** (misalnya tiap 15 menit) dengan perintah:

```
/home/taskly/Taskly-Probstat/venv/bin/python /home/taskly/Taskly-Probstat/run_reminders.py
```

Setiap pengguna mengatur pengingatnya sendiri di menu **Pengaturan**.

## Data lama (versi satu pengguna)

Jika database sudah berisi tugas dari versi sebelumnya, tabelnya dimigrasikan otomatis tanpa menghapus data. Akun yang **pertama kali mendaftar** akan memiliki data lama tersebut.
