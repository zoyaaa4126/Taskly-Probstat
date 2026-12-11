-- Taskly: skema database (multi-user).
--
-- Aplikasi membuat semua tabel ini OTOMATIS saat pertama kali dijalankan,
-- jadi mengimpor file ini bersifat opsional. Pakai file ini hanya jika ingin
-- membuat tabel secara manual (misalnya lewat phpMyAdmin).
--
-- Pilih database yang benar lebih dulu. Di lokal bisa dibuka dengan baris di bawah;
-- di alwaysdata database sudah dibuat lewat panel, jadi jangan jalankan CREATE DATABASE.
--
-- CREATE DATABASE IF NOT EXISTS taskly CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
-- USE taskly;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nama VARCHAR(100) NOT NULL,
    email VARCHAR(190) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS mata_kuliah (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    nama VARCHAR(150) NOT NULL,
    UNIQUE KEY uq_mk_user_nama (user_id, nama),
    CONSTRAINT fk_mk_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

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
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id INT PRIMARY KEY,
    enabled TINYINT NOT NULL DEFAULT 1,
    email VARCHAR(190) NOT NULL DEFAULT '',
    days_before INT NOT NULL DEFAULT 3,
    every_n INT NOT NULL DEFAULT 1,
    unit VARCHAR(10) NOT NULL DEFAULT 'hari',
    CONSTRAINT fk_set_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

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
);

CREATE TABLE IF NOT EXISTS reminder_log (
    user_id INT NOT NULL,
    log_key VARCHAR(100) NOT NULL,
    sent_at BIGINT NOT NULL,
    PRIMARY KEY (user_id, log_key),
    CONSTRAINT fk_log_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
