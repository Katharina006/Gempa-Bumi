#!/usr/bin/env python3
"""
Dashboard Pemantauan Gempa — membaca LANGSUNG dari PostgreSQL (tanpa cache).
Jalankan:  python dashboard/app.py   lalu buka http://127.0.0.1:5000
Parameter URL: ?min_mag=4.5&event=us7000abcd&jam=24
Semua waktu ditampilkan dalam WIB (Asia/Jakarta); rekap per jam memakai UTC (sesuai USGS).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from flask import Flask, render_template, request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gempa_config import wajib_database_url  # noqa: E402  (membaca .env)

DATABASE_URL = wajib_database_url()
TZ = "Asia/Jakarta"
FMT = "YYYY-MM-DD HH24:MI:SS"

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True  # perubahan index.html langsung terlihat tanpa restart
app.jinja_env.auto_reload = True


@app.errorhandler(Exception)
def tampilkan_galat(e):
    """Tampilkan detail galat di browser agar mudah dilaporkan (hanya untuk pemakaian lokal)."""
    import traceback
    from markupsafe import escape
    return (f"<h2>Dashboard galat</h2><p>Screenshot halaman ini untuk diperiksa.</p>"
            f"<pre style='white-space:pre-wrap'>{escape(traceback.format_exc())}</pre>"), 500


def q(sql: str, params: tuple = ()) -> list[dict]:
    with psycopg.connect(DATABASE_URL) as conn:
        cur = conn.execute(sql, params)
        if cur.description is None:
            return []
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def ts(col: str, alias: str | None = None) -> str:
    """Format timestamptz ke teks WIB di sisi SQL (driver-agnostik)."""
    return f"to_char({col} AT TIME ZONE '{TZ}', '{FMT}') AS {alias or col}"


@app.route("/")
def index():
    min_mag = request.args.get("min_mag", "4.5")
    jam = request.args.get("jam", "24")
    event = request.args.get("event") or None
    try:
        min_mag_f, jam_i = float(min_mag), max(1, min(int(jam), 168))
    except ValueError:
        min_mag_f, jam_i = 4.5, 24

    # ---------- Status sumber & polling terakhir ----------
    status = q(f"""
        SELECT s.sesi_id, s.mode, s.interval_detik, s.catatan,
               {ts('s.mulai', 'sesi_mulai')}, {ts('s.selesai', 'sesi_selesai')},
               (s.selesai IS NOT NULL) AS sesi_selesai_flag,
               p.poll_id, p.status AS status_poll, p.pesan_galat,
               {ts('p.requested_at', 'poll_terakhir')},
               round(extract(epoch FROM now() - p.requested_at)::numeric) AS umur_poll_detik,
               (SELECT {ts('max(received_at)', 'sukses_terakhir')} FROM polling
                 WHERE sesi_id = s.sesi_id AND status = 'ok'),
               (SELECT round(extract(epoch FROM now() - max(received_at))::numeric) FROM polling
                 WHERE sesi_id = s.sesi_id AND status = 'ok') AS umur_sukses_detik,
               {ts('p.feed_generated', 'feed_dibuat')}
        FROM sesi_pengambilan s
        LEFT JOIN LATERAL (SELECT * FROM polling WHERE sesi_id = s.sesi_id
                           ORDER BY requested_at DESC LIMIT 1) p ON TRUE
        ORDER BY s.mulai DESC LIMIT 1""")
    st = status[0] if status else None
    if st is None:
        sumber = ("BELUM ADA SESI", "abu")
    else:
        interval = float(st["interval_detik"])
        umur_sukses = float(st["umur_sukses_detik"]) if st["umur_sukses_detik"] is not None else None
        if str(st["sesi_selesai_flag"]).lower() in ("true", "t"):
            sumber = ("SESI SELESAI", "abu")
        elif st["status_poll"] != "ok":
            sumber = ("GANGGUAN — polling terakhir gagal", "merah")
        elif umur_sukses is None or umur_sukses > 3 * interval:
            sumber = ("TERHENTI — tidak ada data > 3 interval", "merah")
        elif umur_sukses > 1.5 * interval:
            sumber = ("TERLAMBAT", "kuning")
        else:
            sumber = ("AKTIF", "hijau")

    ringkasan = q("SELECT * FROM ringkasan_sesi(%s)", (st["sesi_id"],)) if st else []
    latensi = q("SELECT * FROM statistik_latensi(%s)", (st["sesi_id"],)) if st else []

    # Acuan waktu rekap: sekarang (live) atau waktu feed terakhir (replay/uji)
    acuan = "now()"
    if st and st["mode"] != "live":
        acuan = "coalesce((SELECT max(feed_generated) FROM polling), now())"

    # ---------- Query wajib ----------
    q1 = q(f"""SELECT event_id, {ts('waktu_kejadian')}, lokasi, mag, mag_type,
                      kedalaman_km, kelas_kedalaman, status, jumlah_versi
               FROM q1_gempa_terbaru(%s::numeric, 25)""", (min_mag_f,))

    q2_raw = q(f"""SELECT to_char(jam_utc, 'YYYY-MM-DD HH24:00') AS jam_utc,
                          kelas_kedalaman, jumlah, mag_maks
                   FROM q2_rekap_per_jam(%s::int, {acuan})""", (jam_i,))
    kelas = ["dangkal", "menengah", "dalam"]
    pivot: dict[str, dict] = {}
    for r in q2_raw:
        row = pivot.setdefault(r["jam_utc"], {"jam_utc": r["jam_utc"], "total": 0, "mag_maks": None,
                                              **{k: 0 for k in kelas}})
        row[r["kelas_kedalaman"]] = int(r["jumlah"])
        row["total"] += int(r["jumlah"])
        if r["mag_maks"] is not None:
            m = float(r["mag_maks"])
            row["mag_maks"] = m if row["mag_maks"] is None else max(row["mag_maks"], m)
    q2 = list(pivot.values())
    maks_total = max((r["total"] for r in q2), default=1) or 1

    q3 = q(f"""SELECT event_id, versi_ke, {ts('waktu_revisi')}, mag, mag_sebelumnya, selisih,
                      mag_type, status, {ts('diterima_kolektor')}, lokasi
               FROM q3_riwayat_magnitudo(%s)""", (event,))

    polls = q(f"""SELECT poll_id, {ts('requested_at')}, status, http_status, jumlah_fitur,
                         jumlah_baru, jumlah_duplikat, jumlah_ditolak, left(pesan_galat, 90) AS pesan
                  FROM polling ORDER BY requested_at DESC LIMIT 10""")
    ditolak = q("""SELECT d.poll_id, d.event_id, left(d.alasan, 110) AS alasan
                   FROM payload_ditolak d ORDER BY d.tolak_id DESC LIMIT 8""")
    total = q("""SELECT (SELECT count(*) FROM kejadian) AS kejadian,
                        (SELECT count(*) FROM versi_kejadian) AS versi,
                        (SELECT count(*) FROM polling) AS polling""")[0]

    return render_template("index.html", st=st, sumber=sumber, ringkasan=ringkasan[0] if ringkasan else None,
                           latensi=latensi, q1=q1, q2=q2, kelas=kelas, maks_total=maks_total, q3=q3,
                           polls=polls, ditolak=ditolak, total=total, min_mag=min_mag_f, jam=jam_i,
                           event=event or "")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    if os.environ.get("BUKA_BROWSER") == "1":
        import threading
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False)
