# Pemantauan Gempa Bumi Real Time — USGS GeoJSON → PostgreSQL

Tugas Besar **Perancangan Basis Data untuk Pemrosesan Data Real Time** (IF2546603, S1 Informatika UAJY)
Studi kasus **4.1 Pemantauan Gempa Bumi**.

**Kelompok:**
* Irene Calula Tiara Palobo (240713033)
* Katharina Rosa Lirung (240712808)
* Atanasius Dewa Fajar Adeputra (240712837)

**Tautan:**
* Repositori: <https://github.com/Katharina006/Gempa-Bumi>
* Dashboard daring (snapshot statis): <https://katharina006.github.io/gempa-dashboard/>

Sumber data: [USGS Earthquake Hazards Program — feed GeoJSON `all_day`](https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson)
(dokumentasi format: <https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php>).

```
USGS all_day.geojson ──(HTTPS GET tiap 60 dtk)──► kolektor.py ──► PostgreSQL ──► dashboard Flask
                                                   │  ▲                (ingest_fitur, q1–q3)
                                  data/mentah/ ◄───┘  └── data/uji/ (DATA UJI BERLABEL)
```

Diagram lengkap: `docs/alur.png` (alur sistem) dan `docs/erd.png` (ERD / skema fisik).

## Ringkasan hasil observasi

| Ukuran | Hasil |
|---|---|
| Sesi live utama | Sesi 12, 2 Desember 2026, 16:16:25–16:51:25 WIB (35,0 menit) |
| Polling sukses / total | 33 / 42 (9 gagal saat uji gangguan koneksi) |
| Event diterima → versi unik | 7.792 → 29 (7.763 duplikat diabaikan, 0 ditolak) |
| Latensi revisi dipublikasi → diterima | n = 7, median 62,7 s, P95 135,5 s |
| Uji duplikasi respons USGS asli | jumlah versi 266 → 266 (LULUS) |
| Uji gangguan koneksi | polling #30–#38 gagal, PULIH pada polling #39 |
| Revisi magnitudo aktual yang tertangkap | `uu80166951` (Little America, Wyoming) M 3,19 → 3,29 |

Bukti lengkap ada di `logs/` (`hasil_query_sesi_12.txt`, `hasil_uji_*.txt`, log kolektor).

## Cara cepat (Windows): double-click berurutan

Prasyarat: Python 3.10+ (centang *Add Python to PATH*) dan PostgreSQL sudah terinstal dan berjalan.
Semua file `.bat` dijalankan dari dalam folder `gempa-realtime`.

| File | Kapan | Yang terjadi |
|---|---|---|
| `1_SETUP.bat` | Sekali di awal | Membuat `.venv`, menginstal pustaka, menanyakan password PostgreSQL, membuat database `gempa` + tabel, menyimpan koneksi di `.env` |
| `2_UJI_SUMBER_3_MENIT.bat` | Uji sumber | Polling USGS 3 menit, menyimpan sampel asli di `data/mentah/` |
| `3_DASHBOARD.bat` | Kapan saja (biarkan terbuka) | Menjalankan dashboard dan membuka browser ke http://127.0.0.1:5000 |
| `4_UJI_INTEGRITAS.bat` | Sebelum sesi live | Uji revisi, duplikasi (data uji + respons asli), payload tidak valid → `logs/hasil_uji_*.txt` |
| `5_HAPUS_DATA_UJI.bat` | Setelah screenshot uji | Menghapus data uji berlabel dari basis data |
| `6_SESI_LIVE_35_MENIT.bat` | Sesi observasi utama | Polling 35 menit, lalu otomatis mengekspor hasil query ke `logs/` |
| `7_EKSPOR_HASIL.bat` | Bila perlu ekspor ulang | Hasil Q1–Q3, latensi, gangguan → `logs/hasil_query_sesi_N.txt` |
| `8_EKSPOR_DASHBOARD_WEB.bat` | Setelah sesi live | Mengekspor snapshot dashboard ke `web/index.html` untuk GitHub Pages |
| `CADANGAN_REPLAY.bat` | Demo tanpa internet | Memutar rekaman `data/mentah/` dengan label REPLAY |

