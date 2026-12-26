"""All HTML pages (Tailwind CDN, RTL). No template engine: user-supplied values go through html.escape."""
import json
from html import escape as e

HEAD = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex,nofollow">
<meta name="theme-color" content="#0F172A">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap" rel="stylesheet">
<script src="https://cdn.tailwindcss.com"></script>
<script>
tailwind.config = {{ theme: {{ extend: {{
  colors: {{ navy: '#0F172A', ink: '#1E293B', gold: '#B45309', goldl: '#D9A441', paper: '#F8F9FA' }},
  fontFamily: {{ sans: ['Cairo', 'Tahoma', 'Arial', 'sans-serif'] }} }} }} }}
</script>
<style>
  body {{ font-family: Cairo, Tahoma, Arial, sans-serif; }}
  textarea {{ font-family: inherit; }}
  .tap {{ -webkit-tap-highlight-color: transparent; }}
</style>
</head>
"""


def head(title):
    return HEAD.format(title=e(title))


# ---- customer page
def customer_page(shop, reviews_by_lang, logo_url=None):
    name = shop["name"]
    data = json.dumps({"reviews": reviews_by_lang, "maps": shop["maps_url"], "slug": shop["slug"],
                       "track": shop["status"] != "demo"}, ensure_ascii=False).replace("<", "\\u003c")
    logo = (f'<img src="{e(logo_url)}" alt="" class="w-24 h-24 rounded-full object-cover bg-white shadow-md ring-4 ring-white">'
            if logo_url else
            '<div class="w-24 h-24 rounded-full bg-navy text-goldl flex items-center justify-center text-4xl font-extrabold shadow-md ring-4 ring-white">'
            f'{e(name[:1])}</div>')
    return head(name) + f"""
<body class="bg-paper text-ink min-h-screen tap">
<main class="max-w-md mx-auto px-5 pt-10 pb-28 flex flex-col items-center text-center">
  {logo}
  <h1 class="mt-4 text-2xl font-extrabold text-navy leading-snug">{e(name)}</h1>
  <div class="mt-2 text-3xl tracking-widest text-goldl" aria-label="5 نجوم">★★★★★</div>
  <p class="mt-1 text-sm text-slate-500">رأيك يفرق معانا. التقييم جاهز، راجعه وعدّل عليه لو حبيت.</p>

  <div class="w-full mt-6 bg-white rounded-2xl shadow-sm border border-slate-200 p-4 text-right">
    <div id="tabs" class="flex flex-wrap gap-2 mb-3" role="tablist"></div>
    <textarea id="txt" rows="5" dir="auto"
      class="w-full rounded-xl border border-slate-200 bg-paper p-3 text-base leading-relaxed text-ink focus:outline-none focus:ring-2 focus:ring-gold"></textarea>
    <button id="next" type="button"
      class="mt-3 text-sm font-semibold text-gold underline underline-offset-4">غيّر الصياغة</button>
  </div>
</main>

<div class="fixed bottom-0 inset-x-0 bg-paper/95 backdrop-blur border-t border-slate-200 px-5 pt-3"
     style="padding-bottom: calc(env(safe-area-inset-bottom) + 14px)">
  <button id="go" type="button"
    class="max-w-md mx-auto block w-full rounded-2xl bg-gold hover:bg-amber-800 active:scale-[0.99] transition text-white text-lg font-extrabold py-4 shadow-lg">
    اعتمد التقييم وافتح جوجل ماب ★★★★★
  </button>
</div>

<div id="toast" class="fixed inset-x-0 top-6 flex justify-center pointer-events-none opacity-0 transition-opacity duration-200 z-50">
  <div class="bg-navy text-white rounded-full px-5 py-3 text-sm font-semibold shadow-xl">
    اتنسخ التقييم ✓ الصقه في جوجل ماب (اضغط مطوّلاً ثم لصق)
  </div>
</div>

