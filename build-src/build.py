"""把 src/dashboard.src.html 組成單一、自足的 dist/dashboard.html。
- 只內嵌頁面實際用到的 Master UI 元件 CSS（從 @master/ui 的 standalone.css 依元件區塊挑選）
- 導覽、KPI、表格、服務狀態都在建置時先算好寫進 HTML，首屏不等 JS
- 所有數字都是模擬示範資料（固定亂數種子）
"""
import datetime, json, math, random, re, sys
sys.path.insert(0, '/tmp/build')
from split import blocks

UI = '/tmp/mui/ui/package'
SRC = '/tmp/build/src/dashboard.src.html'
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/build/dist/dashboard.html'

rng = random.Random(20261219)

# ---------- 模擬資料 ----------
def series(n, base, growth, noise):
    out, v = [], base
    for i in range(n):
        v = v * (1 + growth) + rng.uniform(-noise, noise) * base
        weekly = 1 - 0.18 * (i % 7 in (5, 6))  # 週末較低
        out.append(round(max(v * weekly, base * .3)))
    return out

RANGES = {}
for days, label in ((7, '7 天'), (30, '30 天'), (90, '90 天')):
    cur = series(days, 182000, .004, .06)
    prev = series(days, 176000, .003, .05)
    RANGES[days] = {'cur': cur, 'prev': prev}

KPI = {
    7:  [('MRR', 'NT$ 4.82M', '+1.9%', True), ('活躍客戶', '1,284', '+0.8%', True), ('流失率', '1.1%', '−0.2 pt', True), ('ARPU', 'NT$ 3,754', '+1.1%', True)],
    30: [('MRR', 'NT$ 4.82M', '+8.4%', True), ('活躍客戶', '1,284', '+5.2%', True), ('流失率', '2.3%', '+0.4 pt', False), ('ARPU', 'NT$ 3,754', '+3.0%', True)],
    90: [('MRR', 'NT$ 4.82M', '+21.7%', True), ('活躍客戶', '1,284', '+14.9%', True), ('流失率', '2.1%', '−0.6 pt', True), ('ARPU', 'NT$ 3,754', '+5.9%', True)],
}
# 流失率下降是好事：good 決定顏色，up 決定箭頭方向
def kpi_dir(delta):
    return not delta.startswith('−')

SPARK = {d: [series(12, 100, .01 * (1 if good else -1), .05) for (_, _, _, good) in KPI[d]] for d in KPI}

NAMES = ['Acme Corp', '藍海物流', 'Pixel Forge', '晨星教育', 'Northwind', '綠島餐飲', 'Lumen Labs', '和信會計', 'Orbit Health',
         '青田設計', 'Kite Analytics', '大同精密', 'Sora Studio', '星河旅遊', 'Vertex AI']
PLANS = [('Starter', 'category-indigo', 990), ('Growth', 'category-teal', 4900), ('Business', 'category-amber', 12900), ('Enterprise', 'category-crimson', 48000)]
STAT = [('使用中', 'badge-success'), ('試用中', 'badge-info'), ('付款逾期', 'badge-warning'), ('已取消', 'badge-danger')]
ROWS = []
for i, n in enumerate(NAMES):
    plan = rng.choices(PLANS, weights=(5, 4, 2, 1))[0]
    st = rng.choices(STAT, weights=(8, 2, 1, .6))[0]
    seats = rng.randint(1, 12)
    mrr = 0 if st[0] == '已取消' else plan[2] * (seats if plan[0] != 'Enterprise' else 1)
    since = f'2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}'
    ROWS.append({'name': n, 'plan': plan[0], 'pc': plan[1], 'st': st[0], 'sc': st[1], 'mrr': mrr, 'since': since})
ROWS.sort(key=lambda r: -r['mrr'])

SERVICES = [('API', 99.98), ('控制台', 99.95), ('Webhook', 99.71)]

# ---------- HTML 片段 ----------
def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def ico(name, w='1.25'):
    return f'<svg class="icon" fill="none" stroke="currentColor" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="#i-{name}"/></svg>'

