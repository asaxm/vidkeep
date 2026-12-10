"use strict";
(() => {
  // ------------------------------------------------------------------ i18n
  const T = {
    en: {
      headline: "Save videos in their original quality",
      subhead: "Paste a link from Instagram, TikTok, Facebook, X, Pinterest and more. No re-encoding, no watermark added.",
      url_label: "Video or post link", url_placeholder: "https://…", paste: "Paste", clear: "Clear link", analyze: "Analyze",
      analyzing: "Analyzing the link…", detected: "Detected: {p}", choose_video: "This post has several videos — choose one",
      quality: "Quality", more_formats: "More formats (other codecs)", download: "Download",
      best: "Best", compat: "MP4 · plays everywhere", iphone: "iPhone · converted", no_audio: "no audio", audio_unknown: "audio unknown", estimate: "est.",
      size_unknown: "size unknown", cancel: "Cancel", ready: "Your video is ready", save: "Save video", share: "Share / Save to Photos",
      again: "Download another video", tech: "Technical details",
      ios_tip: "iPhone: the file goes to Files › Downloads. To put it in Photos, use “Share / Save to Photos”, or open it in Files and tap Share › Save Video.",
      silent_note: "This video has no sound at the source — the platform serves it without an audio track.",
      silent_badge: "Silent video (no audio at source)",
      audio_unknown_note: "The platform does not say whether this video has sound; it will be checked after download.",
      note_webm: "Best quality here is only available as VP9/AV1 + Opus, saved as WebM without conversion. It plays in browsers, Android and VLC; iPhone Photos can't open WebM — pick an “MP4 · plays everywhere” option if you need that.",
      note_mkv: "These streams can't be stored in MP4 without converting them, so the file is saved as MKV (plays in VLC and most desktop players, not in iPhone Photos).",
      note_wm: "The platform only offers a watermarked version of this video.",
      note_convert: "This platform only provides this quality in VP9, which iPhone can't play, so the server converts it to H.264 at very high quality (same resolution, frame rate and length; audio kept as is). Your device can't do this conversion itself, so our free server does it, which is slow: it can take 30 minutes or more.",
      note_convert_device: "This platform only provides this quality in VP9, which iPhone Photos can't play. After the download, your phone converts it to H.264 itself — usually in seconds — at very high quality: same resolution, frame rate and length, sound unchanged.",
      st_fetching: "Getting the original file…", st_device: "Converting on your device (H.264, high quality)…", st_device_check: "Checking the converted file…",
      ios_unplayable: "This file is {c}, which iPhone can't play (you'd only hear the sound). Your device couldn't convert it, so choose a quality marked “plays on iPhone”, or the “iPhone · converted” option.",
      orig_link: "Original file ({c}, won't play in iPhone Photos)",
      device_fallback: "Your device couldn't convert this video, so the server is converting it instead. This is slow on our free server (30 minutes or more); you can also cancel and choose a quality that already plays on iPhone.",
      proc_device: "Converted on your device to H.264 ({b} Mb/s, device encoder) in {s} s; audio copied unchanged",
      note_ios: "Selected the best version that plays on iPhone. {q} is also available above, but only in VP9, which iPhone Photos can't play (it plays on Android, PC and in VLC).",
      note_codec: "This quality only exists in VP9/AV1, which iPhone Photos may not play. Choose an option marked “MP4 · plays everywhere” if you need it on iPhone.",
      st_queued: "Waiting in line…", st_queued_pos: "Waiting in line (position {n})…", st_preparing: "Getting fresh links from the platform…",
      st_downloading: "Downloading original streams…", st_retrying: "Link expired — refreshing and retrying…",
      st_merging: "Combining video and audio (stream copy, no re-encoding)…", st_converting: "Converting to H.264 for iPhone (high quality)…", st_verifying: "Checking the file…",
      st_cancelled: "Download cancelled.", st_ready: "Ready", st_error: "Failed", st_expired: "Expired",
      expires: "The file is deleted from the server {m} minutes after it's ready.",
      privacy: "No account needed. Links you paste aren't stored, and files are deleted automatically after {m} minutes.",
      legal: "Only download content you have the right to save. DRM-protected and private content is not supported.",
      platforms: "Supported platforms", platform_legend: "Status comes from real test downloads on this server, not from a feature list.",
      platforms_meta: "Last checked: {d}", platforms_never: "Not yet checked on the live server.",
      s_verified: "Working", s_partial: "Partly working", s_unavailable: "Temporarily unavailable", s_unsupported: "Not supported", s_untested: "Not verified yet",
      retry: "Try again", choose_other: "Choose another quality",
      demo_banner: "Demo mode — this preview uses built-in sample videos, not real platform downloads.",
      access_title: "Private access", access_label: "Access code", access_button: "Continue", access_wrong: "That code isn't right.",
      t_resolution: "Resolution", t_fps: "Frame rate", t_video: "Video codec", t_audio: "Audio", t_container: "Container", t_size: "File size",
      t_hdr: "Colour / HDR", t_processing: "Processing", t_lossless: "Stream check", t_duration: "Duration", t_source: "Source format",
      lossless_identical: "bit-identical to the platform's stream ✓", lossless_original: "original file, unmodified ✓",
      lossless_framing: "same coded data, container framing rewritten (no re-encoding)", lossless_prefix: "bit-identical to the platform's best sound track, ended with the picture ✓", lossless_converted: "converted to H.264 for iPhone (same resolution and frame rate)", none: "none (silent)",
      proc_copy: "Stream copy (remux) — no re-encoding", lv_video: "Video", lv_audio: "Audio", proc_orig: "Original file delivered unchanged",
      errors: {
        invalid_url: "That doesn't look like a valid link. Paste the full address of a video or post.",
        blocked_destination: "That address can't be used.",
        dns_failed: "That website couldn't be reached. Check the link.",
        unsupported: "This website isn't supported, or the link isn't a video page.",
        platform_disabled: "YouTube isn't supported on this site.",
        private: "This video is private. Only public videos can be downloaded.",
        login_required: "The platform requires signing in to view this video, so it can't be downloaded here.",
        age_restricted: "This video is age-restricted and needs a signed-in account.",
        geo_blocked: "This video isn't available in the server's region.",
        paywalled: "This video is for members or paid viewers only.",
        drm: "This video is DRM-protected and can't be downloaded.",
        unavailable: "This video was removed, deleted, or doesn't exist.",
        live_not_supported: "Live streams and upcoming premieres can't be downloaded. Try again after the stream has ended.",
        no_formats: "No downloadable video was found at this link.",
        playlist_not_supported: "That's a playlist or channel. Paste the link of a single video.",
        blocked_by_platform: "The platform is temporarily blocking requests from this server. Please try again later.",
        rate_limited: "The platform is limiting requests right now. Please try again in a few minutes.",
        rate_limited_local: "Too many requests. Please wait a minute and try again.",
        access_denied: "The platform refused the download. Please try again.",
        network: "Network problem while contacting the platform. Please try again.",
        quality_unavailable: "That quality is no longer offered by the platform. Choose one of the available qualities below.",
        too_long: "This video is longer than this server allows.", too_large: "This video is larger than this server allows.",
        server_busy: "The server is busy right now. Please try again in a moment.",
        too_many_active: "You already have several downloads running. Wait for one to finish.",
        timeout: "This download took too long and was stopped. Please try again.",
        verification_failed: "The finished file didn't pass the quality check, so it wasn't delivered. Please try again or choose another quality.",
        analysis_expired: "This analysis expired. Analyze the link again.",
        expired: "This download link has expired. Analyze the link again to get a new file.",
        cancelled: "Download cancelled.", not_found: "Download not found.", auth_required: "Please enter the access code.",
        extraction_failed: "Couldn't read this video. The platform may have changed; please try again later.",
        download_failed: "The download failed. Please try again.", internal_error: "Something went wrong on the server. Please try again.",
        remux_failed: "Combining video and audio failed.", probe_failed: "The downloaded file couldn't be read.",
        convert_out_of_memory: "The server ran out of memory converting this video for iPhone. Please try again in a few minutes, or choose another quality that plays on iPhone.",
        convert_failed: "Converting for iPhone failed. Please try again or choose another quality.",
        offline: "You appear to be offline.",
      },
    },
    ar: {
      headline: "احفظ الفيديوهات بجودتها الأصلية",
      subhead: "الصق رابطًا من إنستغرام أو تيك توك أو فيسبوك أو إكس أو بنترست وغيرها. بدون إعادة ترميز وبدون إضافة علامة مائية.",
      url_label: "رابط الفيديو أو المنشور", url_placeholder: "https://…", paste: "لصق", clear: "مسح الرابط", analyze: "تحليل",
      analyzing: "جارٍ تحليل الرابط…", detected: "المنصة: {p}", choose_video: "هذا المنشور يحتوي على عدة فيديوهات — اختر واحدًا",
      quality: "الجودة", more_formats: "صيغ أخرى (ترميزات مختلفة)", download: "تنزيل",
      best: "الأفضل", compat: "MP4 · يعمل في كل مكان", iphone: "للآيفون · محوّل", no_audio: "بدون صوت", audio_unknown: "الصوت غير معروف", estimate: "تقديري",
      size_unknown: "الحجم غير معروف", cancel: "إلغاء", ready: "الفيديو جاهز", save: "حفظ الفيديو", share: "مشاركة / حفظ في الصور",
      again: "تنزيل فيديو آخر", tech: "التفاصيل التقنية",
      ios_tip: "على الآيفون: يُحفظ الملف في تطبيق الملفات › التنزيلات. لنقله إلى الصور استخدم «مشاركة / حفظ في الصور»، أو افتحه في الملفات ثم مشاركة › حفظ الفيديو.",
      silent_note: "هذا الفيديو بدون صوت في المصدر — المنصة تعرضه بلا مسار صوتي.",
      silent_badge: "فيديو صامت (لا يوجد صوت في المصدر)",
      audio_unknown_note: "المنصة لا توضّح إن كان للفيديو صوت؛ سيتم التحقق بعد التنزيل.",
      note_webm: "أعلى جودة هنا متاحة فقط بترميز VP9/AV1 مع Opus، وتُحفظ بصيغة WebM دون تحويل. تعمل في المتصفحات وأندرويد وVLC؛ تطبيق الصور في الآيفون لا يفتح WebM — اختر خيار «MP4 · يعمل في كل مكان» إن احتجت ذلك.",
      note_mkv: "لا يمكن حفظ هذه المسارات في MP4 دون تحويلها، لذا يُحفظ الملف بصيغة MKV (يعمل في VLC ومعظم مشغلات الكمبيوتر، وليس في صور الآيفون).",
      note_wm: "المنصة لا توفر سوى نسخة بعلامة مائية من هذا الفيديو.",
      note_convert: "المنصة توفر هذه الجودة بترميز VP9 فقط ولا يشغّله الآيفون، لذا يحوّلها الخادم إلى H.264 بجودة عالية جدًا (نفس الدقة ومعدل الإطارات والمدة، والصوت كما هو). جهازك لا يدعم هذا التحويل، لذا يقوم به خادمنا المجاني وهو بطيء: قد يستغرق 30 دقيقة أو أكثر.",
      note_convert_device: "المنصة توفر هذه الجودة بترميز VP9 فقط ولا يفتحه تطبيق الصور في الآيفون. بعد التنزيل يحوّلها جهازك بنفسه إلى H.264 — عادةً خلال ثوانٍ — بجودة عالية جدًا: نفس الدقة ومعدل الإطارات والمدة، والصوت كما هو.",
      st_fetching: "جارٍ جلب الملف الأصلي…", st_device: "جارٍ التحويل على جهازك (H.264 بجودة عالية)…", st_device_check: "جارٍ فحص الملف المحوَّل…",
      ios_unplayable: "هذا الملف بترميز {c} ولا يشغّله الآيفون (ستسمع الصوت فقط). تعذّر على جهازك تحويله، لذا اختر جودة مكتوب عليها «يعمل على الآيفون» أو خيار «الآيفون · محوَّل».",
      orig_link: "الملف الأصلي ({c}، لا يعمل في تطبيق الصور)",
      device_fallback: "تعذّر على جهازك تحويل هذا الفيديو، لذا يحوّله الخادم بدلًا من ذلك. التحويل على خادمنا المجاني بطيء (30 دقيقة أو أكثر)، ويمكنك الإلغاء واختيار جودة تعمل على الآيفون مباشرة.",
      proc_device: "حُوِّل على جهازك إلى H.264 ‏({b} ميغابت/ث، بمرمّز الجهاز) خلال {s} ث، والصوت منسوخ كما هو",
      note_ios: "اخترنا أفضل نسخة تعمل على الآيفون. الجودة {q} متاحة أيضًا في الأعلى لكن بترميز VP9 الذي لا يشغّله تطبيق الصور في الآيفون (تعمل على أندرويد والكمبيوتر وVLC).",
      note_codec: "هذه الجودة متاحة فقط بترميز VP9/AV1 وقد لا يشغّلها تطبيق الصور في الآيفون. اختر خيارًا مكتوبًا عليه «MP4 · يعمل في كل مكان» إن احتجته على الآيفون.",
      st_queued: "في قائمة الانتظار…", st_queued_pos: "في قائمة الانتظار (الترتيب {n})…", st_preparing: "جارٍ جلب روابط حديثة من المنصة…",
      st_downloading: "جارٍ تنزيل المسارات الأصلية…", st_retrying: "انتهت صلاحية الرابط — جارٍ التحديث وإعادة المحاولة…",
      st_merging: "جارٍ دمج الصورة والصوت (نسخ مباشر بدون إعادة ترميز)…", st_converting: "جارٍ التحويل إلى H.264 للآيفون (جودة عالية)…", st_verifying: "جارٍ فحص الملف…",
      st_cancelled: "تم إلغاء التنزيل.", st_ready: "جاهز", st_error: "فشل", st_expired: "منتهي",
      expires: "يُحذف الملف من الخادم بعد {m} دقيقة من جاهزيته.",
      privacy: "لا حاجة لحساب. الروابط التي تلصقها لا تُحفظ، والملفات تُحذف تلقائيًا بعد {m} دقيقة.",
      legal: "نزّل فقط المحتوى الذي يحق لك حفظه. المحتوى المحمي بـ DRM والمحتوى الخاص غير مدعومين.",
      platforms: "المنصات المدعومة", platform_legend: "الحالة مأخوذة من تنزيلات تجريبية حقيقية على هذا الخادم، وليس من قائمة ميزات.",
      platforms_meta: "آخر فحص: {d}", platforms_never: "لم يتم الفحص على الخادم المباشر بعد.",
      s_verified: "يعمل", s_partial: "يعمل جزئيًا", s_unavailable: "غير متاح مؤقتًا", s_unsupported: "غير مدعوم", s_untested: "لم يُتحقق بعد",
      retry: "حاول مجددًا", choose_other: "اختر جودة أخرى",
      demo_banner: "وضع العرض التجريبي — هذه المعاينة تستخدم فيديوهات نموذجية مدمجة، وليست تنزيلات حقيقية من المنصات.",
      access_title: "دخول خاص", access_label: "رمز الدخول", access_button: "متابعة", access_wrong: "الرمز غير صحيح.",
      t_resolution: "الدقة", t_fps: "معدل الإطارات", t_video: "ترميز الفيديو", t_audio: "الصوت", t_container: "الحاوية", t_size: "حجم الملف",
      t_hdr: "الألوان / HDR", t_processing: "المعالجة", t_lossless: "فحص المسارات", t_duration: "المدة", t_source: "صيغة المصدر",
      lossless_identical: "مطابق بت ببت لمسار المنصة ✓", lossless_original: "الملف الأصلي دون أي تعديل ✓",
      lossless_framing: "نفس البيانات المرمّزة، أُعيد تغليف الحاوية فقط (بدون إعادة ترميز)", lossless_prefix: "مطابق بت ببت لأفضل مسار صوت لدى المنصة، وينتهي مع نهاية الصورة ✓", lossless_converted: "محوّل إلى H.264 للآيفون (نفس الدقة ومعدل الإطارات)", none: "لا يوجد (صامت)",
      proc_copy: "نسخ المسارات (إعادة تغليف) — بدون إعادة ترميز", lv_video: "الفيديو", lv_audio: "الصوت", proc_orig: "الملف الأصلي كما هو",
      errors: {
        invalid_url: "هذا لا يبدو رابطًا صالحًا. الصق العنوان الكامل للفيديو أو المنشور.",
        blocked_destination: "لا يمكن استخدام هذا العنوان.",
        dns_failed: "تعذّر الوصول إلى هذا الموقع. تحقّق من الرابط.",
        unsupported: "هذا الموقع غير مدعوم، أو الرابط ليس صفحة فيديو.",
        platform_disabled: "يوتيوب غير مدعوم في هذا الموقع.",
        private: "هذا الفيديو خاص. يمكن تنزيل الفيديوهات العامة فقط.",
        login_required: "المنصة تطلب تسجيل الدخول لمشاهدة هذا الفيديو، لذا لا يمكن تنزيله هنا.",
        age_restricted: "هذا الفيديو مقيّد بالعمر ويتطلب حسابًا مسجّلًا.",
        geo_blocked: "هذا الفيديو غير متاح في منطقة الخادم.",
        paywalled: "هذا الفيديو للأعضاء أو المشتركين المدفوعين فقط.",
        drm: "هذا الفيديو محمي بـ DRM ولا يمكن تنزيله.",
        unavailable: "هذا الفيديو محذوف أو أُزيل أو غير موجود.",
        live_not_supported: "لا يمكن تنزيل البث المباشر أو العروض القادمة. حاول بعد انتهاء البث.",
        no_formats: "لم يُعثر على فيديو قابل للتنزيل في هذا الرابط.",
        playlist_not_supported: "هذا رابط قائمة تشغيل أو قناة. الصق رابط فيديو واحد.",
        blocked_by_platform: "المنصة تحظر طلبات هذا الخادم مؤقتًا. حاول لاحقًا.",
        rate_limited: "المنصة تحدّ من الطلبات الآن. حاول بعد بضع دقائق.",
        rate_limited_local: "طلبات كثيرة. انتظر دقيقة ثم حاول مجددًا.",
        access_denied: "رفضت المنصة التنزيل. حاول مجددًا.",
        network: "مشكلة في الاتصال بالمنصة. حاول مجددًا.",
        quality_unavailable: "هذه الجودة لم تعد متاحة من المنصة. اختر إحدى الجودات المتاحة أدناه.",
        too_long: "هذا الفيديو أطول من المسموح على هذا الخادم.", too_large: "هذا الفيديو أكبر من المسموح على هذا الخادم.",
        server_busy: "الخادم مشغول الآن. حاول بعد لحظات.",
        too_many_active: "لديك عدة تنزيلات قيد التشغيل. انتظر حتى ينتهي أحدها.",
        timeout: "استغرق التنزيل وقتًا طويلًا وتم إيقافه. حاول مجددًا.",
        verification_failed: "الملف النهائي لم يجتز فحص الجودة فلم يُسلَّم. حاول مجددًا أو اختر جودة أخرى.",
        convert_out_of_memory: "نفدت ذاكرة الخادم أثناء تحويل الفيديو للآيفون. حاول مجددًا بعد دقائق أو اختر جودة أخرى تعمل على الآيفون.",
        convert_failed: "فشل التحويل للآيفون. حاول مجددًا أو اختر جودة أخرى.",
        analysis_expired: "انتهت صلاحية التحليل. حلّل الرابط مرة أخرى.",
        expired: "انتهت صلاحية رابط التنزيل. حلّل الرابط مرة أخرى للحصول على ملف جديد.",
        cancelled: "تم إلغاء التنزيل.", not_found: "التنزيل غير موجود.", auth_required: "يرجى إدخال رمز الدخول.",
        extraction_failed: "تعذّرت قراءة هذا الفيديو. ربما غيّرت المنصة شيئًا؛ حاول لاحقًا.",
        download_failed: "فشل التنزيل. حاول مجددًا.", internal_error: "حدث خطأ في الخادم. حاول مجددًا.",
        remux_failed: "فشل دمج الصورة والصوت.", probe_failed: "تعذّرت قراءة الملف المنزّل.",
        offline: "يبدو أنك غير متصل بالإنترنت.",
      },
    },
  };

  const PLATFORMS = [
    ["YouTube", /(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$/], ["Instagram", /(^|\.)(instagram\.com|instagr\.am)$/],
    ["TikTok", /(^|\.)tiktok\.com$/], ["Facebook", /(^|\.)(facebook\.com|fb\.watch|fb\.com)$/], ["X / Twitter", /(^|\.)(x\.com|twitter\.com|t\.co)$/],
    ["Reddit", /(^|\.)(reddit\.com|redd\.it)$/], ["Pinterest", /(^|\.)(pinterest\.[a-z.]+|pin\.it)$/], ["Threads", /(^|\.)threads\.(net|com)$/],
    ["Snapchat", /(^|\.)snapchat\.com$/], ["Vimeo", /(^|\.)vimeo\.com$/], ["Dailymotion", /(^|\.)(dailymotion\.com|dai\.ly)$/],
    ["Twitch", /(^|\.)twitch\.tv$/], ["LinkedIn", /(^|\.)linkedin\.com$/], ["Bilibili", /(^|\.)(bilibili\.com|b23\.tv)$/],
    ["Streamable", /(^|\.)streamable\.com$/], ["Tumblr", /(^|\.)tumblr\.com$/], ["Bluesky", /(^|\.)bsky\.app$/],
  ];

  const $ = (id) => document.getElementById(id);
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } },
    sget(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
    sset(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch { /* ignore */ } },
  };
  let lang = store.get("vk_lang") || ((navigator.language || "").toLowerCase().startsWith("ar") ? "ar" : "en");
  let cfg = { retention_minutes: 60 };
  let analysis = null, entryIdx = 0, selected = null, job = null, pollTimer = null, lastJobView = null, lastError = null, platformsData = null;
  const isIOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  // Converted options are converted on the device when it can (seconds, hardware encoder); the server is the fallback.
  const devSupport = new Map();
  const canDevice = (o) => {
    if (!o || !o.converted || !window.VKConvert) return Promise.resolve(false);
    if (!devSupport.has(o.id)) devSupport.set(o.id, window.VKConvert.supported(o).then((ok) => { o._device = ok; return ok; }));
    return devSupport.get(o.id);
  };
  const baseId = (id) => id.replace(/~h264$/, "");

  const t = (key, vars) => {
    let s = (T[lang] && T[lang][key]) ?? T.en[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, v);
    return s;
  };
  const terr = (code) => (T[lang].errors[code] || T.en.errors[code] || T[lang].errors.internal_error);
  const nf = (n, opts) => new Intl.NumberFormat(lang === "ar" ? "ar-u-nu-latn" : "en", opts).format(n);

  function applyLang() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    $("lang").textContent = lang === "ar" ? "English" : "عربي";
    $("lang").lang = lang === "ar" ? "en" : "ar";
    document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
    $("privacy").textContent = t("privacy", { m: cfg.retention_minutes });
    $("expiry-note").textContent = t("expires", { m: cfg.retention_minutes });
    document.title = lang === "ar" ? "VidKeep — احفظ الفيديوهات بجودتها الأصلية" : "VidKeep — save videos in original quality";
    detect();
    if (analysis) renderAnalysis();
    if (lastJobView) renderJob(lastJobView);
    if (lastError) showError(lastError.code, lastError.opts);
    if (platformsData) renderPlatforms();
  }

  // ------------------------------------------------------------------ helpers
  const fmtBytes = (b) => {
    if (b == null) return "";
    const u = ["B", "KB", "MB", "GB"]; let i = 0; let v = b;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return `${nf(v, { maximumFractionDigits: v < 10 && i > 1 ? 1 : 0 })} ${u[i]}`;
  };
  const fmtDur = (s) => {
    if (!s && s !== 0) return "";
    s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
    return (h ? `${h}:${String(m).padStart(2, "0")}` : `${m}`) + `:${String(x).padStart(2, "0")}`;
  };
  const CODEC = { h264: "H.264", hevc: "HEVC", vp9: "VP9", vp8: "VP8", av1: "AV1", aac: "AAC", opus: "Opus", vorbis: "Vorbis", mp3: "MP3", eac3: "E-AC-3", ac3: "AC-3", flac: "FLAC", alac: "ALAC" };
  const codec = (c) => (c ? CODEC[c] || c.toUpperCase() : "");

  async function api(path, opts = {}) {
    const init = { method: opts.method || "GET", headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (opts.body) { init.body = JSON.stringify(opts.body); init.headers["Content-Type"] = "application/json"; }
    let res;
    try { res = await fetch(path, init); } catch { throw { code: navigator.onLine === false ? "offline" : "network", temporary: true }; }
    let data = {};
    try { data = await res.json(); } catch { /* empty */ }
    if (!res.ok) throw (data.error || { code: res.status === 401 ? "auth_required" : "internal_error", temporary: true });
    return data;
  }

  function detect() {
    const v = $("url").value.trim();
    $("clear").hidden = !v;
    let host = "";
    try { host = new URL(/^https?:\/\//i.test(v) ? v : `https://${v}`).hostname.toLowerCase(); } catch { /* not a URL yet */ }
    const hit = host && PLATFORMS.find(([, re]) => re.test(host));
    if (hit) { $("detected").hidden = false; $("detected").textContent = t("detected", { p: hit[0] }); } else { $("detected").hidden = true; }
  }

  function setNotice(kind, text, buttons = []) {
    const box = $("notice");
    box.replaceChildren();
    if (!kind) return;
    const div = document.createElement("div");
    div.className = `notice ${kind}`;
    const row = document.createElement("div"); row.className = "row";
    const p = document.createElement("span");
    if (kind === "info") { const sp = document.createElement("span"); sp.className = "spinner"; p.append(sp, " "); }
    p.append(text);
    row.append(p);
    for (const [label, fn] of buttons) { const b = document.createElement("button"); b.type = "button"; b.className = "secondary"; b.textContent = label; b.onclick = fn; row.append(b); }
    div.append(row); box.append(div);
  }

  function showError(code, opts = {}) {
    lastError = { code, opts };
    const btns = [];
    if (opts.retry) btns.push([t("retry"), opts.retry]);
    setNotice("error", terr(code), btns);
  }

  // ------------------------------------------------------------------ analyze
  async function analyze(ev) {
    ev && ev.preventDefault();
    const url = $("url").value.trim();
    if (!url) { $("url").focus(); return; }
    stopPolling(); job = null; lastJobView = null; lastError = null;
    $("result").hidden = true; $("job").hidden = true; $("done").hidden = true;
    $("analyze").disabled = true;
    setNotice("info", t("analyzing"));
    try {
      analysis = await api("/api/analyze", { method: "POST", body: { url } });
      entryIdx = analysis.entries[0].index; selected = null;
      setNotice(null);
      renderAnalysis();
      $("result").hidden = false;
      $("result").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) {
      analysis = null;
      if (e.code === "auth_required") return showAccess();
      showError(e.code, { retry: e.temporary ? analyze : null });
    } finally { $("analyze").disabled = false; }
  }

  const currentEntry = () => analysis && analysis.entries.find((x) => x.index === entryIdx);

  function renderAnalysis() {
    const e = currentEntry(); if (!e) return;
    // multi-video chooser
    const multi = analysis.entries.length > 1;
    $("entries").hidden = !multi;
    if (multi) {
      const list = $("entry-list"); list.replaceChildren();
      analysis.entries.forEach((x, n) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "entry"; b.setAttribute("role", "radio"); b.setAttribute("aria-checked", String(x.index === entryIdx));
        const th = document.createElement("div"); th.className = "et";
        if (x.has_thumbnail) { const im = document.createElement("img"); im.alt = ""; im.loading = "lazy"; im.src = `/api/thumb/${analysis.analysis_id}/${x.index}`; im.onerror = () => im.remove(); th.append(im); } else th.textContent = "▶";
        const sp = document.createElement("span"); sp.textContent = `${n + 1}. ${x.title}${x.duration ? " · " + fmtDur(x.duration) : ""}`;
        b.append(th, sp);
        b.onclick = () => { entryIdx = x.index; selected = null; renderAnalysis(); };
        list.append(b);
      });
    }
    // card
    $("title").textContent = e.title;
    $("uploader").textContent = e.uploader || "";
    $("uploader").hidden = !e.uploader;
    $("platform-chip").textContent = analysis.platform.name;
    const st = analysis.platform_status;
    $("status-chip").hidden = st === "verified";
    $("status-chip").className = "chip warn";
    $("status-chip").textContent = t(`s_${st || "untested"}`);
    $("duration").hidden = !e.duration; $("duration").textContent = fmtDur(e.duration);
    const img = $("thumb");
    if (e.has_thumbnail) {
      img.hidden = false; $("thumb-fallback").hidden = true;
      img.onerror = () => { img.hidden = true; $("thumb-fallback").hidden = false; };
      img.src = `/api/thumb/${analysis.analysis_id}/${e.index}`;
    } else { img.hidden = true; img.removeAttribute("src"); $("thumb-fallback").hidden = false; }
    // options
    if (!selected || ![...e.options, ...e.more_options].some((o) => o.id === selected)) {
      selected = e.default_option_id;
      // iPhone/iPad cannot play VP9/AV1/MKV/WebM: start on the best version that plays there.
      const def = e.options.find((o) => o.id === selected);
      const ok = e.options.find((o) => o.plays_everywhere);
      e._iosSwitched = false;
      if (isIOS && def && !def.plays_everywhere && ok) { selected = ok.id; e._iosSwitched = def.label; }
    }
    fillOptions($("quality-list"), e.options, e);
    $("more").hidden = !e.more_options.length;
    fillOptions($("more-list"), e.more_options, e);
    updateNotes();
  }

  function optionSub(o) {
    const parts = [];
    if (o.width && o.height) parts.push(`${o.width}×${o.height}`);
    const codecs = [codec(o.vcodec), o.has_audio ? codec(o.acodec) : null].filter(Boolean).join(" + ");
    if (codecs) parts.push(codecs);
    parts.push(o.container.toUpperCase());
    if (o.has_audio === false) parts.push(t("no_audio")); else if (o.has_audio == null) parts.push(t("audio_unknown"));
    parts.push(o.filesize ? `${o.filesize_is_estimate ? "~" : ""}${fmtBytes(o.filesize)}${o.filesize_is_estimate ? ` (${t("estimate")})` : ""}` : t("size_unknown"));
    return parts.join(" · ");
  }

  function fillOptions(container, options, entry) {
    container.replaceChildren();
    const tpl = $("option-tpl");
    for (const o of options) {
      const node = tpl.content.firstElementChild.cloneNode(true);
      const input = node.querySelector("input");
      input.value = o.id; input.checked = o.id === selected;
      input.onchange = () => { selected = o.id; syncChecks(); updateNotes(); };
      node.querySelector(".q").textContent = o.label;
      const badges = node.querySelector(".badges");
      const add = (txt, cls) => { const b = document.createElement("span"); b.className = `badge ${cls || ""}`; b.textContent = txt; badges.append(b); };
      if (o.id === entry.default_option_id) add(t("best"), "best");
      if (o.fps && o.fps > 31) add(`${Math.round(o.fps)}fps`);
      if (o.hdr) add(o.dynamic_range && o.dynamic_range !== "SDR" ? o.dynamic_range : "HDR", "hdr");
      const bestPlays = (entry.options[0] || {}).plays_everywhere;
      if (o.converted) add(t("iphone"), "compat");
      else if (o.compat || (o.plays_everywhere && !bestPlays)) add(t("compat"), "compat");
      node.querySelector(".option-sub").textContent = optionSub(o);
      container.append(node);
    }
  }

  function syncChecks() { document.querySelectorAll('input[name="quality"]').forEach((i) => { i.checked = i.value === selected; }); }

  function selectedOption() {
    const e = currentEntry(); if (!e) return null;
    return [...e.options, ...e.more_options].find((o) => o.id === selected) || null;
  }

  function updateNotes() {
    const e = currentEntry(); const o = selectedOption();
    const cn = $("compat-note"), an = $("audio-note");
    cn.hidden = true; an.hidden = true;
    if (!o) return;
    if (o.watermarked) { cn.hidden = false; cn.textContent = t("note_wm"); }
    else if (o.container === "webm") { cn.hidden = false; cn.textContent = t("note_webm"); }
    else if (o.container === "mkv") { cn.hidden = false; cn.textContent = t("note_mkv"); }
    else if (o.vcodec && !o.plays_everywhere) { cn.hidden = false; cn.textContent = t("note_codec"); }
    if (o.converted) {
      cn.hidden = false;
      const serverNote = () => t("note_convert");
      cn.textContent = o._device === true ? t("note_convert_device") : serverNote();
      if (o._device === undefined) canDevice(o).then((ok) => { if (selectedOption() === o) cn.textContent = ok ? t("note_convert_device") : serverNote(); });
    }
    else if (e._iosSwitched && o.plays_everywhere) { cn.hidden = false; cn.textContent = t("note_ios", { q: e._iosSwitched }); }
    if (e.silent) { an.hidden = false; an.textContent = t("silent_badge"); }
    else if (o.has_audio == null) { an.hidden = false; an.textContent = t("audio_unknown_note"); }
  }

  // ------------------------------------------------------------------ jobs
  async function startDownload(forceServer) {
    const e = currentEntry(); if (!e || !selected) return;
    $("download").disabled = true; lastError = null; setNotice(null);
    try {
      const o = selectedOption();
      const device = forceServer !== true && o && o.converted && await canDevice(o);
      const r = await api("/api/jobs", { method: "POST", body: { analysis_id: analysis.analysis_id, entry: e.index, option_id: device ? baseId(selected) : selected } });
      job = { id: r.job_id, token: r.token, device: device ? { label: o.label } : null };
      if (device) window.VKConvert.warm();  // fetch the converter while the server downloads
      store.sset("vk_job", JSON.stringify(job));
      $("result").hidden = true; $("done").hidden = true; $("job").hidden = false;
      renderJob(r.job);
      poll();
    } catch (err) {
      if (err.code === "auth_required") return showAccess();
      if (err.code === "quality_unavailable" && err.alternatives) { e.options = err.alternatives; selected = e.options[0] && e.options[0].id; renderAnalysis(); }
      showError(err.code, { retry: err.temporary ? () => startDownload() : (err.code === "analysis_expired" ? analyze : null) });
    } finally { $("download").disabled = false; }
  }

  function stopPolling() { if (pollTimer) clearTimeout(pollTimer); pollTimer = null; }

  async function poll(delay = 0) {
    stopPolling();
    pollTimer = setTimeout(async () => {
      if (!job) return;
      try {
        const v = await api(`/api/jobs/${job.id}?token=${encodeURIComponent(job.token)}`);
        renderJob(v);
        if (["queued", "preparing", "downloading", "retrying", "merging", "converting", "verifying"].includes(v.state)) poll(document.hidden ? 3000 : 800);
        else if (v.state === "ready" && job && job.device) return;
        else store.sset("vk_job", null);
      } catch (e) {
        if (e.code === "not_found") { store.sset("vk_job", null); $("job").hidden = true; showError("expired"); return; }
        poll(2500);
      }
    }, delay);
  }

  function renderJob(v) {
    lastJobView = v;
    $("job-title").textContent = `${v.title} — ${job && job.device ? job.device.label : v.option.label}`;
    const pct = Math.round((v.progress || 0) * 100);
    $("bar-fill").style.width = `${pct}%`;
    $("bar-fill").parentElement.setAttribute("aria-valuenow", String(pct));
    const stage = $("job-stage"); stage.replaceChildren();
    const active = !["ready", "error", "cancelled", "expired"].includes(v.state);
    if (active) { const sp = document.createElement("span"); sp.className = "spinner"; stage.append(sp); }
    const text = v.state === "queued" && v.queue_position > 1 ? t("st_queued_pos", { n: v.queue_position }) : t(`st_${v.state}`);
    stage.append(` ${text}`);
    const stats = [];
    if (v.state === "converting") { stats.push(`${pct}%`); if (v.eta != null) stats.push(`~${fmtDur(v.eta)}`); }
    if (v.state === "downloading") {
      stats.push(`${pct}%`);
      if (v.downloaded) stats.push(v.total ? `${fmtBytes(v.downloaded)} / ${fmtBytes(v.total)}` : fmtBytes(v.downloaded));
      if (v.speed) stats.push(`${fmtBytes(v.speed)}/s`);
      if (v.eta != null) stats.push(`${fmtDur(v.eta)}`);
    }
    $("job-stats").textContent = stats.join(" · ");
    $("cancel").hidden = !active;
    if (v.state === "ready") return job && job.device ? deviceConvert(v) : iphoneGuard(v);
    if (v.state === "error" || v.state === "cancelled" || v.state === "expired") {
      $("job").hidden = true;
      const code = v.state === "error" ? v.error.code : v.state;
      if (v.state === "error" && v.error.alternatives && v.error.alternatives.length && analysis) {
        const e = currentEntry(); if (e) { e.options = v.error.alternatives; e.more_options = []; e.default_option_id = e.options[0].id; selected = e.default_option_id; renderAnalysis(); $("result").hidden = false; }
      } else if (analysis) { $("result").hidden = false; }
      showError(code, { retry: v.state === "error" && v.error.temporary ? () => startDownload() : null });
    }
  }

  function renderDone(v, localUrl) {
    const origVid = !localUrl && unplayableCodec(v);
    const cname = (c) => ({ vp9: "VP9", av1: "AV1", vp8: "VP8" })[c] || String(c).toUpperCase();
    $("ios-warn").hidden = !origVid;
    if (origVid) $("ios-warn").textContent = t("ios_unplayable", { c: cname(origVid.codec) });
    const srcVid = localUrl && v.original && v.original.report.output.video;
    $("orig-wrap").hidden = !srcVid;
    if (srcVid) {
      const ol = $("orig-link");
      ol.href = `/api/jobs/${job.id}/file?token=${encodeURIComponent(job.token)}`;
      ol.textContent = t("orig_link", { c: cname(srcVid.codec) });
    }
    $("job").hidden = true; $("done").hidden = false;
    const f = v.file, r = v.report, out = r.output, vid = out.video || {};
    $("done-file").textContent = f.filename;
    const meta = [];
    if (vid.display_width) meta.push(`${vid.display_width}×${vid.display_height}`);
    if (vid.fps) meta.push(`${nf(vid.fps, { maximumFractionDigits: 3 })} fps`);
    meta.push(f.container.toUpperCase(), fmtBytes(f.size));
    $("done-meta").textContent = meta.join(" · ");
    const href = localUrl || `/api/jobs/${job.id}/file?token=${encodeURIComponent(job.token)}`;
    const save = $("save"); save.href = href; save.setAttribute("download", f.filename);
    $("ios-tip").hidden = !isIOS;
    $("silent-note").hidden = !r.silent;
    const canShare = !!(navigator.canShare && window.File) && f.size < 600 * 1024 * 1024;
    $("share").hidden = !canShare;
    $("share").onclick = async () => {
      $("share").disabled = true;
      try {
        const blob = await (await fetch(href, localUrl ? {} : { credentials: "same-origin" })).blob();
        const file = new File([blob], f.filename, { type: f.content_type });
        if (navigator.canShare({ files: [file] })) await navigator.share({ files: [file] });
        else window.location.href = href;
      } catch { /* user dismissed the share sheet */ } finally { $("share").disabled = false; }
    };
    // technical details
    const dl = $("tech-list"); dl.replaceChildren();
    const row = (k, val, ok) => { const dt = document.createElement("dt"); dt.textContent = t(k); const dd = document.createElement("dd"); dd.textContent = val; if (ok) dd.className = "ok"; dl.append(dt, dd); };
    if (vid.width) row("t_resolution", `${vid.width}×${vid.height}${vid.rotation ? ` (rotation ${vid.rotation}°)` : ""}`);
    if (vid.fps) row("t_fps", `${nf(vid.fps, { maximumFractionDigits: 3 })} fps (${vid.r_frame_rate})`);
    row("t_video", [codec(vid.codec === "h264" ? "h264" : vid.codec), vid.profile, vid.pix_fmt, vid.bit_rate ? `${nf(vid.bit_rate / 1e6, { maximumFractionDigits: 1 })} Mb/s` : ""].filter(Boolean).join(" · "));
    row("t_hdr", [vid.color_primaries, vid.color_transfer, vid.color_space, vid.hdr ? "HDR" : "SDR"].filter((x) => x && x !== "unknown").join(" · ") || "—");
    row("t_audio", out.audio && out.audio.length ? out.audio.map((a) => [codec(a.codec), a.channel_layout || `${a.channels}ch`, a.sample_rate ? `${a.sample_rate / 1000} kHz` : "", a.bit_rate ? `${Math.round(a.bit_rate / 1000)} kb/s` : "", a.language && a.language !== "und" ? a.language : ""].filter(Boolean).join(" · ")).join(" | ") : t("none"));
    row("t_container", f.container.toUpperCase());
    if (out.duration) row("t_duration", fmtDur(out.duration));
    row("t_size", fmtBytes(f.size));
    row("t_processing", localUrl ? r.processing : r.processing.startsWith("original") ? t("proc_orig") : r.processing.startsWith("converted") ? r.processing : t("proc_copy"));
    const ll = r.lossless || {};
    const lv = (x) => x === "identical" ? t("lossless_identical") : x === "original_file" ? t("lossless_original") : x === "framing_only" ? t("lossless_framing") : x === "identical_copy" ? t("lossless_identical") : x === "identical_prefix" ? t("lossless_prefix") : x === "converted" ? t("lossless_converted") : "—";
    row("t_lossless", `${t("lv_video")}: ${lv(ll.video)}${ll.audio ? ` · ${t("lv_audio")}: ${lv(ll.audio)}` : ""}`, ll.video === "identical" || ll.video === "original_file");
    const sf = r.source_format_ids || {};
    row("t_source", [sf.video, sf.audio].filter(Boolean).join(" + "));
    $("done").scrollIntoView({ behavior: "smooth", block: "start" });
  }


  // Last line of defence on iPhone/iPad: whatever was picked, a file whose video iPhone can't decode
  // (VP9, AV1, …) is converted on the device before it is offered, so Photos never gets a sound-only video.
  const APPLE_VIDEO = ["h264", "hevc"];
  const unplayableCodec = (v) => {
    const vid = v.report && v.report.output && v.report.output.video;
    return isIOS && vid && vid.codec && !APPLE_VIDEO.includes(vid.codec) ? vid : null;
  };
  async function iphoneGuard(v) {
    const vid = unplayableCodec(v);
    if (!vid || !window.VKConvert || job.guarded) return renderDone(v);
    job.guarded = true;
    const opt = { converted: true, source_vcodec: vid.codec, vcodec: vid.codec, width: vid.display_width || vid.width,
                  height: vid.display_height || vid.height, fps: vid.fps };
    if (await window.VKConvert.supported(opt)) {
      job.device = { label: v.option.label, auto: true };
      store.sset("vk_job", JSON.stringify(job));
      return deviceConvert(v);
    }
    renderDone(v);
  }

  // ------------------------------------------------------------------ on-device conversion
  function stageView(key, frac, stats) {
    const pct = Math.round(frac * 100);
    $("bar-fill").style.width = `${pct}%`;
    $("bar-fill").parentElement.setAttribute("aria-valuenow", String(pct));
    const stage = $("job-stage"); stage.replaceChildren();
    const sp = document.createElement("span"); sp.className = "spinner"; stage.append(sp, ` ${t(key)}`);
    $("job-stats").textContent = stats || `${pct}%`;
  }

  async function deviceConvert(v) {
    if (job.device.running) return;
    job.device.running = true;
    store.sset("vk_job", null);
    const ctl = new AbortController();
    job.device.abort = ctl;
    $("cancel").hidden = false;
    $("cancel").onclick = () => ctl.abort();
    const href = `/api/jobs/${job.id}/file?token=${encodeURIComponent(job.token)}`;
    try {
      stageView("st_fetching", 0.9);
      const res = await fetch(href, { credentials: "same-origin", signal: ctl.signal });
      if (!res.ok) throw new Error("fetch_failed");
      const original = await res.blob();
      const t0 = performance.now();
      const { blob, report } = await window.VKConvert.convert(original, (p) => {
        const el = (performance.now() - t0) / 1000;
        const eta = p > 0.02 ? el * (1 - p) / p : null;
        stageView("st_device", p, `${Math.round(p * 100)}%${eta != null ? ` · ~${fmtDur(eta)}` : ""}`);
      }, ctl.signal);
      stageView("st_device_check", 1, "");
      const name = v.file.filename.replace(/\)\.[A-Za-z0-9]+$/, " iPhone).mp4");
      renderDeviceDone(v, blob, report, name === v.file.filename ? v.file.filename.replace(/\.[A-Za-z0-9]+$/, "") + " (iPhone).mp4" : name);
    } catch (err) {
      $("cancel").onclick = cancelJob;
      if (ctl.signal.aborted) { $("job").hidden = true; if (analysis) $("result").hidden = false; showError("cancelled"); return; }
      console.warn("on-device conversion failed:", (err && err.message) || err);
      if (job.device.auto) {
        // Picked an original that iPhone can't play and the device can't convert it: if the server offers
        // a converted version of this quality, use it; otherwise show the file with a clear warning.
        const e = currentEntry(), conv = e && [...e.options, ...e.more_options].find((o) => o.id === selected + "~h264");
        if (!conv) { job.device = null; return renderDone(v); }
        selected = conv.id;
      }
      // The device couldn't do it: let the server convert instead, and say so.
      job = null;
      $("job").hidden = true; if (analysis) $("result").hidden = false;
      await startDownload(true);
      if (job) setNotice("warn", t("device_fallback"));
    }
  }

  function renderDeviceDone(v, blob, report, filename) {
    $("cancel").onclick = cancelJob;
    const url = URL.createObjectURL(blob);
    const ov = report.output.video, oa = report.output.audio;
    const vr = v.report, srcAudio = (vr.output.audio || [])[0], srcV = vr.output.video || {};
    // Packet timestamps are microsecond-rounded; when within 1 % of the source rate, it is the source rate.
    const sameFps = srcV.fps && Math.abs(ov.fps - srcV.fps) <= srcV.fps * 0.01;
    const fps = sameFps ? srcV.fps : ov.fps;
    const avcProfile = (cs) => ({ "42": "Constrained Baseline", "4d": "Main", "58": "Extended", "64": "High" })[(cs || "").slice(5, 7).toLowerCase()] || cs;
    const synthetic = {
      ...v, original: v,
      file: { ...v.file, filename, container: "mp4", size: blob.size, content_type: "video/mp4" },
      report: {
        ...vr, silent: vr.silent,
        processing: t("proc_device", { b: nf(report.bitrate / 1e6, { maximumFractionDigits: 1 }), s: nf(report.seconds, { maximumFractionDigits: 1 }) }),
        lossless: { video: "converted", audio: report.audioCopied ? "identical_copy" : (oa ? "converted" : undefined) },
        output: {
          duration: report.output.duration,
          video: { width: ov.width, height: ov.height, display_width: ov.width, display_height: ov.height, fps,
            r_frame_rate: sameFps ? srcV.r_frame_rate : `${nf(ov.fps, { maximumFractionDigits: 3 })}`, codec: "h264", profile: avcProfile(ov.codecString), pix_fmt: "", bit_rate: ov.bitrate,
            color_primaries: (vr.output.video || {}).color_primaries, color_transfer: (vr.output.video || {}).color_transfer,
            color_space: (vr.output.video || {}).color_space, hdr: false },
          audio: oa && srcAudio ? [srcAudio] : [],
        },
      },
    };
    renderDone(synthetic, url);
  }

  async function cancelJob() {
    if (!job) return;
    try { renderJob(await api(`/api/jobs/${job.id}/cancel?token=${encodeURIComponent(job.token)}`, { method: "POST" })); } catch { /* ignore */ }
  }

  function reset() {
    if (job && job.device && job.device.abort) job.device.abort.abort();
    const sv = $("save"); if (sv.href.startsWith("blob:")) URL.revokeObjectURL(sv.href);
    stopPolling(); job = null; lastJobView = null; analysis = null; lastError = null; store.sset("vk_job", null);
    $("done").hidden = true; $("job").hidden = true; $("result").hidden = true; setNotice(null);
    $("url").value = ""; detect(); $("url").focus();
  }

  // ------------------------------------------------------------------ platforms
  async function loadPlatforms() {
    try { platformsData = await api("/api/platforms"); renderPlatforms(); } catch { /* optional panel */ }
  }
  function renderPlatforms() {
    const ul = $("platform-list"); ul.replaceChildren();
    for (const p of platformsData.platforms) {
      const li = document.createElement("li");
      const n = document.createElement("span"); n.textContent = p.name;
      const s = document.createElement("span"); s.className = `st ${p.status}`;
      s.textContent = t(`s_${p.status}`) + (p.total ? ` (${p.passed}/${p.total})` : "");
      if (p.note) s.title = p.note;
      li.append(n, s); ul.append(li);
    }
    $("platforms-meta").textContent = platformsData.generated_at ? t("platforms_meta", { d: new Date(platformsData.generated_at).toLocaleString(lang === "ar" ? "ar-u-nu-latn" : "en") }) : t("platforms_never");
  }

  // ------------------------------------------------------------------ access
  function showAccess() { $("app").hidden = true; $("access").hidden = false; $("code").focus(); }
  async function submitAccess(ev) {
    ev.preventDefault();
    try { await api("/api/session", { method: "POST", body: { code: $("code").value } }); $("access").hidden = true; $("app").hidden = false; $("access-error").hidden = true; }
    catch { $("access-error").hidden = false; }
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    $("lang").onclick = () => { lang = lang === "ar" ? "en" : "ar"; store.set("vk_lang", lang); applyLang(); };
    $("link-form").addEventListener("submit", analyze);
    $("url").addEventListener("input", detect);
    $("url").addEventListener("paste", () => setTimeout(() => { detect(); if ($("url").value.trim().length > 10) analyze(); }, 0));
    $("clear").onclick = reset;
    if (navigator.clipboard && navigator.clipboard.readText) {
      $("paste").hidden = false;
      $("paste").onclick = async () => {
        try { const txt = (await navigator.clipboard.readText()).trim(); if (txt) { $("url").value = txt; detect(); analyze(); } }
        catch { $("url").focus(); }
      };
    }
    $("download").onclick = () => startDownload();
    $("cancel").onclick = cancelJob;
    $("again").onclick = reset;
    $("access-form").addEventListener("submit", submitAccess);
    document.addEventListener("visibilitychange", () => { if (!document.hidden && job && pollTimer) poll(0); });
    try { cfg = await api("/api/config"); } catch { /* defaults */ }
    $("demo-banner").hidden = !cfg.demo;
    applyLang();
    if (cfg.access_required && !cfg.authorized) showAccess(); else $("app").hidden = false;
    loadPlatforms();
    // Share-target style deep link: /?url=...
    const q = new URLSearchParams(location.search).get("url");
    const saved = store.sget("vk_job");
    if (saved) { try { job = JSON.parse(saved); $("job").hidden = false; poll(0); } catch { store.sset("vk_job", null); } }
    else if (q) { $("url").value = q; detect(); analyze(); }
  }
  boot();
})();