<script id="boot" type="application/json">{data}</script>
<script>
(function () {{
  var D = JSON.parse(document.getElementById('boot').textContent);
  var LABEL = {{masri: 'مصري', english: 'English', fusha: 'فصحى', franco: 'Franco'}};
  var langs = Object.keys(LABEL).filter(function (l) {{ return (D.reviews[l] || []).length; }});
  var lang = langs[0], idx = {{}}, ta = document.getElementById('txt');
  langs.forEach(function (l) {{ idx[l] = Math.floor(Math.random() * D.reviews[l].length); }});

  function show() {{ var a = D.reviews[lang]; ta.value = a[idx[lang] % a.length]; }}
  function tabs() {{
    var box = document.getElementById('tabs'); box.innerHTML = '';
    langs.forEach(function (l) {{
      var b = document.createElement('button'); b.type = 'button'; b.textContent = LABEL[l];
      b.className = 'px-3 py-1 rounded-full text-sm font-semibold border ' +
        (l === lang ? 'bg-navy text-white border-navy' : 'bg-white text-slate-600 border-slate-300');
      b.onclick = function () {{ lang = l; tabs(); show(); }};
      box.appendChild(b);
    }});
  }}
  document.getElementById('next').onclick = function () {{ idx[lang]++; show(); }};

  function beacon(t) {{
    if (!D.track) return;
    var u = '/api/event/' + encodeURIComponent(D.slug) + '?t=' + t;
    try {{ if (navigator.sendBeacon && navigator.sendBeacon(u)) return; }} catch (_) {{}}
    try {{ fetch(u, {{method: 'POST', keepalive: true}}); }} catch (_) {{}}
  }}

  // iOS/Android compatible copy: Clipboard API first, then select + execCommand
  function legacyCopy() {{
    var ro = ta.readOnly; ta.readOnly = true;   // avoids the keyboard popping up on iOS
    ta.focus(); ta.select(); ta.setSelectionRange(0, 999999);
    var ok = false; try {{ ok = document.execCommand('copy'); }} catch (_) {{}}
    ta.readOnly = ro; ta.blur(); window.getSelection().removeAllRanges();
    return ok;
  }}
  function copyText(t) {{
    if (navigator.clipboard && window.isSecureContext) {{
      return navigator.clipboard.writeText(t).catch(function () {{
        if (!legacyCopy()) throw new Error('copy failed');
      }});
    }}
    return legacyCopy() ? Promise.resolve() : Promise.reject(new Error('copy failed'));
  }}
  function toast() {{
    var t = document.getElementById('toast'); t.style.opacity = 1;
    setTimeout(function () {{ t.style.opacity = 0; }}, 1800);
  }}

  var busy = false;
  document.getElementById('go').onclick = function () {{
    if (busy) return; busy = true;
    var text = ta.value.trim();
    copyText(text).then(function () {{ beacon('copy'); }}, function () {{}}).then(function () {{
      toast();
      setTimeout(function () {{ beacon('click'); window.location.href = D.maps; busy = false; }}, 1300);
    }});
  }};

  beacon('scan'); tabs(); show();
}})();
</script>
</body></html>"""


def message_page(title, body, code_hint=""):
    return head(title) + f"""
<body class="bg-paper text-ink min-h-screen flex items-center justify-center px-6">
  <div class="max-w-sm text-center">
    <div class="text-5xl text-goldl mb-4">★</div>
    <h1 class="text-xl font-extrabold text-navy">{e(title)}</h1>
    <p class="mt-2 text-slate-600">{e(body)}</p>
  </div>
</body></html>"""


# ---- admin
def login_page(error=""):
    err = f'<p class="mb-3 text-sm text-red-700 font-semibold">{e(error)}</p>' if error else ""
    return head("دخول الأدمن") + f"""
<body class="bg-paper min-h-screen flex items-center justify-center px-6">
  <form method="post" action="/admin/login" class="w-full max-w-sm bg-white border border-slate-200 rounded-2xl p-6 shadow-sm">
    <h1 class="text-xl font-extrabold text-navy mb-4">لوحة التحكم</h1>
    {err}
    <label class="block text-sm font-semibold mb-1" for="pw">كلمة المرور</label>
    <input id="pw" name="password" type="password" autocomplete="current-password" required autofocus
      class="w-full rounded-xl border border-slate-300 p-3 mb-4 focus:outline-none focus:ring-2 focus:ring-gold">
    <button class="w-full rounded-xl bg-navy text-white font-bold py-3">دخول</button>
  </form>
