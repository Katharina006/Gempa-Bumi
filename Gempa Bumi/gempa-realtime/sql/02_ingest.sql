-- =====================================================================
-- 02_ingest.sql  —  Fungsi penyimpanan satu fitur GeoJSON secara idempoten
-- Dipanggil kolektor:  SELECT ingest_fitur(:poll_id, :feature_json::jsonb);
-- Hasil: 'baru' | 'duplikat' | 'ditolak'
-- =====================================================================
CREATE OR REPLACE FUNCTION ingest_fitur(p_poll_id BIGINT, p_fitur JSONB)
RETURNS TEXT
LANGUAGE plpgsql
AS $$
DECLARE
    v_id      TEXT;
    v_props   JSONB;
    v_coords  JSONB;
    v_updated TIMESTAMPTZ;
    v_rows    INTEGER;
    v_lama    versi_kejadian%ROWTYPE;
    v_alasan  TEXT;
BEGIN
    -- ---------- Validasi struktur (aturan validasi tingkat aplikasi) ----------
    IF p_fitur IS NULL OR jsonb_typeof(p_fitur) <> 'object' THEN
        v_alasan := 'fitur bukan objek JSON';
    ELSIF p_fitur->>'type' IS DISTINCT FROM 'Feature' THEN
        v_alasan := 'type bukan "Feature"';
    ELSIF coalesce(p_fitur->>'id', '') = '' THEN
        v_alasan := 'id kejadian kosong';
    ELSIF jsonb_typeof(p_fitur->'properties') IS DISTINCT FROM 'object' THEN
        v_alasan := 'properties tidak ada';
    ELSIF jsonb_typeof(p_fitur->'properties'->'time')    IS DISTINCT FROM 'number'
       OR jsonb_typeof(p_fitur->'properties'->'updated') IS DISTINCT FROM 'number' THEN
        v_alasan := 'time/updated bukan angka epoch-ms';
    ELSIF jsonb_typeof(p_fitur->'properties'->'mag') NOT IN ('number', 'null') THEN
        v_alasan := 'mag bukan angka';
    ELSIF jsonb_typeof(p_fitur->'geometry'->'coordinates') IS DISTINCT FROM 'array'
       OR jsonb_array_length(p_fitur->'geometry'->'coordinates') < 3 THEN
        v_alasan := 'coordinates tidak lengkap [lon, lat, depth]';
    ELSIF jsonb_typeof(p_fitur->'geometry'->'coordinates'->0) IS DISTINCT FROM 'number'
       OR jsonb_typeof(p_fitur->'geometry'->'coordinates'->1) IS DISTINCT FROM 'number'
       OR jsonb_typeof(p_fitur->'geometry'->'coordinates'->2) IS DISTINCT FROM 'number' THEN
        v_alasan := 'coordinates bukan angka';
    END IF;

    IF v_alasan IS NOT NULL THEN
        INSERT INTO payload_ditolak (poll_id, event_id, alasan, payload)
        VALUES (p_poll_id, left(p_fitur->>'id', 80), v_alasan, coalesce(p_fitur, 'null'::jsonb));
        RETURN 'ditolak';
    END IF;

    v_id      := p_fitur->>'id';
    v_props   := p_fitur->'properties';
    v_coords  := p_fitur->'geometry'->'coordinates';
    v_updated := to_timestamp((v_props->>'updated')::numeric / 1000.0);

    -- ---------- Penyimpanan (blok ini = savepoint; gagal → dibatalkan seluruhnya) ----------
    BEGIN
        INSERT INTO kejadian (event_id, net, code)
        VALUES (v_id,
                coalesce(nullif(v_props->>'net', ''),  left(v_id, 2)),
                coalesce(nullif(v_props->>'code', ''), v_id))
        ON CONFLICT (event_id) DO NOTHING;

        INSERT INTO versi_kejadian (event_id, updated_at, event_time, place,
                                    latitude, longitude, depth_km, mag, mag_type,
                                    status, event_type, poll_id)
        VALUES (v_id,
                v_updated,
                to_timestamp((v_props->>'time')::numeric / 1000.0),
                v_props->>'place',
                (v_coords->>1)::numeric,
                (v_coords->>0)::numeric,
                (v_coords->>2)::numeric,
                (v_props->>'mag')::numeric,
                v_props->>'magType',
                coalesce(v_props->>'status', 'automatic'),
                coalesce(v_props->>'type', 'earthquake'),
                p_poll_id)
        ON CONFLICT (event_id, updated_at) DO NOTHING;

        GET DIAGNOSTICS v_rows = ROW_COUNT;
    EXCEPTION WHEN OTHERS THEN
        -- Pelanggaran CHECK (mis. lat 999), tipe data salah, dsb.
        INSERT INTO payload_ditolak (poll_id, event_id, alasan, payload)
        VALUES (p_poll_id, left(v_id, 80), 'melanggar kendala: ' || SQLERRM, p_fitur);
        RETURN 'ditolak';
    END;

    IF v_rows = 1 THEN
        RETURN 'baru';
    END IF;

    -- Kunci sudah ada → cek apakah isinya identik (duplikat murni) atau konflik
    SELECT * INTO v_lama FROM versi_kejadian
     WHERE event_id = v_id AND updated_at = v_updated;

    IF v_lama.mag      IS NOT DISTINCT FROM round((v_props->>'mag')::numeric, 2)
       AND v_lama.depth_km = round((v_coords->>2)::numeric, 3)
       AND v_lama.status   = coalesce(v_props->>'status', 'automatic') THEN
        RETURN 'duplikat';
    END IF;

    INSERT INTO payload_ditolak (poll_id, event_id, alasan, payload)
    VALUES (p_poll_id, v_id, 'konflik: kunci versi sama tetapi isi berbeda', p_fitur);
    RETURN 'ditolak';
END;
$$;
