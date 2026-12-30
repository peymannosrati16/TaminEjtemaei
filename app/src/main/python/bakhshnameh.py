# -*- coding: utf-8 -*-
"""بخشنامه‌یار: خواندن بخشنامه‌ها و مقررات از سایت اداره کل روابط کار.
اجرا:  python bakhshnameh.py    (فقط پایتون ۳، بدون نصب هیچ بسته‌ای)
"""
import json, os, re, secrets, ssl, threading, time, webbrowser
from datetime import datetime
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urljoin, urlsplit, unquote, quote
from urllib.request import Request, urlopen

BASE = os.environ.get("BKH_BASE", "https://rkj.mcls.gov.ir")
INDEX = "/fa/moghararaat"
DELAY = float(os.environ.get("BKH_DELAY", "1"))
MAX_PAGES = 40
TOKEN = secrets.token_hex(16)

def q(path):
    return quote(path, safe="/:?&=%#.-_~")

# دسته‌ها: (نام، کلمه‌هایی که باید در متن لینک منو باشد، آدرس پشتیبان)
CATEGORIES = [
    ("بخشنامه‌های مزدی", "بخشنامه های مزدی", None),
    ("سایر بخشنامه‌ها", "سایر بخشنامه", q("/fa/moghararaat/bakhshnameha/bakhshnamehsayer-سایر-بخشنامه-ها")),
    ("دستورالعمل‌های روابط کار", "دستورالعمل های روابط کار", q("/fa/moghararaat/dastoorolamal/dastoorolamalrkj-دستورالعمل-های-روابط-کار")),
    ("دستورالعمل‌های جبران خدمت", "دستورالعمل های جبران", None),
    ("دستورالعمل‌های بیمه بیکاری", "دستورالعمل های بیمه", None),
    ("سایر دستورالعمل‌ها", "سایر دستورالعمل", None),
    ("قوانین", "=قوانین", None),
    ("آیین‌نامه‌ها", "=آیین نامه ها", None),
    ("تصویب‌نامه‌ها", "=تصویب نامه ها", None),
    ("نظریات مشورتی", "نظریات مشورتی", None),
    ("آرای دیوان عالی کشور", "دیوان عالی", None),
    ("آرای دیوان عدالت (عمومی)", "هیات عمومی دیوان", None),
    ("آرای دیوان عدالت (تخصصی)", "هیات تخصصی دیوان", None),
]

TOPICS = [
    ("مزد و مزایا", ["مزد", "دستمزد", "حقوق", "عیدی", "پاداش", "سنوات", "مسکن", "حق اولاد", "بن "]),
    ("قرارداد کار", ["قرارداد"]),
    ("بیمه بیکاری", ["بیکاری", "مقرری"]),
    ("طبقه‌بندی مشاغل", ["طبقه بندی", "مشاغل"]),
    ("شرکت‌های خدماتی و پیمانکاری", ["خدماتی", "پیمانکار"]),
    ("مراجع حل اختلاف", ["دادرسی", "حل اختلاف", "هیات تشخیص", "دادخواست", "سازش"]),
    ("مرخصی و ساعت کار", ["مرخصی", "ساعت کار", "اضافه کار", "تعطیل", "دورکاری"]),
    ("تشکل‌ها", ["تشکل", "شورای اسلامی", "انجمن صنفی", "نماینده کارگر"]),
]

def norm(s):
    s = (s or "").replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    s = s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    return re.sub(r"\s+", " ", s).strip()

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.cur = [], None
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            a = dict(attrs)
            self.cur = [a.get("href") or "", [], a.get("title") or ""]
    def handle_data(self, data):
        if self.cur:
            self.cur[1].append(data)
    def handle_endtag(self, tag):
        if tag == "a" and self.cur:
            href, text, title = self.cur
            self.links.append((href.strip(), norm("".join(text)) or norm(title)))
            self.cur = None

def fetch_links(url, insecure):
    ctx = ssl._create_unverified_context() if insecure else None
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 BakhshnamehYar/1.0", "Accept-Language": "fa"})
    last = None
    for attempt in range(3):
        try:
            with urlopen(req, timeout=40, context=ctx) as r:
                raw = r.read(8_000_000)
            p = Links()
            p.feed(raw.decode("utf-8", "replace"))
            time.sleep(DELAY)
            out = []
            for href, text in p.links:
                if not href or href.startswith(("#", "javascript", "mailto", "tel")):
                    continue
                full = urljoin(url, href)
                s = urlsplit(full)
                if s.scheme in ("http", "https") and s.netloc == urlsplit(BASE).netloc:
                    out.append((full, text))
            return out
        except Exception as e:
            last = e
            time.sleep(DELAY * 2)
    raise last