def nav(label):
    items = [('home', '總覽', True, None), ('users', '客戶', False, '1,284'), ('card', '訂閱與帳單', False, None)]
    h = [f'<nav class="nav" aria-label="{label}">']
    for icon, t, cur, end in items:
        h.append(f'<a class="nav-item" href="#"{" aria-current=\"page\"" if cur else ""}>{ico(icon)}{t}{f"<span class=\"nav-end\">{end}</span>" if end else ""}</a>')
    h.append(f'<details class="nav-group" open><summary class="nav-item nav-toggle">{ico("chart")}分析報表<svg class="icon nav-chevron" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="#i-chev"/></svg></summary>'
             '<div class="nav-sub"><a class="nav-item" href="#">營收</a><a class="nav-item" href="#">留存與流失</a><a class="nav-item" href="#">漏斗</a></div></details>')
    h.append(f'<a class="nav-item" href="#">{ico("team")}團隊成員</a><a class="nav-item" href="#">{ico("gear")}設定</a></nav>')
    return ''.join(h)

def spark_path(vals):
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    pts = [(i * 100 / (len(vals) - 1), 100 - (v - lo) / span * 100) for i, v in enumerate(vals)]
    return 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in pts), pts[-1]

def kpi_html(d):
    out = []
    for i, (label, val, delta, good) in enumerate(KPI[d]):
        up = kpi_dir(delta)
        path, (lx, ly) = spark_path(SPARK[d][i])
        tone = 'sparkline-success' if good else 'sparkline-danger'
        word = '上升' if up else '下降'
        out.append(
            f'<article class="card kpi"><div class="stat"><p class="stat-label">{label}</p><div class="stat-row">'
            f'<p class="stat-value">{val}</p><p class="stat-delta {"stat-delta-up" if good else "stat-delta-down"}">'
            f'{ico("up" if up else "down", "1.5")}<span class="sr-only">{word} </span>{delta}</p></div></div>'
            f'<span class="sparkline {tone}" role="img" aria-label="{label}近期走勢{word}">'
            f'<svg class="sparkline-plot" viewBox="0 0 100 100" preserveAspectRatio="none"><path class="sparkline-area" d="{path} L100 100 L0 100 Z"/><path class="sparkline-line" d="{path}"/></svg>'
            f'<span class="sparkline-dot" style="--x: {lx:.0f}; --y: {ly:.0f}"></span></span></article>')
    return ''.join(out)

def money(v):
    return f'NT$ {v:,}'

def rows_html():
    out = []
    for r in ROWS:
        init = esc(r['name'][:1])
        out.append(
            f'<tr class="table-row" data-name="{esc(r["name"])}" data-mrr="{r["mrr"]}" data-since="{r["since"]}">'
            f'<th class="table-cell table-primary" scope="row"><span class="cust"><span class="avatar avatar-xs" aria-hidden="true">{init}</span>{esc(r["name"])}</span></th>'
            f'<td class="table-cell"><span class="badge badge-category badge-dot {r["pc"]}">{r["plan"]}</span></td>'
            f'<td class="table-cell"><span class="badge {r["sc"]}">{r["st"]}</span></td>'
            f'<td class="table-cell table-numeric">{money(r["mrr"])}</td>'
            f'<td class="table-cell table-numeric"><time datetime="{r["since"]}">{r["since"].replace("-", "/")}</time></td></tr>')
    return ''.join(out)

def uptime_html():
    out = []
    for name, pct in SERVICES:
        days = []
        for i in range(30):
            dt = datetime.date(2026, 12, 19) - datetime.timedelta(days=29 - i)
            date = f'{dt.month} 月 {dt.day} 日'
            r = rng.random()
            if pct < 99.9 and r < .1:
                days.append(f'<li class="uptime-day uptime-degraded">{date}：效能降低</li>')
            elif pct < 99.9 and r < .13:
                days.append(f'<li class="uptime-day uptime-down">{date}：中斷 18 分鐘</li>')
            elif pct < 99.99 and r < .04:
                days.append(f'<li class="uptime-day uptime-degraded">{date}：效能降低</li>')
            else:
                days.append(f'<li class="uptime-day">{date}：正常</li>')
        out.append(f'<div><p class="svc-head">{name}<span>{pct}% 可用</span></p><ol class="uptime uptime-sm" aria-label="{name}，近 30 天">{"".join(days)}</ol></div>')
    return ''.join(out)

