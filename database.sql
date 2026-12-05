CREATE DATABASE IF NOT EXISTS taskly CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE taskly;

CREATE TABLE IF NOT EXISTS tugas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nama VARCHAR(150) NOT NULL,
    mata_kuliah VARCHAR(120) NOT NULL,
    deskripsi TEXT,
    tanggal_pemberian DATE NOT NULL,
    deadline DATE NOT NULL,
    kesulitan TINYINT NOT NULL,
    status TINYINT NOT NULL DEFAULT 0,
    tanggal_selesai DATE NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Opsional: contoh data awal. Jalankan sekali jika tabel masih kosong.
INSERT INTO tugas (nama,mata_kuliah,deskripsi,tanggal_pemberian,deadline,kesulitan,status)
SELECT 'Tugas Analisis Data','Probabilitas dan Statistika','Mengerjakan analisis data',CURDATE(),DATE_ADD(CURDATE(),INTERVAL 3 DAY),4,0
WHERE NOT EXISTS (SELECT 1 FROM tugas);
