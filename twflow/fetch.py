"""從證交所 (TWSE) 與櫃買中心 (TPEx) 抓取每日個股行情與三大法人買賣超。只用 Python 標準函式庫。"""
import json
import re
import time
import urllib.request
from datetime import date

UA = {"User-Agent": "Mozilla/5.0 (tw-stock-flow)"}
TWSE_PAUSE = 3.0   # 證交所有頻率限制，每次請求間隔幾秒
TPEX_PAUSE = 1.5

IND_NAMES = {
    "01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維", "05": "電機機械",
    "06": "電器電纜", "08": "玻璃陶瓷", "09": "造紙工業", "10": "鋼鐵工業", "11": "橡膠工業",
    "12": "汽車工業", "14": "建材營造", "15": "航運業", "16": "觀光餐旅", "17": "金融保險",
    "18": "貿易百貨", "19": "綜合", "20": "其他", "21": "化學工業", "22": "生技醫療",
    "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊設備", "26": "光電業", "27": "通信網路",
    "28": "電子零組件", "29": "電子通路", "30": "資訊服務", "31": "其他電子", "32": "文化創意",
    "33": "農業科技", "34": "電子商務", "35": "綠能環保", "36": "數位雲端", "37": "運動休閒",
    "38": "居家生活", "80": "管理股票", "91": "存託憑證",
}


def get_json(url, pause=0.0, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            if pause:
                time.sleep(pause)
            return data
        except Exception as e:  # 網路錯誤或被限流：等一下再試
            last = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"抓取失敗 {url}: {last}")


def num(s):
    if s is None:
        return float("nan")
    s = re.sub(r"<[^>]*>", "", str(s)).replace(",", "").strip()
    if not s or s.startswith("--"):
        return float("nan")
    try:
        return float(s)
    except ValueError:
        return float("nan")


def _nz(x):
    return 0.0 if x != x else x  # NaN -> 0


def fetch_industry():
    """回傳 {股票代號: 產業別代碼}，上市＋上櫃。"""
    ind = {}
    for x in get_json("https://openapi.twse.com.tw/v1/opendata/t187ap03_L"):
        ind[str(x.get("公司代號", "")).strip()] = str(x.get("產業別", "")).strip()
    for x in get_json("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"):
        ind[str(x.get("SecuritiesCompanyCode", "")).strip()] = str(x.get("SecuritiesIndustryCode", "")).strip().zfill(2)
    return ind


def fetch_twse_day(d: date):
    """上市：回傳 (rows, taiex, inst_ok)；休市回傳 (None, None, False)。rows 的法人買賣超已換算為金額(元)。"""
    ds = d.strftime("%Y%m%d")
    m = get_json(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ds}&type=ALLBUT0999&response=json", TWSE_PAUSE)
    if m.get("stat") != "OK":
        return None, None, False
    tables = m.get("tables", [])
    tb = next((t for t in tables if t.get("fields") and t["fields"][0] == "證券代號"), None)
    if not tb:
        return None, None, False
    taiex = None
    for t in tables:
        for r in t.get("data") or []:
            if r and r[0] == "發行量加權股價指數":
                taiex = {"close": num(r[1]), "pct": num(r[4])}  # r[4] 已含正負號
                break
        if taiex:
            break
    t86 = get_json(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ds}&selectType=ALLBUT0999&response=json", TWSE_PAUSE)
    inst = {}
    if t86.get("stat") == "OK":
        for r in t86.get("data", []):
            # 外資=外陸資(不含外資自營商)+外資自營商；投信；自營商合計
            inst[r[0].strip()] = (_nz(num(r[4])) + _nz(num(r[7])), _nz(num(r[10])), _nz(num(r[11])))
    rows = []
    for r in tb["data"]:
        code = r[0].strip()
        close = num(r[8])
        sign_raw = str(r[9])
        s = -1 if "-" in sign_raw else (1 if "+" in sign_raw else 0)
        diff = num(r[10])
        prev = close - s * diff
        pct = s * diff / prev * 100 if (close == close and diff == diff and prev > 0) else float("nan")
        f, t, dl = inst.get(code, (0.0, 0.0, 0.0))
        px = _nz(close)
        rows.append({"market": "上市", "code": code, "name": r[1].strip(), "close": close, "pct": pct,
                     "value": _nz(num(r[4])), "f": f * px, "t": t * px, "d": dl * px})
    return rows, taiex, bool(inst)


