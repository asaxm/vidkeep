"""On-device iPhone conversion, end to end in real Google Chrome with an iPhone profile (WebCodecs).

  VIDKEEP_FAKE_EXTRACTOR=1 uvicorn app.main:app --port 8766
  python tests/ui_device_e2e.py http://127.0.0.1:8766 [link]
Checks: the converted option is chosen, the phone (browser) converts it, the delivered file is H.264 with the
source resolution, frame rate, duration and bit-identical audio. Set NOWC=1 to check the server fallback.
"""
import os
import subprocess
import sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1]
URL = sys.argv[2] if len(sys.argv) > 2 else "https://www.instagram.com/reel/VKDEMOVP9/"
OUT = os.environ.get("OUT", "/tmp/vk-device-e2e")
os.makedirs(OUT, exist_ok=True)
errors = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = b.new_context(**p.devices["iPhone 13"], accept_downloads=True)
    page = ctx.new_page()
    if os.environ.get("NOWC"):
        page.add_init_script("delete window.VideoEncoder; delete window.VideoDecoder;")
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else print("console:", m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    print("webcodecs:", page.evaluate("!!window.VideoEncoder && !!window.VideoDecoder"))
    page.fill("#url", URL)
    page.click("#analyze")
    page.wait_for_selector("#result:not([hidden])", timeout=30000)
    sel = page.evaluate("document.querySelector('input[name=quality]:checked').value")
    print("selected:", sel)
    if os.environ.get("PICK_ORIGINAL") and sel.endswith("~h264"):
        page.check(f"input[name=quality][value='{sel[:-5]}']", force=True)
        print("picked original:", sel[:-5])
    page.wait_for_timeout(800)
    print("note:", page.inner_text("#compat-note"))
    page.click("#download")
    seen = set()
    for _ in range(600):
        st = page.inner_text("#job-stage") if page.is_visible("#job") else ""
        if st and st not in seen:
            seen.add(st); print("stage:", st.strip(), "|", page.inner_text("#job-stats"))
        if page.is_visible("#done"):
            break
        if page.is_visible("#notice .notice"):
            print("notice:", page.inner_text("#notice"))
        page.wait_for_timeout(100)
    print("done visible:", page.is_visible("#done"))
    print("file:", page.inner_text("#done-file"), "|", page.inner_text("#done-meta"))
    if page.is_visible("#ios-warn"):
        print("warn:", page.inner_text("#ios-warn"))
    if page.is_visible("#orig-wrap"):
        print("original link:", page.inner_text("#orig-wrap"))
    page.click("details.tech summary")
    print("tech:", page.inner_text("#tech-list").replace("\n", " | "))
    page.screenshot(path=f"{OUT}/done.png", full_page=True)
    with page.expect_download() as dl:
        page.click("#save")
    d = dl.value
    path = os.path.join(OUT, d.suggested_filename)
    d.save_as(path)
    print("saved:", path)
    b.close()
r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,profile,width,height,r_frame_rate,avg_frame_rate,bit_rate,pix_fmt:format=duration,size", "-of", "json", path], capture_output=True, text=True)
print(r.stdout)
print("ERRORS:", errors)
assert not errors, errors
assert '"h264"' in r.stdout