macOS/Linux: jalankan perintah Python yang sama seperti di dalam file `.bat`
(mis. `python scripts/setup_env.py`, `python collector/kolektor.py live --durasi 35 --simpan-mentah`).

## Struktur repositori

Kode berada di folder `Gempa Bumi/gempa-realtime/` pada repositori ini.

| Path | Isi |
|---|---|
| `sql/01_schema.sql` | Skema fisik: 5 tabel, kunci, CHECK, indeks |
| `sql/02_ingest.sql` | Fungsi `ingest_fitur()` — validasi + simpan versi secara idempoten |
| `sql/03_views_queries.sql` | View `v_versi_terbaru`, query wajib `q1`–`q3`, `statistik_latensi`, `ringkasan_sesi`, `daftar_gangguan` |
| `sql/hapus_data_uji.sql` | Menghapus data uji berlabel tanpa menyentuh data live |
| `collector/kolektor.py` | Kolektor (mode `live`, `replay`, `uji`) |
| `dashboard/app.py` + `templates/` | Dashboard yang membaca langsung dari basis data |
| `gempa_config.py` | Membaca koneksi dari `.env` (dibuat `1_SETUP.bat`) |
| `scripts/setup_env.py` | Setup koneksi + database + skema |
| `scripts/init_db.py` | Inisialisasi ulang skema (meminta konfirmasi bila sudah ada data) |
| `scripts/ekspor_hasil.py` | Ekspor hasil query sesi ke `logs/` |
| `scripts/ekspor_web.py` | Ekspor snapshot statis dashboard ke `web/` |
| `scripts/hapus_data_uji.py` | Hapus data uji berlabel |
| `tests/buat_data_uji.py` | Membuat data uji berlabel (revisi, payload tidak valid) |
| `tests/jalankan_uji.py` | Menjalankan uji integritas → `logs/hasil_uji_*.txt` |
| `data/mentah/` | Rekaman respons USGS asli (sampel aktual & demo cadangan) |
| `logs/` | Log kolektor dan bukti uji |

## 1. Prasyarat

* Python 3.10+ (diuji dengan Python 3.12)
* PostgreSQL 14+ (diuji dengan PostgreSQL 18; Windows: installer dari postgresql.org, centang *Command Line Tools*)
* Koneksi internet (untuk mode live)

## 2. Instalasi

