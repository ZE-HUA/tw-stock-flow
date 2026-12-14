"""台股族群資金流向：自動化網頁版。

執行後在背景常駐：
  * 開啟 http://localhost:8765 就是最新儀表板（資料更新後頁面自動刷新）
  * 每個交易日 15:40 起自動抓盤後資料（法人資料晚公布會自動補抓）
  * 網頁上可：立即更新、個股查詢、自選股、編輯題材、匯出 CSV

用法：
  python app.py            # 啟動並開啟瀏覽器
  python app.py --no-open  # 只在背景啟動（開機自動啟動用）
"""
import argparse
import csv
import json
import logging
import os
import shutil
import socket
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from twflow import pipeline, report, store
from twflow.fetch import IND_NAMES

PORT = 8765
AUTO_START = (15, 40)   # 每個交易日幾點開始自動抓
AUTO_END = 23           # 幾點後當天不再嘗試（融資融券約 21 點後公布，所以抓到 23 點）
RETRY_MIN = 30          # 當天資料不完整時，每幾分鐘重試

# pythonw（背景執行）沒有主控台，避免任何輸出出錯
if sys.stdout is None or sys.stderr is None:
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")

store.ensure_dirs()
logging.basicConfig(filename=str(store.DATA / "app.log"), level=logging.INFO,
                    format="%(asctime)s %(message)s", encoding="utf-8")


class State:
    lock = threading.Lock()
    running = False
    msg = "待命"
    log = []
    last_try = None
    version = 0          # 資料版本：每次資料或題材變動 +1，網頁據此自動刷新
    cache = None         # (version, raw_json_bytes, tech)


def say(m):
    line = f"{datetime.now():%H:%M:%S} {m}"
    State.msg = m
    State.log = (State.log + [line])[-60:]
    logging.info(m)


def run_job(kind="update"):
    with State.lock:
        if State.running:
            return False
        State.running = True
    def work():
        try:
            State.last_try = datetime.now()
            if kind == "rebuild":
                pipeline.rebuild(log=say)
            else:
                added = pipeline.update(65, log=say)
                say(f"更新完成，新增 {len(added)} 天" if added else "更新完成，資料已是最新")
            State.version += 1
            State.cache = None
        except Exception as e:
            say(f"更新失敗：{e}（稍後會自動重試）")
            logging.error(traceback.format_exc())
        finally:
            State.running = False
    threading.Thread(target=work, daemon=True).start()
    return True


def next_auto(now=None):
    now = now or datetime.now()
    d = now.date()
    for _ in range(8):
        t = datetime(d.year, d.month, d.day, *AUTO_START)
        if d.weekday() < 5 and (t > now or (now.date() == d and now.hour < AUTO_END and need_today(now))):
            return max(t, now)
        d += timedelta(days=1)
    return None


def need_today(now):
    ds = now.strftime("%Y%m%d")
    st = pipeline.load_state()
    if ds in st.get("holidays", []):
        return False
    dates = store.agg_dates()
    if not dates or dates[-1] != ds:
        return True
    try:
        if not store.load_agg(ds).get("inst_ok", True):
            return True
    except Exception:
        return True
    # 行情與法人都齊了；晚上 9 點後再補當天的融資融券
    return now.hour >= 21 and ds not in store.margin_dates()


def scheduler():
    while True:
        try:
            now = datetime.now()
            if (now.weekday() < 5 and (now.hour, now.minute) >= AUTO_START and now.hour < AUTO_END
                    and need_today(now) and not State.running
                    and (State.last_try is None or now - State.last_try > timedelta(minutes=RETRY_MIN))):
                say("排程自動更新開始")
                run_job()
        except Exception:
            logging.error(traceback.format_exc())
        time.sleep(60)


