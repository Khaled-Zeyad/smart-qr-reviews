"""Review generation: 30 varied reviews per shop, generated once and cached in SQLite.

- Instantly: local templates (free), so /demo updates in well under a second.
- In the background: if an AI key is configured (Gemini, then Groq, then OpenRouter) the templates are replaced.
- If every provider fails or returns weak output, the templates stay.
"""
import json
import random
import re
import time
import logging
import httpx
from . import config
from .db import db

log = logging.getLogger("reviews")

LANGS = ("masri", "english", "fusha", "franco")
DISTRIBUTION = {"masri": 12, "english": 6, "fusha": 6, "franco": 6}  # = 30
LANG_LABEL = {
    "masri": "اللهجة المصرية العامية",
    "english": "English",
    "fusha": "العربية الفصحى المبسطة",
    "franco": "Franco-Arabic (Arabizy بحروف لاتينية وأرقام: 3 7 2 5)",
}
CAT_LABEL = {"restaurant": "مطعم", "cafe": "كافيه", "barber": "صالون حلاقة", "shop": "محل تجاري"}
CAT_FOCUS = {
    "restaurant": "ركّز على الأكل وجودته وطزاجته والتتبيلة والكمية والتقديم وسرعة الخدمة والنضافة",
    "cafe": "ركّز على القهوة والمشروبات والقعدة والجو والهدوء وسرعة الخدمة",
    "barber": "ركّز على القصّة والحلاق وشغله والنضافة والتعقيم والمواعيد",
    "shop": "ركّز على التعامل والأسعار وجودة البضاعة وسهولة لقاء المطلوب والخدمة",
}

