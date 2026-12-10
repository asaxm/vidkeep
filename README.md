# VidKeep

Paste a social-media video link, get the video at the highest quality the platform serves, **without re-encoding**. English and Arabic (right-to-left) interface, built for iPhone, Android and desktop.

> **Status (10 Dec 2026):** the complete application is built and passes 69 automated tests plus browser tests on iPhone, Android and desktop profiles, using real encoded media. It has **not been deployed yet**, and **no real platform download has been run**: the build environment had no internet access to video platforms and no hosting account. Every platform therefore shows **"Not verified yet"** until `scripts/smoke_test.py` runs on the live server. See [Remaining blocker](#remaining-blocker).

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
- Resolution, frame rate, aspect ratio, rotation, pixel format, colour primaries/transfer (HDR10, HLG) and Dolby Vision side data are checked against the downloaded source after assembly; any mismatch fails the job instead of delivering a degraded file.
- If the chosen quality disappears between analysis and download, the job stops and the UI shows the qualities that are still available. It never downgrades on its own.
- Videos with no audio at the source are labelled "Silent video".
- Not claimed: recovering the uploader's original master file. Platforms only expose their processed renditions, and VidKeep downloads the best of those.

Evidence: [docs/QUALITY_EVIDENCE.md](docs/QUALITY_EVIDENCE.md) (decoded-frame and packet hashes, source vs delivered, for 4K HDR, 60 fps, portrait, rotated, HLS, HEVC HLG + 5.1, AV1, silent, watermarked cases).

## Platform support

The website shows a live support table read from `PLATFORM_STATUS_FILE`. That file is written **only** by real end-to-end downloads (`scripts/smoke_test.py`), never from yt-dlp's site list. Statuses: Working (all test links passed) · Partly working · Temporarily unavailable · Not supported · Not verified yet.

| Platform | Status now | Expected limitations (from yt-dlp behaviour; to be confirmed by the smoke test) |
|---|---|---|
| YouTube / Shorts | Not verified yet | YouTube often blocks data-centre IPs ("Sign in to confirm you're not a bot"). May need `COOKIES_FILE` from a dedicated account or a residential `PROXY_URL` (paid, per GB). 4K is VP9/AV1 only, so it is saved as WebM/MKV; an MP4 option exists up to 1080p. |
| Instagram (videos, Reels, carousels) | Not verified yet | Frequently rate-limits anonymous server requests; some posts need login cookies. |
| TikTok | Not verified yet | Usually works without login; watermark-free rendition chosen automatically when offered. |
| Facebook (videos, Reels) | Not verified yet | Public videos only; many need login. |
| X / Twitter | Not verified yet | Public posts; multi-video posts let you choose. |
| Reddit | Not verified yet | v.redd.it uses separate DASH audio, merged losslessly. |
| Pinterest, Vimeo, Dailymotion, Twitch (clips, VODs), LinkedIn, Bilibili, Streamable, Tumblr, Bluesky | Not verified yet | Public content only; DRM/paid content is refused. |
| Threads, Snapchat | Not verified yet | yt-dlp's coverage of these is limited. They are listed so the smoke test can confirm either way, and stay "Not verified" if nothing passes. |
| Other sites yt-dlp supports | Accepted, shown as "Other" | Not advertised as supported. |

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
- **Optional private access:** set `ACCESS_CODE` and visitors enter it once per device (HMAC-signed, HttpOnly cookie).
- No DRM circumvention and no private/restricted content.

## Maintenance

Platforms change often; yt-dlp usually ships fixes within days.

1. **Automatic (VPS):** `vidkeep-update.timer` rebuilds the image weekly with the newest yt-dlp + FFmpeg, keeps serving only if the new build is healthy, then re-runs the platform verification. The website's support table updates itself.
2. **Self-check:** `SMOKE_INTERVAL_HOURS=168` re-verifies platforms from inside the app on any host.
3. **When a platform breaks:** it shows as "Partly working"/"Temporarily unavailable" while the others keep working, because each site uses its own extractor. Run `deploy/update.sh` (or redeploy on Render) to pull the latest yt-dlp; if it still fails, check the yt-dlp issue tracker for that site.
4. **CI:** `.github/workflows/ci.yml` runs the full test suite and a Docker build on every push and weekly.

## Configuration

See `.env.example`. Key settings: `ACCESS_CODE`, `MAX_WORKERS`, `MAX_FILESIZE_MB`, `MAX_DURATION_S`, `RETENTION_MIN`, `SMOKE_INTERVAL_HOURS`, `COOKIES_FILE`, `PROXY_URL`.

## API

`POST /api/analyze {url}` → platform, entries, quality options · `POST /api/jobs {analysis_id, entry, option_id}` → `{job_id, token}` · `GET /api/jobs/{id}?token=` → state, progress, bytes, speed, ETA, verification report · `POST /api/jobs/{id}/cancel?token=` · `GET /api/jobs/{id}/file?token=` → the file (attachment, UTF-8 filename, range requests) · `GET /api/platforms` · `GET /api/health`.

## Remaining blocker

1. **Hosting.** No hosting account is available, and buying one needs your approval. Choose Option A (≈ €4–7/month) or Option B ($0, limited). With server access, deployment is `bash deploy/install.sh`.
2. **Real-platform verification** runs automatically on the server after deployment (`scripts/smoke_test.py`). Until then no platform is advertised as working.
3. The yt-dlp adapter (`app/extractor.py`) was checked against yt-dlp's published type definitions but has not run against live yt-dlp. Its first real run is the smoke test. The rest of the pipeline is fully tested.
