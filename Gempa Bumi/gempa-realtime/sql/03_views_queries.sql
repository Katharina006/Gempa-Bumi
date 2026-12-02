-- =====================================================================
-- 03_views_queries.sql  —  View dan query wajib (dibungkus fungsi agar
-- psql dan dashboard menjalankan SQL yang persis sama)
-- =====================================================================

-- ---------------------------------------------------------------------
-- View: versi TERBARU untuk setiap kejadian (+ kelas kedalaman)
-- Kelas kedalaman (konvensi seismologi):
--   dangkal < 70 km  |  menengah 70–300 km  |  dalam > 300 km
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_versi_terbaru AS
SELECT DISTINCT ON (v.event_id)
       v.event_id, v.updated_at, v.event_time, v.place,
       v.latitude, v.longitude, v.depth_km, v.mag, v.mag_type,
       v.status, v.event_type,
       CASE WHEN v.depth_km < 70  THEN 'dangkal'
            WHEN v.depth_km <= 300 THEN 'menengah'
            ELSE 'dalam' END                                   AS kelas_kedalaman,
       count(*) OVER (PARTITION BY v.event_id)                 AS jumlah_versi
FROM versi_kejadian v
ORDER BY v.event_id, v.updated_at DESC;

-- =====================================================================
-- QUERY WAJIB 1: Gempa terbaru yang melampaui ambang magnitudo
--   SELECT * FROM q1_gempa_terbaru(4.5, 20);
-- =====================================================================
CREATE OR REPLACE FUNCTION q1_gempa_terbaru(p_min_mag NUMERIC DEFAULT 4.5,
                                            p_batas   INTEGER DEFAULT 20)
RETURNS TABLE (event_id TEXT, waktu_kejadian TIMESTAMPTZ, lokasi TEXT,
               mag NUMERIC, mag_type TEXT, kedalaman_km NUMERIC,
               kelas_kedalaman TEXT, status TEXT, jumlah_versi BIGINT,
               revisi_terakhir TIMESTAMPTZ)
LANGUAGE sql STABLE AS $$
    SELECT t.event_id, t.event_time, t.place, t.mag, t.mag_type, t.depth_km,
           t.kelas_kedalaman, t.status, t.jumlah_versi, t.updated_at
    FROM v_versi_terbaru t
    WHERE t.mag >= p_min_mag                -- mag NULL otomatis tidak lolos
      AND t.event_type = 'earthquake'
      AND t.status <> 'deleted'
    ORDER BY t.event_time DESC
    LIMIT p_batas;
$$;

-- =====================================================================
-- QUERY WAJIB 2: Rekap kejadian per jam (UTC) dan kelas kedalaman,
--               memakai versi terbaru setiap kejadian
--   SELECT * FROM q2_rekap_per_jam(24);            -- 24 jam terakhir dari sekarang
--   SELECT * FROM q2_rekap_per_jam(24, '2026-11-27 10:00+00');  -- mode replay
-- =====================================================================
DROP FUNCTION IF EXISTS q2_rekap_per_jam(INTEGER);
CREATE OR REPLACE FUNCTION q2_rekap_per_jam(p_jam_terakhir INTEGER DEFAULT 24,
                                            p_acuan TIMESTAMPTZ DEFAULT now())
RETURNS TABLE (jam_utc TIMESTAMP, kelas_kedalaman TEXT, jumlah BIGINT,
               mag_rata NUMERIC, mag_maks NUMERIC)
LANGUAGE sql STABLE AS $$
    SELECT date_trunc('hour', t.event_time AT TIME ZONE 'UTC') AS jam_utc,
           t.kelas_kedalaman,
           count(*)                    AS jumlah,
           round(avg(t.mag), 2)        AS mag_rata,
           max(t.mag)                  AS mag_maks
    FROM v_versi_terbaru t
    WHERE t.event_type = 'earthquake'
      AND t.status <> 'deleted'
      AND t.event_time >  p_acuan - make_interval(hours => p_jam_terakhir)
      AND t.event_time <= p_acuan
    GROUP BY 1, 2
    ORDER BY 1 DESC,
             array_position(ARRAY['dangkal','menengah','dalam'], t.kelas_kedalaman);
