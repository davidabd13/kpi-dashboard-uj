-- =====================================================================
-- 003_seed.sql : Data awal (pengaturan KPI, kategori alasan, pengguna)
-- Jalankan SETELAH 001 dan 002.
-- =====================================================================

-- ---------- Pengaturan KPI (nilai awal; bisa diubah di menu Pengaturan) ----------
insert into pengaturan_kpi (kunci, peran, nilai) values
('bobot', 'semua', '{
  "absensi_keterlambatan": 15,
  "absensi_izin": 10,
  "price_facing_kelengkapan": 15,
  "price_facing_akurasi": 10,
  "dokumentasi": 20,
  "promo": 20,
  "expired": 10
}'::jsonb),
('aturan', 'semua', '{
  "toleransi_terlambat": 3,
  "pengurangan_per_terlambat": 3,
  "pengurangan_per_izin_tanpa_keterangan": 2.5,
  "batas_salah_price_facing": 0.20,
  "batas_pencapaian_penuh": 0.95
}'::jsonb),
('kategori_skor', 'semua', '[
  {"min": 90, "nama": "Sangat baik"},
  {"min": 80, "nama": "Baik"},
  {"min": 70, "nama": "Cukup"},
  {"min": 0,  "nama": "Perlu pembinaan"}
]'::jsonb),
('proses', 'semua', '{
  "batas_adjustment_hari": 5,
  "retensi_detail_bulan": 6
}'::jsonb)
on conflict do nothing;

-- ---------- Kategori alasan adjustment ----------
insert into kategori_alasan (kode, nama, wajib_bukti, urutan) values
('sakit_izin_dokumen', 'Sakit / izin berdokumen',      true,  1),
('kendala_sistem',     'Kendala sinyal / sistem',      true,  2),
('toko_tutup',         'Toko tutup / tidak ada akses', true,  3),
('force_majeure',      'Force majeure',                true,  4),
('lainnya',            'Lainnya',                      false, 5)
on conflict do nothing;

-- ---------- Pengguna awal ----------
-- Password awal 123456 untuk semua; sistem MEMAKSA ganti password saat login pertama.
-- Ganti username/nama TL sesuai nama sebenarnya (username dipakai untuk login).
insert into pengguna (username, nama, peran, wilayah, password_hash) values
('david',        'David',        'admin', null,           extensions.crypt('123456', extensions.gen_salt('bf'))),
('tl_jakarta1',  'TL Jakarta 1', 'tl',    'Jakarta 1',    extensions.crypt('123456', extensions.gen_salt('bf'))),
('tl_jakarta2',  'TL Jakarta 2', 'tl',    'Jakarta 2',    extensions.crypt('123456', extensions.gen_salt('bf'))),
('tl_outer',     'TL Outer Island', 'tl', 'Outer Island', extensions.crypt('123456', extensions.gen_salt('bf')))
on conflict do nothing;

-- ---------- Tes login (harus mengembalikan 1 baris) ----------
-- select * from verifikasi_login('david', '123456');
