"""Exercise the purchase trial in Chromium with two accounts and a disposable database."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sys
import tempfile
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import create_app


@contextmanager
def demo_server():
    with tempfile.TemporaryDirectory(prefix='buybefore-trial-') as directory:
        app = create_app({'DATABASE': str(Path(directory) / 'demo.sqlite'), 'SECRET_KEY': 'browser-test'})
        with make_server('127.0.0.1', 0, app, threaded=True) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield f'http://127.0.0.1:{server.server_port}'
            finally:
                server.shutdown()
                worker.join()


def login(page, base, username):
    page.goto(base)
    page.locator('#account-btn').click()
    page.locator(f'[data-username="{username}"]').click()
    expect(page.locator('#modal')).not_to_be_visible()


def create_discussion(page, base, title):
    page.goto(base)
    page.locator('#main [data-action="new"]').click()
    form = page.locator('#post-form')
    fields = {'title': title, 'price': '1999', 'starting_stance': 'wait',
              'purpose': '上课记笔记', 'reason': '担心买回来会闲置'}
    for field, value in fields.items():
        control = form.locator(f'[name="{field}"]')
        if field == 'starting_stance':
            control.select_option(value)
        else:
            control.fill(value)
    expect(form.locator('[name="alternatives"]')).not_to_have_attribute('required', '')
    form.locator('button[type="submit"]').click()
    expect(page.locator('.detail-title h1')).to_have_text(title)
    expect(page.locator('.detail-meta')).to_contain_text('模拟案例')
    expect(page.locator('.stance-reflection')).to_contain_text('发起时倾向先暂缓')
    expect(page.locator('.stance-reflection')).to_contain_text('讨论还在进行')
    return page.url


def start_trial(page, entry, plan, expected, source=None):
    entry.click()
    form = page.locator('#trial-form')
    if source is not None:
        expect(form.locator('[name="plan"]')).to_have_value(source)
    form.locator('[name="plan"]').fill(plan)
    form.locator('[name="expected"]').fill(str(expected))
    form.locator('button[type="submit"]').click()
    expect(page.locator('#purchase-trial')).to_contain_text(plan)


def check_mobile(page, section, out):
    page.set_viewport_size({'width': 390, 'height': 844})
    for theme in ('light', 'dark'):
        if page.locator('html').get_attribute('data-theme') != theme:
            page.locator('#theme-toggle').click()
        expect(page.locator('html')).to_have_attribute('data-theme', theme)
        section.scroll_into_view_if_needed()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), theme
        section.screenshot(path=str(out / f'trial-card-390-{theme}.png'))


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    checks = []
    errors = []
    with demo_server() as base, sync_playwright() as pw:
        browser = pw.chromium.launch()
        author = browser.new_context(viewport={'width': 1280, 'height': 900}, accept_downloads=True)
        visitor = browser.new_context(viewport={'width': 1280, 'height': 900})
        owner, peer = author.new_page(), visitor.new_page()
        for page in (owner, peer):
            page.on('pageerror', lambda error: errors.append(str(error)))
        login(owner, base, 'demo1')
        login(peer, base, 'demo2')

        create_discussion(owner, base, '上课记笔记，真的需要平板吗？')
        expect(owner.locator('.comment')).to_have_count(0)
        section = owner.locator('#purchase-trial')
        start_trial(owner, section.locator('[data-action="start-trial"]'), '用旧电脑记一周笔记，看能否跟上课堂。', 3)
        expect(section.locator('[data-action="finish-trial"]')).to_be_visible()
        checks.append('零回复、替代品留空时可从自己的想法发起实验')

        url = create_discussion(owner, base, '为了课堂笔记，要不要买平板？')
        peer.goto(url)
        expect(peer.locator('[data-action="start-trial"]')).to_have_count(0)
        expect(peer.locator('.stance-reflection')).to_have_count(0)
        comment = '可以先借室友的平板上一周课，记下真正用到的次数。'
        peer.locator('#comment-form [name="body"]').fill(comment)
        peer.locator('#comment-form [name="stance"]').select_option('alternative')
        peer.locator('#comment-form [name="experience"]').select_option('used')
        peer.locator('#comment-form button[type="submit"]').click()
        expect(peer.locator('.comment-body')).to_have_text(comment)
        owner.reload()
        plan = '借室友的平板一周，用来记课堂笔记。'
        note = '这周的课主要在机房，纸笔已经够用。下学期有手写作业时再考虑。'
        first_plan = '借一台平板上两节课，看看是否习惯。'
        first_note = '待核对的使用记录。'
        start_trial(owner, owner.locator('.comment [data-action="start-trial"]'), first_plan, 2, comment)
        peer.reload()
        peer_section = peer.locator('#purchase-trial')
        expect(peer_section).to_contain_text(first_plan)
        expect(peer_section.locator('[data-action="edit-trial-plan"], [data-action="finish-trial"]')).to_have_count(0)
        checks.append('可从同学的原建议发起实验，改写计划且其他成员只能查看')

        section.locator('[data-action="edit-trial-plan"]').click()
        form = owner.locator('#trial-form')
        expect(form.locator('[name="plan"]')).to_have_value(first_plan)
        expect(form.locator('[name="expected"]')).to_have_value('2')
        form.locator('[name="plan"]').fill(plan)
        form.locator('[name="expected"]').fill('4')
        form.locator('button[type="submit"]').click()
        expect(section).to_contain_text(plan)
        owner.reload()
        peer.reload()
        for visible_section in (section, peer_section):
            expect(visible_section).to_contain_text(plan)
            expect(visible_section).to_contain_text(re.compile(r'4\s*次'))

        section.locator('[data-action="finish-trial"]').click()
        form.locator('[name="actual"]').fill('1')
        form.locator('[name="note"]').fill(first_note)
        form.locator('button[type="submit"]').click()
        expect(section).to_contain_text(first_note)
        expect(section.locator('[data-action="edit-trial-plan"]')).to_have_count(0)
        section.locator('[data-action="edit-trial-result"]').click()
        expect(form.locator('[name="actual"]')).to_have_value('1')
        expect(form.locator('[name="note"]')).to_have_value(first_note)
        expect(form.locator('[name="expected"]:enabled, [name="plan"]:enabled')).to_have_count(0)
        form.locator('[name="actual"]').fill('0')
        form.locator('[name="note"]').fill(note)
        form.locator('button[type="submit"]').click()
        expect(section).to_contain_text(note)
        owner.reload()
        expect(section).to_contain_text(plan)
        expect(section).to_contain_text(note)
        expect(section).to_contain_text(re.compile(r'0\s*次'))
        expect(section).to_contain_text(re.compile(r'4\s*次'))
        expect(owner.locator('.detail-meta .status')).to_have_text('考虑中')
        expect(owner.locator('.stance-reflection')).to_contain_text('尚未作决定')
        section.locator('[data-action="view-parent"]').click()
        expect(owner.locator('.comment')).to_be_focused()
        section.locator('[data-action="decision"]').click()
        expect(owner.locator('#decision-form [name="status"]')).to_have_value('considering')
        owner.locator('#decision-form [data-action="use-trial-result"]').click()
        decision_reason = owner.locator('#decision-form [name="decision_reason"]').input_value()
        assert note in decision_reason and '4' in decision_reason and '0' in decision_reason
        owner.keyboard.press('Escape')
        peer.reload()
        expect(peer.locator('#purchase-trial')).to_contain_text(note)
        expect(peer.locator('#purchase-trial [data-action="decision"]')).to_have_count(0)
        expect(peer_section.locator('[data-action="edit-trial-plan"], [data-action="edit-trial-result"]')).to_have_count(0)
        expect(peer_section).not_to_contain_text(first_note)
        checks.append('作者可修改进行中的计划和更正结果；两端刷新同步，完成后预计次数锁定')
        checks.append('实际零次、预计四次、原建议与心得刷新后保留，购买决定保持原值')

        owner.locator('.detail-title h1').click()
        section.screenshot(path=str(out / 'trial-card-desktop.png'))
        check_mobile(owner, section, out)
        checks.append('390 像素亮色与深色实验卡均无横向溢出')
        section.locator('[data-action="decision"]').click()
        owner.locator('#decision-form [name="status"]').select_option('paused')
        owner.locator('#decision-form [name="decision_reason"]').fill('试用后先暂缓购买。')
        owner.locator('#decision-form button[type="submit"]').click()
        expect(owner.locator('.stance-reflection')).to_contain_text('初步判断与最终决定一致')
        owner.set_viewport_size({'width': 1280, 'height': 900})
        owner.locator('.stance-reflection').screenshot(path=str(out / 'stance-reflection-desktop.png'))
        peer.reload()
        expect(peer.locator('.stance-reflection')).to_contain_text('发起时倾向先暂缓')
        expect(peer.locator('.stance-reflection')).to_contain_text('初步判断与最终决定一致')
        owner.set_viewport_size({'width': 390, 'height': 844})
        owner.locator('.stance-reflection').scroll_into_view_if_needed()
        assert owner.evaluate('document.documentElement.scrollWidth <= innerWidth')
        owner.locator('.stance-reflection').screenshot(path=str(out / 'stance-reflection-mobile.png'))
        owner.set_viewport_size({'width': 1280, 'height': 900})
        checks.append('初始倾向在决定前只对作者可见，决定后可回看并在手机布局中完整呈现')
        with owner.expect_download() as event:
            owner.locator('[data-action="export-decision"]').click()
        output = out / 'trial-export.txt'
        event.value.save_as(output)
        content = output.read_text(encoding='utf-8-sig')
        for expected in ('买前小实验', plan, note, comment, '模拟', '发起时倾向：先暂缓', '当前决定：暂缓购买'):
            assert expected in content, f'Export omitted {expected!r}'
        assert re.search(r'0\s*次', content) and re.search(r'4\s*次', content)
        assert first_note not in content and first_plan not in content
        checks.append('真实下载仅含当前实验计划与结果，并保留原建议和模拟标识')
        assert not errors, errors
        browser.close()
    result = {'status': 'passed', 'checks': checks, 'fixture': '本地模拟数据，非真人试用'}
    (out / 'trial-browser-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    for check in checks:
        print('PASS:', check)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'artifacts')
    run(parser.parse_args().out)
