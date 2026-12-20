# 代幣化美股週末價格偏離：AI 週末動態估值

2026 區塊鏈應用設計 期末專題。美股週末休市，但鏈上的代幣化美股（xStocks 等）24/7 交易；本專題用代幣的週末價格，估計美股週一開盤的跳空，對應老師參考題型「題目十五：AI 驅動 RWA 動態估值與風險評級系統」。

**成果網頁：https://huanglingwei.github.io/saas-dashboard/**

## 主要結果（真實資料）

資料期間 2026-07-01 ~ 2026-12-18，TSLA、NVDA、AAPL、SPY、COIN 五檔，共 24 個週末、110 筆樣本。測試集（2026-10-23 ~ 2026-12-11，40 筆）預測週一開盤跳空的誤差：

| 方法 | MAE | 方向正確率 |
|---|---|---|
| 凍結在週五收盤價（現行預言機做法） | 3.03% | – |
| 直接用代幣週末漲跌 | **0.69%** | 97.5% |
| 線性回歸 | 0.94% | 95.0% |
| 隨機森林 | 1.97% | 95.0% |

完整數字見 [`poc/output/summary.json`](poc/output/summary.json) 與 [`poc/output/model_results.csv`](poc/output/model_results.csv)。

## Repo 內容

| 位置 | 內容 |
|---|---|
| `index.html` | 成果網頁首頁（GitHub Pages），資料由 `poc/build_site.py` 產生並內嵌在頁面裡 |
| `poc/` | PoC 程式、真實資料（`data/`）、分析結果與圖表（`output/`）、Streamlit DEMO（`app.py`），說明見 [`poc/README.md`](poc/README.md) |
| `dashboard.html` | Nimbus SaaS 後台版面示範（**模擬資料**，與專題結果無關） |
| `build-src/` | `dashboard.html` 的建置原始碼 |
| `preview-*.png` | `dashboard.html` 的預覽圖 |

## 自己重跑

需要 Python 3.10 以上。

```bash
cd poc
pip install -r requirements.txt
python run_all.py --demo   # 先用模擬資料確認流程能跑（不需網路）
python run_all.py          # 抓真實資料、分析、畫圖
python build_site.py       # 更新根目錄的 index.html
streamlit run app.py       # 開 Streamlit DEMO（含抵押品清算風險拉桿）
```

## 資料來源

| 資料 | 來源 | 性質 |
|---|---|---|
| 代幣價格 | GeckoTerminal API，Solana 鏈上 DEX 交易池每小時 K 線 | 公開鏈上真實交易 |
| 美股價格 | Yahoo Finance（yfinance）每日開盤／收盤 | 公開市場資料 |
| 比特幣價格 | Yahoo Finance 每小時價格 | 公開市場資料 |
| `--demo` 模式、`dashboard.html` | 程式產生 | **模擬資料，不能當研究結果** |

本專題為課堂報告，不構成投資建議。
