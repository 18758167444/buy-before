'use strict';
const $ = (s, root = document) => root.querySelector(s);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const e = escapeHTML;
const state = {user:null, csrf:'', community:false, posts:[], detail:null, category:'全部', status:'all', q:'', sort:'new', view:'all', reviewFilter:'all', routeVersion:0};
const journal = globalThis.DecisionJournal;
const statuses = {considering:'考虑中', bought:'已购买', paused:'暂缓购买', skipped:'决定不买'};
const startingStances = {buy:'倾向购买', wait:'先暂缓', skip:'不买', undecided:'还没判断'};
const stances = {buy:'建议购买', wait:'建议暂缓', alternative:'替代方案', question:'补充信息'};
const categories = ['数码设备','宿舍生活','学习用品','兴趣爱好','其他'];
const modal = $('#modal');
let toastTimer;

function toast(message) { const el = $('#toast'); el.textContent = message; el.classList.add('visible'); clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('visible'), 3200); }
function money(n) { return n == null ? '未填写' : '¥ ' + Number(n).toLocaleString('zh-CN', {maximumFractionDigits:2}); }
function date(s) { const d = new Date(s); return Number.isNaN(d.valueOf()) ? '' : d.toLocaleDateString('zh-CN', {month:'numeric',day:'numeric'}); }
function avatar(name) { return `<span class="avatar">${e(String(name || '访客').slice(0,1))}</span>`; }
function badge(p) { return `<span class="status ${e(p.status)}">${e(statuses[p.status] || p.status)}</span>`; }
function sample(isDemo) { return isDemo ? '<span class="sample-label">模拟案例</span>' : ''; }
function options(values, selected) { return Object.entries(values).map(([v,t]) => `<option value="${e(v)}" ${v === selected ? 'selected' : ''}>${e(t)}</option>`).join(''); }

async function api(path, method = 'GET', data) {
  const headers = {};
  if (method !== 'GET') { headers['Content-Type'] = 'application/json'; headers['X-CSRF-Token'] = state.csrf; }
  const controller = new AbortController(); const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const res = await fetch('/api' + path, {method,headers,credentials:'same-origin',signal:controller.signal,...(data !== undefined ? {body:JSON.stringify(data)} : {})});
    const payload = await res.json().catch(() => ({error:'服务返回了无法读取的内容，请重试。'}));
    if (!res.ok) throw new Error(payload.error || '操作失败，请稍后重试。');
    if (payload.csrf_token) state.csrf = payload.csrf_token;
    return payload;
  } catch (err) {
    if (err.name === 'AbortError') throw new Error('请求超时，结果尚未确认。请刷新查看是否已保存，再决定是否重试。');
    if (err instanceof TypeError) throw new Error(state.community ? '无法连接社区，请检查网络后重试。' : '无法连接本地服务，请确认启动窗口仍在运行，再重试。');
    throw err;
  } finally { clearTimeout(timeout); }
}

function productArt(title, category) {
  let shape, color = '#6c83a5', bg = '#edf1f8';
  if (/耳机/.test(title)) { shape = '<path d="M16 35V27a16 16 0 0132 0v8"/><rect x="11" y="31" width="10" height="19" rx="5"/><rect x="43" y="31" width="10" height="19" rx="5"/>'; color='#8a78a8'; bg='#f0ebf8'; }
  else if (/平板|阅读|笔记/.test(title)) shape = '<rect x="14" y="8" width="36" height="48" rx="5"/><path d="M20 15h24v29H20z"/><path d="M29 50h6M25 23h14M25 29h10"/>';
  else if (/投影/.test(title)) {shape='<rect x="7" y="20" width="50" height="29" rx="7"/><circle cx="43" cy="34" r="9"/><path d="M14 29h9M14 34h9M14 39h6M18 49v6M47 49v6"/>'; color='#a18b59';bg='#f6f1e5';}
  else if (/咖啡/.test(title)) {shape='<rect x="15" y="8" width="35" height="48" rx="5"/><path d="M15 24h35M24 24v8M22 39h18v9H22zM40 40h5v6h-5M21 52h24"/><circle cx="39" cy="17" r="2"/>';color='#a77c65';bg='#f6ede6';}
  else if (/键盘/.test(title)) {shape='<rect x="5" y="18" width="54" height="30" rx="5"/><path d="M12 26h4m5 0h4m5 0h4m5 0h4m5 0h4M12 33h4m5 0h4m5 0h4m5 0h4m5 0h4M13 40h5m5 0h20m5 0h3"/>';color='#6d9992';bg='#e9f3ef';}
  else if (/相机|运动/.test(title)) {shape='<rect x="8" y="19" width="48" height="32" rx="6"/><circle cx="37" cy="35" r="10"/><path d="M14 19v-7h15v7M15 28h4M15 35h4"/>';color='#a27e89';bg='#f7edf1';}
  else {shape='<path d="M14 20h36l4 35H10zM23 22v-8a9 9 0 0118 0v8"/><path d="M26 35c1-8 12-8 12 0 0 5-6 5-6 9M32 48v1"/>';color='#6b9783';bg='#eaf4ee';}
  return `<div class="product-art" style="background:${bg}" aria-hidden="true"><svg viewBox="0 0 64 64" fill="none" stroke="${color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">${shape}</svg></div>`;
}

function updateAccount() {
  $('#mode-badge').textContent = state.community ? '社区内测' : '比赛演示版';
  const signInLabel = state.community ? '登录 / 注册' : '选择演示账号';
  $('#account-btn').innerHTML = state.user ? `${avatar(state.user.name)} ${e(state.user.name)} <span aria-hidden="true">⌄</span>` : signInLabel;
  document.querySelectorAll('[data-nav]').forEach(a => a.classList.toggle('active', a.dataset.nav === state.view));
}

function guideRail() {
  const feedback = state.posts.filter(p => p.feedback).length;
  return `<aside class="rail"><section class="guide-card"><div class="eyebrow">THINK IT THROUGH</div><h3>好建议，从说清需求开始</h3><p class="intro">同一件东西，对不同的人，可能是完全不同的答案。</p>
    <div class="guide-step"><span class="step-number">1</span><div><b>说说你为什么想买</b><p>用途、预算，以及手头已有的替代品。</p></div></div>
    <div class="guide-step"><span class="step-number">2</span><div><b>听理由，不只看票数</b><p>使用经验与适用条件，比一句“值得”更有帮助。</p></div></div>
    <div class="guide-step"><span class="step-number">3</span><div><b>决定之后，再回来看看</b><p>记下实际体验，让下一次判断更有依据。</p></div></div>
    <div class="summary-stats"><div><strong>${state.posts.length}</strong><span>${state.community ? '当前讨论' : '当前讨论 · 含模拟案例'}</span></div><div><strong>${feedback}</strong><span>已有后续</span></div></div></section>
    <section class="gentle-card"><div class="quote">“</div><h3>喜欢是理由，<br>适合也是。</h3><p>买或不买，最终决定都属于你。</p></section>
    <p class="rail-note">${state.community ? '讨论与反馈仅向已登录的社区成员显示。' : '这是课程比赛原型。带“模拟案例”的内容为虚构演示，不代表真实商品评价或购买建议。'}</p></aside>`;
}

