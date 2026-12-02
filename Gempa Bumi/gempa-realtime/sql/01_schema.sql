-- =====================================================================
-- 01_schema.sql  —  Skema fisik Pemantauan Gempa Bumi (USGS GeoJSON)
-- DBMS: PostgreSQL 14+
-- Jalankan: psql "$DATABASE_URL" -f sql/01_schema.sql
-- =====================================================================
-- Entitas (ERD):
--   sesi_pengambilan  1 ──< polling 1 ──< versi_kejadian >── 1 kejadian
--                              polling 1 ──< payload_ditolak
-- Kunci unik versi = (event_id, updated_at)  ← ID kejadian + waktu revisi
-- =====================================================================

DROP TABLE IF EXISTS payload_ditolak  CASCADE;
DROP TABLE IF EXISTS versi_kejadian   CASCADE;
DROP TABLE IF EXISTS kejadian         CASCADE;
DROP TABLE IF EXISTS polling          CASCADE;
DROP TABLE IF EXISTS sesi_pengambilan CASCADE;

-- ---------------------------------------------------------------------
-- 1. SESI PENGAMBILAN: satu kali kolektor dijalankan (mis. sesi 30 menit)
-- ---------------------------------------------------------------------
CREATE TABLE sesi_pengambilan (
    sesi_id        SERIAL       PRIMARY KEY,
    mulai          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    selesai        TIMESTAMPTZ,
    mode           VARCHAR(10)  NOT NULL,           -- live | replay | uji
    sumber_url     TEXT         NOT NULL,
    interval_detik INTEGER      NOT NULL,
    catatan        TEXT,
    CONSTRAINT ck_sesi_mode     CHECK (mode IN ('live', 'replay', 'uji')),
    CONSTRAINT ck_sesi_interval CHECK (interval_detik > 0),
    CONSTRAINT ck_sesi_waktu    CHECK (selesai IS NULL OR selesai >= mulai)
);

-- ---------------------------------------------------------------------
-- 2. POLLING: satu permintaan HTTP ke feed (setiap 60 detik)
--    received_at = waktu diterima kolektor (jam lokal kolektor, UTC)
-- ---------------------------------------------------------------------
CREATE TABLE polling (
    poll_id          BIGSERIAL    PRIMARY KEY,
    sesi_id          INTEGER      NOT NULL REFERENCES sesi_pengambilan(sesi_id) ON DELETE CASCADE,
    requested_at     TIMESTAMPTZ  NOT NULL,
    received_at      TIMESTAMPTZ,                   -- NULL bila koneksi gagal
    http_status      INTEGER,
    feed_generated   TIMESTAMPTZ,                   -- metadata.generated dari USGS
    jumlah_fitur     INTEGER      NOT NULL DEFAULT 0, -- event diterima pada respons ini
    jumlah_baru      INTEGER      NOT NULL DEFAULT 0, -- versi baru tersimpan
    jumlah_duplikat  INTEGER      NOT NULL DEFAULT 0,
    jumlah_ditolak   INTEGER      NOT NULL DEFAULT 0,
    status           VARCHAR(12)  NOT NULL,         -- ok | gagal | tidak_valid
    pesan_galat      TEXT,
    berkas_mentah    TEXT,                          -- nama berkas respons yang disimpan (untuk replay)
    CONSTRAINT ck_poll_status CHECK (status IN ('ok', 'gagal', 'tidak_valid')),
    CONSTRAINT ck_poll_waktu  CHECK (received_at IS NULL OR received_at >= requested_at),
    CONSTRAINT ck_poll_jumlah CHECK (jumlah_fitur >= 0 AND jumlah_baru >= 0
                                     AND jumlah_duplikat >= 0 AND jumlah_ditolak >= 0)
);
CREATE INDEX idx_polling_sesi     ON polling (sesi_id, requested_at);
CREATE INDEX idx_polling_received ON polling (received_at DESC);

-- ---------------------------------------------------------------------
-- 3. KEJADIAN: identitas gempa yang stabil (tidak berubah antar revisi)
-- ---------------------------------------------------------------------
CREATE TABLE kejadian (
    event_id  VARCHAR(40)  PRIMARY KEY,             -- feature.id, mis. 'us7000abcd'
    net       VARCHAR(10)  NOT NULL,                -- jaringan pemilik, mis. 'us', 'ak'
    code      VARCHAR(30)  NOT NULL,                -- kode dalam jaringan
    CONSTRAINT ck_kejadian_id CHECK (length(event_id) BETWEEN 2 AND 40)
);

-- ---------------------------------------------------------------------
-- 4. VERSI KEJADIAN: satu baris per revisi yang dipublikasikan USGS
--    PK (event_id, updated_at) = kunci unik versi → mencegah duplikasi
-- ---------------------------------------------------------------------
CREATE TABLE versi_kejadian (
    event_id     VARCHAR(40)   NOT NULL REFERENCES kejadian(event_id) ON DELETE CASCADE,
    updated_at   TIMESTAMPTZ   NOT NULL,            -- properties.updated  (waktu revisi)
    event_time   TIMESTAMPTZ   NOT NULL,            -- properties.time     (waktu kejadian)
    place        TEXT,                              -- properties.place
    latitude     NUMERIC(8,5)  NOT NULL,
    longitude    NUMERIC(8,5)  NOT NULL,
    depth_km     NUMERIC(7,3)  NOT NULL,
    mag          NUMERIC(4,2),                      -- boleh NULL (USGS kadang belum punya)
    mag_type     VARCHAR(10),
    status       VARCHAR(10)   NOT NULL,            -- automatic | reviewed | deleted
    event_type   VARCHAR(30)   NOT NULL,            -- earthquake, quarry blast, explosion, ...
    poll_id      BIGINT        NOT NULL REFERENCES polling(poll_id),  -- polling yang pertama kali menerima versi ini
    PRIMARY KEY (event_id, updated_at),
    CONSTRAINT ck_ver_lat    CHECK (latitude  BETWEEN -90  AND 90),
    CONSTRAINT ck_ver_lon    CHECK (longitude BETWEEN -180 AND 180),
    CONSTRAINT ck_ver_depth  CHECK (depth_km  BETWEEN -10  AND 800),
    CONSTRAINT ck_ver_mag    CHECK (mag IS NULL OR mag BETWEEN -2 AND 10),
    CONSTRAINT ck_ver_status CHECK (status IN ('automatic', 'reviewed', 'deleted')),
    CONSTRAINT ck_ver_waktu  CHECK (updated_at >= event_time - INTERVAL '1 minute')
);
-- Indeks berdasarkan pola akses:
--   PK (event_id, updated_at)  → versi terbaru per kejadian & riwayat revisi
CREATE INDEX idx_versi_event_time ON versi_kejadian (event_time DESC);   -- gempa terbaru / rekap per jam
CREATE INDEX idx_versi_poll       ON versi_kejadian (poll_id);           -- analisis latensi per sesi

-- ---------------------------------------------------------------------
-- 5. PAYLOAD DITOLAK: bukti penolakan data tidak valid
-- ---------------------------------------------------------------------
CREATE TABLE payload_ditolak (
    tolak_id   BIGSERIAL    PRIMARY KEY,
    poll_id    BIGINT       NOT NULL REFERENCES polling(poll_id) ON DELETE CASCADE,
    event_id   VARCHAR(80),                         -- bisa NULL bila id pun tidak ada
    alasan     TEXT         NOT NULL,
    payload    JSONB        NOT NULL
);
CREATE INDEX idx_tolak_poll ON payload_ditolak (poll_id);
