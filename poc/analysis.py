"""
步驟 2：整理週末資料 + 回歸模型

每一筆樣本 = 一檔股票 × 一個休市週末
  - 週五收盤（美東 16:00）→ 下個交易日開盤（美東 09:30）
  - 包含連假（例如週一休市，就到週二開盤）

要預測的 y：
  stock_gap = 週一開盤價 / 週五收盤價 - 1        （美股實際跳空）

特徵 X：
  token_ret   = 週末代幣漲跌幅（週五收盤 → 週一開盤前）
  token_range = 週末代幣最高/最低價的區間（波動程度）
  log_volume  = 週末代幣成交金額（取 log，代表流動性）
  btc_ret     = 同期間比特幣漲跌幅（加密市場情緒）

比較的模型：
  1. 基準：凍結價格     → 預測跳空 = 0（等於傳統預言機週末凍結在週五收盤價）
  2. 基準：代幣直接當答案 → 預測跳空 = token_ret
  3. 線性回歸（只用 token_ret）
  4. 隨機森林（用全部特徵）
"""
import json

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression

import config

FEATURES = ["token_ret", "token_range", "log_volume", "btc_ret"]


def _ny_time(date_str: str, hhmm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{date_str} {hhmm}", tz="America/New_York").tz_convert("UTC")


def _last_close_before(df: pd.DataFrame, t: pd.Timestamp, bar_hours: float = 1.0):
    """取「在時間 t 之前已經收完」的最後一根 K 線收盤價。"""
    done = df[df["time_utc"] + pd.Timedelta(hours=bar_hours) <= t]
    return None if done.empty else float(done["close"].iloc[-1])


def build_weekend_table() -> pd.DataFrame:
    token = pd.read_csv(config.DATA_DIR / "token_hourly.csv", parse_dates=["time_utc"])
    stock = pd.read_csv(config.DATA_DIR / "stock_daily.csv")
    btc = pd.read_csv(config.DATA_DIR / "btc_hourly.csv", parse_dates=["time_utc"])
    token["time_utc"] = pd.to_datetime(token["time_utc"], utc=True)
    btc["time_utc"] = pd.to_datetime(btc["time_utc"], utc=True)

    rows = []
    for ticker, symbol in config.TICKERS.items():
        s = stock[stock["ticker"] == ticker].sort_values("date").reset_index(drop=True)
        tk = token[token["symbol"] == symbol].sort_values("time_utc")
        if s.empty or tk.empty:
            print(f"  ⚠ {ticker} 缺資料，略過")
            continue

        for i in range(len(s) - 1):
            d0, d1 = s.loc[i, "date"], s.loc[i + 1, "date"]
            gap_days = (pd.Timestamp(d1) - pd.Timestamp(d0)).days
            if gap_days < 3:  # 只看週末（含連假）
                continue
            if d0 < config.START_DATE or d0 > config.END_DATE:
                continue

            close_hhmm = "13:00" if d0 in config.EARLY_CLOSE_DATES else "16:00"
            t_close = _ny_time(d0, close_hhmm)
            t_open = _ny_time(d1, "09:30")

            tok_fri = _last_close_before(tk, t_close)
            tok_mon = _last_close_before(tk, t_open)
            btc_fri = _last_close_before(btc, t_close)
            btc_mon = _last_close_before(btc, t_open)
            if None in (tok_fri, tok_mon, btc_fri, btc_mon):
                continue

            wk = tk[(tk["time_utc"] >= t_close) & (tk["time_utc"] + pd.Timedelta(hours=1) <= t_open)]
            if len(wk) < 10:  # 週末交易太少，資料不可信
                continue

            fri_close, mon_open = s.loc[i, "close"], s.loc[i + 1, "open"]
            rows.append({
                "ticker": ticker,
                "symbol": symbol,
                "fri_date": d0,
                "mon_date": d1,
                "stock_fri_close": fri_close,
                "stock_mon_open": mon_open,
                "token_fri_close": tok_fri,
                "token_mon_preopen": tok_mon,
                "stock_gap": mon_open / fri_close - 1,
                "token_ret": tok_mon / tok_fri - 1,
                "token_range": wk["high"].max() / wk["low"].min() - 1,
                "log_volume": np.log1p(wk["volume_usd"].sum()),
                "btc_ret": btc_mon / btc_fri - 1,
                # 週一開盤當下，代幣價格和股票開盤價還差多少（殘餘偏離）
                "residual_dev": tok_mon / mon_open - 1,
            })

    df = pd.DataFrame(rows).sort_values(["fri_date", "ticker"]).reset_index(drop=True)
    df.to_csv(config.OUTPUT_DIR / "weekend_table.csv", index=False, encoding="utf-8-sig")
    return df


def descriptive_stats(df: pd.DataFrame) -> dict:
    """描述統計：代幣週末價格反映了幾成的週一跳空。"""
    # 跳空太小時比例會爆掉，只用 |跳空| > 0.5% 的週末算反映率
    big = df[df["stock_gap"].abs() > 0.005]
    capture = (big["token_ret"] / big["stock_gap"]).median()
    slope = np.polyfit(df["token_ret"], df["stock_gap"], 1)[0]
    direction = (np.sign(df["token_ret"]) == np.sign(df["stock_gap"])).mean()
    return {
        "樣本數（股票×週末）": int(len(df)),
        "週末數": int(df["fri_date"].nunique()),
        "跳空反映率中位數（|跳空|>0.5%）": round(float(capture), 3),
        "代幣漲跌對跳空的回歸斜率": round(float(slope), 3),
        "方向一致率": round(float(direction), 3),
        "殘餘偏離平均絕對值(%)": round(float(df["residual_dev"].abs().mean() * 100), 3),
    }


def split_by_time(df: pd.DataFrame):
    """依時間切分，避免用未來資料預測過去。"""
    weekends = sorted(df["fri_date"].unique())
    cut = weekends[int(len(weekends) * (1 - config.TEST_RATIO))]
    return df[df["fri_date"] < cut], df[df["fri_date"] >= cut].copy()


def fit_models(train: pd.DataFrame):
    """訓練線性回歸與隨機森林，另外回傳線性回歸殘差標準差（用來算預測區間）。"""
    y = train["stock_gap"]
    lin = LinearRegression().fit(train[["token_ret"]], y)
    rf = RandomForestRegressor(n_estimators=300, max_depth=4, min_samples_leaf=3,
                               random_state=config.RANDOM_SEED).fit(train[FEATURES], y)
    resid_std = float(np.std(y - lin.predict(train[["token_ret"]]), ddof=1))
    return lin, rf, resid_std


def run_models(df: pd.DataFrame):
    train, test = split_by_time(df)
    y_te = test["stock_gap"]
    lin, rf, _ = fit_models(train)

    test["pred_frozen"] = 0.0
    test["pred_token"] = test["token_ret"]
    test["pred_linear"] = lin.predict(test[["token_ret"]])
    test["pred_rf"] = rf.predict(test[FEATURES])

    names = {
        "pred_frozen": "基準：凍結在週五收盤價",
        "pred_token": "基準：直接用代幣漲跌",
        "pred_linear": "線性回歸",
        "pred_rf": "隨機森林",
    }
    results = []
    for col, name in names.items():
        err = test[col] - y_te
        results.append({
            "模型": name,
            "MAE(%)": round(float(err.abs().mean() * 100), 3),
            "RMSE(%)": round(float(np.sqrt((err ** 2).mean()) * 100), 3),
            "方向正確率": (round(float((np.sign(test[col]) == np.sign(y_te)).mean()), 3)
                         if col != "pred_frozen" else None),
        })
    res = pd.DataFrame(results)
    base = res.loc[0, "MAE(%)"]
    res["MAE 比凍結基準改善(%)"] = ((base - res["MAE(%)"]) / base * 100).round(1)

    model_info = {
        "訓練集": f"{train['fri_date'].min()} ~ {train['fri_date'].max()}（{len(train)} 筆）",
        "測試集": f"{test['fri_date'].min()} ~ {test['fri_date'].max()}（{len(test)} 筆）",
        "線性回歸": f"跳空 = {lin.intercept_:.5f} + {lin.coef_[0]:.3f} × 代幣漲跌",
        "隨機森林特徵重要度": {f: round(float(v), 3) for f, v in zip(FEATURES, rf.feature_importances_)},
    }
    test.to_csv(config.OUTPUT_DIR / "test_predictions.csv", index=False, encoding="utf-8-sig")
    res.to_csv(config.OUTPUT_DIR / "model_results.csv", index=False, encoding="utf-8-sig")
    return res, model_info, test


def main():
    df = build_weekend_table()
    if len(df) < 20:
        raise SystemExit(f"樣本只有 {len(df)} 筆，太少了，請拉長期間或增加股票")

    stats = descriptive_stats(df)
    res, info, _ = run_models(df)
    source = (config.DATA_DIR / "SOURCE.txt").read_text(encoding="utf-8").split()[0]

    summary = {"資料性質": source, "描述統計": stats, "模型設定": info,
               "模型比較": res.to_dict(orient="records")}
    (config.OUTPUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n===== 資料性質：{source} =====")
    print("\n[描述統計]")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print("\n[模型設定]")
    for k, v in info.items():
        print(f"  {k}: {v}")
    print("\n[測試集模型比較]")
    print(res.to_string(index=False))


if __name__ == "__main__":
    main()