function card(p) {
  return `<a class="post-card" href="#post/${p.id}" aria-label="查看讨论：${e(p.title)}"><div class="card-top"><span class="tag">${e(p.category)}</span>${badge(p)}</div><div class="card-body"><div class="product-line">${productArt(p.title,p.category)}<div><h3>${e(p.title)}</h3><div class="price">${money(p.price)}<span>参考价格</span></div></div></div><p class="need"><b>想用来：</b>${e(p.purpose)}</p>${state.view==='mine'?reviewNote(p):''}${state.view === 'feedback' && p.feedback ? `<p class="feedback-excerpt">后来：${e(p.feedback.slice(0,85))}${p.feedback.length > 85 ? '…' : ''}</p>` : ''}</div><div class="card-footer"><span class="byline">${avatar(p.author_name)}${e(p.author_name)}${sample(p.is_demo)}</span><span>${p.comment_count} 条讨论 ↗</span></div></a>`;
}

function listResults() {
  let posts = state.posts.filter(p => (state.view !== 'mine' || p.author_id === state.user?.id) && (state.view !== 'feedback' || p.feedback));
  if (state.view === 'mine') {
    if (state.reviewFilter === 'due') posts = posts.filter(p=>journal.isReviewDue(p));
    if (state.reviewFilter === 'pending') posts = posts.filter(p=>['considering','paused'].includes(p.status) && !p.feedback);
    if (state.reviewFilter === 'completed') posts = posts.filter(p=>p.feedback);
  }
  if (state.category !== '全部') posts = posts.filter(p => p.category === state.category);
  if (state.status !== 'all') posts = posts.filter(p => p.status === state.status);
  if (state.q.trim()) { const q=state.q.trim().toLowerCase(); posts=posts.filter(p => [p.title,p.purpose,p.reason].some(t=>t.toLowerCase().includes(q))); }
  if (state.sort === 'discussion') posts.sort((a,b)=>b.comment_count-a.comment_count);
  else posts.sort((a,b)=>new Date(b.created_at)-new Date(a.created_at)||b.id-a.id);
  const container = $('#results'); if (!container) return;
  $('#result-count').textContent = posts.length;
  container.innerHTML = posts.length ? `<div class="cards">${posts.map(card).join('')}</div>` : `<div class="empty"><h3>${state.view==='mine' && !state.posts.some(p=>p.author_id===state.user?.id)?'从一件想买的东西开始':'暂时没有符合条件的讨论'}</h3><p>${state.view==='mine' && !state.posts.some(p=>p.author_id===state.user?.id)?'说说你的需求，让大家帮你一起想想。':'这里暂时没有匹配记录，可以清除筛选后查看全部。'}</p><button class="primary" data-action="${state.view==='mine' && !state.posts.some(p=>p.author_id===state.user?.id)?'new':'clear-filters'}">${state.view==='mine' && !state.posts.some(p=>p.author_id===state.user?.id)?'发起第一条讨论':'清除筛选'}</button></div>`;
}

function homeHero() {
  return `<section class="hero journal-hero">
    <div class="journal-hero-copy">
      <div class="eyebrow">买前决策手账</div>
      <h1>想买之前，<em>先想清楚。</em></h1>
      <p>写下用途、预算和顾虑，听听别人的经验，再做自己的决定。</p>
    </div>
    <div class="journal-hero-mark" aria-hidden="true">
      <div class="journal-paper"><span>考虑清单</span><i></i><i></i><i></i></div>
      <div class="journal-stamp"><span>先想</span><span>再买</span></div>
    </div>
  </section>`;
}

function renderList() {
  state.detail=null;
  if (state.view === 'mine' && !state.user) {
    $('#main').innerHTML='<div class="empty"><h2>你的每一次购买思考，都值得留下</h2><p>选择一个演示账号，查看它的购买清单。</p><button class="primary" data-action="login">选择演示账号</button></div>'; return;
  }
  const heading=state.view==='mine'?'我的购买清单':state.view==='feedback'?'后来怎么样了':'大家正在想买什么';
  const hero=state.view==='all'?homeHero():`<div class="personal-heading"><div class="eyebrow">${state.view==='mine'?'YOUR DECISIONS':'AFTER THE DECISION'}</div><h1>${heading}</h1><p>${state.view==='mine'?'把犹豫、理由和最后的决定，都记录在这里。':'买后的真实感受，或没买后的生活，都是下一次选择的参考。'}</p></div>`;
  $('#main').innerHTML=`<div class="content-layout"><div>${hero}<div class="section-heading"><h2>${state.view==='all'?heading:'讨论记录'}</h2><button class="primary" data-action="new">＋ 发起讨论</button></div><div class="search-row"><label class="search-wrap"><span aria-hidden="true">⌕</span><input id="search" aria-label="搜索商品或需求" placeholder="搜索商品，或你正在纠结的需求…" value="${e(state.q)}" maxlength="100"></label><select id="sort" class="sort-select" aria-label="排序方式">${options({new:'最新发布',discussion:'讨论最多'},state.sort)}</select></div><div class="chips" role="group" aria-label="商品分类">${['全部',...categories].map(c=>`<button class="chip ${state.category===c?'active':''}" data-category="${c}" aria-pressed="${state.category===c}">${c}</button>`).join('')}</div><div class="filter-row"><span>共 <b id="result-count" class="result-count">0</b> 条讨论</span><select id="status-filter" aria-label="购买状态筛选">${options({all:'所有状态',...statuses},state.status)}</select></div><div id="results"></div></div>${guideRail()}</div>`;
  $('#search').addEventListener('input',ev=>{state.q=ev.target.value;listResults();});
  $('#sort').addEventListener('change',ev=>{state.sort=ev.target.value;listResults();});
  $('#status-filter').addEventListener('change',ev=>{state.status=ev.target.value;listResults();});
  if (state.view === 'mine') $('.personal-heading').insertAdjacentHTML('afterend', personalReviewHTML());
  listResults();
}

