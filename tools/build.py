#!/usr/bin/env python3
"""
ZRN Coffee — збірка сайту з catalog.json.

Що робить (запускати з кореня репозиторію:  python tools/build.py):
  1. Перевіряє catalog.json (зрозумілі помилки, якщо щось не так).
  2. Вставляє дані сортів і статей у index.html (між маркерами /*CATALOG:START*/ … /*CATALOG:END*/),
     оновлює список у <noscript> та посилання в підвалі.
  3. Генерує сторінки сортів (coffee/<id>/), блог (blog/…), російські версії (ru/…),
     pages.css та sitemap.xml.

index.html сам по собі нічого не втрачає: все, що поза маркерами, лишається як є.
"""
import datetime
import html
import json
from html.parser import HTMLParser
import os
import re
import time
import urllib.request
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import calc_widget as CW   # інтерактивний калькулятор (tools/calc_widget.py)
except ImportError:
    CW = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, 'catalog.json')
INDEX = os.path.join(ROOT, 'index.html')
import hashlib as _hl
def vimg(path):
    """/img/x.webp -> /img/x.webp?v=<хеш вмісту>: нове фото одразу обходить кеш браузера/Cloudflare."""
    rel = path.lstrip('/')
    try:
        with open(os.path.join(ROOT, rel), 'rb') as f:
            return '/' + rel + '?v=' + _hl.md5(f.read()).hexdigest()[:8]
    except OSError:
        return '/' + rel

E = html.escape
LANGS = ('uk', 'ru')
TODAY = datetime.date.today().isoformat()
HIDE_FUTURE = os.environ.get('ZRN_HIDE_FUTURE') == '1'     # ZRN_HIDE_FUTURE=1: статті з published пізніше за сьогодні не потрапляють на сайт
CLUSTERS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'content', 'clusters.json')
TITLE_MAX = 60
LANDINGS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'content', 'landings.json')
LAND_BASE = 'kupyty-kavu'      # /kupyty-kavu/… — комерційні підбірки (UA без префікса, RU з /ru/)
# суфікси title від довшого до коротшого; fit_title бере перший, з яким довжина ≤ 60
POST_SUFFIXES = (' | Блог ZRN Coffee', ' | ZRN Coffee', '')
# Соцмережі: значки під «Приєднуйтеся», у футері головної та всіх згенерованих сторінок
SOCIAL = [('https://www.instagram.com/zrncoffee/', 'Instagram', '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r=".6" fill="currentColor"/></svg>'), ('https://www.tiktok.com/@zrn.coffee', 'TikTok', '<svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor"><path d="M16 3c.3 2.2 1.8 3.8 4 4v3.2c-1.5 0-2.9-.5-4-1.3V15a6 6 0 1 1-6-6v3.3a2.8 2.8 0 1 0 2.8 2.7V3z"/></svg>'), ('https://x.com/ZRNcoffee', 'X (Twitter)', '<svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor"><path d="M4 4l7.5 10L4 20h2l6.3-5.6L17 20h3l-7.8-10.4L19.5 4h-2l-5.7 5.1L8 4z"/></svg>'), ('https://www.facebook.com/share/1APhPKwYXb/', 'Facebook', '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z"/></svg>'), ('https://www.threads.com/@zrncoffee', 'Threads', '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M16 8v5a3 3 0 0 0 6 0v-1a10 10 0 1 0-4 8"/></svg>')]
SOC_CSS = '''.foot-social{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}
.foot-social a{width:44px;height:44px;display:flex;align-items:center;justify-content:center;border:1px solid var(--line);border-radius:50%;color:var(--sub);background:var(--card);transition:background .2s,color .2s}
.foot-social a:hover,.foot-social a:focus-visible{background:var(--dark);color:#fff}
.foot-social svg{width:20px;height:20px}
'''
# Назви країн для заголовків карток моносортів (люди шукають «кава колумбія в зернах», а в назві сорту латиниця)
COUNTRY = {'colombia': {'uk': 'Колумбія', 'ru': 'Колумбия'}, 'costarica': {'uk': 'Коста-Ріка', 'ru': 'Коста-Рика'},
           'elsalvador': {'uk': 'Сальвадор', 'ru': 'Сальвадор'}, 'guatemala': {'uk': 'Гватемала', 'ru': 'Гватемала'},
           'ethiopia': {'uk': 'Ефіопія', 'ru': 'Эфиопия'}, 'papua': {'uk': 'Папуа-Нова Гвінея', 'ru': 'Папуа — Новая Гвинея'}}
PRODUCT_SUFFIXES = {'uk': (' — свіжообсмажена кава | ZRN Coffee', ' — свіжа кава | ZRN Coffee', ' | ZRN Coffee'),
                    'ru': (' — свежеобжаренный кофе | ZRN Coffee', ' — свежий кофе | ZRN Coffee', ' | ZRN Coffee')}


def fit_title(base, suffixes, limit=TITLE_MAX):
    """Перший із варіантів «base + суфікс», довжина якого ≤ limit. Якщо жоден не влазить — найкоротший."""
    for suf in suffixes:
        if len(base + suf) <= limit:
            return base + suf
    return base + suffixes[-1]

BREW_RU = {'Фільтр': 'Фильтр', 'Еспресо': 'Эспрессо', 'Автомат': 'Автомат', 'Турка': 'Турка', 'Гейзер': 'Гейзер',
           'Гейзерна': 'Гейзер', 'Френч-прес': 'Френч-пресс', 'З молоком': 'С молоком'}


def fail(msg):
    sys.stderr.write('\nПОМИЛКА в catalog.json: ' + msg + '\n')
    sys.exit(1)


# ------------------------------------------------------------------ завантаження і перевірка
POSTS_DIR = os.path.join(ROOT, 'content', 'posts')
MONTHS = {'uk': ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'],
          'ru': ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']}


def fmt_date(iso, lang):
    y, m, d = (int(x) for x in iso.split('-'))
    return f'{d} {MONTHS[lang][m - 1]} {y}'


def inline(text):
    """Безпечне форматування: **жирний** і [текст](/посилання)."""
    t = E(text)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'(?<!\*)\*([^*\n]+?)\*(?!\*)', r'<em>\1</em>', t)
    t = re.sub(r'\[([^\]]+)\]\(((?:/|https?://)[^)\s]*)\)', r'<a href="\2">\1</a>', t)
    t = re.sub(r'<a href="(https?://[^"]*)">', r'<a href="\1" target="_blank" rel="noopener">', t)
    return t


def plain(text):
    return re.sub(r'\s+', ' ', re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text.replace('**', '').replace('*', ''))).strip()


def load_content_posts(cat):
    """Статті нового формату: content/posts/<id>.json (обидві мови в одному файлі)."""
    res = []
    if not os.path.isdir(POSTS_DIR):
        return res
    ids = {a['id'] for a in cat['posts']}
    for fn in sorted(os.listdir(POSTS_DIR)):
        if not fn.endswith('.json'):
            continue
        where = f'стаття {fn}'
        try:
            a = json.load(open(os.path.join(POSTS_DIR, fn), encoding='utf-8'))
        except json.JSONDecodeError as e:
            fail(f'{where}: некоректний JSON — рядок {e.lineno}, позиція {e.colno}: {e.msg}')
        for k in ('id', 'k', 'title', 'excerpt', 'published', 'lead', 'sections'):
            if k not in a:
                fail(f'{where}: немає поля "{k}"')
        if a['id'] in ids:
            fail(f'{where}: id "{a["id"]}" вже використано')
        ids.add(a['id'])
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', a['published']):
            fail(f'{where}: "published" має бути у форматі РРРР-ММ-ДД')
        a.setdefault('updated', a['published'])
        for k in ('k', 'title', 'excerpt', 'lead'):
            for lang in LANGS:
                if not a[k].get(lang):
                    fail(f'{where}: у полі "{k}" немає тексту для "{lang}"')
        if len(a['excerpt']['uk']) > 170 or len(a['excerpt']['ru']) > 170:
            sys.stderr.write(f'Увага: {a["id"]}: excerpt довший за 170 символів — у Google його обріжуть\n')
        for i, sec in enumerate(a['sections']):
            w = f'{where}, розділ №{i + 1}'
            if 'id' not in sec or 'h' not in sec:
                fail(f'{w}: потрібні "id" і "h"')
            for lang in LANGS:
                if not sec['h'].get(lang):
                    fail(f'{w}: заголовок "h" без тексту для "{lang}"')
                for key in ('p', 'list'):
                    if key in sec and not sec[key].get(lang):
                        fail(f'{w}: "{key}" без тексту для "{lang}"')
        for f in a.get('faq', []):
            for lang in LANGS:
                if not f['q'].get(lang) or not f['a'].get(lang):
                    fail(f'{where}: FAQ без тексту для "{lang}"')
        cl = a.get('clusters', [])
        if not isinstance(cl, list):
            cl = []
        good = [x for x in cl if isinstance(x, str) and re.fullmatch(r'[A-G]', x)]
        if len(good) != len(cl) or 'clusters' in a and not isinstance(a['clusters'], list):
            sys.stderr.write(f'Увага: {a["id"]}: "clusters" має бути списком літер A–G, наприклад ["C","E"]; некоректні значення пропущено\n')
        a['clusters'] = good
        a['_new'] = True
        res.append(a)
    res.sort(key=lambda x: x['published'], reverse=True)
    return res


def load():
    try:
        cat = json.load(open(CATALOG, encoding='utf-8'))
    except json.JSONDecodeError as e:
        fail(f'файл не є коректним JSON — рядок {e.lineno}, позиція {e.colno}: {e.msg}. '
             'Найчастіше це зайва або загублена кома, лапка чи дужка поруч із цим місцем.')
    for key in ('site', 'products', 'posts', 'brewGuide', 'processInfo'):
        if key not in cat:
            fail(f'немає розділу "{key}"')
    ids = set()
    for i, p in enumerate(cat['products']):
        where = f'сорт №{i + 1} ({p.get("id", "?")})'
        for k in ('id', 'type', 'name', 'img', 'alt', 'accent', 'price200', 'price500', 'region', 'variety',
                  'processing', 'roastLevel', 'roastLabel', 'notes', 'info', 'story', 'brew', 'taste'):
            if k not in p:
                fail(f'{where}: немає поля "{k}"')
        if p['id'] in ids:
            fail(f'{where}: id повторюється')
        ids.add(p['id'])
        if not re.fullmatch(r'[a-z0-9-]+', p['id']):
            fail(f'{where}: id має складатися з латинських малих літер, цифр і дефіса')
        if p['type'] not in ('mono', 'blend'):
            fail(f'{where}: type має бути "mono" або "blend"')
        for k in ('price200', 'price500', 'roastLevel'):
            if not isinstance(p[k], int):
                fail(f'{where}: "{k}" має бути цілим числом без лапок')
        if not 1 <= p['roastLevel'] <= 5:
            fail(f'{where}: roastLevel від 1 до 5')
        for k in ('region', 'variety', 'roastLabel', 'notes', 'info', 'story') + (('ratio',) if 'ratio' in p else ()):
            for lang in LANGS:
                if lang not in p[k] or not p[k][lang]:
                    fail(f'{where}: у полі "{k}" немає тексту для "{lang}"')
        for k in ('acid', 'sweet', 'bitter', 'body'):
            v = p['taste'].get(k)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not 1 <= v <= 5 or (v * 2) % 1:
                fail(f'{where}: taste.{k} має бути числом від 1 до 5 (можна з кроком 0,5)')
        for b in p['brew']:
            if b not in cat['brewGuide']:
                fail(f'{where}: способу заварювання "{b}" немає в розділі brewGuide')
        if os.path.isdir(os.path.join(ROOT, 'img')) and not os.path.exists(os.path.join(ROOT, p['img'])):
            sys.stderr.write(f'Увага: файлу зображення немає в репозиторії: {p["img"]} ({p["id"]})\n')
    for i, a in enumerate(cat['posts']):
        for k in ('id', 'k', 'title', 'excerpt', 'body'):
            if k not in a:
                fail(f'стаття №{i + 1}: немає поля "{k}"')
        for k in ('k', 'title', 'excerpt', 'body'):
            for lang in LANGS:
                if not a[k].get(lang):
                    fail(f'стаття "{a["id"]}": у полі "{k}" немає тексту для "{lang}"')
    cat['posts'] = load_content_posts(cat) + cat['posts']
    # майбутні дати: попередження в логу; з ZRN_HIDE_FUTURE=1 такі статті (published > сьогодні) не потрапляють на сайт
    future = [a['id'] for a in cat['posts'] if a.get('published', '') > TODAY or a.get('updated', '') > TODAY]
    if future:
        sys.stderr.write('Увага: статті з датою published/updated пізніше за сьогодні (' + TODAY + '): ' + ', '.join(future) + '\n')
    cat['_hidden'] = []
    if HIDE_FUTURE:
        cat['_hidden'] = [a['id'] for a in cat['posts'] if a.get('published', '') > TODAY]
        cat['posts'] = [a for a in cat['posts'] if a['id'] not in cat['_hidden']]
        if cat['_hidden']:
            sys.stderr.write('ZRN_HIDE_FUTURE=1: приховано статті: ' + ', '.join(cat['_hidden']) + '\n')
            hid = set(cat['_hidden'])
            for a in cat['posts']:
                txt = json.dumps(a, ensure_ascii=False)
                bad = sorted({m for m in re.findall(r'/blog/([a-z0-9-]+)/', txt) if m in hid})
                if bad:
                    sys.stderr.write(f'Увага: стаття "{a["id"]}" посилається на приховану: ' + ', '.join(f'/blog/{b}/' for b in bad) + '\n')
    for a in cat['posts']:
        for pid in a.get('products', []):
            if pid not in {p['id'] for p in cat['products']}:
                fail(f'стаття "{a["id"]}": невідомий сорт "{pid}" у полі products')
    return cat


# ------------------------------------------------------------------ ціни, ваги і налаштування з Google Таблиці
SETTINGS = {'freeShip': 1400, 'heroW': 200, 'heroP': 260, 'sub': {'on': True}}   # заповнюється в apply_sheet()


def find_sheet_url():
    m = re.search(r"const ORDER_SHEET_URL\s*=\s*'([^']*)'", open(INDEX, encoding='utf-8').read())
    return (m.group(1) if m else '').strip()


def fetch_sheet(url):
    last = ''
    for attempt in range(3):
        try:
            req = urllib.request.Request(url + ('&' if '?' in url else '?') + 'prices=1', headers={'User-Agent': 'zrn-build'})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode('utf-8'))
            if isinstance(data, dict) and data.get('ok') and isinstance(data.get('products'), list):
                return data
            last = 'таблиця відповіла без даних цін (оновіть Apps Script до нової версії і запустіть setupPrices)'
        except Exception as e:   # мережа, не JSON тощо
            last = str(e)
        time.sleep(2 + attempt * 3)
    return last


def posint(v):
    try:
        f = float(str(v).replace(',', '.').replace(' ', '').replace('\u00a0', ''))
    except ValueError:
        return None
    return int(round(f)) if f > 0 and abs(f - round(f)) < 1e-9 else None


def badge_from(v):
    """Текст із колонки «Плашка» → (текст українською для сайту, тип для стилю). Порожньо → (None, None)."""
    t = str(v or '').strip()
    if not t or t in ('-', '—', 'ні', 'Ні', 'нет', 'Нет'):
        return None, None
    k = t.lower().replace('ё', 'е')
    if k.startswith('популярн'):
        return 'Популярне', 'popular'
    if k.startswith('новинк'):
        return 'Новинка', 'new'
    if k.startswith('вибір') or k.startswith('выбор'):
        return 'Вибір роастмайстера', 'choice'
    return t[:30], 'choice'


def truthy(v):
    return str(v).strip().lower() not in ('ні', 'нет', 'no', 'false', '0', '-', 'hide', 'приховати')


def sets_from(sheet, cat):
    """Набори знайомства: з листа «Набори» (якщо він є), інакше з catalog.json → "sets". Показуємо лише коректні й увімкнені."""
    raw = sheet.get('sets') if isinstance(sheet, dict) and isinstance(sheet.get('sets'), list) else (cat.get('sets') or [])
    prods = {p['id']: p for p in cat['products']}
    out = []
    for idx, r in enumerate(raw):
        sid = str(r.get('id', '')).strip()
        if not sid or not truthy(r.get('show', 'Так')):
            continue
        if not re.fullmatch(r'[A-Za-z0-9_-]+', sid):
            sys.stderr.write(f'Увага: набір «{sid}»: ID має бути латиницею/цифрами — пропущено.\n')
            continue
        name_uk = str(r.get('nameUk', '')).strip()
        price = posint(r.get('price'))
        defw = posint(r.get('defW'))
        items, bad = [], False
        for part in re.split(r'[,;\n]', str(r.get('items', ''))):
            part = part.strip()
            if not part:
                continue
            m = re.fullmatch(r'([A-Za-z0-9_-]+)\s*(?::\s*(\d+(?:[.,]\d+)?))?', part)
            if not m:
                bad = True
                break
            w = posint(m.group(2)) if m.group(2) else defw
            if m.group(1) not in prods or not w:
                sys.stderr.write(f'Увага: набір «{sid}»: сорт «{m.group(1)}» схований, відсутній у листі «Ціни» або без ваги — набір не показано.\n')
                bad = True
                break
            items.append({'id': m.group(1), 'w': w})
        if bad or len(items) < 2 or not name_uk or not price:
            if not bad:
                sys.stderr.write(f'Увага: набір «{sid}»: потрібні назва, ціна й щонайменше 2 сорти — не показано.\n')
            continue
        worth = int(round(sum(prods[i['id']]['price1'] / prods[i['id']]['w1'] * i['w'] for i in items)))
        o = posint(r.get('order'))
        name_ru = str(r.get('nameRu', '')).strip() or name_uk
        desc_uk = str(r.get('descUk', '')).strip()
        badge_uk = str(r.get('badgeUk', '')).strip()
        out.append(((o if o is not None else 1e9, idx), {
            'id': 'set-' + sid.lower(), 'name': name_uk, 'desc': desc_uk, 'badge': badge_uk,
            'price': price, 'worth': worth if worth > price else 0, 'items': items,
            'ru': {'name': name_ru, 'desc': str(r.get('descRu', '')).strip() or desc_uk, 'badge': str(r.get('badgeRu', '')).strip() or badge_uk}}))
    return [x[1] for x in sorted(out, key=lambda x: x[0])]


REVIEWS_DATA = None   # None = у таблиці немає даних про відгуки (старий Apps Script) → блок у index.html не чіпаємо


def reviews_from(sheet):
    out = []
    for r in (sheet or {}).get('reviews') or []:
        text = str(r.get('text', '')).strip()
        if len(text) < 5:
            continue
        try:
            rating = max(1, min(5, int(float(r.get('rating', 5)))))
        except ValueError:
            rating = 5
        out.append({'name': str(r.get('name', '')).strip()[:80], 'rating': rating, 'product': str(r.get('product', '')).strip()[:80], 'text': text[:1200]})
    return out[:12]


def apply_sheet(cat):
    """Накладає на catalog.json ціни/ваги/видимість/порядок із листа «Ціни» та налаштування з листа «Налаштування».
    Значення з catalog.json (price200/price500) — запасні: їх використовують, якщо сорту в таблиці немає."""
    for p in cat['products']:
        p['w1'], p['w2'], p['price1'], p['price2'] = 200, 500, p['price200'], p['price500']
    url = os.environ.get('ZRN_SHEET_URL') or find_sheet_url()
    off = os.environ.get('ZRN_OFFLINE') == '1' or cat['site'].get('pricesFromSheet') is False or not url
    sheet = None
    if off:
        sys.stderr.write('Увага: ціни беруться з catalog.json (таблицю не читаємо).\n')
    else:
        sheet = fetch_sheet(url)
        if isinstance(sheet, str):
            sys.stderr.write('\nПОМИЛКА: не вдалося прочитати ціни з Google Таблиці: ' + sheet + '\n'
                             'Збирання зупинено, щоб на сайті не з\'явилися застарілі ціни: попередня версія сайту лишається.\n'
                             'Що зробити: перевірте, що Apps Script оновлено й розгорнуто (Deploy → New version), потім запустіть збирання знову.\n')
            sys.exit(1)
    rows = {}
    if sheet:
        for r in sheet['products']:
            rows[str(r.get('id', '')).strip()] = r
        for rid in rows:
            if rid and rid not in {p['id'] for p in cat['products']}:
                sys.stderr.write(f'Увага: у листі «Ціни» є сорт «{rid}», якого немає в catalog.json — рядок пропущено.\n')
    shown = []
    for idx, p in enumerate(cat['products']):
        r = rows.get(p['id'])
        p['_ord'] = (1e9, idx)
        if r:
            if not truthy(r.get('show', 'Так')):
                continue
            w1, w2, p1, p2 = (posint(r.get(k)) for k in ('w1', 'w2', 'p1', 'p2'))
            if None in (w1, w2, p1, p2):
                sys.stderr.write(f'Увага: сорт «{p["id"]}»: у листі «Ціни» не всі значення є додатними числами — лишаємо значення з catalog.json.\n')
            else:
                if w1 > w2:
                    w1, w2, p1, p2 = w2, w1, p2, p1
                if w1 == w2:
                    sys.stderr.write(f'Увага: сорт «{p["id"]}»: однакові ваги — лишаємо значення з catalog.json.\n')
                else:
                    p['w1'], p['w2'], p['price1'], p['price2'] = w1, w2, p1, p2
            o = posint(r.get('order'))
            if o is not None:
                p['_ord'] = (o, idx)
            if 'badge' in r:   # колонка «Плашка» є в таблиці: порожньо = без плашки; немає колонки (старий скрипт) = як у catalog.json
                p['badge'], p['badgeType'] = badge_from(r.get('badge'))
        shown.append(p)
    if not shown:
        fail('усі сорти приховані в листі «Ціни» — на сайті має лишитися хоча б один.')
    cat['products'] = sorted(shown, key=lambda p: p['_ord'])
    for p in cat['products']:
        p.pop('_ord', None)
    cat['sets_out'] = sets_from(sheet, cat)
    global REVIEWS_DATA
    if sheet and isinstance(sheet.get('reviews'), list):
        REVIEWS_DATA = reviews_from(sheet)
    # налаштування: порожня клітинка → автоматично
    st = (sheet or {}).get('settings') or {}
    free = posint(st.get('freeShip')) or 1400
    hw = posint(st.get('heroW'))
    hp = posint(st.get('heroP'))
    if not hw:
        ws = [p['w1'] for p in cat['products']]
        hw = max(set(ws), key=lambda w: (ws.count(w), -w))
    if not hp:
        hp = min(p['price1'] for p in cat['products'] if p['w1'] == hw)
    # Клуб (підписка): на сайті лише перемикач «показувати блок» (Так/Ні); решта налаштувань потрібна лише скрипту таблиці
    off = str(st.get('subOn', '')).strip().lower() in ('ні', 'нет', 'no', 'off', 'false', '0')
    SETTINGS.update({'freeShip': free, 'heroW': hw, 'heroP': hp, 'sub': {'on': not off}})
    cat['settings'] = dict(SETTINGS)
    return cat


# ------------------------------------------------------------------ блок даних для index.html
def j(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1).replace('</', '<\\/')


def blog_topics_data(cat):
    """Теми блогу для чипів у вікні «Блог» на головній (BLOG_TOPICS): ті самі кластери A–F і той самий поріг, що й для сторінок /blog/tema/."""
    clusters, _ = Site.load_clusters(cat['posts'])
    have = {a['id'] for a in cat['posts']}
    out = []
    for k in TOPIC_KEYS:
        c = clusters.get(k)
        if not c or not c.get('slug') or not isinstance(c.get('name'), dict):
            continue
        n = len({x for x in [c['hub']] + list(c.get('articles', [])) if x in have})
        if n >= TOPIC_MIN:
            out.append({'slug': c['slug'], 'n': n, 'name': {'uk': c['name']['uk'], 'ru': c['name']['ru']}})
    return out


def js_block(cat):
    prods = cat['products']
    mono = [p for p in prods if p['type'] == 'mono']
    blend = [p for p in prods if p['type'] == 'blend']

    def base(p):
        o = {'id': p['id'], 'img': vimg(p['img']), 'alt': p['alt'], 'accent': p['accent']}
        if p.get('badge'):
            o['badge'] = p['badge']
            o['badgeType'] = p['badgeType']
        if p.get('gallery'):
            o['gallery'] = [vimg(g) for g in p['gallery']]
        if p.get('kicker'):
            o['kicker'] = p['kicker']
        o['name'] = p['name']
        o['region'] = p['region']['uk']
        o['variety'] = p['variety']['uk']
        if 'ratio' in p:
            o['ratio'] = p['ratio']['uk']
        o['processing'] = p['processing']
        o['roastLevel'] = p['roastLevel']
        o['roastLabel'] = p['roastLabel']['uk']
        o['notes'] = p['notes']['uk']
        o['info'] = p['info']['uk']
        o['story'] = p['story']['uk']
        o['brew'] = p['brew']
        o['w1'] = p['w1']
        o['w2'] = p['w2']
        o['price1'] = p['price1']
        o['price2'] = p['price2']
        return o

    i18n = {}
    for p in prods:
        e = {}
        if 'ratio' in p:
            e['ratio'] = p['ratio']
        for k in ('notes', 'info', 'roastLabel', 'variety', 'story', 'region'):
            e[k] = p[k]
        i18n[p['id']] = e
    def cover_of(a):   # обкладинка для списку на головній (лише якщо файл є в репозиторії)
        c = a.get('cover') if a.get('_new') else None
        return vimg(c) if c and os.path.exists(os.path.join(ROOT, c)) else None
    blog = [{'id': a['id'], 'k': a['k']['uk'], 'title': a['title']['uk'], 'excerpt': a['excerpt']['uk'],
             'cover': cover_of(a),
             'body': '' if a.get('_new') else a['body']['uk']} for a in cat['posts']]
    blog_i18n = {a['id']: {'k': a['k'], 'title': a['title'], 'excerpt': a['excerpt'],
                           'body': {'uk': None, 'ru': ''} if a.get('_new') else {'uk': None, 'ru': a['body']['ru']},
                           **({'url': {'uk': f"/blog/{a['id']}/", 'ru': f"/ru/blog/{a['id']}/"}} if a.get('_new') else {})}
                 for a in cat['posts']}
    taste = {p['id']: p['taste'] for p in prods}
    out = ['/*CATALOG:START — блок генерується tools/build.py з catalog.json. Не правте вручну: зміни вносьте в catalog.json*/']
    out.append('const PRODUCT_I18N = ' + j(i18n) + ';')
    out.append('const BLOG_I18N = ' + j(blog_i18n) + ';')
    out.append('const PRODUCTS = ' + j([base(p) for p in mono]) + ';')
    out.append('const BLENDS = ' + j([base(p) for p in blend]) + ';')
    sets = cat.get('sets_out') or []
    out.append('const SETS = ' + j([{k: v for k, v in x.items() if k != 'ru'} for x in sets]) + ';')
    out.append('const SET_I18N = ' + j({x['id']: x['ru'] for x in sets}) + ';')
    out.append('const BLOG = ' + j(blog) + ';')
    out.append('const BLOG_TOPICS = ' + j(blog_topics_data(cat)) + ';')
    out.append('const TASTE_PROFILE = ' + j(taste) + ';')
    out.append('const BREW_GUIDE = ' + j(cat['brewGuide']) + ';')
    out.append('const PROCESS_INFO = ' + j(cat['processInfo']) + ';')
    out.append('/*CATALOG:END*/')
    return '\n'.join(out)


