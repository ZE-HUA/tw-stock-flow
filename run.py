"""台股族群資金流向：命令列版（一次性更新並產生 output/dashboard.html）。
平常建議用 app.py（自動化網頁版）。

用法：
  python run.py                 # 補齊最近 65 個交易日缺少的資料，並產生儀表板
  python run.py --report-only   # 不抓資料，只用現有資料重畫儀表板
  python run.py --rebuild       # 修改 themes.json 後，用已存原始資料重新彙總
"""
import argparse
import sys
import webbrowser

from twflow import pipeline, store
from twflow.report import build_report


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="台股族群資金流向追蹤")
    ap.add_argument("--days", type=int, default=65, help="保留／回補的交易日數（預設 65，60 日均線需要）")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--no-open", action="store_true", help="完成後不要自動開啟瀏覽器")
    args = ap.parse_args()
    store.ensure_dirs()
    if args.rebuild:
        pipeline.rebuild()
    elif not args.report_only:
        pipeline.update(args.days)
    out = build_report()
    print(f"儀表板已產生：{out}")
    if not args.no_open:
        webbrowser.open(out.as_uri())


if __name__ == "__main__":
    sys.exit(main())
