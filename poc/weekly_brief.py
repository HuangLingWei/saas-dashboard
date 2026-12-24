"""
每週偏離快報：抓最近幾個週末的真實資料，累積到 weekly/weekly_brief.csv。
由 .github/workflows/weekly-brief.yml 每週自動執行，也可以手動跑：
  python weekly_brief.py && python build_site.py

和報告結果分開：不重新訓練模型，也不改 data/、output/ 裡的檔案，
所以報告引用的 MAE 等數字不會跟著變動。

資料來源與算法和 PoC 相同（GeckoTerminal 代幣小時 K 線、Yahoo Finance 日線）。
抓不到的值留空，網頁上顯示「缺資料」，不估算。
"""
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import config
from analysis import _last_close_before, _ny_time
from fetch_data import fetch_stock_daily, fetch_token_hourly

BRIEF_CSV = config.BASE_DIR / "weekly" / "weekly_brief.csv"
SERIES_CSV = config.BASE_DIR / "weekly" / "token_hourly.csv"  # 網頁「週末案例回放」的走勢線
KEY = ["ticker", "fri_date", "mon_date"]
VALUES = ["stock_fri_close", "stock_mon_open", "token_fri_close", "token_mon_preopen"]
LOOKBACK_DAYS = 35      # 往回抓幾天，漏跑幾週也補得回來
REFRESH_DAYS = 8        # 開盤後幾天內的週末會再更新一次（Yahoo 盤中的開盤價可能修正）
MIN_WEEKEND_BARS = 10   # 和 analysis.py 相同：週末成交太少就不採用
MAX_AGE_DAYS = 7        # 最新的週末比這還舊，代表這週沒抓到


def fetch_stock_with_retry(tickers: list[str], start: str, end: str, tries: int = 3) -> pd.DataFrame:
    """Yahoo 偶爾會漏掉其中一檔，只針對缺日期的股票重抓。"""
    stock = fetch_stock_daily(tickers, start, end)
    for attempt in range(1, tries + 1):
        days = stock["date"].nunique()
        counts = stock.groupby("ticker")["date"].nunique()
        missing = [t for t in tickers if counts.get(t, 0) < days or days == 0]
        if not missing:
            break
        print(f"  Yahoo 缺 {missing}，第 {attempt} 次重抓")
        time.sleep(20 * attempt)
        again = [fetch_stock_daily([t], start, end) for t in missing]
        stock = pd.concat([stock, *again]).drop_duplicates(["ticker", "date"], keep="last")
    return stock.reset_index(drop=True)


def weekend_series(token: pd.DataFrame, weekends: list[tuple[str, str]]) -> pd.DataFrame:
    """只留案例回放要畫的時段（休市前最後交易日 15:00 到重新開盤日 9:00，美東）。"""
    keep = pd.Series(False, index=token.index)
    for d0, d1 in weekends:
        keep |= (token["time_utc"] >= _ny_time(d0, "15:00")) & (token["time_utc"] < _ny_time(d1, "09:00"))
    return token.loc[keep, ["symbol", "time_utc", "close"]]


def find_weekends(stock: pd.DataFrame, after: str, now: pd.Timestamp) -> list[tuple[str, str]]:
    """找出已經重新開盤的休市週末：(休市前最後交易日, 下個交易日)，含連假。"""
    days = sorted(stock["date"].unique())
    return [
        (d0, d1) for d0, d1 in zip(days, days[1:])
        if (pd.Timestamp(d1) - pd.Timestamp(d0)).days >= 3
        and d0 > after
        and now >= _ny_time(d1, "09:30")
    ]


def brief_row(ticker: str, d0: str, d1: str, stock: pd.DataFrame, token: pd.DataFrame | None) -> dict:
    s = stock[stock["ticker"] == ticker].set_index("date")
    row = {"ticker": ticker, "fri_date": d0, "mon_date": d1,
           "stock_fri_close": s["close"].get(d0, np.nan),
           "stock_mon_open": s["open"].get(d1, np.nan),
           "token_fri_close": np.nan, "token_mon_preopen": np.nan}
    if token is None:
        return row

    t_close = _ny_time(d0, "13:00" if d0 in config.EARLY_CLOSE_DATES else "16:00")
    t_open = _ny_time(d1, "09:30")
    bars = token[(token["time_utc"] >= t_close) & (token["time_utc"] + pd.Timedelta(hours=1) <= t_open)]
    fri, mon = _last_close_before(token, t_close), _last_close_before(token, t_open)
    if len(bars) >= MIN_WEEKEND_BARS and fri is not None and mon is not None:
        row["token_fri_close"], row["token_mon_preopen"] = fri, mon
    return row


def merge(old: pd.DataFrame, new: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """併入新資料：近期的週末用新值更新，較舊的只補空格；抓不到的新值不會蓋掉舊值。"""
    if old.empty:
        out = new
    else:
        old, new = old.set_index(KEY), new.set_index(KEY)
        age = (today - pd.to_datetime(new.index.get_level_values("mon_date"))).days
        recent = new[age <= REFRESH_DAYS]
        out = recent.combine_first(old).combine_first(new).reset_index()
    return out[KEY + VALUES].sort_values(["fri_date", "ticker"]).reset_index(drop=True)


def main():
    now = pd.Timestamp(datetime.now(timezone.utc))
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()
    start, end = (today - pd.Timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d")
    # 報告已經用掉的週末不重複列入快報
    report_last = pd.read_csv(config.OUTPUT_DIR / "weekend_table.csv")["fri_date"].max()

    stock = fetch_stock_with_retry(list(config.TICKERS), start, end)
    weekends = find_weekends(stock, report_last, now)
    if not weekends or (today - pd.Timestamp(weekends[-1][1])).days > MAX_AGE_DAYS:
        raise SystemExit("Yahoo Finance 沒有回傳最近一個週末的開盤資料，這次不更新")

    rows, failed, series = [], [], []
    for ticker, symbol in config.TICKERS.items():
        try:
            token = fetch_token_hourly(symbol, start, end)
            series.append(weekend_series(token, weekends))
        except Exception as e:  # 單一代幣失敗就留空，不影響其他檔
            print(f"  ⚠ {symbol} 抓取失敗：{e}")
            token = None
            failed.append(symbol)
        rows += [brief_row(ticker, d0, d1, stock, token) for d0, d1 in weekends]
    if len(failed) == len(config.TICKERS):
        raise SystemExit("GeckoTerminal 所有代幣都抓不到，這次不更新")

    new = pd.DataFrame(rows)
    new[VALUES] = new[VALUES].astype(float).round(4)
    old = pd.read_csv(BRIEF_CSV) if BRIEF_CSV.exists() else pd.DataFrame()
    out = merge(old, new, today)
    BRIEF_CSV.parent.mkdir(exist_ok=True)
    out.to_csv(BRIEF_CSV, index=False)

    if SERIES_CSV.exists():
        series.insert(0, pd.read_csv(SERIES_CSV, parse_dates=["time_utc"]))
    (pd.concat(series).drop_duplicates(["symbol", "time_utc"], keep="last")
        .sort_values(["symbol", "time_utc"]).round({"close": 4}).to_csv(SERIES_CSV, index=False))
    print(f"快報共 {out['fri_date'].nunique()} 個週末，最新 {weekends[-1][0]} → {weekends[-1][1]}")
    print(out[out["fri_date"] == weekends[-1][0]].to_string(index=False))


if __name__ == "__main__":
    main()
