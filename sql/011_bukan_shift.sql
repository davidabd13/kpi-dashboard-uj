-- =====================================================================
-- 011_bukan_shift.sql : tanda "Bukan toko shift" di menu Jadwal Shift
-- Toko yang terbaca stay (1 toko sehari) tetapi bukan toko shift. Hari kerja di toko itu dinilai
-- dengan batas mobile (Pengaturan > Jam masuk mobile), bukan rentang jam toko.
-- Jalankan SETELAH 010 dan SEBELUM memakai kode baru. Aman dijalankan berulang.
-- =====================================================================
alter table jam_toko add column if not exists bukan_shift boolean not null default false;

-- Cek: select bukan_shift, count(*) from jam_toko group by bukan_shift;
