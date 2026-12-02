#!/usr/bin/env python3
"""
Inisialisasi skema basis data (dipanggil otomatis oleh 1_SETUP.bat).
Bila tabel sudah berisi data, meminta konfirmasi sebelum menghapusnya.

  python scripts/init_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg  # noqa: E402

from gempa_config import ROOT, wajib_database_url  # noqa: E402

URUTAN = ["01_schema.sql", "02_ingest.sql", "03_views_queries.sql"]


def jumlah_data(conn) -> int:
    ada = conn.execute("SELECT to_regclass('public.versi_kejadian') IS NOT NULL").fetchone()[0]
    if str(ada).lower() not in ("true", "t"):
        return 0
    return int(conn.execute("SELECT count(*) FROM versi_kejadian").fetchone()[0])


def inisialisasi(url: str, paksa: bool = False) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        n = jumlah_data(conn)
        if n and not paksa:
            print(f"\nPERINGATAN: basis data sudah berisi {n} versi kejadian.")
            print("Inisialisasi ulang akan MENGHAPUS SEMUA data (termasuk hasil sesi live).")
            if input("Ketik HAPUS untuk lanjut, atau Enter untuk membatalkan: ").strip() != "HAPUS":
                print("Dibatalkan. Skema dan data lama tetap dipakai.")
                return
        for nama in URUTAN:
            conn.execute((ROOT / "sql" / nama).read_text(encoding="utf-8"))
            print(f"OK  {nama}")
        n_tabel = conn.execute("SELECT count(*) FROM information_schema.tables "
                               "WHERE table_schema='public' AND table_type='BASE TABLE'").fetchone()[0]
        print(f"Selesai: {n_tabel} tabel siap.")


if __name__ == "__main__":
    inisialisasi(wajib_database_url(), paksa="--paksa" in sys.argv)