def get_data():
    c = State.cache
    if c and c[0] == State.version:
        return c[1], c[2]
    raw, tech = report.dashboard_data()
    body = json.dumps(report.clean(raw), ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") if raw else b"null"
    State.cache = (State.version, body, tech)
    return body, tech


def latest_rows():
    dates = store.agg_dates()
    if not dates:
        return {}, None
    rows = store.load_raw(dates[-1]) or []
    return {r["code"]: r for r in rows}, dates[-1]


def stock_detail(code, days=120):
    theme_map, _, _ = pipeline.themes()
    industry = json.loads(pipeline.IND_CACHE.read_text(encoding="utf-8")) if pipeline.IND_CACHE.exists() else {}
    out = {"code": code, "dates": [], "close": [], "pct": [], "value": [], "f": [], "t": [], "d": [], "name": "", "market": ""}
    for ds in store.agg_dates()[-days:]:
        rows = store.load_raw(ds)
        if not rows:
            continue
        r = next((x for x in rows if x["code"] == code), None)
        if not r:
            continue
        nz = lambda x: None if x != x else round(x, 4)
        out["dates"].append(ds); out["close"].append(nz(r["close"])); out["pct"].append(nz(r["pct"]))
        out["value"].append(round(r["value"] / 1e8, 3)); out["f"].append(round(r["f"] / 1e8, 3))
        out["t"].append(round(r["t"] / 1e8, 3)); out["d"].append(round(r["d"] / 1e8, 3))
        out["name"], out["market"] = r["name"], r["market"]
    out["themes"] = theme_map.get(code, [])
    out["industry"] = IND_NAMES.get(industry.get(code, ""), "其他")
    _, tech = get_data()
    out["tech"] = (tech or {}).get("stock", {}).get(code)
    return out


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json; charset=utf-8", code=200):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def j(self, obj, code=200):
        self.send(json.dumps(report.clean(obj), ensure_ascii=False), code=code)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self.send(report.render(app=True), "text/html; charset=utf-8")
            if u.path == "/api/data":
                body, _ = get_data()
                return self.send(body)
            if u.path == "/api/status":
                dates = store.agg_dates()
                nx = next_auto()
                st = pipeline.load_state()
                return self.j({"running": State.running, "msg": State.msg, "log": State.log[-15:], "version": State.version,
                               "last_date": dates[-1] if dates else None, "days": len(dates),
                               "last_update": st.get("last_update"), "next_auto": nx.isoformat(timespec="minutes") if nx else None})
            if u.path == "/api/search":
                s = q.get("q", "").strip()
                rows, _ = latest_rows()
                hits = [[c, r["name"], r["market"]] for c, r in rows.items() if s and (c.startswith(s) or s in r["name"])]
                return self.j(sorted(hits)[:20])
            if u.path == "/api/stock":
                return self.j(stock_detail(q.get("code", "")))
            if u.path == "/api/quotes":
                rows, ds = latest_rows()
                _, tech = get_data()
                ts = (tech or {}).get("stock", {})
                out = []
                for c in [x for x in q.get("codes", "").split(",") if x]:
                    r = rows.get(c)
                    if r:
                        nz = lambda x: None if x != x else round(x, 2)
                        out.append([c, r["name"], nz(r["close"]), nz(r["pct"]), round(r["value"] / 1e8, 2), round(r["f"] / 1e8, 2), round(r["t"] / 1e8, 2), round(r["d"] / 1e8, 2), ts.get(c)])
                    else:
                        out.append([c, "查無資料", None, None, None, None, None, None, None])
                return self.j({"date": ds, "rows": out})
            if u.path == "/api/themes":
                pipeline.ensure_themes()
                return self.send(pipeline.THEMES.read_text(encoding="utf-8"))
            self.send("not found", "text/plain", 404)
        except Exception as e:
            logging.error(traceback.format_exc())
            self.j({"error": str(e)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        try:
            if u.path == "/api/update":
                ok = run_job()
                return self.j({"started": ok, "msg": "開始更新" if ok else "已經在更新中"})
            if u.path == "/api/themes":
                data = json.loads(body.decode("utf-8"))
                th = data.get("themes")
                if not isinstance(th, dict):
                    return self.j({"error": "格式錯誤"}, 400)
                for name, v in th.items():
                    v["codes"] = sorted({str(c).strip() for c in v.get("codes", []) if str(c).strip().isdigit()})
                    v.setdefault("group", "自訂")
                bak = store.DATA / "themes_backup"
                bak.mkdir(exist_ok=True)
                pipeline.ensure_themes()
                shutil.copy(pipeline.THEMES, bak / f"themes_{datetime.now():%Y%m%d_%H%M%S}.json")
                old = json.loads(pipeline.THEMES.read_text(encoding="utf-8"))
                old["themes"] = th
                pipeline.THEMES.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")
                say("題材表已修改，重新計算中")
                started = run_job("rebuild")
                if not started:
                    say("目前正在更新，題材變更會在下次更新時套用")
                return self.j({"ok": True, "rebuilding": started})
            self.j({"error": "not found"}, 404)
        except Exception as e:
            logging.error(traceback.format_exc())
            self.j({"error": str(e)}, 500)


def port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    pipeline.ensure_themes()
    url = f"http://localhost:{args.port}"
    if port_in_use(args.port):
        if not args.no_open:
            webbrowser.open(url)
        return
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), H)
    say(f"啟動於 {url}")
    run_job()  # 啟動時先補齊資料
    threading.Thread(target=scheduler, daemon=True).start()
    if not args.no_open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        print(f"台股資金流向已啟動：{url}（關閉此視窗即停止）", flush=True)
    except Exception:
        pass
    srv.serve_forever()


if __name__ == "__main__":
    main()