function personalReviewHTML() {
  const counts = journal.personalCounts(state.posts, state.user.id);
  return `<section class="personal-review" aria-label="我的回访计划"><h2>让这次决定，有个后续</h2>
    <p>约定一个日期，回来看看是否真的用上了。提醒只显示在站内。</p>
    <div class="review-filters" role="group" aria-label="购买记录进度">${[
      ['all','全部记录',counts.total],['due','到期回访',counts.due],
      ['pending','尚待决定',counts.pending],['completed','已有后续',counts.completed]
    ].map(([key,label,count])=>`<button data-action="review-filter" data-filter="${key}"
      aria-pressed="${state.reviewFilter===key}" class="review-filter ${state.reviewFilter===key?'active':''}">
      <strong>${count}</strong><span>${label}</span></button>`).join('')}</div></section>`;
}

function reviewNote(post) {
  if (!post.review_on) return '';
  const done = Boolean(post.feedback);
  return `<p class="review-note ${!done && journal.isReviewDue(post)?'due':''}">
    ${done?'已留下后续':journal.isReviewDue(post)?'到了回访时间':'预约回访'} · ${e(post.review_on)}</p>`;
}

function evidenceHTML(post, comments) {
  const summary = journal.summarize(post, comments);
  const budget = summary.budgetGap == null ? '还没填写预算，可以先想好愿意为这个需求花多少。' :
    summary.budgetGap > 0 ? `参考价比预算高 ${money(summary.budgetGap)}，记录决定前再确认是否能接受。` :
    summary.budgetGap === 0 ? '参考价与预算相同，也别忘了后续耗材、配件等支出。' :
    `参考价在预算内，低于预算 ${money(-summary.budgetGap)}。是否适合，还要看实际用途。`;
  return `<section class="evidence-card" aria-labelledby="evidence-title"><div class="eyebrow">REASONS, NOT RATINGS</div>
    <h2 id="evidence-title">先把理由摆在一起</h2><p class="evidence-intro">${summary.participants} 位其他参与者 · ${summary.statements} 条文字发言</p>
    <div class="budget-check">${e(budget)}</div>
    <div class="evidence-groups">${summary.groups.map(group=>`<section class="evidence-group evidence-${group.key}">
      <h3>${e(group.label)} <span>${group.comments.length} 条</span></h3>
      ${group.comments.length ? group.comments.slice(0,3).map(c=>`<button class="evidence-quote" data-action="view-parent" data-id="${c.id}">
        <span>${e(c.body.slice(0,140))}${c.body.length>140?'…':''}</span><small>${e(c.author_name)} · ${c.experience==='used'?'用过类似产品 · 用户自述':'未使用 · 观点参考'}${c.is_demo?' · 模拟评论':''}${c.helpful?' · 作者觉得有帮助':''}<br>查看原话 ↗</small></button>`).join('') : '<p class="evidence-empty">还没有这类理由</p>'}
      ${group.comments.length>3?`<p class="evidence-empty">另有 ${group.comments.length-3} 条，可在下方讨论中查看。</p>`:''}</section>`).join('')}</div>
    <p class="evidence-footnote">按发言者自选类型整理，同一人可多次发言；不计作者回应和纯表情，不代表投票结果或 AI 判断。</p></section>`;
}

function trialHTML({post, comments, trial}, owner) {
  if (!trial && !owner) return '';
  let content;
  if (!trial) {
    content = `<p>先借用、租用，或用手头的东西试一试。记下你预计会用几次，回来和实际次数对一对。</p>
      <button class="secondary" data-action="start-trial">开始小实验</button>`;
  } else {
    const source = comments.find(comment => comment.id === trial.source_comment_id);
    const finished = trial.actual != null;
    content = `<p class="trial-plan">${e(trial.plan)}</p>
      ${source ? `<button class="text-button trial-source" data-action="view-parent" data-id="${source.id}">查看 ${e(source.author_name)} 的原建议 ↗</button>` : ''}
      <dl class="trial-counts"><div><dt>预计使用</dt><dd>${e(trial.expected)} 次</dd></div>
        <div><dt>实际使用</dt><dd>${finished ? `${e(trial.actual)} 次` : '待记录'}</dd></div></dl>
      ${finished ? `<p class="trial-note"><strong>试后的发现</strong>${e(trial.note)}</p>` : ''}
      <small>由发帖人自述${finished ? ' · 已记录结果' : ' · 试用进行中'}</small>
      ${owner ? (finished
        ? '<div class="trial-actions"><button class="secondary" data-action="decision">根据结果记录决定</button><button class="text-button" data-action="edit-trial-result">更正结果</button></div>'
        : '<div class="trial-actions"><button class="secondary" data-action="finish-trial">记录试用结果</button><button class="text-button" data-action="edit-trial-plan">修改计划</button></div>') : ''}`;
  }
  return `<section id="purchase-trial" class="trial-card" aria-labelledby="trial-title">
    <div class="trial-heading"><h2 id="trial-title" tabindex="-1">买前小实验</h2>${sample(post.is_demo)}</div>
    ${content}</section>`;
}

const trialTitles = {
  'start-trial': '开始买前小实验',
  'edit-trial-plan': '修改实验计划',
  'finish-trial': '记录试用结果',
  'edit-trial-result': '更正试用结果'
};

