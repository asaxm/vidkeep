"""Browser end-to-end test (Playwright, Chromium with iPhone / Android / desktop profiles).

Run against a server started in demo mode:
  VIDKEEP_FAKE_EXTRACTOR=1 uvicorn app.main:app --port 8765
  python tests/ui_e2e.py http://127.0.0.1:8765 OUTPUT_DIR
Saves screenshots and the downloaded files, and fails on any console error.
"""
import json
import os
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/vk-ui"
os.makedirs(OUT, exist_ok=True)
results = []


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,avg_frame_rate", "-of", "json", path],
                       capture_output=True, check=True)
    return json.loads(r.stdout)["streams"]


def watch_console(page, errors):
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))


def full_flow(p, device_name, lang, url, tag, choose=None):
    browser = p.chromium.launch()
    ctx = browser.new_context(**p.devices[device_name], accept_downloads=True, locale="en-US")
    page = ctx.new_page()
    errors = []
    watch_console(page, errors)
    page.goto(BASE)
    expect(page.locator("#app")).to_be_visible()
    if lang == "ar":
        page.click("#lang")
        assert page.evaluate("document.documentElement.dir") == "rtl"
    page.screenshot(path=f"{OUT}/{tag}-1-home.png", full_page=True)
    page.fill("#url", url)
    expect(page.locator("#detected")).to_be_visible()
    page.click("#analyze")
    expect(page.locator("#result")).to_be_visible(timeout=20000)
    if choose:
        page.locator(f'input[name="quality"][value="{choose}"]').check()
    page.screenshot(path=f"{OUT}/{tag}-2-analyzed.png", full_page=True)
    selected = page.locator('input[name="quality"]:checked').get_attribute("value")
    page.click("#download")
    expect(page.locator("#job")).to_be_visible()
    for _ in range(200):  # polled from Python: the site's CSP rightly forbids the eval wait_for_function needs
        if page.locator("#bar-fill").evaluate("el => el.style.width") not in ("", "0%") or page.is_visible("#done"):
            break
        page.wait_for_timeout(100)
    page.screenshot(path=f"{OUT}/{tag}-3-progress.png", full_page=True)
    expect(page.locator("#done")).to_be_visible(timeout=60000)
    page.click("#done details.tech summary")
    page.screenshot(path=f"{OUT}/{tag}-4-done.png", full_page=True)
    with page.expect_download() as dl:
        page.click("#save")
    d = dl.value
    path = os.path.join(OUT, f"{tag}-{d.suggested_filename}")
    d.save_as(path)
    streams = probe(path)
    browser.close()
    assert not errors, errors
    results.append({"flow": tag, "device": device_name, "lang": lang, "selected_option": selected, "file": os.path.basename(path),
                    "size": os.path.getsize(path), "streams": streams})


def error_flows(p):
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors = []
    watch_console(page, errors)
    page.goto(BASE)
    # invalid link
    page.fill("#url", "not a link")
    page.click("#analyze")
    expect(page.locator(".notice.error")).to_be_visible()
    page.screenshot(path=f"{OUT}/desktop-error-invalid.png")
    # private video
    page.fill("#url", "https://www.youtube.com/watch?v=vkprivate00")
    page.click("#analyze")
    expect(page.locator(".notice.error")).to_contain_text("private")
    # temporary platform block shows retry
    page.fill("#url", "https://www.tiktok.com/@vidkeep/video/7000000000000000099")
    page.click("#analyze")
    expect(page.locator(".notice.error button")).to_be_visible()
    page.screenshot(path=f"{OUT}/desktop-error-retry.png")
    # carousel chooser
    page.fill("#url", "https://www.instagram.com/p/VKDEMOCAROUSEL/")
    page.click("#analyze")
    expect(page.locator("#entries")).to_be_visible()
    page.locator(".entry").nth(1).click()
    expect(page.locator("#audio-note")).to_be_visible()   # second carousel video is silent
    page.screenshot(path=f"{OUT}/desktop-carousel.png", full_page=True)
    # quality disappears between analyze and download -> no silent downgrade, alternatives shown
    page.fill("#url", "https://www.youtube.com/watch?v=vkdemogone")
    page.click("#analyze")
    expect(page.locator("#result")).to_be_visible()
    page.click("#download")
    expect(page.locator(".notice.error")).to_contain_text("no longer offered", timeout=30000)
    expect(page.locator("#result")).to_be_visible()
    assert page.locator('input[name="quality"][value="337+251"]').count() == 0
    page.screenshot(path=f"{OUT}/desktop-quality-unavailable.png", full_page=True)
    # cancel mid-download
    page.fill("#url", "https://www.youtube.com/watch?v=vkdemo4khdr")
    page.click("#analyze")
    expect(page.locator("#result")).to_be_visible()
    page.locator('input[name="quality"][value="299+140"]').check()
    page.click("#download")
    expect(page.locator("#cancel")).to_be_visible()
    page.click("#cancel")
    expect(page.locator(".notice.error")).to_contain_text("cancelled", timeout=15000)
    # platform panel
    page.click("#platforms summary")
    page.screenshot(path=f"{OUT}/desktop-platforms.png", full_page=True)
    browser.close()
    assert not [e for e in errors if "status of 4" not in e and "status of 5" not in e], errors
    results.append({"flow": "desktop-errors", "ok": True})


with sync_playwright() as p:
    full_flow(p, "iPhone 13", "en", "https://www.youtube.com/watch?v=vkdemo4khdr", "iphone-en-4k")
    full_flow(p, "iPhone 13", "en", "https://www.youtube.com/watch?v=vkdemo4khdr", "iphone-en-mp4", choose="299+140")
    full_flow(p, "Pixel 7", "ar", "https://www.instagram.com/reel/VKDEMOREEL/", "android-ar-reel")
    full_flow(p, "Desktop Chrome", "en", "https://vimeo.com/900000001", "desktop-hevc")
    error_flows(p)

with open(os.path.join(OUT, "ui-results.json"), "w") as fh:
    json.dump(results, fh, indent=1, ensure_ascii=False)
print(json.dumps(results, indent=1, ensure_ascii=False))
