"""Bot Telegram: calendrier USD + news (RSS) + bias XAUUSD / Nasdaq / US30 / DXY."""
import csv, io, json, os, re, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone

CALENDAR = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            "daily-treasury-rates.csv/{y}/all?type={t}&field_tdr_date_value={y}&page&_format=csv")
HOURS = float(os.getenv("HOURS_BEFORE", "3"))
IMPACTS = {"High", "Medium"}
STATE = "sent.json"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")

def change(kind, column, days=10):
    """Tbeddil (b points %) f akhir `days` jours de cotation (data: US Treasury)."""
    year = datetime.now(timezone.utc).year
    vals = {}
    for y in (year, year - 1):
        for row in csv.DictReader(io.StringIO(get(TREASURY.format(y=y, t=kind)))):
            row = {k.strip().lower(): v for k, v in row.items() if k}
            if row.get(column):
                vals[datetime.strptime(row["date"], "%m/%d/%Y")] = float(row[column])
        if len(vals) > days:      # f bdyat l 3am n7tajo l 3am li fat
            break
    dates = sorted(vals)
    return vals[dates[-1]] - vals[dates[-1 - days]], f"{dates[-1]:%Y-%m-%d}"

def background_bias():
    try:
        d2, date = change("daily_treasury_yield_curve", "2 yr")        # yield 2 ans: chno kayntder souq mn Fed
        real, _ = change("daily_treasury_real_yield_curve", "10 yr")  # real yield 10 ans
    except Exception as e:
        return f"Bias: ma qditch njib data dyal yields ({type(e).__name__})."
    sig = [1 if x > 0.05 else -1 if x < -0.05 else 0 for x in (d2, real)]
    if sig == [1, 1]:
        gold, ndx = "BEARISH", "pression l ta7t"
    elif sig == [-1, -1]:
        gold, ndx = "BULLISH", "da3m l fo9"
    else:
        gold, ndx = "NEUTRE (l indicateurs ma ttafqouch)", "neutre"
    return (f"Bias (yields, 10 jours, data {date}):\n"
            f"2Y: {d2:+.2f} | Real 10Y: {real:+.2f}\n"
            f"Dhahab: {gold}\nNasdaq: {ndx}")

def scenarios(title):
    t = title.lower()
    if any(k in t for k in ("speaks", "fomc", "federal funds", "testifies", "minutes")):
        return "Hawkish: USD tal3, dhahab/Nasdaq habtin.\nDovish: l 3eks."
    # hna ra9m kbir = iqtisad d3if
    weak_if_high = any(k in t for k in ("unemployment", "jobless"))
    known = ("cpi", "ppi", "pce", "employment", "payroll", "earnings", "gdp", "pmi",
             "retail", "jolts", "sentiment", "confidence", "durable", "home sales")
    if not weak_if_high and not any(k in t for k in known):
        return "Ma 3ndich qa3ida l had l khbar: chouf reaction dyal DXY o 2Y."
    up = "Actual > forecast: USD tal3, dhahab habet."
    down = "Actual < forecast: USD habet, dhahab tal3."
    if weak_if_high:
        up, down = "Actual > forecast: USD habet, dhahab tal3.", "Actual < forecast: USD tal3, dhahab habet."
    return f"{up}\n{down}\nNasdaq: ghaliban m3a dhahab, illa ila kan khouf mn recession."

def due(events, now, sent):
    out = []
    for e in events:
        if e.get("country") != "USD" or e.get("impact") not in IMPACTS:
            continue
        when = datetime.fromisoformat(e["date"]).astimezone(timezone.utc)
        key = f"{e['title']}|{e['date']}"
        if key not in sent and timedelta(0) < when - now <= timedelta(hours=HOURS):
            out.append((when, key, e))
    return sorted(out, key=lambda x: x[0])