# ---- local templates
# Per language: open / body / close. A review = [open] + body + [close], randomly assembled.
BANK = {
    "restaurant": {
        "masri": dict(
            open=["أكل جامد جداً في {name}", "جربت {name} امبارح وطلعت مبسوط", "{name} من أحسن المطاعم اللي أكلت فيها", "الأكل في {name} يستاهل"],
            body=["الأكل طازة وطعمه تحفة والتتبيلة مظبوطة", "الوجبة جت سخنة والكمية كويسة على السعر", "المطعم نضيف والخدمة سريعة والعاملين محترمين", "التتبيلة مظبوطة ومفيش ملح زيادة", "الأكل اتقدم في وقته وشكل الطبق حلو"],
            close=["أكيد هرجع تاني", "أنصح بيه جداً", "يستاهل 5 نجوم", "هجيب صحابي المرة الجاية"]),
        "english": dict(
            open=["Really good food at {name}", "Tried {name} yesterday and loved it", "{name} is one of the best restaurants I've eaten at", "The food at {name} is worth it"],
            body=["The food was fresh and the seasoning was spot on", "Meal came out hot and the portion was good for the price", "Clean place and quick service with a polite team", "Perfectly seasoned and nothing too salty", "Food came on time and looked great on the plate"],
            close=["Will definitely be back", "Highly recommend it", "Easily 5 stars", "Bringing my friends next time"]),
        "fusha": dict(
            open=["طعام رائع في {name}", "جربت {name} أمس وسعدت بالتجربة", "{name} من أفضل المطاعم التي زرتها", "الأكل في {name} يستحق الزيارة"],
            body=["الطعام طازج ومتبّل بإتقان", "وصلت الوجبة ساخنة والكمية مناسبة للسعر", "المطعم نظيف والخدمة سريعة والعاملون لطفاء", "التتبيلة متوازنة دون إفراط في الملح", "قُدّم الطلب في وقته بتقديم أنيق"],
            close=["سأعود بالتأكيد", "أنصح به بشدة", "يستحق خمس نجوم", "سآتي بأصدقائي في المرة القادمة"]),
        "franco": dict(
            open=["Akl gamed gedan fe {name}", "Garabt {name} embare7 w kont mabsoot", "{name} men a7sn el mat3am ely akalt fehom", "El akl fe {name} yestahel"],
            body=["El akl taza w ta3mo ta7fa w el tatbeela mazbota", "El wagba gat so5na w el kemmeya kewayesa 3ala el se3r", "El mat3am nedeef w el khedma sari3a w el 3amelin mo7tarameen", "El tatbeela mazbota w mafesh melh zyada", "El akl etqaddem fe we2to w shakl el taba2 7elw"],
            close=["Aked harga3 tany", "Ansa7 beh gedan", "Yestahel 5 nogom", "Hegeeb sa7by el mara el gaya"]),
    },
    "barber": {
        "masri": dict(
            open=["تجربة جامدة جداً في {name}.", "من أحسن الصالونات اللي جربتها.", "روحت {name} أول مرة وطلعت مبسوط.", "بصراحة {name} فرق معايا."],
            body=["الحلاق شاطر وفاهم في شغله وطلعت القصّة زي ما كنت عايزها.", "المكان نضيف والتعامل محترم من أول ما دخلت.", "الشغل متقن والمواعيد ملتزمين بيها.", "الأدوات متعقمة والجو مريح وماستنيتش كتير.", "عملوا اللي طلبته بالظبط من غير ما أشرح كتير."],
            close=["أكيد راجع تاني.", "أنصح بيه جداً.", "يستاهل 5 نجوم.", "هرشحه لكل صحابي."]),
        "english": dict(
            open=["Great experience at {name}.", "One of the best barbershops I've tried.", "Visited {name} for the first time and left happy.", "Honestly, {name} made a difference."],
            body=["The barber knows his craft and the cut came out exactly how I wanted.", "Clean place and respectful service from the moment I walked in.", "Quality work and they respect appointment times.", "Tools are sanitized, the atmosphere is relaxed, and the wait was short.", "They did exactly what I asked without me having to explain much."],
            close=["Will definitely be back.", "Highly recommended.", "Well deserved 5 stars.", "I'll recommend it to all my friends."]),
        "fusha": dict(
            open=["تجربة رائعة في {name}.", "من أفضل الصالونات التي زرتها.", "زرت {name} للمرة الأولى وخرجت راضياً.", "{name} يستحق الزيارة."],
            body=["الحلاق ماهر ويتقن عمله، وجاءت القصّة كما أردتها تماماً.", "المكان نظيف والتعامل راقٍ منذ لحظة الدخول.", "العمل متقن والالتزام بالمواعيد واضح.", "الأدوات معقّمة والأجواء مريحة ولم يطل الانتظار.", "نفّذوا ما طلبته بدقة دون عناء في الشرح."],
            close=["سأكرر الزيارة بالتأكيد.", "أنصح به بشدة.", "يستحق خمس نجوم.", "سأرشحه لكل أصدقائي."]),
        "franco": dict(
            open=["Tagroba gamda gedan fe {name}.", "Men a7sn el salonat ely garabthom.", "Rohet {name} awel mara w kont mabsoot.", "Bsara7a {name} far2 ma3aya."],
            body=["El 7alla2 shater w fahem sho3lo, w el 2assa tel3et zay ma kont 3ayez.", "El makan nedeef w el ta3amol mo7tarem men awel ma dakhalt.", "El sho3l metqan w el mawa3eed melta2me beha.", "El adawat me3a2ama w el gaw mreeh w mastanetsh ketir.", "3amalo ely talabto bel zabt men ghir ma ashra7 ketir."],
            close=["Aked raye7 tany.", "Ansa7 beh gedan.", "Yestahel 5 nogom.", "Harashaho le kol sa7by."]),
    },
    "cafe": {
        "masri": dict(
            open=["كافيه جميل جداً، {name} من أحسن الأماكن.", "قعدة حلوة في {name}.", "{name} بقى مكاني المفضل.", "جربت {name} امبارح وعجبني."],
            body=["القهوة مظبوطة والجو هادي ومريح.", "الخدمة سريعة والعاملين محترمين.", "المكان نضيف والقعدة تنفع للشغل أو للقاء الأصحاب.", "الأوردر وصل سخن وفي ميعاده.", "المشروبات طعمها حلو والتقديم شيك."],
            close=["هرجع تاني أكيد.", "أنصح بيه.", "يستاهل 5 نجوم.", "عليه كل التقدير."]),
        "english": dict(
            open=["Lovely café, {name} is one of the best spots around.", "Great time at {name}.", "{name} has become my favourite place.", "Tried {name} yesterday and really liked it."],
            body=["The coffee is spot on and the vibe is calm and comfortable.", "Fast service and a polite team.", "Clean place, good for working or catching up with friends.", "My order came hot and on time.", "Drinks taste great and the presentation is classy."],
            close=["Will be back for sure.", "Highly recommend it.", "Easily deserves 5 stars.", "Well done to the whole team."]),
        "fusha": dict(
            open=["مقهى جميل، و{name} من أفضل الأماكن.", "جلسة ممتعة في {name}.", "أصبح {name} مكاني المفضل.", "جرّبت {name} بالأمس وأعجبني."],
            body=["القهوة متقنة والأجواء هادئة ومريحة.", "الخدمة سريعة والعاملون في غاية اللطف.", "المكان نظيف ويناسب العمل أو لقاء الأصدقاء.", "وصل الطلب ساخناً وفي موعده.", "المشروبات لذيذة والتقديم أنيق."],
            close=["سأعود قريباً بالتأكيد.", "أنصح بزيارته.", "يستحق خمس نجوم.", "كل التقدير للقائمين عليه."]),
        "franco": dict(
            open=["Cafe gamil gedan, {name} men a7sn el amaken.", "2o3da 7elwa fe {name}.", "{name} b2a makany el mofadal.", "Garabt {name} embare7 w agabny."],
            body=["El 2ahwa mazboota w el gaw hady w mereh.", "El khedma sari3a w el 3amelin mo7tarameen.", "El makan nedeef w el 2o3da tenfa3 lel sho3l aw lel2a el as7ab.", "El order wsel so5n w fe ma3adoh.", "El mashrobat ta3mha 7elw w el taqdeem shik."],
            close=["Harga3 tany aked.", "Ansa7 beh.", "Yestahel 5 nogom.", "3aleh kol el ta2deer."]),
    },
    "shop": {
        "masri": dict(
            open=["تعامل ممتاز من {name}.", "اشتريت من {name} وكنت مرتاح جداً.", "{name} محل محترم بجد.", "من أحسن المحلات في المنطقة."],
            body=["الأسعار مناسبة والبضاعة كويسة.", "البياع محترم وبيساعد من غير ما يزن عليك.", "لقيت اللي كنت بدور عليه بسهولة.", "المحل منظم والخدمة سريعة.", "التعامل صادق والأسعار واضحة."],
            close=["أكيد هتعامل معاهم تاني.", "أنصح بيهم.", "يستاهلوا 5 نجوم.", "تسلموا."]),
        "english": dict(
            open=["Excellent service from {name}.", "Bought from {name} and was very satisfied.", "{name} is a genuinely respectable shop.", "One of the best shops in the area."],
            body=["Fair prices and good quality.", "Friendly staff who help without pushing you.", "Found exactly what I was looking for with no hassle.", "Well organised store and quick service.", "Honest dealing and clear pricing."],
            close=["Will shop here again.", "Highly recommended.", "Well deserved 5 stars.", "Thank you."]),
        "fusha": dict(
            open=["تعامل ممتاز من {name}.", "اشتريت من {name} وكنت راضياً تماماً.", "{name} محل جدير بالثقة.", "من أفضل المحلات في المنطقة."],
            body=["الأسعار مناسبة والبضاعة ذات جودة جيدة.", "البائع مهذب ويساعد دون إلحاح.", "وجدت ما أبحث عنه بسهولة.", "المحل منظم والخدمة سريعة.", "تعامل صادق وأسعار واضحة."],
            close=["سأتعامل معهم مجدداً.", "أنصح بهم.", "يستحقون خمس نجوم.", "شكراً لكم."]),
        "franco": dict(
            open=["Ta3amol momtaz men {name}.", "Eshtareit men {name} w kont mortah gedan.", "{name} ma7al mo7taram bgad.", "Men a7sn el ma7alat fel mante2a."],
            body=["El as3ar monasba w el bedaa3a kwayesa.", "El bayaa mo7tarem w byesa3ed men ghir ma yezen 3aleik.", "La2eit ely kont badawar 3aleh bsohoola.", "El ma7al monazam w el khedma sari3a.", "El ta3amol sade2 w el as3ar wad7a."],
            close=["Aked ha-ta3amel ma3ahom tany.", "Ansa7 beehom.", "Yestahello 5 nogom.", "Tislamo."]),
    },
}


