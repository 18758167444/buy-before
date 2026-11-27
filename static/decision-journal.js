/* Pure, shared rules for the decision card, review queue and plain-text export. */
(function (root) {
  'use strict';
  const stances = {buy:'建议购买', wait:'建议暂缓', alternative:'替代方案', question:'补充信息'};
  const statuses = {considering:'考虑中', bought:'已购买', paused:'暂缓购买', skipped:'决定不买'};
  const stickers = {hold:'先冷静', following:'蹲个后续', thanks:'谢谢建议', agree:'同感', useful:'这条有用', trying:'我去试试'};
  const startingStances = {buy:'倾向购买', wait:'先暂缓', skip:'不买', undecided:'还没判断'};
  function localDay(value = new Date()) {
    return [value.getFullYear(), String(value.getMonth()+1).padStart(2,'0'), String(value.getDate()).padStart(2,'0')].join('-');
  }
  function summarize(post, comments) {
    const remarks = comments.filter(c => c.author_id !== post.author_id && String(c.body || '').trim());
    return {
      participants: new Set(remarks.map(c=>c.author_id)).size,
      statements: remarks.length,
      groups: Object.entries(stances).map(([key,label])=>({key,label,comments:remarks.filter(c=>c.stance===key)})),
      budgetGap: post.budget == null ? null : Math.round((post.price-post.budget)*100)/100
    };
  }
  function isReviewDue(post, today = localDay()) {
    return Boolean(post.review_on && post.review_on <= today && !String(post.feedback || '').trim());
  }
  function personalCounts(posts, authorId, today = localDay()) {
    const own = posts.filter(p=>p.author_id===authorId);
    return {total:own.length,
      pending:own.filter(p=>['considering','paused'].includes(p.status) && !p.feedback).length,
      due:own.filter(p=>isReviewDue(p,today)).length,
      completed:own.filter(p=>String(p.feedback || '').trim()).length};
  }
  function decisionReflection(post) {
    const initial = startingStances[post.starting_stance];
    if (!initial) return null;
    const final = statuses[post.status] || post.status;
    if (post.status === 'considering') return {initial, final:'尚未作决定', change:'讨论还在进行'};
    const finalDirection = {bought:'buy', paused:'wait', skipped:'skip'}[post.status];
    const change = post.starting_stance === 'undecided' ? '从暂不确定到新的决定'
      : finalDirection === post.starting_stance ? '初步判断与最终决定一致' : '经过讨论后有了变化';
    return {initial, final, change};
  }
  function trialLines(trial) {
    if (!trial) return [];
    const lines = ['买前小实验（作者自述）', `试用计划：${trial.plan}`, `预计使用：${trial.expected} 次`];
    if (trial.source_comment_id != null) lines.push(`建议来源：原评论 #${trial.source_comment_id}`);
    if (trial.actual == null) lines.push('等待记录结果');
    else lines.push(`实际使用：${trial.actual} 次`, `试用发现：${trial.note}`);
    return [...lines, ''];
  }
  function exportText(post, comments, url, trial = null) {
    const s = summarize(post,comments);
    const reflection = decisionReflection(post);
    const lines = [
      '买前想想 · 购买思考记录', post.title,
      post.is_demo ? '来源：模拟案例；本帖及后续用于功能演示，不是用户研究结果。' : '来源：用户自行填写；使用经验未经购买认证。',
      url ? `讨论链接：${url}` : '', '',
      '一、我的需求', `参考价格：${post.price} 元`, `预算：${post.budget == null ? '未填写' : post.budget+' 元'}`,
      `用途：${post.purpose}`, `想买的理由与犹豫：${post.reason}`, `已有替代品：${post.alternatives || '未填写'}`, '',
      ...(reflection ? [`发起时倾向：${reflection.initial}`, `当前决定：${reflection.final}`, `判断回看：${reflection.change}`, ''] : []),
      '二、讨论依据', `${s.participants} 位其他参与者，${s.statements} 条文字发言。`,
      '按发言者自选类型整理，并非 AI 判断；同一人可多次发言，不是投票或购买建议。',
      ...comments.map((c,i)=>[`${i+1}. ${c.author_name} · ${stances[c.stance] || '补充信息'}${c.is_demo ? ' · 模拟评论' : ''}`,
        `   原评论编号：${c.id}${c.parent_id ? '，回复编号：'+c.parent_id : ''}`,
        c.body || '', c.sticker ? `[表情包：${stickers[c.sticker] || '表情'}]` : '',
        c.experience==='used' ? '   用过类似产品（用户自述）' : '   未使用（观点参考）',
        c.helpful ? '   作者觉得有帮助' : ''].filter(Boolean).join('\n')),
      comments.length ? '' : '暂无评论。', '', ...trialLines(trial), '三、我的决定',
      `当前状态：${statuses[post.status] || post.status}`, `决定理由：${post.decision_reason || '尚未填写'}`,
      `预约回访：${post.review_on || '未设置'}`, '', '四、后续体验', post.feedback || '尚未反馈', '',
      '本记录仅保存需求与讨论，不代表已验证商品评价或真实节省金额。'
    ];
    return lines.join('\n');
  }
  const api = {localDay, summarize, isReviewDue, personalCounts, decisionReflection, exportText};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.DecisionJournal = api;
})(globalThis);
