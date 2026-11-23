"""Real browser regression checks. Uses an isolated database, never the demo DB."""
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
OUT.mkdir(exist_ok=True)
BASE = 'http://127.0.0.1:8766'
checks = []

def passed(name):
    checks.append(name)
    print('PASS:', name, flush=True)

def login(page, username):
    page.locator('#account-btn').click()
    page.locator(f'[data-username="{username}"]').click()
    expect(page.locator('#modal')).not_to_be_visible()
    expect(page.locator('#main .loading')).to_have_count(0)

def run():
    with tempfile.TemporaryDirectory(prefix='buybefore-browser-') as tmp:
        env = {**os.environ, 'PORT': '8766', 'BUYBEFORE_DB': str(Path(tmp) / 'test.sqlite')}
        log = open(OUT / 'browser-server.log', 'w', encoding='utf-8')
        proc = subprocess.Popen([sys.executable, 'app.py'], cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(BASE+'/api/session', timeout=1).close()
                    break
                except Exception:
                    time.sleep(.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                a = browser.new_context(viewport={'width':1440,'height':1000}, device_scale_factor=1)
                b = browser.new_context(viewport={'width':1440,'height':1000})
                page = a.new_page(); peer = b.new_page(); errors=[]
                page.on('pageerror',lambda err:errors.append(str(err)))
                peer.on('pageerror',lambda err:errors.append(str(err)))
                page.goto(BASE)
                expect(page.locator('.post-card')).to_have_count(6)
                first_title = page.locator('.post-card h3').first.inner_text()
                assert '平板' in first_title, 'Newest date must be first: '+first_title
                passed('首页按实际创建时间排序，6条模拟案例可见')
                page.screenshot(path=str(OUT/'home.png'), full_page=True)
                page.get_by_label('搜索商品或需求').fill('耳机')
                expect(page.locator('.post-card')).to_have_count(1)
                page.get_by_label('搜索商品或需求').fill('不存在的商品xyz')
                expect(page.get_by_text('暂时没有符合条件的讨论')).to_be_visible()
                page.get_by_role('button',name='清除筛选',exact=True).click()
                page.locator('[data-category="宿舍生活"]').click()
                expect(page.locator('.post-card')).to_have_count(2)
                page.locator('[data-category="全部"]').click()
                passed('搜索、分类及无结果恢复')
                login(page,'demo1')
                page.locator('#main [data-action="new"]').click()
                form=page.locator('#post-form')
                form.locator('[name="title"]').fill('浏览器验证：通勤耳机')
                form.locator('[name="price"]').fill('499')
                form.locator('[name="budget"]').fill('600')
                form.locator('[name="purpose"]').fill('每天乘公交听课，需要降低环境噪声。')
                form.locator('[name="reason"]').fill('想改善听课体验，也担心长时间佩戴不舒服。')
                form.locator('[name="alternatives"]').fill('现有有线耳机，还可以先去店里试戴。')
                form.get_by_role('button',name='发布讨论',exact=True).click()
                expect(page.locator('.detail-title h1')).to_have_text('浏览器验证：通勤耳机')
                post_url=page.url
                page.reload()
                expect(page.locator('.detail-title h1')).to_have_text('浏览器验证：通勤耳机')
                passed('登录、发帖和刷新持久化')
                peer.goto(post_url);login(peer,'demo2')
                expect(peer.get_by_role('button',name='编辑购买需求')).to_have_count(0)
                xss='<img src=x onerror="window.__xss=1">先去店里试戴半小时。'
                peer.locator('#comment-form [name="body"]').fill(xss)
                peer.locator('#comment-form [name="stance"]').select_option('wait')
                peer.locator('#comment-form [name="experience"]').select_option('used')
                peer.get_by_role('button',name='发布建议',exact=True).click()
                expect(peer.locator('.comment-body')).to_have_text(xss)
                assert peer.evaluate('window.__xss') is None
                assert peer.locator('.comment-body img').count()==0
                page.reload();expect(page.locator('.comment-body')).to_have_text(xss)
                passed('独立浏览器账号共享评论，文本不会执行HTML')
                page.get_by_role('button',name='标记有帮助',exact=True).click()
                expect(page.locator('.helpful-badge')).to_have_text('作者觉得有帮助')
                page.get_by_role('button',name='记录我的决定',exact=True).click()
                page.locator('#decision-form [name="status"]').select_option('paused')
                page.locator('#decision-form [name="decision_reason"]').fill('先试戴，再决定，不仅看价格。')
                page.locator('#decision-form button[type="submit"]').click()
                expect(page.locator('.detail-meta .status')).to_have_text('暂缓购买')
                page.get_by_role('button',name='补充后续体验',exact=True).click()
                page.locator('#decision-form [name="feedback"]').fill('模拟测试：试戴后发现夹头，继续使用原来的耳机。')
                page.locator('#decision-form button[type="submit"]').click()
                expect(page.locator('.timeline')).to_contain_text('试戴后发现夹头')
                passed('有帮助标记、作者决定和后续反馈')
                # Error test must leave the draft intact and not append a fake comment.
                peer.reload();expect(peer.locator('#comment-form')).to_be_visible()
                peer.route('**/api/posts/*/comments',lambda route:route.abort())
                peer.locator('#comment-form [name="body"]').fill('断网时不要丢失这条输入')
                peer.get_by_role('button',name='发布建议',exact=True).click()
                expect(peer.locator('#comment-form .form-error')).to_contain_text('无法连接')
                expect(peer.locator('#comment-form [name="body"]')).to_have_value('断网时不要丢失这条输入')
                expect(peer.locator('.comment')).to_have_count(1)
                peer.unroute('**/api/posts/*/comments')
                passed('断网提交不假报成功，草稿保留')
                peer.locator('[data-action="edit-comment"]').click()
                peer.locator('#edit-comment-form textarea').fill('更新建议：试戴时也关注夹头程度。')
                peer.locator('#edit-comment-form button[type="submit"]').click()
                expect(peer.locator('.comment-body')).to_have_text('更新建议：试戴时也关注夹头程度。')
                peer.locator('[data-action="delete-comment"]').click()
                peer.get_by_role('button',name='确认删除',exact=True).click()
                expect(peer.locator('.comment')).to_have_count(0)
                passed('评论作者编辑与删除')
                page.reload();expect(page.locator('.detail-title h1')).to_be_visible()
                page.get_by_role('button',name='编辑购买需求').click()
                page.locator('#post-form [name="title"]').fill('浏览器验证：更新后的需求')
                page.locator('#post-form button[type="submit"]').click()
                expect(page.locator('.detail-title h1')).to_have_text('浏览器验证：更新后的需求')
                page.get_by_role('button',name='删除这条讨论').click()
                page.get_by_role('button',name='确认删除',exact=True).click()
                expect(page.locator('.post-card')).to_have_count(6)
                passed('帖子作者编辑、删除及返回列表')
                page.goto(BASE+'/#post/1');expect(page.locator('.detail-title h1')).to_contain_text('平板')
                original_url=page.url
                page.locator('.skip').focus()
                page.keyboard.press('Enter')
                page.wait_for_timeout(150)
                assert page.url==original_url, 'Skip link must preserve current detail route'
                assert page.evaluate('document.activeElement.id')=='main'
                passed('键盘跳到内容保留当前页面并聚焦正文')
                page.screenshot(path=str(OUT/'detail.png'),full_page=True)
                page.goto(BASE+'/#mine');expect(page.locator('.post-card')).to_have_count(2)
                page.goto(BASE+'/#feedback');expect(page.locator('.post-card')).to_have_count(1)
                passed('个人清单和后续反馈筛选')
                mobile=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,device_scale_factor=1)
                m=mobile.new_page();m.goto(BASE);expect(m.locator('.post-card')).to_have_count(6)
                assert m.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'mobile horizontal overflow'
                m.screenshot(path=str(OUT/'mobile.png'),full_page=True)
                login(m,'demo3');m.locator('#main [data-action="new"]').click()
                expect(m.locator('#post-form button[type="submit"]')).to_be_attached()
                assert m.evaluate('document.querySelector("dialog").getBoundingClientRect().width <= innerWidth')
                m.get_by_role('button',name='关闭对话框').click()
                passed('390px手机页面、登录与表单可用且无横向溢出')
                theme = m.get_by_role('button', name='深色主题')
                expect(theme).to_have_attribute('aria-pressed', 'false')
                expect(m.locator('.post-card').first).to_be_in_viewport(ratio=.6)
                theme.focus()
                m.keyboard.press('Space')
                expect(m.locator('html')).to_have_attribute('data-theme', 'dark')
                m.reload()
                expect(theme).to_have_attribute('aria-pressed', 'true')
                m.goto(BASE+'/#mine')
                expect(m.locator('.personal-review')).to_be_visible()
                expect(m.locator('html')).to_have_attribute('data-theme', 'dark')
                theme.click()
                expect(m.locator('html')).to_have_attribute('data-theme', 'light')
                passed('键盘切换主题，刷新与导航后保留选择，手机首帖位于首屏')
                assert not errors,errors
                passed('浏览器无未捕获JavaScript异常')
                browser.close()
        finally:
            proc.terminate();proc.wait(timeout=10);log.close()
    (OUT/'browser-results.json').write_text(json.dumps({'status':'passed','checks':checks,'count':len(checks),'note':'自动化浏览器验证，不是学生试用调研'},ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    run()
