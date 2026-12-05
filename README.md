# Taskly Web

Aplikasi pengelolaan dan prioritas tugas mahasiswa menggunakan HTML, CSS, JavaScript, Python Flask, dan MySQL.

## 1. Persiapan
Pastikan Python dan MySQL (Laragon/XAMPP) sudah tersedia.

Buka terminal di folder project, lalu jalankan:
```bash
python -m pip install -r requirements.txt
```

## 2. Database MySQL
1. Jalankan MySQL dari Laragon atau XAMPP.
2. Buka phpMyAdmin atau HeidiSQL.
3. Import file `database.sql`.
4. Default koneksi:
   - Host: localhost
   - User: root
   - Password: kosong
   - Database: taskly

Jika konfigurasi MySQL berbeda, atur environment variable `DB_HOST`, `DB_USER`, `DB_PASSWORD`, dan `DB_NAME`.

## 3. Menjalankan aplikasi
```bash
python app.py
```
Buka browser ke:
`http://127.0.0.1:5000`

## Catatan
- Jika MySQL tidak dapat dihubungi, aplikasi otomatis menggunakan data contoh sementara di memori. Data pada mode ini tidak permanen.
- Rumus prioritas pada starter ini merupakan heuristik awal berdasarkan keterangan pada UI desktop: 50% deadline, 30% kesulitan, 20% beban tugas lain. Jika ingin mempertahankan persis algoritma dari `taskly.py` lama, kirimkan file `taskly.py` agar fungsi perhitungannya bisa disamakan.
- Grafik dan dashboard diperbarui dari data API Flask.
