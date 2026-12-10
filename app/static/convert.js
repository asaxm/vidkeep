"use strict";
// On-device H.264 conversion (WebCodecs + Mediabunny, MPL-2.0, vendored under /static/vendor/mediabunny).
// Used when the best quality exists only in VP9/AV1, which iPhone Photos can't play. The server delivers the
// original streams untouched; the phone's own hardware H.264 encoder converts them in seconds. Audio is copied
// bit for bit. The result is checked (codec, resolution, frame rate, duration, audio) before it is offered.
window.VKConvert = (() => {
  const LIB = "/static/vendor/mediabunny/mediabunny.min.mjs";
  const MAX_BYTES = 600 * 1024 * 1024;
  let libPromise = null;
  const lib = () => (libPromise = libPromise || import(LIB));

  // Visually transparent bitrate for a hardware H.264 encoder: ~0.2 bit per pixel per frame
  // (12 Mb/s for 1080×1920 at 30 fps), never below 2.5× the source bitrate, capped at 60 Mb/s.
  function targetBitrate(w, h, fps, srcBitrate) {
    const byPixels = w * h * (fps || 30) * 0.2;
    return Math.round(Math.min(60e6, Math.max(4e6, byPixels, (srcBitrate || 0) * 2.5)));
  }

  function avcLevel(w, h, fps) {
    const mbs = Math.ceil(w / 16) * Math.ceil(h / 16), rate = mbs * (fps || 30);
    if (mbs <= 8192 && rate <= 245760) return "28";   // 4.0
    if (mbs <= 8704 && rate <= 522240) return "32";   // 4.2
    if (mbs <= 22080 && rate <= 983040) return "33";  // 5.1 (still not enough for some 4K60 → 5.2)
    return "34";
  }

  // Quick capability check, before anything is downloaded.
  async function supported(option) {
    try {
      if (!window.VideoEncoder || !window.VideoDecoder || !window.EncodedVideoChunk) return false;
      const w = option.width || 1080, h = option.height || 1920, fps = option.fps || 30;
      const src = option.source_vcodec || option.vcodec;
      const dec = src === "av1" ? "av01.0.08M.08" : src === "vp9" ? "vp09.00.40.08" : null;
      if (!dec) return false;
      const d = await VideoDecoder.isConfigSupported({ codec: dec, codedWidth: w, codedHeight: h });
      if (!d.supported) return false;
      const e = await VideoEncoder.isConfigSupported({ codec: `avc1.6400${avcLevel(w, h, fps)}`, width: w, height: h,
        bitrate: targetBitrate(w, h, fps), framerate: fps, avc: { format: "avc" } });
      return !!e.supported;
    } catch { return false; }
  }

  async function describe(mb, source) {
    const input = new mb.Input({ source, formats: mb.ALL_FORMATS });
    const v = await input.getPrimaryVideoTrack();
    const a = await input.getPrimaryAudioTrack();
    const duration = await input.computeDuration();
    const out = { duration, video: null, audio: null };
    if (v) {
      const stats = await v.computePacketStats(240);
      out.video = { codec: v.codec, width: v.displayWidth, height: v.displayHeight, codedWidth: v.codedWidth, codedHeight: v.codedHeight,
        rotation: v.rotation, fps: stats.averagePacketRate, bitrate: stats.averageBitrate, codecString: await v.getCodecParameterString() };
    }
    if (a) out.audio = { codec: a.codec, channels: a.numberOfChannels, sampleRate: a.sampleRate };
    input.dispose && input.dispose();
    return out;
  }

  // blob: the original file from the server. onProgress(fraction). Returns { blob, report }.
  async function convert(blob, onProgress, signal) {
    if (blob.size > MAX_BYTES) throw new Error("too_large_for_device");
    const mb = await lib();
    const src = await describe(mb, new mb.BlobSource(blob));
    if (!src.video) throw new Error("no_video");
    const sv = src.video;
    const bitrate = targetBitrate(sv.width, sv.height, sv.fps, sv.bitrate);
    const input = new mb.Input({ source: new mb.BlobSource(blob), formats: mb.ALL_FORMATS });
    const output = new mb.Output({ format: new mb.Mp4OutputFormat({ fastStart: "in-memory" }), target: new mb.BufferTarget() });
    const conversion = await mb.Conversion.init({
      input, output,
      video: { codec: "avc", bitrate, forceTranscode: true, hardwareAcceleration: "no-preference" },
      audio: src.audio && src.audio.codec === "aac" ? {} : { codec: "aac", bitrate: 192e3 },
    });
    if (!conversion.isValid) throw new Error("conversion_invalid:" + (conversion.discardedTracks || []).map((d) => d.reason).join(","));
    if ((conversion.discardedTracks || []).length) throw new Error("track_discarded:" + conversion.discardedTracks.map((d) => d.reason).join(","));
    conversion.onProgress = (p) => onProgress && onProgress(Math.max(0, Math.min(1, p)));
    if (signal) signal.addEventListener("abort", () => conversion.cancel(), { once: true });
    const t0 = performance.now();
    await conversion.execute();
    const seconds = (performance.now() - t0) / 1000;
    const result = new Blob([output.target.buffer], { type: "video/mp4" });
    // Check what was produced before offering it.
    const o = await describe(mb, new mb.BlobSource(result));
    const issues = [];
    if (!o.video || o.video.codec !== "avc") issues.push("not_h264");
    if (o.video && (o.video.width !== sv.width || o.video.height !== sv.height)) issues.push("resolution_changed");
    if (o.video && sv.fps && Math.abs(o.video.fps - sv.fps) > sv.fps * 0.03) issues.push("frame_rate_changed");
    if (src.audio && !o.audio) issues.push("audio_missing");
    if (src.duration && Math.abs(o.duration - src.duration) > Math.max(1, src.duration * 0.03)) issues.push("duration_mismatch");
    if (issues.length) throw new Error("verification_failed:" + issues.join(","));
    return { blob: result, report: { source: src, output: o, seconds, bitrate, audioCopied: !!(src.audio && src.audio.codec === "aac") } };
  }

  return { supported, convert, targetBitrate, warm: () => lib().catch(() => null) };
})();
