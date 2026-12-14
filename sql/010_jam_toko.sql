-- =====================================================================
-- 010_jam_toko.sql : rentang jam masuk per toko stay (menggantikan jadwal_shift per orang per tanggal)
-- Jalankan SETELAH 009 dan SEBELUM memakai kode baru. Aman dijalankan berulang (isi tabel tidak berubah).
-- Baris dibuat otomatis saat laporan call disimpan; jamnya diisi TL/admin di menu Jadwal Shift.
-- =====================================================================
create table if not exists jam_toko (
  kode_toko    text primary key,                       -- nama toko (huruf besar, spasi dirapikan)
  tl_id        uuid references pengguna(id),
  area         text,
  pagi_min     time,
  pagi_max     time,
  siang_min    time,
  siang_max    time,
  dibuat_at    timestamptz not null default now(),
  diubah_oleh  uuid references pengguna(id),
  diubah_at    timestamptz,                            -- kosong = jamnya belum pernah diisi
  constraint ck_jam_toko_pagi  check ((pagi_min is null) = (pagi_max is null) and (pagi_min is null or pagi_min < pagi_max)),
  constraint ck_jam_toko_siang check ((siang_min is null) = (siang_max is null) and (siang_min is null or siang_min < siang_max))
);
create index if not exists ix_jam_toko_tl on jam_toko (tl_id);
alter table jam_toko enable row level security;        -- tanpa policy = anon/authenticated ditolak
revoke all on jam_toko from anon, authenticated;

-- Cek: select count(*) from jam_toko;   (0 sampai laporan call disimpan)
