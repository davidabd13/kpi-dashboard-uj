-- =====================================================================
-- 008_jadwal_shift.sql : jadwal shift harian (diisi TL) + jenis absen pada alasan adjustment
-- Jalankan SETELAH 001-007 dan SEBELUM memakai kode baru. Aman dijalankan berulang.
-- (Menggantikan rancangan "008_jam_batas_otomatis" yang sebelumnya; file itu tidak perlu dijalankan.)
-- =====================================================================

-- 1. Jadwal shift: satu baris per manpower per tanggal (kosong = tidak ada jadwal)
create table if not exists jadwal_shift (
  id_manpower  text not null,
  tanggal      date not null,
  shift        text not null check (shift in ('pagi','siang','mobile','libur')),
  diubah_oleh  uuid references pengguna(id),
  diubah_at    timestamptz not null default now(),
  primary key (id_manpower, tanggal)
);
create index if not exists ix_jadwal_tanggal on jadwal_shift (tanggal);
alter table jadwal_shift enable row level security;           -- tanpa policy = anon/authenticated ditolak
revoke all on jadwal_shift from anon, authenticated;

-- 2. Jenis absen pada alasan adjustment (untuk tabel Absensi di PPT): SKD / S / I
alter table kategori_alasan add column if not exists jenis_absen text;
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'ck_alasan_jenis_absen') then
    alter table kategori_alasan add constraint ck_alasan_jenis_absen check (jenis_absen in ('SKD', 'S', 'I'));
  end if;
end $$;

update kategori_alasan set jenis_absen = 'SKD' where kode = 'sakit_izin_dokumen' and jenis_absen is null;
insert into kategori_alasan (kode, nama, wajib_bukti, urutan, jenis_absen) values
  ('sakit_tanpa_skd', 'Sakit tanpa SKD', false, 6, 'S'),
  ('izin',            'Izin',            false, 7, 'I')
on conflict (kode) do nothing;

-- 3. Standar jam masuk per shift (bisa diubah di Pengaturan > Standar shift)
insert into pengaturan_kpi (kunci, peran, nilai) values
  ('shift', 'semua', '{"pagi": {"awal": "06:00", "batas": "09:00"},
                       "siang": {"awal": "13:00", "batas": "14:30"},
                       "mobile": {"awal": "06:00", "batas": "09:00"}}'::jsonb)
on conflict do nothing;

-- Cek: select * from kategori_alasan order by urutan;  select count(*) from jadwal_shift;
