# Pemantauan Gempa Bumi Real Time

Tugas Besar Perancangan Basis Data untuk Pemrosesan Data Real Time (IF2546603)
Program Studi Informatika, Universitas Atma Jaya Yogyakarta, 2026

**Kelompok:**
- Irene Calula Tiara Palobo (240713033)
- Katharina Rosa Lirung (240712808)
- Atanasius Dewa Fajar Adeputra (240712837)

Sumber data: [USGS GeoJSON all_day](https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson) → kolektor Python (polling 60 detik) → PostgreSQL → dashboard Flask.

## Isi repositori
Seluruh kode ada di folder **[Gempa Bumi/gempa-realtime](Gempa%20Bumi/gempa-realtime)**:

| Folder | Isi |
|---|---|
| `collector/` | Kolektor data USGS (mode live, replay, uji) |
| `dashboard/` | Dashboard Flask yang membaca langsung dari basis data |
| `sql/` | Skema, fungsi penyimpanan idempoten, query Q1–Q3 |
| `scripts/`, `tests/` | Setup basis data, ekspor hasil, uji integritas |
| `data/mentah/` | Sampel respons USGS asli |
| `logs/` | Log sesi dan bukti pengujian |
| `docs/` | Diagram alur dan ERD |

## Cara menjalankan (Windows)
Jalankan berurutan dari folder `gempa-realtime`:
`1_SETUP.bat` → `2_UJI_SUMBER_3_MENIT.bat` → `3_DASHBOARD.bat` → `4_UJI_INTEGRITAS.bat` → `5_HAPUS_DATA_UJI.bat` → `6_SESI_LIVE_35_MENIT.bat`

Panduan lengkap ada di [README di dalam folder proyek](Gempa%20Bumi/gempa-realtime/README.md).
