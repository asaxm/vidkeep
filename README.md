# VidKeep

Paste a social-media video link, get the video at the highest quality the platform serves, **without re-encoding**. English and Arabic (right-to-left) interface, built for iPhone, Android and desktop.

> **Live:** https://vidkeep.onrender.com (Render free, Frankfurt; private access code). Deployed 10 Dec 2026, auto-deploys on every push to `main`, kept awake by `.github/workflows/keepalive.yml`, and re-verifies every platform with real downloads daily.

## How it works

```
URL validation (SSRF guard) → platform detection → yt-dlp extraction (formats, thumbnail, title, duration)
→ honest quality list (highest native rendition pre-selected) → background job:
  fresh extraction (unexpired media URLs) → download the exact selected stream(s) with yt-dlp's native downloaders
  → FFmpeg stream copy (-c copy) into MP4 / WebM / MKV → ffprobe verification + packet-hash comparison
→ private, expiring download link (streamed, range requests supported) → automatic deletion
```

| Part | Choice | Why |
|---|---|---|
| Frontend | Vanilla HTML/CSS/JS, served by the backend | No build step, one container, fast on phones, strict CSP |
| Backend | Python 3.13, Starlette + Uvicorn | Async API, file streaming, thread workers for blocking downloads |
| Extraction | yt-dlp (+ yt-dlp-ejs, Deno for YouTube) | Maintained per-site extractors for ~1,800 sites |
| Assembly | FFmpeg / ffprobe | Stream copy only; refuses encoding commands |
| Hosting | One Docker container (+ Caddy for HTTPS on a VPS) | Needs FFmpeg, long jobs, disk and bandwidth — not serverless |

## Quality policy (what the code enforces)

