-- =====================================================================
-- 001_schema.sql : Skema database Dashboard KPI MD & SPG
-- Cara pakai: Supabase > SQL Editor > New query > paste > Run
-- Urutan jalan: 001_schema.sql -> 002_keamanan.sql -> 003_seed.sql
-- =====================================================================

create extension if not exists pgcrypto with schema extensions;

-- ---------------------------------------------------------------------
-- 1. PENGGUNA (login sendiri, bukan Supabase Auth)
-- ---------------------------------------------------------------------
create table if not exists pengguna (
  id                    uuid primary key default gen_random_uuid(),
  username              text not null,                 -- nama untuk login
  nama                  text not null,
  peran                 text not null check (peran in ('admin','tl','manpower')),
  wilayah               text,                          -- khusus TL: Jakarta 1 / Jakarta 2 / Outer Island
  password_hash         text not null,                 -- bcrypt, bukan teks asli
  wajib_ganti_password  boolean not null default true,
  gagal_login           int not null default 0,
  terkunci_sampai       timestamptz,
  login_terakhir        timestamptz,
  aktif                 boolean not null default true,
  dibuat_at             timestamptz not null default now()
);
create unique index if not exists ux_pengguna_username on pengguna (lower(username));

-- ---------------------------------------------------------------------
-- 2. MASTER MANPOWER (kondisi terkini)
-- ---------------------------------------------------------------------
create table if not exists manpower (
  id_manpower      text primary key,
  nama             text not null,
  tipe             text not null check (tipe in ('MD MIX','MD MOD','SPG')),
  tl_id            uuid references pengguna(id),
  area             text,
  jam_batas_masuk  time not null default '09:00',      -- tidak dipakai lagi; standar jam masuk kini per shift (tabel jadwal_shift)
  aktif            boolean not null default true,
  diubah_at        timestamptz not null default now()
);
create index if not exists ix_manpower_tl on manpower (tl_id);

