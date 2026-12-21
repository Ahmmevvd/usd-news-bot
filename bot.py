"""Bot Telegram: alerte 3h qbel khbar USD + bias fondamental (dhahab / Nasdaq)."""
import csv, io, json, os, urllib.parse, urllib.request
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
    score = sum(1 if x > 0.05 else -1 if x < -0.05 else 0 for x in (d2, real))
    if score > 0:
        gold, ndx = "BEARISH", "pression l ta7t"
    elif score < 0:
        gold, ndx = "BULLISH", "da3m l fo9"
    else:
        gold, ndx = "NEUTRE", "neutre"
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

def message(items, bias):
    parts = []
    for when, _, e in items:
        parts.append(f"{e['title']} ({e['impact']})\n"
                     f"{when:%d/%m %H:%M} UTC\n"
                     f"Forecast: {e.get('forecast') or '-'} | Previous: {e.get('previous') or '-'}\n"
                     f"{scenarios(e['title'])}")
    return "KHBAR USD QRIB\n\n" + "\n\n".join(parts) + "\n\n" + bias

def send(text):
    data = urllib.parse.urlencode({"chat_id": os.environ["CHAT_ID"], "text": text[:4000]}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage", data, timeout=30)

def main():
    if os.getenv("TEST"):
        return send("Test: l bot khdam.\n\n" + background_bias())
    try:
        with open(STATE) as f:
            sent = set(json.load(f))
    except (OSError, ValueError):
        sent = set()
    items = due(json.loads(get(CALENDAR)), datetime.now(timezone.utc), sent)
    if not items:
        return print("Walo daba.")
    send(message(items, background_bias()))
    sent.update(k for _, k, _ in items)
    with open(STATE, "w") as f:
        json.dump(sorted(sent)[-300:], f)

if __name__ == "__main__":
    main()
