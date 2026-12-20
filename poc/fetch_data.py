"""
步驟 1：抓資料

資料來源（報告中請標示）：
  - 代幣價格：GeckoTerminal 公開 API，Solana 鏈上 DEX 交易池的每小時 K 線（鏈上真實交易資料）
  - 美股價格：Yahoo Finance（yfinance），每日開盤價與收盤價
  - 比特幣價格：Yahoo Finance，每小時價格（當作週末加密市場情緒的特徵）

用法：
  python fetch_data.py          抓真實資料
  python fetch_data.py --demo   產生模擬資料（沒網路或想先測試流程時用）
"""
import argparse
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

import config

GT_BASE = "https://api.geckoterminal.com/api/v2"
GT_HEADERS = {"Accept": "application/json;version=20230302"}
GT_SLEEP = 2.5  # 免費 API 每分鐘約 30 次，每次呼叫間隔 2.5 秒比較保險


# ------------------------------------------------------------------
# 代幣價格（GeckoTerminal）
# ------------------------------------------------------------------
def _gt_get(url, **kw):
    """GeckoTerminal 免費 API 有頻率限制；遇到 429 就等一下再重試。"""
    for attempt in range(6):
        r = requests.get(url, **kw)
        if r.status_code != 429:
            return r
        wait = 15 * (attempt + 1)
        print(f"    GeckoTerminal 限流（429），等 {wait} 秒後重試...")
        time.sleep(wait)
    return r


def find_pool(symbol: str) -> tuple[str, str]:
    """搜尋代幣在 Solana 上流動性最高的交易池，回傳 (池子地址, 代幣在池子的哪一邊 base/quote)。"""
    if symbol in config.POOL_OVERRIDES:
        addr = config.POOL_OVERRIDES[symbol]
        r = _gt_get(f"{GT_BASE}/networks/solana/pools/{addr}", headers=GT_HEADERS, timeout=30)
        r.raise_for_status()
        name = r.json()["data"]["attributes"]["name"]
        side = "base" if name.split(" / ")[0].strip() == symbol else "quote"
        return addr, side

    r = _gt_get(
        f"{GT_BASE}/search/pools",
        params={"query": symbol, "network": "solana"},
        headers=GT_HEADERS,
        timeout=30,
    )
    r.raise_for_status()
    pools = r.json().get("data", [])

    candidates = []
    for p in pools:
        attr = p["attributes"]
        parts = [s.strip() for s in attr["name"].split(" / ")]
        if symbol not in parts:  # 名稱要完全符合，避免抓到山寨幣
            continue
        side = "base" if parts[0] == symbol else "quote"
        candidates.append((float(attr.get("reserve_in_usd") or 0), attr["address"], side, attr["name"]))

    if not candidates:
        raise RuntimeError(f"找不到 {symbol} 的交易池，請在 config.POOL_OVERRIDES 手動填入池子地址")

    candidates.sort(reverse=True)
    liq, addr, side, name = candidates[0]
    print(f"  {symbol}: 使用交易池 {name}（流動性約 ${liq:,.0f}）{addr}")
    return addr, side


def fetch_token_hourly(symbol: str, start: str, end: str) -> pd.DataFrame:
    """抓某代幣在期間內的每小時 K 線（往回翻頁直到涵蓋起始日）。"""
    addr, side = find_pool(symbol)
    time.sleep(GT_SLEEP)

    start_ts = int(pd.Timestamp(start, tz="UTC").timestamp())
    before_ts = int(pd.Timestamp(end, tz="UTC").timestamp()) + 3 * 86400
    rows = []

    while True:
        r = _gt_get(
            f"{GT_BASE}/networks/solana/pools/{addr}/ohlcv/hour",
            params={
                "aggregate": 1,
                "limit": 1000,
                "before_timestamp": before_ts,
                "currency": "usd",
                "token": side,
            },
            headers=GT_HEADERS,
            timeout=30,
        )
        r.raise_for_status()
        batch = r.json()["data"]["attributes"]["ohlcv_list"]
        if not batch:
            break
        rows.extend(batch)
        oldest = min(b[0] for b in batch)
        print(f"    {symbol}: 已抓 {len(rows)} 筆，最早到 {pd.to_datetime(oldest, unit='s')}", flush=True)
        if oldest <= start_ts or oldest >= before_ts:
            break
        before_ts = oldest
        time.sleep(GT_SLEEP)

    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume_usd"])
    df = df.drop_duplicates("ts").sort_values("ts")
    df["time_utc"] = pd.to_datetime(df["ts"], unit="s", utc=True)
    df = df[df["ts"] >= start_ts].drop(columns="ts")
    df.insert(0, "symbol", symbol)
    return df.reset_index(drop=True)


