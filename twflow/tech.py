"""技術面指標：由每日個股收盤價計算均線、RSI、站上月線比例、多頭/空頭排列、創新高低，並彙總到族群。
（與儀表板快照用的瀏覽器版本 tech_snapshot.js 演算法相同）"""
import math

BREADTH_DAYS = 20
SIG_NAMES = {"S": "強勢", "U": "轉強", "W": "弱勢", "D": "轉弱", "N": "整理"}


def _fin(x):
    return x is not None and x == x and not math.isinf(x)


def _ma(c, n, t):
    if t - n + 1 < 0:
        return float("nan")
    w = c[t - n + 1:t + 1]
    return sum(w) / n if all(_fin(x) for x in w) else float("nan")


def _rsi(c, t, n=14):
    if t - n < 0:
        return float("nan")
    g = l = 0.0
    for i in range(t - n + 1, t + 1):
        if not (_fin(c[i]) and _fin(c[i - 1])):
            return float("nan")
        d = c[i] - c[i - 1]
        if d > 0:
            g += d
        else:
            l -= d
    if g + l == 0:
        return 50.0
    return 100.0 * g / (g + l)


def compute(dates, closes, groups_of, keys):
    """dates: 由舊到新的日期；closes: {日期: {代號: 收盤}}；groups_of(code) -> 族群 key 清單；keys: 族群 key 順序。"""
    T = len(dates)
    codes = sorted({c for d in dates for c in closes.get(d, {})})
    ser = {c: [closes.get(d, {}).get(c, float("nan")) for d in dates] for c in codes}
    ki = {k: i for i, k in enumerate(keys)}
    t = T - 1
    b0 = max(0, T - BREADTH_DAYS)
    nb = T - b0
    above = [[0] * nb for _ in keys]; cnt = [[0] * nb for _ in keys]
    m_above = [0] * nb; m_cnt = [0] * nb
    bull = [0] * len(keys); bear = [0] * len(keys); nh = [0] * len(keys); nl = [0] * len(keys)
    rsis = [[] for _ in keys]
    ret_sum = [[0.0] * T for _ in keys]; ret_n = [[0] * T for _ in keys]
    stock = {}
    mk = {"bull": 0, "bear": 0, "nh": 0, "nl": 0}
    for c, s in ser.items():
        gi = [ki[k] for k in groups_of(c) if k in ki]
        for j in range(nb):
            tt = b0 + j
            m20 = _ma(s, 20, tt)
            if _fin(m20) and _fin(s[tt]):
                up = s[tt] > m20
                m_cnt[j] += 1; m_above[j] += up
                for g in gi:
                    cnt[g][j] += 1; above[g][j] += up
        for tt in range(1, T):
            if _fin(s[tt]) and _fin(s[tt - 1]) and s[tt - 1] > 0:
                r = s[tt] / s[tt - 1] - 1
                for g in gi:
                    ret_sum[g][tt] += r; ret_n[g][tt] += 1
        if not _fin(s[t]):
            continue
        m5, m20, m60 = _ma(s, 5, t), _ma(s, 20, t), _ma(s, 60, t)
        rsi = _rsi(s, t)
        prev = [x for x in s[max(0, t - 20):t] if _fin(x)]
        flags = ""
        if _fin(m60) and s[t] > m5 > m20 > m60:
            flags += "B"
        elif _fin(m60) and s[t] < m5 < m20 < m60:
            flags += "b"
        if len(prev) >= 15 and s[t] > max(prev):
            flags += "H"
        elif len(prev) >= 15 and s[t] < min(prev):
            flags += "L"
        for f, k in (("B", "bull"), ("b", "bear"), ("H", "nh"), ("L", "nl")):
            if f in flags:
                mk[k] += 1
        for g in gi:
            bull[g] += "B" in flags; bear[g] += "b" in flags; nh[g] += "H" in flags; nl[g] += "L" in flags
            if _fin(rsi):
                rsis[g].append(rsi)
        stock[c] = [round((s[t] / m20 - 1) * 100, 1) if _fin(m20) else None, round(rsi) if _fin(rsi) else None, flags]

    rows, series = [], []
    for g, k in enumerate(keys):
        idx = [100.0]
        for tt in range(1, T):
            idx.append(idx[-1] * (1 + (ret_sum[g][tt] / ret_n[g][tt] if ret_n[g][tt] else 0)))
        i20 = [_ma(idx, 20, tt) for tt in range(T)]
        i5 = _ma(idx, 5, t)
        vs = idx[t] / i20[t] - 1 if _fin(i20[t]) else float("nan")
        sgn = lambda tt: (idx[tt] > i20[tt]) if _fin(i20[tt]) else None
        br = [int(above[g][j] / cnt[g][j] * 100 + 0.5) if cnt[g][j] else None for j in range(nb)]
        b_now = br[-1] if br else None
        s_now, s_old = sgn(t), (sgn(t - 3) if t >= 3 else None)
        if s_now is True and s_old is False:
            sig = "U"
        elif s_now is False and s_old is True:
            sig = "D"
        elif b_now is not None and b_now >= 60 and _fin(vs) and vs > 0 and _fin(i5) and i5 > i20[t]:
            sig = "S"
        elif b_now is not None and b_now <= 30 and _fin(vs) and vs < 0:
            sig = "W"
        else:
            sig = "N"
        rs = sorted(rsis[g])
        med = round(rs[len(rs) // 2]) if rs else None
        rows.append([b_now, br[-6] if len(br) >= 6 else None, bull[g], bear[g], nh[g], nl[g], med,
                     round(vs * 100, 1) if _fin(vs) else None, sig])
        series.append(br)
    mbr = [int(m_above[j] / m_cnt[j] * 100 + 0.5) if m_cnt[j] else None for j in range(nb)]
    return {"g": rows, "br": series, "mbr": mbr, "mk": mk, "stock": stock, "days": T}
