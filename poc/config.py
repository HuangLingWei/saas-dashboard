"""
專題設定檔：要分析哪些股票、哪段期間、資料存放位置。
只要改這個檔案，其他程式不用動。
"""
from pathlib import Path

# ---- 分析標的 ----
# key = 美股代號（yfinance 用），value = xStocks 在 Solana 上的代幣代號
TICKERS = {
    "TSLA": "TSLAx",
    "NVDA": "NVDAx",
    "AAPL": "AAPLx",
    "SPY": "SPYx",
    "COIN": "COINx",
}

# 如果自動搜尋找不到交易池，或找到的池子不對，
# 可以到 https://www.geckoterminal.com/solana/pools 手動查池子地址填在這裡
# 例："TSLAx": "池子地址"
POOL_OVERRIDES = {}

# ---- 分析期間（美東日期）----
START_DATE = "2026-07-01"
END_DATE = "2026-12-18"

# ---- 美股提早收盤日（13:00 收盤）----
# 請依 NYSE 官方行事曆確認：https://www.nyse.com/markets/hours-calendars
EARLY_CLOSE_DATES = {"2026-11-27", "2026-12-24"}

# ---- 路徑 ----
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# ---- 模型設定 ----
TEST_RATIO = 0.3      # 依時間切分：最後 30% 的週末當測試集
RANDOM_SEED = 42