function trialModal(action, source) {
  if (!state.detail || state.user?.id !== state.detail.post.author_id) return;
  const {post, trial} = state.detail;
  const allowed = !trial ? ['start-trial'] :
    trial.actual == null ? ['edit-trial-plan', 'finish-trial'] : ['edit-trial-result'];
  if (!allowed.includes(action)) return;
  const recordingResult = action === 'finish-trial' || action === 'edit-trial-result';
  const editing = action === 'edit-trial-plan' || action === 'edit-trial-result';
  const previous = action === 'edit-trial-result' ? {actual: trial.actual, note: trial.note}
    : trial ? {plan: trial.plan, expected: trial.expected} : null;
  const plan = source ? source.body.slice(0, 300).replace(/[\uD800-\uDBFF]$/u, '') : '';
  const fields = recordingResult
    ? `<p class="dialog-note trial-context"><strong>原计划 · 预计 ${e(trial.expected)} 次</strong>${e(trial.plan)}</p>
      <label class="form-field">实际用了几次<input name="actual" type="number" inputmode="numeric" min="0" max="999" step="1" required value="${e(trial.actual)}"></label>
      <label class="form-field">试后的发现<textarea name="note" maxlength="500" rows="3" required placeholder="哪些场合用得上？哪些时候还是更喜欢原来的办法？">${e(trial.note)}</textarea></label>`
    : `${source ? `<p class="field-hint">来自 ${e(source.author_name)} 的建议。把它改成你准备亲自做的事。</p>` : ''}
      <label class="form-field">准备怎么试，试多久<textarea name="plan" maxlength="300" rows="3" required placeholder="例如：借室友的平板一周，用来做课堂笔记">${e(trial?.plan ?? plan)}</textarea></label>
      <label class="form-field">这段时间预计用几次<input name="expected" type="number" inputmode="numeric" min="1" max="999" step="1" required value="${e(trial?.expected)}"></label>`;
  const hint = recordingResult ? '记录结果后，原计划和预计次数会保留。购买决定由你单独记录。' : '保存后可以修改计划，直到你记录试用结果。';
  openModal(trialTitles[action], '', `<form id="trial-form">${fields}
    <p class="field-hint">${hint}${post.is_demo ? '本次为模拟案例。' : '实验对本帖读者可见。'}</p>
    <div class="form-error" role="alert"></div><div class="form-actions">
      <button class="secondary" type="button" data-action="close">取消</button>
      <button class="primary" type="submit">${recordingResult ? '保存结果' : '保存实验计划'}</button></div></form>`);
  const form = $('#trial-form');
  form.querySelector('input, textarea').focus();
  form.addEventListener('submit', async event => {
    event.preventDefault();
    await submit(form, async () => {
      const fields = form.elements;
      const payload = recordingResult
        ? {actual: fields.actual.valueAsNumber, note: fields.note.value.trim()}
        : {plan: fields.plan.value.trim(), expected: fields.expected.valueAsNumber};
      if (previous) payload.previous = previous;
      else payload.source_comment_id = source?.id ?? null;
      await api(`/posts/${post.id}/trial${recordingResult ? '/result' : ''}`, editing ? 'PATCH' : 'POST', payload);
      if (form.isConnected) modal.close();
      if (location.hash !== `#post/${post.id}`) return;
      await route(false);
      $('#trial-title')?.focus();
      toast(recordingResult ? '试用结果已保存' : '实验计划已保存，试过再回来记录');
    });
  });
}

