-- =====================================================================
-- 002_keamanan.sql : Kunci semua tabel dari akses publik
-- Jalankan SETELAH 001_schema.sql
--
-- Prinsip: aplikasi Streamlit memakai SERVICE ROLE KEY (disimpan di
-- Streamlit secrets, tidak pernah dikirim ke browser). Role anon/authenticated
-- tidak boleh membaca atau menulis apa pun. Pembatasan "TL hanya melihat
-- timnya" ditegakkan di lapisan service Python (filter tl_id pada query).
-- =====================================================================

-- 1. Aktifkan RLS di semua tabel (tanpa policy = anon/authenticated ditolak)
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

-- 2. Cabut hak akses role publik
revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
revoke execute on all functions in schema public from public, anon, authenticated;

-- 3. Objek baru ke depan juga tidak otomatis terbuka
alter default privileges in schema public revoke all on tables    from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke execute on functions from public, anon, authenticated;

-- 4. Satu-satunya yang boleh dipanggil anon: ping() untuk job anti auto-pause
grant execute on function public.ping() to anon;

-- Cek cepat (harus kosong / false untuk anon):
--   select has_table_privilege('anon', 'public.pengguna', 'select');  -- false
