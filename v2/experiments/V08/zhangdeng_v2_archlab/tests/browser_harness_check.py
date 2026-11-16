from pathlib import Path
from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread

root=Path(__file__).resolve().parents[1]
path=root/'reference'/'tauri_frontend_browser_harness.html'
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root/"reference")))
Thread(target=server.serve_forever,daemon=True).start()
logs=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1100,'height':720},device_scale_factor=1)
    page.on('pageerror',lambda exc: logs.append(str(exc)))
    page.set_content(path.read_text(encoding="utf-8"),wait_until="load")
    page.wait_for_selector('button[data-page="工作空间"]',timeout=20000)
    page.screenshot(path=str(root/'evidence'/'tauri_frontend_home_browser_only.png'), full_page=True)
    assert page.locator('h1').inner_text()=='掌灯'
    page.locator('button[data-page="工作空间"]').click()
    page.locator('#draft-input').fill('演示｜资料归档')
    page.locator('button[data-action="preview-work"]').click()
    assert '未保存修改不在本次预览内' in page.locator('#result-text').inner_text()
    assert '研究与资料整理' in page.locator('#result-text').inner_text()
    page.locator('button[data-action="save"]').click()
    page.locator('button[data-action="preview-work"]').click()
    assert '资料归档' in page.locator('#result-text').inner_text()
    assert '未保存修改不在' not in page.locator('#result-text').inner_text()
    # Canonical no-op: whitespace around the same saved title must not mint v3.
    page.locator('#draft-input').fill('  演示｜资料归档  ')
    page.locator('button[data-action="save"]').click()
    assert '已保存版本 v2' in page.locator('#status-text').inner_text()
    assert '已保存版本 v2' in page.locator('main section').inner_text()
    page.screenshot(path=str(root/'evidence'/'tauri_frontend_workspace_browser_only.png'),full_page=True)
    page.locator('button[data-page="文件工具"]').click()
    page.locator('button[data-action="search"]').click()
    assert '季度报告.pdf' in page.locator('#result-text').inner_text()
    page.locator('button[data-action="rename-preview"]').click()
    assert '季度报告.pdf → 归档_季度报告.pdf' in page.locator('#result-text').inner_text()
    page.locator('button[data-action="rename-confirm"]').click()
    assert '未执行任何真实文件操作' in page.locator('#status-text').inner_text()
    page.locator('button[data-action="rename-confirm"]').click()
    assert '拒绝重复提交' in page.locator('#status-text').inner_text()
    # Cross-page state stability: search phrase never silently resets to the default.
    query=page.locator('#file-query')
    query.fill('不存在')
    page.locator('button[data-action="search"]').click()
    assert page.locator('#file-query').input_value()=='不存在'
    page.locator('button[data-action="rename-preview"]').click()
    assert '无法预览' in page.locator('#status-text').inner_text()
    page.locator('button[data-action="rename-confirm"]').click()
    assert '禁止模拟确认' in page.locator('#status-text').inner_text()
    page.locator('#file-query').fill('')
    page.locator('button[data-action="search"]').click()
    assert page.locator('#file-query').input_value()==''
    assert '无匹配' in page.locator('#status-text').inner_text()
    page.locator('button[data-page="工作空间"]').click()
    page.locator('button[data-page="文件工具"]').click()
    assert page.locator('#file-query').input_value()==''
    page.locator('#file-query').fill('报告')
    page.locator('button[data-action="search"]').click()
    assert '季度报告.pdf' in page.locator('#result-text').inner_text()
    page.locator('button[data-action="cancel"]').click()
    assert '1 未知' in page.locator('#status-text').inner_text()
    page.locator('button[data-page="设置中心"]').click()
    page.locator('button[data-action="dark"]').click()
    assert page.locator('html').get_attribute('data-theme')=='dark'
    page.locator('button[data-action="reset"]').click()
    assert page.locator('html').get_attribute('data-theme')=='light'
    page.set_viewport_size({'width':900,'height':650})
    page.screenshot(path=str(root/'evidence'/'tauri_frontend_settings_900_browser_only.png'),full_page=True)
    assert not logs, logs
    print('PASS: browser-only Tauri frontend harness incl. search term preserved on rerender/navigation, empty/miss blocking, then recovery; 0 pageerrors')
    browser.close()

server.shutdown()
