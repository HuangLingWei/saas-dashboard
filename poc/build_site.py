"""
把 PoC 的真實結果輸出成一個靜態網頁，寫到 repo 根目錄的 index.html（GitHub Pages 首頁）。
先跑 python run_all.py，再跑 python build_site.py。
"""
import json
from datetime import datetime, timezone

import pandas as pd

import config

OUT_DIR = config.BASE_DIR.parent  # repo 根目錄，GitHub Pages 直接發布

summary = json.loads((config.OUTPUT_DIR / "summary.json").read_text(encoding="utf-8").replace("NaN", "null"))
weekend = pd.read_csv(config.OUTPUT_DIR / "weekend_table.csv")
test = pd.read_csv(config.OUTPUT_DIR / "test_predictions.csv")
token = pd.read_csv(config.DATA_DIR / "token_hourly.csv", parse_dates=["time_utc"])
source = (config.DATA_DIR / "SOURCE.txt").read_text(encoding="utf-8").splitlines()[0].strip()

test_keys = set(zip(test["ticker"], test["fri_date"]))
rf_map = {(r.ticker, r.fri_date): r.pred_rf for r in test.itertuples()}

# 線性回歸係數（從 summary 字串解析：跳空 = a + b × 代幣漲跌）
lin_txt = summary["模型設定"]["線性回歸"]
a = float(lin_txt.split("=")[1].split("+")[0])
b = float(lin_txt.split("+")[1].split("×")[0])

cases = []
for r in weekend.sort_values(["fri_date", "ticker"]).itertuples():
    # 週五 15:00 到週一 9:00（美東），只畫開盤前的代幣走勢
    t0 = pd.Timestamp(f"{r.fri_date} 15:00", tz="America/New_York").tz_convert("UTC")
    t1 = pd.Timestamp(f"{r.mon_date} 09:00", tz="America/New_York").tz_convert("UTC")
    tk = token[(token["symbol"] == r.symbol) & (token["time_utc"] >= t0) & (token["time_utc"] < t1)]
    is_test = (r.ticker, r.fri_date) in test_keys
    cases.append({
        "ticker": r.ticker, "symbol": r.symbol, "fri": r.fri_date, "mon": r.mon_date,
        "test": is_test,
        "fri_close": round(r.stock_fri_close, 2), "mon_open": round(r.stock_mon_open, 2),
        "gap": round(r.stock_gap * 100, 3), "token_ret": round(r.token_ret * 100, 3),
        "pred": {
            "frozen": 0.0,
            "token": round(r.token_ret * 100, 3),
            "linear": round((a + b * r.token_ret) * 100, 3),
            "rf": round(rf_map[(r.ticker, r.fri_date)] * 100, 3) if is_test else None,
        },
        "series": [[t.strftime("%Y-%m-%dT%H:%MZ"), round(c, 3)] for t, c in zip(tk["time_utc"], tk["close"])],
    })

# 每週快報（weekly_brief.py 累積的真實資料）；模型係數沿用報告的線性回歸，不重新訓練
def num(v, digits):
    return None if pd.isna(v) else round(float(v), digits)


brief_csv = config.BASE_DIR / "weekly" / "weekly_brief.csv"
brief = []
if source == "REAL" and brief_csv.exists():
    for r in pd.read_csv(brief_csv).itertuples():
        token_ret = r.token_mon_preopen / r.token_fri_close - 1
        brief.append({
            "ticker": r.ticker, "fri": r.fri_date, "mon": r.mon_date,
            "fri_close": num(r.stock_fri_close, 2), "mon_open": num(r.stock_mon_open, 2),
            "gap": num((r.stock_mon_open / r.stock_fri_close - 1) * 100, 3),
            "token_ret": num(token_ret * 100, 3),
            "linear": num((a + b * token_ret) * 100, 3),
        })

data = {
    "source": source,
    "built": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    "period": f"{config.START_DATE} ~ {config.END_DATE}",
    "tickers": list(config.TICKERS),
    "stats": summary["描述統計"],
    "setup": summary["模型設定"],
    "models": summary["模型比較"],
    "cases": cases,
    "brief": brief,
}

html = (config.BASE_DIR / "site_template.html").read_text(encoding="utf-8")
html = html.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
(OUT_DIR / "index.html").write_text(html, encoding="utf-8")
print(f"已輸出 {OUT_DIR / 'index.html'}（{len(cases)} 個案例，資料性質 {source}）")