def replace_between(text, start, end, new, label):
    a = text.find(start)
    b = text.find(end)
    if a < 0 or b < 0 or b < a:
        fail(f'в index.html не знайдено маркери {label}. Не видаляйте рядки з "CATALOG" / "CAT:" в index.html.')
    return text[:a + len(start)] + new + text[b:]


def noscript_block(cat, lang='uk'):
    pre = '/ru' if lang == 'ru' else ''
    h_mono, h_blend = ('Моносорты', 'Бленды') if lang == 'ru' else ('Моносорти', 'Бленди')
    def lis(lst):
        return ''.join(f'\n      <li><a href="{pre}/coffee/{p["id"]}/">{E(p["name"])}</a> — {p["w1"]} г: {p["price1"]} ₴, {p["w2"]} г: {p["price2"]} ₴</li>'
                       for p in lst)
    mono = [p for p in cat['products'] if p['type'] == 'mono']
    blend = [p for p in cat['products'] if p['type'] == 'blend']
    return (f'\n  <h3>{h_mono}</h3>\n  <ul>{lis(mono)}\n  </ul>\n  <h3>{h_blend}</h3>\n  <ul>{lis(blend)}\n  </ul>\n  ')


def land_select(cat, pg):
    """Сорти підбірки в порядку близькості до теми: еспресо/турка — більше тіла й менше кислотності вище; фільтр — навпаки; решта — порядок каталогу."""
    prods = cat['products']
    f = pg['filter']
    if f.get('all'):
        lst = list(prods)
    elif 'type' in f:
        lst = [p for p in prods if p['type'] == f['type']]
    else:
        if f['brew'] not in cat['brewGuide']:
            fail(f'content/landings.json: "{pg["slug"]}": способу заварювання "{f["brew"]}" немає в catalog.json → brewGuide')
        lst = [p for p in prods if f['brew'] in p.get('brew', [])]
    b = f.get('brew')
    if b in ('Еспресо', 'Турка'):
        lst.sort(key=lambda p: -(p['taste']['body'] - p['taste']['acid']))      # sort стабільний: при рівності — як у каталозі
    elif b == 'Фільтр':
        lst.sort(key=lambda p: -(p['taste']['acid'] - p['taste']['body']))
    return lst


def i18n_get(index_src, lang, key):
    """Текст із ZRN_I18N в index.html (uk або ru); немає ключа — None. {free}/{heroW}/{heroP} підставляються."""
    start = index_src.index('const ZRN_I18N = {')
    ru_at = index_src.index('\nru: {', start)
    part = index_src[start:ru_at] if lang == 'uk' else index_src[ru_at:ru_at + 400000]
    m = re.search(r"'" + re.escape(key) + r"':\s*'((?:[^'\\]|\\.)*)'", part)
    if not m:
        return None
    v = m.group(1).replace("\\'", "'").replace('\\\\', '\\')
    return v.replace('{free}', str(SETTINGS['freeShip'])).replace('{heroW}', str(SETTINGS['heroW'])).replace('{heroP}', str(SETTINGS['heroP']))


def render_cards_html(cat, lang, index_src, ptype):
    """Статичні картки каталогу: ТОЙ САМИЙ HTML, що й шаблон renderGrid() у index.html (після завантаження JS створює їх заново).
    ptype: 'mono' (контейнер #grid) або 'blend' (#blendGrid). Додано лише клас in (видно одразу) і loading без lazy для перших 4 карток #grid."""
    def ui(k):
        v = i18n_get(index_src, lang, k)
        if v is None:
            fail(f'в index.html не знайдено текст інтерфейсу "{k}" ({lang})')
        return v
    badges = {'Популярне': ui('badge.popular'), 'Новинка': ui('badge.new'), 'Вибір роастмайстера': ui('badge.choice')}
    fresh, ideal, choose, g = ui('ui.fresh'), ui('ui.ideal'), ui('ui.choose'), ui('ui.g')
    pre = '/ru' if lang == 'ru' else ''
    out = []
    for idx, p in enumerate([x for x in cat['products'] if x['type'] == ptype]):
        lazy = '' if (ptype == 'mono' and idx < 4) else ' loading="lazy"'
        notes = p['notes'][lang] or p['notes']['uk']
        brew = ''
        if p.get('brew'):
            tags = ''.join(f'<span class="brew-tag">{E(BREW_RU.get(b, b) if lang == "ru" else b, quote=False)}</span>' for b in p['brew'])
            brew = f'\n        <div class="brew-tags"><span class="brew-label">{ideal}</span>{tags}</div>'
        out.append(
            f'    <div class="card in" id="{p["id"]}" data-open="{p["id"]}" style="--accent:{p.get("accent") or "#a9792f"}">\n'
            + (f'      <div class="card-badge badge-{p["badgeType"]}">{E(badges.get(p["badge"], p["badge"]), quote=False)}</div>\n' if p.get('badge') else '')
            + f'      <img src="{E(vimg(p["img"]))}" alt="{E(p.get("alt") or ("Кава " + p["name"] + " ZRN"))}"{lazy} decoding="async">\n'
            + '      <div class="card-body">\n'
            + (f'        <div class="card-ratio">{E(p["ratio"]["uk"], quote=False)}</div>\n' if 'ratio' in p else '')
            + (f'        <div class="blend-kicker">{E(p["kicker"], quote=False)}</div>\n' if p.get('kicker') else '')
            + f'        <h3><a class="card-link" href="{pre}/coffee/{p["id"]}/" data-seo="coffee/{p["id"]}/" onclick="event.preventDefault()">{E(p["name"], quote=False)}</a></h3>\n'
            + f'        <div class="fresh-badge">{fresh}</div>\n'
            + f'        <div class="card-notes">{E(notes, quote=False)}</div>{brew}\n'
            + '        <div class="price-row">\n          <div>\n'
            + f'            <div class="price">{p["price1"]} ₴ <span class="price-sec">/ {p["w1"]} {g}</span></div>\n'
            + f'            <div class="price-sec" style="margin-top:2px">{p["price2"]} ₴ / {p["w2"]} {g}</div>\n          </div>\n'
            + f'          <button class="add" data-id="{p["id"]}">{choose}</button>\n        </div>\n      </div>\n    </div>\n')
    return '\n' + ''.join(out) + '  '


def home_blocks_html(cat, index_src, lang='uk'):
    """Статичні блоки головної: SEO-текст з посиланнями на підбірки /kupyty-kavu/… і «З блогу» (6 найсвіжіших опублікованих статей).
    Тексти — з ZRN_I18N (seo.*, homeblog.*), тож мову перемикає той самий механізм; посилання мають data-seo / data-seo-post. lang: 'uk' (/) або 'ru' (/ru/)."""
    pre = '/ru' if lang == 'ru' else ''
    def ui(k):
        v = i18n_get(index_src, lang, k)
        if v is None:
            fail(f'в index.html не знайдено текст інтерфейсу "{k}" ({lang})')
        return v
    out = ['\n  <section class="seo-block" id="seo-text">\n',
           f'    <h2 data-i18n="seo.h2">{E(ui("seo.h2"), quote=False)}</h2>\n',
           f'    <p data-i18n="seo.p">{E(ui("seo.p"), quote=False)}</p>\n']
    links = []
    for pg in Site.load_landings():
        if not land_select(cat, pg):
            continue
        slug = pg['slug']
        key = 'seo.l.' + (slug or 'all')
        label = i18n_get(index_src, lang, key)
        attr = f' data-i18n="{key}"' if label else ''
        label = label or pg['h1'][lang]
        links.append(f'<a href="{pre}/{LAND_BASE}/{slug + "/" if slug else ""}" data-seo="{LAND_BASE}/{slug + "/" if slug else ""}"{attr}>{E(label, quote=False)}</a>')
    if links:
        out.append('    <div class="seo-links">' + ''.join(links) + '</div>\n')
    out.append('  </section>\n')
    posts = sorted((a for a in cat['posts'] if str(a['published'])[:10] <= TODAY), key=lambda a: a['published'], reverse=True)[:6]
    if posts:
        out.append(f'\n  <section class="home-blog" id="home-blog">\n    <h2 data-i18n="homeblog.h2">{E(ui("homeblog.h2"), quote=False)}</h2>\n    <ul class="hb-list">\n')
        for a in posts:
            out.append(f'      <li><a href="{pre}/blog/{a["id"]}/" data-seo="blog/{a["id"]}/" data-seo-post="{a["id"]}">{E(a["title"][lang], quote=False)}</a>'
                       f'<p data-seo-excerpt="{a["id"]}">{E(a["excerpt"][lang], quote=False)}</p></li>\n')
        out.append(f'    </ul>\n    <p class="hb-all"><a href="{pre}/blog/" data-seo="blog/" data-i18n="homeblog.all">{E(ui("homeblog.all"), quote=False)}</a></p>\n  </section>\n')
    return ''.join(out) + '  '


RU_LD = {'org': 'Микрообжарка свежеобжаренного кофе. Моносорты и авторские бленды. Обжарка под заказ.',
         'site': 'Свежеобжаренный кофе ZRN. Моносорты и авторские бленды. Доставка по Украине.',
         'video': 'Брендовый ролик микрообжарки ZRN Coffee Roasters: свежеобжаренный кофе, искусство обжарки.'}
VOID_TAGS = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}


def parse_i18n(index_src, lang):
    """Весь словник ZRN_I18N[lang] з index.html: ключ -> текст (з підставленими {free}/{heroW}/{heroP})."""
    start = index_src.index('const ZRN_I18N = {')
    ru_at = index_src.index('\nru: {', start)
    part = index_src[start:ru_at] if lang == 'uk' else index_src[ru_at:ru_at + 400000]
    d = {}
    def unesc(v):
        return re.sub(r'\\(u[0-9a-fA-F]{4}|.)', lambda m: chr(int(m.group(1)[1:], 16)) if len(m.group(1)) == 5 else {'n': '\n', 't': '\t'}.get(m.group(1), m.group(1)), v)
    pat = r"""^\s*(?:'([^']+)'|"([^"]+)")\s*:\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")\s*,?\s*$"""
    for m in re.finditer(pat, part, re.M):
        key = m.group(1) or m.group(2)
        v = unesc(m.group(3) if m.group(3) is not None else m.group(4))
        d[key] = v.replace('{free}', str(SETTINGS['freeShip'])).replace('{heroW}', str(SETTINGS['heroW'])).replace('{heroP}', str(SETTINGS['heroP']))
    return d


def set_attr(raw, name, value):
    """У тексті початкового тега raw виставляє атрибут name="value" (змінює наявний або додає)."""
    val = f'{name}="{html.escape(value, quote=True)}"'
    pat = re.compile(r'(\s)' + re.escape(name) + r'\s*=\s*(?:"[^"]*"|\'[^\']*\')')
    if pat.search(raw):
        return pat.sub(lambda m: m.group(1) + val, raw, count=1)
    return re.sub(r'\s*(/?>)$', lambda m: ' ' + val + m.group(1), raw, count=1)


class RuRewriter(HTMLParser):
    """Переписує HTML головної на російську: усе, що JS робить у applyStaticI18n(), робиться при збірці.
    data-i18n -> textContent; data-i18n-html -> innerHTML; data-i18n-placeholder/-aria/-alt -> placeholder/aria-label/alt.
    Решту HTML (скрипти, стилі, JSON-LD) віддає без змін. Лише стандартна бібліотека."""
    def __init__(self, ru, uk):
        super().__init__(convert_charrefs=False)
        self.ru, self.uk = ru, uk
        self.rev = {}                     # український текст атрибута -> російський (для alt/title/aria-label без data-i18n-*)
        seen = {}
        for k, v in uk.items():
            if k in ru and ru[k] != v:
                seen.setdefault(v, set()).add(ru[k])
        self.rev = {v: next(iter(r)) for v, r in seen.items() if len(r) == 1}
        self.out = []
        self.skip_tag = None
        self.skip_depth = 0
        self.n = {'text': 0, 'html': 0, 'attr': 0, 'missing': set()}

    # --- службові
    def _start(self, tag, attrs, raw, selfclosing):
        if self.skip_depth:
            if tag == self.skip_tag and tag not in VOID_TAGS and not selfclosing:
                self.skip_depth += 1
            return
        a = dict(attrs)
        for dattr, target in (('data-i18n-placeholder', 'placeholder'), ('data-i18n-aria', 'aria-label'), ('data-i18n-alt', 'alt')):
            key = a.get(dattr)
            if key:
                if key in self.ru:
                    raw = set_attr(raw, target, self.ru[key]); self.n['attr'] += 1
                else:
                    self.n['missing'].add(key)
        for name, dattr in (('alt', 'data-i18n-alt'), ('title', None), ('aria-label', 'data-i18n-aria'), ('placeholder', 'data-i18n-placeholder')):
            if name in a and (dattr is None or dattr not in a) and a[name] in self.rev:
                raw = set_attr(raw, name, self.rev[a[name]]); self.n['attr'] += 1
        if tag == 'a' and a.get('data-seo'):                      # як JS: href = /ru/ + data-seo
            raw = set_attr(raw, 'href', '/ru/' + a['data-seo']); self.n['attr'] += 1
        if 'data-status-link' in a:
            raw = set_attr(raw, 'href', '/ru/status/'); self.n['attr'] += 1
        cls = a.get('class') or ''
        if tag == 'a' and 'lang-btn' in cls.split() and a.get('data-lang') in ('uk', 'ru'):     # активна мова на /ru/ — RU
            on = a['data-lang'] == 'ru'
            raw = set_attr(raw, 'class', 'lang-btn active' if on else 'lang-btn')
            raw = re.sub(r'\s+aria-current="[^"]*"', '', raw)
            if on:
                raw = re.sub(r'\s*(/?>)$', lambda m: ' aria-current="true"' + m.group(1), raw, count=1)
        self.out.append(raw)
        key, hkey = a.get('data-i18n'), a.get('data-i18n-html')
        if (key or hkey) and not selfclosing and tag not in VOID_TAGS:
            if hkey:
                if hkey in self.ru:
                    self.out.append(self.ru[hkey]); self.n['html'] += 1
                else:
                    self.n['missing'].add(hkey); return
            else:
                if key in self.ru:
                    self.out.append(html.escape(self.ru[key], quote=False)); self.n['text'] += 1
                else:
                    self.n['missing'].add(key); return
            self.skip_tag, self.skip_depth = tag, 1

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, self.get_starttag_text(), False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, self.get_starttag_text(), True)

    def handle_endtag(self, tag):
        if self.skip_depth:
            if tag == self.skip_tag:
                self.skip_depth -= 1
                if self.skip_depth == 0:
                    self.out.append(f'</{tag}>')
            return
        self.out.append(f'</{tag}>')

    def handle_data(self, data):
        if not self.skip_depth:
            self.out.append(data)

    def handle_entityref(self, name):
        if not self.skip_depth:
            self.out.append(f'&{name};')

    def handle_charref(self, name):
        if not self.skip_depth:
            self.out.append(f'&#{name};')

    def handle_comment(self, data):
        if not self.skip_depth:
            self.out.append(f'<!--{data}-->')

    def handle_decl(self, decl):
        self.out.append(f'<!{decl}>')

    def handle_pi(self, data):
        self.out.append(f'<?{data}>')

    def unknown_decl(self, data):
        self.out.append(f'<![{data}]>')


def to_russian(page, ru, uk):
    p = RuRewriter(ru, uk)
    p.feed(page)
    p.close()
    return ''.join(p.out), p.n


def build_index(cat):
    s = open(INDEX, encoding='utf-8').read()
    s = replace_between(s, '/*CATALOG:START', '/*CATALOG:END*/', '', 'CATALOG')  # перевірка наявності
    a = s.index('/*CATALOG:START')
    b = s.index('/*CATALOG:END*/') + len('/*CATALOG:END*/')
    s = s[:a] + js_block(cat) + s[b:]
    s = replace_between(s, '<!--CAT:NOSCRIPT:START-->', '<!--CAT:NOSCRIPT:END-->', noscript_block(cat), 'CAT:NOSCRIPT')
    s = replace_between(s, '/*SETTINGS:START*/', '/*SETTINGS:END*/', 'const ZRN_SET = ' + json.dumps(SETTINGS) + ';', 'SETTINGS')
    s = replace_between(s, '<!--FAQ:LD:START-->', '<!--FAQ:LD:END-->', faq_ld_tag(s, 'uk'), 'FAQ:LD')
    # статичний каталог і блоки головної (укр.). Після завантаження JS малює картки заново тим самим HTML
    s = replace_between(s, '<!--CAT:GRID:START-->', '<!--CAT:GRID:END-->', render_cards_html(cat, 'uk', s, 'mono'), 'CAT:GRID')
    s = replace_between(s, '<!--CAT:BLENDS:START-->', '<!--CAT:BLENDS:END-->', render_cards_html(cat, 'uk', s, 'blend'), 'CAT:BLENDS')
    s = replace_between(s, '<!--HOME:SEO:START-->', '<!--HOME:SEO:END-->', home_blocks_html(cat, s), 'HOME:SEO')
    # числа у статичному HTML (для пошуковиків і режиму без JS): <span data-v="free">1400</span>
    if REVIEWS_DATA is not None:
        rj = json.dumps(REVIEWS_DATA, ensure_ascii=False).replace('</', '<\\/').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
        s = replace_between(s, '/*REVIEWS:START*/', '/*REVIEWS:END*/', 'const REVIEWS = ' + rj + ';', 'REVIEWS')
    s = re.sub(r'(<span data-v="(\w+)">)[^<]*(</span>)', lambda m: m.group(1) + str(SETTINGS.get(m.group(2), '')) + m.group(3), s)
    open(INDEX, 'w', encoding='utf-8').write(s)
    return s


# ------------------------------------------------------------------ тексти інтерфейсу з index.html
def ui_texts(index_src):
    """Дістає з словника ZRN_I18N у index.html тексти, які повторюються на сторінках (щоб не дублювати вручну)."""
    start = index_src.index('const ZRN_I18N = {')
    ru_at = index_src.index('\nru: {', start)
    parts = {'uk': index_src[start:ru_at], 'ru': index_src[ru_at:ru_at + 400000]}

    def get(lang, key):
        m = re.search(r"'" + re.escape(key) + r"':\s*'((?:[^'\\]|\\.)*)'", parts[lang])
        if not m:
            fail(f'в index.html не знайдено текст інтерфейсу "{key}" ({lang})')
        return m.group(1).replace("\\'", "'").replace('\\\\', '\\')
    keys = ['trust.fact', 'ship.del2', 'ship.del3', 'ship.del4', 'ship.pay1', 'ck.guarantee', 'meta.title', 'meta.desc']
    def tok(v):
        return v.replace('{free}', str(SETTINGS['freeShip'])).replace('{heroW}', str(SETTINGS['heroW'])).replace('{heroP}', str(SETTINGS['heroP']))
    return {lang: {k: tok(get(lang, k)) for k in keys} for lang in LANGS}