</body></html>"""


CATS = {"restaurant": "مطعم", "cafe": "كافيه", "barber": "صالون حلاقة", "shop": "محل تجاري"}
INPUT = "w-full rounded-xl border border-slate-300 bg-white p-3 text-base focus:outline-none focus:ring-2 focus:ring-gold"
BTN = "rounded-xl px-4 py-2.5 font-bold text-sm"


def _cat_select(sel="shop"):
    return "".join(f'<option value="{k}"{" selected" if k == sel else ""}>{v}</option>' for k, v in CATS.items())


def admin_page(shops, demo, base_url, msg="", demo_reviews=0):
    flash = (f'<div class="mb-4 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 px-4 py-3 text-sm font-semibold">{e(msg)}</div>'
             if msg else "")
    demo_ready = bool(demo["name"])
    demo_state = (f'<p class="text-sm text-slate-600 mb-3">الاستاند دلوقتي على: <b class="text-navy">{e(demo["name"])}</b> '
                  f'({demo_reviews} تقييم) - <a class="text-gold underline" href="/demo" target="_blank">افتح /demo</a></p>'
                  if demo_ready else '<p class="text-sm text-slate-600 mb-3">لسه ما حطّيتش محل على /demo.</p>')
    promote = (f"""<form method="post" action="/admin/demo/promote" class="mt-3">
      <button class="{BTN} bg-gold text-white w-full">اعتماد كعميل دائم ({e(demo['name'])})</button></form>"""
               if demo_ready else "")

    cards = []
    for s in shops:
        paused = s["status"] == "paused"
        badge = ('<span class="text-xs font-bold rounded-full px-2 py-0.5 bg-red-100 text-red-800">موقوف</span>' if paused else
                 '<span class="text-xs font-bold rounded-full px-2 py-0.5 bg-emerald-100 text-emerald-800">شغّال</span>')
        link = f"{base_url}/v/{s['slug']}"
        cards.append(f"""
<article class="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
  <div class="flex items-start justify-between gap-3">
    <div class="min-w-0">
      <h3 class="font-extrabold text-navy text-lg truncate">{e(s['name'])}</h3>
      <p class="text-xs text-slate-500">{e(CATS.get(s['category'], ''))} · <a class="text-gold underline" target="_blank" href="/v/{e(s['slug'])}" dir="ltr">/v/{e(s['slug'])}</a></p>
    </div>{badge}
  </div>
  <dl class="grid grid-cols-3 gap-2 mt-3 text-center">
    <div class="rounded-xl bg-paper p-2"><dt class="text-xs text-slate-500">مسح</dt><dd class="text-xl font-extrabold text-navy">{s['scans']}</dd><dd class="text-[11px] text-slate-400">آخر 7 أيام: {s['scans7']}</dd></div>
    <div class="rounded-xl bg-paper p-2"><dt class="text-xs text-slate-500">نسخ</dt><dd class="text-xl font-extrabold text-navy">{s['copies']}</dd><dd class="text-[11px] text-slate-400">آخر 7 أيام: {s['copies7']}</dd></div>
    <div class="rounded-xl bg-paper p-2"><dt class="text-xs text-slate-500">نقر على الخريطة</dt><dd class="text-xl font-extrabold text-navy">{s['clicks']}</dd><dd class="text-[11px] text-slate-400">آخر 7 أيام: {s['clicks7']}</dd></div>
  </dl>
  <div class="flex flex-wrap gap-2 mt-3">
    <a href="/admin/shops/{s['id']}/print.pdf" target="_blank" class="{BTN} bg-navy text-white">ملف الطباعة A6</a>
    <button type="button" onclick="navigator.clipboard.writeText('{e(link)}').then(()=>this.textContent='اتنسخ ✓')" class="{BTN} bg-slate-100 text-navy">نسخ الرابط</button>
    <form method="post" action="/admin/shops/{s['id']}/toggle"><button class="{BTN} {'bg-emerald-600 text-white' if paused else 'bg-amber-100 text-amber-900'}">{'تفعيل الاشتراك' if paused else 'إيقاف الاشتراك'}</button></form>
    <form method="post" action="/admin/shops/{s['id']}/regen"><button class="{BTN} bg-slate-100 text-navy">تقييمات جديدة</button></form>
    <form method="post" action="/admin/shops/{s['id']}/delete" onsubmit="return confirm('حذف العميل نهائياً مع كل إحصائياته؟')"><button class="{BTN} bg-red-50 text-red-700">حذف</button></form>
  </div>
  <details class="mt-3">
    <summary class="cursor-pointer text-sm font-semibold text-gold">تعديل البيانات</summary>
    <form method="post" action="/admin/shops/{s['id']}/edit" enctype="multipart/form-data" class="mt-3 grid gap-2">
      <input name="name" value="{e(s['name'])}" required maxlength="80" class="{INPUT}" placeholder="اسم المحل">
      <input name="maps_url" value="{e(s['maps_url'])}" required dir="ltr" class="{INPUT}" placeholder="رابط التقييم على جوجل ماب">
      <select name="category" class="{INPUT}">{_cat_select(s['category'])}</select>
      <input type="file" name="logo" accept="image/*" class="text-sm">
      <button class="{BTN} bg-navy text-white">حفظ</button>
    </form>
  </details>
