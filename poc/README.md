# 代幣化美股週末價格偏離：AI 動態估值 PoC

區塊鏈應用設計 期末專題，是 [tokenized-stock-weekend](../README.md) repo 的 `poc/` 資料夾。對應老師參考題型「題目十五：AI 驅動 RWA 動態估值與風險評級系統」。

## 安裝

```bash
pip install -r requirements.txt
```

## 執行

```bash
python run_all.py --demo   # 先用模擬資料確認流程能跑（不需網路）
python run_all.py          # 抓真實資料並分析
```

也可以分步驟執行：`python fetch_data.py` → `python analysis.py` → `python plots.py`

## 檔案說明

| 檔案 | 用途 |
|---|---|
| `config.py` | 股票清單、分析期間、提早收盤日（只要改這裡） |
| `fetch_data.py` | 抓代幣（GeckoTerminal）、美股與 BTC（Yahoo Finance）價格 |
| `analysis.py` | 整理每個週末的樣本、描述統計、訓練與比較模型 |
| `plots.py` | 輸出 4 張簡報用圖表 |
| `run_all.py` | 一鍵執行全部 |
| `build_site.py` + `site_template.html` | 把結果輸出成 repo 根目錄的 `index.html`（成果網頁） |
| `weekly_brief.py` | 每週偏離快報：抓最新週末，累積到 `weekly/weekly_brief.csv`（不影響報告數字） |
| `app.py` | Streamlit DEMO：`streamlit run app.py` |

## 輸出（output/ 資料夾）

- `weekend_table.csv`：每檔股票 × 每個週末的完整資料
- `model_results.csv`：各模型在測試集的 MAE、RMSE、方向正確率
- `summary.json`：描述統計 + 模型設定 + 模型比較（報告數字從這裡抄）
- `fig1_scatter.png` ~ `fig4_residual.png`：簡報圖表

## 資料來源與性質（報告必須標示）

| 資料 | 來源 | 性質 |
|---|---|---|
| 代幣價格 | GeckoTerminal API，Solana 鏈上 DEX 交易池每小時 K 線 | 公開鏈上真實交易 |
| 美股價格 | Yahoo Finance（yfinance）每日開盤／收盤 | 公開市場資料 |
| 比特幣價格 | Yahoo Finance 每小時價格 | 公開市場資料 |
| `--demo` 模式 | 程式產生 | **模擬資料，不能當研究結果** |

`data/SOURCE.txt` 會記錄這次跑的是 REAL 還是 SIMULATED；圖表標題在模擬模式下會自動加上「（模擬資料）」。

## 已知限制

- 代幣價格用每小時 K 線，「週一開盤前價格」取的是 9:30 前最後一根完整 K 線（約 8:00–9:00 美東）。
- GeckoTerminal 免費 API 的歷史資料長度有限；抓不到太久以前的資料時，把 `START_DATE` 往後調。
- 部分代幣會把股利再投資，代幣價格和股價的「水準」會慢慢拉開，所以分析一律用「週末漲跌幅」而不是價格水準；殘餘偏離指標會受這點小幅影響。
- 搜尋交易池若抓錯，到 GeckoTerminal 網站查正確的池子地址，填進 `config.POOL_OVERRIDES`。
- 提早收盤日要依 NYSE 官方行事曆自行確認。

## 每週自動更新

`.github/workflows/weekly-brief.yml` 每週一、週二 15:17 UTC（台北 23:17，美股開盤後）執行 `weekly_brief.py` 和 `build_site.py`，資料有變才提交並更新網站。週二那次用來補週一休市或沒抓到的情況。要馬上更新：GitHub 的 Actions 分頁 → 每週偏離快報 → Run workflow。