$$;

-- =====================================================================
-- QUERY WAJIB 3: Riwayat revisi magnitudo per kejadian
--   SELECT * FROM q3_riwayat_magnitudo('us7000abcd');   -- satu kejadian
--   SELECT * FROM q3_riwayat_magnitudo(NULL);           -- semua yg punya ≥2 versi
-- =====================================================================
CREATE OR REPLACE FUNCTION q3_riwayat_magnitudo(p_event_id TEXT DEFAULT NULL)
RETURNS TABLE (event_id TEXT, versi_ke BIGINT, waktu_revisi TIMESTAMPTZ,
               mag NUMERIC, mag_sebelumnya NUMERIC, selisih NUMERIC,
               mag_type TEXT, status TEXT, diterima_kolektor TIMESTAMPTZ,
               lokasi TEXT)
LANGUAGE sql STABLE AS $$
    WITH r AS (
        SELECT v.event_id, v.updated_at, v.mag, v.mag_type, v.status, v.place,
               p.received_at,
               row_number() OVER w                    AS versi_ke,
               lag(v.mag) OVER w                      AS mag_sebelumnya,
               count(*)  OVER (PARTITION BY v.event_id) AS n_versi
        FROM versi_kejadian v
        JOIN polling p ON p.poll_id = v.poll_id
        WHERE p_event_id IS NULL OR v.event_id = p_event_id
        WINDOW w AS (PARTITION BY v.event_id ORDER BY v.updated_at)
    )
    SELECT event_id, versi_ke, updated_at, mag, mag_sebelumnya,
           mag - mag_sebelumnya, mag_type, status, received_at, place
    FROM r
    WHERE p_event_id IS NOT NULL OR n_versi >= 2
    ORDER BY event_id, versi_ke;
$$;

-- =====================================================================
-- PENGUJIAN: selisih waktu (latensi) — median, P95, jumlah sampel
--   Hanya versi yang DIPUBLIKASIKAN selama sesi (updated_at >= mulai sesi),
--   agar data lama yang terambil pada polling pertama tidak mendistorsi.
--   SELECT * FROM statistik_latensi(1);
-- =====================================================================
CREATE OR REPLACE FUNCTION statistik_latensi(p_sesi_id INTEGER)
RETURNS TABLE (ukuran TEXT, n_sampel BIGINT, median_detik NUMERIC,
               p95_detik NUMERIC, min_detik NUMERIC, maks_detik NUMERIC)
LANGUAGE sql STABLE AS $$
    WITH d AS (
        SELECT extract(epoch FROM p.received_at - v.updated_at) AS pub_ke_terima,
               extract(epoch FROM p.received_at - v.event_time) AS kejadian_ke_terima
        FROM versi_kejadian v
        JOIN polling p          ON p.poll_id = v.poll_id
        JOIN sesi_pengambilan s ON s.sesi_id = p.sesi_id
        WHERE p.sesi_id = p_sesi_id
          AND v.updated_at >= s.mulai
    )
    SELECT 'revisi dipublikasi -> diterima kolektor', count(*),
           round(percentile_cont(0.5)  WITHIN GROUP (ORDER BY pub_ke_terima)::numeric, 1),
           round(percentile_cont(0.95) WITHIN GROUP (ORDER BY pub_ke_terima)::numeric, 1),
           round(min(pub_ke_terima)::numeric, 1), round(max(pub_ke_terima)::numeric, 1)
    FROM d
    UNION ALL
    SELECT 'gempa terjadi -> diterima kolektor', count(*),
           round(percentile_cont(0.5)  WITHIN GROUP (ORDER BY kejadian_ke_terima)::numeric, 1),
           round(percentile_cont(0.95) WITHIN GROUP (ORDER BY kejadian_ke_terima)::numeric, 1),
           round(min(kejadian_ke_terima)::numeric, 1), round(max(kejadian_ke_terima)::numeric, 1)
    FROM d;