# ---------------------------------------------------------------- NEWS ----
# (smiya, RSS, tiqa: 3 = rasmi, 2 = moustaqir, 1 = analyst). Bddel kif bghiti.
SOURCES = [
    ("Fed", "https://www.federalreserve.gov/feeds/press_all.xml", 3),
    ("White House", "https://www.whitehouse.gov/news/feed/", 2),
    ("Trump (Truth Social)", "https://trumpstruth.org/feed", 1),  # site ghayr rasmi
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", 2),
    ("CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html", 2),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", 2),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", 2),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", 2),
    ("CNBC World", "https://www.cnbc.com/id/100727362/device/rss/rss.html", 2),
]
ASSETS = ["XAU", "DXY", "NDX", "US30"]
NAMES = {"XAU": "XAUUSD", "DXY": "DXY", "NDX": "Nasdaq", "US30": "US30"}
STORE_MIN = 1.5      # a9al mn hadchi ma kayd5ol l bias
ALERT_MIN = 2.5      # 9wwet l khbar bach ykoun alert
BIAS_MIN = 5.0       # net bach ykoun BULLISH / BEARISH
WINDOW_H, HALF_LIFE_H, MAX_ALERTS = 24, 6.0, 5

HAWK = {"XAU": -1, "DXY": 1, "NDX": -1, "US30": -1}
DOVE = {"XAU": 1, "DXY": -1, "NDX": 1, "US30": 1}
RISK_OFF = {"XAU": 1, "DXY": 1, "NDX": -1, "US30": -1}
RISK_ON = {"XAU": -1, "DXY": -1, "NDX": 1, "US30": 1}
STRONG = {"XAU": -1, "DXY": 1, "US30": 1}
WEAK = {"XAU": 1, "DXY": -1}
TARIFF = {"XAU": 1, "DXY": 1, "NDX": -1, "US30": -1}
RELIEF = {"XAU": -1, "NDX": 1, "US30": 1}
BEAT = {"NDX": 1, "US30": 1}
MISS = {"NDX": -1, "US30": -1}

