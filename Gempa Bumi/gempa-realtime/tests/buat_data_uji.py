#!/usr/bin/env python3
"""
Membuat DATA UJI BERLABEL (bukan data USGS) di data/uji/ untuk membuktikan:
  1. logika penyimpanan versi (revisi magnitudo/status) → uji_revisi_1..3.geojson
  2. penolakan payload tidak valid                     → uji_tidak_valid.geojson, uji_bukan_geojson.geojson
Semua event_id diawali 'uji' dan metadata.title berisi label DATA UJI.
Waktu dibuat relatif terhadap saat skrip dijalankan agar masuk jendela 24 jam.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "uji"
NOW = datetime.now(timezone.utc).replace(microsecond=0)


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def fitur(eid, t, upd, mag, lon, lat, depth, status="automatic", place="", tipe="earthquake", mag_type="mb"):
    return {
        "type": "Feature",
        "id": eid,
        "properties": {
            "mag": mag, "place": place, "time": ms(t), "updated": ms(upd),
            "status": status, "net": "uji", "code": eid[3:], "type": tipe,
            "magType": mag_type, "title": f"M {mag} - {place}",
        },
        "geometry": {"type": "Point", "coordinates": [lon, lat, depth]},
    }


def feed(features, generated):
    return {
        "type": "FeatureCollection",
        "metadata": {"generated": ms(generated), "title": "DATA UJI BERLABEL - bukan data USGS",
                     "status": 200, "count": len(features)},
        "features": features,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Kejadian dasar (waktu kejadian tersebar di beberapa jam terakhir)
    E = {
        "uji0001": dict(t=NOW - timedelta(hours=1, minutes=12), lon=110.42, lat=-8.31, depth=35.0,
                        place="Uji: Selatan Yogyakarta"),
        "uji0002": dict(t=NOW - timedelta(hours=2, minutes=40), lon=125.10, lat=1.85, depth=120.5,
                        place="Uji: Laut Maluku"),
        "uji0003": dict(t=NOW - timedelta(hours=3, minutes=5), lon=121.30, lat=-7.10, depth=560.0,
                        place="Uji: Laut Flores (dalam)"),
        "uji0004": dict(t=NOW - timedelta(minutes=25), lon=-155.28, lat=19.40, depth=2.1,
                        place="Uji: Hawaii", mag_type="md"),
        "uji0005": dict(t=NOW - timedelta(hours=5, minutes=50), lon=-117.6, lat=35.7, depth=8.0,
                        place="Uji: California (ledakan tambang)", tipe="quarry blast", mag_type="ml"),
    }

    def f(eid, upd, mag, status="automatic", depth=None):
        e = dict(E[eid])
        e["depth"] = depth if depth is not None else e["depth"]
        return fitur(eid, e["t"], upd, mag, e["lon"], e["lat"], e["depth"], status=status,
                     place=e["place"], tipe=e.get("tipe", "earthquake"), mag_type=e.get("mag_type", "mb"))

    t = lambda e, m: E[e]["t"] + timedelta(minutes=m)   # waktu revisi = waktu kejadian + m menit

    # Respons 1: versi awal semua kejadian
    r1 = [f("uji0001", t("uji0001", 4), 4.2), f("uji0002", t("uji0002", 6), 5.1),
          f("uji0003", t("uji0003", 9), 4.8), f("uji0004", t("uji0004", 2), 2.6),
          f("uji0005", t("uji0005", 3), 1.9)]
    # Respons 2: uji0001 direvisi (4.2→4.6, kedalaman 35→28), uji0004 (2.6→2.9); lainnya sama
    r2 = [f("uji0001", t("uji0001", 20), 4.6, depth=28.0), r1[1], r1[2],
          f("uji0004", t("uji0004", 11), 2.9), r1[4]]
    # Respons 3: uji0001 ditinjau analis (4.6→4.5, reviewed), uji0002 ditinjau (mag tetap)
    r3 = [f("uji0001", t("uji0001", 55), 4.5, status="reviewed", depth=28.0),
          f("uji0002", t("uji0002", 70), 5.1, status="reviewed"), r1[2], r2[3], r1[4]]

    for i, (fs, gen) in enumerate([(r1, NOW - timedelta(minutes=20)),
                                   (r2, NOW - timedelta(minutes=10)),
                                   (r3, NOW)], start=1):
        (OUT / f"uji_revisi_{i}.geojson").write_text(json.dumps(feed(fs, gen), indent=1))

    # Payload dengan fitur tidak valid (1 valid + 6 tidak valid)
    valid = f("uji0001", t("uji0001", 55), 4.5, status="reviewed", depth=28.0)   # = duplikat
    tanpa_id = json.loads(json.dumps(valid)); tanpa_id["id"] = ""
    lat_salah = fitur("uji0901", NOW, NOW, 3.0, 100.0, 999.0, 10.0, place="Uji: lintang mustahil")
    mag_teks = fitur("uji0902", NOW, NOW, "tiga", 100.0, 1.0, 10.0, place="Uji: mag berupa teks")
    koordinat_kurang = fitur("uji0903", NOW, NOW, 3.0, 100.0, 1.0, 10.0, place="Uji: koordinat kurang")
    koordinat_kurang["geometry"]["coordinates"] = [100.0, 1.0]
    status_aneh = fitur("uji0904", NOW, NOW, 3.0, 100.0, 1.0, 10.0, status="draft", place="Uji: status aneh")
    konflik = f("uji0002", t("uji0002", 70), 6.3, status="reviewed")   # kunci sama, isi berbeda
    bad = feed([valid, tanpa_id, lat_salah, mag_teks, koordinat_kurang, status_aneh, konflik], NOW)
    (OUT / "uji_tidak_valid.geojson").write_text(json.dumps(bad, indent=1))

    # Respons yang sama sekali bukan GeoJSON (mis. halaman galat dari proxy)
    (OUT / "uji_bukan_geojson.geojson").write_text(
        "<html><body><h1>503 Service Unavailable</h1></body></html>")
    print(f"Data uji berlabel dibuat di {OUT}")


if __name__ == "__main__":
    main()