```bash
git clone https://github.com/Katharina006/Gempa-Bumi.git
cd "Gempa-Bumi/Gempa Bumi/gempa-realtime"
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

Di Windows, langkah instalasi di bawah ini cukup diganti dengan double-click `1_SETUP.bat`.

Buat basis data kosong (sekali saja):

```bash
psql -U postgres -c "CREATE DATABASE gempa;"
```

Atur alamat basis data (ganti `PASSWORD` dengan kata sandi PostgreSQL Anda — **jangan di-commit**):

```bash
# macOS/Linux
export DATABASE_URL="postgresql://postgres:PASSWORD@localhost:5432/gempa"
# Windows PowerShell
$env:DATABASE_URL = "postgresql://postgres:PASSWORD@localhost:5432/gempa"
```

Inisialisasi skema (menghapus tabel lama bila ada):

```bash
python scripts/init_db.py
```

## 3. Menjalankan sistem

Terminal 1 — kolektor live (sesi minimal 30 menit, rekam respons untuk replay):

```bash
python collector/kolektor.py live --durasi 35 --simpan-mentah --catatan "Sesi observasi utama"
```

Terminal 2 — dashboard:

```bash
python dashboard/app.py
# buka http://127.0.0.1:5000   (opsi: ?min_mag=4.5&jam=24&event=<event_id>)
```

Mode cadangan bila internet bermasalah saat demo (**berlabel REPLAY di dashboard**):

```bash
python collector/kolektor.py replay data/mentah/ --jeda 2
```

## 4. Query wajib (bisa dijalankan langsung di psql / pgAdmin)

Ganti `N` dengan nomor sesi. Daftar sesi: `SELECT sesi_id, mode, mulai, catatan FROM sesi_pengambilan ORDER BY sesi_id;`
(pada pengamatan kelompok: sesi 1 = uji sumber, sesi 12 = sesi live utama).

```sql
-- Q1: gempa terbaru dengan M ≥ ambang (versi terbaru tiap kejadian)
SELECT * FROM q1_gempa_terbaru(4.5, 20);
-- Q2: rekap per jam (UTC) dan kelas kedalaman, versi terbaru tiap kejadian
SELECT * FROM q2_rekap_per_jam(24);
-- Q3: riwayat revisi magnitudo
SELECT * FROM q3_riwayat_magnitudo(NULL);           -- semua kejadian dengan ≥ 2 versi
SELECT * FROM q3_riwayat_magnitudo('uu80166951');   -- satu kejadian
-- Pengujian
SELECT * FROM ringkasan_sesi(N);       -- diterima vs unik, duplikat, ditolak, jeda maks
SELECT * FROM statistik_latensi(N);    -- median, P95, n
SELECT * FROM daftar_gangguan(N);      -- polling gagal & celah > 1,5 × interval
```

Kelas kedalaman: **dangkal** < 70 km, **menengah** 70–300 km, **dalam** > 300 km.
Q1 dan Q2 hanya menghitung `event_type = 'earthquake'` dan `status <> 'deleted'`.

## 5. Pengujian integritas

```bash
python tests/jalankan_uji.py
# + uji duplikasi dengan respons USGS asli yang sama:
python tests/jalankan_uji.py --duplikasi-mentah data/mentah/<nama-berkas>.geojson
```

| Uji | Cara | Bukti |
|---|---|---|
| Revisi (data uji berlabel) | 3 respons buatan: `uji0001` 4.2 → 4.6 → 4.5 (reviewed) | `q3_riwayat_magnitudo` |
| Duplikasi | respons yang sama dikirim 2× | jumlah versi tidak bertambah, kolom `duplikat` |
| Payload tidak valid | id kosong, lat 999, mag teks, koordinat kurang, status asing, konflik, respons HTML | tabel `payload_ditolak` + alasan |
| Gangguan koneksi | saat sesi live, **matikan Wi-Fi 2–3 menit** lalu nyalakan lagi | log `GAGAL` → `PULIH`, `daftar_gangguan(sesi)` |

Setelah uji, bersihkan data uji agar tidak tercampur dengan data live:

```bash
python scripts/hapus_data_uji.py      # atau double-click 5_HAPUS_DATA_UJI.bat
```

## 6. Catatan waktu dan latensi

* `requested_at`/`received_at` memakai jam komputer kolektor (UTC). Pastikan sinkron NTP
  (Windows: *Settings → Time → Sync now*; Linux: `timedatectl status`).
* `statistik_latensi()` hanya menghitung revisi yang **terbit selama sesi** (`updated_at ≥ mulai sesi`);
  data lama yang ikut terambil pada polling pertama dikecualikan.
* Latensi = jeda publikasi USGS (feed dibuat ulang ±1 menit) + jeda polling (0–60 dtk) + waktu jaringan.

## 7. Keamanan

Kata sandi hanya disimpan di file `.env` lokal (dibuat `1_SETUP.bat`) atau variabel lingkungan `DATABASE_URL`.
File `.env` diabaikan oleh `.gitignore`, jadi tidak ikut ter-push ke GitHub; yang diunggah hanya `.env.example`.
Data USGS bersifat publik dan tidak memuat identitas pribadi.

## Atribusi

* Data: U.S. Geological Survey, Earthquake Hazards Program (domain publik).
* Pustaka: [psycopg 3](https://www.psycopg.org/psycopg3/), [Flask](https://flask.palletsprojects.com/),
  [Requests](https://requests.readthedocs.io/).
* Peta: [Leaflet](https://leafletjs.com/) dan data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