- Lists only renditions the platform actually serves; labels come from real width × height (portrait-aware: 1080×1920 is "1080p"). Nothing is upscaled or relabelled.
- Default = highest resolution, then frame rate, then HDR, then codec, then bitrate. Watermarked renditions (e.g. TikTok's "download" version) are hidden whenever a clean one exists.
- Separate video + audio are paired with the best audio in the **original language** (dubbed, descriptive and DRC tracks are ranked below it).
- Assembly is `ffmpeg -c copy` only. `REMUX_GUARD` refuses any command with an encoder, filter, scaler, bitrate or frame-rate option. A single complete file in the right container is delivered byte-for-byte untouched.
- Container follows the streams: MP4 when the codecs fit (H.264/HEVC/AV1 + AAC/MP3/AC-3/E-AC-3), WebM for VP9/AV1 + Opus, otherwise MKV. Where the platform also offers H.264 + AAC at the same resolution and frame rate, a separate **"MP4 · plays everywhere"** option is shown (useful on iPhone).
- **1080p on iPhone.** Some platforms (Instagram, for cloud servers) serve their top quality only as VP9, which iPhone Photos can't play. Those videos get a "1080p · iPhone" option: the server delivers the original streams untouched and the phone converts them to H.264 itself with WebCodecs (vendored [Mediabunny](https://mediabunny.dev/), MPL-2.0): seconds instead of minutes, same resolution, frame rate and length, audio copied bit for bit, and the result is checked before it is offered. Measured in Chrome with an iPhone profile: a 30 s 1080×1920 reel in 11.8 s, same PSNR as x264 CRF 18 on the same source. Devices without WebCodecs fall back to the server (x264 CRF 18), which is slow on the free host (a real reel took over 30 minutes).
- Resolution, frame rate, aspect ratio, rotation, pixel format, colour primaries/transfer (HDR10, HLG) and Dolby Vision side data are checked against the downloaded source after assembly; any mismatch fails the job instead of delivering a degraded file.
- If the chosen quality disappears between analysis and download, the job stops and the UI shows the qualities that are still available. It never downgrades on its own.
- Videos with no audio at the source are labelled "Silent video".
- Not claimed: recovering the uploader's original master file. Platforms only expose their processed renditions, and VidKeep downloads the best of those.

Evidence: [docs/QUALITY_EVIDENCE.md](docs/QUALITY_EVIDENCE.md) (decoded-frame and packet hashes, source vs delivered, for 4K HDR, 60 fps, portrait, rotated, HLS, HEVC HLG + 5.1, AV1, silent, watermarked cases).

## Platform support (live results)

The website shows a live table read from `PLATFORM_STATUS_FILE`, written **only** by real end-to-end downloads on the server (`scripts/smoke_test.py`). After a restart it shows the last committed results (`data/platform_status.json`) until the next check finishes. The free host stops an idle instance before a check can finish, so once a day the `live-report` workflow (`scripts/live_report.py`) keeps it awake until the check is done and commits the complete result there.

Last full live check: 10 Dec 2026, 12:30 UTC, on Render (Frankfurt), yt-dlp 2026.12.06:

| Platform | Live result | What was verified / why not |
|---|---|---|
| Instagram | ✅ 2/2 | Downloaded, ffprobe-verified, delivered untouched (both test posts are silent at source and labelled so) |
| Facebook | ✅ 2/2 | Portrait videos with AAC audio, original file untouched |
| Pinterest | ✅ 2/2 | HLS 720p, audio bit-identical, lossless remux |
| Twitch (clips, VODs) | ✅ 2/2 | 1080p30 clip and 1080p60 VOD with audio, original file untouched |
| Streamable | ✅ 2/2 | 720p and 480p with audio |
| TikTok | ⚠️ 1/2 | Video 540×960 + audio OK; the other test link was a profile page; TikTok blocks some posts for cloud IPs |
| X / Twitter | ⚠️ 1/2 | Video + audio OK; the other test video exceeded the 150 MB test cap |
| Bluesky | ⚠️ 1/2 | 1080p with audio OK; one test post's metadata request was refused |
| Dailymotion | ❌ flaky | Answers cloud IPs inconsistently (sometimes no formats); bounded retries added |
| YouTube | switched off | Not needed (owner's decision, 10 Dec 2026); set `DISABLED_PLATFORMS` to change |
| Reddit, LinkedIn, Vimeo | ❌ login | Require a signed-in account from cloud servers |
| Snapchat, Bilibili, Tumblr | ❌ | Extraction/network refusals from this host |
| Threads | not tested | No public test link available yet; add one to `data/test_urls.json` |

To unlock the blocked platforms: a dedicated (non-personal) account's cookies as a Render **Secret File** named `cookies.txt` (picked up automatically from `/etc/secrets/cookies.txt`; or set `COOKIES_FILE`) (YouTube, Reddit, Vimeo, LinkedIn), and/or a residential `PROXY_URL` (paid, per GB) for IP blocks (YouTube, TikTok, Dailymotion).

## Run locally

```bash
pip install -r requirements-dev.txt          # needs ffmpeg and deno on PATH for YouTube
uvicorn app.main:app --port 8000 --no-access-log
# Demo mode (no internet needed; built-in sample videos, clearly labelled in the UI):
python scripts/make_samples.py /tmp/vk-samples
VIDKEEP_FAKE_EXTRACTOR=1 VIDKEEP_FAKE_CATALOG=/tmp/vk-samples/catalog.json uvicorn app.main:app --port 8765
```

Tests: `pytest -q` (69 tests) · browser flows: `python tests/ui_e2e.py http://127.0.0.1:8765 /tmp/vk-ui` · evidence: `python scripts/quality_evidence.py /tmp/vk-samples docs/QUALITY_EVIDENCE.md`.

## Deploy

### Option A — VPS (recommended for reliability)

Any small Linux VPS. Example: Hetzner Cloud CX-series (2 vCPU / 4 GB / 40 GB NVMe, 20 TB outbound traffic included in EU/US).

```bash
# on the server, inside the project folder
cp .env.example .env      # set DOMAIN (DNS A record → server IP) and ACCESS_CODE
bash deploy/install.sh    # installs Docker, starts app + Caddy (automatic HTTPS), weekly auto-update timer
```

### Option B — Render free (zero-cost trial)

One tap: `https://render.com/deploy?repo=https://github.com/<owner>/vidkeep` (reads `render.yaml`: Docker, free plan, Frankfurt, health check, auto-deploy on every push). Enter an access code when asked.

Free instances normally sleep after 15 minutes idle. `.github/workflows/keepalive.yml` pings the site every 10 minutes (set the repo variable `SITE_URL`), so it stays fast; one always-on service fits inside Render's monthly free instance hours. Limits that remain: 512 MB RAM, shared CPU, temporary disk (files are temporary anyway), and Render may suspend free services with unusually high outbound traffic. The built-in daily platform check (`SMOKE_INTERVAL_HOURS=24`) fills in the live support table.

### Expected costs (estimates — confirm current prices before ordering; nothing has been bought)

| Item | Option A: VPS | Option B: Render free |
|---|---|---|
| Server | ≈ €4–7 / month (Hetzner CX-class incl. IPv4; Hetzner changed prices twice in 2026) | $0 |
| Storage | Included (files are temporary, deleted after `RETENTION_MIN`) | $0 (ephemeral) |
| Bandwidth | 20 TB/month outbound included (≈ 10,000 downloads of 2 GB); overage ≈ €1/TB | Included, with suspension risk at high volume |
| Domain (optional) | ≈ $10–15 / year, or use a free subdomain | `*.onrender.com` included |
| YouTube workaround (only if blocked) | Residential proxy, billed per GB — only after your approval | same |

## Security & privacy

- **SSRF:** user URLs are validated (scheme, credentials, ports, internal hostnames, numeric-IP tricks), and `socket.getaddrinfo` is guarded process-wide. Every connection, including redirects and media/fragment fetches, can only reach public IPs. Localhost, private ranges, CGNAT, link-local and cloud metadata are blocked. FFmpeg is never given a URL. Exception: requests yt-dlp sends through `curl_cffi` browser impersonation (required by some sites, e.g. Dailymotion) resolve inside libcurl and are not covered by the Python guard; user URLs are still validated up front and the site is behind the access code.
- **No command injection:** subprocesses use argument lists; format IDs are matched against the extractor's list, never passed as a format-spec string; file names inside jobs are fixed.
- **Isolation:** each job has its own `0700` directory; download needs the job's random 192-bit token; files and directories are deleted after `RETENTION_MIN` (default 60 min); leftovers are wiped at startup.
- **Limits:** file size, duration, per-job timeout, worker pool, queue size, per-IP active jobs, per-IP rate limits, disk-space check.
- **Logging:** no pasted links, signed media URLs, cookies or tokens are logged (yt-dlp messages are redacted; HTTP log records paths only; Caddy access log disabled).
- **Optional private access:** visitors enter a code once per device (HMAC-signed, HttpOnly cookie). The live code is stored only as a scrypt hash in `app/access_code.scrypt`; change it with `python scripts/set_access_code.py` and push (no dashboard needed; everyone is signed out). Without that file, `ACCESS_CODE` applies.
- No DRM circumvention and no private/restricted content.

## Maintenance

Platforms change often; yt-dlp usually ships fixes within days.

1. **Automatic (Render, live):** `.github/workflows/weekly-rebuild.yml` commits a heartbeat every Monday; the push makes Render rebuild with the newest yt-dlp/FFmpeg and keeps GitHub schedules active. The daily in-app check refreshes the support table; `keepalive.yml` pings every 10 minutes.
2. **Automatic (VPS option):** `vidkeep-update.timer` rebuilds the image weekly with the newest yt-dlp + FFmpeg, keeps serving only if the new build is healthy, then re-runs the platform verification. The website's support table updates itself.
2. **Self-check:** `SMOKE_INTERVAL_HOURS=168` re-verifies platforms from inside the app on any host.
3. **When a platform breaks:** it shows as "Partly working"/"Temporarily unavailable" while the others keep working, because each site uses its own extractor. Run `deploy/update.sh` (or redeploy on Render) to pull the latest yt-dlp; if it still fails, check the yt-dlp issue tracker for that site.
4. **CI:** `.github/workflows/ci.yml` runs the full test suite and a Docker build on every push and weekly.

## Configuration

See `.env.example`. Key settings: `ACCESS_CODE`, `MAX_WORKERS`, `MAX_FILESIZE_MB`, `MAX_DURATION_S`, `RETENTION_MIN`, `SMOKE_INTERVAL_HOURS`, `COOKIES_FILE`, `PROXY_URL`.

## API

`POST /api/analyze {url}` → platform, entries, quality options · `POST /api/jobs {analysis_id, entry, option_id}` → `{job_id, token}` · `GET /api/jobs/{id}?token=` → state, progress, bytes, speed, ETA, verification report · `POST /api/jobs/{id}/cancel?token=` · `GET /api/jobs/{id}/file?token=` → the file (attachment, UTF-8 filename, range requests) · `GET /api/platforms` · `GET /api/health`.

## Remaining limitations

1. Cloud-IP blocks: YouTube, Reddit, LinkedIn and Vimeo refuse anonymous requests from data-centre servers; TikTok and Dailymotion partially. Fix options above (account cookies: free but needs a dedicated account; residential proxy: paid).
2. Render free tier: 512 MB RAM, shared CPU, temporary disk, and Render may suspend free services with unusually high traffic.
