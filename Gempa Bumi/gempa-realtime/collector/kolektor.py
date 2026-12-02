#!/usr/bin/env python3
"""
Kolektor Pemantauan Gempa Bumi — USGS GeoJSON (all_day) → PostgreSQL

Mode:
  live    : polling feed USGS setiap --interval detik (default 60) selama --durasi menit
  replay  : memutar ulang berkas respons yang pernah disimpan (diberi label 'replay')
  uji     : memutar berkas data uji berlabel (revisi buatan, payload tidak valid)

Contoh:
  python collector/kolektor.py live --durasi 35 --simpan-mentah
  python collector/kolektor.py replay data/mentah/ --jeda 1
  python collector/kolektor.py uji data/uji/uji_revisi_*.geojson
  python collector/kolektor.py replay data/mentah/20261127T020000Z.geojson --ulang 2   # uji duplikasi
"""
from __future__ import annotations

import argparse
import glob
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gempa_config import wajib_database_url  # noqa: E402  (membaca .env)

FEED_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
ROOT = Path(__file__).resolve().parent.parent
DIR_MENTAH = ROOT / "data" / "mentah"
DIR_LOG = ROOT / "logs"

log = logging.getLogger("kolektor")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def siapkan_log(nama: str) -> Path:
    DIR_LOG.mkdir(parents=True, exist_ok=True)
    path = DIR_LOG / f"{nama}_{utcnow():%Y%m%dT%H%M%SZ}.log"
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%dT%H:%M:%S%z")
    log.setLevel(logging.INFO)
    for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(path, encoding="utf-8")):
        h.setFormatter(fmt)
        log.addHandler(h)
    return path


# ----------------------------------------------------------------------------
# Akses basis data
# ----------------------------------------------------------------------------
class Penyimpan:
    def __init__(self, dsn: str):
        self.conn = psycopg.connect(dsn, autocommit=True)

    def mulai_sesi(self, mode: str, url: str, interval: int, catatan: str | None) -> int:
        row = self.conn.execute(
            "INSERT INTO sesi_pengambilan (mode, sumber_url, interval_detik, catatan) "
            "VALUES (%s, %s, %s, %s) RETURNING sesi_id",
            (mode, url, interval, catatan),
        ).fetchone()
        return int(row[0])

    def selesai_sesi(self, sesi_id: int) -> None:
        self.conn.execute("UPDATE sesi_pengambilan SET selesai = now() WHERE sesi_id = %s", (sesi_id,))

    def catat_gagal(self, sesi_id: int, requested_at: datetime, http_status: int | None, pesan: str) -> int:
        row = self.conn.execute(
            "INSERT INTO polling (sesi_id, requested_at, http_status, status, pesan_galat) "
            "VALUES (%s, %s, %s, 'gagal', %s) RETURNING poll_id",
            (sesi_id, requested_at, http_status, pesan[:500]),
        ).fetchone()
        return int(row[0])

    def proses_respons(self, sesi_id: int, requested_at: datetime, received_at: datetime,
                       http_status: int | None, body: str, berkas: str | None) -> dict:
        """Validasi tingkat feed, lalu simpan setiap fitur lewat fungsi ingest_fitur()."""
        hasil = {"status": "ok", "fitur": 0, "baru": 0, "duplikat": 0, "ditolak": 0, "pesan": None}
        try:
            data = json.loads(body)
            if not isinstance(data, dict) or data.get("type") != "FeatureCollection" \
                    or not isinstance(data.get("features"), list):
                raise ValueError("bukan GeoJSON FeatureCollection")
        except (json.JSONDecodeError, ValueError) as e:
            hasil.update(status="tidak_valid", pesan=f"payload tidak valid: {e}")
            with self.conn.transaction():
                poll_id = self.conn.execute(
                    "INSERT INTO polling (sesi_id, requested_at, received_at, http_status, status, "
                    "pesan_galat, berkas_mentah) VALUES (%s,%s,%s,%s,'tidak_valid',%s,%s) RETURNING poll_id",
                    (sesi_id, requested_at, received_at, http_status, hasil["pesan"][:500], berkas),
                ).fetchone()[0]
                self.conn.execute(
                    "INSERT INTO payload_ditolak (poll_id, alasan, payload) VALUES (%s, %s, %s::jsonb)",
                    (poll_id, hasil["pesan"][:500], json.dumps({"cuplikan_respons": body[:500]})),
                )
            hasil["poll_id"] = poll_id
            return hasil

        generated = (data.get("metadata") or {}).get("generated")
        feed_generated = (datetime.fromtimestamp(generated / 1000, tz=timezone.utc)
                          if isinstance(generated, (int, float)) else None)
        fitur = data["features"]
        hasil["fitur"] = len(fitur)

        # Satu transaksi per polling: data polling + seluruh versinya tersimpan bersama
        with self.conn.transaction():
            poll_id = self.conn.execute(
                "INSERT INTO polling (sesi_id, requested_at, received_at, http_status, feed_generated, "
                "jumlah_fitur, status, berkas_mentah) VALUES (%s,%s,%s,%s,%s,%s,'ok',%s) RETURNING poll_id",
                (sesi_id, requested_at, received_at, http_status, feed_generated, len(fitur), berkas),
            ).fetchone()[0]
            for f in fitur:
                r = self.conn.execute("SELECT ingest_fitur(%s, %s::jsonb)",
                                      (poll_id, json.dumps(f))).fetchone()[0]
                hasil[r] += 1
            self.conn.execute(
                "UPDATE polling SET jumlah_baru=%s, jumlah_duplikat=%s, jumlah_ditolak=%s WHERE poll_id=%s",
                (hasil["baru"], hasil["duplikat"], hasil["ditolak"], poll_id),
            )
        hasil["poll_id"] = poll_id
        return hasil


