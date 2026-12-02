#!/usr/bin/env python3
"""
Menjalankan skenario uji integritas dan menyimpan buktinya ke logs/hasil_uji_<waktu>.txt

  python tests/jalankan_uji.py              # uji revisi + duplikasi + payload tidak valid
  python tests/jalankan_uji.py --duplikasi-mentah data/mentah/20261127T020000Z.geojson
        # tambahan: kirim ulang RESPONS USGS ASLI yang sama 2x (uji duplikasi data aktual)

Uji gangguan koneksi dilakukan saat sesi live (lihat README bagian Pengujian).
"""
import argparse
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gempa_config import ROOT, tabel_teks, wajib_database_url  # noqa: E402

DATABASE_URL = wajib_database_url()
KOLEKTOR = [sys.executable, str(ROOT / "collector" / "kolektor.py")]
UJI = ROOT / "data" / "uji"
out_lines: list[str] = []


def tulis(s: str = "") -> None:
    print(s)
    out_lines.append(s)


def tabel(conn, judul: str, sql: str, params=None) -> None:
    tulis(f"\n## {judul}\n-- {sql.strip()}")
    for baris in tabel_teks(conn, sql, params):
        tulis(baris)


def kolektor(*args: str) -> int:
    tulis(f"\n$ python collector/kolektor.py {' '.join(args)}")
    env = dict(os.environ, PYTHONUTF8="1")
    p = subprocess.run(KOLEKTOR + list(args), capture_output=True, text=True, cwd=ROOT,
                       encoding="utf-8", errors="replace", env=env)
    for line in (p.stdout + p.stderr).strip().splitlines():
        tulis("   " + line)
    with psycopg.connect(DATABASE_URL) as c:
        return int(c.execute("SELECT max(sesi_id) FROM sesi_pengambilan").fetchone()[0])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--duplikasi-mentah", help="berkas respons USGS asli dari data/mentah/ "
                    "(default: berkas terbaru di data/mentah/ bila ada)")
    args = ap.parse_args()
    if not args.duplikasi_mentah:
        mentah = sorted((ROOT / "data" / "mentah").glob("*.geojson"))
        if mentah:
            args.duplikasi_mentah = str(mentah[-1].relative_to(ROOT))

    tulis(f"# HASIL UJI INTEGRITAS — {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
    tulis("# Data dengan event_id 'uji...' adalah DATA UJI BERLABEL, bukan data USGS.")
    subprocess.run([sys.executable, str(ROOT / "tests" / "buat_data_uji.py")], check=True)

    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute((ROOT / "sql" / "hapus_data_uji.sql").read_text(encoding="utf-8"))

        tulis("\n=== UJI 1: Penyimpanan versi (revisi berlabel) ===")
        s1 = kolektor("uji", "data/uji/uji_revisi_1.geojson", "data/uji/uji_revisi_2.geojson",
                      "data/uji/uji_revisi_3.geojson", "--jeda", "0.3", "--catatan", "UJI 1 revisi berlabel")
        tabel(conn, "Riwayat revisi magnitudo data uji (Q3)",
              "SELECT event_id, versi_ke, waktu_revisi, mag, mag_sebelumnya, selisih, status "
              "FROM q3_riwayat_magnitudo(NULL) WHERE event_id LIKE 'uji%'")
        tabel(conn, "Ringkasan sesi uji 1", "SELECT * FROM ringkasan_sesi(%s)", (s1,))

        tulis("\n=== UJI 2: Pengiriman ulang payload yang sama (duplikasi) ===")
        n0 = conn.execute("SELECT count(*) FROM versi_kejadian").fetchone()[0]
        s2 = kolektor("uji", "data/uji/uji_revisi_3.geojson", "--ulang", "2", "--jeda", "0.3",
                      "--catatan", "UJI 2 duplikasi")
        n1 = conn.execute("SELECT count(*) FROM versi_kejadian").fetchone()[0]
        tabel(conn, "Ringkasan sesi uji 2", "SELECT * FROM ringkasan_sesi(%s)", (s2,))
        tulis(f"Jumlah versi sebelum = {n0}, sesudah = {n1}  ->  "
              f"{'LULUS (tidak bertambah)' if n0 == n1 else 'GAGAL'}")

        tulis("\n=== UJI 3: Payload tidak valid ===")
        s3 = kolektor("uji", "data/uji/uji_tidak_valid.geojson", "data/uji/uji_bukan_geojson.geojson",
                      "--jeda", "0.3", "--catatan", "UJI 3 payload tidak valid")
        tabel(conn, "Payload ditolak beserta alasannya",
              "SELECT d.poll_id, d.event_id, d.alasan FROM payload_ditolak d "
              "JOIN polling p USING (poll_id) WHERE p.sesi_id = %s ORDER BY d.tolak_id", (s3,))
        tabel(conn, "Status polling sesi uji 3",
              "SELECT poll_id, status, jumlah_fitur, jumlah_baru, jumlah_duplikat, jumlah_ditolak, pesan_galat "
              "FROM polling WHERE sesi_id = %s ORDER BY poll_id", (s3,))

        if args.duplikasi_mentah:
            tulis("\n=== UJI 2b: Respons USGS ASLI yang sama dikirim ulang (mode replay) ===")
            kolektor("replay", args.duplikasi_mentah, "--jeda", "0.5",
                     "--catatan", "UJI 2b kiriman pertama (memastikan data ada)")
            n0 = conn.execute("SELECT count(*) FROM versi_kejadian").fetchone()[0]
            s4 = kolektor("replay", args.duplikasi_mentah, "--ulang", "2", "--jeda", "0.5",
                          "--catatan", "UJI 2b duplikasi respons asli")
            n1 = conn.execute("SELECT count(*) FROM versi_kejadian").fetchone()[0]
            tabel(conn, "Ringkasan sesi uji 2b", "SELECT * FROM ringkasan_sesi(%s)", (s4,))
            tulis(f"Jumlah versi sebelum = {n0}, sesudah = {n1}  ->  "
                  f"{'LULUS (tidak bertambah)' if n0 == n1 else 'GAGAL'}")

    (ROOT / "logs").mkdir(exist_ok=True)
    path = ROOT / "logs" / f"hasil_uji_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.txt"
    path.write_text("\n".join(out_lines), encoding="utf-8")
    print(f"\nBukti uji disimpan: {path.relative_to(ROOT)}")
    print("Setelah screenshot dashboard, hapus data uji: double-click 5_HAPUS_DATA_UJI.bat")


if __name__ == "__main__":
    main()