MONTHS = "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند".split()

def upload_date(html):
    """تاریخ بارگذاری را از صفحه اطلاعات فایل می‌خواند (مثل ۱۳۹۴/۰۵/۱۸)."""
    t = re.sub(r"<[^>]+>|&nbsp;", " ", html)
    t = norm(re.sub(r"[\u064b-\u065f]", "", t)).replace("امرداد", "مرداد")
    m = re.search(r"تاریخ بارگذاری\s*:?\s*(\d{1,2}) (%s) (1[34]\d\d)" % "|".join(MONTHS), t)
    return "%s/%02d/%02d" % (m.group(3), MONTHS.index(m.group(2)) + 1, int(m.group(1))) if m else ""

def add_dates(insecure):
    ctx = ssl._create_unverified_context() if insecure else None
    with lock:
        todo = [(k, v["url"]) for k, v in state["items"].items() if "date" not in v and "/filepool/" in v["url"]]
    todo.sort(key=lambda x: -doc_num(x[0]))  # تازه‌ترین فایل‌ها اول
    fails = 0
    for n, (k, url) in enumerate(todo, 1):
        state["step"] = "خواندن تاریخ سندها %d از %d" % (n, len(todo))
        try:
            with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 BakhshnamehYar/1.2"}), timeout=30, context=ctx) as r:
                date = upload_date(r.read(600_000).decode("utf-8", "replace"))
            fails = 0
        except Exception:
            fails += 1
            if fails >= 5:
                return "خواندن تاریخ‌ها قطع شد؛ دوباره به‌روزرسانی کنید"
            continue
        with lock:
            it = state["items"][k]
            it["date"] = date
            it["year"] = date[:4] or it["year"]
            if n % 20 == 0 or n == len(todo):
                save()
        time.sleep(DELAY * 0.3)
    return ""

def doc_num(k):
    return int(k[1:]) if re.fullmatch(r"f\d+", k) else 0

def is_doc(url):
    p = unquote(urlsplit(url).path).lower()
    return "/filepool/" in p or p.endswith((".pdf", ".doc", ".docx", ".zip", ".rar", ".xls", ".xlsx"))

def doc_key(url):
    p = unquote(urlsplit(url).path)
    m = re.search(r"/filepool/(\d+)", p)
    return "f" + m.group(1) if m else p

def title_of(url, text):
    if len(text) > 4 and text not in ("دانلود", "دانلود فایل", "مشاهده", "ادامه مطلب"):
        return text
    slug = unquote(urlsplit(url).path).rstrip("/").split("/")[-1]
    return norm(slug.replace("-", " ").replace("_", " ")) or text

def year_of(title):
    t = norm(title)
    m = re.search(r"(1[34]\d\d)/\d{1,2}/\d{1,2}", t) or re.search(r"\d{1,2}/\d{1,2}/(1[34]\d\d)", t) \
        or re.search(r"(?:سال|مصوب|مورخ)\s*(1[34]\d\d)(?!\d)", t)
    return m.group(1) if m else ""

def topics_of(title):
    t = norm(title) + " "
    return [name for name, words in TOPICS if any(w in t for w in words)] or ["متفرقه"]

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "bakhshnameh_data.json")
state = {"items": {}, "updated": "", "errors": [], "busy": False, "step": ""}
lock = threading.Lock()

def load():
    try:
        with open(DATA, encoding="utf-8") as f:
            d = json.load(f)
        state["items"], state["updated"] = d.get("items", {}), d.get("updated", "")
    except FileNotFoundError:
        pass
    except Exception as e:
        os.replace(DATA, DATA + ".broken")
        state["errors"] = ["فایل ذخیره خراب بود و کنار گذاشته شد: %s" % e]

def save():
    with open(DATA + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"items": state["items"], "updated": state["updated"]}, f, ensure_ascii=False)
    os.replace(DATA + ".tmp", DATA)

def page_variant(current, other):
    a, b = urlsplit(current), urlsplit(other)
    return unquote(a.path).rstrip("/") == unquote(b.path).rstrip("/") and bool(re.search(r"(^|&)(p\d*|page)=\d+", b.query))

