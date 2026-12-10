"""Turn an extractor's format list into honest, selectable quality options.

Rules implemented here (see README "Quality policy"):
* Only real renditions served by the platform are listed; nothing is upscaled or relabelled.
* The default is the highest native rendition (resolution, then frame rate, then HDR,
  then codec efficiency, then bitrate), never a watermarked one when a clean one exists.
* Separate video + audio streams are paired with the best audio in the original language.
* The container is chosen to hold the selected streams *without re-encoding*: MP4 when the
  codecs allow it, otherwise WebM or MKV. An extra "MP4 / plays everywhere" option is offered
  only when it is a real stream combination at the same resolution and frame rate.
"""
from __future__ import annotations

from typing import Any

ALLOWED_PROTOCOLS = {
    "http", "https", "m3u8", "m3u8_native", "http_dash_segments", "http_dash_segments_generator",
}

# Plays natively on iPhone/iPad/Mac (Photos, Files, QuickTime) as well as Android and desktop.
VIDEO_APPLE = {"h264", "hevc"}
AUDIO_APPLE = {"aac", "mp3", "ac3", "eac3", "alac"}
# What the MP4 container can hold losslessly (stream copy). MKV only when MP4 cannot.
VIDEO_MP4 = {"h264", "hevc", "av1", "vp9"}
AUDIO_MP4 = {"aac", "mp3", "ac3", "eac3", "alac"}  # not Opus: its start padding decodes differently in MP4 (verified)
VIDEO_WEBM = {"vp8", "vp9", "av1"}
AUDIO_WEBM = {"opus", "vorbis"}


def apple_playable(vfam: str | None, afam: str | None) -> bool:
    return vfam in VIDEO_APPLE and (afam is None or afam in AUDIO_APPLE)

VCODEC_RANK = {"av1": 6, "vp9": 5, "hevc": 4, "h264": 3, "vp8": 2}
# Rough coding efficiency vs H.264, to compare same-size renditions in different codecs by bitrate
# (seen live: TikTok's 331 kb/s HEVC variant outranked its 989 kb/s H.264 variant on codec alone).
VCODEC_EFFICIENCY = {"av1": 1.8, "vp9": 1.4, "hevc": 1.5, "h264": 1.0, "vp8": 0.9}
ACODEC_RANK = {"flac": 8, "alac": 7, "opus": 6, "vorbis": 5, "aac": 4, "mp3": 3, "eac3": 2, "ac3": 1}

MIME = {"mp4": "video/mp4", "webm": "video/webm", "mkv": "video/x-matroska", "mov": "video/quicktime"}


# ---------------------------------------------------------------- codec helpers
def vfamily(codec: str | None) -> str | None:
    if not codec or codec == "none":
        return None
    c = codec.lower()
    if c.startswith(("avc1", "avc3", "h264", "avc")):
        return "h264"
    if c.startswith(("hvc1", "hev1", "h265", "hevc", "dvh1", "dvhe")):
        return "hevc"
    if c.startswith(("vp09", "vp9", "vp9.")):
        return "vp9"
    if c.startswith(("vp08", "vp8")):
        return "vp8"
    if c.startswith(("av01", "av1", "dav1")):
        return "av1"
    return c.split(".")[0]


def afamily(codec: str | None) -> str | None:
    if not codec or codec == "none":
        return None
    c = codec.lower()
    if c.startswith(("mp4a", "aac")):
        return "aac"
    if c.startswith("opus"):
        return "opus"
    if c.startswith("vorbis"):
        return "vorbis"
    if c in ("mp3", "mp4a.40.34", "mp4a.6b") or c.startswith("mp3"):
        return "mp3"
    if c.startswith(("ec-3", "eac3")):
        return "eac3"
    if c.startswith(("ac-3", "ac3")):
        return "ac3"
    if c.startswith("flac"):
        return "flac"
    if c.startswith("alac"):
        return "alac"
    return c.split(".")[0]


