"""組資料：逐日族群彙總 (RAW) ＋技術面，給儀表板使用。"""
import json
from pathlib import Path

from . import pipeline, store
from .aggregate import is_stock
from .chips import compute as chips_compute
from .margin import compute as margin_compute
from .fetch import IND_NAMES
from .tech import compute as tech_compute

WEB = Path(__file__).resolve().parent / "web"


def clean(o):
    """把 NaN、無限大換成 None，讓輸出是合法 JSON（瀏覽器的 JSON.parse 不接受 NaN）。"""
    if isinstance(o, float):
        return o if o == o and o not in (float("inf"), float("-inf")) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def build_raw(max_days=45):
    theme_map, theme_meta, themes_codes = pipeline.themes()
    dates = store.agg_dates()[-max_days:]
    if not dates:
        return None
    aggs = [store.load_agg(d) for d in dates]
    keys = sorted({k for a in aggs for k in a["g"]} | {"T:" + n for n in theme_meta})
    ki = {k: i for i, k in enumerate(keys)}
    g = []
    for a in aggs:
        row = [0] * len(keys)
        for k, v in a["g"].items():
            row[ki[k]] = v
        g.append(row)

    def tx(a):
        t = a.get("taiex") or {}
        return [t.get("close"), t.get("pct")] if t else None

    meta = {name: {"group": grp, "codes": themes_codes.get(name, [])} for name, grp in theme_meta.items()}
    last = aggs[-1]
    return {
        "dates": dates, "keys": keys, "g": g, "meta": meta,
        "taiex": [tx(a) for a in aggs],
        "mk": [[a["mk"]["v"], a["mk"]["n"], a["mk"]["up"], a["mk"]["dn"], a["mk"]["f"], a["mk"]["t"], a["mk"]["d"]] for a in aggs],
        "etf": [[a["etf"]["v"], a["etf"]["f"], a["etf"]["t"], a["etf"]["d"]] for a in aggs],
        "top": [r[:9] for r in last.get("top", [])],
        "inst_ok": last.get("inst_ok", True),
        "iok": [bool(a.get("inst_ok", True)) for a in aggs],
    }


def _groups_fn():
    theme_map, _, _ = pipeline.themes()
    industry = json.loads(pipeline.IND_CACHE.read_text(encoding="utf-8")) if pipeline.IND_CACHE.exists() else {}
    return lambda c: ["T:" + t for t in theme_map.get(c, [])] + ["I:" + IND_NAMES.get(industry.get(c, ""), "其他")]


def load_rows(days=65):
    """讀最近 days 天的個股資料，回傳 (日期清單, {日期: rows})。"""
    dates = store.agg_dates()[-days:]
    rows = {}
    for d in dates:
        r = store.load_raw(d)
        if r:
            rows[d] = r
    return [d for d in dates if d in rows], rows


def build_tech(keys, tech_days=65, loaded=None):
    """回傳完整技術面（含所有個股）。資料不足 21 天回傳 None。"""
    dates, rows = loaded or load_rows(tech_days)
    closes = {d: {r["code"]: r["close"] for r in rows[d] if r["close"] == r["close"]} for d in dates}
    if len(dates) < 21:
        return None
    return tech_compute(dates, closes, _groups_fn(), keys)


def build_chips(keys, loaded=None, days=25):
    """個股籌碼與族群貢獻股。"""
    dates, rows = loaded or load_rows(days)
    dates = list(dates)
    # 最新幾天的法人資料若還沒公布，籌碼以最後一個有法人資料的交易日為準
    while len(dates) > 1:
        try:
            ok = store.load_agg(dates[-1]).get("inst_ok", True)
        except Exception:
            ok = True
        if ok:
            break
        dates.pop()
    dates = dates[-days:]
    return chips_compute(dates, rows, _groups_fn(), keys, is_stock)


def dashboard_data():
    raw = build_raw()
    if raw is None:
        return None, None
    loaded = load_rows(65)
    tech = build_tech(raw["keys"], loaded=loaded)
    if tech:
        want = {r[0] for r in raw["top"]}
        raw["tech"] = dict(tech, stock={c: v for c, v in tech["stock"].items() if c in want})
    try:
        raw["chips"] = build_chips(raw["keys"], loaded=loaded)
    except Exception as e:  # 籌碼計算失敗不影響主畫面
        raw["chips"] = None
        print(f"籌碼計算失敗：{e}", flush=True)
    try:
        raw["margin"] = margin_compute(loaded[0], loaded[1], _groups_fn(), raw["keys"], is_stock)
    except Exception as e:  # 融資融券計算失敗不影響主畫面
        raw["margin"] = None
        print(f"融資融券計算失敗：{e}", flush=True)
    return raw, tech


def render(raw=None, pre=None, out=None, app=False, site=None):
    """site：雲端版（GitHub Pages）設定，例如 {"built": "2026-12-15T16:05"}；個股圖改讀 data/stock/代號.json。"""
    tpl = (WEB / "template.html").read_text(encoding="utf-8")
    derive = (WEB / "derive.js").read_text(encoding="utf-8")
    dump = lambda o: json.dumps(clean(o), ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    extra = "\nwindow.APP = true;" if app else ("\nwindow.SITE = " + dump(site) + ";" if site is not None else "")
    html = (tpl.replace("/*__DERIVE__*/", derive + extra)
               .replace("/*__RAW__*/null", dump(raw) if raw is not None else "null")
               .replace("/*__PRE__*/null", dump(pre) if pre is not None else "null"))
    if out is None:
        return html
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def build_report():
    raw, _ = dashboard_data()
    if raw is None:
        raise SystemExit("data/agg 沒有任何資料，請先抓資料")
    out = render(raw=raw, out=store.ROOT / "output" / "dashboard.html")
    hist = store.ROOT / "output" / "history" / f"dashboard_{raw['dates'][-1]}.html"
    hist.parent.mkdir(parents=True, exist_ok=True)
    hist.write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
    return out
