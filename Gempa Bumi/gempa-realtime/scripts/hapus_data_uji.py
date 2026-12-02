#!/usr/bin/env python3
"""Menghapus data uji berlabel (event 'uji...' dan sesi mode 'uji'). Data live/replay tidak disentuh."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import psycopg  # noqa: E402

from gempa_config import ROOT, wajib_database_url  # noqa: E402

with psycopg.connect(wajib_database_url(), autocommit=True) as conn:
    sebelum = conn.execute("SELECT count(*) FROM kejadian WHERE event_id LIKE 'uji%'").fetchone()[0]
    conn.execute((ROOT / "sql" / "hapus_data_uji.sql").read_text(encoding="utf-8"))
    sisa = conn.execute("SELECT count(*) FROM sesi_pengambilan WHERE mode = 'uji'").fetchone()[0]
print(f"Data uji dihapus: {sebelum} kejadian uji. Sesi uji tersisa: {sisa}.")
