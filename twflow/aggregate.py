"""把個股資料彙總成「族群 × 日」的資金流向數據。所有欄位都可相加，方便合併上市與上櫃。"""
import json
import re
from pathlib import Path

from .fetch import IND_NAMES

E = 1e8  # 金額單位：億元


def is_stock(code):
    return re.fullmatch(r"[1-9]\d{3}", code) is not None


def is_etf(code):
    return code.startswith("00")


def load_themes(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    themes = data["themes"]
    cmap = {}
    for name, v in themes.items():
        for c in v["codes"]:
            cmap.setdefault(c, []).append(name)
    meta = {name: v.get("group", "") for name, v in themes.items()}
    return cmap, meta


def aggregate(rows, industry, theme_map, top_n=150):
    """rows: 個股 dict 清單。回傳 {g, mk, etf, top}。
    g[族群] = [成交值, 有效檔數, 漲跌幅加總, 上漲家數, 下跌家數, 外資淨額, 投信淨額, 自營淨額]（金額單位億）"""
    g, mk, etf = {}, {"v": 0.0, "n": 0, "up": 0, "dn": 0, "f": 0.0, "t": 0.0, "d": 0.0}, {"v": 0.0, "f": 0.0, "t": 0.0, "d": 0.0}

    def add(key, r):
        a = g.setdefault(key, [0.0, 0, 0.0, 0, 0, 0.0, 0.0, 0.0])
        a[0] += r["value"]
        if r["pct"] == r["pct"]:
            a[1] += 1
            a[2] += r["pct"]
        a[3] += r["pct"] > 0
        a[4] += r["pct"] < 0
        a[5] += r["f"]; a[6] += r["t"]; a[7] += r["d"]

    for r in rows:
        c = r["code"]
        if is_etf(c):
            for k, src in (("v", "value"), ("f", "f"), ("t", "t"), ("d", "d")):
                etf[k] += r[src]
            continue
        if not is_stock(c):
            continue
        mk["v"] += r["value"]; mk["n"] += 1
        mk["up"] += r["pct"] > 0; mk["dn"] += r["pct"] < 0
        mk["f"] += r["f"]; mk["t"] += r["t"]; mk["d"] += r["d"]
        for t in theme_map.get(c, []):
            add("T:" + t, r)
        add("I:" + IND_NAMES.get(industry.get(c, ""), "其他"), r)

    for k, a in g.items():
        g[k] = [round(a[0] / E, 3), a[1], round(a[2], 2), a[3], a[4], round(a[5] / E, 3), round(a[6] / E, 3), round(a[7] / E, 3)]
    for d in (mk, etf):
        for k in ("v", "f", "t", "d"):
            d[k] = round(d[k] / E, 3)

    stocks = sorted((r for r in rows if is_stock(r["code"]) and r["value"] > 0), key=lambda r: -r["value"])
    top = [[r["code"], r["name"], r["close"], round(r["pct"], 2) if r["pct"] == r["pct"] else None,
            round(r["value"] / E, 3), round(r["f"] / E, 3), round(r["t"] / E, 3), round(r["d"] / E, 3),
            IND_NAMES.get(industry.get(r["code"], ""), "其他"), r["market"]]
           for i, r in enumerate(stocks) if i < top_n or r["code"] in theme_map]
    return {"g": g, "mk": mk, "etf": etf, "top": top}


def merge(parts):
    """合併多個市場的彙總結果（數值相加）。"""
    out = {"g": {}, "mk": {}, "etf": {}, "top": []}
    for p in parts:
        for k, a in p["g"].items():
            b = out["g"].setdefault(k, [0] * len(a))
            out["g"][k] = [round(x + y, 3) for x, y in zip(b, a)]
        for sec in ("mk", "etf"):
            for k, v in p[sec].items():
                out[sec][k] = round(out[sec].get(k, 0) + v, 3)
        out["top"].extend(p.get("top", []))
    out["top"].sort(key=lambda r: -r[4])
    return out
