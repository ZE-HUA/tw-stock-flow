"""資料更新流程（命令列 run.py 與自動化 app.py 共用）。"""
import json
from datetime import date, datetime, timedelta

from . import fetch, store
from .aggregate import aggregate, load_themes

THEMES = store.ROOT / "themes.json"
THEMES_DEFAULT = store.ROOT / "themes.default.json"
IND_CACHE = store.DATA / "industry.json"
STATE = store.DATA / "state.json"


def log_noop(msg):
    print(msg, flush=True)


def get_industry(refresh=False, log=log_noop):
    if IND_CACHE.exists() and not refresh:
        age = datetime.now().timestamp() - IND_CACHE.stat().st_mtime
        if age < 7 * 86400:
            return json.loads(IND_CACHE.read_text(encoding="utf-8"))
    log("更新產業別資料…")
    try:
        ind = fetch.fetch_industry()
    except Exception as e:
        if IND_CACHE.exists():
            log(f"產業別更新失敗，沿用舊資料：{e}")
            return json.loads(IND_CACHE.read_text(encoding="utf-8"))
        raise
    IND_CACHE.write_text(json.dumps(ind, ensure_ascii=False), encoding="utf-8")
    return ind


def ensure_themes():
    """themes.json 是你自己的題材表（可在網頁上編輯）；程式包只附 themes.default.json，
    第一次執行時才複製一份，之後升級程式不會蓋掉你改過的題材。"""
    if not THEMES.exists() and THEMES_DEFAULT.exists():
        THEMES.write_bytes(THEMES_DEFAULT.read_bytes())


def themes():
    ensure_themes()
    theme_map, theme_meta = load_themes(THEMES)
    codes = {n: [c for c, ts in theme_map.items() if n in ts] for n in theme_meta}
    return theme_map, theme_meta, codes


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def build_day(ds, rows, taiex, industry, theme_map, inst_ok=True):
    a = aggregate(rows, industry, theme_map)
    a["date"] = ds
    a["taiex"] = taiex
    a["inst_ok"] = inst_ok
    store.save_agg(ds, a)


def latest_session_day(now=None):
    """盤後資料約 15:00 後公布；之前以前一日為最新。"""
    now = now or datetime.now()
    d = now.date()
    if now.hour < 15:
        d -= timedelta(days=1)
    return d


def update(days=65, log=log_noop, now=None):
    """補齊最近 days 個交易日缺少的資料。回傳新增的日期清單。"""
    store.ensure_dirs()
    industry = get_industry(log=log)
    theme_map, _, _ = themes()
    st = load_state()
    holidays = set(st.get("holidays", []))
    have = set(store.agg_dates())
    # 法人資料尚未公布的近期日期要重抓
    recent = sorted(have)[-3:]
    for ds in recent:
        try:
            if not store.load_agg(ds).get("inst_ok", True):
                have.discard(ds)
        except Exception:
            have.discard(ds)
    d = latest_session_day(now)
    found, checked, added = 0, 0, []
    while found < days and checked < days * 2 + 30:
        checked += 1
        cur, ds = d, d.strftime("%Y%m%d")
        d -= timedelta(days=1)
        if cur.weekday() >= 5 or ds in holidays:
            continue
        if ds in have:
            found += 1
            continue
        log(f"抓取 {ds}（已完成 {found}/{days} 日）")
        tw, taiex, tw_inst = fetch.fetch_twse_day(cur)
        if tw is None:
            if cur < date.today():
                holidays.add(ds)
            log(f"{ds} 休市或尚無資料")
            continue
        tp, tp_inst = fetch.fetch_tpex_day(cur)
        rows = tw + (tp or [])
        store.save_raw(ds, rows)
        build_day(ds, rows, taiex, industry, theme_map, inst_ok=bool(tw_inst and tp_inst))
        found += 1
        added.append(ds)
        log(f"{ds} 完成：上市 {len(tw)} 檔、上櫃 {len(tp or [])} 檔" + ("" if tw_inst and tp_inst else "（法人資料尚未公布，稍後自動補抓）"))
    st["holidays"] = sorted(holidays)[-200:]
    st["last_update"] = datetime.now().isoformat(timespec="seconds")
    save_state(st)
    try:
        update_margin(log=log)
    except Exception as e:  # 融資融券抓不到不影響其他資料
        log(f"融資融券更新失敗，下次再試：{e}")
    return added


def update_margin(days=25, max_fetch=25, log=log_noop):
    """補齊最近 days 個交易日的融資融券餘額。交易所約晚上 9 點後才公布，還沒公布的日子下次再抓。"""
    have = set(store.margin_dates())
    want = [ds for ds in store.agg_dates()[-days:] if ds not in have]
    n = 0
    for ds in reversed(want):          # 由新到舊
        if n >= max_fetch:
            break
        cur = date(int(ds[:4]), int(ds[4:6]), int(ds[6:]))
        try:
            tw = fetch.fetch_twse_margin(cur)
            tp = fetch.fetch_tpex_margin(cur) if tw is not None else None
        except Exception as e:
            log(f"{ds} 融資融券抓取失敗：{e}")
            break
        n += 1
        if tw is None or tp is None:
            log(f"{ds} 融資融券尚未公布，稍後自動補抓")
            continue
        merged = dict(tp)
        merged.update(tw)
        store.save_margin(ds, merged)
        log(f"{ds} 融資融券完成：上市 {len(tw)} 檔、上櫃 {len(tp)} 檔")
    for ds in store.margin_dates()[:-120]:   # 只留最近 120 天
        (store.MARGIN / f"{ds}.json").unlink()


def rebuild(log=log_noop):
    industry = get_industry(log=log)
    theme_map, _, _ = themes()
    n = 0
    for ds in store.agg_dates():
        rows = store.load_raw(ds)
        if rows is None:
            continue
        old = store.load_agg(ds)
        build_day(ds, rows, old.get("taiex"), industry, theme_map, old.get("inst_ok", True))
        n += 1
    log(f"已依最新題材表重新彙總 {n} 天")
