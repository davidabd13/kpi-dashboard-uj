-- =====================================================================
-- 006_rincian_adjustment.sql : kolom rincian temuan pada adjustment (toko/tanggal yang dikoreksi)
-- Jalankan di database yang SUDAH berjalan. Aman dijalankan berulang. Instalasi baru sudah memuatnya di 001.
-- =====================================================================
alter table adjustment add column if not exists rincian jsonb;