def faq_ld_tag(index_src, lang):
    """Статична розмітка FAQPage з тих самих текстів faq.q1..N / faq.a1..N, що показуються на сайті (для пошуковиків без JS)."""
    start = index_src.index('const ZRN_I18N = {')
    ru_at = index_src.index('\nru: {', start)
    part = index_src[start:ru_at] if lang == 'uk' else index_src[ru_at:ru_at + 400000]

    def get(key):
        m = re.search(r"'" + re.escape(key) + r"':\s*'((?:[^'\\]|\\.)*)'", part)
        if not m:
            return None
        v = m.group(1).replace("\\'", "'").replace('\\\\', '\\')
        return v.replace('{free}', str(SETTINGS['freeShip'])).replace('{heroW}', str(SETTINGS['heroW'])).replace('{heroP}', str(SETTINGS['heroP']))
    items = []
    for i in range(1, 31):
        q, a = get(f'faq.q{i}'), get(f'faq.a{i}')
        if not q or not a:
            break
        items.append({'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}})
    if not items:
        fail('не знайдено тексти FAQ (faq.q1/faq.a1) в index.html')
    ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'inLanguage': 'ru' if lang == 'ru' else 'uk', 'mainEntity': items}
    return '<script type="application/ld+json" id="ld-faq">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>'


# ------------------------------------------------------------------ сторінки
ICONS = '''<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<script src="/analytics.js" defer></script>'''

TOPIC_KEYS = 'ABCDEF'      # кластери з тематичними сторінками (G «Довідкові» сторінки не має)
TOPIC_MIN = 3              # менше опублікованих статей у кластері — сторінку не створюємо
TOPIC_BASE = 'blog/tema'   # /blog/tema/<slug>/ (UA), /ru/blog/tema/<slug>/ (RU)
TOPIC_TXT = {'uk': dict(start='Почніть тут', rest='Інші статті теми', topic='Тема', topics='Теми блогу', crumb='Тема'),
             'ru': dict(start='Начните здесь', rest='Другие статьи темы', topic='Тема', topics='Темы блога', crumb='Тема')}
TOPIC_CSS = r"""
.topics{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 22px}
.topics a{display:inline-flex;gap:6px;align-items:center;padding:7px 14px;border:1px solid var(--line);border-radius:999px;text-decoration:none;color:var(--ink);background:var(--card);font-size:.9rem}
.topics a:hover{border-color:var(--gold)}
.topics a span{color:var(--gold-soft);font-size:.8rem}
.topic-intro{max-width:46em;color:var(--sub)}
.post-start{border-color:var(--gold)}
"""
ORG_ID = 'https://zrncoffee.com.ua/#organization'
PERSON_ID = 'https://zrncoffee.com.ua/about/#person'

ABOUT = {
    'uk': dict(
        link='Про нас', bread='Про нас', title='Про мікроростерню ZRN Coffee — Черкаси',
        desc='Руслан Зеленський — засновник мікроростерні ZRN Coffee в Черкасах. Обсмажуємо каву на HUKY 500 партіями 200–500 г після замовлення.',
        h1='Про мікроростерню ZRN Coffee', role='засновник мікроростерні ZRN Coffee',
        lead='Мікроростерня в Черкасах, заснована 2026 року. Кава обсмажується після вашого замовлення.',
        tg='Написати в Telegram', cat='До каталогу',
        h2a='Хто я', pa='Мене звати Руслан Зеленський, я засновник ZRN Coffee. Сам відповідаю за обсмаження кожної партії та за те, що ви отримаєте у пачці.',
        h2b='Як ми працюємо',
        pb='Обсмажуємо на ростері HUKY 500 невеликими партіями — від 200 до 500 г.',
        pb2='У день замовлення: обсмажуємо каву після замовлення, вказуємо дату обсмаження на пачці, мелемо під ваш спосіб заварювання перед відправкою й відправляємо по Україні.',
        h2c='Що можна в нас спитати',
        pc='Про підбір сорту під ваш спосіб заварювання, помел, обсмаження, замовлення й доставку. Пишіть у Telegram — відповідаю особисто.',
        more='Читайте також: <a href="{blog}">блог про каву</a>, <a href="{calc}">калькулятор кави</a>, <a href="{buy}">купити каву</a>.'),
    'ru': dict(
        link='О нас', bread='О нас', title='О микрообжарочной ZRN Coffee — Черкассы',
        desc='Руслан Зеленский — основатель микрообжарочной ZRN Coffee в Черкассах. Обжариваем кофе на HUKY 500 партиями 200–500 г после заказа.',
        h1='О микрообжарочной ZRN Coffee', role='основатель микрообжарочной ZRN Coffee',
        lead='Микрообжарочная в Черкассах, основана в 2026 году. Кофе обжаривается после вашего заказа.',
        tg='Написать в Telegram', cat='В каталог',
        h2a='Кто я', pa='Меня зовут Руслан Зеленский, я основатель ZRN Coffee. Сам отвечаю за обжарку каждой партии и за то, что вы получите в пачке.',
        h2b='Как мы работаем',
        pb='Обжариваем на ростере HUKY 500 небольшими партиями — от 200 до 500 г.',
        pb2='В день заказа: обжариваем кофе после заказа, указываем дату обжарки на пачке, мелем под ваш способ заваривания перед отправкой и отправляем по Украине.',
        h2c='Что можно у нас спросить',
        pc='О подборе сорта под ваш способ заваривания, помоле, обжарке, заказе и доставке. Пишите в Telegram — отвечаю лично.',
        more='Читайте также: <a href="{blog}">блог о кофе</a>, <a href="{calc}">калькулятор кофе</a>, <a href="{buy}">купить кофе</a>.'),
}

ABOUT_CSS = r"""
.about-top{display:grid;grid-template-columns:1fr 230px;gap:28px;align-items:center;margin:0 0 22px}
.about-top img{width:100%;height:auto;aspect-ratio:686/720;object-fit:cover;border-radius:16px}
.about-lead{font-size:1.05rem;color:var(--sub)}
.about-cta{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}
.article.rich a.btn{color:#fff;text-decoration:none;margin-top:0}
.about-contacts{font-size:.92rem;color:var(--sub)}
@media(max-width:640px){.about-top{grid-template-columns:1fr}.about-top img{max-width:230px;order:-1}}
"""

UI = {
    'uk': dict(lang='uk', loc='uk_UA', catalog='Моносорти', blends='Бленди', blog='Блог', blogTitle='Блог ZRN', buy='Обрати вагу і замовити',
               g='г', about='Про цей сорт', specs='Характеристики', region='Регіон', alt_h='Висота вирощування', alt_u='м над рівнем моря',
               variety='Різновид', process='Обробка', roast='Обсмаження', comp='Склад', brew='Як заварювати', notes='Смак',
               taste_h='Смак', taste_note='Оцінка обсмажувальника за шкалою від 1 до 5.',
               acid='Кислотність', sweet='Солодкість', bitter='Гіркота', body='Тіло', light='світле', dark='темне',
               origin_h='Походження та обробка', ship_h='Доставка та гарантія', aboutPosts='Читайте про цей сорт', buyCoffee='Купити каву', landList='Сорти в підбірці', landGuide='Читайте докладніше', landFaq='Питання й відповіді', landMore='Інші підбірки', similar='Спробуйте також', allc='Усі сорти',
               from_='від ', more='Читайте також', toShop='До каталогу', read='Читати',
               fresh='Обсмажуємо після замовлення, доставка по Україні', foot='Мікроростерня ZRN · Обсмажуємо після замовлення',
               mail='Написати на пошту', craft='Craft Micro Roastery', h1='Кава ', tTitle=' — свіжообсмажена кава | ZRN Coffee',
               pre='', postSuf=' | Блог ZRN Coffee', home='Головна', altcode='RU', per100='/ 100 г',
               brewNote='Це стартові рецепти — підлаштуйте їх під свій смак: гірчить → грубіший помел, кисло → дрібніший.',
               blogDesc='Статті про каву від мікроростерні ZRN: помел, свіжість, зберігання та заварювання.',
               blogIdx='Блог ZRN — про каву, помел і свіжість | ZRN Coffee', author='Руслан Зеленський',
               offer='Публічна оферта', privacy='Політика конфіденційності'),
    'ru': dict(lang='ru', loc='ru_RU', catalog='Моносорты', blends='Бленды', blog='Блог', blogTitle='Блог ZRN', buy='Выбрать вес и заказать',
               g='г', about='Об этом сорте', specs='Характеристики', region='Регион', alt_h='Высота выращивания', alt_u='м над уровнем моря',
               variety='Разновидность', process='Обработка', roast='Обжарка', comp='Состав', brew='Как заваривать', notes='Вкус',
               taste_h='Вкус', taste_note='Оценка обжарщика по шкале от 1 до 5.',
               acid='Кислотность', sweet='Сладость', bitter='Горечь', body='Тело', light='светлая', dark='тёмная',
               origin_h='Происхождение и обработка', ship_h='Доставка и гарантия', aboutPosts='Читайте про этот сорт', buyCoffee='Купить кофе', landList='Сорта в подборке', landGuide='Читайте подробнее', landFaq='Вопросы и ответы', landMore='Другие подборки', similar='Попробуйте также', allc='Все сорта',
               from_='от ', more='Читайте также', toShop='В каталог', read='Читать',
               fresh='Обжариваем после заказа, доставка по Украине', foot='Микрообжарочная ZRN · Обжариваем после заказа',
               mail='Написать на почту', craft='Craft Micro Roastery', h1='Кофе ', tTitle=' — свежеобжаренный кофе | ZRN Coffee',
               pre='/ru', postSuf=' | Блог ZRN Coffee', home='Главная', altcode='UA', per100='/ 100 г',
               brewNote='Это стартовые рецепты — подстройте их под свой вкус: горчит → грубее помол, кисло → мельче.',
               blogDesc='Статьи о кофе от микрообжарочной ZRN: помол, свежесть, хранение и заваривание.',
               blogIdx='Блог ZRN — о кофе, помоле и свежести | ZRN Coffee', author='Руслан Зеленский',
               offer='Публичная оферта (укр.)', privacy='Политика конфиденциальности (укр.)'),
}



REV = {
    'uk': dict(title='Залишити відгук про каву | ZRN Coffee', desc='Розкажіть, як вам кава ZRN — відгук допоможе іншим обрати свій сорт.',
               h1='Ваш відгук про каву', lead='Розкажіть, як вам смакує кава ZRN. Це допомагає іншим обрати свій сорт, а нам — ставати кращими. Займе хвилину.',
               rating='Ваша оцінка*', rating_err='Поставте оцінку від 1 до 5.', product='Яку каву пробували', product_any='— не вказувати —',
               text='Ваш відгук*', text_ph='Який смак, аромат, як заварювали, що сподобалось…', text_err='Напишіть, будь ласка, хоча б кілька слів (від 10 символів).',
               name='Ваше ім’я*', name_ph='Як вас підписати на сайті', name_err='Вкажіть ім’я (можна лише ім’я).',
               order='Номер замовлення', order_hint='Він є в повідомленні про замовлення — так відгук буде позначено як перевірену покупку. Необов’язково.',
               consent='Погоджуюсь на публікацію мого відгуку та імені на сайті. <a href="/privacy/" target="_blank" rel="noopener">Політика конфіденційності</a>',
               consent_err='Підтвердіть згоду на публікацію відгуку.', submit='Надіслати відгук', sending='Надсилаємо…',
               ok_h='Дякуємо за відгук!', ok_p='Ми обов’язково його прочитаємо. Після перевірки відгук може з’явитися на сайті.', ok_btn='До каталогу',
               fail='Не вдалося надіслати відгук. Спробуйте ще раз або напишіть нам у Telegram: '),
    'ru': dict(title='Оставить отзыв о кофе | ZRN Coffee', desc='Расскажите, как вам кофе ZRN — отзыв поможет другим выбрать свой сорт.',
               h1='Ваш отзыв о кофе', lead='Расскажите, как вам вкус кофе ZRN. Это помогает другим выбрать свой сорт, а нам — становиться лучше. Займёт минуту.',
               rating='Ваша оценка*', rating_err='Поставьте оценку от 1 до 5.', product='Какой кофе пробовали', product_any='— не указывать —',
               text='Ваш отзыв*', text_ph='Какой вкус, аромат, как заваривали, что понравилось…', text_err='Напишите, пожалуйста, хотя бы несколько слов (от 10 символов).',
               name='Ваше имя*', name_ph='Как вас подписать на сайте', name_err='Укажите имя (можно только имя).',
               order='Номер заказа', order_hint='Он есть в сообщении о заказе — так отзыв будет отмечен как проверенная покупка. Необязательно.',
               consent='Согласен на публикацию моего отзыва и имени на сайте. <a href="/privacy/" target="_blank" rel="noopener">Политика конфиденциальности (укр.)</a>',
               consent_err='Подтвердите согласие на публикацию отзыва.', submit='Отправить отзыв', sending='Отправляем…',
               ok_h='Спасибо за отзыв!', ok_p='Мы обязательно его прочитаем. После проверки отзыв может появиться на сайте.', ok_btn='В каталог',
               fail='Не удалось отправить отзыв. Попробуйте ещё раз или напишите нам в Telegram: '),
}

NF = {
    'uk': dict(h='Сторінку не знайдено', p='Схоже, такої адреси немає: її могли змінити або видалити. Перейдіть до каталогу — там уся свіжообсмажена кава.',
               cat='До каталогу', blog='Блог', home='На головну'),
    'ru': dict(h='Страница не найдена', p='Похоже, такого адреса нет: его могли изменить или удалить. Перейдите в каталог — там весь свежеобжаренный кофе.',
               cat='В каталог', blog='Блог', home='На главную'),
}

REVIEW_HTML = """<nav class="crumbs" aria-label="breadcrumb"><a href="@@HOME@@">ZRN Coffee</a> › <span>@@H1@@</span></nav>
<h1>@@H1@@</h1>
<p class="lead">@@LEAD@@</p>
<form id="revForm" class="rev-form" novalidate>
  <fieldset class="rv-f"><legend>@@RATING@@</legend><div class="stars">@@STARS@@</div></fieldset>
  <div class="rv-f"><label for="revProduct">@@PRODUCT@@</label><select id="revProduct">@@OPTS@@</select></div>
  <div class="rv-f"><label for="revText">@@TEXT@@</label><textarea id="revText" rows="5" maxlength="2000" placeholder="@@TEXT_PH@@"></textarea></div>
  <div class="rv-f"><label for="revName">@@NAME@@</label><input type="text" id="revName" maxlength="80" autocomplete="given-name" placeholder="@@NAME_PH@@"></div>
  <div class="rv-f"><label for="revOrder">@@ORDER@@</label><input type="text" id="revOrder" maxlength="40" autocomplete="off" placeholder="ZRN-000000-000"><small>@@ORDER_HINT@@</small></div>
  <label class="rv-check" for="revConsent"><input type="checkbox" id="revConsent"><span>@@CONSENT@@</span></label>
  <div class="rv-hp" aria-hidden="true"><input type="checkbox" id="revBot" tabindex="-1" autocomplete="off"></div>
  <p id="revErr" class="rv-err" role="alert" hidden></p>
  <button type="submit" class="btn" id="revBtn">@@SUBMIT@@</button>
</form>
<div id="revThanks" class="rev-thanks" hidden>
  <h2>@@OK_H@@</h2>
  <p>@@OK_P@@</p>
  <p><a class="btn" href="@@HOME@@#catalog">@@OK_BTN@@</a></p>
</div>
<script>
(function(){
  var C = @@CFG@@;
  var f = document.getElementById('revForm'), err = document.getElementById('revErr'), btn = document.getElementById('revBtn');
  var q = new URLSearchParams(location.search);
  var o = (q.get('o') || '').replace(/[^A-Za-z0-9\\-]/g, '').slice(0, 40);
  if (o) document.getElementById('revOrder').value = o;
  var pid = q.get('p'); if (pid) document.getElementById('revProduct').value = pid;
  var lg = document.querySelector('.lang'); if (lg && location.search) lg.href += location.search;
  function fail(m){ err.textContent = m; err.hidden = false; }
  f.addEventListener('submit', function(e){
    e.preventDefault(); err.hidden = true;
    if (document.getElementById('revBot').checked) return;
    var rt = f.querySelector('input[name=rating]:checked');
    var text = document.getElementById('revText').value.trim();
    var name = document.getElementById('revName').value.trim();
    var sel = document.getElementById('revProduct'), prod = sel.value ? sel.options[sel.selectedIndex].getAttribute('data-name') : '';
    var order = document.getElementById('revOrder').value.trim();
    if (!rt) return fail(C.err.rating_err);
    if (text.length < 10) return fail(C.err.text_err);
    if (name.length < 2) return fail(C.err.name_err);
    if (!document.getElementById('revConsent').checked) return fail(C.err.consent_err);
    btn.disabled = true; btn.textContent = C.err.sending;
    var rating = Number(rt.value);
    var w3 = fetch('https://api.web3forms.com/submit', {method:'POST', headers:{'Content-Type':'application/json','Accept':'application/json'},
      body: JSON.stringify({access_key:C.key, subject:'Новий відгук ' + rating + '/5 — ZRN Coffee', from_name:'ZRN Coffee — відгуки',
        name:name, rating:rating + '/5', product:prod || '—', order_number:order || '—', review:text, lang:C.lang,
        message:'Новий відгук ' + rating + '/5\\nСорт: ' + (prod || '—') + '\\nІм’я: ' + name + '\\nЗамовлення: ' + (order || '—') + '\\n\\n' + text, botcheck:false})})
      .then(function(r){return r.json();}).then(function(r){return !!(r && r.success);}).catch(function(){return false;});
    var sh = !C.sheet ? Promise.resolve(false) : fetch(C.sheet, {method:'POST', headers:{'Content-Type':'text/plain;charset=utf-8'},
      body: JSON.stringify({kind:'review', name:name, rating:rating, product:prod, text:text, orderNumber:order, lang:C.lang, consent:true})})
      .then(function(r){return r.json();}).then(function(r){return !!(r && r.ok);}).catch(function(){return false;});
    Promise.all([w3, sh]).then(function(r){
      btn.disabled = false; btn.textContent = C.err.submit;
      if (r[0] || r[1]) { f.hidden = true; document.getElementById('revThanks').hidden = false; window.scrollTo(0, 0); }
      else fail(C.err.fail + C.tg);
    });
  });
})();
</script>
"""

PAGE_404 = """<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>404 — ZRN Coffee</title>
<meta name="robots" content="noindex">
<meta name="theme-color" content="#f3ead9">
@@ICONS@@
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,340;9..144,500;9..144,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/pages.css">
</head>
<body>
<header class="site-head"><div class="wrap hd-in"><a class="hd-logo" href="/" aria-label="ZRN Craft Micro Roastery"><b>ZRN</b><span>Craft Micro Roastery</span></a></div></header>
<main class="wrap nf-wrap">
<div class="nf-code" aria-hidden="true">404</div>
@@BLOCKS@@</main>
<script>
(function(){
  var l = 'uk';
  try { var q = new URLSearchParams(location.search).get('lang'); l = (q === 'ru' || q === 'uk') ? q : (localStorage.getItem('zrn_language') || (/^\\/ru(\\/|$)/.test(location.pathname) ? 'ru' : 'uk')); } catch (e) {}
  if (l !== 'ru') l = 'uk';
  document.documentElement.lang = l;
  document.querySelectorAll('.nf').forEach(function(s){ s.hidden = s.getAttribute('data-l') !== l; });
})();
</script>
</body>
</html>
"""

# Короткі адреси для соцмереж: zrncoffee.com.ua/ig → головна + запам'ятане джерело заказу
SHORT = {'ig': 'instagram', 'tg': 'telegram', 'viber': 'viber', 'qr': 'qr', 'fb': 'facebook',
         'tt': 'tiktok', 'yt': 'youtube', 'x': 'x (twitter)'}

SHORT_HTML = '''<!DOCTYPE html>
<html lang="uk"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZRN Coffee</title>@@META@@<meta name="robots" content="noindex, follow"><link rel="canonical" href="@@URL@@/">
<script>
(function(){var to='/';try{
  var q=new URLSearchParams(location.search).get('to');
  if(q&&q.charAt(0)==='/'&&q.charAt(1)!=='/'&&q.length<120)to=q;
  localStorage.setItem('zrn_attr',JSON.stringify({s:@@SRC@@,l:to.split('?')[0],t:Date.now()}));
}catch(e){}
location.replace(to);})();
</script>
<meta http-equiv="refresh" content="1;url=/">
<style>body{margin:0;display:grid;place-items:center;min-height:100vh;background:#f3ead9;font:16px system-ui,sans-serif;color:#1f1912}a{color:#1f1912}</style>
</head><body><p><a href="/">ZRN Coffee →</a></p></body></html>
'''


ST = {
    'uk': dict(
        title='Статус замовлення | ZRN Coffee', desc='Дізнайтесь, на якому етапі ваше замовлення: обсмажування, пакування, доставка.',
        h1='Статус замовлення', lead='Введіть номер замовлення та останні 4 цифри телефону, який вказували в замовленні.',
        order='Номер замовлення', order_ph='ZRN-261022-001', last4='Останні 4 цифри телефону', last4_ph='1234',
        btn='Дізнатись статус', loading='Шукаємо…', refresh='Оновити', again='Інше замовлення', forget='Не ваш пристрій? Очистити збережене',
        err_fmt='Перевірте номер замовлення та 4 цифри телефону.',
        err_nf='Не знайшли замовлення. Перевірте номер і останні 4 цифри телефону — вони мають збігатися з тими, що в замовленні.',
        err_lock='Забагато невдалих спроб. Спробуйте за 15 хвилин або напишіть нам.',
        err_net='Не вдалося отримати статус. Спробуйте ще раз за хвилину або напишіть нам у Telegram: ',
        ordered='Замовлення від', steps=['Прийнято', 'Обсмажуємо', 'Пакуємо', 'Відправлено', 'Отримано'],
        cancelled='Замовлення скасовано', returned='Посилку повернено відправнику',
        track_created='Передано до відправлення', track_transit='Посилка в дорозі', track_arrived='Посилка прибула — можна забирати',
        track_received='Посилку отримано', track_returning='Посилка повертається відправнику',
        at='Відділення', eta='Очікувана доставка', pay_h='Оплата',
        pay=dict(cod='При отриманні (накладений платіж)', wait='Очікуємо оплату. Реквізити надішлемо після підтвердження замовлення.',
                 paid='Оплачено', codpaid='Оплачено при отриманні', refused='Посилку не забрали', refund='Кошти повернено'),
        del_h='Доставка', ttn_np='ТТН Нової Пошти', ttn_ukr='Трек-номер Укрпошти', copy='Копіювати', copied='Скопійовано', track_link='Відстежити на сайті перевізника',
        items_h='Склад замовлення', total='Разом', note_h='Повідомлення від нас', help='Є питання?', tg='Написати в Telegram',
        auto='Статус доставки оновлюється автоматично.'),
    'ru': dict(
        title='Статус заказа | ZRN Coffee', desc='Узнайте, на каком этапе ваш заказ: обжарка, упаковка, доставка.',
        h1='Статус заказа', lead='Введите номер заказа и последние 4 цифры телефона, который указывали в заказе.',
        order='Номер заказа', order_ph='ZRN-261022-001', last4='Последние 4 цифры телефона', last4_ph='1234',
        btn='Узнать статус', loading='Ищем…', refresh='Обновить', again='Другой заказ', forget='Не ваше устройство? Очистить сохранённое',
        err_fmt='Проверьте номер заказа и 4 цифры телефона.',
        err_nf='Не нашли заказ. Проверьте номер и последние 4 цифры телефона — они должны совпадать с указанными в заказе.',
        err_lock='Слишком много неудачных попыток. Попробуйте через 15 минут или напишите нам.',
        err_net='Не удалось получить статус. Попробуйте ещё раз через минуту или напишите нам в Telegram: ',
        ordered='Заказ от', steps=['Принят', 'Обжарка', 'Упаковка', 'Отправлен', 'Получен'],
        cancelled='Заказ отменён', returned='Посылка возвращена отправителю',
        track_created='Передано к отправке', track_transit='Посылка в пути', track_arrived='Посылка прибыла — можно забирать',
        track_received='Посылка получена', track_returning='Посылка возвращается отправителю',
        at='Отделение', eta='Ожидаемая доставка', pay_h='Оплата',
        pay=dict(cod='При получении (наложенный платёж)', wait='Ожидаем оплату. Реквизиты отправим после подтверждения заказа.',
                 paid='Оплачено', codpaid='Оплачено при получении', refused='Посылку не забрали', refund='Средства возвращены'),
        del_h='Доставка', ttn_np='ТТН Новой Почты', ttn_ukr='Трек-номер Укрпочты', copy='Копировать', copied='Скопировано', track_link='Отследить на сайте перевозчика',
        items_h='Состав заказа', total='Итого', note_h='Сообщение от нас', help='Есть вопросы?', tg='Написать в Telegram',
        auto='Статус доставки обновляется автоматически.'),
}

SB = {
 'uk': dict(
  title='Моя підписка | Клуб ZRN', desc='Керування підпискою Клубу ZRN: пауза, пропуск, зміна сорту.',
  h1='Моя підписка', lead='Введіть номер підписки та останні 4 цифри телефону, який вказували у заявці.',
  id='Номер підписки', id_ph='SUB-0001', last4='Останні 4 цифри телефону', last4_ph='1234', btn='Відкрити', loading='Шукаємо…',
  forget='Не ваш пристрій? Очистити збережене',
  err_fmt='Перевірте номер підписки та 4 цифри телефону.', err_nf='Не знайшли підписку. Перевірте номер і останні 4 цифри телефону.',
  err_lock='Забагато невдалих спроб. Спробуйте за 15 хвилин або напишіть нам.', err_net='Не вдалося з’єднатися. Спробуйте ще раз або напишіть нам: ',
  err_locked='Відправка вже в роботі — тут змінити не вийде. Напишіть нам, і ми щось придумаємо.', err_act='Не вдалося виконати дію. Спробуйте ще раз або напишіть нам.',
  st_new='Заявку отримано', st_new_p='Ми зв’яжемося з вами, підтвердимо умови та призначимо першу відправку. Поки нічого не оплачується.',
  st_act='Активна', st_pause='На паузі', st_cancel='Скасована', st_cancel_p='Підписку скасовано. Дякуємо, що були з нами. Двері завжди відчинені — оформити нову можна будь-коли.',
  plan_h='Ваш план', type='Тип', fmt='Формат', level='Рівень', sort='Сорт', freq='Періодичність', grind='Помел', club_h='Статус у клубі', ships='Відправок',
  freq_t={'10': 'Кожні 10 днів', '14': 'Кожні 2 тижні', '30': 'Щомісяця'},
  next_h='Наступна відправка', next_none='Дату призначимо після підтвердження.', next_sort='Сорт цієї відправки', next_sort_none='роастмайстер обере сам', skipped='Цю відправку пропущено за вашим проханням.',
  pause_until='Пауза до', locked_note='До обсмажки менше ніж {lead} дні — зміни вже не приймаємо тут. Напишіть нам.',
  a_skip='Пропустити наступну відправку', a_unskip='Не пропускати наступну відправку', a_pause='Поставити на паузу', a_pause_date='Пауза до (необов’язково)', a_resume='Відновити підписку',
  a_addr_h='Змінити відділення або адресу', a_addr_now='Зараз', a_addr_city='Місто', a_addr_branch='Відділення / поштомат / адреса', a_addr_save='Зберегти адресу', a_addr_note='Якщо відправка ще не пішла, оновимо адресу і в поточному замовленні.', ok_addr='Готово: адресу збережено.', del_np='Нова Пошта', del_ukr='Укрпошта',
  a_sort='Змінити сорт', a_sort_save='Зберегти сорт', a_comm_h='Як нам з вами спілкуватися', a_req_h='Особливий ритм, інший формат, окрема пропозиція', a_req_ph='Напишіть, що вам потрібно — відповімо особисто', a_req_btn='Надіслати',
  a_cancel='Скасувати підписку', a_cancel_sure='Точно скасувати? Натисніть ще раз', a_cancel_note='Без пояснень і без утримання.',
  comm={'Звичайна': 'Звичайно', 'Більше близькості': 'Хочу більше близькості', 'Менше повідомлень': 'Хочу менше повідомлень'},
  ok_skip='Готово: наступну відправку пропустимо.', ok_unskip='Готово: відправку повернуто в план.', ok_pause='Готово: підписка на паузі.', ok_resume='Готово: підписку відновлено.',
  ok_sort='Готово: сорт змінено.', ok_comm='Збережено.', ok_req='Дякуємо! Ми відповімо особисто.', ok_cancel='Підписку скасовано.',
  demo='Демо-режим: так клієнт бачить свою сторінку. Нічого не зберігається і нікуди не надсилається.', refresh='Оновити', again='Інша підписка', tg='Написати в Telegram', join='Оформити підписку', pay_h='Оплата',
  pay_t='За 1–2 дні до обсмажки надішлемо суму до сплати. Після підтвердження оплати обсмажуємо й відправляємо.'),
 'ru': dict(
  title='Моя подписка | Клуб ZRN', desc='Управление подпиской Клуба ZRN: пауза, пропуск, смена сорта.',
  h1='Моя подписка', lead='Введите номер подписки и последние 4 цифры телефона, который указывали в заявке.',
  id='Номер подписки', id_ph='SUB-0001', last4='Последние 4 цифры телефона', last4_ph='1234', btn='Открыть', loading='Ищем…',
  forget='Не ваше устройство? Очистить сохранённое',
  err_fmt='Проверьте номер подписки и 4 цифры телефона.', err_nf='Не нашли подписку. Проверьте номер и последние 4 цифры телефона.',
  err_lock='Слишком много неудачных попыток. Попробуйте через 15 минут или напишите нам.', err_net='Не удалось соединиться. Попробуйте ещё раз или напишите нам: ',
  err_locked='Отправка уже в работе — здесь изменить не получится. Напишите нам, и мы что-нибудь придумаем.', err_act='Не удалось выполнить действие. Попробуйте ещё раз или напишите нам.',
  st_new='Заявка получена', st_new_p='Мы свяжемся с вами, подтвердим условия и назначим первую отправку. Пока ничего не оплачивается.',
  st_act='Активна', st_pause='На паузе', st_cancel='Отменена', st_cancel_p='Подписка отменена. Спасибо, что были с нами. Двери всегда открыты — оформить новую можно в любой момент.',
  plan_h='Ваш план', type='Тип', fmt='Формат', level='Уровень', sort='Сорт', freq='Периодичность', grind='Помол', club_h='Статус в клубе', ships='Отправок',
  freq_t={'10': 'Каждые 10 дней', '14': 'Каждые 2 недели', '30': 'Каждый месяц'},
  next_h='Следующая отправка', next_none='Дату назначим после подтверждения.', next_sort='Сорт этой отправки', next_sort_none='роастмастер выберет сам', skipped='Эта отправка пропущена по вашей просьбе.',
  pause_until='Пауза до', locked_note='До обжарки меньше {lead} дней — изменения здесь уже не принимаем. Напишите нам.',
  a_skip='Пропустить следующую отправку', a_unskip='Не пропускать следующую отправку', a_pause='Поставить на паузу', a_pause_date='Пауза до (необязательно)', a_resume='Возобновить подписку',
  a_addr_h='Изменить отделение или адрес', a_addr_now='Сейчас', a_addr_city='Город', a_addr_branch='Отделение / почтомат / адрес', a_addr_save='Сохранить адрес', a_addr_note='Если отправка ещё не ушла, обновим адрес и в текущем заказе.', ok_addr='Готово: адрес сохранён.', del_np='Новая Почта', del_ukr='Укрпочта',
  a_sort='Сменить сорт', a_sort_save='Сохранить сорт', a_comm_h='Как нам с вами общаться', a_req_h='Особый ритм, другой формат, отдельное предложение', a_req_ph='Напишите, что вам нужно — ответим лично', a_req_btn='Отправить',
  a_cancel='Отменить подписку', a_cancel_sure='Точно отменить? Нажмите ещё раз', a_cancel_note='Без объяснений и без удержания.',
  comm={'Звичайна': 'Как обычно', 'Більше близькості': 'Хочу больше близости', 'Менше повідомлень': 'Хочу меньше сообщений'},
  ok_skip='Готово: следующую отправку пропустим.', ok_unskip='Готово: отправка возвращена в план.', ok_pause='Готово: подписка на паузе.', ok_resume='Готово: подписка возобновлена.',
  ok_sort='Готово: сорт изменён.', ok_comm='Сохранено.', ok_req='Спасибо! Мы ответим лично.', ok_cancel='Подписка отменена.',
  demo='Демо-режим: так клиент видит свою страницу. Ничего не сохраняется и никуда не отправляется.', refresh='Обновить', again='Другая подписка', tg='Написать в Telegram', join='Оформить подписку', pay_h='Оплата',
  pay_t='За 1–2 дня до обжарки пришлём сумму к оплате. После подтверждения оплаты обжариваем и отправляем.'),
}

SUB_HTML = """<nav class="crumbs" aria-label="breadcrumb"><a href="@@HOME@@">ZRN Coffee</a> › <span>@@H1@@</span></nav>
<h1>@@H1@@</h1>
<p class="lead" id="sbLead">@@LEAD@@</p>
<form id="sbForm" class="st-form" novalidate>
  <div class="rv-f"><label for="sbId">@@ID@@</label><input type="text" id="sbId" autocapitalize="characters" autocomplete="off" spellcheck="false" maxlength="16" placeholder="@@ID_PH@@"></div>
  <div class="rv-f"><label for="sbLast4">@@LAST4@@</label><input type="text" id="sbLast4" inputmode="numeric" autocomplete="off" maxlength="4" placeholder="@@LAST4_PH@@"></div>
  <p id="sbErr" class="rv-err" role="alert" hidden></p>
  <button type="submit" class="btn" id="sbBtn">@@BTN@@</button>
  <p class="st-forget"><a href="#" id="sbForget" hidden>@@FORGET@@</a></p>
</form>
<section id="sbRes" class="st-res" aria-live="polite" hidden></section>
<noscript><p>Для керування підпискою потрібен JavaScript. Напишіть нам: <a href="@@TG@@">Telegram</a></p></noscript>
<script>
(function(){
  var C = @@CFG@@, T = C.t;
  var $ = function(id){ return document.getElementById(id); };
  var form = $('sbForm'), err = $('sbErr'), btn = $('sbBtn'), res = $('sbRes'), forget = $('sbForget');
  var HINT = 'zrn_sub_hint', cur = null, flash = '', cancelArmed = false, demo = false;
  function el(tag, cls, txt){ var e = document.createElement(tag); if (cls) e.className = cls; if (txt !== undefined && txt !== null) e.textContent = txt; return e; }
  function readHint(){ try { var h = JSON.parse(localStorage.getItem(HINT)); return (h && h.s && h.p) ? h : null; } catch (e) { return null; } }
  function fail(m){ err.textContent = m; err.hidden = false; }
  function dmy(s){ var m = /^(\\d{4})-(\\d{2})-(\\d{2})/.exec(s || ''); return m ? m[3] + '.' + m[2] + '.' + m[1] : (s || ''); }
  function money(v){ return Number(v).toLocaleString(C.lang === 'ru' ? 'ru-RU' : 'uk-UA') + ' ₴'; }
  function row(box, k, v){ if (v === '' || v === null || v === undefined) return; var p = el('p'); p.appendChild(el('span', 'sb-k', k + ': ')); p.appendChild(el('b', '', v)); box.appendChild(p); }
  var DEMO = { id: 'SUB-0000', status: 'Активна', type: 'My Choice', weight: 500, format: 'Home', level: '—', sort: C.products[0] || '', grind: 'Зернова', freq: 14,
               next: '', nextSort: '', skip: '', pauseUntil: '', comm: 'Звичайна', club: 'Новачок клубу', count: 2, locked: false, lead: 3,
               delivery: 'Нова Пошта', city: 'Київ', branch: 'Відділення №15' };
  (function(){ var d = new Date(); d.setDate(d.getDate() + 9); DEMO.next = d.toISOString().slice(0, 10); })();
  function demoCall(p, cb){
    var v = p.value || '';
    if (p.action === 'skip') DEMO.skip = DEMO.skip ? '' : 'Так';
    if (p.action === 'pause') { DEMO.status = 'Пауза'; DEMO.pauseUntil = v; }
    if (p.action === 'resume') { DEMO.status = 'Активна'; DEMO.pauseUntil = ''; }
    if (p.action === 'sort') DEMO.sort = v;
    if (p.action === 'comm') DEMO.comm = v;
    if (p.action === 'cancel') DEMO.status = 'Скасована';
    if (p.action === 'address') { DEMO.delivery = p.delivery || DEMO.delivery; DEMO.city = p.city; DEMO.branch = p.branch; }
    setTimeout(function(){ cb({ ok: true, found: true, sub: JSON.parse(JSON.stringify(DEMO)) }); }, 150);
  }
  function call(payload, cb){
    if (demo) return demoCall(payload, cb);
    var b = { kind: payload.kind, id: cur.id, last4: cur.last4 };
    for (var k in payload) if (k !== 'kind') b[k] = payload[k];
    fetch(C.sheet, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify(b) })
      .then(function(r){ return r.json(); }).then(cb).catch(function(){ cb(null); });
  }
  function act(action, value, okMsg, extra){
    flash = '';
    var pl = { kind: 'sub_action', action: action, value: value || '' };
    if (extra) for (var xk in extra) pl[xk] = extra[xk];
    call(pl, function(d){
      if (d && d.ok && d.found && d.sub) { cur.sub = d.sub; flash = okMsg; cancelArmed = false; render(); }
      else { flash = '!' + ((d && d.error === 'locked') ? T.err_locked : T.err_act); render(); }
    });
  }
  function render(){
    var s = cur.sub; res.textContent = '';
    var card = el('div', 'st-card');
    if (demo) card.appendChild(el('div', 'st-banner', T.demo));
    var head = el('div', 'st-head');
    head.appendChild(el('div', 'st-num', s.id));
    var stTxt = { 'Нова заявка': T.st_new, 'Активна': T.st_act, 'Пауза': T.st_pause, 'Скасована': T.st_cancel }[s.status] || s.status;
    head.appendChild(el('div', 'st-date', stTxt));
    card.appendChild(head);
    if (flash) card.appendChild(el('div', flash.charAt(0) === '!' ? 'st-banner st-bad' : 'st-banner', flash.replace(/^!/, '')));
    if (s.status === 'Нова заявка') { card.appendChild(el('div', 'st-banner', T.st_new_p)); }
    if (s.status === 'Скасована') { card.appendChild(el('div', 'st-banner st-bad', T.st_cancel_p)); }
    var g = el('div', 'st-grid');
    var plan = el('div', 'st-box'); plan.appendChild(el('h3', '', T.plan_h));
    row(plan, T.type, s.type === "Roaster's Choice" ? 'Roaster’s Choice' : 'My Choice');
    row(plan, T.fmt, s.format + ' · ' + s.weight + ' г');
    if (s.type === 'My Choice') row(plan, T.sort, s.sort); else row(plan, T.level, s.level);
    row(plan, T.freq, T.freq_t[String(s.freq)] || s.freq);
    row(plan, T.grind, s.grind);
    g.appendChild(plan);
    var nx = el('div', 'st-box'); nx.appendChild(el('h3', '', T.next_h));
    if (s.status === 'Пауза') { nx.appendChild(el('p', '', T.st_pause + (s.pauseUntil ? ' · ' + T.pause_until + ' ' + dmy(s.pauseUntil) : ''))); }
    else if (s.status === 'Скасована') { nx.appendChild(el('p', '', '—')); }
    else if (s.next) {
      nx.appendChild(el('p', '', dmy(s.next)));
      if (s.skip) nx.appendChild(el('p', 'sb-sub', T.skipped));
      else row(nx, T.next_sort, s.type === 'My Choice' ? s.sort : (s.nextSort || T.next_sort_none));
    } else nx.appendChild(el('p', '', T.next_none));
    if (s.club) row(nx, T.club_h, s.club);
    if (s.count) row(nx, T.ships, String(s.count));
    g.appendChild(nx);
    card.appendChild(g);
    var pb = el('div', 'st-box'); pb.appendChild(el('h3', '', T.pay_h)); pb.appendChild(el('p', '', T.pay_t)); card.appendChild(pb);

    var live = s.status === 'Активна' || s.status === 'Пауза';
    if (live) {
      var acts = el('div', 'st-act sb-act');
      if (s.locked && s.status === 'Активна') card.appendChild(el('p', 'st-auto', T.locked_note.replace('{lead}', s.lead)));
      if (s.status === 'Активна') {
        var sk = el('button', 'btn ghost', s.skip ? T.a_unskip : T.a_skip); sk.type = 'button'; sk.disabled = !!(s.locked && !s.skip);
        sk.onclick = function(){ act('skip', '', s.skip ? T.ok_unskip : T.ok_skip); }; acts.appendChild(sk);
        var pw = el('div', 'sb-pause');
        var di = el('input'); di.type = 'date'; di.id = 'sbPauseDate'; di.setAttribute('aria-label', T.a_pause_date);
        var pl = el('label', '', T.a_pause_date); pl.setAttribute('for', 'sbPauseDate');
        var pb2 = el('button', 'btn ghost', T.a_pause); pb2.type = 'button';
        pb2.onclick = function(){ act('pause', di.value, T.ok_pause); };
        pw.appendChild(pl); pw.appendChild(di); pw.appendChild(pb2); card.appendChild(acts); card.appendChild(pw);
      } else {
        var rs = el('button', 'btn', T.a_resume); rs.type = 'button'; rs.onclick = function(){ act('resume', '', T.ok_resume); }; acts.appendChild(rs); card.appendChild(acts);
      }
      if (s.type === 'My Choice' && s.status === 'Активна' && C.products.length) {
        var sb = el('div', 'st-box sb-blk'); sb.appendChild(el('h3', '', T.a_sort));
        var sel = el('select', 'sb-sel'); C.products.forEach(function(n){ var o = el('option', '', n); o.value = n; if (n === s.sort) o.selected = true; sel.appendChild(o); });
        var sv = el('button', 'btn ghost', T.a_sort_save); sv.type = 'button'; sv.disabled = !!s.locked;
        sv.onclick = function(){ act('sort', sel.value, T.ok_sort); };
        sb.appendChild(sel); sb.appendChild(sv); card.appendChild(sb);
      }
      var ab = el('div', 'st-box sb-blk'); ab.appendChild(el('h3', '', T.a_addr_h));
      ab.appendChild(el('p', 'sb-sub', T.a_addr_now + ': ' + [s.delivery, s.city, s.branch].filter(Boolean).join(', ')));
      var dsel = el('select', 'sb-sel');
      [['Нова Пошта', T.del_np], ['Укрпошта', T.del_ukr]].forEach(function(x){ var o = el('option', '', x[1]); o.value = x[0]; if (x[0] === s.delivery) o.selected = true; dsel.appendChild(o); });
      var ci = el('input', 'sb-in'); ci.type = 'text'; ci.placeholder = T.a_addr_city; ci.value = s.city || ''; ci.maxLength = 120; ci.setAttribute('aria-label', T.a_addr_city);
      var bi = el('input', 'sb-in'); bi.type = 'text'; bi.placeholder = T.a_addr_branch; bi.value = s.branch || ''; bi.maxLength = 200; bi.setAttribute('aria-label', T.a_addr_branch);
      var asv = el('button', 'btn ghost', T.a_addr_save); asv.type = 'button';
      asv.onclick = function(){ if (ci.value.trim().length < 2 || !bi.value.trim()) return; act('address', '', T.ok_addr, { delivery: dsel.value, city: ci.value.trim(), branch: bi.value.trim() }); };
      ab.appendChild(dsel); ab.appendChild(ci); ab.appendChild(bi); ab.appendChild(asv); ab.appendChild(el('p', 'sb-sub', T.a_addr_note)); card.appendChild(ab);
      var cb = el('div', 'st-box sb-blk'); cb.appendChild(el('h3', '', T.a_comm_h));
      Object.keys(T.comm).forEach(function(k){
        var lb = el('label', 'sb-radio'); var r = el('input'); r.type = 'radio'; r.name = 'sbComm'; r.value = k; r.checked = (s.comm || 'Звичайна') === k;
        r.onchange = function(){ act('comm', k, T.ok_comm); };
        lb.appendChild(r); lb.appendChild(el('span', '', ' ' + T.comm[k])); cb.appendChild(lb);
      });
      card.appendChild(cb);
      var rb = el('div', 'st-box sb-blk'); rb.appendChild(el('h3', '', T.a_req_h));
      var ta = el('textarea'); ta.rows = 3; ta.maxLength = 280; ta.placeholder = T.a_req_ph; ta.className = 'sb-ta';
      var rq = el('button', 'btn ghost', T.a_req_btn); rq.type = 'button';
      rq.onclick = function(){ if (ta.value.trim().length >= 3) act('request', ta.value.trim(), T.ok_req); };
      rb.appendChild(ta); rb.appendChild(rq); card.appendChild(rb);
      var cc = el('div', 'sb-cancel');
      var cn = el('button', 'sb-cancel-btn', cancelArmed ? T.a_cancel_sure : T.a_cancel); cn.type = 'button';
      cn.onclick = function(){ if (!cancelArmed) { cancelArmed = true; render(); } else act('cancel', '', T.ok_cancel); };
      cc.appendChild(cn); cc.appendChild(el('span', 'sb-sub', ' ' + T.a_cancel_note)); card.appendChild(cc);
    }
    var bot = el('div', 'st-act');
    var rf = el('button', 'btn ghost', T.refresh); rf.type = 'button'; rf.onclick = function(){ lookup(cur.id, cur.last4); };
    var ag = el('button', 'btn ghost', T.again); ag.type = 'button';
    ag.onclick = function(){ res.hidden = true; form.hidden = false; $('sbLead').hidden = false; $('sbId').value = ''; $('sbLast4').value = ''; $('sbId').focus(); };
    var tg = el('a', 'btn ghost', T.tg); tg.href = C.tg; tg.rel = 'noopener';
    bot.appendChild(rf); bot.appendChild(ag); bot.appendChild(tg); card.appendChild(bot);
    res.appendChild(card); res.hidden = false; form.hidden = true; $('sbLead').hidden = true;
    window.scrollTo(0, 0);
  }
  function lookup(id, last4){
    err.hidden = true; btn.disabled = true; btn.textContent = T.loading;
    cur = { id: id, last4: last4 };
    call({ kind: 'sub_status' }, function(d){
      btn.disabled = false; btn.textContent = T.btn;
      if (d && d.ok && d.found) {
        cur.sub = d.sub; cur.id = d.sub.id;
        try { localStorage.setItem(HINT, JSON.stringify({ s: d.sub.id, p: last4 })); } catch (e) {}
        flash = ''; render();
      } else if (d && d.ok) { form.hidden = false; res.hidden = true; $('sbLead').hidden = false; fail(d.locked ? T.err_lock : T.err_nf); }
      else { form.hidden = false; res.hidden = true; $('sbLead').hidden = false; fail(T.err_net + C.tgText); }
    });
  }
  form.addEventListener('submit', function(e){
    e.preventDefault();
    var i = $('sbId').value.trim().toUpperCase(), p = $('sbLast4').value.replace(/\\D/g, '');
    if (i.length < 4 || p.length !== 4) return fail(T.err_fmt);
    lookup(i, p);
  });
  $('sbLast4').addEventListener('input', function(){ this.value = this.value.replace(/\\D/g, '').slice(0, 4); });
  forget.addEventListener('click', function(e){ e.preventDefault(); try { localStorage.removeItem(HINT); } catch (x) {} forget.hidden = true; $('sbId').value = ''; $('sbLast4').value = ''; });
  var lg = document.querySelector('.lang'); if (lg && location.search) lg.href += location.search;
  if (new URLSearchParams(location.search).has('demo')) { demo = true; cur = { id: DEMO.id, last4: '0000', sub: JSON.parse(JSON.stringify(DEMO)) }; form.hidden = true; render(); return; }
  var q = new URLSearchParams(location.search).get('s'); q = q ? q.replace(/[^A-Za-z0-9\\-]/g, '').slice(0, 16).toUpperCase() : '';
  var h = readHint(); if (h) forget.hidden = false;
  if (q) $('sbId').value = q;
  if (h && (!q || q === String(h.s).toUpperCase())) { $('sbId').value = h.s; $('sbLast4').value = h.p; lookup(h.s, h.p); }
  else if (q) $('sbLast4').focus();
})();
</script>
"""

SB_CSS = """
.sb-k{color:var(--sub)}
.sb-sub{color:var(--sub);font-size:.84rem}
.sb-act{margin-top:16px}
.sb-pause{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:12px 0}
.sb-pause label{font-size:.84rem;color:var(--sub);width:100%}
.sb-pause input[type=date],.sb-sel,.sb-ta{padding:10px;border:1px solid var(--line);border-radius:8px;font:inherit;background:#fff;color:var(--ink)}
.sb-blk{margin-top:14px}
.sb-blk .btn{margin-top:8px}
.sb-sel{width:100%}
.sb-in{width:100%;margin-top:8px;padding:10px;border:1px solid var(--line);border-radius:8px;font:inherit;background:#fff;color:var(--ink)}
.sb-ta{width:100%;resize:vertical}
.sb-radio{display:block;padding:6px 0;cursor:pointer}
.sb-cancel{margin:22px 0 4px}
.sb-cancel-btn{background:none;border:0;color:var(--sub);text-decoration:underline;cursor:pointer;font:inherit;padding:0}
.sb-act .btn:disabled,.sb-blk .btn:disabled{opacity:.5;cursor:not-allowed}
.sb-act .btn,.sb-blk .btn,.sb-pause .btn{border:1px solid var(--line);cursor:pointer;font:inherit}
"""

STATUS_HTML = """<nav class="crumbs" aria-label="breadcrumb"><a href="@@HOME@@">ZRN Coffee</a> › <span>@@H1@@</span></nav>
<h1>@@H1@@</h1>
<p class="lead" id="stLead">@@LEAD@@</p>
<form id="stForm" class="st-form" novalidate>
  <div class="rv-f"><label for="stOrder">@@ORDER@@</label><input type="text" id="stOrder" inputmode="text" autocapitalize="characters" autocomplete="off" spellcheck="false" maxlength="24" placeholder="@@ORDER_PH@@"></div>
  <div class="rv-f"><label for="stLast4">@@LAST4@@</label><input type="text" id="stLast4" inputmode="numeric" autocomplete="off" maxlength="4" pattern="[0-9]{4}" placeholder="@@LAST4_PH@@"></div>
  <p id="stErr" class="rv-err" role="alert" hidden></p>
  <button type="submit" class="btn" id="stBtn">@@BTN@@</button>
  <p class="st-forget"><a href="#" id="stForget" hidden>@@FORGET@@</a></p>
</form>
<section id="stRes" class="st-res" aria-live="polite" hidden></section>
<noscript><p>Для перегляду статусу потрібен JavaScript. Напишіть нам: <a href="@@TG@@">Telegram</a></p></noscript>
<script>
(function(){
  var C = @@CFG@@, T = C.t;
  var $ = function(id){ return document.getElementById(id); };
  var form = $('stForm'), err = $('stErr'), btn = $('stBtn'), res = $('stRes'), forget = $('stForget');
  var HINT = 'zrn_status_hint';
  function el(tag, cls, txt){ var e = document.createElement(tag); if (cls) e.className = cls; if (txt !== undefined && txt !== null) e.textContent = txt; return e; }
  function readHint(){ try { var h = JSON.parse(localStorage.getItem(HINT)); return (h && h.o && h.p) ? h : null; } catch (e) { return null; } }
  function fail(m){ err.textContent = m; err.hidden = false; }
  function money(v){ return (isNaN(Number(v)) ? v : Number(v).toLocaleString(C.lang === 'ru' ? 'ru-RU' : 'uk-UA')) + ' ₴'; }
  function dateOnly(s){ return String(s || '').split(' ')[0]; }
  function etaFmt(s){ var m = /^(\\d{2})-(\\d{2})-(\\d{4})/.exec(s || ''); return m ? m[1] + '.' + m[2] + '.' + m[3] : (s || ''); }

  function render(d, order, last4){
    res.textContent = '';
    var tr = d.tracking, stage = d.status.stage;
    if (tr) {
      if (tr.stage === 'received') stage = 4;
      else if (tr.stage === 'returning') stage = -2;
      else if ((tr.stage === 'transit' || tr.stage === 'arrived' || tr.stage === 'created') && (stage === null || stage < 3)) stage = 3;
    }
    var card = el('div', 'st-card');
    var head = el('div', 'st-head');
    head.appendChild(el('div', 'st-num', d.number));
    head.appendChild(el('div', 'st-date', T.ordered + ' ' + dateOnly(d.date)));
    card.appendChild(head);

    if (stage === -1 || stage === -2) {
      card.appendChild(el('div', 'st-banner st-bad', stage === -1 ? T.cancelled : T.returned));
    } else if (stage === null) {
      card.appendChild(el('div', 'st-banner', d.status.raw));
    } else {
      var ol = el('ol', 'st-tl');
      T.steps.forEach(function(label, i){
        var li = el('li', i < stage ? 'done' : (i === stage ? 'cur' : ''));
        li.appendChild(el('span', 'st-dot', i < stage ? '✓' : String(i + 1)));
        li.appendChild(el('span', 'st-lb', label));
        ol.appendChild(li);
      });
      card.appendChild(ol);
    }
    if (tr && tr.stage !== 'notfound') {
      var tm = { created: T.track_created, transit: T.track_transit, arrived: T.track_arrived, received: T.track_received, returning: T.track_returning }[tr.stage];
      if (tm) {
        var b = el('div', 'st-track'); b.appendChild(el('b', '', tm));
        var sub = [];
        if (tr.stage === 'arrived' && tr.where) sub.push(tr.where);
        if ((tr.stage === 'transit' || tr.stage === 'created') && tr.eta) sub.push(T.eta + ': ' + etaFmt(tr.eta));
        if (sub.length) b.appendChild(el('div', 'st-sub', sub.join(' · ')));
        card.appendChild(b);
      }
    }
    if (d.note) { var n = el('div', 'st-note'); n.appendChild(el('b', '', T.note_h)); n.appendChild(el('div', '', d.note)); card.appendChild(n); }

    var g = el('div', 'st-grid');
    var pay = el('div', 'st-box'); pay.appendChild(el('h3', '', T.pay_h)); pay.appendChild(el('p', '', T.pay[d.pay] || '')); g.appendChild(pay);
    var dl = el('div', 'st-box'); dl.appendChild(el('h3', '', T.del_h));
    dl.appendChild(el('p', '', [d.delivery.label, d.delivery.city, d.delivery.branch].filter(Boolean).join(', ')));
    if (d.ttn) {
      var row = el('p', 'st-ttn'); row.appendChild(el('span', '', (d.delivery.carrier === 'ukr' ? T.ttn_ukr : T.ttn_np) + ': '));
      var code = el('b', '', d.ttn); row.appendChild(code);
      var cp = el('button', 'st-copy', T.copy); cp.type = 'button';
      cp.onclick = function(){ try { navigator.clipboard.writeText(d.ttn); cp.textContent = T.copied; setTimeout(function(){ cp.textContent = T.copy; }, 1500); } catch (e) {} };
      row.appendChild(cp); dl.appendChild(row);
      var url = d.delivery.carrier === 'ukr' ? 'https://track.ukrposhta.ua/tracking_UA.html?barcode=' + encodeURIComponent(d.ttn)
              : (d.delivery.carrier === 'np' ? 'https://novaposhta.ua/tracking/?cargo_number=' + encodeURIComponent(d.ttn) : '');
      if (url) { var a = el('a', 'st-link', T.track_link + ' →'); a.href = url; a.target = '_blank'; a.rel = 'noopener'; dl.appendChild(a); }
    }
    g.appendChild(dl);
    card.appendChild(g);

    var it = el('div', 'st-box st-items'); it.appendChild(el('h3', '', T.items_h));
    var ul = el('ul'); d.items.forEach(function(x){ ul.appendChild(el('li', '', x)); }); it.appendChild(ul);
    it.appendChild(el('p', 'st-total', T.total + ': ' + money(d.total)));
    card.appendChild(it);
    if (d.ttn && d.delivery.carrier === 'np') card.appendChild(el('p', 'st-auto', T.auto));

    var act = el('div', 'st-act');
    var rf = el('button', 'btn', T.refresh); rf.type = 'button'; rf.onclick = function(){ lookup(order, last4, true); };
    var ag = el('button', 'btn ghost', T.again); ag.type = 'button';
    ag.onclick = function(){ res.hidden = true; form.hidden = false; $('stLead').hidden = false; $('stOrder').value = ''; $('stLast4').value = ''; $('stOrder').focus(); };
    var tg = el('a', 'btn ghost', T.tg); tg.href = C.tg; tg.rel = 'noopener';
    act.appendChild(rf); act.appendChild(ag); act.appendChild(tg);
    card.appendChild(act);
    res.appendChild(card);
    res.hidden = false; form.hidden = true; $('stLead').hidden = true;
    window.scrollTo(0, 0);
  }

  function lookup(order, last4, keep){
    err.hidden = true;
    btn.disabled = true; btn.textContent = T.loading;
    fetch(C.sheet, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify({ kind: 'status', order: order, last4: last4 }) })
      .then(function(r){ return r.json(); })
      .then(function(d){
        btn.disabled = false; btn.textContent = T.btn;
        if (d && d.ok && d.found) {
          try { localStorage.setItem(HINT, JSON.stringify({ o: d.number, p: last4 })); } catch (e) {}
          render(d, order, last4);
        } else if (d && d.ok) { form.hidden = false; res.hidden = true; $('stLead').hidden = false; fail(d.locked ? T.err_lock : T.err_nf); }
        else throw new Error('bad');
      })
      .catch(function(){ btn.disabled = false; btn.textContent = T.btn; form.hidden = false; res.hidden = true; fail(T.err_net + C.tgText); });
  }

  form.addEventListener('submit', function(e){
    e.preventDefault();
    var o = $('stOrder').value.trim(), p = $('stLast4').value.replace(/\\D/g, '');
    if (o.length < 8 || p.length !== 4) return fail(T.err_fmt);
    lookup(o, p);
  });
  $('stLast4').addEventListener('input', function(){ this.value = this.value.replace(/\\D/g, '').slice(0, 4); });
  forget.addEventListener('click', function(e){ e.preventDefault(); try { localStorage.removeItem(HINT); } catch (x) {} forget.hidden = true; $('stOrder').value = ''; $('stLast4').value = ''; });

  var lg = document.querySelector('.lang'); if (lg && location.search) lg.href += location.search;
  var q = new URLSearchParams(location.search).get('o');
  q = q ? q.replace(/[^A-Za-z0-9\\-]/g, '').slice(0, 24) : '';
  var h = readHint();
  if (h) forget.hidden = false;
  if (q) $('stOrder').value = q;
  if (h && (!q || q.toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ZRN/, '') === String(h.o).toUpperCase().replace(/[^A-Z0-9]/g, '').replace(/^ZRN/, ''))) {
    $('stOrder').value = h.o; $('stLast4').value = h.p; lookup(h.o, h.p);   // той самий пристрій, що й замовлення — одразу показуємо статус
  } else if (q) { $('stLast4').focus(); }
})();
</script>
"""


def gal_html(p, lang):
    """Слайдер фото сорту (перше фото + gallery); без gallery — звичайне фото."""
    alt = p['alt']
    first = f'<img class="p-img" src="{vimg(p["img"])}" alt="{E(alt)}" width="600" height="600" fetchpriority="high">'
    gl = p.get('gallery') or []
    if not gl:
        return first
    word = 'фото' if lang == 'uk' else 'фото'
    slides = ''.join(f'<img class="p-img" src="{vimg(g)}" alt="{E(alt)} — {word} {i + 2}" width="600" height="600" loading="lazy">' for i, g in enumerate(gl))
    n = len(gl) + 1
    dots = ''.join(f'<button type="button" class="gal-dot{" on" if i == 0 else ""}" aria-label="{i + 1}/{n}"></button>' for i in range(n))
    return (f'<div class="gal" data-gal><div class="gal-track">{first}{slides}</div>'
            f'<button type="button" class="gal-nav gal-prev" aria-label="←">‹</button><button type="button" class="gal-nav gal-next" aria-label="→">›</button>'
            f'<div class="gal-dots">{dots}</div></div>')

BLOG_CSS = r"""
/* ===== блог: розширені статті ===== */
.article.rich{max-width:760px}
.article.rich h1{font-size:clamp(1.7rem,4.5vw,2.4rem);margin:6px 0 10px}
.article.rich h2{font-size:1.45rem;margin:34px 0 12px;scroll-margin-top:84px}
.article.rich p,.article.rich li{color:var(--ink);font-size:1.02rem;line-height:1.72}
.article.rich p{margin-bottom:14px}
.article.rich ul,.article.rich ol{margin:0 0 16px 22px}
.article.rich li{margin-bottom:6px}
.article.rich a{color:var(--gold-soft);text-underline-offset:3px}
.byline{font-size:.85rem;color:var(--sub)!important;margin-bottom:18px!important}
.cover,.article figure{margin:0 0 22px}
.article figure img,.cover img{width:100%;height:auto;aspect-ratio:3/2;object-fit:cover;border-radius:12px;display:block;background:var(--bg2)}
.article figcaption{font-size:.82rem;color:var(--sub);margin-top:6px}
.tldr{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--gold);border-radius:10px;padding:14px 16px;margin:0 0 22px}
.tldr b{display:block;font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:var(--gold-soft);margin-bottom:4px}
.tldr p{margin:0!important}
.toc{background:rgba(169,121,47,.07);border-radius:10px;padding:14px 18px;margin:0 0 26px}
.toc b{display:block;font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:var(--gold-soft);margin-bottom:6px}
.toc ol{margin:0 0 0 18px!important}.toc li{font-size:.95rem!important;margin-bottom:3px!important}
.tbl{overflow-x:auto;margin:0 0 20px;-webkit-overflow-scrolling:touch}
.tbl table{border-collapse:collapse;width:100%;min-width:480px;font-size:.92rem}
.tbl th,.tbl td{border:1px solid var(--line);padding:9px 11px;text-align:left;vertical-align:top}
.tbl th{background:var(--card);font-weight:600}
.buy-box{margin:36px 0;padding:20px;background:var(--card);border:1px solid var(--line);border-radius:14px}
.buy-box h2{margin-top:0!important}
.pcards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-bottom:16px}
.pcard{display:flex;flex-direction:column;gap:4px;text-decoration:none!important;color:var(--ink)!important;background:var(--bg);border:1px solid var(--line);border-radius:12px;padding:10px}
.pcard img{width:100%;height:auto;aspect-ratio:1/1;object-fit:cover;border-radius:8px}
.pcard b{font-family:'Fraunces',Georgia,serif;font-weight:500;font-size:1.02rem}
.pcard span{font-size:.8rem;color:var(--sub)}
.pcard em{font-style:normal;font-weight:600;color:var(--gold-soft);font-size:.9rem}
.faq details{border-bottom:1px solid var(--line);padding:12px 0}
.faq summary{cursor:pointer;font-weight:600;list-style:none;padding-right:24px;position:relative}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:'+';position:absolute;right:2px;top:0;font-size:1.3rem;line-height:1;color:var(--gold)}
.faq details[open] summary::after{content:'−'}
.faq details p{margin:8px 0 0!important}
.author{display:flex;gap:16px;align-items:flex-start;margin:38px 0 10px;padding:18px;border:1px solid var(--line);border-radius:14px;background:var(--card)}
.author img{width:72px;height:auto;aspect-ratio:1/1;object-fit:cover;border-radius:50%;flex:0 0 auto}
.author b{display:block;font-family:'Fraunces',Georgia,serif;font-weight:500;font-size:1.1rem}
.author b a{color:inherit;text-decoration:none;border-bottom:1px solid var(--line)}
.author small{display:block;color:var(--gold-soft);margin-bottom:6px}
.author p{font-size:.9rem!important;margin:0 0 6px!important;color:var(--sub)!important}
.post img{width:100%;height:auto;aspect-ratio:3/2;object-fit:cover;border-radius:8px;margin-bottom:4px}
@media(max-width:520px){.author{flex-direction:column}.article.rich h2{font-size:1.3rem}}
"""

LAND_CSS = r"""
/* підбірки /kupyty-kavu/… */
.land-intro{max-width:70ch}
.lcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px;margin:6px 0 10px}
.lcard{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.lcard img{display:block;width:100%;height:auto;aspect-ratio:1/1;object-fit:cover;background:var(--dark)}
.lc-b{display:flex;flex-direction:column;gap:6px;padding:12px 14px 14px;flex:1}
.lc-b h3{font-size:1.1rem}
.lc-b h3 a{color:var(--ink);text-decoration:none}
.lc-b h3 a:hover{color:var(--gold)}
.lc-n{margin:0!important;font-size:.88rem;line-height:1.4;color:var(--sub)}
.lc-p{margin:0!important;font-weight:600;color:var(--gold-soft)!important}
.lc-b .btn{margin-top:auto;min-height:44px;padding:0 14px;font-size:.92rem;text-align:center}
.lc-img{display:block}
@media(max-width:560px){.lcards{grid-template-columns:1fr;gap:12px}.lcard{flex-direction:row}.lc-img{flex:0 0 132px;display:flex;align-items:center;background:var(--dark)}.lcard img{width:132px;height:132px;aspect-ratio:1/1;min-height:0}.lc-b{padding:10px 12px}.lc-b h3{font-size:1rem}}
.land-faq h3{font-size:1.05rem;margin:18px 0 6px}
.land-faq h3:first-of-type{margin-top:0}
a.chip{color:var(--ink);text-decoration:none}
a.chip:hover{border-color:var(--gold)}
"""

GAL_CSS = """
.gal{position:relative;min-width:0}
.gal-track{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;-webkit-overflow-scrolling:touch;border-radius:12px;overscroll-behavior-x:contain}
.gal-track::-webkit-scrollbar{display:none}
.gal-track>img{flex:0 0 100%;height:auto;scroll-snap-align:center;scroll-snap-stop:always;width:100%;aspect-ratio:1/1;object-fit:cover;border-radius:12px;display:block;background:#211a11}
.gal-nav{position:absolute;top:50%;transform:translateY(-50%);width:34px;height:34px;border-radius:50%;border:0;background:rgba(255,255,255,.88);color:#211a11;font-size:1.3rem;line-height:1;cursor:pointer;box-shadow:0 1px 6px rgba(0,0,0,.3);z-index:2}
.gal-prev{left:6px}.gal-next{right:6px}
.gal-nav[disabled]{opacity:.35;cursor:default}
.gal-dots{display:flex;justify-content:center;gap:7px;margin-top:8px}
.gal-dot{width:8px;height:8px;border-radius:50%;border:0;padding:0;background:rgba(150,120,70,.35);cursor:pointer}
.gal-dot.on{background:var(--accent,#a9792f);transform:scale(1.25)}
@media(hover:none){.gal-nav{display:none}}
"""

GAL_JS = """(function(){function init(g){if(g._i)return;g._i=1;var t=g.querySelector('.gal-track'),d=g.querySelectorAll('.gal-dot'),pv=g.querySelector('.gal-prev'),nx=g.querySelector('.gal-next'),n=d.length;
function cur(){return Math.round(t.scrollLeft/(t.clientWidth||1))}
function go(i){i=Math.max(0,Math.min(n-1,i));t.scrollTo({left:i*t.clientWidth,behavior:'smooth'})}
function upd(){var i=Math.min(n-1,Math.max(0,cur()));d.forEach(function(x,k){x.classList.toggle('on',k===i)});if(pv)pv.disabled=i===0;if(nx)nx.disabled=i===n-1}
t.addEventListener('scroll',function(){clearTimeout(g._s);g._s=setTimeout(upd,40)},{passive:true});
pv&&pv.addEventListener('click',function(){go(cur()-1)});nx&&nx.addEventListener('click',function(){go(cur()+1)});
d.forEach(function(x,k){x.addEventListener('click',function(){go(k)})});
t.tabIndex=0;t.addEventListener('keydown',function(e){if(e.key==='ArrowRight')go(cur()+1);else if(e.key==='ArrowLeft')go(cur()-1)});upd()}
window.zrnGalInit=function(r){(r||document).querySelectorAll('[data-gal]').forEach(init)};zrnGalInit()})();"""


class Site:
    def __init__(self, cat, index_src):
        self.cat = cat
        self.url = cat['site']['url'].rstrip('/')
        self.cat_site = cat['site']
        self.tg = cat['site']['telegram']
        self.email = cat['site']['email']
        self.phones = cat['site'].get('phones', [])
        self.insta = cat['site'].get('instagram', '')
        self.city = cat['site'].get('city', {})
        self.prods = cat['products']
        self.posts = cat['posts']
        self.ui_txt = ui_texts(index_src)
        self.index_src = index_src
        m = re.search(r"WEB3FORMS_KEY = '([^']*)'", index_src)
        self.w3key = m.group(1) if m else ''
        m = re.search(r"ORDER_SHEET_URL = '([^']*)'", index_src)
        self.sheet_url = m.group(1) if m else ''
        self.out = {}
        self.clusters, self.order = self.load_clusters(self.posts)
        self.title_log = []      # (кінд, id, мова, довжина без суфікса, довжина title, title) — для звіту в кінці збірки
        self.related_log = {}    # id статті -> список id пов'язаних (для звіту)
        self.landings = self.load_landings()    # підбірки /kupyty-kavu/… з content/landings.json
        self.land_sel = {}                      # slug -> [id сортів] (для звіту про дублі й sitemap)

    # --- кластери для «Читайте також»
    @staticmethod
    def load_clusters(posts=None):
        """content/clusters.json -> ({літера: {name, hub, articles}}, {адреса: номер у плані}). Немає файлу — порожньо (працює як раніше)."""
        if not os.path.exists(CLUSTERS_FILE):
            return {}, {}
        try:
            raw = json.load(open(CLUSTERS_FILE, encoding='utf-8'))
        except json.JSONDecodeError as e:
            fail(f'content/clusters.json: некоректний JSON — рядок {e.lineno}, позиція {e.colno}: {e.msg}')
        clusters = {k: v for k, v in raw.items() if not k.startswith('_') and isinstance(v, dict)}
        for k, v in clusters.items():
            if not v.get('hub') or not isinstance(v.get('articles', []), list):
                fail(f'content/clusters.json: кластер "{k}" має містити "hub" і список "articles"')
        # автоматично: поле "clusters": ["C","E"] у JSON статті додає її до цих кластерів (правити clusters.json не потрібно)
        for a in sorted(posts or [], key=lambda x: (x.get('published', ''), x['id'])):
            for k in a.get('clusters', []):
                if k not in clusters:
                    sys.stderr.write(f'Увага: {a["id"]}: кластера "{k}" немає в clusters.json — пропущено\n')
                    continue
                c = clusters[k]
                if a['id'] != c['hub'] and a['id'] not in c['articles']:
                    c['articles'] = list(c['articles']) + [a['id']]
        return clusters, raw.get('_order', {})

    def related_posts(self, a, limit=4):
        """Пов'язані статті для «Читайте також». Детерміновано.
        Нова стаття: 0) її власне поле "related" (по порядку); 1) хаби її кластерів (не більше двох), якщо вона сама не хаб;
        2) інші статті зі спільними кластерами: більше спільних кластерів — раніше, потім ближчий номер у плані;
        3) якщо вийшло менше 3 — найсвіжіші. Усього до limit. Старі статті з catalog.json — як раніше (перші 3 за датою)."""
        others = [y for y in self.posts if y['id'] != a['id']]
        if not a.get('_new'):
            return others[:3]
        by_id = {y['id']: y for y in others}
        out = []

        def add(pid):
            if pid in by_id and pid != a['id'] and pid not in [y['id'] for y in out] and len(out) < limit:
                out.append(by_id[pid])
        for pid in a.get('related', []):
            add(pid)
        mine = [k for k, c in self.clusters.items() if a['id'] == c['hub'] or a['id'] in c.get('articles', [])]
        hubs = [self.clusters[k]['hub'] for k in mine if self.clusters[k]['hub'] != a['id']]
        for pid in hubs[:2]:
            add(pid)
        num = self.order.get(a['id'], 0)
        pool = []
        for y in others:
            shared = sum(1 for k in mine if y['id'] == self.clusters[k]['hub'] or y['id'] in self.clusters[k].get('articles', []))
            if shared:
                pool.append((-shared, abs(self.order.get(y['id'], 10 ** 6) - num), self.order.get(y['id'], 10 ** 6), y['id']))
        for _, _, _, pid in sorted(pool):
            add(pid)
        for y in others:                      # others уже відсортовані за published (нові — раніше)
            if len(out) >= 3:
                break
            add(y['id'])
        self.related_log[a['id']] = [y['id'] for y in out]
        return out

    # --- підбірки /kupyty-kavu/…
    @staticmethod
    def load_landings():
        """content/landings.json -> список підбірок. Немає файлу — підбірок немає (сайт збирається як раніше)."""
        if not os.path.exists(LANDINGS_FILE):
            return []
        try:
            raw = json.load(open(LANDINGS_FILE, encoding='utf-8'))
        except json.JSONDecodeError as e:
            fail(f'content/landings.json: некоректний JSON — рядок {e.lineno}, позиція {e.colno}: {e.msg}')
        pages = raw.get('pages') if isinstance(raw, dict) else None
        if not isinstance(pages, list):
            fail('content/landings.json: очікується {"pages": [ ... ]}')
        seen = set()
        for i, pg in enumerate(pages, 1):
            slug = pg.get('slug')
            if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9-]*', slug):
                fail(f'content/landings.json: підбірка №{i}: "slug" — латиниця, цифри, дефіс (порожній = головна підбірка)')
            if slug in seen:
                fail(f'content/landings.json: slug "{slug}" повторюється')
            seen.add(slug)
            f = pg.get('filter')
            if not isinstance(f, dict) or len(f) != 1 or next(iter(f)) not in ('all', 'type', 'brew'):
                fail(f'content/landings.json: "{slug}": filter має бути {{"all":true}}, {{"type":"mono"|"blend"}} або {{"brew":"…"}}')
            for k in ('title', 'description', 'h1', 'intro', 'faq'):
                v = pg.get(k)
                if not isinstance(v, dict) or not all(v.get(lg) for lg in LANGS):
                    fail(f'content/landings.json: "{slug}": поле "{k}" має містити uk і ru')
        return pages

    def land_url(self, lang, slug=''):
        return f"{self.url}{UI[lang]['pre']}/{LAND_BASE}/" + (f'{slug}/' if slug else '')

    def land_for_type(self, typ):
        for pg in self.landings:
            if pg['filter'] == {'type': typ}:
                return pg
        return None

    def land_products(self, pg):
        return land_select(self.cat, pg)

    @staticmethod
    def fill(txt):
        return txt.replace('{free}', str(SETTINGS['freeShip']))

    # --- адреси
    def p_url(self, lang, pid): return f"{self.url}{UI[lang]['pre']}/coffee/{pid}/"
    def b_url(self, lang, bid): return f"{self.url}{UI[lang]['pre']}/blog/{bid}/"
    def blog_idx(self, lang): return f"{self.url}{UI[lang]['pre']}/blog/"
    def main(self, lang): return self.url + '/' if lang == 'uk' else self.url + '/ru/'

    @staticmethod
    def short(s, n):
        s = ' '.join(s.split())
        if len(s) <= n:
            return s
        return s[:n].rsplit(' ', 1)[0].rstrip(',;:—-') + '…'

    def similar(self, p):
        a = p['taste']

        def dist(q):
            b = q['taste']
            return sum((a[k] - b[k]) ** 2 for k in ('acid', 'sweet', 'bitter', 'body'))
        return sorted([q for q in self.prods if q['id'] != p['id']], key=dist)[:3]

    def process_text(self, p, lang):
        w = bool(re.search('washed', p['processing'], re.I))
        n = bool(re.search('natural', p['processing'], re.I))
        key = 'both' if (w and n) else 'natural' if n else 'washed' if w else None
        return self.cat['processInfo'][key][lang] if key else ''

    # --- каркас
    def head(self, lang, title, desc, canonical, alts, og_type, image, ld, robots='index, follow, max-image-preview:large'):
        u = UI[lang]
        alt_tags = ''.join(f'<link rel="alternate" hreflang="{k}" href="{v}">\n' for k, v in alts.items())
        ld_tags = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False).replace("</", "<\\/")}</script>\n' for x in ld)
        other = 'ru_RU' if lang == 'uk' else 'uk_UA'
        return f'''<!DOCTYPE html>
<html lang="{u['lang']}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="robots" content="{robots}">
<meta name="theme-color" content="#f3ead9">
<link rel="canonical" href="{canonical}">
{alt_tags}<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="{u['loc']}">
<meta property="og:locale:alternate" content="{other}">
<meta property="og:site_name" content="ZRN Coffee">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{image}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{E(title)}">
<meta name="twitter:description" content="{E(desc)}">
<meta name="twitter:image" content="{image}">
{ICONS}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,340;9..144,500;9..144,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/pages.css">
{ld_tags}</head>
<body>
'''

    def header(self, lang, alt_href):
        u = UI[lang]
        home = '/' if lang == 'uk' else '/ru/'
        calc_link = (f'\n      <a href="{u["pre"]}/calculator/">{CW.CPAGE[lang]["bread"]}</a>' if CW else '')
        club_link = f'\n      <a href="{home}#club">Клуб</a>' if SETTINGS['sub']['on'] else ''
        return f'''<header class="site-head">
  <div class="wrap hd-in">
    <a class="hd-logo" href="{home}" aria-label="ZRN Craft Micro Roastery"><b>ZRN</b><span>{u['craft']}</span></a>
    <nav aria-label="{u['home']}">
      <a href="{home}#catalog">{u['catalog']}</a>
      <a href="{home}#blends">{u['blends']}</a>{club_link}
      <a href="{u['pre']}/blog/">{u['blog']}</a>{calc_link}
    </nav>
    <a class="lang" href="{alt_href}" hreflang="{'ru' if lang == 'uk' else 'uk'}">{u['altcode']}</a>
  </div>
</header>
<main class="wrap">
'''

    def footer(self, lang):
        u = UI[lang]
        home = '/' if lang == 'uk' else '/ru/'
        calc_link = (f'\n      <a href="{u["pre"]}/calculator/">{CW.CPAGE[lang]["bread"]}</a>' if CW else '')
        def fmt(ph):
            d = re.sub(r'\D', '', ph)
            return f'+{d[:2]} {d[2:5]} {d[5:8]} {d[8:10]} {d[10:12]}' if len(d) == 12 else ph
        phones_html = ' '.join(f'<a href="tel:{ph}">{fmt(ph)}</a>' for ph in self.phones)
        city_html = f'<div class="foot-city">{"м." if lang == "uk" else "г."} {self.city.get(lang, "")}{" · відправляємо по всій Україні" if lang == "uk" else " · отправляем по всей Украине"}</div>' if self.city.get(lang) else ''
        buy_link = (f'<a href="{self.land_url(lang).replace(self.url, "")}">{u["buyCoffee"]}</a>\n      ' if self.landings else '')
        sub_foot = (f'<a href="{u["pre"]}/subscription/">{"Моя підписка" if lang == "uk" else "Моя подписка"}</a>') if SETTINGS['sub']['on'] else ''
        return f'''</main>
<footer class="site-foot">
  <div class="wrap">
    <div class="foot-brand"><b>ZRN</b> {u['foot']}</div>
    {city_html}
    <div class="foot-city">ZRN Coffee · zrncoffee.com.ua</div>
    <div class="foot-links">
      <a href="{home}">ZRN Coffee</a>
      {buy_link}<a href="{u['pre']}/blog/">{u['blog']}</a> <a href="{u['pre']}/about/">{ABOUT[lang]['link']}</a>{calc_link}
      <a href="{self.tg}" rel="noopener">Telegram</a>
      {f'<a href="{self.insta}" rel="noopener me">Instagram</a>' if self.insta else ''}
      <a href="mailto:{self.email}">{u['mail']}</a>
      {phones_html}
      <a href="/oferta/">{u['offer']}</a>
      <a href="/privacy/">{u['privacy']}</a>
      <a href="{u['pre']}/status/">{'Статус замовлення' if lang == 'uk' else 'Статус заказа'}</a>
      {sub_foot}
      <a href="#" data-cookie-settings>{'Налаштування cookie' if lang == 'uk' else 'Настройки cookie'}</a>
    </div>
    <div class="foot-social" aria-label="{'ZRN Coffee у соцмережах' if lang == 'uk' else 'ZRN Coffee в соцсетях'}">{''.join(f'<a href="{h}" target="_blank" rel="noopener me" aria-label="{nm}" title="{nm}">{ic}</a>' for h, nm, ic in SOCIAL)}</div>
  </div>
</footer>
</body>
</html>
'''

    @staticmethod
    def crumbs(items):
        return {'@context': 'https://schema.org', '@type': 'BreadcrumbList',
                'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': url} for i, (n, url) in enumerate(items)]}

    def write(self, path, content):
        self.out[path] = content

    # --- сорти
    def product_pages(self):
        # shipFee (грн) — необов'язкове число в catalog.json → site; без нього shippingRate не виводимо
        ship_fee = self.cat_site.get('shipFee')
        if isinstance(ship_fee, bool) or not isinstance(ship_fee, (int, float)) or ship_fee < 0:
            if ship_fee is not None:
                print('Увага: site.shipFee має бути числом ≥ 0 — ігнорую', file=sys.stderr)
            ship_fee = None
        if ship_fee is None:
            print('Увага: shipFee не задано — shippingRate пропущено', file=sys.stderr)
        for lang in LANGS:
            u = UI[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            ut = self.ui_txt[lang]
            for p in self.prods:
                name = p['name']
                notes = p['notes'][lang]
                ctry = COUNTRY.get(p['id'], {}).get(lang)
                if ctry:    # «Кава Колумбія в зернах: Colombia Supremo | ZRN Coffee»
                    grain = ' в зернах' if lang == 'uk' else ' в зёрнах'
                    base = next((b for b in (f"{u['h1']}{ctry}{grain}: {name}", f"{u['h1']}{ctry}: {name}") if len(b + ' | ZRN Coffee') <= TITLE_MAX),
                                f"{u['h1']}{name}")
                    title = fit_title(base, (' | ZRN Coffee',) if base != f"{u['h1']}{name}" else PRODUCT_SUFFIXES[lang])
                    desc = self.short(f"{u['h1']}{ctry}{grain} — {name}: {notes}. {p['region'][lang]}. {u['fresh']}. {p['w1']} {u['g']} — {p['price1']} ₴.", 158)
                else:
                    base = f"{u['h1']}{name}"
                    title = fit_title(base, PRODUCT_SUFFIXES[lang])
                    desc = self.short(f"{u['h1']}{name}: {notes}. {p['region'][lang]}. {u['fresh']}. {p['w1']} {u['g']} — {p['price1']} ₴.", 158)
                self.title_log.append(('сорт', p['id'], lang, len(base), len(title), title))
                img = f"{self.url}/{p['img']}"
                canonical = self.p_url(lang, p['id'])
                alts = {'uk': self.p_url('uk', p['id']), 'ru': self.p_url('ru', p['id']), 'x-default': self.p_url('uk', p['id'])}
                shop = '/' if lang == 'uk' else '/ru/'
                buy_href = ('/?buy=' if lang == 'uk' else '/ru/?buy=') + p['id']
                sect = 'blends' if p['type'] == 'blend' else 'catalog'
                def ship_details():
                    base = {'@type': 'OfferShippingDetails',
                            'shippingDestination': {'@type': 'DefinedRegion', 'addressCountry': 'UA'},
                            'deliveryTime': {'@type': 'ShippingDeliveryTime',
                                             'handlingTime': {'@type': 'QuantitativeValue', 'minValue': 0, 'maxValue': 1, 'unitCode': 'DAY'},
                                             'transitTime': {'@type': 'QuantitativeValue', 'minValue': 1, 'maxValue': 3, 'unitCode': 'DAY'}}}
                    if ship_fee is None:
                        return base
                    free = SETTINGS['freeShip']
                    paid = dict(base, shippingRate={'@type': 'MonetaryAmount', 'value': ship_fee, 'currency': 'UAH'},
                                shippingConditions={'@type': 'ShippingConditions',
                                                    'orderValue': {'@type': 'MonetaryAmount', 'maxValue': free - 1, 'currency': 'UAH'}})
                    freeship = dict(base, shippingRate={'@type': 'MonetaryAmount', 'value': 0, 'currency': 'UAH'},
                                    shippingConditions={'@type': 'ShippingConditions',
                                                        'orderValue': {'@type': 'MonetaryAmount', 'minValue': free, 'currency': 'UAH'}})
                    return [paid, freeship]
                offers = [{'@type': 'Offer', 'sku': f"{p['id']}-{w}", 'name': f"{w} {u['g']}", 'priceCurrency': 'UAH', 'price': str(pr),
                           'availability': 'https://schema.org/InStock', 'itemCondition': 'https://schema.org/NewCondition', 'url': canonical,
                           'shippingDetails': ship_details(),
                           'hasMerchantReturnPolicy': {'@type': 'MerchantReturnPolicy', 'applicableCountry': 'UA',
                                                       'returnPolicyCategory': 'https://schema.org/MerchantReturnFiniteReturnWindow',
                                                       'merchantReturnDays': 14,
                                                       'returnMethod': 'https://schema.org/ReturnByMail',
                                                       'returnFees': 'https://schema.org/ReturnFeesCustomerResponsibility'}}
                          for w, pr in ((p['w1'], p['price1']), (p['w2'], p['price2']))]
                ld_prod = {'@context': 'https://schema.org', '@type': 'Product', 'name': name, 'image': ([img] + [f"{self.url}/{g}" for g in p.get('gallery', [])]) if p.get('gallery') else img,
                           'description': self.short(f"{notes}. {p['info'][lang]}", 300), 'category': 'Coffee', 'url': canonical,
                           'brand': {'@type': 'Brand', 'name': 'ZRN Coffee'}, 'offers': offers}
                lt = self.land_for_type(p['type'])
                sect_url = self.land_url(lang, lt['slug']) if lt else self.main(lang) + '#' + sect       # крамб «Моносорти/Бленди» веде на підбірку
                sect_href = sect_url.replace(self.url, '')
                ld_bc = self.crumbs([('ZRN Coffee', self.main(lang)),
                                     (u['blends'] if p['type'] == 'blend' else u['catalog'], sect_url), (name, canonical)])
                h = self.head(lang, title, desc, canonical, alts, 'product', img, [ld_prod, ld_bc])
                h += self.header(lang, self.p_url(other, p['id']).replace(self.url, ''))
                chips = ''.join(f'<span class="chip">{E(x.strip())}</span>' for x in notes.replace('，', ',').split(',') if x.strip())
                altm = re.search(r'(\d{3,4})\s*[–-]\s*(\d{3,4})\s*м', p['region']['uk'])
                specs = ''
                if 'ratio' in p:
                    specs += f"<div><dt>{u['comp']}</dt><dd>{E(p['ratio'][lang])}</dd></div>"
                specs += f"<div><dt>{u['region']}</dt><dd>{E(p['region'][lang])}</dd></div>"
                if altm:
                    specs += f"<div><dt>{u['alt_h']}</dt><dd>{altm.group(1)}–{altm.group(2)} {u['alt_u']}</dd></div>"
                specs += f"<div><dt>{u['variety']}</dt><dd>{E(p['variety'][lang])}</dd></div>"
                specs += f"<div><dt>{u['process']}</dt><dd>{E(p['processing'])}</dd></div>"
                dots = ''.join(f'<span class="{"on" if i <= p["roastLevel"] else ""}"></span>' for i in range(1, 6))
                specs += (f"<div><dt>{u['roast']}</dt><dd>{E(p['roastLabel'][lang])} <span class=\"dots\" aria-hidden=\"true\">{dots}</span>"
                          f"<small class=\"ends\"><i>{u['light']}</i><i>{u['dark']}</i></small></dd></div>")
                bars = ''.join(f'<div class="bar"><span>{u[k]}</span><div class="track"><div class="fill" style="width:{p["taste"][k] * 20}%"></div></div>'
                               f'<b class="sr">{str(p["taste"][k]).replace(".", ",")}/5</b></div>' for k in ('acid', 'sweet', 'bitter', 'body'))
                brew = ''
                for b in p['brew']:
                    g = self.cat['brewGuide'][b]
                    bn = BREW_RU.get(b, b) if lang == 'ru' else b
                    brew += f'<div class="brewc"><b>{E(bn)}</b><p>{E(g[lang])}</p></div>'
                story = ''.join(f'<p>{E(s)}</p>' for s in p['story'][lang])
                proc = self.process_text(p, lang)
                ship = ''.join(f'<li>{E(x)}</li>' for x in (ut['trust.fact'], ut['ship.del2'] + ' ' + ut['ship.del3'], ut['ship.del4'],
                                                            ut['ship.pay1'], ut['ck.guarantee']))

                def mini(q):
                    return (f'<a class="mini" href="{u["pre"]}/coffee/{q["id"]}/"><img src="/{q["img"]}" alt="{E(q["alt"])}" width="120" height="120" loading="lazy">'
                            f'<span>{E(q["name"])}</span><small>{E(q["notes"][lang])}</small><em>{u["from_"]}{q["price1"]} ₴</em></a>')
                allc = ' · '.join(f'<a href="{u["pre"]}/coffee/{q["id"]}/">{E(q["name"])}</a>' for q in self.prods if q['id'] != p['id'])
                allc_buy = (f' · <a href="{self.land_url(lang).replace(self.url, "")}">{u["buyCoffee"]}</a>' if self.landings else '')
                # статті, у яких цей сорт указано в полі products (до 4, свіжіші першими); немає статей — секції немає
                about_posts = [y for y in self.posts if p['id'] in y.get('products', [])][:4]
                about_html = ''
                if about_posts:
                    about_html = (f'  <section class="wide">\n    <h2>{u["aboutPosts"]}</h2>\n    <div class="posts">\n' +
                                  ''.join(f'<a class="post" href="{u["pre"]}/blog/{y["id"]}/"><small>{E(y["k"][lang])}</small><h3>{E(y["title"][lang])}</h3>'
                                          f'<p>{E(y["excerpt"][lang])}</p></a>\n' for y in about_posts) + '    </div>\n  </section>\n')
                h += f'''<nav class="crumbs" aria-label="breadcrumb"><a href="{shop}">ZRN Coffee</a> › <a href="{sect_href}">{u['blends'] if p['type'] == 'blend' else u['catalog']}</a> › <span>{E(name)}</span></nav>
<article class="product">
  <div class="p-grid">
    {gal_html(p, lang)}
    <div class="p-main">
      {f'<div class="kicker">{E(p["kicker"])}</div>' if p.get('kicker') else ''}
      <h1>{u['h1']}{E(name)}</h1>
      <p class="origin">{E(p['region'][lang])}</p>
      <div class="chips" aria-label="{u['notes']}">{chips}</div>
      <div class="prices">
        <div><b>{p['w1']} {u['g']}</b><span>{p['price1']} ₴</span><small>{round(p['price1'] * 100 / p['w1'])} ₴ {u['per100']}</small></div>
        <div><b>{p['w2']} {u['g']}</b><span>{p['price2']} ₴</span><small>{round(p['price2'] * 100 / p['w2'])} ₴ {u['per100']}</small></div>
      </div>
      <a class="btn" href="{buy_href}" rel="nofollow">{u['buy']}</a>
      <p class="fresh">{u['fresh']}</p>
    </div>
  </div>
  <section>
    <h2>{u['about']}</h2>
    <p>{E(p['info'][lang])}</p>
  </section>
  <section>
    <h2>{u['taste_h']}</h2>
    <div class="bars">{bars}</div>
    <p class="note">{u['taste_note']}</p>
  </section>
  <section>
    <h2>{u['origin_h']}</h2>
    <dl class="specs">{specs}</dl>
    {f'<p class="note strong">{E(proc)}</p>' if proc else ''}
    {story}
  </section>
  <section>
    <h2>{u['brew']}</h2>
    {brew}
    <p class="note">{u['brewNote']}</p>
  </section>
  <section>
    <h2>{u['ship_h']}</h2>
    <ul class="ticks">{ship}</ul>
  </section>
{about_html}  <section class="wide">
    <h2>{u['similar']}</h2>
    <div class="minis">{''.join(mini(q) for q in self.similar(p))}</div>
    <p class="allc">{u['allc']}: {allc}{allc_buy}</p>
  </section>
</article>
'''
                if p.get('gallery'):
                    h += '<script>' + GAL_JS + '</script>\n'
                h += self.footer(lang)
                self.write(f"{u['pre'].strip('/')}/coffee/{p['id']}/index.html".lstrip('/'), h)

    # --- підбірки /kupyty-kavu/…
    def land_pages(self):
        if not self.landings:
            return
        post_ids = {y['id'] for y in self.posts}
        for pg in self.landings:
            sel = self.land_products(pg)
            if not sel:
                sys.stderr.write(f'Увага: підбірка "{pg["slug"] or "/"}" порожня (жоден сорт не підходить під filter) — сторінку не створено\n')
                continue
            self.land_sel[pg['slug']] = [p['id'] for p in sel]
        pages = [pg for pg in self.landings if pg['slug'] in self.land_sel]
        for pg in pages:                                    # перевірки тексту, який редагує власник
            sl = pg['slug'] or '/'
            if pg['slug'] and pg['slug'] in post_ids:
                sys.stderr.write(f'Увага: slug підбірки "{pg["slug"]}" збігається з адресою статті блогу\n')
            if pg.get('guide') and pg['guide'] not in post_ids:
                sys.stderr.write(f'Увага: підбірка "{sl}": статті guide "{pg["guide"]}" немає в content/posts — блок «Читайте докладніше» пропущено\n')
            for lg in LANGS:
                if len(pg['title'][lg]) > TITLE_MAX:
                    sys.stderr.write(f'Увага: підбірка "{sl}" [{lg}]: title {len(pg["title"][lg])} знаків (> {TITLE_MAX})\n')
                if len(pg['description'][lg]) > 170:
                    sys.stderr.write(f'Увага: підбірка "{sl}" [{lg}]: description {len(pg["description"][lg])} знаків (> 170)\n')
                if not 2 <= len(pg['intro'][lg]) <= 3 or any(not 40 <= len(t.split()) <= 70 for t in pg['intro'][lg]):
                    sys.stderr.write(f'Увага: підбірка "{sl}" [{lg}]: intro має бути 2–3 абзаци по 40–70 слів\n')
                if len(pg['faq'][lg]) != 3:
                    sys.stderr.write(f'Увага: підбірка "{sl}" [{lg}]: має бути 3 питання FAQ\n')
        for lang in LANGS:
            u = UI[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            for pg in pages:
                slug = pg['slug']
                sel = [p for p in self.prods if p['id'] in self.land_sel[slug]]
                sel.sort(key=lambda p: self.land_sel[slug].index(p['id']))
                canonical = self.land_url(lang, slug)
                alts = {'uk': self.land_url('uk', slug), 'ru': self.land_url('ru', slug), 'x-default': self.land_url('uk', slug)}
                title, desc, h1 = (self.fill(pg[k][lang]) for k in ('title', 'description', 'h1'))
                root = self.land_url(lang)
                crumb_items = [('ZRN Coffee', self.main(lang)), (u['buyCoffee'], root)] + ([(h1, canonical)] if slug else [])
                items = [{'@type': 'ListItem', 'position': i + 1, 'url': self.p_url(lang, p['id']), 'name': p['name']} for i, p in enumerate(sel)]
                ld = [{'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': h1, 'description': desc, 'url': canonical,
                       'inLanguage': u['lang'], 'isPartOf': {'@type': 'WebSite', 'name': 'ZRN Coffee', 'url': self.url + '/'},
                       'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(items), 'itemListElement': items}},
                      self.crumbs(crumb_items)]
                h = self.head(lang, title, desc, canonical, alts, 'website', f"{self.url}/img/og.jpg", ld)
                h += self.header(lang, self.land_url(other, slug).replace(self.url, ''))
                home = '/' if lang == 'uk' else '/ru/'
                crumbs = f'<a href="{home}">ZRN Coffee</a> › ' + (f'<a href="{root.replace(self.url, "")}">{u["buyCoffee"]}</a> › <span>{E(h1)}</span>' if slug else f'<span>{u["buyCoffee"]}</span>')
                h += f'<nav class="crumbs" aria-label="breadcrumb">{crumbs}</nav>\n<h1>{E(h1)}</h1>\n<section class="land-intro">\n'
                h += ''.join(f'  <p>{E(self.fill(t))}</p>\n' for t in pg['intro'][lang]) + '</section>\n'
                h += f'<section class="wide">\n  <h2>{u["landList"]}</h2>\n  <div class="lcards">\n'
                for p in sel:
                    buy = ('/?buy=' if lang == 'uk' else '/ru/?buy=') + p['id']
                    href = f'{u["pre"]}/coffee/{p["id"]}/'
                    h += (f'    <article class="lcard"><a class="lc-img" href="{href}"><img src="/{p["img"]}" alt="{E(p["alt"])}" width="300" height="300" loading="lazy"></a>'
                          f'<div class="lc-b"><h3><a href="{href}">{E(p["name"])}</a></h3><p class="lc-n">{E(p["notes"][lang])}</p>'
                          f'<p class="lc-p">{u["from_"]}{p["price1"]} ₴</p><a class="btn" href="{buy}" rel="nofollow">{u["buy"]}</a></div></article>\n')
                h += '  </div>\n</section>\n'
                g = next((y for y in self.posts if y['id'] == pg.get('guide')), None)
                if g:
                    h += (f'<section class="wide">\n  <h2>{u["landGuide"]}</h2>\n  <div class="posts">\n'
                          f'    <a class="post" href="{u["pre"]}/blog/{g["id"]}/"><small>{E(g["k"][lang])}</small><h3>{E(g["title"][lang])}</h3><p>{E(g["excerpt"][lang])}</p><span>{u["read"]} →</span></a>\n  </div>\n</section>\n')
                h += f'<section class="land-faq">\n  <h2>{u["landFaq"]}</h2>\n'
                h += ''.join(f'  <h3>{E(self.fill(x["q"]))}</h3>\n  <p>{E(self.fill(x["a"]))}</p>\n' for x in pg['faq'][lang])
                h += '</section>\n'
                nb = [q for q in pages if q['slug'] != slug]
                if nb:
                    h += (f'<section class="wide">\n  <h2>{u["landMore"]}</h2>\n  <div class="chips">'
                          + ''.join(f'<a class="chip" href="{self.land_url(lang, q["slug"]).replace(self.url, "")}">{E(self.fill(q["h1"][lang]))}</a>' for q in nb)
                          + '</div>\n</section>\n')
                h += self.footer(lang)
                self.write(f"{u['pre'].strip('/')}/{LAND_BASE}/{slug + '/' if slug else ''}index.html".lstrip('/'), h)

    # --- блог
    def img_ok(self, src):
        ok = os.path.exists(os.path.join(ROOT, src))
        if not ok and src not in self._missing:
            self._missing.add(src)
            sys.stderr.write(f'Фото ще немає (блок пропущено): {src}\n')
        return ok

    def post_body(self, lang, a):
        """HTML тіла статті нового формату + дані для JSON-LD."""
        u = UI[lang]
        T = {'uk': dict(short='Коротко', toc='Зміст', faq='Часті запитання', min='хв читання', upd='Оновлено', by='Автор',
                        about='Мікроростерня ZRN Coffee, Черкаси. Обсмажуємо каву невеликими партіями й відправляємо по всій Україні. '
                              'Питання про каву чи замовлення — пишіть у Telegram, відповімо особисто.',
                        role='засновник мікроростерні ZRN Coffee', coffee='Кава до цієї теми', ask='Написати в Telegram', allc='Усі сорти'),
             'ru': dict(short='Коротко', toc='Содержание', faq='Частые вопросы', min='мин чтения', upd='Обновлено', by='Автор',
                        about='Микрообжарочная ZRN Coffee, Черкассы. Обжариваем кофе небольшими партиями и отправляем по всей Украине. '
                              'Вопросы о кофе или заказе — пишите в Telegram, ответим лично.',
                        role='основатель микрообжарочной ZRN Coffee', coffee='Кофе по теме', ask='Написать в Telegram', allc='Все сорта'),
             }[lang]
        home = '/' if lang == 'uk' else '/ru/'
        words = 0
        imgs = []
        parts = []
        # обкладинка
        cov = a.get('cover')
        if cov and self.img_ok(cov):
            imgs.append(f'{self.url}/{cov}')
            parts.append(f'<figure class="cover"><img src="{vimg(cov)}" alt="{E(a.get("coverAlt", {}).get(lang, a["title"][lang]))}" '
                         f'width="1200" height="800" fetchpriority="high"></figure>')
        words += len(plain(a['lead'][lang]).split())
        parts.append(f'<div class="tldr"><b>{T["short"]}</b><p>{inline(a["lead"][lang])}</p></div>')
        secs = a['sections']
        if len(secs) >= 3:
            li = ''.join(f'<li><a href="#{x["id"]}">{E(x["h"][lang])}</a></li>' for x in secs)
            if a.get('faq'):
                li += f'<li><a href="#faq">{T["faq"]}</a></li>'
            parts.append(f'<nav class="toc" aria-label="{T["toc"]}"><b>{T["toc"]}</b><ol>{li}</ol></nav>')
        for x in secs:
            parts.append(f'<h2 id="{x["id"]}">{E(x["h"][lang])}</h2>')
            for par in x.get('p', {}).get(lang, []):
                words += len(plain(par).split())
                parts.append(f'<p>{inline(par)}</p>')
            if x.get('list'):
                tag = 'ol' if x.get('ordered') else 'ul'
                parts.append(f'<{tag}>' + ''.join(f'<li>{inline(i)}</li>' for i in x['list'][lang]) + f'</{tag}>')
                words += sum(len(plain(i).split()) for i in x['list'][lang])
            if x.get('table'):
                tb = x['table']
                head = ''.join(f'<th scope="col">{E(c)}</th>' for c in tb['head'][lang])
                rows = ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in tb['rows'][lang])
                parts.append(f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>')
                words += sum(len(plain(c).split()) for r in tb['rows'][lang] for c in r)
            if x.get('widget') == 'dose-calc' and CW:
                parts.append(CW.widget_html(lang))
            for im in ([x['img']] if isinstance(x.get('img'), dict) else x.get('img', [])):
                if self.img_ok(im['src']):
                    imgs.append(f'{self.url}/{im["src"]}')
                    cap = im.get('cap', {}).get(lang, '')
                    parts.append(f'<figure><img src="{vimg(im["src"])}" alt="{E(im["alt"][lang])}" width="1200" height="800" loading="lazy" decoding="async">'
                                 + (f'<figcaption>{E(cap)}</figcaption>' if cap else '') + '</figure>')
        # сорти по темі
        prods = [p for p in self.prods if p['id'] in a.get('products', [])]
        if prods:
            cards = ''.join(
                f'<a class="pcard" href="{u["pre"]}/coffee/{p["id"]}/"><img src="{vimg(p["img"])}" alt="" width="600" height="600" loading="lazy">'
                f'<b>{E(p["name"])}</b><span>{E(p["notes"][lang])}</span><em>{u["from_"]}{p["price1"]} ₴</em></a>' for p in prods)
            parts.append(f'<section class="wide buy-box"><h2>{T["coffee"]}</h2><div class="pcards">{cards}</div>'
                         f'<p><a class="btn" href="{home}#catalog">{T["allc"]}</a></p></section>')
        faqs = a.get('faq', [])
        if faqs:
            det = ''.join(f'<details><summary>{E(f["q"][lang])}</summary><p>{inline(f["a"][lang])}</p></details>' for f in faqs)
            parts.append(f'<h2 id="faq">{T["faq"]}</h2><div class="faq">{det}</div>')
            words += sum(len(plain(f['q'][lang] + ' ' + f['a'][lang]).split()) for f in faqs)
        ph = ' · '.join(f'<a href="tel:{p}">{self.fmt_phone(p)}</a>' for p in self.phones)
        parts.append(f'<aside class="author"><img src="/img/owner.webp" alt="{E(self.author(lang))}" width="72" height="76" loading="lazy">'
                     f'<div><b><a href="{u["pre"]}/about/">{E(self.author(lang))}</a></b><small>{T["role"]}</small><p>{T["about"]}</p>'
                     f'<p><a href="{self.tg}" rel="noopener">{T["ask"]}</a>{" · " + ph if ph else ""}</p></div></aside>')
        return '\n'.join(parts), imgs, words, T

    @staticmethod
    def fmt_phone(ph):
        d = re.sub(r'\D', '', ph)
        return f'+{d[:2]} {d[2:5]} {d[5:8]} {d[8:10]} {d[10:12]}' if len(d) == 12 else ph

    def author(self, lang):
        return UI[lang]['author']

    # --- тематичні сторінки блогу (кластери A–F з content/clusters.json)
    def topic_url(self, lang, slug):
        return f"{self.url}{UI[lang]['pre']}/{TOPIC_BASE}/{slug}/"

    def topics(self):
        """{літера: {slug, hub (id або None, якщо хаб не опублікований), rest (id), members (id), shop (slug підбірки або None), lastmod}}
        Лише кластери, де є slug і щонайменше TOPIC_MIN опублікованих статей (хаб + articles). Рахується один раз; self.topic_log — для звіту."""
        if getattr(self, '_topics', None) is not None:
            return self._topics
        by_id = {a['id']: a for a in self.posts}
        res, log, slugs = {}, [], {}
        for k in TOPIC_KEYS:
            c = self.clusters.get(k)
            if not c:
                continue
            slug = c.get('slug')
            if not slug or not isinstance(c.get('title'), dict) or not isinstance(c.get('intro'), dict) or not isinstance(c.get('description'), dict):
                log.append(f'кластер {k}: немає slug/title/description/intro в clusters.json — сторінку не створено')
                continue
            if not re.fullmatch(r'[a-z0-9-]+', slug) or slug in slugs:
                fail(f'content/clusters.json: кластер "{k}": slug "{slug}" має бути унікальним, лише a-z, 0-9 та дефіс')
            slugs[slug] = k
            members = []
            for pid in [c['hub']] + list(c.get('articles', [])):
                if pid in by_id and pid not in members:
                    members.append(pid)
            if len(members) < TOPIC_MIN:
                log.append(f'кластер {k} «{c["name"]["uk"]}»: опубліковано {len(members)} (потрібно ≥ {TOPIC_MIN}) — сторінку /{TOPIC_BASE}/{slug}/ не створено і не лінковано')
                continue
            shop = c.get('shop')
            if shop is not None and shop not in self.land_sel:
                log.append(f'кластер {k}: підбірки «{shop}» немає — посилання в магазин пропущено')
                shop = None
            dates = [by_id[m]['updated'] for m in members if by_id[m].get('updated')]
            hub = c['hub'] if c['hub'] in by_id else None
            if hub is None:
                log.append(f'кластер {k}: хаб «{c["hub"]}» не опублікований — блок «Почніть тут» пропущено')
            res[k] = dict(slug=slug, hub=hub, rest=[m for m in members if m != c['hub']], members=members,
                          shop=shop, lastmod=max(dates) if dates else None)
            log.append(f'кластер {k} «{c["name"]["uk"]}»: статей {len(members)} → /{TOPIC_BASE}/{slug}/')
        orphans = [a['id'] for a in self.posts if a.get('_new') and not any(a['id'] == c['hub'] or a['id'] in c.get('articles', []) for c in self.clusters.values())]
        if orphans:
            log.append('УВАГА: статті без теми (немає в clusters.json і в JSON немає поля "clusters"): ' + ', '.join(orphans))
        self._topics, self.topic_log = res, log
        return res

    def primary_cluster(self, aid):
        """Основний кластер статті: той, де вона хаб; інакше перший за алфавітом A–F, де вона вказана. None — немає в жодному."""
        mine = [k for k in TOPIC_KEYS if k in self.clusters and (self.clusters[k]['hub'] == aid or aid in self.clusters[k].get('articles', []))]
        hubs = [k for k in mine if self.clusters[k]['hub'] == aid]
        return (hubs or mine or [None])[0]

    def article_topic(self, aid):
        """Літера теми, на яку статтю слід лінкувати (основний кластер), якщо в нього є сторінка; інакше None."""
        k = self.primary_cluster(aid)
        return k if k in self.topics() else None

    def post_card(self, a, lang, tag='h2', cls='post'):
        u = UI[lang]
        cov = a.get('cover')
        thumb = f'<img src="{vimg(cov)}" alt="" width="1200" height="800" loading="lazy">' if cov and self.img_ok(cov) else ''
        dt = f'<time datetime="{a["published"]}">{fmt_date(a["published"], lang)}</time>' if a.get('_new') else ''
        return (f'  <a class="{cls}" href="{u["pre"]}/blog/{a["id"]}/">{thumb}<small>{E(a["k"][lang])}{" · " + dt if dt else ""}</small><{tag}>{E(a["title"][lang])}</{tag}>'
                f'<p>{E(a["excerpt"][lang])}</p><span>{u["read"]} →</span></a>\n')

    def topic_pages(self):
        by_id = {a['id']: a for a in self.posts}
        for k, t in self.topics().items():
            c = self.clusters[k]
            for lang in LANGS:
                u = UI[lang]
                X = TOPIC_TXT[lang]
                other = 'ru' if lang == 'uk' else 'uk'
                home = '/' if lang == 'uk' else '/ru/'
                canonical = self.topic_url(lang, t['slug'])
                alts = {'uk': self.topic_url('uk', t['slug']), 'ru': self.topic_url('ru', t['slug']), 'x-default': self.topic_url('uk', t['slug'])}
                name = c['name'][lang]
                title = fit_title(c['title'][lang], POST_SUFFIXES)
                self.title_log.append(('тема', t['slug'], lang, len(c['title'][lang]), len(title), title))
                order = ([t['hub']] if t['hub'] else []) + t['rest']
                ld = [{'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': name, 'url': canonical,
                       'description': c['description'][lang], 'inLanguage': lang,
                       'isPartOf': {'@id': self.url + '/#website'},
                       'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(order),
                                      'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': self.b_url(lang, pid),
                                                           'name': by_id[pid]['title'][lang]} for i, pid in enumerate(order)]}},
                      self.crumbs([('ZRN Coffee', self.main(lang)), (u['blogTitle'], self.blog_idx(lang)), (name, canonical)])]
                h = self.head(lang, title, c['description'][lang], canonical, alts, 'website', f"{self.url}/img/og.jpg", ld)
                h += self.header(lang, f"{UI[other]['pre']}/{TOPIC_BASE}/{t['slug']}/")
                intro = c['intro'][lang]
                paras = intro if isinstance(intro, list) else [intro]
                h += (f'<nav class="crumbs" aria-label="breadcrumb"><a href="{home}">ZRN Coffee</a> › <a href="{u["pre"]}/blog/">{u["blogTitle"]}</a> › <span>{E(name)}</span></nav>\n'
                      f'<h1>{E(name)}</h1>\n' + ''.join(f'<p class="topic-intro">{E(x)}</p>\n' for x in paras))
                if t['hub']:
                    h += f'<h2>{X["start"]}</h2>\n<div class="posts">\n' + self.post_card(by_id[t['hub']], lang, 'h3', 'post post-start') + '</div>\n'
                if t['rest']:
                    h += f'<h2>{X["rest"]}</h2>\n<div class="posts">\n' + ''.join(self.post_card(by_id[pid], lang, 'h3') for pid in t['rest']) + '</div>\n'
                if t['shop'] is not None:
                    h += f'<p><a class="btn" href="{self.land_url(lang, t["shop"]).replace(self.url, "")}">{u["buyCoffee"]}</a></p>\n'
                h += self.footer(lang)
                self.write(f"{u['pre'].strip('/')}/{TOPIC_BASE}/{t['slug']}/index.html".lstrip('/'), h)

    def about_url(self, lang):
        return self.url + ('/about/' if lang == 'uk' else '/ru/about/')

    def person_ref(self, lang, role=None):
        """Одна й та сама людина (Person @id) у статтях і на /about/."""
        d = {'@type': 'Person', '@id': PERSON_ID, 'name': UI[lang]['author'], 'url': self.about_url(lang)}
        if role:
            d['jobTitle'] = role
        return d

    def about_pages(self):
        for lang in LANGS:
            u = UI[lang]
            A = ABOUT[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            home = '/' if lang == 'uk' else '/ru/'
            canonical = self.about_url(lang)
            alts = {'uk': self.about_url('uk'), 'ru': self.about_url('ru'), 'x-default': self.about_url('uk')}
            same = [x for x in (self.insta, self.tg) if x]
            person = {'@context': 'https://schema.org', '@type': 'Person', '@id': PERSON_ID, 'name': u['author'],
                      'jobTitle': A['role'], 'url': canonical, 'image': f'{self.url}/img/owner.webp',
                      'sameAs': same, 'worksFor': {'@id': ORG_ID}}
            page = {'@context': 'https://schema.org', '@type': 'AboutPage', 'name': A['h1'], 'url': canonical,
                    'description': A['desc'], 'inLanguage': lang, 'mainEntity': {'@id': PERSON_ID},
                    'about': {'@id': ORG_ID}, 'isPartOf': {'@id': self.url + '/#website'}}
            ld = [page, person, self.crumbs([('ZRN Coffee', self.main(lang)), (A['bread'], canonical)])]
            self.title_log.append(('сторінка', 'about', lang, len(A['title']), len(A['title']), A['title']))
            h = self.head(lang, A['title'], A['desc'], canonical, alts, 'website', f'{self.url}/img/og.jpg', ld)
            h += self.header(lang, f"{UI[other]['pre']}/about/")
            ph = ' · '.join(f'<a href="tel:{p}">{self.fmt_phone(p)}</a>' for p in self.phones)
            contacts = ' · '.join(x for x in (f'<a href="{self.tg}" rel="noopener">Telegram</a>',
                                              f'<a href="{self.insta}" rel="noopener me">Instagram</a>' if self.insta else '',
                                              f'<a href="mailto:{self.email}">{self.email}</a>', ph) if x)
            h += (f'<nav class="crumbs" aria-label="breadcrumb"><a href="{home}">ZRN Coffee</a> › <span>{A["bread"]}</span></nav>\n'
                  f'<article class="article rich about">\n'
                  f'  <div class="about-top"><div><h1>{A["h1"]}</h1><p class="about-lead">{A["lead"]}</p>'
                  f'<div class="about-cta"><a class="btn" href="{self.tg}" rel="noopener">{A["tg"]}</a>'
                  f'<a class="btn" href="{home}#catalog">{A["cat"]}</a></div></div>'
                  f'<img src="/img/owner.webp" alt="{E(u["author"])} — {A["role"]}" width="686" height="720" loading="eager"></div>\n'
                  f'  <h2>{A["h2a"]}</h2>\n  <p>{A["pa"]}</p>\n'
                  f'  <h2>{A["h2b"]}</h2>\n  <p>{A["pb"]}</p>\n  <p>{A["pb2"]}</p>\n'
                  f'  <h2>{A["h2c"]}</h2>\n  <p>{A["pc"]}</p>\n'
                  f'  <p>{A["more"].format(blog=u["pre"] + "/blog/", calc=u["pre"] + "/calculator/", buy=self.land_url(lang).replace(self.url, "") if self.landings else home + "#catalog")}</p>\n'
                  f'  <p class="about-contacts">{contacts}</p>\n</article>\n')
            h += self.footer(lang)
            self.write(f"{u['pre'].strip('/')}/about/index.html".lstrip('/'), h)

    def blog_pages(self):
        self._missing = set()
        self.topics()
        for lang in LANGS:
            u = UI[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            home = '/' if lang == 'uk' else '/ru/'
            canonical = self.blog_idx(lang)
            alts = {'uk': self.blog_idx('uk'), 'ru': self.blog_idx('ru'), 'x-default': self.blog_idx('uk')}
            ld = [{'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': u['blogTitle'], 'url': canonical,
                   'hasPart': [{'@type': 'Article', 'headline': a['title'][lang], 'url': self.b_url(lang, a['id'])} for a in self.posts]},
                  self.crumbs([('ZRN Coffee', self.main(lang)), (u['blogTitle'], canonical)])]
            h = self.head(lang, u['blogIdx'], u['blogDesc'], canonical, alts, 'website', f"{self.url}/img/og.jpg", ld)
            h += self.header(lang, f"{UI[other]['pre']}/blog/")
            h += (f'<nav class="crumbs" aria-label="breadcrumb"><a href="{home}">ZRN Coffee</a> › <span>{u["blogTitle"]}</span></nav>\n'
                  f'<h1>{u["blogTitle"]}</h1>\n')
            if self.topics():
                h += (f'<nav class="topics" aria-label="{TOPIC_TXT[lang]["topics"]}">'
                      + ''.join(f'<a href="{u["pre"]}/{TOPIC_BASE}/{t["slug"]}/">{E(self.clusters[k]["name"][lang])} <span>{len(t["members"])}</span></a>'
                                for k, t in self.topics().items()) + '</nav>\n')
            h += '<div class="posts">\n'
            for a in self.posts:
                h += self.post_card(a, lang)
            h += '</div>\n' + self.footer(lang)
            self.write(f"{u['pre'].strip('/')}/blog/index.html".lstrip('/'), h)
            for a in self.posts:
                title = fit_title(a['title'][lang], POST_SUFFIXES)
                self.title_log.append(('стаття', a['id'], lang, len(a['title'][lang]), len(title), title))
                canonical = self.b_url(lang, a['id'])
                alts = {'uk': self.b_url('uk', a['id']), 'ru': self.b_url('ru', a['id']), 'x-default': self.b_url('uk', a['id'])}
                rel = self.related_posts(a)
                tk = self.article_topic(a['id'])
                tname = self.clusters[tk]['name'][lang] if tk else ''
                turl = self.topic_url(lang, self.topics()[tk]['slug']) if tk else ''
                tcr = [(tname, turl)] if tk else []
                tcrumb = f' › <a href="{turl.replace(self.url, "")}">{E(tname)}</a>' if tk else ''
                tkick = f' · <a href="{turl.replace(self.url, "")}">{TOPIC_TXT[lang]["topic"]}: {E(tname)}</a>' if tk else ''
                if a.get('_new'):
                    desc = self.short(a['excerpt'][lang], 158)
                    body, imgs, words, T = self.post_body(lang, a)
                    ld = [{'@context': 'https://schema.org', '@type': 'Article', 'headline': a['title'][lang], 'description': a['excerpt'][lang],
                           'inLanguage': lang, 'mainEntityOfPage': canonical, 'url': canonical,
                           'image': imgs or [f"{self.url}/img/og.jpg"], 'datePublished': a['published'], 'dateModified': a['updated'],
                           'wordCount': words, 'articleSection': a['k'][lang],
                           'author': self.person_ref(lang, T['role']),
                           'publisher': {'@type': 'Organization', '@id': ORG_ID, 'name': 'ZRN Coffee', 'url': self.url + '/',
                                         'logo': {'@type': 'ImageObject', 'url': f'{self.url}/icon-512.png'}}},
                          self.crumbs([('ZRN Coffee', self.main(lang)), (u['blogTitle'], self.blog_idx(lang))] + tcr + [(a['title'][lang], canonical)])]
                    if a.get('faq'):
                        ld.append({'@context': 'https://schema.org', '@type': 'FAQPage',
                                   'mainEntity': [{'@type': 'Question', 'name': f['q'][lang],
                                                   'acceptedAnswer': {'@type': 'Answer', 'text': plain(f['a'][lang])}} for f in a['faq']]})
                    og = imgs[0] if imgs else f"{self.url}/img/og.jpg"
                    h = self.head(lang, title, desc, canonical, alts, 'article', og, ld)
                    h += self.header(lang, self.b_url(other, a['id']).replace(self.url, ''))
                    mins = max(1, round(words / 190))
                    upd = f' · {T["upd"]}: <time datetime="{a["updated"]}">{fmt_date(a["updated"], lang)}</time>' if a['updated'] != a['published'] else ''
                    h += (f'<nav class="crumbs" aria-label="breadcrumb"><a href="{home}">ZRN Coffee</a> › <a href="{u["pre"]}/blog/">{u["blogTitle"]}</a>{tcrumb} › <span>{E(a["title"][lang])}</span></nav>\n'
                          f'<article class="article rich">\n  <small class="kicker">{E(a["k"][lang])}{tkick}</small>\n  <h1>{E(a["title"][lang])}</h1>\n'
                          f'  <p class="byline">{T["by"]}: <a href="{u["pre"]}/about/">{E(u["author"])}</a> · <time datetime="{a["published"]}">{fmt_date(a["published"], lang)}</time>{upd} · {mins} {T["min"]}</p>\n'
                          f'  {body}\n</article>\n')
                else:
                    desc = self.short(a['excerpt'][lang] + ' ' + a['body'][lang].replace('\n', ' '), 158)
                    ld = [{'@context': 'https://schema.org', '@type': 'Article', 'headline': a['title'][lang], 'description': a['excerpt'][lang],
                           'inLanguage': lang, 'mainEntityOfPage': canonical, 'image': f"{self.url}/img/og.jpg",
                           'author': self.person_ref(lang),
                           'publisher': {'@type': 'Organization', '@id': ORG_ID, 'name': 'ZRN Coffee', 'url': self.url + '/'}},
                          self.crumbs([('ZRN Coffee', self.main(lang)), (u['blogTitle'], self.blog_idx(lang))] + tcr + [(a['title'][lang], canonical)])]
                    h = self.head(lang, title, desc, canonical, alts, 'article', f"{self.url}/img/og.jpg", ld)
                    h += self.header(lang, self.b_url(other, a['id']).replace(self.url, ''))
                    body = ''.join(f'<p>{E(par.strip())}</p>' for par in a['body'][lang].split('\n\n') if par.strip())
                    h += (f'<nav class="crumbs" aria-label="breadcrumb"><a href="{home}">ZRN Coffee</a> › <a href="{u["pre"]}/blog/">{u["blogTitle"]}</a>{tcrumb} › <span>{E(a["title"][lang])}</span></nav>\n'
                          f'<article class="article">\n  <small class="kicker">{E(a["k"][lang])}{tkick}</small>\n  <h1>{E(a["title"][lang])}</h1>\n  {body}\n'
                          f'  <p><a class="btn" href="{home}#catalog">{u["toShop"]}</a></p>\n</article>\n')
                h += f'<section class="more"><h2>{u["more"]}</h2><div class="posts">\n'
                h += ''.join(f'<a class="post" href="{u["pre"]}/blog/{y["id"]}/"><small>{E(y["k"][lang])}</small><h3>{E(y["title"][lang])}</h3>'
                             f'<p>{E(y["excerpt"][lang])}</p></a>' for y in rel) + '</div></section>\n'
                h += self.footer(lang)
                self.write(f"{u['pre'].strip('/')}/blog/{a['id']}/index.html".lstrip('/'), h)

    # --- калькулятор кави (/calculator/, /ru/calculator/)
    def calc_pages(self):
        if not CW:
            return
        for lang in LANGS:
            u = UI[lang]
            P = CW.CPAGE[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            home = '/' if lang == 'uk' else '/ru/'
            canonical = f"{self.url}{u['pre']}/calculator/"
            alts = {'uk': f"{self.url}/calculator/", 'ru': f"{self.url}/ru/calculator/", 'x-default': f"{self.url}/calculator/"}
            ld = [{'@context': 'https://schema.org', '@type': 'WebApplication', 'name': P['app_name'], 'url': canonical,
                   'description': P['desc'], 'inLanguage': lang, 'applicationCategory': 'LifestyleApplication', 'operatingSystem': 'Any',
                   'browserRequirements': 'Requires JavaScript', 'isAccessibleForFree': True,
                   'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'UAH'},
                   'publisher': {'@type': 'Organization', '@id': ORG_ID, 'name': 'ZRN Coffee', 'url': self.url + '/'}},
                  CW.page_faq_ld(lang),
                  self.crumbs([('ZRN Coffee', self.main(lang)), (P['bread'], canonical)])]
            h = self.head(lang, P['title'], P['desc'], canonical, alts, 'website', f"{self.url}/img/og.jpg", ld)
            h += self.header(lang, f"{UI[other]['pre']}/calculator/")
            h += (f'<nav class="crumbs" aria-label="breadcrumb"><a href="{home}">ZRN Coffee</a> › <span>{P["bread"]}</span></nav>\n'
                  f'<article class="article rich">\n  <small class="kicker">{P["kicker"]}</small>\n  <h1>{P["h1"]}</h1>\n'
                  f'  {CW.page_html(lang)}\n</article>\n')
            h += self.footer(lang)
            self.write(f"{u['pre'].strip('/')}/calculator/index.html".lstrip('/'), h)

    # --- сторінка статусу замовлення (/status/, /ru/status/)
    def status_pages(self):
        for lang in LANGS:
            u, r = UI[lang], ST[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            canonical = f"{self.url}{u['pre']}/status/"
            alts = {'uk': f"{self.url}/status/", 'ru': f"{self.url}/ru/status/", 'x-default': f"{self.url}/status/"}
            home = '/' if lang == 'uk' else '/ru/'
            h = self.head(lang, r['title'], r['desc'], canonical, alts, 'website', f"{self.url}/img/og.jpg", [], robots='noindex, follow')
            h += self.header(lang, f"{UI[other]['pre']}/status/")
            cfg = json.dumps({'sheet': self.sheet_url, 'tg': self.tg, 'tgText': self.tg.replace('https://', ''), 'lang': lang,
                              't': {k: v for k, v in r.items() if k not in ('title', 'desc')}},
                             ensure_ascii=False).replace('</', '<\\/')
            tpl = STATUS_HTML
            for k, v in dict(HOME=home, H1=r['h1'], LEAD=r['lead'], ORDER=r['order'], ORDER_PH=r['order_ph'], LAST4=r['last4'],
                             LAST4_PH=r['last4_ph'], BTN=r['btn'], FORGET=r['forget'], TG=self.tg, CFG=cfg).items():
                tpl = tpl.replace('@@' + k + '@@', v)
            h += tpl
            h += self.footer(lang)
            self.write(f"{u['pre'].strip('/')}/status/index.html".lstrip('/'), h)

    # --- керування підпискою (/subscription/, /ru/subscription/)
    def subscription_pages(self):
        for lang in LANGS:
            u, r = UI[lang], SB[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            canonical = f"{self.url}{u['pre']}/subscription/"
            alts = {'uk': f"{self.url}/subscription/", 'ru': f"{self.url}/ru/subscription/", 'x-default': f"{self.url}/subscription/"}
            home = '/' if lang == 'uk' else '/ru/'
            h = self.head(lang, r['title'], r['desc'], canonical, alts, 'website', f"{self.url}/img/og.jpg", [], robots='noindex, follow')
            h += self.header(lang, f"{UI[other]['pre']}/subscription/")
            tx = {k: v for k, v in r.items() if k not in ('title', 'desc')}
            cfg = json.dumps({'sheet': self.sheet_url, 'tg': self.tg, 'tgText': self.tg.replace('https://', ''), 'lang': lang,
                              'products': [p['name'] for p in self.prods], 't': tx}, ensure_ascii=False).replace('</', '<\\/')
            tpl = SUB_HTML
            for k, v in dict(HOME=home, H1=r['h1'], LEAD=r['lead'], ID=r['id'], ID_PH=r['id_ph'], LAST4=r['last4'], LAST4_PH=r['last4_ph'],
                             BTN=r['btn'], FORGET=r['forget'], TG=self.tg, CFG=cfg).items():
                tpl = tpl.replace('@@' + k + '@@', v)
            h += tpl
            h += self.footer(lang)
            self.write(f"{u['pre'].strip('/')}/subscription/index.html".lstrip('/'), h)

    # --- сторінка відгуку (/review/, /ru/review/)
    def review_pages(self):
        for lang in LANGS:
            u, r = UI[lang], REV[lang]
            other = 'ru' if lang == 'uk' else 'uk'
            canonical = f"{self.url}{u['pre']}/review/"
            alts = {'uk': f"{self.url}/review/", 'ru': f"{self.url}/ru/review/", 'x-default': f"{self.url}/review/"}
            home = '/' if lang == 'uk' else '/ru/'
            h = self.head(lang, r['title'], r['desc'], canonical, alts, 'website', f"{self.url}/img/og.jpg", [], robots='noindex, follow')
            h += self.header(lang, f"{UI[other]['pre']}/review/")
            stars = ''.join(f'<input type="radio" name="rating" id="st{i}" value="{i}"><label for="st{i}" title="{i}"><span aria-hidden="true">★</span><span class="sr">{i}</span></label>'
                            for i in (5, 4, 3, 2, 1))
            opts = f'<option value="">{r["product_any"]}</option>' + ''.join(
                f'<option value="{E(p["id"])}" data-name="{E(p["name"])}">{E(p["name"])}</option>' for p in self.prods)
            cfg = json.dumps({'key': self.w3key, 'sheet': self.sheet_url, 'tg': self.tg, 'lang': lang,
                              'err': {k: r[k] for k in ('rating_err', 'text_err', 'name_err', 'consent_err', 'submit', 'sending', 'fail')}},
                             ensure_ascii=False).replace('</', '<\\/')
            tpl = REVIEW_HTML
            for k, v in dict(HOME=home, H1=r['h1'], LEAD=r['lead'], RATING=r['rating'], STARS=stars, PRODUCT=r['product'], OPTS=opts,
                             TEXT=r['text'], TEXT_PH=E(r['text_ph']), NAME=r['name'], NAME_PH=E(r['name_ph']), ORDER=r['order'],
                             ORDER_HINT=r['order_hint'], CONSENT=r['consent'], SUBMIT=r['submit'], OK_H=r['ok_h'], OK_P=r['ok_p'],
                             OK_BTN=r['ok_btn'], CFG=cfg).items():
                tpl = tpl.replace('@@' + k + '@@', v)
            h += tpl
            h += self.footer(lang)
            self.write(f"{u['pre'].strip('/')}/review/index.html".lstrip('/'), h)

    # --- 404.html (GitHub Pages показує її для неіснуючих адрес)
    def page_404(self):
        blocks = ''
        for lg in LANGS:
            hm = '/' if lg == 'uk' else '/ru/'
            blocks += (f'<section class="nf" data-l="{lg}"{"" if lg == "uk" else " hidden"}><h1>{NF[lg]["h"]}</h1><p>{NF[lg]["p"]}</p>'
                       f'<p class="nf-btns"><a class="btn" href="{hm}#catalog">{NF[lg]["cat"]}</a> '
                       f'<a class="btn ghost" href="{UI[lg]["pre"]}/blog/">{NF[lg]["blog"]}</a> '
                       f'<a class="btn ghost" href="{hm}">{NF[lg]["home"]}</a></p></section>\n')
        self.write('404.html', PAGE_404.replace('@@ICONS@@', ICONS).replace('@@BLOCKS@@', blocks))

    # --- короткі посилання (/ig, /tg, ...)
    def short_links(self):
        # Превʼю в Viber/Telegram/Facebook бере Open Graph із самої сторінки (JS і редірект боти не виконують),
        # тому копіюємо їх з index.html — коротке посилання виглядає в чаті так само, як головна.
        head = open(INDEX, encoding='utf-8').read().split('</head>')[0]
        tags = re.findall(r'<meta (?:property="og:[^"]+"|name="twitter:[^"]+"|name="description")[^>]*>', head)
        meta = '\n'.join(tags) + '\n'
        for code, src in SHORT.items():
            self.write(f'{code}/index.html', SHORT_HTML.replace('@@META@@', meta).replace('@@URL@@', self.url).replace('@@SRC@@', json.dumps(src, ensure_ascii=False)))

    # --- фід товарів для Google Merchant Center (безкоштовні лістинги): /feed/merchant-uk.xml, /feed/merchant-ru.xml
    def merchant_feed(self):
        def x(v):
            return html.escape(str(v), quote=False)
        cat_path = 'Food, Beverages & Tobacco > Beverages > Coffee & Tea > Coffee'
        for lang in LANGS:
            u = UI[lang]
            title_site = 'ZRN Coffee'
            out = ['<?xml version="1.0" encoding="UTF-8"?>',
                   '<rss xmlns:g="http://base.google.com/ns/1.0" version="2.0">', '<channel>',
                   f'<title>{title_site}</title>', f'<link>{self.main(lang)}</link>',
                   f'<description>{x(self.ui_txt[lang]["meta.desc"])}</description>']
            for p in self.prods:
                link = self.p_url(lang, p['id'])
                img = f"{self.url}/{p['img']}"
                kind = ('Бленди' if lang == 'uk' else 'Бленды') if p['type'] == 'blend' else ('Моносорти' if lang == 'uk' else 'Моносорты')
                base_desc = self.short(f"{p['notes'][lang]}. {p['region'][lang]}. {p['info'][lang]}", 900)
                for w, pr in ((p['w1'], p['price1']), (p['w2'], p['price2'])):
                    out.append('<item>')
                    out.append(f'<g:id>{x(p["id"])}-{w}</g:id>')
                    out.append(f'<g:item_group_id>{x(p["id"])}</g:item_group_id>')
                    out.append(f'<title>{x(p["name"])} — {w} {u["g"]}</title>')
                    out.append(f'<description>{x(base_desc)}</description>')
                    out.append(f'<link>{x(link)}</link>')
                    out.append(f'<g:image_link>{x(img)}</g:image_link>')
                    for g in p.get('gallery', []):
                        out.append(f'<g:additional_image_link>{x(self.url + "/" + g)}</g:additional_image_link>')
                    out.append('<g:availability>in_stock</g:availability>')
                    out.append(f'<g:price>{pr}.00 UAH</g:price>')
                    out.append('<g:condition>new</g:condition>')
                    out.append('<g:brand>ZRN Coffee</g:brand>')
                    out.append('<g:identifier_exists>no</g:identifier_exists>')
                    out.append(f'<g:google_product_category>{x(cat_path)}</g:google_product_category>')
                    out.append(f'<g:product_type>{x("Кава > " + kind if lang == "uk" else "Кофе > " + kind)}</g:product_type>')
                    out.append(f'<g:product_weight>{w} g</g:product_weight>')
                    out.append(f'<g:shipping_weight>{w} g</g:shipping_weight>')
                    out.append('<g:ships_from_country>UA</g:ships_from_country>')
                    out.append('<g:min_handling_time>0</g:min_handling_time>')
                    out.append('<g:max_handling_time>1</g:max_handling_time>')
                    out.append(f'<g:custom_label_0>{"blend" if p["type"] == "blend" else "mono"}</g:custom_label_0>')
                    out.append('</item>')
            out += ['</channel>', '</rss>', '']
            self.write(f'feed/merchant-{lang}.xml', '\n'.join(out))

    # --- sitemap
    def home_ru(self):
        """Російська головна /ru/index.html: українська головна, перекладена при збірці, щоб у вихідному HTML усе було російською ще до JS.
        1) статичні картки, блоки SEO та «Із блогу», noscript-список — російські (/ru/coffee/…, /ru/blog/…, /ru/kupyty-kavu/…);
        2) тексти з data-i18n / data-i18n-html / -placeholder / -aria / -alt підставляються з ZRN_I18N['ru'] (те саме робить JS у applyStaticI18n);
        3) <title>, опис, canonical, OG, JSON-LD (Organization/WebSite/VideoObject) — російські. Мову далі підтримує JS (initLanguage бере її з адреси /ru/)."""
        h = self.index_src
        t = html.escape(self.ui_txt['ru']['meta.title'], quote=True)
        d = html.escape(self.ui_txt['ru']['meta.desc'], quote=True)
        def sub(pattern, repl):
            nonlocal h
            h, n = re.subn(pattern, lambda m: repl, h, count=1)
            if n != 1:
                fail(f'/ru/: не знайдено в index.html: {pattern}')
        def swap(old, new):
            nonlocal h
            if h.count(old) != 1:
                fail(f'/ru/: фрагмент не знайдено (або їх кілька) в index.html: {old[:70]}')
            h = h.replace(old, new)
        # 1. статичні блоки — російські
        h = replace_between(h, '<!--CAT:GRID:START-->', '<!--CAT:GRID:END-->', render_cards_html(self.cat, 'ru', h, 'mono'), 'CAT:GRID')
        h = replace_between(h, '<!--CAT:BLENDS:START-->', '<!--CAT:BLENDS:END-->', render_cards_html(self.cat, 'ru', h, 'blend'), 'CAT:BLENDS')
        h = replace_between(h, '<!--HOME:SEO:START-->', '<!--HOME:SEO:END-->', home_blocks_html(self.cat, h, 'ru'), 'HOME:SEO')
        h = replace_between(h, '<!--CAT:NOSCRIPT:START-->', '<!--CAT:NOSCRIPT:END-->', noscript_block(self.cat, 'ru'), 'CAT:NOSCRIPT')
        swap('<h2>ZRN Coffee — свіжообсмажена кава</h2>', '<h2>ZRN Coffee — свежеобжаренный кофе</h2>')
        swap('Для замовлення на сайті потрібен JavaScript. Без нього напишіть нам у Telegram:', 'Для заказа на сайте нужен JavaScript. Без него напишите нам в Telegram:')
        swap('<p>Обсмажуємо після замовлення. Доставка Новою Поштою або Укрпоштою. Безкоштовна доставка від', '<p>Обжариваем после заказа. Доставка Новой Почтой или Укрпочтой. Бесплатная доставка от')
        swap('<p><a href="/blog/">Блог</a> · <a href="/calculator/">Калькулятор кави</a></p>', '<p><a href="/ru/blog/">Блог</a> · <a href="/ru/calculator/">Калькулятор кофе</a></p>')
        swap('<p>Пошта: <a href="mailto:', '<p>Почта: <a href="mailto:')
        swap('alt="ZRN Coffee — логотип мікроростерні"', 'alt="ZRN Coffee — логотип микрообжарки"')
        # 2. переклад усіх елементів із data-i18n*
        h, st = to_russian(h, parse_i18n(self.index_src, 'ru'), parse_i18n(self.index_src, 'uk'))
        self.ru_stats = st
        if st['missing']:
            sys.stderr.write('Увага: /ru/: немає російського тексту для ключів: ' + ', '.join(sorted(st['missing'])) + '\n')
        # 3. head
        sub(r'<html lang="uk">', '<html lang="ru">')
        sub(r'<title>[^<]*</title>', f'<title>{t}</title>')
        sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{d}">')
        sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{self.url}/ru/">')
        sub(r'<meta property="og:locale" content="uk_UA">', '<meta property="og:locale" content="ru_RU">')
        sub(r'<meta property="og:locale:alternate" content="ru_RU">', '<meta property="og:locale:alternate" content="uk_UA">')
        sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{t}">')
        sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{d}">')
        sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{self.url}/ru/">')
        sub(r'<meta property="og:image:alt" content="[^"]*">', '<meta property="og:image:alt" content="ZRN Coffee — свежеобжаренный кофе в зёрнах">')
        sub(r'<meta name="twitter:title" content="[^"]*">', f'<meta name="twitter:title" content="{t}">')
        sub(r'<meta name="twitter:description" content="[^"]*">', f'<meta name="twitter:description" content="{d}">')
        sub(r'<meta name="twitter:image:alt" content="[^"]*">', '<meta name="twitter:image:alt" content="ZRN Coffee — свежеобжаренный кофе в зёрнах">')
        h = replace_between(h, '<!--FAQ:LD:START-->', '<!--FAQ:LD:END-->', faq_ld_tag(self.index_src, 'ru'), 'FAQ:LD')
        # JSON-LD головної (@graph): опис Organization / WebSite / VideoObject російською, WebSite.inLanguage = ru
        m = re.search(r'(<script type="application/ld\+json"[^>]*>)(.*?)(</script>)', h, re.S)
        while m and '"@graph"' not in m.group(2):
            m = re.compile(r'(<script type="application/ld\+json"[^>]*>)(.*?)(</script>)', re.S).search(h, m.end())
        if not m:
            fail('/ru/: не знайдено JSON-LD з @graph у index.html')
        graph = json.loads(m.group(2))
        for node in graph['@graph']:
            if node.get('@type') == 'Organization':
                node['description'] = RU_LD['org']
            elif node.get('@type') == 'WebSite':
                node['description'] = RU_LD['site']
                node['inLanguage'] = 'ru'
            elif node.get('@type') == 'VideoObject':
                node['description'] = RU_LD['video']
        h = h[:m.start(2)] + '\n' + json.dumps(graph, ensure_ascii=False, indent=2).replace('</', '<\\/') + '\n' + h[m.end(2):]
        self.write('ru/index.html', h)

    def sitemap(self):
        """sitemap.xml: <lastmod> лише там, де є реальна дата зміни (статті; індекс блогу — найпізніша дата статей).
        <changefreq> і <priority> Google ігнорує, тому їх немає. Зв'язки hreflang збережено."""
        def entry(loc, alts, lastmod=None):
            x = f"  <url>\n    <loc>{loc}</loc>\n"
            if lastmod:
                x += f"    <lastmod>{lastmod}</lastmod>\n"
            for k, v in alts.items():
                x += f'    <xhtml:link rel="alternate" hreflang="{k}" href="{v}"/>\n'
            return x + '  </url>\n'
        sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        ma = {'uk': self.url + '/', 'ru': self.url + '/ru/', 'x-default': self.url + '/'}
        sm += entry(self.url + '/', ma) + entry(self.url + '/ru/', ma)
        for pg in self.landings:
            if pg['slug'] in self.land_sel:
                a = {'uk': self.land_url('uk', pg['slug']), 'ru': self.land_url('ru', pg['slug']), 'x-default': self.land_url('uk', pg['slug'])}
                sm += entry(a['uk'], a) + entry(a['ru'], a)
        for p in self.prods:
            a = {'uk': self.p_url('uk', p['id']), 'ru': self.p_url('ru', p['id']), 'x-default': self.p_url('uk', p['id'])}
            sm += entry(a['uk'], a) + entry(a['ru'], a)
        bi = {'uk': self.blog_idx('uk'), 'ru': self.blog_idx('ru'), 'x-default': self.blog_idx('uk')}
        dates = [a_['updated'] for a_ in self.posts if a_.get('updated')]
        blog_lm = max(dates) if dates else None
        sm += entry(bi['uk'], bi, blog_lm) + entry(bi['ru'], bi, blog_lm)
        for t in self.topics().values():
            a = {'uk': self.topic_url('uk', t['slug']), 'ru': self.topic_url('ru', t['slug']), 'x-default': self.topic_url('uk', t['slug'])}
            sm += entry(a['uk'], a, t['lastmod']) + entry(a['ru'], a, t['lastmod'])
        for a_ in self.posts:
            a = {'uk': self.b_url('uk', a_['id']), 'ru': self.b_url('ru', a_['id']), 'x-default': self.b_url('uk', a_['id'])}
            lm = a_.get('updated')
            sm += entry(a['uk'], a, lm) + entry(a['ru'], a, lm)
        if CW:
            ci = {'uk': f'{self.url}/calculator/', 'ru': f'{self.url}/ru/calculator/', 'x-default': f'{self.url}/calculator/'}
            sm += entry(ci['uk'], ci) + entry(ci['ru'], ci)
        ab = {'uk': self.about_url('uk'), 'ru': self.about_url('ru'), 'x-default': self.about_url('uk')}
        sm += entry(ab['uk'], ab) + entry(ab['ru'], ab)
        for path in ('oferta', 'privacy'):
            sm += entry(f'{self.url}/{path}/', {})
        self.write('sitemap.xml', sm + '</urlset>\n')

    def report(self):
        """Звіт у кінці збірки: довгі заголовки, довжини title сортів, пов'язані статті."""
        long_ = [(k, i, lang, n) for k, i, lang, n, _, _ in self.title_log if n > TITLE_MAX]
        print(f'\n== Заголовки без суфікса довші за {TITLE_MAX} знаків ==')
        for k, i, lang, n in long_:
            print(f'  {k} {i} [{lang}]: {n}')
        if not long_:
            print('  немає')
        print(f'\n== Довжини title сортів (макс. {TITLE_MAX}) ==')
        print('  id          мова  без суфікса  title')
        for k, i, lang, n, t, title in self.title_log:
            if k == 'сорт':
                print(f'  {i:<11} {lang}    {n:>3}          {t:>3}  {title}')
        pt = [(i, lang, t) for k, i, lang, n, t, _ in self.title_log if k == 'стаття' and t > TITLE_MAX]
        print(f'\n  title статей довші за {TITLE_MAX} (навіть без суфікса): ' + (', '.join(f'{i}[{lang}]={t}' for i, lang, t in pt) or 'немає'))
        print('\n== Тематичні сторінки блогу (/blog/tema/) ==')
        self.topics()
        for line in self.topic_log:
            print('  ' + line)
        if self.land_sel:
            names = {p['id']: p['name'] for p in self.prods}
            print('\n== Підбірки /kupyty-kavu/: сорти й перетини ==')
            keys = list(self.land_sel)
            for k in keys:
                print(f'  /{LAND_BASE}/{k + "/" if k else ""}  ({len(self.land_sel[k])}): ' + ', '.join(names[i] for i in self.land_sel[k]))
            print('  Перетин пар (спільні сорти / об\'єднання = схожість за Жаккаром):')
            for i, a in enumerate(keys):
                for b in keys[i + 1:]:
                    A, B = set(self.land_sel[a]), set(self.land_sel[b])
                    jac = len(A & B) * 100 / len(A | B)
                    print(f'    {a or "(усі)"} ∩ {b}: {len(A & B)} із {len(A | B)} = {jac:.0f}%')
                    if jac > 80:
                        sys.stderr.write(f'Увага: підбірки "{a or "kupyty-kavu"}" і "{b}" збігаються на {jac:.0f}% — подборки почти одинаковые, объедините\n')
        print('\n== «Читайте також»: пов\'язані статті ==')
        for aid, rel in self.related_log.items():
            print(f'  {aid}\n      → ' + ', '.join(rel))


CSS = '''/* ZRN Coffee — стилі окремих сторінок сортів і блогу (генерується tools/build.py) */
:root{--bg:#f3ead9;--bg2:#ece0c7;--card:#fdf9f0;--ink:#2a2217;--sub:#6f6150;--gold:#8a6324;--gold-soft:#6b4a1c;--line:rgba(107,74,28,.28);--dark:#211a11;--accent:#a9792f}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:var(--bg)}
body{color:var(--ink);font-family:'Inter',system-ui,sans-serif;line-height:1.6;font-size:16px}
h1,h2,h3{font-family:'Fraunces',Georgia,serif;font-weight:500;letter-spacing:-.01em;line-height:1.2}
a{color:var(--gold-soft)}
.wrap{max-width:1040px;margin:0 auto;padding:0 22px}
.site-head{position:sticky;top:0;z-index:10;background:rgba(243,234,217,.94);backdrop-filter:blur(6px);border-bottom:1px solid var(--line)}
.hd-in{display:flex;align-items:center;gap:18px;min-height:60px}
.hd-logo{display:flex;flex-direction:column;text-decoration:none;color:var(--dark);line-height:1.1}
.hd-logo b{font-family:'Fraunces',Georgia,serif;font-size:1.25rem;letter-spacing:.08em}
.hd-logo span{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--sub)}
.site-head nav{display:flex;gap:4px;margin-left:auto;flex-wrap:wrap}
.site-head nav a,.lang{display:inline-flex;align-items:center;min-height:44px;padding:0 10px;text-decoration:none;color:var(--ink);font-size:.92rem;font-weight:500}
.site-head nav a:hover,.lang:hover{color:var(--gold)}
.lang{border:1px solid var(--line);border-radius:8px;min-width:44px;justify-content:center;font-size:.85rem}
main{padding-top:18px;padding-bottom:60px}
.crumbs{font-size:.85rem;color:var(--sub);margin:6px 0 18px}
.crumbs a{color:var(--sub)}
.p-grid{display:grid;grid-template-columns:1fr;gap:24px;margin-bottom:34px}
@media(min-width:760px){.p-grid{grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start;gap:40px}}
.p-img{width:100%;height:auto;aspect-ratio:1/1;object-fit:cover;border-radius:12px;background:var(--dark);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent) 55%,transparent)}
.kicker{font-size:.78rem;letter-spacing:.08em;text-transform:uppercase;color:var(--gold)}
h1{font-size:clamp(1.7rem,4.6vw,2.4rem);margin:4px 0 8px}
.origin{color:var(--sub);margin-bottom:14px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:18px}
.chip{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px;font-size:.88rem}
.prices{display:flex;gap:28px;margin:6px 0 20px}
.prices div{display:flex;flex-direction:column}
.prices b{font-weight:500;color:var(--sub);font-size:.85rem}
.prices span{font-family:'Fraunces',Georgia,serif;font-size:1.6rem}
.prices small{color:var(--sub);font-size:.78rem}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:0 28px;background:var(--dark);color:#fff;border-radius:10px;text-decoration:none;font-weight:600}
.btn:hover{background:var(--gold-soft)}
.fresh{margin-top:12px;font-size:.88rem;color:var(--sub)}
section{margin:0 0 32px;max-width:70ch}
section.wide{max-width:none}
section h2,.more h2{font-size:1.4rem;margin-bottom:12px}
section p,.article p{margin-bottom:12px;color:var(--sub)}
.note{font-size:.85rem;color:var(--sub)}
.note.strong{color:var(--ink);background:rgba(169,121,47,.08);border-left:3px solid var(--gold);padding:8px 12px;border-radius:0 8px 8px 0;margin:12px 0}
.bars{display:grid;gap:10px;margin-bottom:8px}
.bar{display:grid;grid-template-columns:110px 1fr;gap:12px;align-items:center;font-size:.8rem;letter-spacing:.04em;text-transform:uppercase;color:var(--sub);font-weight:600}
.track{height:6px;background:rgba(42,34,23,.09);border-radius:99px;overflow:hidden}
.fill{height:100%;border-radius:99px;background:linear-gradient(90deg,var(--gold-soft),#b8862f)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.specs{display:grid;grid-template-columns:1fr;gap:0;border:1px solid var(--line);border-radius:10px;background:var(--card);overflow:hidden;margin-bottom:14px}
.specs div{display:flex;gap:12px;padding:11px 16px;border-bottom:1px solid var(--line)}
.specs div:last-child{border-bottom:0}
.specs dt{flex:0 0 150px;color:var(--sub);font-size:.9rem}
.specs dd{font-weight:500}
.dots{display:inline-flex;gap:4px;margin-left:8px;vertical-align:middle}
.dots span{width:9px;height:9px;border-radius:50%;border:1px solid var(--gold);display:inline-block}
.dots span.on{background:var(--gold)}
.ends{display:flex;justify-content:space-between;max-width:150px;font-size:.72rem;color:var(--sub);font-weight:400}
.ends i{font-style:normal}
.brewc{padding:10px 0;border-bottom:1px dashed var(--line)}
.brewc:last-of-type{border-bottom:0}
.brewc p{margin:2px 0 0}
.ticks{list-style:none;display:grid;gap:8px;color:var(--sub)}
.ticks li{padding-left:20px;position:relative}
.ticks li::before{content:'✓';position:absolute;left:0;color:var(--gold-soft);font-weight:700}
.minis{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:14px}
.mini{display:flex;flex-direction:column;gap:4px;text-decoration:none;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px}
.mini:hover{border-color:var(--gold)}
.mini img{width:100%;height:auto;aspect-ratio:1/1;object-fit:cover;border-radius:6px;background:var(--dark)}
.mini span{font-weight:600;font-size:.95rem}
.mini small{color:var(--sub);font-size:.8rem;line-height:1.35}
.mini em{font-style:normal;color:var(--gold-soft);font-size:.82rem}
.allc{margin-top:16px;font-size:.88rem;color:var(--sub)}
.posts{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px;margin:18px 0 34px}
.post{display:flex;flex-direction:column;gap:8px;text-decoration:none;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px}
.post:hover{border-color:var(--gold)}
.post small{font-size:.75rem;letter-spacing:.06em;text-transform:uppercase;color:var(--gold-soft)}
.post h2,.post h3{font-size:1.1rem}
.post p{color:var(--sub);font-size:.9rem;margin:0}
.post span{color:var(--gold-soft);font-size:.9rem;margin-top:auto}
.article{max-width:66ch;margin-bottom:34px}
.article .kicker{display:block}
.article h1{margin-bottom:18px}
.article p{font-size:1rem;line-height:1.75}
.article .btn{margin-top:10px;color:#fff}
.site-foot{border-top:1px solid var(--line);background:var(--bg2);padding:26px 0;font-size:.9rem;color:var(--sub)}
.foot-city{font-size:.82rem;color:var(--sub);margin-top:4px}
.foot-links{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:8px}
.foot-links a{display:inline-flex;align-items:center;min-height:44px;color:var(--sub)}
.btn.ghost{background:transparent;color:var(--dark);border:1px solid var(--line)}
.btn.ghost:hover{background:var(--card);color:var(--dark)}
.nf-wrap{text-align:center;padding-top:56px}
.nf-code{font-family:'Fraunces',Georgia,serif;font-size:clamp(5rem,22vw,9rem);line-height:1;color:var(--gold);opacity:.85;margin-bottom:8px}
.nf h1{margin-bottom:12px}
.nf p{color:var(--sub);max-width:46ch;margin:0 auto 14px}
.nf-btns{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin-top:22px}
.nf-btns .btn{min-width:150px}
.lead{color:var(--sub);max-width:62ch;margin-bottom:22px}
.rev-form{max-width:620px;margin-bottom:34px}
.rv-f{margin:0 0 16px;border:0;padding:0}
.rv-f label,.rv-f legend{display:block;font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;color:var(--sub);margin-bottom:7px;padding:0}
.rv-f input[type=text],.rv-f select,.rv-f textarea{width:100%;font:inherit;font-size:1rem;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 14px;min-height:48px}
.rv-f textarea{resize:vertical;min-height:120px;line-height:1.5}
.rv-f input:focus,.rv-f select:focus,.rv-f textarea:focus{outline:2px solid var(--gold);outline-offset:1px}
.rv-f small{display:block;margin-top:6px;font-size:.8rem;color:var(--sub);line-height:1.4}
.stars{display:inline-flex;flex-direction:row-reverse;justify-content:flex-end;gap:2px}
.stars input{position:absolute;opacity:0;width:1px;height:1px}
.stars label{margin:0;padding:0 3px;font-size:2.3rem;line-height:1;color:#cdbf9f;cursor:pointer;text-transform:none;letter-spacing:0;min-width:44px;min-height:48px;display:inline-flex;align-items:center;justify-content:center}
.stars input:checked~label,.stars label:hover,.stars label:hover~label{color:#c89640}
.stars input:focus-visible+label{outline:2px solid var(--gold);border-radius:6px}
.rv-check{display:flex;gap:10px;align-items:flex-start;font-size:.88rem;color:var(--sub);line-height:1.45;margin:4px 0 16px;cursor:pointer}
.rv-check input{width:20px;height:20px;flex:none;margin-top:1px;accent-color:var(--gold-soft)}
.rv-check a{color:var(--gold-soft);text-decoration:underline}
.rv-hp{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}
.rv-err{background:rgba(193,67,42,.09);color:#9c3b26;border:1px solid rgba(193,67,42,.3);border-radius:8px;padding:10px 14px;font-size:.9rem;margin:0 0 14px}
.rev-form .btn{width:100%;border:0;cursor:pointer;font:inherit;font-weight:600}
.rev-form .btn:disabled{opacity:.6;cursor:wait}
.rev-thanks{max-width:560px;margin:10px 0 40px}
.rev-thanks h2{font-size:1.6rem;margin-bottom:10px}
.rev-thanks p{color:var(--sub);margin-bottom:14px}
.st-form{max-width:460px;margin-bottom:34px}
.st-form .btn{width:100%;border:0;cursor:pointer;font:inherit;font-weight:600}
.st-form .btn:disabled{opacity:.6;cursor:wait}
.st-form input{letter-spacing:.04em}
.st-forget{margin:14px 0 0;font-size:.82rem}
.st-forget a{color:var(--sub);text-decoration:underline}
.st-res{max-width:720px;margin:0 0 44px}
.st-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 18px}
.st-head{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 16px;align-items:baseline;margin-bottom:18px}
.st-num{font-family:'Fraunces',Georgia,serif;font-size:1.5rem;color:var(--dark)}
.st-date{color:var(--sub);font-size:.9rem}
.st-tl{list-style:none;margin:0 0 18px;padding:0;display:flex;gap:0;counter-reset:s}
.st-tl li{flex:1;position:relative;text-align:center;font-size:.78rem;color:var(--sub);padding-top:0}
.st-tl li::before{content:"";position:absolute;top:15px;left:-50%;width:100%;height:2px;background:var(--line);z-index:0}
.st-tl li:first-child::before{display:none}
.st-tl li.done::before,.st-tl li.cur::before{background:var(--gold)}
.st-dot{position:relative;z-index:1;display:inline-flex;align-items:center;justify-content:center;width:32px;height:32px;border-radius:50%;background:var(--bg);border:2px solid var(--line);font-weight:600;font-size:.85rem;color:var(--sub)}
.st-tl li.done .st-dot{background:var(--gold);border-color:var(--gold);color:#fff}
.st-tl li.cur .st-dot{border-color:var(--gold);color:var(--dark);box-shadow:0 0 0 4px rgba(201,162,77,.22)}
.st-tl li.cur .st-lb{color:var(--dark);font-weight:600}
.st-lb{display:block;margin-top:6px;line-height:1.25}
.st-banner{background:rgba(201,162,77,.14);border-radius:10px;padding:14px 16px;font-weight:600;margin-bottom:16px;color:var(--dark)}
.st-banner.st-bad{background:rgba(193,67,42,.1);color:#9c3b26}
.st-track{background:rgba(201,162,77,.14);border-radius:10px;padding:12px 16px;margin-bottom:16px;color:var(--dark)}
.st-sub{color:var(--sub);font-size:.88rem;margin-top:3px}
.st-note{border-left:3px solid var(--gold);padding:4px 0 4px 14px;margin:0 0 16px;color:var(--dark)}
.st-note b{display:block;font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;color:var(--sub);margin-bottom:3px}
.st-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
.st-box{border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.st-box h3{margin:0 0 6px;font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;color:var(--sub);font-weight:600}
.st-box p{margin:0 0 6px;font-size:.92rem;line-height:1.45}
.st-ttn{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.st-copy{font:inherit;font-size:.78rem;padding:3px 10px;border:1px solid var(--line);border-radius:999px;background:transparent;color:var(--dark);cursor:pointer}
.st-link{display:inline-block;color:var(--gold-soft);text-decoration:underline;font-size:.88rem;margin-top:2px}
.st-items ul{margin:0 0 8px;padding-left:18px;font-size:.92rem}
.st-items li{margin:2px 0}
.st-total{font-weight:600}
.st-auto{color:var(--sub);font-size:.8rem;margin:12px 0 0}
.st-act{display:flex;flex-wrap:wrap;gap:10px;margin-top:18px}
.st-act .btn{flex:1 1 140px;text-align:center;border:0;cursor:pointer;font:inherit;font-weight:600}
.st-act .btn.ghost{border:1px solid var(--line)}
@media(max-width:560px){.st-grid{grid-template-columns:1fr}.st-tl li{font-size:.6rem;padding:0;letter-spacing:-.01em;overflow-wrap:normal;hyphens:none}.st-dot{width:28px;height:28px}.st-tl li::before{top:13px}.st-card{padding:18px 12px}}
@media(max-width:560px){.hd-logo span{display:none}.site-head nav a{padding:0 7px;font-size:.85rem}.specs div{flex-direction:column;gap:2px}.specs dt{flex:none}.bar{grid-template-columns:96px 1fr}}
'''


def main():
    cat = apply_sheet(load())
    index_src = build_index(cat)
    site = Site(cat, index_src)
    site.product_pages()
    site.land_pages()
    site.blog_pages()
    site.topic_pages()
    site.about_pages()
    site.review_pages()
    site.status_pages()
    site.calc_pages()
    site.subscription_pages()
    site.page_404()
    site.short_links()
    site.home_ru()
    site.merchant_feed()
    site.sitemap()
    site.report()
    site.write('pages.css', CSS + SB_CSS + GAL_CSS + BLOG_CSS + LAND_CSS + TOPIC_CSS + ABOUT_CSS + SOC_CSS + (CW.CALC_CSS if CW else ''))
    if CW:
        site.write('calc.js', CW.js())
    # версії для скидання кешу браузера й Cloudflare: ?v=хеш змінюється разом із вмістом
    pv = _hl.md5(site.out['pages.css'].encode('utf-8')).hexdigest()[:8]
    cv = _hl.md5(site.out['calc.js'].encode('utf-8')).hexdigest()[:8] if 'calc.js' in site.out else ''
    for k, v in list(site.out.items()):
        if k.endswith('.html') and isinstance(v, str):
            v2 = v.replace('href="/pages.css"', 'href="/pages.css?v=%s"' % pv)
            if cv:
                v2 = v2.replace('src="/calc.js"', 'src="/calc.js?v=%s"' % cv)
            site.out[k] = v2
    # прибираємо застарілі сторінки сортів/статей, яких більше немає в catalog.json
    keep = set(site.out)
    for base in ('coffee', 'blog', 'ru/coffee', 'ru/blog'):
        root = os.path.join(ROOT, base)
        if not os.path.isdir(root):
            continue
        for d in os.listdir(root):
            f = os.path.join(root, d, 'index.html')
            rel = os.path.relpath(f, ROOT).replace(os.sep, '/')
            if os.path.exists(f) and rel not in keep:
                os.remove(f)
                try:
                    os.rmdir(os.path.dirname(f))
                except OSError:
                    pass
    # застарілі тематичні сторінки блогу (кластер став меншим за поріг або slug змінився)
    for base in (TOPIC_BASE, 'ru/' + TOPIC_BASE):
        troot = os.path.join(ROOT, base)
        if not os.path.isdir(troot):
            continue
        for d in os.listdir(troot):
            f = os.path.join(troot, d, 'index.html')
            rel = os.path.relpath(f, ROOT).replace(os.sep, '/')
            if os.path.exists(f) and rel not in keep:
                os.remove(f)
                try:
                    os.rmdir(os.path.dirname(f))
                except OSError:
                    pass
        try:
            os.rmdir(troot)
        except OSError:
            pass
    # застарілі підбірки (видалені з landings.json)
    for base in (LAND_BASE, 'ru/' + LAND_BASE):
        broot = os.path.join(ROOT, base)
        if not os.path.isdir(broot):
            continue
        for dp, dns, fns in os.walk(broot, topdown=False):
            rel = os.path.relpath(os.path.join(dp, 'index.html'), ROOT).replace(os.sep, '/')
            if 'index.html' in fns and rel not in keep:
                os.remove(os.path.join(dp, 'index.html'))
            try:
                os.rmdir(dp)
            except OSError:
                pass
    for rel, content in site.out.items():
        full = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, 'w', encoding='utf-8').write(content)
    print(f'Готово: ціни — {"з таблиці" if os.environ.get("ZRN_OFFLINE") != "1" else "з catalog.json"}; сортів {len(cat["products"])}, статей {len(cat["posts"])}, файлів згенеровано {len(site.out)} + index.html')


if __name__ == '__main__':
    main()