def fetch_tpex_day(d: date):
    """上櫃：回傳 (rows, inst_ok)；休市回傳 (None, False)。"""
    sl = d.strftime("%Y/%m/%d")
    ds = d.strftime("%Y%m%d")
    q = get_json(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={sl}&type=EW&response=json", TPEX_PAUSE)
    tables = q.get("tables") or []
    data = tables[0].get("data") if tables else None
    if not data or str(q.get("date")) != ds:
        return None, False
    it = get_json(f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={sl}&response=json", TPEX_PAUSE)
    inst = {}
    it_tables = it.get("tables") or []
    for r in (it_tables[0].get("data") if it_tables else None) or []:
        # 外資及陸資合計[10]、投信[13]、自營商合計[22]
        inst[r[0].strip()] = (_nz(num(r[10])), _nz(num(r[13])), _nz(num(r[22])))
    rows = []
    for r in data:
        code = r[0].strip()
        close = num(r[2])
        chg = num(r[3])
        prev = close - chg
        pct = chg / prev * 100 if (close == close and chg == chg and prev > 0) else float("nan")
        f, t, dl = inst.get(code, (0.0, 0.0, 0.0))
        px = _nz(close)
        rows.append({"market": "上櫃", "code": code, "name": r[1].strip(), "close": close, "pct": pct,
                     "value": _nz(num(r[8])), "f": f * px, "t": t * px, "d": dl * px})
    return rows, bool(inst)


# ---- 融資融券（信用交易）：單位都是「張」。交易所大約晚上 9 點後才公布當天資料 ----

def _margin_ok(rows, prev_i, buy_i, sell_i, rep_i, today_i, short=False):
    """用「前日餘額 ± 買賣 − 償還 = 今日餘額」驗證欄位有沒有對錯位置；大部分股票都要對得上才採用。"""
    good = bad = 0
    for r in rows:
        try:
            p, b, s, rp, t = (num(r[i]) for i in (prev_i, buy_i, sell_i, rep_i, today_i))
        except IndexError:
            return False
        if any(x != x for x in (p, b, s, rp, t)):
            continue
        calc = p + s - b - rp if short else p + b - s - rp
        if abs(calc - t) <= 1:
            good += 1
        else:
            bad += 1
    return good >= 20 and good >= 4 * bad


def _margin_rows(fields, data, cols):
    """cols：[(前資, 資買, 資賣, 現償, 資餘), (前券, 券買, 券賣, 券償, 券餘)] 的欄位位置。回傳 {代號: [前資, 今資, 前券, 今券]}。"""
    (mp, mbuy, msell, mrep, mb), (sp, sbuy, ssell, srep, sb) = cols
    if not _margin_ok(data, mp, mbuy, msell, mrep, mb) or not _margin_ok(data, sp, sbuy, ssell, srep, sb, short=True):
        raise ValueError(f"融資融券欄位格式和預期不同：{fields}")
    out = {}
    for r in data:
        code = str(r[0]).strip()
        vals = [num(r[i]) for i in (mp, mb, sp, sb)]
        if all(v == v for v in vals):
            out[code] = [int(v) for v in vals]
    return out


def _same_day(v, ds):
    """回應裡的日期可能是 20261211、2026/12/11 或民國 115/12/11；沒有日期欄位時視為同一天。"""
    if not v:
        return True
    dg = re.sub(r"\D", "", str(v))
    if len(dg) == 7:
        dg = str(int(dg[:3]) + 1911) + dg[3:]
    return dg == ds


def fetch_twse_margin(d: date):
    """上市融資融券餘額。還沒公布或休市回傳 None。"""
    ds = d.strftime("%Y%m%d")
    m = get_json(f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={ds}&selectType=ALL&response=json", TWSE_PAUSE)
    if m.get("stat") != "OK":
        return None
    tables = m.get("tables") or [{"fields": m.get("fields"), "data": m.get("data")}]
    tb = next((t for t in tables if t.get("fields") and str(t["fields"][0]).strip() in ("代號", "股票代號") and t.get("data")), None)
    if not tb:
        return None
    f = [str(x).strip() for x in tb["fields"]]
    prev = [i for i, x in enumerate(f) if "前日餘額" in x]
    today = [i for i, x in enumerate(f) if "今日餘額" in x]
    if len(prev) < 2 or len(today) < 2:
        raise ValueError(f"上市融資融券欄位格式和預期不同：{f}")
    # 融資：買進、賣出、現金償還、前日餘額、今日餘額；融券：買進、賣出、現券償還、前日餘額、今日餘額
    m_cols = (prev[0], prev[0] - 3, prev[0] - 2, prev[0] - 1, today[0])
    s_cols = (prev[1], prev[1] - 3, prev[1] - 2, prev[1] - 1, today[1])
    return _margin_rows(f, tb["data"], (m_cols, s_cols))


def fetch_tpex_margin(d: date):
    """上櫃融資融券餘額。還沒公布或休市回傳 None。"""
    sl = d.strftime("%Y/%m/%d")
    ds = d.strftime("%Y%m%d")
    q = get_json(f"https://www.tpex.org.tw/www/zh-tw/margin/balance?date={sl}&response=json", TPEX_PAUSE)
    tables = q.get("tables") or []
    tb = next((t for t in tables if t.get("fields") and t.get("data")), None)
    if not tb or not _same_day(q.get("date"), ds):
        return None
    f = [re.sub(r"\(.*?\)|（.*?）", "", str(x)).strip() for x in tb["fields"]]

    def at(*names):
        for n in names:
            if n in f:
                return f.index(n)
        raise ValueError(f"上櫃融資融券欄位格式和預期不同：{tb['fields']}")
    m_cols = (at("前資餘額"), at("資買"), at("資賣"), at("現償"), at("資餘額"))
    s_cols = (at("前券餘額"), at("券買"), at("券賣"), at("券償"), at("券餘額"))
    return _margin_rows(f, tb["data"], (m_cols, s_cols))
