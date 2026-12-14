"""融資融券：個股餘額與增減、族群融資增減（以收盤價換成金額）、全市場合計。只用標準函式庫。

融資、融券的原始單位是「張」（1 張 = 1000 股）。金額＝張數 × 1000 × 收盤價，是用收盤價估算的市值，
和交易所公布的「融資金額」（用買進成本計）不完全一樣，但看增減方向和大小足夠。
"""
from . import store

E = 1e8


def _fin(x):
    return x is not None and x == x


def compute(dates, rows_by_date, groups_of, keys, is_stock, base=20):
    """dates：個股資料的交易日（由舊到新）。回傳 None 表示還沒有任何融資融券資料。"""
    mdates = [d for d in dates if d in set(store.margin_dates())][-base:]
    if not mdates:
        return None
    ki = {k: i for i, k in enumerate(keys)}
    n = len(mdates)
    gser = [[0.0] * n for _ in keys]          # 族群每日融資增減（億元）
    mk = []                                    # 全市場：[融資餘額估值 億, 融資增減 億, 融券餘額 張, 融券增減 張]
    last = {}
    first_mb = {}
    for j, ds in enumerate(mdates):
        m = store.load_margin(ds) or {}
        close = {r["code"]: r["close"] for r in rows_by_date.get(ds, []) if _fin(r["close"])}
        bal = dmb = sbal = dsb = 0.0
        for c, (mp, mb, sp, sb) in m.items():
            if not is_stock(c):
                continue
            px = close.get(c)
            sbal += sb
            dsb += sb - sp
            if c not in first_mb:
                first_mb[c] = (j, mp)
            if px:
                bal += mb * 1000 * px / E
                d = (mb - mp) * 1000 * px / E
                dmb += d
                for k in groups_of(c):
                    g = ki.get(k)
                    if g is not None:
                        gser[g][j] += d
            if j == n - 1:
                last[c] = (mp, mb, sp, sb, px)
        mk.append([round(bal, 1), round(dmb, 2), int(sbal), int(dsb)])
    # 個股：[今日融資餘額 張, 融資增減 張, 今日融券餘額 張, 融券增減 張, 券資比 %, 近 5 日融資增減 張, 融資增減金額 億]
    m5 = store.load_margin(mdates[-6]) if n >= 6 else None
    s = {}
    for c, (mp, mb, sp, sb, px) in last.items():
        if mb == 0 and sb == 0 and mp == 0 and sp == 0:
            continue
        d5 = None
        if m5 is not None and c in m5:
            d5 = mb - m5[c][1]
        elif n < 6 and c in first_mb and first_mb[c][0] == 0:
            d5 = mb - first_mb[c][1]
        s[c] = [mb, mb - mp, sb, sb - sp, round(sb / mb * 100, 1) if mb > 0 else None, d5,
                round((mb - mp) * 1000 * px / E, 3) if px else None]
    return {"dates": mdates, "asof": mdates[-1], "s": s,
            "g": [[round(x, 2) for x in row] for row in gser], "mk": mk}