def refresh(insecure=False):
    errors, found = [], {}
    try:
        state["step"] = "خواندن فهرست دسته‌ها"
        menu, common = [], set()
        for path in (INDEX, "/"):
            try:
                links = fetch_links(BASE + path, insecure)
                menu += links
                common |= {doc_key(u) for u, _ in links if is_doc(u)}  # لینک‌های ثابت منو
            except Exception as e:
                errors.append("%s: %s" % (path, e))
        if not menu:
            return
        for name, label, fallback in CATEGORIES:
            exact = label.startswith("=")
            label = label.lstrip("=")
            url = next((u for u, t in menu if not is_doc(u) and (t == label if exact else label in t)), None)
            url = url or (BASE + fallback if fallback else None)
            if not url:
                errors.append("دسته «%s» در منوی سایت پیدا نشد" % name)
                continue
            todo, done, count = [url], set(), 0
            while todo and len(done) < MAX_PAGES:
                page = todo.pop(0)
                if page in done:
                    continue
                done.add(page)
                state["step"] = "%s، صفحه %d" % (name, len(done))
                try:
                    links = fetch_links(page, insecure)
                except Exception as e:
                    errors.append("%s: %s" % (name, e))
                    continue
                for u, text in links:
                    if is_doc(u):
                        k = doc_key(u)
                        if k not in common:
                            count += 1
                            found.setdefault(k, {"url": u, "title": title_of(u, text), "cats": []})
                            if name not in found[k]["cats"]:
                                found[k]["cats"].append(name)
                    elif page_variant(url, u) and u not in done:
                        todo.append(u)
            if todo:
                errors.append("دسته «%s» بیش از %d صفحه دارد؛ بقیه خوانده نشد" % (name, MAX_PAGES))
            if not count:
                errors.append("در دسته «%s» سندی پیدا نشد" % name)
        with lock:
            first = not state["items"]
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            for k, v in found.items():
                old = state["items"].get(k, {})
                state["items"][k] = dict(v, year=year_of(v["title"]), topics=topics_of(v["title"]),
                                         new=old.get("new", not first and not old),
                                         fav=old.get("fav", False), seen=old.get("seen", now))
                if "date" in old:
                    state["items"][k]["date"] = old["date"]
                    state["items"][k]["year"] = old["date"][:4] or state["items"][k]["year"]
            if found:
                state["updated"] = now
                save()
        msg = add_dates(insecure)
        if msg:
            errors.append(msg)
    except Exception as e:
        errors.append(str(e))
    finally:
        state["errors"], state["busy"], state["step"] = errors, False, ""

