from app.formats import build_options, choose_container, find_formats, quality_label


def f(fid, **kw):
    base = {"format_id": fid, "protocol": "https", "ext": "mp4"}
    base.update(kw)
    return base


def test_never_upscales_or_relabels():
    info = {"formats": [f("a", width=1280, height=720, vcodec="avc1", acodec="mp4a")]}
    o = build_options(info)["options"]
    assert len(o) == 1 and o[0]["label"].startswith("720p") and o[0]["width"] == 1280


def test_highest_is_default_and_fps_hdr_rank():
    info = {"formats": [
        f("v1", width=1920, height=1080, fps=30, vcodec="avc1", acodec="none", tbr=9000),
        f("v2", width=1920, height=1080, fps=60, vcodec="avc1", acodec="none", tbr=6000),
        f("v3", width=1920, height=1080, fps=60, vcodec="vp09.02", acodec="none", ext="webm", dynamic_range="HDR10"),
        f("v4", width=2560, height=1440, fps=30, vcodec="vp09.00", acodec="none", ext="webm"),
        f("a1", vcodec="none", acodec="mp4a.40.2", abr=128, ext="m4a"),
    ]}
    r = build_options(info)
    ids = [o["id"] for o in r["options"]]
    assert ids[0] == "v4+a1"
    assert ids.index("v3+a1") < ids.index("v2+a1") < ids.index("v1+a1")
    assert r["options"][0]["container"] == "mp4"  # vp9 + aac: MP4 holds it losslessly (opens on phones; MKV doesn't)


def test_original_language_and_no_drc():
    info = {"formats": [
        f("v", width=1280, height=720, vcodec="avc1", acodec="none"),
        f("dub", vcodec="none", acodec="opus", abr=200, language="de", language_preference=-1, ext="webm"),
        f("orig-drc", vcodec="none", acodec="mp4a.40.2", abr=130, language="en", language_preference=10, format_note="DRC", ext="m4a"),
        f("orig", vcodec="none", acodec="mp4a.40.2", abr=128, language="en", language_preference=10, ext="m4a"),
    ]}
    assert build_options(info)["default_option_id"] == "v+orig"


def test_drm_and_storyboards_excluded():
    info = {"formats": [f("drm", width=1920, height=1080, vcodec="avc1", acodec="mp4a", has_drm=True),
                        f("sb", ext="mhtml", protocol="mhtml", vcodec="none", acodec="none"),
                        f("ok", width=640, height=360, vcodec="avc1", acodec="mp4a")]}
    assert [o["id"] for o in build_options(info)["options"]] == ["ok"]


def test_containers():
    assert choose_container("h264", "aac") == "mp4"
    assert choose_container("hevc", "eac3") == "mp4"
    assert choose_container("av1", "aac") == "mp4"
    assert choose_container("vp9", "opus") == "webm"
    assert choose_container("av1", "opus") == "webm"
    assert choose_container("vp8", "vorbis") == "webm"
    assert choose_container("h264", "opus") == "mkv"
    assert choose_container("vp9", "aac") == "mp4"
    assert choose_container("h264", "flac") == "mkv"
    assert choose_container("vp9", None) == "mp4"


def test_labels():
    assert quality_label(1080, 1920) == "1080p · Full HD"
    assert quality_label(3840, 2160) == "2160p · 4K"
    assert quality_label(1080, 1350) == "1080p · Full HD"
    assert quality_label(None, None) == "Original"


def test_find_formats_with_plus_in_id():
    info = {"formats": [f("hls+1", width=10, height=10, vcodec="avc1", acodec="none"), f("a", vcodec="none", acodec="mp4a")]}
    v, a = find_formats(info, "hls+1+a")
    assert v["format_id"] == "hls+1" and a["format_id"] == "a"
    assert find_formats(info, "missing") == (None, None)


def test_instagram_style_audio_with_unknown_vcodec_is_paired():
    """Seen live on Render: Instagram DASH audio has vcodec=None, which once produced silent files."""
    info = {"formats": [
        f("dash-1v", width=720, height=1280, fps=30, vcodec="avc1.4d401f", acodec="none", tbr=1500),
        f("dash-1ad", vcodec=None, acodec="mp4a.40.5", ext="m4a", abr=96),
        f("dash-2ad", vcodec=None, acodec=None, ext="mp4", tbr=64),
    ]}
    r = build_options(info)
    assert r["default_option_id"] == "dash-1v+dash-1ad"
    assert r["options"][0]["has_audio"] is True and not r["silent"]
    assert all(o["width"] for o in r["options"])          # audio streams never listed as "video"


def test_rendition_with_sound_beats_silent_one_with_more_metadata():
    """Seen live on Instagram: video-only DASH (fps listed) vs same-size file with sound (fps unlisted)."""
    info = {"formats": [
        f("dash-v", width=720, height=1280, fps=30, vcodec="avc1", acodec="none", tbr=1500),
        f("8", width=720, height=1280, vcodec=None, acodec=None),
    ]}
    r = build_options(info)
    assert r["default_option_id"] == "8" and r["options"][0]["has_audio"] is None
    assert not r["silent"]


def test_instagram_vp9_and_h264_same_size_picks_iphone_playable():
    """Seen live: Instagram 1080p in VP9 and H.264 + AAC audio -> must default to H.264/AAC in MP4."""
    info = {"formats": [
        f("dash-1v", width=1080, height=1920, fps=30, vcodec="vp09.00.40.08", acodec="none", tbr=2500),
        f("dash-2v", width=1080, height=1920, fps=30, vcodec="avc1.640028", acodec="none", tbr=2200),
        f("dash-a", vcodec=None, acodec="mp4a.40.2", ext="m4a", abr=128),
    ]}
    r = build_options(info)
    best = r["options"][0]
    assert best["id"] == "dash-2v+dash-a" and best["container"] == "mp4" and best["plays_everywhere"]


def test_vp9_only_goes_to_mp4_not_mkv():
    info = {"formats": [
        f("v", width=1080, height=1920, fps=30, vcodec="vp09.00.40.08", acodec="none"),
        f("a", vcodec=None, acodec="mp4a.40.2", ext="m4a", abr=128),
    ]}
    o = build_options(info)["options"][0]
    assert o["container"] == "mp4" and not o["plays_everywhere"]