_DIAC = re.compile(r"[\u064B-\u0652\u0670\u0640]")  # # diacritics and tatweel
_PUNCT = re.compile(r"[.,،!?؟;؛:…\"“”«»()\[\]]+")
_DASH = re.compile(r"\s[-–—]\s")


def humanize(text):
    """Make text read like a quickly typed phone message: no diacritics, periods, commas, ! or ?."""
    t = _DIAC.sub("", text)
    t = _PUNCT.sub(" ", t)
    t = _DASH.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def _lower_first(p):
    return p if p[:2] in ("I ", "I'") or not p[:1].isalpha() else p[0].lower() + p[1:]


def _join(lang, pieces, rng):
    out = pieces[0]
    for p in pieces[1:]:
        conj = rng.random() < 0.6
        if lang in ("masri", "fusha"):
            out += " و" + p if conj else " " + p
        elif lang == "franco":
            out += " w " + _lower_first(p) if conj else " " + p
        else:
            out += " and " + _lower_first(p) if conj else " " + p
    return out


def _compose(cat, lang, k, name, rng):
    b = BANK.get(cat) or BANK["shop"]
    parts = dict(b[lang])
    # an Arabic name inside English/Franco text looks wrong: drop openers that contain it
    if lang in ("english", "franco") and re.search(r"[\u0600-\u06FF]", name or ""):
        parts["open"] = [o for o in parts["open"] if "{name}" not in o]
    bodies = parts["body"][:]
    rng.shuffle(bodies)
    out, seen = [], set()
    tries = 0
    while len(out) < k and tries < 200:
        tries += 1
        body = bodies[len(out) % len(bodies)] if tries <= len(bodies) * 2 else rng.choice(bodies)
        pieces = []
        if parts["open"] and rng.random() < 0.8:
            pieces.append(rng.choice(parts["open"]))
        pieces.append(body)
        if rng.random() < 0.7:
            pieces.append(rng.choice(parts["close"]))
        text = humanize(_join(lang, pieces, rng).replace("{name}", name or "المكان"))
        if text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out