# ---------- 挑選 CSS ----------
def build_css(html):
    css = open(f'{UI}/dist/standalone.css').read()
    base = open(f'{UI}/dist/base.css').read()
    used = set(re.findall(r'class="([^"]+)"', html))
    used = {c for group in used for c in group.split()}
    used |= set(re.findall(r"classList\.(?:add|toggle)\('([a-z-]+)'", html))
    used |= {'toast', 'toast-body', 'toast-title', 'toast-description', 'toast-close', 'toast-success', 'toast-timed',
             'chart-grid', 'chart-grid-base', 'chart-tick', 'chart-tick-x', 'chart-tick-y', 'chart-point', 'chart-hit',
             'chart-line', 'chart-area', 'chart-canvas', 'chart-dot', 'chart-dot-quiet', 'chart-cursor', 'chart-tip-title',
             'chart-tip-row', 'chart-tip-key', 'chart-tip-name', 'chart-tip-value', 'category-zinc'}
    kept, pending_at = [], []
    bl = blocks(css)
    for kind, b in bl:
        if kind == 'comment':
            if b.startswith('/*!'):
                kept.append(b)
            continue
        if kind == 'stmt':
            kept.append(b); continue
        head = b[:b.index('{')].strip()
        if head.startswith('@layer components.ui'):
            inner = b[b.index('{') + 1:]
            m = re.search(r'\.([a-z][a-z0-9-]*)', inner)
            owner = m.group(1) if m else None
            # 這個區塊定義的所有元件類別裡，只要頁面用到一個就保留
            defined = set(re.findall(r'(?<![\w-])\.([a-z][a-z0-9-]*)\s*[{,:.\[ ]', inner))
            prefix = owner.split('-')[0] if owner else ''
            own = {c for c in defined if c == owner or c.startswith(owner + '-')} or {owner}
            if '.dialog.command' in inner[:60]: continue
            if owner == 'category-stone' or own & used:
                kept.append(b)
        elif head.startswith(('@keyframes', '@property', '@position-try', '@counter-style')):
            pending_at.append((head.split()[1], b))
        else:
            kept.append(b)
    body = '\n'.join(kept)
    for name, b in pending_at:
        if re.search(re.escape(name) + r'\b', body):
            kept.append(b)
    out = base.split('\n', 1)[1] + '\n' + '\n'.join(kept)
    return out

def minify_css(s):
    s = re.sub(r'/\*(?!!)[\s\S]*?\*/', '', s)
    s = re.sub(r'\s+', ' ', s)
    s = re.sub(r'\s*([{};>~])\s*', r'\1', s)   # 不動 + 號，避免 calc() 出錯
    s = s.replace(';}', '}')
    return s.strip()

def main():
    html = open(SRC).read()
    js = open('/tmp/build/src/app.js').read()
    data = {'ranges': RANGES, 'kpi': {d: [[k[1], k[2], k[3], kpi_dir(k[2])] for k in KPI[d]] for d in KPI},
            'spark': {d: [spark_path(s) for s in SPARK[d]] for d in SPARK}}
    js = js.replace('__DATA__', json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    html = (html.replace('<!--NAV-->', nav('主選單')).replace('<!--NAV2-->', nav('主選單（抽屜）'))
                .replace('<!--KPIS-->', kpi_html(30)).replace('<!--ROWS-->', rows_html())
                .replace('<!--UPTIME-->', uptime_html()).replace('/*__APP_JS__*/', js))
    css = minify_css(build_css(html))
    html = html.replace('/*__UI_CSS__*/', css)
    # 收掉標籤之間多餘的空白
    html = re.sub(r'>\s*\n\s*<', '><', html)
    open(OUT, 'w').write(html)
    print(OUT, len(html.encode()), 'bytes; css', len(css.encode()))

main()