def choose_container(vfam: str | None, afam: str | None, vext: str | None = None, aext: str | None = None) -> str:
    """Container that can hold both streams losslessly. Codec families come from the
    real files (ffprobe) at merge time; ``ext`` hints are used only when codecs are unknown."""
    if vfam is None and vext:
        vext = vext.lower()
        if afam is None and (aext is None or aext.lower() in ("m4a", "mp4", "aac")) and vext in ("mp4", "m4v", "mov"):
            return "mp4"
        if vext == "webm" and (aext is None or aext.lower() in ("webm", "weba", "opus")):
            return "webm"
        return "mkv"
    # MP4 first: it opens on phones (MKV and WebM do not open in iPhone Photos/Files).
    if afam is None:
        return "mp4" if vfam in VIDEO_MP4 else ("webm" if vfam in VIDEO_WEBM else "mkv")
    if vfam in VIDEO_MP4 and afam in AUDIO_MP4:
        return "mp4"
    if vfam in VIDEO_WEBM and afam in AUDIO_WEBM:
        return "webm"
    return "mkv"


# ---------------------------------------------------------------- format classification
def _proto(f: dict) -> str:
    return str(f.get("protocol") or "https").split("+")[0]


def usable(f: dict) -> bool:
    if f.get("has_drm"):
        return False
    if _proto(f) not in ALLOWED_PROTOCOLS:
        return False
    note = str(f.get("format_note") or "").lower()
    if "storyboard" in note or f.get("ext") in ("mhtml", "jpg", "png", "webp"):
        return False
    return True


AUDIO_EXTS = {"m4a", "mp3", "aac", "opus", "ogg", "oga", "weba", "wav", "flac"}


def is_audio_only(f: dict) -> bool:
    vc, ac = f.get("vcodec"), f.get("acodec")
    if vc == "none":
        return ac != "none"
    if f.get("resolution") == "audio only":
        return True
    # Some extractors (seen live: Instagram DASH audio) leave vcodec unknown on audio-only streams.
    # No picture dimensions + an audio codec/bitrate/extension means it is an audio stream.
    if vc is None and not f.get("width") and not f.get("height"):
        if (ac and ac != "none") or f.get("abr") or str(f.get("ext") or "").lower() in AUDIO_EXTS:
            return True
        fid = str(f.get("format_id") or "").lower()
        return fid.endswith(("ad", "-audio", "_audio")) or "audio" in fid.split("-")
    return False


def has_audio(f: dict) -> bool | None:
    ac = f.get("acodec")
    if ac == "none":
        return False
    if ac:
        return True
    return None  # unknown: ffprobe decides after download


def is_watermarked(f: dict) -> bool:
    text = f"{f.get('format_note') or ''} {f.get('format_id') or ''}".lower()
    return "watermark" in text