def ringkas(h: dict) -> str:
    return (f"poll#{h.get('poll_id')} status={h['status']} fitur={h['fitur']} baru={h['baru']} "
            f"duplikat={h['duplikat']} ditolak={h['ditolak']}" + (f" | {h['pesan']}" if h["pesan"] else ""))


# ----------------------------------------------------------------------------
# Mode LIVE
# ----------------------------------------------------------------------------
def jalankan_live(args) -> None:
    path_log = siapkan_log("live")
    db = Penyimpan(wajib_database_url())
    sesi_id = db.mulai_sesi("live", args.url, args.interval, args.catatan)
    log.info("SESI %s dimulai | mode=LIVE | url=%s | interval=%ss | durasi=%s menit | log=%s",
             sesi_id, args.url, args.interval, args.durasi, path_log.name)
    if args.simpan_mentah:
        DIR_MENTAH.mkdir(parents=True, exist_ok=True)

    http = requests.Session()
    http.headers["User-Agent"] = "tugas-besar-pemrosesan-data-real-time/1.0 (UAJY)"
    batas = time.monotonic() + args.durasi * 60 if args.durasi else None
    gagal_beruntun, gagal_sejak = 0, None

    try:
        while batas is None or time.monotonic() < batas:
            t0 = time.monotonic()
            requested_at = utcnow()
            try:
                r = http.get(args.url, timeout=args.timeout)
                received_at = utcnow()
                if r.status_code != 200:
                    raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
                berkas = None
                if args.simpan_mentah:
                    berkas = f"{received_at:%Y%m%dT%H%M%SZ}.geojson"
                    (DIR_MENTAH / berkas).write_text(r.text, encoding="utf-8")
                h = db.proses_respons(sesi_id, requested_at, received_at, r.status_code, r.text, berkas)
                log.info(ringkas(h) + " | latensi_http=%.2fs", (received_at - requested_at).total_seconds())
                if gagal_beruntun:
                    log.warning("PULIH: koneksi kembali normal setelah %d polling gagal, jeda %.0f detik",
                                gagal_beruntun, (received_at - gagal_sejak).total_seconds())
                gagal_beruntun, gagal_sejak = 0, None
            except requests.RequestException as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                poll_id = db.catat_gagal(sesi_id, requested_at, status, f"{type(e).__name__}: {e}")
                gagal_beruntun += 1
                gagal_sejak = gagal_sejak or requested_at
                log.error("poll#%s GAGAL (%d beruntun): %s: %s", poll_id, gagal_beruntun, type(e).__name__, e)

            # Polling berikutnya: interval normal; bila gagal, coba lagi lebih cepat (maks 15 detik)
            tunggu = (min(15, args.interval) if gagal_beruntun else args.interval) - (time.monotonic() - t0)
            if batas is not None:
                tunggu = min(tunggu, batas - time.monotonic())
            if tunggu > 0:
                time.sleep(tunggu)
    except KeyboardInterrupt:
        log.info("Dihentikan pengguna (Ctrl+C)")
    finally:
        db.selesai_sesi(sesi_id)
        log.info("SESI %s selesai. Lihat: SELECT * FROM ringkasan_sesi(%s);", sesi_id, sesi_id)


