"""Exercise the decision journal through two real browser sessions, using only a temp DB."""
from contextlib import contextmanager
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts'
BASE = 'http://127.0.0.1:8767'
checks = []


def passed(name):
    checks.append(name)
    print('PASS:', name, flush=True)


def login(page, user):
    page.locator('#account-btn').click()
    page.locator(f'[data-username="{user}"]').click()
    expect(page.locator('#modal')).not_to_be_visible()
    expect(page.locator('#main .loading')).to_have_count(0)


@contextmanager
def server():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='buybefore-journal-') as tmp:
        env = {**os.environ, 'PORT':'8767', 'BUYBEFORE_DB':str(Path(tmp)/'test.sqlite')}
        with (OUT/'journal-server.log').open('w', encoding='utf-8') as log:
            proc = subprocess.Popen([sys.executable,'app.py'], cwd=ROOT, env=env, stdout=log, stderr=log)
            try:
                for _ in range(80):
                    try:
                        urllib.request.urlopen(BASE+'/api/session', timeout=1).close()
                        break
                    except Exception:
                        time.sleep(.2)
                else:
                    raise RuntimeError('Test server did not start')
                yield
            finally:
                proc.terminate()
                proc.wait(timeout=10)


def run():
    with server(), sync_playwright() as pw:
        browser = pw.chromium.launch()
        owner = browser.new_context(viewport={'width':1440,'height':1000})
        peer = browser.new_context(viewport={'width':1440,'height':1000})
        a, b = owner.new_page(), peer.new_page()
        errors = []
        a.on('pageerror',lambda e:errors.append(str(e)))
        b.on('pageerror',lambda e:errors.append(str(e)))
        a.goto(BASE)
        login(a,'demo1')
        a.locator('#main [data-action="new"]').click()
        form=a.locator('#post-form')
        for key,value in dict(title='回访验证耳机',price='499',budget='400',purpose='每天通勤',
                              reason='担心长时间夹头',alternatives='旧耳机与借用').items():
            form.locator(f'[name="{key}"]').fill(value)
        form.get_by_role('button',name='发布讨论',exact=True).click()
        expect(a.locator('.detail-title h1')).to_have_text('回访验证耳机')
        expect(a.locator('.detail-meta .sample-label')).to_have_text('模拟案例')
        expect(a.locator('.budget-check')).to_contain_text('99')
        link=a.url
        b.goto(link)
        login(b,'demo2')
        form=b.locator('#comment-form')
        form.locator('[name="body"]').fill('<img src=x onerror=alert(1)>先去试戴半小时。')
        form.locator('[name="stance"]').select_option('wait')
        form.locator('[name="experience"]').select_option('used')
        form.get_by_role('button',name='发布建议',exact=True).click()
        expect(b.locator('.evidence-intro')).to_contain_text('1 位其他参与者 · 1 条文字发言')
        expect(b.locator('.evidence-wait .evidence-quote')).to_contain_text('用过类似产品 · 用户自述')
        expect(b.locator('.evidence-wait .evidence-quote')).to_contain_text('模拟评论')
        expect(b.locator('.evidence-quote img')).to_have_count(0)
        b.locator('.comment [data-action="reply-comment"]').first.click()
        b.locator('#comment-form [name="body"]').fill('也可以先借用同学的耳机。')
        b.locator('#comment-form [name="stance"]').select_option('alternative')
        b.get_by_role('button',name='发送回复',exact=True).click()
        expect(b.locator('.evidence-intro')).to_contain_text('1 位其他参与者 · 2 条文字发言')
        b.locator('#comment-form .sticker-picker summary').click()
        b.locator('#comment-form [data-sticker="hold"]').click()
        b.get_by_role('button',name='发布建议',exact=True).click()
        expect(b.locator('.comment')).to_have_count(3)
        expect(b.locator('.evidence-intro')).to_contain_text('1 位其他参与者 · 2 条文字发言')
        b.locator('.evidence-wait .evidence-quote').click()
        assert b.evaluate('document.activeElement.classList.contains("comment")')
        passed('评论串、表情、去重人数、原话跳转和文字转义')
        a.reload()
        a.locator('.comment [data-action="helpful"]').first.click()
        expect(a.locator('.helpful-badge')).to_have_count(1)
        a.get_by_role('button',name='去记录决定',exact=True).click()
        a.locator('#decision-form [data-action="use-reason"]').click()
        assert '先去试戴' in a.locator('[name="decision_reason"]').input_value()
        a.locator('#decision-form [name="status"]').select_option('paused')
        a.locator('#decision-form [name="review_on"]').fill(date.today().isoformat())
        a.locator('#decision-form button[type="submit"]').click()
        expect(a.locator('.review-note.due')).to_contain_text('到了回访时间')
        a.goto(BASE+'/#mine')
        a.locator('[data-filter="due"]').click()
        expect(a.locator('.post-card')).to_have_count(1)
        a.locator('.post-card').click()
        with a.expect_download() as download_info:
            a.get_by_role('button',name='导出思考记录 ↓',exact=True).click()
        download=download_info.value
        output=OUT/'journal-export.txt'
        download.save_as(output)
        content=output.read_text(encoding='utf-8-sig')
        for expected in ['模拟案例','模拟评论','先去试戴','作者觉得有帮助','先冷静',date.today().isoformat()]:
            assert expected in content, expected
        passed('引用有帮助的建议、保存预约、到期队列和真实下载')
        a.screenshot(path=str(OUT/'journal-detail.png'),full_page=True)
        a.get_by_role('button',name='去写后续',exact=True).click()
        a.locator('#decision-form [name="feedback"]').fill('模拟回访：试戴后发现夹头，继续使用旧耳机。')
        a.locator('#decision-form button[type="submit"]').click()
        expect(a.locator('.review-note')).to_contain_text('已留下后续')
        a.reload()
        expect(a.locator('.timeline')).to_contain_text('发现夹头')
        a.goto(BASE+'/#mine')
        expect(a.locator('[data-filter="due"] strong')).to_have_text('0')
        a.locator('[data-filter="due"]').click()
        expect(a.get_by_role('button',name='清除筛选',exact=True)).to_be_visible()
        a.get_by_role('button',name='清除筛选',exact=True).click()
        expect(a.locator('.post-card')).to_have_count(3)
        a.screenshot(path=str(OUT/'journal-mine.png'),full_page=True)
        passed('填写后续结束提醒，刷新仍保留，空筛选可恢复')
        # Add a long thread to prove the owner controls remain near the title on mobile.
        a.goto(link)
        a.evaluate('''async () => {
          const s=await (await fetch('/api/session')).json();
          for(let i=0;i<15;i++) await fetch('/api/posts/'+location.hash.split('/')[1]+'/comments',{
            method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':s.csrf_token},
            body:JSON.stringify({body:'模拟长讨论 '+i,stance:'question',experience:'not_used'})});
        }''')
        a.set_viewport_size({'width':390,'height':844})
        a.reload()
        expect(a.locator('.comment')).to_have_count(18)
        expect(a.get_by_role('button',name='去记录决定',exact=True)).to_be_in_viewport()
        assert a.evaluate('document.documentElement.scrollWidth<=innerWidth')
        a.screenshot(path=str(OUT/'journal-mobile.png'),full_page=True)
        a.get_by_role('button',name='去记录决定',exact=True).click()
        a.get_by_role('button',name='一周后',exact=True).click()
        assert a.locator('[name="review_on"]').input_value()>date.today().isoformat()
        a.get_by_role('button',name='取消预约',exact=True).click()
        a.locator('#decision-form button[type="submit"]').click()
        expect(a.locator('.review-note')).to_have_count(0)
        passed('390px手机长讨论中顶部操作可见，日期快捷选择和取消预约')
        assert not errors,errors
        passed('新功能浏览器无未捕获异常')
        browser.close()
    (OUT/'journal-browser-results.json').write_text(json.dumps({
        'status':'passed','checks':checks,'count':len(checks),
        'note':'临时模拟数据库上的自动化检查，不是真人试用。'
    },ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    run()