function exportDecision() {
  if (!state.detail) return;
  const {post,comments} = state.detail;
  const blob = new Blob(['\ufeff',journal.exportText(post, comments, location.href, state.detail.trial)], {type:'text/plain;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href=url; link.download=`买前想想-讨论${post.id}-思考记录.txt`;
  document.body.append(link); link.click(); link.remove();
  setTimeout(()=>URL.revokeObjectURL(url), 10000);
  toast('已生成思考记录，包含原始讨论、决定和后续。');
}

const stickers = {
  hold: '先冷静', following: '蹲个后续', thanks: '谢谢建议',
  agree: '同感', useful: '这条有用', trying: '我去试试'
};

function stickerHTML(id) {
  if (!Object.hasOwn(stickers, id)) return '';
  return `<span class="sticker sticker-${id}"><svg viewBox="0 0 72 58" aria-hidden="true">
    <use href="/static/stickers.svg#${id}"></use></svg><span>${stickers[id]}</span></span>`;
}

function stickerPicker(selected = '') {
  const options = Object.keys(stickers).map(id => `<button type="button" class="sticker-option"
    data-action="pick-sticker" data-sticker="${id}" aria-pressed="${id === selected}">${stickerHTML(id)}</button>`);
  return `<div class="sticker-tools"><input type="hidden" name="sticker" value="${e(selected || '')}">
    <details class="sticker-picker"><summary>☺ 表情包</summary>
      <div class="sticker-options" role="group" aria-label="选择表情包">${options.join('')}</div>
    </details><div class="sticker-selection" aria-live="polite">${stickerSelection(selected)}</div></div>`;
}

function stickerSelection(id) {
  return id ? `${stickerHTML(id)}<button type="button" class="text-button" data-action="clear-sticker">移除表情包</button>` : '';
}

function selectSticker(form, id) {
  if (!form) return;
  form.elements.sticker.value = id;
  $('.sticker-selection', form).innerHTML = stickerSelection(id);
  for (const option of form.querySelectorAll('.sticker-option')) {
    option.setAttribute('aria-pressed', String(option.dataset.sticker === id));
  }
  if (id) $('.sticker-picker', form).open = false;
}

function commentHTML(c,p,parent) {
  const mine=state.user?.id===c.author_id, owner=state.user?.id===p.author_id;
  const quote = parent ? `<button class="reply-quote" data-action="view-parent" data-id="${parent.id}">
    <strong>回复 ${e(parent.author_name)}</strong><span>${e(parent.body || stickers[parent.sticker] || '表情包')}</span></button>` : '';
  return `<article class="comment${parent ? ' comment-reply' : ''}" data-comment-id="${c.id}" tabindex="-1">
    <div class="comment-head">${avatar(c.author_name)}<strong>${e(c.author_name)}</strong><span class="stance">${e(stances[c.stance])}</span>${sample(c.is_demo)}<time>${date(c.created_at)}</time></div>
    ${quote}${c.body ? `<p class="comment-body">${e(c.body)}</p>` : ''}${stickerHTML(c.sticker)}
    <div class="comment-foot"><span>${c.experience==='used'?'用过类似产品 · 用户自述':'未使用 · 观点参考'}${c.helpful?' · <b class="helpful-badge">作者觉得有帮助</b>':''}</span>
      <div class="comment-controls"><button class="text-button" data-action="reply-comment" data-id="${c.id}">回复</button>
      ${owner?`<button class="text-button" data-action="helpful" data-id="${c.id}" data-value="${!c.helpful}">${c.helpful?'取消有帮助':'标记有帮助'}</button>`:''}
      ${owner && !mine && c.body.trim() && !state.detail.trial ? `<button class="text-button" data-action="start-trial" data-id="${c.id}">用这条建议做实验</button>` : ''}
      ${mine?`<button class="text-button" data-action="edit-comment" data-id="${c.id}">编辑</button><button class="text-button danger" data-action="delete-comment" data-id="${c.id}">删除</button>`:''}</div>
    </div></article>`;
}

function discussionHTML(post, comments) {
  const byId = new Map(comments.map(comment => [comment.id, comment]));
  const children = new Map();
  for (const comment of comments) {
    const parentId = byId.has(comment.parent_id) ? comment.parent_id : null;
    if (!children.has(parentId)) children.set(parentId, []);
    children.get(parentId).push(comment);
  }
  const stack = [...(children.get(null) || [])].reverse();
  const cards = [];
  while (stack.length) {
    const comment = stack.pop();
    cards.push(commentHTML(comment, post, byId.get(comment.parent_id)));
    const replies = children.get(comment.id) || [];
    for (let i = replies.length - 1; i >= 0; i--) stack.push(replies[i]);
  }
  const composer = state.user ? `<form id="comment-form" class="comment-form">
    <h3>说说你的理由</h3><input name="parent_id" type="hidden" value="">
    <div class="reply-target" aria-live="polite" hidden></div>
    <label class="form-field"><span class="field-hint">结合发帖者的用途与预算，分享你的经验。</span>
      <textarea name="body" maxlength="2000" placeholder="你会在哪些情况下推荐它？有没有更合适的替代方案？"></textarea></label>
    ${stickerPicker()}
    <div class="comment-options"><select name="stance" aria-label="建议类型">${options(stances,'question')}</select>
      <select name="experience" aria-label="使用经验">${options({not_used:'未使用 · 观点参考',used:'用过类似产品'},'not_used')}</select>
      <button class="primary" type="submit">发布建议</button></div><div class="form-error" role="alert"></div>
    </form>` : '<div class="comment-login"><p>每一种使用经验，都可能帮别人少一点纠结。</p><button class="primary" data-action="login">选择账号，参与讨论</button></div>';
  return `<section class="discussion"><div class="section-heading"><h2>一起想想<span class="count-note">${comments.length} 条建议</span></h2>
    <small>理由比结论更重要</small></div>${cards.join('') || '<div class="empty"><h3>第一条建议，也许就能带来新思路</h3><p>可以分享使用经验，或者提出一个值得考虑的问题。</p></div>'}${composer}</section>`;
}

function setReplyTarget(comment) {
  const form = $('#comment-form');
  if (!form) { loginModal(); return; }
  form.elements.parent_id.value = comment ? comment.id : '';
  const target = $('.reply-target', form);
  target.hidden = !comment;
  target.innerHTML = comment ? `<span>正在回复 <strong>${e(comment.author_name)}</strong></span>
    <button type="button" class="text-button" data-action="cancel-reply">取消回复</button>` : '';
  $('button[type="submit"]', form).textContent = comment ? '发送回复' : '发布建议';
  if (comment) form.scrollIntoView({block:'center'});
  form.elements.body.focus({preventScroll:true});
}

function focusComment(id) {
  const comment = $(`[data-comment-id="${id}"]`);
  if (comment) {
    comment.scrollIntoView({block:'center'});
    comment.focus({preventScroll:true});
  }
}

function renderDetail(data) {
  state.detail=data; const p=data.post, comments=data.comments, owner=state.user?.id===p.author_id;
  const reflection=journal.decisionReflection(p);
  const reason=p.decision_reason||'还没有补充决定理由。';
  $('#main').innerHTML=`<a class="back-link" href="#">← 返回购买讨论</a><div class="content-layout detail-layout"><div><article class="detail-card"><div class="detail-meta"><span class="tag">${e(p.category)}</span>${badge(p)}${sample(p.is_demo)}</div><div class="detail-title">${productArt(p.title,p.category)}<div><h1>${e(p.title)}</h1><div class="byline muted">${avatar(p.author_name)}<small>${e(p.author_name)} · ${date(p.created_at)} 发起</small></div></div></div><div class="decision-shortcuts">${owner?'<button class="primary" data-action="decision">去记录决定</button><button class="secondary" data-action="feedback">去写后续</button>':''}<button class="secondary" data-action="export-decision">导出思考记录 ↓</button></div>${reviewNote(p)}<div class="detail-price"><div><small>参考价格</small><strong>${money(p.price)}</strong></div><div><small>我的预算</small><strong class="budget-value">${money(p.budget)}</strong></div></div><section class="detail-section"><h3>我打算用它做什么</h3><p>${e(p.purpose)}</p></section><section class="detail-section"><h3>想买的理由与犹豫之处</h3><p>${e(p.reason)}</p></section>${p.alternatives ? `<section class="detail-section"><h3>我现在有什么替代品</h3><p>${e(p.alternatives)}</p></section>` : ''}${reflection ? `<section class="stance-reflection" aria-label="发起时倾向与当前决定"><div><small>发起时倾向</small><strong>${e(reflection.initial)}</strong></div><span aria-hidden="true">→</span><div><small>当前决定</small><strong>${e(reflection.final)}</strong></div><p>${e(reflection.change)}</p></section>` : ''}${owner?'<div class="detail-actions"><button class="secondary" data-action="edit-post">编辑购买需求</button><button class="text-button danger" data-action="delete-post">删除这条讨论</button></div>':''}</article>${trialHTML(data,owner)}${evidenceHTML(p,comments)}${discussionHTML(p,comments)}</div><aside class="rail"><section class="guide-card"><div class="eyebrow">DECISION JOURNAL</div><h3>这次购买，走到哪一步了</h3><ol class="timeline"><li class="done"><b>说清购买需求</b><p>${date(p.created_at)} · 发起讨论</p></li><li class="${comments.length?'done':''}"><b>听听不同的理由</b><p>${comments.length} 条建议，结合自己的情况判断</p></li><li class="${p.status!=='considering'?'done':''}"><b>${e(statuses[p.status])}</b><p>${e(reason)}</p></li><li class="${p.feedback?'done':''}"><b>回来分享后续</b><p>${e(p.feedback||'使用之后，或决定不买后，留下新的感受。')}</p></li></ol>${owner?'<button class="primary" data-action="decision">记录我的决定</button><button class="secondary" data-action="feedback">补充后续体验</button>':''}</section><section class="gentle-card"><div class="quote">“</div><h3>建议可以不同，<br>决定留给自己。</h3><p>使用经验为用户自述，不代表已验证购买。</p></section>${p.is_demo?'<p class="rail-note">本帖及带标记的评论、后续反馈均为虚构演示素材，不是实际调研结果。</p>':''}</aside></div>`;
  const form = $('#comment-form');
  if (form) form.addEventListener('submit', async event => {
    event.preventDefault();
    await submit(form, async () => {
      const data = Object.fromEntries(new FormData(form));
      data.parent_id = data.parent_id ? Number(data.parent_id) : null;
      data.sticker ||= null;
      const result = await api(`/posts/${p.id}/comments`, 'POST', data);
      await route(false);
      focusComment(result.comment.id);
      toast(data.parent_id ? '回复已发送' : '建议已发布');
    });
  });
}

async function route(scroll=true) {
  const version=++state.routeVersion, hash=location.hash.slice(1);
  state.view=hash==='mine'?'mine':hash==='feedback'?'feedback':'all';updateAccount();
  if (state.community && !state.user) {
    state.posts = [];
    state.detail = null;
    $('#main').innerHTML = `<div class="journal-welcome">${homeHero()}
      <section class="empty"><h2>欢迎来到买前想想</h2>
      <p>登录后可以浏览讨论、分享建议和记录购买决定。</p>
      <button class="primary" data-action="login">登录</button>
      <button class="secondary" data-action="register">注册账号</button></section></div>`;
    return;
  }
  $('#main').innerHTML='<div class="loading">正在读取讨论…</div>';
  try {
    if(/^post\/\d+$/.test(hash)){const result=await api('/posts/'+hash.split('/')[1]);if(version!==state.routeVersion)return;renderDetail(result);}
    else { const result=await api('/posts');if(version!==state.routeVersion)return;state.posts=result.posts;renderList();}
    if(scroll)window.scrollTo({top:0,behavior:'instant'});
  }catch(err){if(version===state.routeVersion)$('#main').innerHTML=`<div class="empty"><h3>暂时无法打开</h3><p>${e(err.message)}</p><button class="primary" data-action="retry">重新加载</button> <a class="secondary" href="#">返回列表</a></div>`;}
}

function openModal(title,description,body) {
  $('#modal-content').innerHTML=`<div class="dialog-head"><div><h2 id="modal-title">${e(title)}</h2>${description?`<p>${e(description)}</p>`:''}</div><button class="close-btn" data-action="close" aria-label="关闭对话框">×</button></div>${body}`;
  if(!modal.open)modal.showModal();
}

async function submit(form,fn) {
  const button=$('button[type="submit"]',form), error=$('.form-error',form);
  if(button?.disabled)return;
  if(button)button.disabled=true;if(error)error.textContent='';
  try {await fn();}catch(err){if(error)error.textContent=err.message;else toast(err.message);}finally{if(button)button.disabled=false;}
}

function loginModal() {
  if (state.community) {
    if (state.user) {
      openModal('我的账号', state.user.name, '<button class="secondary" data-action="logout">退出当前账号</button>');
    } else {
      communityAccountForm(false);
    }
    return;
  }
  openModal('选择一个演示身份','用不同账号体验发帖者和评论者的视角。',`<div>${[['demo1','林同学','数码与学习用品'],['demo2','陈同学','宿舍生活与日常体验'],['demo3','周同学','兴趣爱好与实用建议']].map(([u,n,t])=>`<button class="account-card" data-action="switch-account" data-username="${u}">${avatar(n)}<span><strong>${n}${state.user?.username===u?' · 当前':''}</strong><small>${t}</small></span><span class="arrow">→</span></button>`).join('')}</div><p class="dialog-note">演示账号为预置测试身份，所有人都可以切换。请勿填写真实隐私信息。模拟案例已单独标注。</p>${state.user?'<button class="secondary" data-action="logout">退出当前账号</button>':''}<div class="form-error" id="login-error" role="alert"></div>`);
}

function communityAccountForm(registering, username = '', status = '') {
  const title = registering ? '注册社区账号' : '登录买前想想';
  const description = registering ? '设置公开昵称、用户名和密码。注册后即可进入社区。' : '使用自己的账号查看社区讨论。';
  const extraFields = registering ? `<label class="form-field">公开昵称<input name="name" maxlength="24" autocomplete="nickname" required></label>` : '';
  openModal(title, description, `<form id="community-account-form">
    ${status ? `<p class="field-hint" role="status">${e(status)}</p>` : ''}
    ${extraFields}
    <label class="form-field">用户名<input name="username" autocomplete="username" minlength="3" maxlength="24"
      pattern="[A-Za-z0-9_]{3,24}" autocapitalize="none" value="${e(username)}" required>
      <span class="field-hint">3 至 24 位字母、数字或下划线</span></label>
    <label class="form-field">密码<input name="password" type="password" maxlength="128"
      autocomplete="${registering ? 'new-password' : 'current-password'}" ${registering ? 'minlength="8"' : ''} required></label>
    ${registering ? '' : '<button class="text-button" type="button" data-action="forgot-password">忘记密码？</button>'}
    <div class="form-error" role="alert"></div>
    <div class="form-actions"><button class="secondary" type="button" data-action="${registering ? 'login' : 'register'}">
      ${registering ? '已有账号' : '注册账号'}</button>
      <button class="primary" type="submit">${registering ? '注册并登录' : '登录'}</button></div></form>`);
  const form = $('#community-account-form');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    await submit(form, async () => {
      const data = Object.fromEntries(new FormData(form));
      const result = await api(registering ? '/register' : '/login', 'POST', data);
      state.user = result.user;
      modal.close();
      await route(false);
      toast(registering ? '账号创建成功' : '已登录');
    });
  });
}

