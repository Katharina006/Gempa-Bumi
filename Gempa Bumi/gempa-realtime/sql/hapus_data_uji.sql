-- Menghapus SEMUA data uji berlabel (event_id 'uji...' dan sesi mode 'uji')
-- tanpa menyentuh data live/replay.
BEGIN;
DELETE FROM kejadian WHERE event_id LIKE 'uji%';          -- versi ikut terhapus (CASCADE)
DELETE FROM sesi_pengambilan s WHERE s.mode = 'uji'
   AND NOT EXISTS (SELECT 1 FROM versi_kejadian v JOIN polling p USING (poll_id) WHERE p.sesi_id = s.sesi_id);
COMMIT;
