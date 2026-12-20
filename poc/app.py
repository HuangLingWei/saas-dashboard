"""
PoC 網頁 Demo：代幣化美股週末動態估值

執行方式：
  1. 先跑過 python run_all.py（或 --demo），產生 data/ 與 output/
  2. streamlit run app.py
  3. 瀏覽器會自動打開 http://localhost:8501
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analysis
import config

st.set_page_config(page_title="代幣化美股週末動態估值", page_icon="📈", layout="wide")

MODEL_COLORS = {"凍結價格（傳統預言機）": "#9ca3af", "直接用代幣漲跌": "#f59e0b",
                "線性回歸": "#2563eb", "隨機森林": "#ea580c"}


# ------------------------------------------------------------------
# 載入資料與模型（只算一次）
# ------------------------------------------------------------------
@st.cache_data
def load_data():
    weekend = pd.read_csv(config.OUTPUT_DIR / "weekend_table.csv")
    token = pd.read_csv(config.DATA_DIR / "token_hourly.csv")
    token["time_utc"] = pd.to_datetime(token["time_utc"], utc=True)
    source = (config.DATA_DIR / "SOURCE.txt").read_text(encoding="utf-8").split()[0]
    return weekend, token, source


@st.cache_resource
def load_models(weekend: pd.DataFrame):
    train, test = analysis.split_by_time(weekend)
    lin, rf, resid_std = analysis.fit_models(train)
    return lin, rf, resid_std, train, test


def predict_all(row: dict, lin, rf) -> dict:
    """回傳四種方法預測的跳空幅度。"""
    x_lin = pd.DataFrame([[row["token_ret"]]], columns=["token_ret"])
    x_rf = pd.DataFrame([[row[f] for f in analysis.FEATURES]], columns=analysis.FEATURES)
    return {
        "凍結價格（傳統預言機）": 0.0,
        "直接用代幣漲跌": row["token_ret"],
        "線性回歸": float(lin.predict(x_lin)[0]),
        "隨機森林": float(rf.predict(x_rf)[0]),
    }


try:
    weekend, token, source = load_data()
except FileNotFoundError:
    st.error("找不到資料。請先在終端機執行 `python run_all.py`（或 `python run_all.py --demo`），再重新整理此頁。")
    st.stop()

lin, rf, resid_std, train, test = load_models(weekend)

# ------------------------------------------------------------------
# 頁首
# ------------------------------------------------------------------
st.title("📈 代幣化美股週末動態估值")
st.caption("美股週末休市時，用鏈上代幣價格與 AI 模型估算週一開盤價，取代「凍結在週五收盤價」的傳統做法。")

with st.sidebar:
    st.header("資料資訊")
    if source == "SIMULATED":
        st.warning("目前使用**模擬資料**，只用來展示流程，數字不代表研究結果。")
    else:
        st.success("目前使用**真實資料**")
    st.markdown(
        f"""
