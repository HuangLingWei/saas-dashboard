"""
步驟 3：畫圖（輸出到 output/ 資料夾，可直接貼進簡報）

  fig1_scatter.png      代幣週末漲跌 vs 美股週一跳空（核心發現）
  fig2_model_mae.png    各模型預測誤差比較（驗證指標）
  fig3_weekend_case.png 跳空最大的那個週末：代幣價格走勢範例
  fig4_residual.png     各股票週一開盤時的殘餘偏離分布
"""
import json

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config

matplotlib.use("Agg")
plt.rcParams["font.sans-serif"] = [
    "Microsoft JhengHei", "PingFang TC", "Heiti TC", "Noto Sans CJK TC", "Arial Unicode MS", "sans-serif"
]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150

COLORS = ["#2563eb", "#ea580c", "#16a34a", "#9333ea", "#dc2626", "#0891b2"]


def _source_tag():
    src = (config.DATA_DIR / "SOURCE.txt").read_text(encoding="utf-8").split()[0]
    return "（模擬資料）" if src == "SIMULATED" else ""


def fig_scatter(df):
    fig, ax = plt.subplots(figsize=(7, 6))
    for i, (t, g) in enumerate(df.groupby("ticker")):
        ax.scatter(g["token_ret"] * 100, g["stock_gap"] * 100, s=40, alpha=0.75,
                   color=COLORS[i % len(COLORS)], label=t)
    lim = max(df["token_ret"].abs().max(), df["stock_gap"].abs().max()) * 100 * 1.1
    ax.plot([-lim, lim], [-lim, lim], "--", color="gray", lw=1, label="完全反映（45° 線）")
    slope, b = np.polyfit(df["token_ret"], df["stock_gap"], 1)
    xs = np.array([-lim, lim])
    ax.plot(xs, slope * xs + b * 100, color="black", lw=1.5, label=f"回歸線（斜率 {slope:.2f}）")
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.axhline(0, color="#ddd", lw=0.8)
    ax.axvline(0, color="#ddd", lw=0.8)
    ax.set_xlabel("週末代幣漲跌幅 (%)")
    ax.set_ylabel("美股週一開盤跳空 (%)")
    ax.set_title(f"代幣週末價格能反映週一跳空嗎？{_source_tag()}")
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(config.OUTPUT_DIR / "fig1_scatter.png")
    plt.close(fig)


def fig_model_mae(res):
    fig, ax = plt.subplots(figsize=(7, 4))
    colors = ["#9ca3af", "#9ca3af", COLORS[0], COLORS[1]]
    bars = ax.barh(res["模型"], res["MAE(%)"], color=colors[:len(res)])
    for bar, v in zip(bars, res["MAE(%)"]):
        ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f" {v:.2f}%", va="center", fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("平均絕對誤差 MAE (%)，越小越好")
    ax.set_title(f"預測週一開盤跳空：各模型誤差（測試集）{_source_tag()}")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(config.OUTPUT_DIR / "fig2_model_mae.png")
    plt.close(fig)


def fig_weekend_case(df):
    token = pd.read_csv(config.DATA_DIR / "token_hourly.csv", parse_dates=["time_utc"])
    token["time_utc"] = pd.to_datetime(token["time_utc"], utc=True)
    row = df.loc[df["stock_gap"].abs().idxmax()]
    t0 = pd.Timestamp(f"{row['fri_date']} 16:00", tz="America/New_York")
    t1 = pd.Timestamp(f"{row['mon_date']} 09:30", tz="America/New_York")
    tk = token[(token["symbol"] == row["symbol"])
               & (token["time_utc"] >= t0 - pd.Timedelta(hours=8))
               & (token["time_utc"] <= t1 + pd.Timedelta(hours=4))].copy()
    tk["time_ny"] = tk["time_utc"].dt.tz_convert("America/New_York")

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(tk["time_ny"], tk["close"], color=COLORS[0], lw=1.6, label=f"{row['symbol']} 代幣（鏈上）")
    ax.axvspan(t0, t1, color="#fef3c7", alpha=0.7, label="美股休市")
    ax.scatter([t0], [row["stock_fri_close"]], color="black", zorder=5, s=50)
    ax.scatter([t1], [row["stock_mon_open"]], color=COLORS[4], zorder=5, s=50)
    ax.annotate(f"週五收盤 {row['stock_fri_close']:.2f}", (t0, row["stock_fri_close"]),
                textcoords="offset points", xytext=(-10, 10), ha="right", fontsize=9)
    ax.annotate(f"週一開盤 {row['stock_mon_open']:.2f}\n跳空 {row['stock_gap'] * 100:+.2f}%",
                (t1, row["stock_mon_open"]), textcoords="offset points", xytext=(10, -5), fontsize=9)
    ax.set_title(f"案例：{row['ticker']} 週末（{row['fri_date']} → {row['mon_date']}）{_source_tag()}")
    ax.set_ylabel("價格 (USD)")
    ax.legend(fontsize=8, loc="best")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(config.OUTPUT_DIR / "fig3_weekend_case.png")
    plt.close(fig)


def fig_residual(df):
    fig, ax = plt.subplots(figsize=(7, 4))
    tickers = list(df["ticker"].unique())
    data = [df.loc[df["ticker"] == t, "residual_dev"] * 100 for t in tickers]
    ax.boxplot(data, tick_labels=tickers, showfliers=True)
    ax.axhline(0, color="gray", lw=0.8, ls="--")
    ax.set_ylabel("代幣價格 / 開盤價 - 1 (%)")
    ax.set_title(f"週一開盤當下的殘餘偏離{_source_tag()}")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(config.OUTPUT_DIR / "fig4_residual.png")
    plt.close(fig)


def main():
    df = pd.read_csv(config.OUTPUT_DIR / "weekend_table.csv")
    res = pd.read_csv(config.OUTPUT_DIR / "model_results.csv")
    fig_scatter(df)
    fig_model_mae(res)
    fig_weekend_case(df)
    fig_residual(df)
    print(f"圖表已輸出到 {config.OUTPUT_DIR}")


if __name__ == "__main__":
    main()
