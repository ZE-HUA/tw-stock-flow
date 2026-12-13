import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
AGG = DATA / "agg"
FIELDS = ["market", "code", "name", "close", "pct", "value", "f", "t", "d"]


def ensure_dirs():
    for p in (RAW, AGG, ROOT / "output"):
        p.mkdir(parents=True, exist_ok=True)


def save_raw(ds, rows):
    with open(RAW / f"{ds}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def load_raw(ds):
    p = RAW / f"{ds}.csv"
    if not p.exists():
        return None
    rows = []
    with open(p, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            for k in ("close", "pct", "value", "f", "t", "d"):
                r[k] = float(r[k]) if r[k] not in ("", "nan") else float("nan")
            rows.append(r)
    return rows


def save_agg(ds, obj):
    (AGG / f"{ds}.json").write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def agg_dates():
    return sorted(p.stem for p in AGG.glob("*.json"))


def load_agg(ds):
    return json.loads((AGG / f"{ds}.json").read_text(encoding="utf-8"))
