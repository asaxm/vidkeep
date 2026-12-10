# Quality evidence

Generated 2026-12-10 02:02 UTC with `ffmpeg version 6.1.1-3ubuntu5 Copyright (c) 2000-2023 the FFmpeg developers` by `scripts/quality_evidence.py`.

Each case is a real encoded file with the stated properties, served through the production job pipeline (download → assemble → verify → HTTP download). The delivered file is then compared with the source streams:

* **Packet check** – MD5 of every compressed packet (`ffmpeg -c copy -f streamhash`). `identical` means the coded bitstream is bit-for-bit the platform's; `original_file` means the platform's file was delivered byte-for-byte.
* **Decoded check** – MD5 of every decoded frame / audio sample (`ffmpeg -f md5`). Equal hashes mean zero change in picture or sound.

| Case | Option | Source (ffprobe) | Delivered (ffprobe) | Container | Packet check | Decoded video = source | Decoded audio = source | Processing |
|---|---|---|---|---|---|---|---|---|
| 4K HDR10 VP9 + Opus (separate DASH streams, YouTube-style) | `337+251` | 3840×2160 · 30.0 fps · vp9 · yuv420p10le · bt2020/smpte2084 · no audio + audio file | 3840×2160 · 30.0 fps · vp9 · yuv420p10le · bt2020/smpte2084 · opus 2ch | WEBM | video identical, audio identical | ✅ | ✅ | stream copy (remux) - no re-encoding |
| 1080p60 H.264 + AAC (MP4 option of the same video) | `299+140` | 1920×1080 · 60.0 fps · h264 · yuv420p · no audio + audio file | 1920×1080 · 60.0 fps · h264 · yuv420p · aac 2ch | MP4 | video identical, audio identical | ✅ | ✅ | stream copy (remux) - no re-encoding |
| Portrait 1080×1920 H.264 + AAC (Reel-style DASH) | `dash-1080v+dash-audio` | 1080×1920 · 30.0 fps · h264 · yuv420p · no audio + audio file | 1080×1920 · 30.0 fps · h264 · yuv420p · aac 2ch | MP4 | video identical, audio identical | ✅ | ✅ | stream copy (remux) - no re-encoding |
| Single progressive file with 90° rotation (X-style) | `http-2176` | 1920×1080 · 30.0 fps · h264 · yuv420p · rot 90° · aac 2ch | 1920×1080 · 30.0 fps · h264 · yuv420p · rot 90° · aac 2ch | MP4 | video original_file, audio original_file | ✅ | ✅ | original file delivered unchanged |
| HLS / MPEG-TS H.264 + AAC (Reddit-style) | `hls-2000` | 1280×720 · 30.0 fps · h264 · yuv420p · aac 2ch | 1280×720 · 30.0 fps · h264 · yuv420p · aac 2ch | MP4 | video framing_only, audio identical | ✅ | ✅ | stream copy (remux) - no re-encoding |
| HEVC 10-bit HLG + 5.1 E-AC-3 (separate) | `dash-hevc-720+dash-eac3` | 1280×720 · 30.0 fps · hevc · yuv420p10le · bt2020/arib-std-b67 · no audio + audio file | 1280×720 · 30.0 fps · hevc · yuv420p10le · bt2020/arib-std-b67 · eac3 6ch | MP4 | video identical, audio identical | ✅ | ✅ | stream copy (remux) - no re-encoding |
| AV1 + Opus (separate) | `av1-1080+opus-160` | 1920×1080 · 30.0 fps · av1 · yuv420p · no audio + audio file | 1920×1080 · 30.0 fps · av1 · yuv420p · opus 2ch | WEBM | video identical, audio identical | ✅ | ✅ | stream copy (remux) - no re-encoding |
| Silent video (no audio at source) | `V_720P` | 1280×720 · 24.0 fps · h264 · yuv420p · no audio | 1280×720 · 24.0 fps · h264 · yuv420p · no audio | MP4 | video original_file, audio — | ✅ | — (silent) | original file delivered unchanged |
| TikTok-style clean vs watermarked renditions | `play_addr` | 1080×1920 · 30.0 fps · h264 · yuv420p · aac 2ch | 1080×1920 · 30.0 fps · h264 · yuv420p · aac 2ch | MP4 | video original_file, audio original_file | ✅ | ✅ | original file delivered unchanged |

## FFmpeg commands actually executed for assembly

```
ffmpeg -nostdin -hide_banner -loglevel error -y -i stream.337.webm -i stream.251.webm -map 0:v:0 -map 1:a:0 -c copy -map_metadata 0 -f webm output.webm
ffmpeg -nostdin -hide_banner -loglevel error -y -i stream.299.mp4 -i stream.140.m4a -map 0:v:0 -map 1:a:0 -c copy -map_metadata 0 -movflags +faststart -f mp4 output.mp4
ffmpeg -nostdin -hide_banner -loglevel error -y -i stream.dash-1080v.mp4 -i stream.dash-audio.m4a -map 0:v:0 -map 1:a:0 -c copy -map_metadata 0 -movflags +faststart -f mp4 output.mp4
ffmpeg -nostdin -hide_banner -loglevel error -y -i stream.hls-2000.mp4 -map 0:v:0 -map 0:a? -c copy -map_metadata 0 -movflags +faststart -f mp4 output.mp4
ffmpeg -nostdin -hide_banner -loglevel error -y -i stream.dash-hevc-720.mp4 -i stream.dash-eac3.m4a -map 0:v:0 -map 1:a:0 -c copy -map_metadata 0 -movflags +faststart -tag:v hvc1 -f mp4 output.mp4
ffmpeg -nostdin -hide_banner -loglevel error -y -i stream.av1-1080.mp4 -i stream.opus-160.webm -map 0:v:0 -map 1:a:0 -c copy -map_metadata 0 -f webm output.webm
```

Every assembly command is `-c copy` (stream copy). `app/media.py::REMUX_GUARD` refuses to run any command containing an encoder, filter, scaler, bitrate or frame-rate option, and `tests/test_pipeline.py::test_no_encoder_invoked_during_job` spies on every subprocess to prove no encoder is started.