# (regex, wasf, ta2tir, we9n, group). Fi group: awwal match ghir li kay7seb.
RULES = [
    (r"rate hikes?|raises? (interest )?rates?|hikes? (interest )?rates?|hawkish|higher for longer|"
     r"further tightening|hotter[- ]than[- ]expected|inflation (rises|rose|accelerat\w+|surg\w+|jumps?|jumped)",
     "Hawkish / inflation tal3a", HAWK, 3, None),
    (r"rate cuts?|cuts? (interest )?rates?|dovish|quantitative easing|policy easing|"
     r"cooler[- ]than[- ]expected|inflation (cools|cooled|eases|eased|slows|slowed|falls|fell|declin\w+)",
     "Dovish / inflation habta", DOVE, 3, None),
    (r"payrolls? (rise|rose|beat|jump\w*|surg\w+)|unemployment (falls|fell|drops|dropped)|"
     r"retail sales (rise|rose|jump\w*|beat)|(gdp|economy) (grew|beats?|accelerat\w+)|better than expected",
     "Data qwia", STRONG, 2, None),
    (r"payrolls? (fall|fell|drop\w*|declin\w+|miss\w*|shrink\w*)|unemployment (rises|rose|jumps?|climbs?)|"
     r"jobless claims (rise|rose|jump\w*|surge\w*)|layoffs|recession|(gdp|economy) (contracts?|shrinks?|slows?|misses?)|"
     r"weaker than expected|retail sales (fall|fell|drop\w*|miss\w*)",
     "Data d3ifa", WEAK, 2, None),
    (r"missiles?|air ?strikes?|invasion|invades?|(tensions?|conflict|war|strikes?|fighting|hostilities) (escalat\w+|intensif\w+)|escalat\w+ (tensions?|conflict|war|strikes?|fighting|hostilities|attacks?)|drone strikes?|retaliat\w+|strait of hormuz|blockade|"
     r"nuclear (test|strike|threat\w*)|military strike", "Tawattur geopolitique", RISK_OFF, 3, None),
    (r"\bwar\b|attacks?\b|explosions?|nuclear|terror\w*|troops", "Dkr 7arb / hojoum", RISK_OFF, 1, None),
    (r"ceasefire|cease-fire|peace (deal|talks|agreement)|(?<!trade )truce|de-escalat\w+|hostages? (released|freed)",
     "Tahdi2a geopolitique", RISK_ON, 3, None),
    (r"tariffs? (cut|cuts|pause\w*|delay\w*|removed|lifted|rolled back|exempt\w*)|sanctions (lifted|eased|relief)",
     "Takhfif tariffs", RELIEF, 3, "tariff"),
    (r"trade (deal|agreement|truce)", "Trade deal", RELIEF, 2, "tariff"),
    (r"tariffs?|trade war|import dut(y|ies)|sanctions", "Tariffs / sanctions", TARIFF, 2, "tariff"),
    (r"bank (failure|collapse|run)|sovereign default|debt ceiling|government shutdown|credit downgrade|downgrades? (the )?u\.?s",
     "Khatar mali", RISK_OFF, 2, None),
    (r"oil (prices )?(surge\w*|jump\w*|soar\w*|spik\w+|rall\w+)", "Naft tal3", HAWK, 1, None),
    (r"(beats?|tops?) (earnings|estimates|expectations)|record (revenue|profit)|raises? (guidance|outlook)",
     "Nata2ij qwia", BEAT, 2, None),
    (r"misses? (earnings|estimates|expectations)|cuts? (guidance|outlook)|profit warning",
     "Nata2ij d3ifa", MISS, 2, None),
    (r"central banks? (buy\w*|purchas\w+)", "Banks markaziya kat chri dhahab", {"XAU": 1}, 2, None),
    (r"dollar (surge\w*|rall\w+|jump\w*|strengthen\w*)", "Dollar tal3", {"DXY": 1, "XAU": -1}, 1, None),
    (r"dollar (slump\w*|fall|fell|weaken\w*|drop\w*|slide\w*)", "Dollar habet", {"DXY": -1, "XAU": 1}, 1, None),
]
SPEC = re.compile(r"\?|\b(what it means|could|may|might|would|explainer|analysis|opinion|outlook|why)\b")
NEG = re.compile(r"\b(no|not|without|delay\w*|rules? out|ruled out|fewer|against|unlikely|avoid\w*)\s+(\w+\s+)?$")
TRUMP_KW = re.compile(r"tariff|fed\b|powell|rates?\b|china|iran|russia|ukraine|israel|oil|dollar|tax|trade|sanction|"
                      r"war\b|economy|inflation|treasury|nvidia|chips?|deal|stock|market|bitcoin|crypto|gold|ban\b")

def tag(e):
    return e.tag.rsplit("}", 1)[-1]

def child(e, name):
    return next((c for c in e if tag(c) == name), None)

def ctext(e, name):
    c = child(e, name)
    return (c.text or "").strip() if c is not None else ""