# ----------------------------------------------------------------------------
# Mode REPLAY / UJI
# ----------------------------------------------------------------------------
def jalankan_replay(args, mode: str) -> None:
    path_log = siapkan_log(mode)
    berkas: list[str] = []
    for pola in args.berkas:
        p = Path(pola)
        if p.is_dir():
            berkas += sorted(str(x) for x in p.glob("*.geojson"))
        else:
            berkas += sorted(glob.glob(pola))
    if not berkas:
        sys.exit("Tidak ada berkas yang cocok.")

    db = Penyimpan(wajib_database_url())
    label = "DATA UJI BERLABEL" if mode == "uji" else "REPLAY rekaman"
    sesi_id = db.mulai_sesi(mode, "file://" + ", ".join(Path(b).name for b in berkas)[:900],
                            max(1, int(args.jeda) or 1), (args.catatan or label))
    log.info("SESI %s dimulai | mode=%s (%s) | %d berkas x %d ulangan | log=%s",
             sesi_id, mode.upper(), label, len(berkas), args.ulang, path_log.name)
    try:
        for ulangan in range(1, args.ulang + 1):
            for b in berkas:
                requested_at = utcnow()
                body = Path(b).read_text(encoding="utf-8", errors="replace")
                h = db.proses_respons(sesi_id, requested_at, utcnow(), None, body, Path(b).name)
                log.info("[%s ulangan %d] %s | %s", mode.upper(), ulangan, Path(b).name, ringkas(h))
                time.sleep(args.jeda)
    finally:
        db.selesai_sesi(sesi_id)
        log.info("SESI %s selesai. Lihat: SELECT * FROM ringkasan_sesi(%s);", sesi_id, sesi_id)


def main() -> None:
    ap = argparse.ArgumentParser(description="Kolektor gempa USGS → PostgreSQL")
    sub = ap.add_subparsers(dest="mode", required=True)

    a = sub.add_parser("live", help="polling feed USGS secara langsung")
    a.add_argument("--url", default=FEED_URL)
    a.add_argument("--interval", type=int, default=60, help="detik antar polling (default 60)")
    a.add_argument("--durasi", type=float, default=0, help="menit; 0 = sampai Ctrl+C")
    a.add_argument("--timeout", type=float, default=20)
    a.add_argument("--simpan-mentah", action="store_true", help="simpan setiap respons ke data/mentah/")
    a.add_argument("--catatan")

    for m in ("replay", "uji"):
        b = sub.add_parser(m, help=f"mode {m}: putar berkas GeoJSON tersimpan")
        b.add_argument("berkas", nargs="+", help="berkas/glob/direktori .geojson")
        b.add_argument("--ulang", type=int, default=1, help="putar ulang seluruh berkas N kali")
        b.add_argument("--jeda", type=float, default=1.0, help="detik antar berkas")
        b.add_argument("--catatan")

    args = ap.parse_args()
    if args.mode == "live":
        jalankan_live(args)
    else:
        jalankan_replay(args, args.mode)


if __name__ == "__main__":
    main()