def _num(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def dims(f: dict) -> tuple[int | None, int | None]:
    w, h = f.get("width"), f.get("height")
    return (int(w) if w else None, int(h) if h else None)


def pixels(f: dict) -> int:
    w, h = dims(f)
    if w and h:
        return w * h
    if h:
        return int(h * h * 16 / 9)
    return 0


def is_hdr(f: dict) -> bool:
    dr = str(f.get("dynamic_range") or "SDR").upper()
    return dr not in ("SDR", "NONE", "")


def video_key(f: dict) -> tuple:
    return (
        not is_watermarked(f),
        _num(f.get("preference")) >= 0 if f.get("preference") is not None else True,
        pixels(f),
        round(_num(f.get("fps"))),
        is_hdr(f),
        _num(f.get("vbr") or f.get("tbr")) * VCODEC_EFFICIENCY.get(vfamily(f.get("vcodec")) or "", 1.0),
        VCODEC_RANK.get(vfamily(f.get("vcodec")) or "", 0),
        _num(f.get("filesize") or f.get("filesize_approx")),
    )


def audio_tier(f: dict | None) -> int:
    """Coarse audio quality of a stream that carries sound, from its measured or listed bitrate.
    Unknown counts as middling, so a measured poor track (e.g. 32 kb/s) loses to it."""
    if not f:
        return 0
    abr = _num(f.get("abr"))
    if not abr:
        return 2
    return 4 if abr >= 112 else 3 if abr >= 80 else 2 if abr >= 56 else 1 if abr >= 40 else 0


def _is_drc(f: dict) -> bool:
    return str(f.get("format_id") or "").lower().endswith("-drc") or "drc" in str(f.get("format_note") or "").lower().split()


def _is_descriptive(f: dict) -> bool:
    return "descriptive" in str(f.get("format_note") or "").lower()


def audio_key(f: dict) -> tuple:
    return (
        _num(f.get("language_preference") if f.get("language_preference") is not None else -1),
        not _is_descriptive(f),
        not _is_drc(f),
        _num(f.get("quality")),
        _num(f.get("audio_channels")),
        ACODEC_RANK.get(afamily(f.get("acodec")) or "", 0),
        _num(f.get("abr") or f.get("tbr")),
        _num(f.get("asr")),
    )


# ---------------------------------------------------------------- labels
def quality_label(w: int | None, h: int | None) -> str:
    if w and h:
        p = min(w, h)
    elif h:
        p = h
    else:
        return "Original"
    names = [(4320, "8K"), (2160, "4K"), (1440, "2K"), (1080, "Full HD"), (720, "HD")]
    for threshold, name in names:
        if p >= threshold * 0.97 and p <= threshold * 1.03:
            return f"{p}p · {name}"
    return f"{p}p"


def _size(fs: list[dict]) -> tuple[int | None, bool]:
    total, estimate = 0, False
    for f in fs:
        if f.get("filesize"):
            total += int(f["filesize"])
        elif f.get("filesize_approx"):
            total += int(f["filesize_approx"])
            estimate = True
        else:
            return None, True
    return total, estimate


def make_option(v: dict, a: dict | None, *, compat: bool = False) -> dict:
    w, h = dims(v)
    vfam = vfamily(v.get("vcodec"))
    v_has_audio = has_audio(v)
    afam = afamily(a.get("acodec")) if a else (afamily(v.get("acodec")) if v_has_audio else None)
    container = choose_container(vfam, afam, v.get("ext"), a.get("ext") if a else None)
    if a is None and vfam is None and v.get("ext") in ("mp4", "webm", "mov"):
        container = "mp4" if v.get("ext") == "mov" else v.get("ext")
    size, est = _size([v] + ([a] if a else []))
    if a:
        audio = True
    else:
        audio = v_has_audio
    fps = _num(v.get("fps")) or None
    return {
        "id": f"{v['format_id']}+{a['format_id']}" if a else str(v["format_id"]),
        "video_format_id": str(v["format_id"]),
        "audio_format_id": str(a["format_id"]) if a else None,
        "label": quality_label(w, h),
        "width": w,
        "height": h,
        "fps": round(fps, 3) if fps else None,
        "hdr": is_hdr(v),
        "dynamic_range": v.get("dynamic_range") or ("SDR" if vfam else None),
        "vcodec": vfam,
        "vcodec_raw": v.get("vcodec"),
        "acodec": afam,
        "acodec_raw": (a or v).get("acodec") if audio else None,
        "audio_language": (a or {}).get("language") or (v.get("language") if audio else None),
        "has_audio": audio,
        "container": container,
        "filesize": size,
        "filesize_is_estimate": est,
        "tbr": round(_num(v.get("tbr")) + (_num(a.get("tbr") or a.get("abr")) if a else 0), 1) or None,
        "separate_streams": a is not None,
        "watermarked": is_watermarked(v),
        "compat": compat,
        "plays_everywhere": apple_playable(vfam, afam) and container == "mp4",
        "protocol": _proto(v),
    }


def _option_sort_key(o: dict, v: dict, a: dict | None) -> tuple:
    # "Video with its audio" comes first: a rendition that may carry sound always outranks a
    # silent one (seen live on Instagram: a video-only DASH stream with fps=30 outranked the
    # same-resolution file with sound whose fps was unlisted). Then resolution, fps, HDR, codec.
    audio_rank = {True: 2, None: 1, False: 0}[o["has_audio"]]
    vk = video_key(v)
    # Same size, frame rate and HDR: prefer the codecs every phone plays (seen live: Instagram
    # serves 1080p as both VP9 and H.264; VP9 + AAC became an MKV that iPhones cannot open).
    plays_everywhere = o["vcodec"] is None or o["plays_everywhere"]
    # Same picture size: the cleaner sound wins before video bitrate (people hear a 32 kb/s track).
    tier = audio_tier(a if a is not None else (v if o["has_audio"] is not False else None))
    return vk[:2] + (audio_rank > 0,) + vk[2:5] + (audio_rank, plays_everywhere, tier) + vk[5:] + (audio_key(a) if a else ())


def build_options(info: dict) -> dict:
    """Return ``{"options": [...], "more": [...], "default_option_id", "silent", "audio_unknown"}``."""
    formats = [f for f in (info.get("formats") or []) if usable(f) and f.get("format_id") is not None]
    if not formats and info.get("url") and info.get("format_id") is not None and usable(info):
        formats = [info]
    videos = [f for f in formats if not is_audio_only(f)]
    audios = sorted((f for f in formats if is_audio_only(f)), key=audio_key, reverse=True)
    if not videos:
        return {"options": [], "more": [], "default_option_id": None, "silent": False, "audio_unknown": False}

    best_audio = audios[0] if audios else None
    # A progressive file can carry better sound than the audio-only stream (seen live: Instagram's DASH
    # audio is 66 kb/s HE-AAC, its progressive files carry AAC-LC). When measured clearly better, take
    # the sound from that file (copied, not re-encoded) for the video-only streams.
    if best_audio is not None and _num(best_audio.get("abr")):
        richer = [f for f in videos if f.get("_probed") and has_audio(f) is True and _num(f.get("abr")) >= _num(best_audio.get("abr")) * 1.25
                  and afamily(f.get("acodec")) in AUDIO_APPLE and _proto(f) in ("http", "https")]
        if richer:
            best_audio = max(richer, key=lambda f: (_num(f.get("abr")), -_num(f.get("tbr"))))
            audios = [best_audio] + audios
    best_lang = audio_key(best_audio)[0] if best_audio else None
    same_lang = [a for a in audios if audio_key(a)[0] == best_lang]
    best_mp4_audio = next((a for a in same_lang if afamily(a.get("acodec")) in AUDIO_APPLE), None)

    # Files that carry picture + sound, measured: the best sound among them can serve another file's picture
    # (seen live: TikTok's play variants had 32 kb/s HE-AACv2; its own download file, 128 kb/s AAC-LC).
    sound_files = sorted((f for f in videos if f.get("_probed") and has_audio(f) is True and _num(f.get("abr"))
                          and afamily(f.get("acodec")) in AUDIO_APPLE and _proto(f) in ("http", "https")),
                         key=lambda f: _num(f.get("abr")), reverse=True)

    def richer_sound(v: dict) -> dict | None:
        own = _num(v.get("abr"))
        if not own or not sound_files or sound_files[0] is v:
            return None
        r = sound_files[0]
        return r if _num(r.get("abr")) >= max(own * 1.25, own + 24) else None

    cands: list[tuple[tuple, dict]] = []
    for v in videos:
        va = has_audio(v)
        if va is True or best_audio is None:
            if va is True and not is_watermarked(v) and (r := richer_sound(v)) is not None:
                o = make_option(v, r)
                cands.append((_option_sort_key(o, v, r), o))
                continue
            o = make_option(v, None)
            cands.append((_option_sort_key(o, v, None), o))
            continue
        o = make_option(v, best_audio)
        cands.append((_option_sort_key(o, v, best_audio), o))
        if not o["plays_everywhere"] and vfamily(v.get("vcodec")) in VIDEO_APPLE and best_mp4_audio and best_mp4_audio is not best_audio:
            o2 = make_option(v, best_mp4_audio, compat=True)
            cands.append((_option_sort_key(o2, v, best_mp4_audio), o2))

    cands.sort(key=lambda t: t[0], reverse=True)
    # Hide watermarked renditions entirely when a clean one exists.
    if any(not o["watermarked"] for _, o in cands):
        cands = [(k, o) for k, o in cands if not o["watermarked"]]

    seen_ids: set[str] = set()
    groups: dict[tuple, dict] = {}
    primary: list[dict] = []
    more: list[dict] = []
    for _, o in cands:
        if o["id"] in seen_ids:
            continue
        seen_ids.add(o["id"])
        gkey = (o["width"], o["height"], round(o["fps"] or 0), o["hdr"])
        g = groups.setdefault(gkey, {"best": None, "mp4": None})
        if g["best"] is None:
            g["best"] = o
            primary.append(o)
        elif o["plays_everywhere"] and not g["best"]["plays_everywhere"] and g["mp4"] is None:
            g["mp4"] = o
            o = dict(o, compat=True)
            primary.append(o)
        else:
            more.append(o)

    primary = add_iphone_conversions(primary)
    silent = all(o["has_audio"] is False for o in primary)
    audio_unknown = any(o["has_audio"] is None for o in primary)
    return {
        "options": primary,
        "more": more[:40],
        "default_option_id": primary[0]["id"] if primary else None,
        "silent": silent,
        "audio_unknown": audio_unknown,
    }


CONVERT_SUFFIX = "~h264"


def add_iphone_conversions(primary: list[dict]) -> list[dict]:
    """iPhone/iPad cannot decode VP9/AV1. For every size above the largest version that already
    plays on iPhone, offer an explicit H.264 conversion of the original (opt-in, labelled; the
    original stays the default elsewhere)."""
    native = [o for o in primary if o["plays_everywhere"]]
    best_native = max((min(o["width"] or 0, o["height"] or 0) for o in native), default=0)
    out = []
    for o in primary:
        out.append(o)
        short = min(o["width"] or 0, o["height"] or 0)
        if (not o["plays_everywhere"] and not o.get("converted") and o["vcodec"] in ("vp9", "av1")
                and not o["hdr"] and short > best_native):
            out.append(dict(o, id=o["id"] + CONVERT_SUFFIX, converted=True, plays_everywhere=True, compat=True,
                            vcodec="h264", vcodec_raw="avc1 (converted)", container="mp4",
                            source_vcodec=o["vcodec"], source_container=o["container"],
                            acodec=o["acodec"] if o["acodec"] in AUDIO_APPLE else ("aac" if o["acodec"] else None),
                            filesize=None, filesize_is_estimate=True))
    return out


def find_formats(info: dict, option_id: str) -> tuple[dict | None, dict | None]:
    """Locate the exact formats for an option id in a (fresh) extraction."""
    if option_id.endswith(CONVERT_SUFFIX):
        option_id = option_id[: -len(CONVERT_SUFFIX)]
    by_id = {str(f.get("format_id")): f for f in (info.get("formats") or []) if usable(f)}
    if not by_id and info.get("format_id") is not None:
        by_id = {str(info["format_id"]): info}
    if option_id in by_id:
        return by_id[option_id], None
    if "+" in option_id:
        # format ids may themselves contain '+', so try every split point
        for i, ch in enumerate(option_id):
            if ch == "+":
                v, a = option_id[:i], option_id[i + 1:]
                if v in by_id and a in by_id:
                    return by_id[v], by_id[a]
    return None, None