function passwordResetForm(username) {
  openModal('重置密码', '请联系社区管理员领取一次性重置码。重置码 15 分钟内有效。', `<form id="password-reset-form">
    <label class="form-field">用户名<input name="username" autocomplete="username" minlength="3" maxlength="24"
      pattern="[A-Za-z0-9_]{3,24}" autocapitalize="none" value="${e(username)}" required></label>
    <label class="form-field">重置码<input name="code" type="password" maxlength="128" autocomplete="off" required></label>
    <label class="form-field">新密码<input name="password" type="password" minlength="8" maxlength="128"
      autocomplete="new-password" required><span class="field-hint">至少 8 个字符</span></label>
    <label class="form-field">确认新密码<input name="confirm" type="password" minlength="8" maxlength="128"
      autocomplete="new-password" required></label>
    <div class="form-error" role="alert"></div>
    <div class="form-actions"><button class="secondary" type="button" data-action="login">返回登录</button>
      <button class="primary" type="submit">重置密码</button></div></form>`);
  const form = $('#password-reset-form');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    await submit(form, async () => {
      const {confirm, ...data} = Object.fromEntries(new FormData(form));
      if (confirm !== data.password) throw new Error('两次输入的新密码不一致。');
      await api('/reset-password', 'POST', data);
      communityAccountForm(false, data.username, '密码已更新。请使用新密码登录。');
    });
  });
}

