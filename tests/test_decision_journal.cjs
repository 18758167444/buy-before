const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const modulePath = path.join(__dirname, '../static/decision-journal.js');
test('decision journal module exists', () => assert.ok(fs.existsSync(modulePath)));
const journal = fs.existsSync(modulePath) ? require(modulePath) : {};
const post = {id:1, author_id:1, title:'模拟耳机', price:499, budget:400,
  purpose:'通勤', reason:'担心闲置', alternatives:'旧耳机', status:'paused',
  decision_reason:'先试戴', review_on:'2026-11-12', feedback:'', is_demo:true};
const comments = [
  {id:1, author_id:2, author_name:'甲', body:'先试戴', stance:'wait', experience:'used', helpful:true},
  {id:2, author_id:2, author_name:'甲', body:'也可以借用', stance:'alternative', parent_id:1},
  {id:3, author_id:1, author_name:'作者', body:'谢谢，我会去', stance:'buy'},
  {id:4, author_id:3, author_name:'乙', body:'', sticker:'hold', stance:'wait'}
];
test('summary distinguishes people from statements and excludes self and sticker-only replies', () => {
  const s = journal.summarize(post, comments);
  assert.equal(s.participants, 1);
  assert.equal(s.statements, 2);
  assert.equal(s.groups.find(g=>g.key==='wait').comments[0].id, 1);
  assert.equal(s.groups.find(g=>g.key==='buy').comments.length, 0);
  assert.equal(s.budgetGap, 99);
  assert.equal(journal.summarize({...post,budget:null}, []).budgetGap, null);
  assert.equal(journal.summarize({...post,budget:0}, []).budgetGap, 499);
});
test('review queue uses calendar dates, excludes completed feedback and honors owner filtering', () => {
  assert.equal(journal.isReviewDue(post, '2026-11-11'), false);
  assert.equal(journal.isReviewDue(post, '2026-11-12'), true);
  assert.equal(journal.isReviewDue({...post,feedback:'已试戴'}, '2026-11-13'), false);
  assert.equal(journal.isReviewDue({...post,review_on:null}, '2026-11-13'), false);
  const counts = journal.personalCounts([post,{...post,id:2,author_id:2},{...post,id:3,feedback:'完成'}],1,'2026-11-12');
  assert.deepEqual(counts, {total:2,pending:1,due:1,completed:1});
});
test('export preserves source remarks, simulation labels, links and sticker-only comments', () => {
  const result = journal.exportText(post, comments, 'https://example.test/#post/1');
  for (const expected of ['模拟案例','先试戴','也可以借用','作者觉得有帮助','先冷静','2026-11-12','https://example.test/#post/1']) {
    assert.ok(result.includes(expected), expected);
  }
  assert.ok(result.includes('并非 AI 判断'));
  assert.ok(journal.exportText({...post,is_demo:false}, [{...comments[0],is_demo:true}], '').includes('模拟评论'));
});

test('export includes trial forecast, linked advice and zero-use result without changing decision', () => {
  const trial = {plan:'借平板一周记笔记', expected:4, actual:0, note:'一周只用了纸笔', source_comment_id:2};
  const result = journal.exportText(post, comments, '', trial);
  for (const expected of ['借平板一周记笔记','预计使用：4 次','实际使用：0 次','一周只用了纸笔','原评论 #2','暂缓购买']) {
    assert.ok(result.includes(expected), expected);
  }
  assert.ok(!journal.exportText(post, comments, '').includes('买前小实验'));
  const pending = journal.exportText({...post,alternatives:''}, [], '', {...trial,actual:null,note:null,source_comment_id:null});
  assert.ok(pending.includes('等待记录结果'));
  assert.ok(pending.includes('已有替代品：未填写'));
  assert.ok(!pending.includes('实际使用：0 次'));
});

test('export records the initial stance alongside the final decision', () => {
  const result = journal.exportText({...post, starting_stance:'wait', status:'paused'}, [], '');
  assert.ok(result.includes('发起时倾向：先暂缓'));
  assert.ok(result.includes('当前决定：暂缓购买'));
  assert.ok(result.includes('初步判断与最终决定一致'));
});