- 代幣價格：GeckoTerminal（Solana 鏈上 DEX）
- 美股／BTC：Yahoo Finance
- 股票：{', '.join(config.TICKERS)}
- 樣本：{len(weekend)} 筆（{weekend['fri_date'].nunique()} 個週末）
- 訓練集：{train['fri_date'].min()} ~ {train['fri_date'].max()}
- 測試集：{test['fri_date'].min()} ~ {test['fri_date'].max()}
"""
    )
    st.caption("本工具為課堂 PoC，不構成投資建議。")

tab1, tab2, tab3 = st.tabs(["① 週末案例回放", "② 即時試算＋抵押風險", "③ 整體驗證結果"])

# ------------------------------------------------------------------
# ① 週末案例回放
# ------------------------------------------------------------------
with tab1:
    st.subheader("選一個過去的週末，看代幣怎麼走、各方法預測得準不準")
    c1, c2 = st.columns([1, 2])
    ticker = c1.selectbox("股票", list(config.TICKERS), key="t1")
    w = weekend[weekend["ticker"] == ticker].copy()
    w["label"] = w.apply(
        lambda r: f"{r['fri_date']} → {r['mon_date']}（跳空 {r['stock_gap'] * 100:+.2f}%）"
        + ("　[測試集]" if r["fri_date"] >= test["fri_date"].min() else ""), axis=1)
    default_idx = int(w["stock_gap"].abs().values.argmax())
    label = c2.selectbox("週末（[測試集] = 模型訓練時沒看過）", w["label"].tolist(), index=default_idx)
    row = w[w["label"] == label].iloc[0]

    preds = predict_all(row, lin, rf)
    fri_close, mon_open = row["stock_fri_close"], row["stock_mon_open"]

    # 走勢圖
    t0 = pd.Timestamp(f"{row['fri_date']} 16:00", tz="America/New_York")
    t1 = pd.Timestamp(f"{row['mon_date']} 09:30", tz="America/New_York")
    tk = token[(token["symbol"] == row["symbol"])
               & (token["time_utc"] >= t0 - pd.Timedelta(hours=6))
               & (token["time_utc"] <= t1 + pd.Timedelta(hours=3))].copy()
    # 代幣價格換算成「相對週五收盤的股價」：去除代幣與股價的水準差（例如股利再投資）
    scale = fri_close / row["token_fri_close"]
    tk["adj"] = tk["close"] * scale
    tk["time_ny"] = tk["time_utc"].dt.tz_convert("America/New_York").dt.tz_localize(None)

    fig = go.Figure()
    fig.add_vrect(x0=t0.tz_localize(None), x1=t1.tz_localize(None), fillcolor="#fef3c7",
                  opacity=0.6, line_width=0, annotation_text="美股休市", annotation_position="top left")
    fig.add_trace(go.Scatter(x=tk["time_ny"], y=tk["adj"], name=f"{row['symbol']} 鏈上代幣",
                             line=dict(color="#2563eb", width=2)))
    fig.add_trace(go.Scatter(x=[t0.tz_localize(None)], y=[fri_close], mode="markers+text",
                             name="週五收盤", marker=dict(color="black", size=10),
                             text=[f"週五收盤 {fri_close:.2f}"], textposition="bottom right"))
    fig.add_trace(go.Scatter(x=[t1.tz_localize(None)], y=[mon_open], mode="markers+text",
                             name="週一實際開盤", marker=dict(color="#dc2626", size=12, symbol="star"),
                             text=[f"實際開盤 {mon_open:.2f}"], textposition="top left"))
    for name, gap in preds.items():
        fig.add_trace(go.Scatter(x=[t1.tz_localize(None)], y=[fri_close * (1 + gap)], mode="markers",
                                 name=f"預測：{name}",
                                 marker=dict(color=MODEL_COLORS[name], size=10, symbol="diamond")))
    fig.update_layout(height=430, margin=dict(t=30, b=10), yaxis_title="價格 (USD)",
                      legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

    # 預測比較表
    m1, m2, m3 = st.columns(3)
    m1.metric("美股實際跳空", f"{row['stock_gap'] * 100:+.2f}%")
    m2.metric("週末代幣漲跌", f"{row['token_ret'] * 100:+.2f}%")
    m3.metric("週末代幣成交金額", f"${np.expm1(row['log_volume']):,.0f}")

    tbl = pd.DataFrame([{
        "方法": n,
        "預測開盤價": round(fri_close * (1 + g), 2),
        "預測跳空 (%)": round(g * 100, 2),
        "誤差 (%)": round((g - row["stock_gap"]) * 100, 2),
    } for n, g in preds.items()])
    best = tbl["誤差 (%)"].abs().idxmin()
    st.dataframe(tbl.style.apply(lambda r: ["background-color: #dcfce7" if r.name == best else "" for _ in r],
                                 axis=1), hide_index=True, use_container_width=True)
    st.caption(f"綠色 = 這個週末誤差最小的方法：{tbl.loc[best, '方法']}")

# ------------------------------------------------------------------
# ② 即時試算＋抵押風險
# ------------------------------------------------------------------
with tab2:
    st.subheader("現在是週末：輸入代幣目前的漲跌，預測週一開盤價")
    left, right = st.columns(2)

    with left:
        st.markdown("**1. 市場輸入**")
        ticker2 = st.selectbox("股票", list(config.TICKERS), key="t2")
        last = weekend[weekend["ticker"] == ticker2].iloc[-1]
        fri = st.number_input("週五收盤價 (USD)", value=float(round(last["stock_mon_open"], 2)), step=1.0)
        tok_ret = st.slider("週末代幣目前漲跌 (%)", -15.0, 15.0, 3.0, 0.1) / 100
        btc_ret = st.slider("同期間比特幣漲跌 (%)", -15.0, 15.0, 0.0, 0.1) / 100
        with st.expander("進階特徵（隨機森林用）"):
            rng_pct = st.slider("週末代幣高低價區間 (%)", 0.0, 20.0,
                                float(round(weekend["token_range"].median() * 100, 1)), 0.1) / 100
            vol_usd = st.number_input("週末代幣成交金額 (USD)",
                                      value=float(round(np.expm1(weekend["log_volume"].median()), -2)), step=1000.0)

    feat = {"token_ret": tok_ret, "token_range": rng_pct, "log_volume": np.log1p(vol_usd), "btc_ret": btc_ret}
    p = predict_all(feat, lin, rf)
    pred_lin = fri * (1 + p["線性回歸"])
    lo, hi = fri * (1 + p["線性回歸"] - 1.96 * resid_std), fri * (1 + p["線性回歸"] + 1.96 * resid_std)

    with right:
        st.markdown("**2. 預測結果**")
        a, b = st.columns(2)
        a.metric("傳統預言機（凍結）", f"${fri:,.2f}", "0.00%", delta_color="off")
        b.metric("AI 預測週一開盤（線性回歸）", f"${pred_lin:,.2f}", f"{p['線性回歸'] * 100:+.2f}%")
        st.markdown(f"95% 預測區間：**${lo:,.2f} ~ ${hi:,.2f}**")
        st.caption(f"隨機森林預測：${fri * (1 + p['隨機森林']):,.2f}（{p['隨機森林'] * 100:+.2f}%）")

    st.divider()
    st.markdown("**3. 抵押風險檢查**：拿這檔代幣當 DeFi 抵押品借穩定幣，週一開盤會不會被清算？")
    c1, c2, c3 = st.columns(3)
    qty = c1.number_input("抵押代幣數量", value=10.0, step=1.0)
    debt = c2.number_input("借款金額 (USDC)", value=float(round(fri * 10 * 0.7, -1)), step=100.0)
    lt = c3.slider("清算門檻（Liquidation Threshold）", 0.5, 0.95, 0.8, 0.01)

    def health(price):  # 健康係數 < 1 會被清算
        return qty * price * lt / debt if debt > 0 else float("inf")

    hf_frozen, hf_pred, hf_lo = health(fri), health(pred_lin), health(lo)
    h1, h2, h3 = st.columns(3)
    h1.metric("健康係數：凍結價格看到的", f"{hf_frozen:.2f}")
    h2.metric("健康係數：AI 預測週一開盤", f"{hf_pred:.2f}", f"{hf_pred - hf_frozen:+.2f}")
    h3.metric("健康係數：最壞情境（區間下緣）", f"{hf_lo:.2f}", f"{hf_lo - hf_frozen:+.2f}")

    if hf_frozen >= 1 and hf_pred < 1:
        st.error("⚠ 凍結預言機顯示安全，但 AI 預測週一開盤後會跌破清算線。建議週末先補抵押品或還款。")
    elif hf_frozen >= 1 and hf_lo < 1:
        st.warning("⚠ 預測值仍安全，但最壞情境下會被清算，週末價格波動要留意。")
    elif hf_frozen < 1:
        st.error("目前已低於清算線。")
    else:
        st.success("即使在最壞情境下，週一開盤也不會被清算。")

# ------------------------------------------------------------------
# ③ 整體驗證結果
# ------------------------------------------------------------------
with tab3:
    st.subheader("驗證：在模型沒看過的測試集上，誰預測得最準？")

    rows = []
    for _, r in test.iterrows():
        for n, g in predict_all(r, lin, rf).items():
            rows.append({"方法": n, "誤差": g - r["stock_gap"], "方向對": np.sign(g) == np.sign(r["stock_gap"])})
    ev = pd.DataFrame(rows)
    res = ev.groupby("方法", sort=False).agg(MAE=("誤差", lambda e: e.abs().mean() * 100),
                                            方向正確率=("方向對", "mean")).reset_index()
    base = res.loc[res["方法"] == "凍結價格（傳統預言機）", "MAE"].iloc[0]
    res["MAE 比凍結基準改善 (%)"] = (base - res["MAE"]) / base * 100
    res.loc[res["方法"] == "凍結價格（傳統預言機）", "方向正確率"] = np.nan

    best = res.iloc[1:]["MAE"].idxmin()
    k1, k2, k3 = st.columns(3)
    k1.metric("凍結基準 MAE", f"{base:.2f}%")
    k2.metric(f"最佳方法 MAE（{res.loc[best, '方法']}）", f"{res.loc[best, 'MAE']:.2f}%")
    k3.metric("誤差改善", f"{res.loc[best, 'MAE 比凍結基準改善 (%)']:.1f}%")

    c1, c2 = st.columns(2)
    with c1:
        bar = go.Figure(go.Bar(x=res["MAE"], y=res["方法"], orientation="h",
                               marker_color=[MODEL_COLORS[m] for m in res["方法"]],
                               text=[f"{v:.2f}%" for v in res["MAE"]], textposition="outside"))
        bar.update_layout(title="預測誤差 MAE（越小越好）", height=360, margin=dict(t=40, l=10),
                          yaxis=dict(autorange="reversed"), xaxis_title="MAE (%)")
        st.plotly_chart(bar, use_container_width=True)
    with c2:
        sc = go.Figure()
        for t, g in weekend.groupby("ticker"):
            sc.add_trace(go.Scatter(x=g["token_ret"] * 100, y=g["stock_gap"] * 100, mode="markers", name=t,
                                    text=g["fri_date"], hovertemplate="%{text}<br>代幣 %{x:.2f}%<br>跳空 %{y:.2f}%"))
        lim = float(max(weekend["token_ret"].abs().max(), weekend["stock_gap"].abs().max()) * 110)
        sc.add_trace(go.Scatter(x=[-lim, lim], y=[-lim, lim], mode="lines", name="完全反映",
                                line=dict(dash="dash", color="gray")))
        sc.update_layout(title="週末代幣漲跌 vs 週一跳空（全部樣本）", height=360, margin=dict(t=40),
                         xaxis_title="週末代幣漲跌 (%)", yaxis_title="週一開盤跳空 (%)")
        st.plotly_chart(sc, use_container_width=True)

    stats = analysis.descriptive_stats(weekend)
    s1, s2, s3 = st.columns(3)
    s1.metric("跳空反映率（中位數）", f"{stats['跳空反映率中位數（|跳空|>0.5%）'] * 100:.0f}%",
              help="週末代幣漲跌 ÷ 週一跳空，只算 |跳空| > 0.5% 的週末。業界參考值：Binance Research 92%")
    s2.metric("方向一致率", f"{stats['方向一致率'] * 100:.0f}%")
    s3.metric("開盤時殘餘偏離（平均絕對值）", f"{stats['殘餘偏離平均絕對值(%)']:.2f}%")

    st.dataframe(res.round(2), hide_index=True, use_container_width=True)