</article>""")
    shops_html = "\n".join(cards) or '<p class="text-slate-500 text-center py-8">لسه مفيش محلات. ضيف أول عميل من الفورم اللي فوق.</p>'

    return head("لوحة التحكم") + f"""
<body class="bg-paper text-ink min-h-screen">
<header class="bg-navy text-white">
  <div class="max-w-3xl mx-auto px-4 py-4 flex items-center justify-between">
    <h1 class="text-lg font-extrabold">لوحة التحكم <span class="text-goldl">★</span></h1>
    <form method="post" action="/admin/logout"><button class="text-sm underline">خروج</button></form>
  </div>
</header>
<main class="max-w-3xl mx-auto px-4 py-6 grid gap-6">
  {flash}
  <section class="bg-white border-2 border-gold rounded-2xl p-4 shadow-sm">
    <h2 class="font-extrabold text-navy text-lg mb-1">استاند العينة (الحركة السحرية)</h2>
    <p class="text-xs text-slate-500 mb-3">الرابط الثابت: <span dir="ltr" class="font-mono">{e(base_url)}/demo</span></p>
    {demo_state}
    <form method="post" action="/admin/demo" enctype="multipart/form-data" class="grid gap-2">
      <input name="name" required maxlength="80" class="{INPUT}" placeholder="اسم المحل" value="{e(demo['name'])}">
      <input name="maps_url" required dir="ltr" class="{INPUT}" placeholder="رابط المحل على جوجل ماب أو Place ID" value="{e(demo['maps_url'])}">
      <select name="category" class="{INPUT}">{_cat_select(demo['category'])}</select>
      <input type="file" name="logo" accept="image/*" class="text-sm">
      <button class="{BTN} bg-gold text-white text-base py-3">حدّث العرض</button>
    </form>
    {promote}
  </section>

  <section class="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
    <h2 class="font-extrabold text-navy text-lg mb-3">إضافة عميل جديد</h2>
    <form method="post" action="/admin/shops" enctype="multipart/form-data" class="grid gap-2">
      <input name="name" required maxlength="80" class="{INPUT}" placeholder="اسم المحل">
      <input name="maps_url" required dir="ltr" class="{INPUT}" placeholder="رابط التقييم على جوجل ماب أو Place ID">
      <select name="category" class="{INPUT}">{_cat_select()}</select>
      <label class="text-sm text-slate-600">اللوجو (اختياري)<input type="file" name="logo" accept="image/*" class="block mt-1 text-sm"></label>
      <button class="{BTN} bg-navy text-white py-3">إضافة وتوليد التقييمات</button>
    </form>
  </section>

  <section>
    <h2 class="font-extrabold text-navy text-lg mb-3">العملاء ({len(shops)})</h2>
    <div class="grid gap-4">{shops_html}</div>
  </section>
  <p class="text-xs text-slate-400 text-center pb-6">الصق رابط المشاركة من جوجل ماب (مشاركة ثم نسخ الرابط) وهيتحوّل تلقائياً لنافذة التقييم المباشرة. أو الصق Place ID.</p>
</main>
</body></html>"""
