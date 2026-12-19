(()=>{
const D=__DATA__;
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const SVG='http://www.w3.org/2000/svg';
const fmt=n=>'NT$ '+n.toLocaleString('en-US');
const short=n=>n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e3?Math.round(n/1e3)+'K':String(n);

/* 舊瀏覽器補上 invoker commands（commandfor/command）與 closedby="any" */
if(!('commandForElement' in HTMLButtonElement.prototype)){
  document.addEventListener('click',e=>{
    const b=e.target.closest('button[commandfor]');if(!b)return;
    const t=document.getElementById(b.getAttribute('commandfor'));if(!t)return;
    const c=b.getAttribute('command');
    if(c==='show-modal'&&!t.open)t.showModal();else if(c==='close')t.close();
  });
}
if(!('closedBy' in HTMLDialogElement.prototype)){
  $$('dialog[closedby="any"]').forEach(d=>d.addEventListener('click',e=>{if(e.target===d)d.close()}));
}

/* 深淺色 */
$('#theme').addEventListener('click',()=>{
  const r=document.documentElement,cur=r.dataset.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
  const next=cur==='dark'?'light':'dark';r.dataset.theme=next;try{localStorage.setItem('theme',next)}catch(e){}
});

/* 營收圖 */
const plot=$('#rev-plot'),tip=$('#rev-chart .chart-tip');
const el=(tag,attrs)=>{const n=document.createElementNS(SVG,tag);for(const k in attrs)n.setAttribute(k,attrs[k]);return n};
function niceMax(v){const p=10**Math.floor(Math.log10(v)),m=v/p;return [1.2,1.6,2,2.4,3,4,5,6,8,10].find(s=>m<=s)*p}
function dates(n){const end=new Date(2026,11,19),out=[];for(let i=n-1;i>=0;i--){const d=new Date(end);d.setDate(end.getDate()-i);out.push((d.getMonth()+1)+'/'+d.getDate())}return out}
function drawChart(days){
  const {cur,prev}=D.ranges[days],n=cur.length,max=niceMax(Math.max(...cur,...prev)*1.05),lab=dates(n);
  const X=i=>i/(n-1)*100,Y=v=>100-v/max*100,f=(v)=>v.toFixed(2);
  plot.replaceChildren();
  const g=el('g',{'aria-hidden':'true'});
  for(let k=0;k<=4;k++){const y=100-k*25;
    g.append(el('line',{class:'chart-grid'+(k?'':' chart-grid-base'),x1:'0',y1:y+'%',x2:'100%',y2:y+'%'}));
    const t=el('text',{class:'chart-tick chart-tick-y',x:'0',y:y+'%'});t.textContent=short(max*k/4);g.append(t)}
  const step=Math.ceil(n/6);
  for(let i=n-1;i>=0;i-=step){const t=el('text',{class:'chart-tick chart-tick-x',x:f(X(i))+'%',y:'100%'});t.textContent=lab[i];g.append(t)}
  plot.append(g);
  const cv=el('svg',{class:'chart-canvas',viewBox:'0 0 100 100',preserveAspectRatio:'none',x:'0',y:'0',width:'100%',height:'100%','aria-hidden':'true'});
  const path=a=>'M'+a.map((v,i)=>f(X(i))+' '+f(Y(v))).join(' L');
  cv.append(el('path',{class:'chart-area category-indigo',d:path(cur)+' L100 100 L0 100 Z'}));
  cv.append(el('path',{class:'chart-line category-zinc chart-line-partial',d:path(prev)}));
  cv.append(el('path',{class:'chart-line category-indigo',d:path(cur)}));
  plot.append(cv);
  const w=100/(n-1);
  for(let i=0;i<n;i++){
    const p=el('g',{class:'chart-point',role:'listitem',tabindex:i===n-1?'0':'-1','aria-label':`${lab[i]}：本期 ${fmt(cur[i])}，上一期 ${fmt(prev[i])}`,style:`--chart-x:${f(X(i)/100)};--chart-y:${f(Y(Math.max(cur[i],prev[i]))/100)};--chart-reach:.02;--chart-index:${i}`});
    p.dataset.i=i;
    p.append(el('rect',{class:'chart-hit',x:f(Math.max(0,X(i)-w/2))+'%',y:'0',width:f(Math.min(w,X(i)+w/2,100-X(i)+w/2))+'%',height:'100%'}));
    p.append(el('line',{class:'chart-cursor',x1:f(X(i))+'%',y1:'0',x2:f(X(i))+'%',y2:'100%'}));
    p.append(el('circle',{class:'chart-dot chart-dot-quiet category-zinc',cx:f(X(i))+'%',cy:f(Y(prev[i]))+'%',r:'4'}));
    p.append(el('circle',{class:'chart-dot chart-dot-quiet category-indigo',cx:f(X(i))+'%',cy:f(Y(cur[i]))+'%',r:'4'}));
    plot.append(p);
  }
  const sum=a=>a.reduce((x,y)=>x+y,0),chg=(sum(cur)/sum(prev)-1)*100;
  $('#rev-desc').textContent=`近 ${days} 天合計 ${fmt(sum(cur))}，比上一期 ${chg>=0?'+':''}${chg.toFixed(1)}%（示範資料）`;
  plot._d={cur,prev,lab};
}
function showTip(p){
  const i=+p.dataset.i,{cur,prev,lab}=plot._d;
  tip.innerHTML=`<p class="chart-tip-title">${lab[i]}</p>`+
    [['category-indigo','本期',cur[i]],['category-zinc','上一期',prev[i]]].map(([c,nm,v])=>`<p class="chart-tip-row"><span class="chart-tip-key ${c}"></span><span class="chart-tip-name">${nm}</span><span class="chart-tip-value">${fmt(v)}</span></p>`).join('');
  tip.style.cssText=p.getAttribute('style');tip.hidden=false;
}
plot.addEventListener('pointerover',e=>{const p=e.target.closest('.chart-point');if(p)showTip(p)});
plot.addEventListener('focusin',e=>{const p=e.target.closest('.chart-point');if(p)showTip(p)});
plot.addEventListener('pointerleave',()=>tip.hidden=true);
plot.addEventListener('focusout',()=>tip.hidden=true);
plot.addEventListener('keydown',e=>{
  const p=e.target.closest('.chart-point');if(!p)return;
  const s=e.key==='ArrowRight'?p.nextElementSibling:e.key==='ArrowLeft'?p.previousElementSibling:null;
  if(s&&s.classList.contains('chart-point')){e.preventDefault();p.tabIndex=-1;s.tabIndex=0;s.focus()}
});

/* KPI 隨時間範圍更新 */
const ICON=d=>`<svg class="icon" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="#i-${d}"/></svg>`;
function drawKpis(days){
  $$('.kpi').forEach((card,i)=>{
    const [val,delta,good,up]=D.kpi[days][i],[path,[lx,ly]]=D.spark[days][i];
    $('.stat-value',card).textContent=val;
    const d=$('.stat-delta',card);d.className='stat-delta '+(good?'stat-delta-up':'stat-delta-down');
    d.innerHTML=ICON(up?'up':'down')+`<span class="sr-only">${up?'上升':'下降'} </span>`+delta;
    const sp=$('.sparkline',card);sp.className='sparkline '+(good?'sparkline-success':'sparkline-danger');
    $('.sparkline-area',card).setAttribute('d',path+' L100 100 L0 100 Z');$('.sparkline-line',card).setAttribute('d',path);
    $('.sparkline-dot',card).style.cssText=`--x: ${Math.round(lx)}; --y: ${Math.round(ly)}`;
  });
}
$$('input[name="range"]').forEach(r=>r.addEventListener('change',()=>{drawChart(+r.value);drawKpis(+r.value)}));
drawChart(30);

/* 客戶表：搜尋、排序、匯出 */
const body=$('#cust-body'),rows=$$('tr',body),count=$('#cust-count');
function refreshCount(){const v=rows.filter(r=>!r.hidden).length;count.textContent=`顯示 ${v} / ${rows.length} 家客戶`}
$('#q').addEventListener('input',e=>{const q=e.target.value.trim().toLowerCase();rows.forEach(r=>r.hidden=!!q&&!r.dataset.name.toLowerCase().includes(q));refreshCount()});
$$('#cust-table .table-sort').forEach(b=>b.addEventListener('click',()=>{
  const th=b.parentElement,key=b.dataset.key,was=th.getAttribute('aria-sort'),dir=was==='ascending'?'descending':was==='descending'?'ascending':(key==='mrr'?'descending':'ascending');
  $$('#cust-table th[aria-sort]').forEach(h=>h.setAttribute('aria-sort','none'));th.setAttribute('aria-sort',dir);
  const m=dir==='ascending'?1:-1;
  rows.sort((a,c)=>{const x=a.dataset[key],y=c.dataset[key];return (key==='mrr'?x-y:x.localeCompare(y,'zh-Hant'))*m}).forEach(r=>body.append(r));
}));
refreshCount();
$('#export').addEventListener('click',()=>{
  const lines=[['客戶','方案','狀態','MRR','加入日期']].concat(rows.filter(r=>!r.hidden).map(r=>[...r.cells].map(c=>c.textContent.trim())));
  const csv='\ufeff'+lines.map(l=>l.map(v=>`"${v.replace(/"/g,'""')}"`).join(',')).join('\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='customers-demo.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1e3);
});

/* 邀請成員送出後的提示 */
$('#invite-form').addEventListener('submit',e=>{
  const email=e.target.email.value;
  const t=document.createElement('dialog');t.className='toast toast-success toast-timed';t.open=true;
  const b=document.createElement('div');b.className='toast-body';
  const h=document.createElement('p');h.className='toast-title';h.textContent='邀請已送出';
  const p=document.createElement('p');p.className='toast-description';p.textContent=email+'（示範，未實際寄信）';
  b.append(h,p);t.append(b);$('#toasts').append(t);setTimeout(()=>t.remove(),4500);e.target.reset();
});
})();