# ------------------------------------------------------------------
# 美股與比特幣價格（yfinance）
# ------------------------------------------------------------------
def fetch_stock_daily(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    import yfinance as yf

    end_plus = (pd.Timestamp(end) + pd.Timedelta(days=5)).strftime("%Y-%m-%d")
    raw = yf.download(tickers, start=start, end=end_plus, interval="1d",
                      auto_adjust=False, group_by="ticker", progress=False)
    out = []
    for t in tickers:
        d = raw[t][["Open", "Close"]].dropna().reset_index()
        d.columns = ["date", "open", "close"]
        d["ticker"] = t
        out.append(d)
    df = pd.concat(out)
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df[["ticker", "date", "open", "close"]].reset_index(drop=True)


def fetch_btc_hourly(start: str, end: str) -> pd.DataFrame:
    import yfinance as yf

    end_plus = (pd.Timestamp(end) + pd.Timedelta(days=5)).strftime("%Y-%m-%d")
    raw = yf.download("BTC-USD", start=start, end=end_plus, interval="1h",
                      auto_adjust=False, progress=False)
    close = raw["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    df = close.dropna().reset_index()
    df.columns = ["time_utc", "close"]
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    return df


# ------------------------------------------------------------------
# 模擬資料（--demo）
# ------------------------------------------------------------------
def make_demo_data(start: str, end: str):
    """
    產生「看起來像真的」的模擬資料，用來測試整個流程。
    模擬假設：週末會有新資訊，代幣價格反映約 90% 的資訊，再加上雜訊。
    ※ 報告中不能把模擬結果當成研究發現。
    """
    rng = np.random.default_rng(config.RANDOM_SEED)
    hours = pd.date_range(start, pd.Timestamp(end) + pd.Timedelta(days=4), freq="h", tz="UTC")
    days = pd.bdate_range(start, pd.Timestamp(end) + pd.Timedelta(days=4))
    base_price = {"TSLA": 420, "NVDA": 185, "AAPL": 245, "SPY": 680, "COIN": 330}
    vol = {"TSLA": 0.035, "NVDA": 0.028, "AAPL": 0.015, "SPY": 0.009, "COIN": 0.045}

    btc = 100000 * np.exp(np.cumsum(rng.normal(0, 0.004, len(hours))))
    btc_df = pd.DataFrame({"time_utc": hours, "close": btc})
    btc_ret_h = np.diff(np.log(btc), prepend=np.log(btc[0]))

    stock_rows, token_rows = [], []
    for ticker, symbol in config.TICKERS.items():
        # 「真實價值」的每小時路徑：自身波動 + 一點比特幣連動
        h_vol = vol[ticker] / np.sqrt(24)
        beta_btc = 0.3 if ticker == "COIN" else 0.08
        fair_log = np.log(base_price[ticker]) + np.cumsum(rng.normal(0, h_vol, len(hours)) + beta_btc * btc_ret_h)
        fair = pd.Series(np.exp(fair_log), index=hours)

        # 美股：開盤價 = 9:30 的真實價值 + 開盤雜訊，收盤價 = 16:00 的真實價值
        for d in days:
            ny_open = pd.Timestamp(f"{d.date()} 09:30", tz="America/New_York").tz_convert("UTC").floor("h")
            ny_close = pd.Timestamp(f"{d.date()} 16:00", tz="America/New_York").tz_convert("UTC").floor("h")
            if ny_close not in fair.index:
                continue
            o = fair[ny_open] * np.exp(rng.normal(0, 0.002))
            c = fair[ny_close]
            stock_rows.append((ticker, d.strftime("%Y-%m-%d"), o, c))

        # 代幣：休市時只反映約 90% 的資訊變動 + 流動性雜訊
        is_open = np.array([
            (t.tz_convert("America/New_York").weekday() < 5)
            and (9.5 <= t.tz_convert("America/New_York").hour + t.minute / 60 < 16)
            for t in hours
        ])
        token = np.empty(len(hours))
        token[0] = fair.iloc[0]
        for i in range(1, len(hours)):
            step = np.log(fair.iloc[i] / fair.iloc[i - 1])
            if is_open[i]:
                # 開盤時套利把代幣拉回真實價值
                token[i] = fair.iloc[i] * np.exp(rng.normal(0, 0.0008))
            else:
                token[i] = token[i - 1] * np.exp(0.9 * step + rng.normal(0, 0.0015))
        vol_usd = np.where(is_open, rng.lognormal(10, 1, len(hours)), rng.lognormal(8, 1.2, len(hours)))
        token_rows.append(pd.DataFrame({
            "symbol": symbol, "time_utc": hours,
            "open": token, "high": token * 1.002, "low": token * 0.998, "close": token,
            "volume_usd": vol_usd,
        }))

    stock_df = pd.DataFrame(stock_rows, columns=["ticker", "date", "open", "close"])
    token_df = pd.concat(token_rows, ignore_index=True)
    return token_df, stock_df, btc_df


# ------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="產生模擬資料")
    args = parser.parse_args()

    if args.demo:
        print("產生模擬資料（DEMO 模式）...")
        token_df, stock_df, btc_df = make_demo_data(config.START_DATE, config.END_DATE)
        source = "SIMULATED"
    else:
        print("抓代幣每小時價格（GeckoTerminal）...")
        parts = []
        for sym in config.TICKERS.values():
            cache = config.DATA_DIR / f"_cache_{sym}.csv"
            if cache.exists():
                print(f"  {sym}: 使用已存的快取 {cache.name}", flush=True)
                part = pd.read_csv(cache, parse_dates=["time_utc"])
            else:
                part = fetch_token_hourly(sym, config.START_DATE, config.END_DATE)
                part.to_csv(cache, index=False)
            parts.append(part)
        token_df = pd.concat(parts, ignore_index=True)
        print("抓美股每日價格（Yahoo Finance）...")
        stock_df = fetch_stock_daily(list(config.TICKERS), config.START_DATE, config.END_DATE)
        print("抓比特幣每小時價格（Yahoo Finance）...")
        btc_df = fetch_btc_hourly(config.START_DATE, config.END_DATE)
        source = "REAL"

    token_df.to_csv(config.DATA_DIR / "token_hourly.csv", index=False)
    stock_df.to_csv(config.DATA_DIR / "stock_daily.csv", index=False)
    btc_df.to_csv(config.DATA_DIR / "btc_hourly.csv", index=False)
    (config.DATA_DIR / "SOURCE.txt").write_text(
        f"{source}\nfetched_at={datetime.now(timezone.utc).isoformat()}\n", encoding="utf-8"
    )
    print(f"完成：代幣 {len(token_df)} 筆、美股 {len(stock_df)} 筆、BTC {len(btc_df)} 筆 → {config.DATA_DIR}")


if __name__ == "__main__":
    main()
