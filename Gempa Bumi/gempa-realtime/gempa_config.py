"""
Konfigurasi bersama: membaca DATABASE_URL dari variabel lingkungan atau file .env
di folder proyek (dibuat otomatis oleh 1_SETUP.bat), dan memaksa output UTF-8
agar tidak error di terminal Windows.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _baca_env() -> None:
    if not ENV_FILE.exists():
        return
    for baris in ENV_FILE.read_text(encoding="utf-8").splitlines():
        baris = baris.strip()
        if not baris or baris.startswith("#") or "=" not in baris:
            continue
        k, v = baris.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_baca_env()
DATABASE_URL = os.environ.get("DATABASE_URL", "")


def tabel_teks(conn, sql: str, params=None) -> list[str]:
    """Jalankan query dan kembalikan hasilnya sebagai baris-baris tabel teks."""
    cur = conn.execute(sql, params) if params else conn.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = [["" if v is None else str(v) for v in r] for r in cur.fetchall()]
    w = [max([len(c)] + [len(r[i]) for r in rows]) for i, c in enumerate(cols)]
    out = [" | ".join(c.ljust(w[i]) for i, c in enumerate(cols)),
           "-+-".join("-" * x for x in w)]
    out += [" | ".join(v.ljust(w[i]) for i, v in enumerate(r)) for r in rows]
    out.append(f"({len(rows)} baris)")
    return out


def wajib_database_url() -> str:
    if not DATABASE_URL:
        sys.exit("DATABASE_URL belum diatur. Jalankan 1_SETUP.bat terlebih dahulu.")
    return DATABASE_URL
