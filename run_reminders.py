"""Pengingat deadline untuk semua user.

Jalankan lewat Scheduled task di alwaysdata (bukan dengan nohup/screen), misalnya tiap 15 menit:

    /home/taskly/Taskly-Probstat/venv/bin/python /home/taskly/Taskly-Probstat/run_reminders.py
"""
import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))

from app import run_all_reminders  # noqa: E402

if __name__ == "__main__":
    try:
        run_all_reminders()
    except Exception as exc:  # tampil di log Scheduled task
        print("Pengingat gagal:", exc)
        sys.exit(1)
