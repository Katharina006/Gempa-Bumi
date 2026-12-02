#!/usr/bin/env python3
"""
Setup sekali jalan (dipanggil 1_SETUP.bat):
  1. menanyakan koneksi PostgreSQL (cukup Enter untuk nilai default + isi password)
  2. menguji koneksi
  3. membuat database 'gempa' bila belum ada
  4. menyimpan DATABASE_URL ke file .env (tidak ikut di-commit)
  5. membuat tabel, fungsi, dan query
"""
import argparse
import getpass
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg  # noqa: E402

from gempa_config import ENV_FILE  # noqa: E402
from init_db import inisialisasi  # noqa: E402


def tanya(label: str, default: str) -> str:
    v = input(f"{label} [{default}]: ").strip()
    return v or default


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host"); ap.add_argument("--port"); ap.add_argument("--user")
    ap.add_argument("--password"); ap.add_argument("--db", default="gempa")
    a = ap.parse_args()

    print("=== Setup koneksi PostgreSQL ===  (tekan Enter untuk memakai nilai di dalam [ ])")
    host = a.host or tanya("Host", "localhost")
    port = a.port or tanya("Port", "5432")
    user = a.user or tanya("User", "postgres")
    pw = a.password if a.password is not None else getpass.getpass(
        f"Password PostgreSQL untuk '{user}' (tidak tampil saat diketik): ")
    db = a.db

    base = f"postgresql://{quote(user, safe='')}:{quote(pw, safe='')}@{host}:{port}"
    print("\nMenguji koneksi ...")
    try:
        with psycopg.connect(f"{base}/postgres", autocommit=True, connect_timeout=5) as conn:
            ada = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db,)).fetchone()
            if ada:
                print(f"Database '{db}' sudah ada.")
            else:
                conn.execute(f'CREATE DATABASE "{db}"')
                print(f"Database '{db}' dibuat.")
    except psycopg.OperationalError as e:
        pesan = str(e).lower()
        print("\nGAGAL terhubung ke PostgreSQL.")
        if "password" in pesan or "authentication" in pesan:
            print("-> Password salah. Jalankan 1_SETUP.bat lagi dan ketik password yang dipakai saat instal PostgreSQL.")
        elif "refused" in pesan or "could not connect" in pesan or "timeout" in pesan:
            print("-> Server PostgreSQL belum berjalan. Buka 'Services' di Windows, cari 'postgresql', klik Start.")
        print(f"\nDetail: {e}")
        sys.exit(1)

    url = f"{base}/{db}"
    ENV_FILE.write_text("# Dibuat otomatis oleh 1_SETUP.bat - JANGAN di-commit\n"
                        f"DATABASE_URL={url}\n", encoding="utf-8")
    print(f"Pengaturan disimpan di {ENV_FILE.name}\n")

    print("Membuat tabel dan query ...")
    inisialisasi(url)
    print("\nSETUP SELESAI. Lanjut: double-click 2_UJI_SUMBER_3_MENIT.bat")


if __name__ == "__main__":
    main()
