"""雲端版（GitHub Actions 用）：補齊資料後產生靜態網站到 _site/。

用法：
  python build_site.py                 # 抓最新資料（第一次會回補 65 個交易日）並產生 _site/
  python build_site.py --report-only   # 不抓資料，只用現有 data/ 重新產生
"""
import argparse
import sys

from twflow import pipeline, store
from twflow.site import build_site


def prune_raw(keep):
    """data/ 只保留最近 keep 個交易日，避免 repo 一直變大。"""
    dates = store.agg_dates()
    for ds in dates[:-keep]:
        for p in (store.RAW / f"{ds}.csv", store.AGG / f"{ds}.json"):
            if p.exists():
                p.unlink()


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=65)
    ap.add_argument("--keep", type=int, default=80, help="data/ 最多保留幾個交易日")
    ap.add_argument("--out", default="_site")
    ap.add_argument("--report-only", action="store_true")
    args = ap.parse_args()
    store.ensure_dirs()
    pipeline.ensure_themes()
    if not args.report_only:
        added = pipeline.update(args.days)
        print(f"新增 {len(added)} 天：{', '.join(added) if added else '無'}", flush=True)
        prune_raw(args.keep)
    if not store.agg_dates():
        print("沒有任何資料：證交所或櫃買中心可能連不上", flush=True)
        return 1
    out, n = build_site(args.out)
    print(f"網站已產生：{out}（{n} 檔個股，資料到 {store.agg_dates()[-1]}）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