def template_reviews(name, category, rng=None):
    rng = rng or random.Random()
    res = []
    for lang, k in DISTRIBUTION.items():
        for t in _compose(category, lang, k, name.strip(), rng):
            res.append({"lang": lang, "text": t, "source": "template"})
    return res


# ---- AI providers (optional)
def _prompt(name, category):
    d = ", ".join(f"{k}: {v}" for k, v in DISTRIBUTION.items())
    return f"""اكتب 30 تقييماً مختلفاً لـ "{name}" وهو {CAT_LABEL.get(category, 'محل')} في مصر، بتقييم 5 نجوم على خرائط جوجل.
التخصص: {CAT_FOCUS.get(category, CAT_FOCUS['shop'])}.
التوزيع المطلوب بالظبط: {d}.
معنى اللغات: masri = {LANG_LABEL['masri']}، english = {LANG_LABEL['english']}، fusha = {LANG_LABEL['fusha']}، franco = {LANG_LABEL['franco']}.
القواعد:
- كل تقييم من جملة لـ 3 جمل (من 60 لـ 220 حرف)، بصوت زبون حقيقي عادي، مش إعلان.
- ممنوع تخترع حقائق محددة (أسعار، أسماء أشخاص، عروض، أصناف بعينها). اتكلم عن الانطباع العام: النضافة، التعامل، السرعة، الجودة، الجو.
- ممنوع الإيموجي والهاشتاجات والروابط.
- اكتب زي واحد مصري عادي بيكتب بسرعة من الموبايل: ممنوع تماماً أي نقطة أو فاصلة أو علامة تعجب أو علامة استفهام أو نقطتين أو شولة أو تشكيل، ومتنهيش التقييم بأي علامة ترقيم. اربط الجمل بمسافة أو بحرف الواو بس. كلام بسيط وطبيعي ومباشر.
- ممنوع التكرار: كل تقييم يبدأ بشكل مختلف ويستخدم كلمات مختلفة. ممنوع الصيغ الركيكة أو المترجمة حرفياً.
- اللهجة المصرية لازم تبان مصرية فعلاً (مش خليجية ولا شامية). التقييمات كلها إيجابية ومناسبة لـ 5 نجوم.\n- franco: حروف لاتينية وأرقام بس (مثل: el makan nedeef w el khedma sara3a) من غير أي حرف عربي ومش فرنسي. english: إنجليزي سليم.
- اسم المحل ممكن يظهر في بعض التقييمات فقط.
رجّع JSON فقط بالشكل: {{"reviews":[{{"lang":"masri","text":"..."}}, ...]}}"""


