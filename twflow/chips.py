"""個股籌碼：由逐日個股三大法人買賣超計算連買連賣、力道、異常大買大賣、法人均價、爆量，
並彙總每個族群「幾檔在買、主要來自哪幾檔」。只用標準函式庫。

金額單位：輸入為元，輸出為億元。
"""
import math

E = 1e8
COLS = ["名稱", "市場", "收盤", "漲跌%", "成交值", "法人", "外資", "投信", "自營",
        "法人5日", "外資5日", "投信5日", "外資連", "投信連", "法人連", "力道", "異常", "法人均價", "量比", "產業"]


def _fin(x):
    return x is not None and x == x and not math.isinf(x)


def _streak(vals):
    """由最新一天往回數連續同方向的天數：買超為正數、賣超為負數、0 表示今天沒有買賣。"""
    if not vals or not _fin(vals[-1]) or vals[-1] == 0:
        return 0
    s = 1 if vals[-1] > 0 else -1
    n = 0
    for v in reversed(vals):
        if _fin(v) and v * s > 0:
            n += 1
        else:
            break
    return n * s


def _r(x, d=2):
    return round(x, d) if _fin(x) else None


def compute(dates, rows_by_date, groups_of, keys, is_stock, base=20, top=3):
    """dates：由舊到新；rows_by_date：{日期: [個股 dict]}；groups_of(code) -> 族群 key 清單；keys：族群 key 順序。"""
    dates = [d for d in dates if rows_by_date.get(d)]
    T = len(dates)
    if T == 0:
        return None
    ser = {}
    meta = {}
    for j, d in enumerate(dates):
        for r in rows_by_date[d]:
            c = r["code"]
            if not is_stock(c):
                continue
            s = ser.get(c)
            if s is None:
                s = ser[c] = {k: [float("nan")] * T for k in ("f", "t", "d", "close", "value", "pct")}
            for k in s:
                s[k][j] = r[k]
            meta[c] = (r["name"], r["market"])
    last = T - 1
    out = {}
    hist = {}  # 近 20 日法人買賣超（單位：百萬元，整數），給個股小卡畫柱狀圖
    ki = {k: i for i, k in enumerate(keys)}
    # 族群統計：[今日, 近5日] 各為 [買超檔數, 賣超檔數, 有效檔數, 前幾名買超, 前幾名賣超]
    gacc = [[[0, 0, 0, []], [0, 0, 0, []]] for _ in keys]
    for c, s in ser.items():
        if not _fin(s["close"][last]) or not _fin(s["value"][last]):
            continue
        f, t, d = s["f"], s["t"], s["d"]
        net = [(f[i] if _fin(f[i]) else 0) + (t[i] if _fin(t[i]) else 0) + (d[i] if _fin(d[i]) else 0)
               if any(_fin(x) for x in (f[i], t[i], d[i])) else float("nan") for i in range(T)]
        n0 = net[last]
        w5 = range(max(0, T - 5), T)
        net5 = sum(net[i] for i in w5 if _fin(net[i]))
        f5 = sum(f[i] for i in w5 if _fin(f[i]))
        t5 = sum(t[i] for i in w5 if _fin(t[i]))
        prior = [net[i] for i in range(max(0, last - base), last) if _fin(net[i])]
        power = z = None
        if len(prior) >= 5 and _fin(n0):
            avg_abs = sum(abs(x) for x in prior) / len(prior)
            mean = sum(prior) / len(prior)
            sd = math.sqrt(sum((x - mean) ** 2 for x in prior) / len(prior))
            if avg_abs > 0:
                power = n0 / avg_abs
            if sd > 0:
                z = (n0 - mean) / sd
        # 異常大買大賣：今天的買賣超遠超過這檔自己的平常水準，而且金額夠大
        val0 = s["value"][last]
        abn = 0
        if _fin(n0) and abs(n0) >= 0.3 * E and val0 > 0 and abs(n0) / val0 >= 0.03:
            if (z is not None and abs(z) >= 3) or (power is not None and abs(power) >= 4):
                abn = 1 if n0 > 0 else -1
        # 法人 20 日均價：近 20 日法人淨買超那幾天的成交均價（以股數加權）
        amt = sh = 0.0
        for i in range(max(0, T - base), T):
            cl = s["close"][i]
            if _fin(net[i]) and net[i] > 0 and _fin(cl) and cl > 0:
                amt += net[i]
                sh += net[i] / cl
        cost = amt / sh if sh > 0 else None
        pv = [s["value"][i] for i in range(max(0, last - base), last) if _fin(s["value"][i])]
        volx = val0 / (sum(pv) / len(pv)) if len(pv) >= 5 and sum(pv) > 0 else None
        name, mkt = meta[c]
        gk = groups_of(c)
        ind = next((k[2:] for k in gk if k.startswith("I:")), "")
        pct = s["pct"][last]
        out[c] = [name, mkt, _r(s["close"][last]), _r(pct), _r(val0 / E, 3), _r(n0 / E, 3),
                  _r(f[last] / E, 3), _r(t[last] / E, 3), _r(d[last] / E, 3),
                  _r(net5 / E, 3), _r(f5 / E, 3), _r(t5 / E, 3),
                  _streak(f), _streak(t), _streak(net), _r(power, 1), abn,
                  _r(cost, 2) if cost else None, _r(volx, 2), ind]
        if val0 >= 0.05 * E:
            hist[c] = [round(net[i] / 1e6) if _fin(net[i]) else None for i in range(max(0, T - base), T)]
        for k in gk:
            g = ki.get(k)
            if g is None:
                continue
            for w, v in ((0, n0), (1, net5)):
                a = gacc[g][w]
                if not _fin(v):
                    continue
                a[2] += 1
                if v > 0:
                    a[0] += 1
                elif v < 0:
                    a[1] += 1
                a[3].append((v, c))
    grp = []
    for g in gacc:
        row = []
        for a in g:
            lst = sorted(a[3])
            buy = [[c, _r(v / E, 2)] for v, c in reversed(lst[-top:]) if v > 0]
            sell = [[c, _r(v / E, 2)] for v, c in lst[:top] if v < 0]
            row.append([a[0], a[1], a[2], buy, sell])
        grp.append(row)
    return {"cols": COLS, "s": out, "g": grp, "h": hist, "hdates": dates[max(0, T - base):], "days": T, "asof": dates[-1]}
