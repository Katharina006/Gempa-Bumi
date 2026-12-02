#!/usr/bin/env python3
"""
Menyimpan seluruh hasil query wajib + bukti integritas sebuah sesi ke
logs/hasil_query_sesi_<N>.txt  (untuk dilampirkan di laporan).

  python scripts/ekspor_hasil.py            # sesi LIVE terakhir
  python scripts/ekspor_hasil.py --sesi 7   # sesi tertentu
  python scripts/ekspor_hasil.py --min-mag 2.5
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg  # noqa: E402

from gempa_config import ROOT, tabel_teks, wajib_database_url  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sesi", type=int)
    ap.add_argument("--min-mag", type=float, default=4.5)
    a = ap.parse_args()

    with psycopg.connect(wajib_database_url()) as conn:
        sesi = a.sesi
        if sesi is None:
            r = conn.execute("SELECT max(sesi_id) FROM sesi_pengambilan WHERE mode = 'live'").fetchone()
            if not r or r[0] is None:
                sys.exit("Belum ada sesi live. Jalankan 6_SESI_LIVE_35_MENIT.bat dulu.")
            sesi = int(r[0])

        bagian = [
            ("Ringkasan sesi (diterima vs unik, duplikat, ditolak, jeda maks)",
             "SELECT * FROM ringkasan_sesi(%s)", (sesi,)),
            ("Latensi: median, P95, jumlah sampel (detik)",
             "SELECT * FROM statistik_latensi(%s)", (sesi,)),
            ("Gangguan koneksi dan celah polling",
             "SELECT * FROM daftar_gangguan(%s)", (sesi,)),
            ("Payload ditolak pada sesi ini",
             "SELECT d.poll_id, d.event_id, d.alasan FROM payload_ditolak d "
             "JOIN polling p USING (poll_id) WHERE p.sesi_id = %s ORDER BY d.tolak_id", (sesi,)),
            (f"Q1 - Gempa terbaru M >= {a.min_mag}",
             "SELECT * FROM q1_gempa_terbaru(%s::numeric, 30)", (a.min_mag,)),
            ("Q2 - Rekap per jam (UTC) dan kelas kedalaman, 24 jam",
             "SELECT * FROM q2_rekap_per_jam(24)", None),
            ("Q3 - Riwayat revisi magnitudo (kejadian dengan >= 2 versi)",
             "SELECT * FROM q3_riwayat_magnitudo(NULL)", None),
        ]
        out = [f"# HASIL QUERY SESI {sesi} - diekspor {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC",
               "# Sumber: USGS Earthquake Hazards Program, feed all_day.geojson"]
        for judul, sql, params in bagian:
            out += ["", f"## {judul}", f"-- {sql}"]
            out += tabel_teks(conn, sql, params)

    (ROOT / "logs").mkdir(exist_ok=True)
    path = ROOT / "logs" / f"hasil_query_sesi_{sesi}.txt"
    path.write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))
    print(f"\nTersimpan: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