def _extract_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        return json.loads(m.group(0)) if m else None


def _chat(cli, url, key, model, prompt, json_mode):
    body = {"model": model, "temperature": 1.0, "messages": [{"role": "user", "content": prompt}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = cli.post(url, headers={"Authorization": f"Bearer {key}"}, json=body)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_llm(provider, prompt):
    with httpx.Client(timeout=60) as cli:
        if provider == "gemini":
            r = cli.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent",
                headers={"x-goog-api-key": config.GEMINI_API_KEY},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0}})
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        if provider == "groq":
            return _chat(cli, "https://api.groq.com/openai/v1/chat/completions",
                         config.GROQ_API_KEY, config.GROQ_MODEL, prompt, True)
        if provider == "openrouter":
            # not every OpenRouter model supports json_object, so rely on the prompt and extraction
            return _chat(cli, "https://openrouter.ai/api/v1/chat/completions",
                         config.OPENROUTER_API_KEY, config.OPENROUTER_MODEL, prompt, False)
    return None


def _norm(t):
    return re.sub(r"[^\w]+", " ", t.lower()).strip()


def _too_similar(a, b):
    wa, wb = set(_norm(a).split()), set(_norm(b).split())
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) > 0.6


_BAD = re.compile(r"(https?://|www\.|#\w|[\U0001F300-\U0001FAFF\u2600-\u27BF])")


_AR = re.compile(r"[\u0600-\u06FF]")
_LAT = re.compile(r"[A-Za-z]")
_FRANCO_MARK = re.compile(r"\b(el|w|fe|fi|ya|ma|mesh|msh|3ala|ely|elly|di|da|dah|gedan|gamed|kol|tany|bgad|bsara7a)\b|[2357]", re.I)
_NEGATIVE = re.compile(r"(مش (كويس|مهذب|نضيف|حلو|لطيف)|وحش|سيئ|مقرف|زفت|bad|poor|rude|terrible|worst|dirty|7aga weshha|wesh)", re.I)