-- ---------------------------------------------------------------------
-- 3. PERIODE (bulan kalender, format 'YYYY-MM')
-- ---------------------------------------------------------------------
create table if not exists periode (
  id                   text primary key check (id ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  status               text not null default 'terbuka' check (status in ('terbuka','closing')),
  upload_terakhir_at   timestamptz,
  batas_adjustment     date,                           -- default H+5 setelah upload
  closed_at            timestamptz,
  closed_by            uuid references pengguna(id),
  pengaturan_snapshot  jsonb                           -- aturan/bobot yang dipakai saat closing
);

-- Foto master manpower per periode (agar skor periode lama tidak berubah
-- walau manpower pindah TL / tipe)
create table if not exists manpower_periode (
  periode_id       text not null references periode(id) on delete cascade,
  id_manpower      text not null,
  nama             text not null,
  tipe             text not null check (tipe in ('MD MIX','MD MOD','SPG')),
  tl_id            uuid references pengguna(id),
  area             text,
  jam_batas_masuk  time,
  primary key (periode_id, id_manpower)
);
create index if not exists ix_mp_periode_tl on manpower_periode (periode_id, tl_id);

-- ---------------------------------------------------------------------
-- 4. RINGKASAN SKOR SISTEM (per manpower-periode-komponen)
--    Catatan: jumlah_salah dipakai juga sebagai "jumlah pelanggaran"
--    (mis. jumlah keterlambatan, jumlah izin tanpa keterangan).
-- ---------------------------------------------------------------------
create table if not exists ringkasan_skor (
  id                bigint generated always as identity primary key,
  periode_id        text not null references periode(id) on delete cascade,
  id_manpower       text not null,
  komponen          text not null check (komponen in
                      ('absensi','price_facing','dokumentasi','promo','expired','visit')),
  sub_komponen      text not null default 'total',     -- keterlambatan/izin, kelengkapan/akurasi, total
  jumlah_seharusnya numeric,
  jumlah_terinput   numeric,
  jumlah_salah      numeric,
  persen            numeric,
  skor              numeric not null default 0,
  bobot             numeric not null default 0,        -- bobot efektif setelah redistribusi
  berlaku           boolean not null default true,     -- false = komponen tidak berlaku untuk manpower ini
  dihitung_at       timestamptz not null default now(),
  unique (periode_id, id_manpower, komponen, sub_komponen)
);
create index if not exists ix_ringkasan_periode_mp on ringkasan_skor (periode_id, id_manpower);

-- Skor total per manpower-periode (untuk ranking & snapshot closing)
create table if not exists skor_periode (
  periode_id        text not null references periode(id) on delete cascade,
  id_manpower       text not null,
  skor_sistem       numeric not null default 0,
  skor_akhir        numeric not null default 0,        -- skor sistem + adjustment disetujui
  kategori          text,
  dihitung_at       timestamptz not null default now(),
  primary key (periode_id, id_manpower)
);

-- Detail temuan (hanya periode terbaru; dibersihkan oleh bersihkan_detail_lama)
create table if not exists detail_temuan (
  id            bigint generated always as identity primary key,
  periode_id    text not null references periode(id) on delete cascade,
  id_manpower   text not null,
  komponen      text not null,
  kode_toko     text,
  account       text,
  tanggal       date,
  jenis_temuan  text not null,                         -- mis. terlambat, tidak_ada_visit, toko_tidak_diinput
  keterangan    text,
  link_bukti    text,
  data_tambahan jsonb
);
create index if not exists ix_temuan_periode_mp on detail_temuan (periode_id, id_manpower);

-- ---------------------------------------------------------------------
-- 5. ADJUSTMENT
-- ---------------------------------------------------------------------
create table if not exists kategori_alasan (
  kode         text primary key,
  nama         text not null,
  wajib_bukti  boolean not null default false,
  aktif        boolean not null default true,
  urutan       int not null default 0
);

create table if not exists adjustment (
  id                bigint generated always as identity primary key,
  periode_id        text not null references periode(id),
  id_manpower       text not null,
  komponen          text not null check (komponen in
                      ('absensi','price_facing','dokumentasi','promo','expired')),
  sub_komponen      text not null default 'total',
  koreksi_jumlah    int not null check (koreksi_jumlah > 0),
  kategori_alasan   text not null references kategori_alasan(kode),
  keterangan        text not null,
  link_bukti        text,
  status            text not null default 'diajukan'
                      check (status in ('diajukan','disetujui','ditolak','dibatalkan')),
  diajukan_oleh     uuid not null references pengguna(id),
  diajukan_at       timestamptz not null default now(),
  diputuskan_oleh   uuid references pengguna(id),
  diputuskan_at     timestamptz,
  alasan_penolakan  text,
  rincian           jsonb,                      -- temuan yang dikoreksi (toko/tanggal), bila dipilih satu per satu
  -- nilai sebelum/sesudah, diisi saat disetujui
  jumlah_sebelum    numeric,
  jumlah_sesudah    numeric,
  persen_sebelum    numeric,
  persen_sesudah    numeric,
  skor_sebelum      numeric,
  skor_sesudah      numeric,
  constraint ck_tolak_wajib_alasan
    check (status <> 'ditolak' or length(trim(coalesce(alasan_penolakan,''))) > 0)
);
create index if not exists ix_adj_periode_status on adjustment (periode_id, status);
create index if not exists ix_adj_manpower on adjustment (periode_id, id_manpower);

-- ---------------------------------------------------------------------
-- 6. AUDIT LOG (append-only) & UPLOAD LOG
-- ---------------------------------------------------------------------
create table if not exists audit_log (
  id            bigint generated always as identity primary key,
  waktu         timestamptz not null default now(),
  aktor_id      uuid,
  aktor_nama    text,
  aksi          text not null,                         -- ajukan, setujui, tolak, batalkan, closing, ubah_jam_batas, dst.
  entitas       text not null,
  entitas_id    text,
  nilai_sebelum jsonb,
  nilai_sesudah jsonb,
  alasan        text
);
create index if not exists ix_audit_entitas on audit_log (entitas, entitas_id);

create or replace function tolak_ubah_audit() returns trigger
language plpgsql as $$
begin
  raise exception 'audit_log tidak boleh diubah atau dihapus';
end $$;

drop trigger if exists trg_audit_immutable on audit_log;
create trigger trg_audit_immutable
  before update or delete on audit_log
  for each row execute function tolak_ubah_audit();

create table if not exists upload_log (
  id              bigint generated always as identity primary key,
  periode_id      text not null references periode(id) on delete cascade,
  jenis_file      text not null,
  nama_file       text not null,
  jumlah_baris    int not null,
  diupload_oleh   uuid references pengguna(id),
  waktu           timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 7. PENGATURAN KPI (bobot, aturan skor, kategori; bisa beda per tipe)
--    peran = 'semua' berlaku default; baris khusus tipe menimpa default.
-- ---------------------------------------------------------------------
create table if not exists pengaturan_kpi (
  kunci        text not null,
  peran        text not null default 'semua'
                 check (peran in ('semua','MD MIX','MD MOD','SPG')),
  nilai        jsonb not null,
  diubah_at    timestamptz not null default now(),
  diubah_oleh  uuid references pengguna(id),
  primary key (kunci, peran)
);

-- ---------------------------------------------------------------------
-- 8. VIEW MONITORING ADJUSTMENT PER TL
-- ---------------------------------------------------------------------
create or replace view v_monitoring_adjustment with (security_invoker = true) as
with tim as (
  select periode_id, tl_id, count(*) as jml_manpower
  from manpower_periode
  group by periode_id, tl_id
), aj as (
  select a.periode_id, mp.tl_id,
         count(*)                                       as jml_pengajuan,
         count(*) filter (where a.status = 'disetujui') as jml_disetujui,
         count(*) filter (where a.status = 'ditolak')   as jml_ditolak,
         count(distinct a.id_manpower)                  as jml_manpower_diajukan
  from adjustment a
  join manpower_periode mp
    on mp.periode_id = a.periode_id and mp.id_manpower = a.id_manpower
  group by a.periode_id, mp.tl_id
)
select tim.periode_id, tim.tl_id, tim.jml_manpower,
       coalesce(aj.jml_pengajuan, 0)          as jml_pengajuan,
       coalesce(aj.jml_disetujui, 0)          as jml_disetujui,
       coalesce(aj.jml_ditolak, 0)            as jml_ditolak,
       coalesce(aj.jml_manpower_diajukan, 0)  as jml_manpower_diajukan,
       round(100.0 * coalesce(aj.jml_manpower_diajukan, 0)
             / nullif(tim.jml_manpower, 0), 1) as persen_manpower_diajukan
from tim
left join aj on aj.periode_id = tim.periode_id and aj.tl_id = tim.tl_id;

-- ---------------------------------------------------------------------
-- 9. FUNGSI LOGIN (dipanggil dari Streamlit dengan service role key)
-- ---------------------------------------------------------------------
-- Terkunci 15 menit setelah 5x salah password.
create or replace function verifikasi_login(p_username text, p_password text)
returns table (user_id uuid, nama_user text, peran_user text,
               wilayah_user text, wajib_ganti boolean)
language plpgsql security definer
set search_path = public, extensions as $$
declare
  v pengguna%rowtype;
begin
  select * into v from pengguna
   where lower(username) = lower(trim(p_username)) and aktif;
  if not found then
    return;
  end if;
  if v.terkunci_sampai is not null and v.terkunci_sampai > now() then
    return;                                   -- masih terkunci
  end if;
  if v.terkunci_sampai is not null then       -- masa kunci sudah habis: mulai dari nol
    update pengguna set gagal_login = 0, terkunci_sampai = null where id = v.id;
    v.gagal_login := 0;
  end if;

  if v.password_hash = crypt(p_password, v.password_hash) then
    update pengguna
       set gagal_login = 0, terkunci_sampai = null, login_terakhir = now()
     where pengguna.id = v.id;
    return query select v.id, v.nama, v.peran, v.wilayah, v.wajib_ganti_password;
  else
    update pengguna
       set gagal_login = pengguna.gagal_login + 1,
           terkunci_sampai = case when pengguna.gagal_login + 1 >= 5
                                  then now() + interval '15 minutes' else null end
     where pengguna.id = v.id;
  end if;
end $$;

-- Ganti password (minimal 5 karakter, tidak boleh sama dengan password awal)
create or replace function ubah_password(p_user uuid, p_password_baru text)
returns void
language plpgsql security definer
set search_path = public, extensions as $$
begin
  if length(coalesce(p_password_baru, '')) < 5 then
    raise exception 'Password minimal 5 karakter';
  end if;
  if p_password_baru = '123456' then
    raise exception 'Password baru tidak boleh sama dengan password awal';
  end if;
  update pengguna
     set password_hash = crypt(p_password_baru, gen_salt('bf')),
         wajib_ganti_password = false
   where id = p_user;
end $$;

-- Reset ke password awal 123456 (dipakai admin bila ada yang lupa)
create or replace function reset_password_awal(p_user uuid)
returns void
language plpgsql security definer
set search_path = public, extensions as $$
begin
  update pengguna
     set password_hash = crypt('123456', gen_salt('bf')),
         wajib_ganti_password = true,
         gagal_login = 0,
         terkunci_sampai = null
   where id = p_user;
end $$;

-- ---------------------------------------------------------------------
-- 10. PEMBERSIHAN RETENSI & PING (anti auto-pause)
-- ---------------------------------------------------------------------
create or replace function bersihkan_detail_lama(p_bulan int default 6)
returns bigint
language plpgsql security definer
set search_path = public as $$
declare
  v_batas text;
  v_n bigint;
begin
  v_batas := to_char(date_trunc('month', now()) - make_interval(months => p_bulan), 'YYYY-MM');
  delete from detail_temuan where periode_id < v_batas;
  get diagnostics v_n = row_count;
  return v_n;
end $$;

create or replace function ping() returns text
language sql as $$ select 'ok'::text $$;
