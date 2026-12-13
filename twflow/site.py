"""產生雲端版靜態網站（GitHub Pages 用）：不需要 app.py 的 /api，全部資料預先存成檔案。

輸出結構：
  index.html              主儀表板（族群資料直接嵌在頁面裡）
  data/stock/代號.json     個股近 65 日收盤、法人買賣超、技術面（點個股時才下載）
  data/tech.json          全部個股的技術指標（自選股表格用）
  data/names.json         全部上市櫃代號與名稱（搜尋用，含 ETF）
  history/dashboard_日期.html  每天的儀表板快照（只保留最近 30 天）
"""
import json
import shutil
from datetime import datetime
from pathlib import Path

from . import pipeline, report, store
from .fetch import IND_NAMES


def _r(x, d):
    return None if x != x else round(x, d)


def build_site(out_dir, history_days=30):
    out = Path(out_dir)
    raw, tech = report.dashboard_data()
    if raw is None:
        raise SystemExit("data/agg 沒有任何資料，請先抓資料")
    if out.exists():
        shutil.rmtree(out)
    (out / "data" / "stock").mkdir(parents=True)

    built = datetime.now().isoformat(timespec="minutes")
    html = report.render(raw=raw, site={"built": built, "asof": raw["dates"][-1]})
    (out / "index.html").write_text(html, encoding="utf-8")

    # 個股資料
    dates, rows = report.load_rows(65)
    theme_map, _, _ = pipeline.themes()
    industry = json.loads(pipeline.IND_CACHE.read_text(encoding="utf-8")) if pipeline.IND_CACHE.exists() else {}
    tstock = (tech or {}).get("stock", {})
    series = {}
    for ds in dates:
        for r in rows[ds]:
            c = r["code"]
            s = series.get(c)
            if s is None:
                s = series[c] = {"code": c, "dates": [], "close": [], "pct": [], "value": [], "f": [], "t": [], "d": [], "name": "", "market": ""}
            s["dates"].append(ds); s["close"].append(_r(r["close"], 4)); s["pct"].append(_r(r["pct"], 4))
            s["value"].append(round(r["value"] / 1e8, 3)); s["f"].append(round(r["f"] / 1e8, 3))
            s["t"].append(round(r["t"] / 1e8, 3)); s["d"].append(round(r["d"] / 1e8, 3))
            s["name"], s["market"] = r["name"], r["market"]
    last = {r["code"] for r in rows[dates[-1]]} if dates else set()
    names = []
    for c, s in series.items():
        if c not in last:   # 已下市或停牌太久的不輸出
            continue
        if not c.replace("-", "").isalnum():
            continue
        s["themes"] = theme_map.get(c, [])
        s["industry"] = IND_NAMES.get(industry.get(c, ""), "其他")
        s["tech"] = tstock.get(c)
        (out / "data" / "stock" / f"{c}.json").write_text(
            json.dumps(report.clean(s), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        names.append([c, s["name"], s["market"]])
    names.sort()
    (out / "data" / "names.json").write_text(json.dumps(names, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "data" / "tech.json").write_text(json.dumps(report.clean(tstock), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # 每日快照：沿用 data/site_history，保留最近 history_days 天
    hist_src = store.DATA / "site_history"
    hist_src.mkdir(parents=True, exist_ok=True)
    (hist_src / f"dashboard_{raw['dates'][-1]}.html").write_text(html, encoding="utf-8")
    snaps = sorted(hist_src.glob("dashboard_*.html"))
    for p in snaps[:-history_days]:
        p.unlink()
    (out / "history").mkdir()
    snaps = sorted(hist_src.glob("dashboard_*.html"))
    for p in snaps:
        shutil.copy(p, out / "history" / p.name)
    links = "".join(f'<li><a href="{p.name}">{p.stem[10:14]}/{p.stem[14:16]}/{p.stem[16:18]}</a></li>' for p in reversed(snaps))
    (out / "history" / "index.html").write_text(
        f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>歷史快照</title><body style="font-family:system-ui;max-width:640px;margin:2em auto;padding:0 1em">'
        f'<h1>每日儀表板快照</h1><p><a href="../">回到最新儀表板</a></p><ul>{links}</ul></body>', encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out, len(names)