def _script_ok(lang, text):
    """Quality filter: each language must use its own script without mixing, and the review must be positive."""
    ar, lat = len(_AR.findall(text)), len(_LAT.findall(text))
    if _NEGATIVE.search(text):
        return False
    if lang in ("masri", "fusha"):
        return ar > 10 and lat <= ar * 0.15
    if lang == "english":
        return ar == 0 and lat > 20
    if lang == "franco":
        return ar == 0 and lat > 20 and bool(_FRANCO_MARK.search(text))
    return False


def _clean(items):
    good = []
    for it in items:
        if not isinstance(it, dict):
            continue
        lang, text = it.get("lang"), humanize(str(it.get("text", "")))
        if lang not in LANGS or not (25 <= len(text) <= 320) or _BAD.search(text) or not _script_ok(lang, text):
            continue
        if any(_too_similar(text, g["text"]) for g in good):
            continue
        good.append({"lang": lang, "text": text, "source": "ai"})
    return good


def _try_provider(provider, prompt):
    """Two attempts for transient failures (broken JSON, timeout, too few results). HTTP errors (credit/key/model) fail fast."""
    for attempt in (1, 2):
        try:
            raw = _call_llm(provider, prompt)
            data = _extract_json(raw) if raw else None
            items = data.get("reviews") if isinstance(data, dict) else data
            good = _clean(items) if isinstance(items, list) else []
            if len(good) >= 24 or attempt == 2:
                return good
            log.warning("AI provider %s gave only %d usable reviews; retrying", provider, len(good))
        except httpx.HTTPStatusError as e:  # # never log the key or payload
            if e.response.status_code == 429 and attempt == 1:  # # rate limit: wait for the provider's retry-after, then retry once
                try:
                    wait = float(e.response.headers.get("retry-after", "6"))
                except ValueError:
                    wait = 6
                if wait <= 15:
                    log.warning("AI provider %s rate-limited; waiting %.0fs", provider, wait)
                    time.sleep(wait + 0.5)
                    continue
            log.warning("AI provider %s failed (HTTP %s); trying next", provider, e.response.status_code)
            return None
        except Exception as e:
            log.warning("AI provider %s attempt %d failed (%s)", provider, attempt, type(e).__name__)
    return None


def ai_reviews(name, category):
    """Try providers in order (gemini, groq, openrouter). Any failure, exhausted credit or weak output moves to the next.
    Returns 30 reviews split 12/6/6/6 or None."""
    prompt = _prompt(name, category)
    for provider in config.AI_CHAIN:
        good = _try_provider(provider, prompt)
        if good is None:
            continue
        if len(good) < 24:
            log.warning("AI provider %s returned only %d usable reviews; trying next", provider, len(good))
            continue
        final, tpl = [], template_reviews(name, category)
        for lang, k in DISTRIBUTION.items():
            mine = [g for g in good if g["lang"] == lang][:k]
            if len(mine) < k:  # # top up from templates
                mine += [t for t in tpl if t["lang"] == lang][: k - len(mine)]
            final += mine
        log.info("AI reviews generated via %s", provider)
        return final
    return None


# ---- storage
def replace_reviews(conn, shop_id, reviews):
    conn.execute("DELETE FROM reviews WHERE shop_id=?", (shop_id,))
    conn.executemany("INSERT INTO reviews(shop_id, lang, text, source) VALUES(?,?,?,?)",
                     [(shop_id, r["lang"], r["text"], r["source"]) for r in reviews])


def set_template_reviews(conn, shop_id, name, category):
    replace_reviews(conn, shop_id, template_reviews(name, category))


def upgrade_with_ai(shop_id, name, category):
    """Background task: replace templates with AI reviews if the shop name and category are unchanged."""
    if not config.AI_CHAIN:
        return
    revs = ai_reviews(name, category)
    if not revs:
        return
    with db() as c:
        row = c.execute("SELECT name, category FROM shops WHERE id=?", (shop_id,)).fetchone()
        if row and row["name"] == name and row["category"] == category:
            replace_reviews(c, shop_id, revs)