def parse_date(s, default):
    for fn in (parsedate_to_datetime, lambda x: datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            d = fn(s)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return default

def parse_feed(xml, now):
    out = []
    for e in ET.fromstring(xml).iter():
        if tag(e) not in ("item", "entry"):
            continue
        l = child(e, "link")
        link = ((l.text or "").strip() or l.get("href", "")) if l is not None else ""
        title = re.sub(r"\s+", " ", ctext(e, "title"))
        summ = re.sub(r"<[^>]+>|\s+", " ", ctext(e, "description") or ctext(e, "summary"))
        when = parse_date(ctext(e, "pubDate") or ctext(e, "published") or ctext(e, "updated") or ctext(e, "date"), now)
        if title:
            out.append({"id": ctext(e, "guid") or ctext(e, "id") or link or title, "title": title,
                        "summary": summ.strip(), "link": link, "time": when})
    return out

def fetch_all(now):
    items, status = [], {}
    for name, url, trust in SOURCES:
        try:
            got = parse_feed(get(url), now)
            status[name] = len(got)
            for g in got:
                g.update(src=name, trust=trust)
            items += got
        except Exception as ex:
            status[name] = type(ex).__name__
    return items, status

def score(item):
    text = re.sub(r"pre-war|post-war", "", item["title"].lower())
    spec = 0.5 if SPEC.search(text) else 1.0
    eff, labels, used = dict.fromkeys(ASSETS, 0.0), [], set()
    for pat, label, vec, w, grp in RULES:
        if grp and grp in used:
            continue
        m = re.search(pat, text)
        if not m or NEG.search(text[max(0, m.start() - 16):m.start()]):
            continue
        used.add(grp) if grp else None
        labels.append(label)
        for a, s in vec.items():
            eff[a] += s * w * item["trust"] / 2 * spec
    return {a: max(-4.0, min(4.0, v)) for a, v in eff.items()}, labels

def norm(title):
    return set(re.findall(r"[a-z0-9]{3,}", title.lower()))

def duplicate(title, others):
    a = norm(title)
    return any(a and len(a & b) / len(a | b) >= 0.6 for b in (norm(o) for o in others))

def fmt_eff(eff):
    return " ".join(f"{NAMES[a]} {'▲' if v > 0 else '▼'}{abs(v):.1f}" for a, v in eff.items() if abs(v) >= 0.5)

def bias_state(items, now):
    res, top = {}, []
    for a in ASSETS:
        pos = neg = 0.0
        for it in items:
            age = (now.timestamp() - it["t"]) / 3600
            v = it["eff"].get(a, 0) * 0.5 ** (age / HALF_LIFE_H)
            pos, neg = pos + max(v, 0), neg + max(-v, 0)
        net = pos - neg
        label = "BULLISH" if net >= BIAS_MIN else "BEARISH" if net <= -BIAS_MIN else "NEUTRE"
        res[a] = {"net": net, "pos": pos, "neg": neg, "label": label}
    for it in items:
        age = (now.timestamp() - it["t"]) / 3600
        top.append((max(abs(v) for v in it["eff"].values()) * 0.5 ** (age / HALF_LIFE_H), it))
    return res, [it for _, it in sorted(top, key=lambda x: -x[0])[:3]]

def bias_text(items, now):
    res, top = bias_state(items, now)
    lines = ["BIAS (akhir 24h, news jdida tqel aktar):"]
    for a in ASSETS:
        r = res[a]
        strength = "qwi" if abs(r["net"]) >= 2 * BIAS_MIN else "motawassit" if r["label"] != "NEUTRE" else ""
        note = " (news mtdaddin)" if r["label"] == "NEUTRE" and min(r["pos"], r["neg"]) >= 2 else ""
        lines.append(f"{NAMES[a]}: {r['label']} {strength}{note}  [{r['net']:+.1f} | +{r['pos']:.1f} / -{r['neg']:.1f}]".replace("  [", " [").replace("  ", " "))
    lines.append("DXY BULLISH = dollar qwi.")
    if top:
        lines.append("\nAqwa news:")
        lines += [f"- {it['title'][:110]} ({it['src']}) {fmt_eff(it['eff'])}" for it in top if fmt_eff(it["eff"])]
    return "\n".join(lines), {a: res[a]["label"] for a in ASSETS}

BROAD = re.compile(r"fed\b|inflation|cpi|jobs|payroll|unemploy|tariff|trade|oil|gold|dollar|stocks?|market|rates?\b|treasury|"
                   r"bank|war\b|iran|israel|china|russia|ukraine|sanction|trump|nvidia|chips?|earnings|ceasefire|missile|"
                   r"strike|shutdown|debt|gdp|economy|recession|opec|crypto|bitcoin|powell|warsh")
AI_MAX = 40
AI_SYSTEM = (
    "You are a cautious macro/markets analyst. You get a JSON list of news headlines (id, source, title, summary). "
    "For each one decide the likely immediate effect on XAUUSD (gold), DXY (US dollar index), NDX (Nasdaq 100) and US30. "
    "Reply with ONLY a JSON array, one object per input id: "
    '{"id":int,"impact":0-5,"XAU":-1|0|1,"DXY":-1|0|1,"NDX":-1|0|1,"US30":-1|0|1,"reason":"..."}. '
    "1 = price likely rises, -1 = falls, 0 = no clear effect. impact 0 = irrelevant (human interest, crime, human rights, "
    "personal finance, sport, entertainment, opinion/analysis/explainer, or a mere mention of a topic). "
    "1-2 = minor. 3 = clearly market-moving news. 4-5 = major real event or surprise (central bank decision, big tariff "
    "announcement, major military escalation, big CPI/NFP surprise). Judge the actual event, not keywords: e.g. 'pre-war levels' "
    "is not war, and an export recovery that eases a blockade is not escalation. Be conservative: most headlines are 0. "
    "If effects are genuinely ambiguous, use 0. reason: max 12 words, in Moroccan Darija written with Latin letters."
)

def ai_analyse(cands):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or not cands:
        return None
    rows = [{"id": i, "source": c["src"], "title": c["title"][:220], "summary": c["summary"][:250]}
            for i, c in enumerate(cands)]
    body = json.dumps({"model": os.getenv("AI_MODEL", "claude-haiku-5-5"), "max_tokens": 4000, "system": AI_SYSTEM,
                       "messages": [{"role": "user", "content": json.dumps(rows, ensure_ascii=False)}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", body,
                                 {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        out = json.loads(urllib.request.urlopen(req, timeout=90).read())["content"][0]["text"]
        data = json.loads(out[out.index("["):out.rindex("]") + 1])
        res = {}
        for d in data:
            c = cands[int(d["id"])]
            k = max(c["trust"], 2) / 2
            imp = max(0.0, min(5.0, float(d.get("impact", 0))))
            res[int(d["id"])] = ({a: max(-4.0, min(4.0, max(-1, min(1, int(d.get(a, 0)))) * imp * k)) for a in ASSETS},
                                 [str(d.get("reason", ""))[:120]] if imp > 0 else [])
        return res
    except Exception as ex:
        print("AI error:", type(ex).__name__, getattr(ex, "code", ""))
        return None

def process_news(state, fetched, now):
    first = "init" not in state
    seen, items, alerts, cands = state.setdefault("seen", {}), state.setdefault("items", []), [], []
    cutoff = now - timedelta(hours=WINDOW_H)
    for it in sorted(fetched, key=lambda x: x["time"]):
        if it["id"] in seen:
            continue
        seen[it["id"]] = now.timestamp()
        personal = not it["src"].startswith("Trump") and re.search(
            r"\?|\b(I|my|me|we)\b|torture|executions?|sentenced|jailed|murder|stabb\w+|trial\b", it["title"])
        if it["time"] < cutoff or personal or duplicate(it["title"], [i["title"] for i in items] + [c["title"] for c in cands]):
            continue
        cands.append(it)
    ai = ai_analyse([c for c in cands if BROAD.search((c["title"] + " " + c["summary"][:150]).lower())][-AI_MAX:]) \
        if os.getenv("ANTHROPIC_API_KEY") else None
    sent_to_ai = [c for c in cands if BROAD.search((c["title"] + " " + c["summary"][:150]).lower())][-AI_MAX:]
    idx = {id(c): i for i, c in enumerate(sent_to_ai)}
    state["ai"] = ai is not None
    for it in cands:
        if ai is not None:
            if id(it) not in idx:
                continue
            eff, labels = ai.get(idx[id(it)], ({a: 0.0 for a in ASSETS}, []))
            trump = False
        else:
            eff, labels = score(it)
            trump = it["src"].startswith("Trump") and bool(TRUMP_KW.search(it["title"].lower()))
        impact = max(abs(v) for v in eff.values())
        if (not labels or impact < STORE_MIN) and not trump:
            continue
        items.append({"t": it["time"].timestamp(), "title": it["title"], "src": it["src"], "eff": eff})
        if not first and (impact >= ALERT_MIN or trump):
            alerts.append((impact, it, eff, labels, trump))
    state["items"] = [i for i in items if i["t"] >= cutoff.timestamp()]
    state["seen"] = {k: v for k, v in seen.items() if v > now.timestamp() - 72 * 3600}
    state["init"] = True
    return sorted(alerts, key=lambda x: -x[0]), first

def news_message(alerts):
    parts = []
    for impact, it, eff, labels, trump in alerts[:MAX_ALERTS]:
        why = ", ".join(labels) if labels else "Trump: 9ra b nafsek, ma 3ndich qa3ida"
        parts.append(f"{it['title'][:200]}\n{it['src']} | {it['time']:%d/%m %H:%M} UTC\n"
                     f"{why}\n{fmt_eff(eff) or 'ta2tir ghayr wadih'}\n{it['link']}")
    extra = f"\n\n(+{len(alerts) - MAX_ALERTS} khbar okhra)" if len(alerts) > MAX_ALERTS else ""
    return "NEWS MOHIMMA\n\n" + "\n\n".join(parts) + extra

# ------------------------------------------------------------ CALENDAR ----
def message(items, bias):
    parts = []
    for when, _, e in items:
        parts.append(f"{e['title']} ({e['impact']})\n"
                     f"{when:%d/%m %H:%M} UTC\n"
                     f"Forecast: {e.get('forecast') or '-'} | Previous: {e.get('previous') or '-'}\n"
                     f"{scenarios(e['title'])}")
    return "KHBAR USD QRIB\n\n" + "\n\n".join(parts) + "\n\n" + bias

def send(text):
    for i in range(0, len(text), 3900):
        data = urllib.parse.urlencode({"chat_id": os.environ["CHAT_ID"], "text": text[i:i + 3900],
                                       "disable_web_page_preview": "true"}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage", data, timeout=30)

def load_state():
    try:
        with open(STATE) as f:
            s = json.load(f)
        return {"sent": s} if isinstance(s, list) else s
    except (OSError, ValueError):
        return {}

def main():
    now = datetime.now(timezone.utc)
    state = load_state()
    fetched, status = fetch_all(now)
    if os.getenv("TEST"):
        tmp = {}
        process_news(tmp, fetched, now)
        txt, _ = bias_text(tmp["items"], now)
        ok = sum(isinstance(v, int) and v > 0 for v in status.values())
        report = "\n".join(f"{'OK ' if isinstance(v, int) and v > 0 else 'XX '}{k}: {v}" for k, v in status.items())
        return send(f"Test: l bot khdam. Sources khddamin: {ok}/{len(SOURCES)} | AI: {'ON' if tmp.get('ai') else 'OFF (rules)'}\n{report}\n\n{txt}\n\n{background_bias()}")

    alerts, first = process_news(state, fetched, now)
    text, labels = bias_text(state["items"], now)
    changed = labels != state.get("labels")
    state["labels"] = labels
    if first:
        send("Bot bda yqra l news.\n\n" + text)
    elif alerts:
        send(news_message(alerts) + "\n\n" + text)
    elif changed:
        send("TBEDDEL L BIAS\n\n" + text)
    print(f"news fetched={len(fetched)} alerts={len(alerts)} status={status}")

    sent = set(state.get("sent", []))
    try:
        due_items = due(json.loads(get(CALENDAR)), now, sent)
        if due_items:
            send(message(due_items, text + "\n\n" + background_bias()))
            sent.update(k for _, k, _ in due_items)
    except Exception as ex:
        print("calendar error:", type(ex).__name__)
    state["sent"] = sorted(sent)[-300:]
    with open(STATE, "w") as f:
        json.dump(state, f)

if __name__ == "__main__":
    main()