PAGE = r"""<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>بخشنامه‌یار</title>
<style>
:root{--bg:#f4f5f7;--card:#fff;--tx:#1c2430;--mu:#687385;--ac:#0f6e62;--bd:#dfe3e8}
@media(prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b212a;--tx:#e8ecf1;--mu:#9aa6b5;--ac:#3fb8a5;--bd:#2c3541}}
body{margin:0;font-family:Vazirmatn,Tahoma,sans-serif;background:var(--bg);color:var(--tx);line-height:1.9}
main{max-width:860px;margin:auto;padding:14px}h1{font-size:1.3rem;margin:.3rem 0}
button,select,input{font:inherit;color:inherit;background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:7px 12px}
#go{background:var(--ac);color:#fff;border:0}.bar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}#s{flex:1;min-width:180px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin:8px 0;display:flex;gap:10px}
.card div{flex:1}a{color:var(--tx);text-decoration:none;font-weight:bold}small{color:var(--mu);display:block}
.new{background:var(--ac);color:#fff;border-radius:6px;padding:0 6px;font-size:.75rem;margin-left:6px}
#err{color:#c0552f;font-size:.85rem;white-space:pre-wrap}
</style><main>
<h1>بخشنامه‌یار</h1><small id="st"></small>
<div class="bar"><button id="go">🔄 به‌روزرسانی از سایت</button><button id="read">همه را خواندم</button>
<label><input type="checkbox" id="ins"> نادیده گرفتن خطای گواهی امنیتی</label></div>
<div class="bar"><input id="s" placeholder="جست‌وجو در عنوان یا شماره"><select id="c"></select><select id="t"></select><select id="y"></select>
<select id="f"><option value="">همه</option><option value="new">فقط جدیدها</option><option value="fav">نشان‌شده‌ها</option></select></div>
<details><summary id="es"></summary><div id="err"></div></details><small id="n"></small><div id="list"></div></main>
<script>
const $=i=>document.getElementById(i),T="__TOKEN__";let D={items:{}},last="";
const nm=s=>s.replace(/ي/g,"ی").replace(/ك/g,"ک").replace(/\u200c/g," ").replace(/[۰-۹]/g,d=>"۰۱۲۳۴۵۶۷۸۹".indexOf(d));
function el(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e}
function opts(id,all,vals){const s=$(id),v=s.value,extra=id=="y"?[new Option("از ۱۴۰۴ تا امروز","recent")]:[];s.replaceChildren(new Option(all,""),...extra,...vals.map(x=>new Option(x,x)));s.value=vals.includes(v)||(v=="recent"&&id=="y")?v:""}
const key=i=>i.date||(i.year?i.year+"/00/00":""),num=k=>+k.slice(1)||0;
function draw(){const all=Object.entries(D.items),q=nm($("s").value),c=$("c").value,t=$("t").value,y=$("y").value,f=$("f").value;
 const r=all.filter(([k,i])=>(!q||nm(i.title).includes(q))&&(!c||i.cats.includes(c))&&(!t||i.topics.includes(t))&&(!y||(y=="recent"?i.year>="1404":i.year==y))&&(!f||i[f]))
  .sort((a,b)=>key(b[1]).localeCompare(key(a[1]))||num(b[0])-num(a[0]));
 $("n").textContent=all.length?r.length+" مورد":"هنوز چیزی دریافت نشده. دکمه به‌روزرسانی را بزنید.";
 $("list").replaceChildren(...r.map(([k,i])=>{const card=el("section","","card"),d=el("div"),a=el("a",i.title),b=el("button",i.fav?"★":"☆");
  a.href=i.url;a.target="_blank";a.rel="noopener";if(i.new)d.append(el("span","جدید","new"));d.append(a,el("small",[i.date?"تاریخ انتشار در سایت: "+i.date:i.year,...i.cats,...i.topics].filter(Boolean).join(" · ")));
  b.onclick=()=>post("/fav",{k});card.append(d,b);return card}))}
async function get(){D=await(await fetch("/data?t="+T)).json();
 $("go").disabled=D.busy;$("st").textContent=D.busy?"در حال دریافت: "+D.step:(D.updated?"آخرین به‌روزرسانی: "+D.updated:"");
 $("es").textContent=D.errors.length?"⚠️ "+D.errors.length+" هشدار (برای دیدن بزنید)":"";$("err").textContent=D.errors.join("\n");
 const sig=D.updated+JSON.stringify(Object.values(D.items).map(i=>[i.new,i.fav,i.date]));
 if(sig!==last){last=sig;const v=Object.values(D.items),u=a=>[...new Set(a)].filter(Boolean).sort();
  opts("c","همه دسته‌ها",u(v.flatMap(i=>i.cats)));opts("t","همه موضوع‌ها",u(v.flatMap(i=>i.topics)));opts("y","همه سال‌ها",u(v.map(i=>i.year)).reverse());draw()}
 if(D.busy)setTimeout(get,1500)}
async function post(p,b){await fetch(p,{method:"POST",headers:{"X-Token":T},body:JSON.stringify(b||{})});get()}
$("go").onclick=()=>post("/refresh",{insecure:$("ins").checked});$("read").onclick=()=>post("/read");
["s","c","t","y","f"].forEach(i=>$(i).oninput=draw);get();
</script></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def send(self, body, kind, code=200):
        b = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def local(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
    def do_GET(self):
        if not self.local():
            return self.send("", "text/plain", 403)
        if self.path == "/":
            return self.send(PAGE.replace("__TOKEN__", TOKEN), "text/html")
        if self.path == "/data?t=" + TOKEN:
            with lock:
                return self.send(json.dumps(state, ensure_ascii=False), "application/json")
        self.send("", "text/plain", 404)
    def do_POST(self):
        if not self.local() or self.headers.get("X-Token") != TOKEN:
            return self.send("", "text/plain", 403)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        with lock:
            if self.path == "/refresh" and not state["busy"]:
                state["busy"], state["errors"] = True, []
                threading.Thread(target=refresh, args=(bool(body.get("insecure")),), daemon=True).start()
            elif self.path == "/fav" and body.get("k") in state["items"]:
                it = state["items"][body["k"]]
                it["fav"] = not it["fav"]
                save()
            elif self.path == "/read":
                for it in state["items"].values():
                    it["new"] = False
                save()
        self.send("{}", "application/json")

_url = None

def start(datadir):
    """اجرا داخل اپ اندروید: سرور را در پس‌زمینه بالا می‌آورد و آدرس را برمی‌گرداند."""
    global _url, DATA
    if not _url:
        DATA = os.path.join(datadir, "bakhshnameh_data.json")
        load()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _url = "http://127.0.0.1:%d/" % srv.server_port
    return _url

def main():
    load()
    for port in range(8765, 8785):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), H)
            break
        except OSError:
            continue
    else:
        raise SystemExit("پورت آزاد پیدا نشد")
    url = "http://127.0.0.1:%d/" % port
    print("Open:", url)
    if not os.environ.get("BKH_NOBROWSER"):
        threading.Timer(1, webbrowser.open, [url]).start()
    srv.serve_forever()

if __name__ == "__main__":
    main()