$$;

-- =====================================================================
-- PENGUJIAN: ringkasan integritas sesi (diterima vs unik, duplikat, ditolak)
--   SELECT * FROM ringkasan_sesi(1);
-- =====================================================================
CREATE OR REPLACE FUNCTION ringkasan_sesi(p_sesi_id INTEGER)
RETURNS TABLE (sesi_id INTEGER, mode TEXT, mulai TIMESTAMPTZ, selesai TIMESTAMPTZ,
               durasi_menit NUMERIC, jumlah_polling BIGINT, polling_ok BIGINT,
               polling_gagal BIGINT, fitur_diterima BIGINT, versi_baru BIGINT,
               duplikat BIGINT, ditolak BIGINT, kejadian_unik_baru BIGINT,
               jeda_maks_detik NUMERIC)
LANGUAGE sql STABLE AS $$
    WITH p AS (
        SELECT * FROM polling WHERE polling.sesi_id = p_sesi_id
    ), jeda AS (
        SELECT extract(epoch FROM received_at
                       - lag(received_at) OVER (ORDER BY received_at)) AS j
        FROM p WHERE status = 'ok'
    )
    SELECT s.sesi_id, s.mode, s.mulai, s.selesai,
           round(extract(epoch FROM coalesce(s.selesai, now()) - s.mulai)::numeric / 60, 1),
           (SELECT count(*) FROM p),
           (SELECT count(*) FROM p WHERE status = 'ok'),
           (SELECT count(*) FROM p WHERE status <> 'ok'),
           (SELECT coalesce(sum(jumlah_fitur), 0)    FROM p),
           (SELECT coalesce(sum(jumlah_baru), 0)     FROM p),
           (SELECT coalesce(sum(jumlah_duplikat), 0) FROM p),
           (SELECT coalesce(sum(jumlah_ditolak), 0)  FROM p),
           (SELECT count(DISTINCT v.event_id) FROM versi_kejadian v JOIN p ON p.poll_id = v.poll_id),
           (SELECT round(max(j)::numeric, 1) FROM jeda)
    FROM sesi_pengambilan s
    WHERE s.sesi_id = p_sesi_id;
$$;

-- =====================================================================
-- PENGUJIAN: jeda/gangguan koneksi (polling gagal & celah antar sukses)
--   SELECT * FROM daftar_gangguan(1);
-- =====================================================================
CREATE OR REPLACE FUNCTION daftar_gangguan(p_sesi_id INTEGER)
RETURNS TABLE (poll_id BIGINT, requested_at TIMESTAMPTZ, status TEXT,
               pesan_galat TEXT, jeda_dari_sukses_sebelumnya_detik NUMERIC)
LANGUAGE sql STABLE AS $$
    WITH x AS (
        SELECT p.*,
               max(p.received_at) FILTER (WHERE p.status = 'ok')
                   OVER (ORDER BY p.requested_at
                         ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS sukses_sebelumnya
        FROM polling p WHERE p.sesi_id = p_sesi_id
    )
    SELECT x.poll_id, x.requested_at, x.status, x.pesan_galat,
           round(extract(epoch FROM coalesce(x.received_at, x.requested_at)
                                   - x.sukses_sebelumnya)::numeric, 1)
    FROM x
    WHERE x.status <> 'ok'
       OR extract(epoch FROM x.received_at - x.sukses_sebelumnya)
          > 1.5 * (SELECT interval_detik FROM sesi_pengambilan WHERE sesi_id = p_sesi_id)
    ORDER BY x.requested_at;
$$;