function postModal(edit=false) {
  if(!state.user){loginModal();return;}
  const p=edit?state.detail.post:{};
  openModal(edit?'编辑购买需求':'发起一条购买讨论','多说一点你的实际需要，大家才能给出更适合你的建议。',`<form id="post-form"><label class="form-field">想买什么 <input name="title" placeholder="例如：一副适合通勤的降噪耳机" maxlength="80" required value="${e(p.title)}"></label><div class="form-two"><label class="form-field">参考价格（元）<input name="price" type="number" min="0" max="10000000" step="0.01" required placeholder="例如 499" value="${e(p.price)}"></label><label class="form-field">预算（元，可选）<input name="budget" type="number" min="0" max="10000000" step="0.01" placeholder="你愿意花多少" value="${e(p.budget)}"></label></div><label class="form-field">商品分类<select name="category">${options(Object.fromEntries(categories.map(c=>[c,c])),p.category||'数码设备')}</select></label>${edit ? '' : `<label class="form-field">发起时的倾向<select name="starting_stance">${options(startingStances,'undecided')}</select><span class="field-hint">此判断在你作出决定前仅自己可见，方便之后回看是否改变。</span></label>`}<label class="form-field">准备用来做什么<textarea name="purpose" maxlength="1000" required placeholder="使用场景、频率，以及它能解决的问题">${e(p.purpose)}</textarea></label><label class="form-field">想买的理由与犹豫之处<textarea name="reason" maxlength="1000" required placeholder="是实际需要，还是某个功能、优惠让你心动？">${e(p.reason)}</textarea></label><label class="form-field">现在有什么替代品（可选）<textarea name="alternatives" maxlength="1000" placeholder="例如已有设备、借用或租用，也可以稍后补充">${e(p.alternatives)}</textarea></label><div class="form-error" role="alert"></div><div class="form-actions"><button class="secondary" type="button" data-action="close">取消</button><button class="primary" type="submit">${edit?'保存修改':'发布讨论'}</button></div></form>`);
  const form=$('#post-form');form.addEventListener('submit',async ev=>{ev.preventDefault();await submit(form,async()=>{const data=Object.fromEntries(new FormData(form));data.price=Number(data.price);data.budget=data.budget===''?null:Number(data.budget);const result=await api(edit?`/posts/${p.id}`:'/posts',edit?'PATCH':'POST',data);modal.close();if(location.hash===`#post/${result.post.id}`)await route(false);else location.hash=`post/${result.post.id}`;toast(edit?'购买需求已更新':'讨论已发布，欢迎不同的理由');});});
}

function decisionModal(feedback=false) {
  const p=state.detail.post;
  openModal(feedback?'补充后续体验':'记录我的决定',feedback?'买后有没有经常用？没买有没有影响生活？':'参考他人的理由，作出适合自己的选择。',`<form id="decision-form">${feedback?`<label class="form-field">现在的感受<textarea name="feedback" required maxlength="2000" rows="6" placeholder="实际使用和预期有什么不同？">${e(p.feedback)}</textarea></label>`:`<label class="form-field">当前决定<select name="status">${options(statuses,p.status)}</select></label><label class="form-field">决定的理由<textarea name="decision_reason" maxlength="2000" rows="5" placeholder="哪些建议改变了你的想法？你最终看重什么？">${e(p.decision_reason)}</textarea></label>`}<p class="field-hint">${p.is_demo?'当前为模拟案例。补充内容仍属于此演示案例，请勿当作真实研究结果。':'记录会展示在这条讨论的决策记录中。'}</p><div class="form-error" role="alert"></div><div class="form-actions"><button class="secondary" type="button" data-action="close">取消</button><button class="primary" type="submit">保存记录</button></div></form>`);
  const form=$('#decision-form');
  if (!feedback) {
    const helpful = state.detail.comments.filter(c=>c.helpful && c.body && c.author_id!==p.author_id);
    const field = form.querySelector('[name="decision_reason"]').closest('label');
    if (state.detail.trial?.actual != null) {
      const trial = state.detail.trial;
      field.insertAdjacentHTML('afterend', `<div class="reason-sources"><p>你预计使用 ${e(trial.expected)} 次，实际使用 ${e(trial.actual)} 次。</p>
        <button type="button" class="reason-source" data-action="use-trial-result">把试用结果写进理由</button></div>`);
    }
    if (helpful.length) field.insertAdjacentHTML('afterend', `<div class="reason-sources"><p>哪些建议影响了你？点击带入理由，再补充自己的判断。</p>
      ${helpful.slice(0,5).map(c=>`<button type="button" class="reason-source" data-action="use-reason" data-id="${c.id}">${e(c.author_name)}：${e(c.body.slice(0,80))}${c.body.length>80?'…':''}</button>`).join('')}</div>`);
    form.querySelector('.form-actions').insertAdjacentHTML('beforebegin', `<label class="form-field">预约回访日期（可选）
      <input type="date" name="review_on" min="2000-01-01" max="2100-12-31" value="${e(p.review_on || '')}">
      <span class="field-hint">到期后在“我的购买清单”显示提醒；填写后续体验后结束提醒。</span></label>
      <div class="review-presets"><button type="button" class="text-button" data-action="review-preset" data-days="7">一周后</button>
      <button type="button" class="text-button" data-action="review-preset" data-days="30">30 天后</button>
      <button type="button" class="text-button" data-action="review-preset" data-days="clear">取消预约</button></div>`);
  }
  form.addEventListener('submit',async ev=>{ev.preventDefault();await submit(form,async()=>{
    const data=Object.fromEntries(new FormData(form));
    if ('review_on' in data) data.review_on ||= null;
    await api(`/posts/${p.id}`,'PATCH',data);modal.close();await route(false);toast('记录已保存');
  });});
}

function editComment(id) {
  const c=state.detail.comments.find(c=>c.id===id);if(!c)return;
  openModal('编辑建议','让你的理由更清楚。',`<form id="edit-comment-form"><label class="form-field">建议内容<textarea name="body" maxlength="2000" rows="5">${e(c.body)}</textarea></label>${stickerPicker(c.sticker)}<div class="form-two"><label class="form-field">建议类型<select name="stance">${options(stances,c.stance)}</select></label><label class="form-field">使用经验<select name="experience">${options({not_used:'未使用 · 观点参考',used:'用过类似产品'},c.experience)}</select></label></div><div class="form-error" role="alert"></div><div class="form-actions"><button class="secondary" type="button" data-action="close">取消</button><button class="primary" type="submit">保存建议</button></div></form>`);
  const form = $('#edit-comment-form');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    await submit(form, async () => {
      const data = Object.fromEntries(new FormData(form));
      data.sticker ||= null;
      await api(`/comments/${id}`, 'PATCH', data);
      modal.close();
      await route(false);
      focusComment(id);
      toast('建议已更新');
    });
  });
}

function deleteModal(commentId) {
  const p=state.detail.post;
  openModal(commentId?'删除这条建议？':'删除这条讨论？',commentId?'删除后无法在页面中恢复。':'该讨论及其评论、决定和反馈会一起删除。',`<form id="delete-form"><div class="form-error" role="alert"></div><div class="form-actions"><button class="secondary" type="button" data-action="close">保留</button><button class="primary" type="submit">确认删除</button></div></form>`);
  const form=$('#delete-form');form.addEventListener('submit',async ev=>{ev.preventDefault();await submit(form,async()=>{await api(commentId?`/comments/${commentId}`:`/posts/${p.id}`,'DELETE',{});modal.close();if(commentId)await route(false);else location.hash='';toast('已删除');});});
}

document.addEventListener('click', async ev=>{
  const category=ev.target.closest('[data-category]');if(category){state.category=category.dataset.category;document.querySelectorAll('[data-category]').forEach(b=>{b.classList.toggle('active',b===category);b.setAttribute('aria-pressed',String(b===category));});listResults();return;}
  const button=ev.target.closest('[data-action]');if(!button||button.disabled)return;
  const action=button.dataset.action;
  try {
    if(action==='close')modal.close();
    else if(action==='new')postModal();
    else if(action==='edit-post')postModal(true);
    else if(action==='login')loginModal();
    else if(action==='register' && state.community && !state.user)communityAccountForm(true);
    else if(action==='forgot-password' && state.community && !state.user){
      passwordResetForm($('#community-account-form [name="username"]')?.value || '');
    }
    else if(action==='retry')await route(false);
    else if(action==='clear-filters'){state.q='';state.category='全部';state.status='all';state.reviewFilter='all';renderList();}
    else if(action==='switch-account'){
      const buttons=[...modal.querySelectorAll('button')];buttons.forEach(b=>b.disabled=true);
      try{const result=await api('/login','POST',{username:button.dataset.username,password:'ThinkFirst2026!'});state.user=result.user;modal.close();await route(false);toast(`正在以${state.user.name}的身份体验`);}catch(err){$('#login-error').textContent=err.message;}finally{buttons.forEach(b=>b.disabled=false);}
    }
    else if(action==='logout'){await api('/logout','POST',{});state.user=null;modal.close();await route(false);toast('已退出账号');}
    else if (Object.hasOwn(trialTitles, action)) {
      const source = state.detail?.comments.find(comment => comment.id === Number(button.dataset.id));
      trialModal(action, source);
    }
    else if(action==='decision')decisionModal();
    else if(action==='feedback')decisionModal(true);
    else if(action==='export-decision')exportDecision();
    else if(action==='review-filter'){state.reviewFilter=button.dataset.filter;renderList();}
    else if(action==='review-preset'){
      const input=$('#decision-form [name="review_on"]');
      if(button.dataset.days==='clear')input.value='';
      else {const when=new Date();when.setDate(when.getDate()+Number(button.dataset.days));input.value=journal.localDay(when);}
    }
    else if (action === 'use-trial-result') {
      const trial = state.detail?.trial, input = $('#decision-form [name="decision_reason"]');
      if (trial?.actual != null && input) {
        const result = `试用计划：${trial.plan}。预计使用 ${trial.expected} 次，实际使用 ${trial.actual} 次。试后的发现：${trial.note}`;
        if (!input.value.includes(result)) {
          const next = [input.value.trim(), result].filter(Boolean).join('\n');
          if (next.length > input.maxLength) { toast('当前理由太长，请先精简再引用。'); return; }
          input.value = next;
        }
        input.focus();
      }
    }
    else if(action==='use-reason'){
      const c=state.detail.comments.find(c=>c.id===Number(button.dataset.id));
      const input=$('#decision-form [name="decision_reason"]');
      if(c && input){
        const quote=`参考 ${c.author_name} 的建议：“${c.body}”`;
        const next=[input.value.trim(),quote].filter(Boolean).join('\n');
        if(next.length>2000)toast('当前理由太长，请先精简再引用。');
        else {input.value=next;input.focus();}
      }
    }
    else if(action==='reply-comment'){
      const comment = state.detail?.comments.find(item => item.id === Number(button.dataset.id));
      if (comment) setReplyTarget(comment);
    }
    else if(action==='cancel-reply')setReplyTarget(null);
    else if(action==='view-parent')focusComment(Number(button.dataset.id));
    else if(action==='pick-sticker')selectSticker(button.closest('form'), button.dataset.sticker);
    else if(action==='clear-sticker')selectSticker(button.closest('form'), '');
    else if(action==='edit-comment')editComment(Number(button.dataset.id));
    else if(action==='delete-comment')deleteModal(Number(button.dataset.id));
    else if(action==='delete-post')deleteModal();
    else if(action==='helpful'){button.disabled=true;await api(`/comments/${button.dataset.id}`,'PATCH',{helpful:button.dataset.value==='true'});await route(false);}
    else if(action==='about')openModal('买前想想','一个帮大学生理清购买需求的讨论社区。',`<p>这里希望每条建议都说明理由，让购买决定回到个人的真实需求。</p><div class="about-flow"><b>发布需求</b> → <b>参与讨论</b> → <b>记录决定</b> → <b>后续反馈</b></div><p class="dialog-note">${state.community ? '社区开放注册。帖子与评论对已登录的成员可见，请勿发布私人联系方式。' : '课程比赛演示版。预置内容为虚构模拟案例，演示账号可切换。'}</p><button class="primary" data-action="close">了解了</button>`);
  }catch(err){toast(err.message);button.disabled=false;}
});
$('#account-btn').addEventListener('click',loginModal);
$('.skip').addEventListener('click',ev=>{ev.preventDefault();$('#main').focus();});
window.addEventListener('hashchange',()=>route());
modal.addEventListener('click',ev=>{if(ev.target===modal){const r=modal.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)modal.close();}});
async function init(){try{const s=await api('/session');state.user=s.user;state.community=s.community;await route();}catch(err){$('#main').innerHTML=`<div class="empty"><h2>连接尚未就绪</h2><p>${e(err.message)}</p><button class="primary" id="init-retry">重试连接</button></div>`;$('#init-retry').onclick=init;}}
init();
