"""Builds hireswoop.co.uk into dist/ from the catalogue, the guides and the live directory data.

Run `python build.py` to build from the live data endpoint in config.json, or
`python build.py tests/sample_data.json` to build from a file.
"""
import datetime
import hashlib
import html
import collections
import json
import math
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path
from string import Template

from art import ART, svg

ROOT = Path(__file__).parent
CATALOGUE = json.loads((ROOT / "catalogue.json").read_text())["categories"]
GUIDES = json.loads((ROOT / "guides.json").read_text())["guides"]
PROJECTS = json.loads((ROOT / "projects.json").read_text())["projects"]      # jobs that take several hired tools: see the file's own note
TOOLS = {t["slug"]: (c, t) for c in CATALOGUE for t in c["tools"]}
CATS = {c["slug"]: c for c in CATALOGUE}
MIN_SUPPLIERS_WHEN_LIVE = 20
_OUT = json.loads((ROOT / "data" / "outcodes.json").read_text())
DISTRICTS, PLACES = _OUT["districts"], _OUT["places"]
NEAR_MILES = 10          # a depot this close to a town is shown on that town's pages
DELIVERY_CAP = 30         # a published delivery distance widens a depot's reach, up to this
FAR_MILES = 30           # where fewer than MIN_CHOICES companies near a town publish a price, the nearest ones up to this far are added and marked
MIN_CHOICES = 3
THIN_BELOW = 3           # a tool-in-town page goes to search engines once at least this many companies near the town publish a price
SITEMAP_MAX = 40000      # addresses per sitemap file (the limit is 50,000)
SEARCH_MILES = 20        # a postcode this close to a town we cover is sent to that town
NOINDEX = '<meta name="robots" content="noindex">'
AI_CRAWLERS = ("OAI-SearchBot", "ChatGPT-User", "GPTBot", "ClaudeBot", "Claude-SearchBot", "PerplexityBot", "Google-Extended")

OPTIONS = [
    ("Listed", "Your branch, opening hours, contact details and what you hire out. Customers nearby can request a quote from you.", "Free", "good"),
    ("Priced", "Your day, weekend and week rates shown in every comparison for your area, above companies without prices.", "Free", "good"),
    ("Bookable", "Customers reserve online and pay a 10% deposit, so they're far less likely to be a no-show. We keep the deposit as our fee and you collect the other 90%.", "Spring 2027", "accent"),
    ("Paid Online", "The customer pays for the whole hire online before they arrive, so there's nothing to take at the counter.", "Later in 2027", ""),
    ("Spotlight", "A featured position at the top of results in the areas you choose, always labelled Sponsored.", "Later in 2027", ""),
]


def faq(cfg: dict) -> list[tuple[str, str]]:
    booking = ("Yes, with hire companies marked Bookable. You pay a 10% deposit online and the rest to the hire company."
               if cfg.get("booking_open") else
               "Not yet. For now you contact the hire company directly or request a quote through us. Online booking is planned for spring 2027.")
    return [
        ("Is Hireswoop a hire company?", "No. Hireswoop is a comparison service. We show which hire companies near you have the tool you need and what they charge. You hire from the company, on its terms."),
        ("Does it cost anything to use?", "No. Searching, comparing and requesting quotes are free."),
        ("Where do the prices come from?", "From the hire company itself or from its published price list. Each price shows the date we last checked it."),
        ("Do prices include VAT and delivery?", "Prices include VAT unless the page says otherwise. Delivery is charged separately by most hire companies and is shown where they have told us the cost."),
        ("Can I book online?", booking),
        ("I run a hire company. How do I get listed?", "You may be listed already. Claim your listing to correct the details and add your prices. Listing and showing prices are free."),
    ]


def district(postcode) -> str:
    m = re.match(r"^([A-Z]{1,2}[0-9][A-Z0-9]?)( ?[0-9][A-Z]{2})?$", str(postcode or "").upper().strip())      # a company with no published depot address is held by district alone
    return m.group(1) if m else ""


def miles(a, b) -> float:
    """Distance between two points on the map, as the crow flies."""
    (la1, lo1), (la2, lo2) = ((math.radians(x), math.radians(y)) for x, y in (a, b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def e(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def safe_url(url) -> str:
    """Only plain web links from the data are ever turned into links."""
    url = str(url or "").strip()
    return url if re.match(r"^https?://[^\s\"'<>]+$", url) else ""


def out_link(url, slug: str, kind: str, label: str, cls: str = "") -> str:
    """A link through to a hire company, tagged so they can see in their own figures that the visit came from Hireswoop,
    and marked so we can count the click."""
    url = safe_url(url)
    if not url:
        return ""
    tagged = url + ("&" if "?" in url else "?") + "utm_source=hireswoop&utm_medium=referral"
    return f'<a{" class=" + chr(34) + cls + chr(34) if cls else ""} href="{e(tagged)}" data-out="{e(slug)}" data-kind="{kind}" rel="noopener" target="_blank">{e(label)}</a>'


def shown(p: dict) -> bool:
    """A price we can show: a day rate, a "from" price with no stated period, or a week-only rate."""
    return bool(money(p.get("day")) or money(p.get("from")) or money(p.get("week")))


def order(p: dict) -> tuple:
    """Day rates first, cheapest first; then "from" prices; then week-only rates. They are not compared with each other."""
    for rank, key in enumerate(("day", "from", "week")):
        if money(p.get(key)):
            return (rank, float(p[key]))
    return (3, 0.0)


def at_most(s: dict, p: dict) -> tuple:
    """Where a price ranks: as `order`, with VAT added to a price from a company that does not say whether its prices include it."""
    rank, value = order(p)
    return (rank, value * VAT_ADDED if s.get("vat_not_stated") else value)


def cells(p: dict) -> str:
    """Day, weekend and week cells. A "from" price with no stated period takes the day column, labelled as such."""
    if not money(p.get("day")) and money(p.get("from")):
        first = f'<div class="price">From {money(p["from"])}<small>Period not stated</small></div>'
    else:
        first = f'<div class="price">{money(p.get("day")) or "&ndash;"}<small>Day</small></div>'
    return first + "".join(f'<div class="price">{money(p.get(k)) or "&ndash;"}<small>{lab}</small></div>' for k, lab in (("weekend", "Weekend"), ("week", "Week")))


def median(values: list[float]) -> float:
    v = sorted(values)
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


def cost_guide(name: str, rows: list[tuple[dict, dict]], updated: str) -> tuple[str, list[tuple[str, str]]]:
    """'How much does it cost' from the prices we hold: one price per company (a chain's depots count once), VAT included only.
    Returns the section and its questions and answers, or nothing when fewer than three companies publish a day rate."""
    per_co: dict[str, dict] = {}
    for s, p in rows:
        per_co.setdefault(s.get("chain") or s["name"].strip().lower(), {"p": p, "chain": bool(s.get("chain"))})
    day = [float(x["p"]["day"]) for x in per_co.values() if money(x["p"].get("day"))]
    if len(day) < 3:
        return "", []
    low = name.lower()
    week = [float(x["p"]["week"]) for x in per_co.values() if money(x["p"].get("week"))]
    wkend = [float(x["p"]["weekend"]) for x in per_co.values() if money(x["p"].get("weekend"))]
    ind = [float(x["p"]["day"]) for x in per_co.values() if not x["chain"] and money(x["p"].get("day"))]
    chn = [float(x["p"]["day"]) for x in per_co.values() if x["chain"] and money(x["p"].get("day"))]
    rows_html = [("Day", day)] + ([("Weekend", wkend)] if len(wkend) >= 3 else []) + ([("Week", week)] if len(week) >= 3 else [])
    table = "".join(f"<tr><td>{k}</td><td>{money(round(median(v)))}</td><td>{money(min(v))} to {money(max(v))}</td><td>{len(v)}</td></tr>" for k, v in rows_html)
    faqs = [(f"How much does it cost to hire a {low}?",
             f"A typical day's hire is about {money(round(median(day)))} including VAT, the middle of {len(day)} hire companies' published prices "
             f"(from {money(min(day))} to {money(max(day))}).")]
    if len(week) >= 3:
        days_worth = median(week) / median(day)
        verdict = (f"so for jobs over {max(2, int(days_worth))} days a weekly rate tends to work out cheaper" if days_worth < 5
                   else "so a weekly rate only pays off for jobs that need it most of the week")
        faqs.append((f"Is it cheaper to hire a {low} for a week?",
                     f"A week typically costs about {money(round(median(week)))}, roughly the price of {days_worth:.1f} days' hire, {verdict}."))
    if len(ind) >= 3 and len(chn) >= 3:
        cheaper = "independent hire shops" if median(ind) < median(chn) else "national chains"
        faqs.append((f"Are national chains or local hire shops cheaper for a {low}?",
                     f"In the prices we hold, {cheaper} come out cheaper on average: about {money(round(median(ind)))} a day at independents "
                     f"against {money(round(median(chn)))} at the chains. Delivery, deposits and damage waivers can change the total."))
    qa = "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in faqs)
    html = (f'<h2>How much does {e(low)} hire cost?</h2>'
            f'<table class="costs"><thead><tr><th>Hire period</th><th>Typical price</th><th>Range</th><th>Companies</th></tr></thead><tbody>{table}</tbody></table>'
            f'<p class="fine">Prices include VAT, one per company, from each company\'s own website. Checked {nice_date(updated)}.</p>{qa}')
    return html, faqs


# UK regions by postcode area. An approximation: a few postcode areas straddle a regional border.
REGIONS = {
    "London": "E EC N NW SE SW W WC BR CR EN HA IG KT RM SM TW UB",
    "South East": "BN CT DA GU HP ME MK OX PO RG RH SL SO TN",
    "South West": "BA BH BS DT EX GL PL SN SP TA TQ TR",
    "East of England": "AL CB CM CO IP LU NR PE SG SS WD",
    "East Midlands": "DE LE LN NG NN",
    "West Midlands": "B CV DY HR ST SY TF WR WS WV",
    "Yorkshire and the Humber": "BD DN HD HG HU HX LS S WF YO",
    "North West": "BB BL CA CH CW FY L LA M OL PR SK WA WN",
    "North East": "DH DL NE SR TS",
    "Wales": "CF LD LL NP SA",
    "Scotland": "AB DD DG EH FK G HS IV KA KW KY ML PA PH TD ZE",
    "Northern Ireland": "BT",
}
REGION_OF = {area: region for region, areas in REGIONS.items() for area in areas.split()}
HEADLINE_TOOLS = ["mini-digger", "micro-digger", "one-tonne-dumper", "wacker-plate", "cement-mixer", "heavy-breaker", "disc-cutter", "scaffold-tower", "floor-sander",
                  "carpet-cleaner", "pressure-washer", "dehumidifier", "portable-generator", "rotavator", "turf-cutter", "wood-chipper"]
COUNTY_MIN_TOOLS = 8          # a county gets its own price page once this many tools have a typical local price


def region_of(postcode: str | None) -> str | None:
    m = re.match(r"\s*([A-Za-z]{1,2})\d", postcode or "")
    return REGION_OF.get(m.group(1).upper()) if m else None


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def hire_cost(rate: dict, days: int) -> tuple[int, str]:
    """The cheapest way to cover `days` at a tool's typical prices, and which rate that is: day rates, a weekend rate for two days, or whole weeks plus odd days."""
    best, how = days * rate["day"], f'{days} {"day" if days == 1 else "days"} at the day rate'
    if days == 2 and rate.get("weekend") and rate["weekend"] < best:
        best, how = rate["weekend"], "the weekend rate"
    if rate.get("week"):
        weeks, rest = divmod(days, 7)
        by_week = weeks * rate["week"] + min(rest * rate["day"], rate["week"])
        if by_week < best:
            used = weeks + (1 if rest * rate["day"] >= rate["week"] else 0)
            best, how = by_week, (f'{used} {"week" if used == 1 else "weeks"} at the week rate' if used * rate["week"] == by_week else "the week rate plus extra days")
    return best, how


def typical_rates(rows: list[tuple[dict, dict]]) -> dict | None:
    """The middle published price for a tool, one price per company (a chain's depots count once). Needs three companies with a day rate."""
    per_co: dict[str, dict] = {}
    for s, p in rows:
        per_co.setdefault(s.get("chain") or s["name"].strip().lower(), p)
    got = {k: [float(p[k]) for p in per_co.values() if money(p.get(k))] for k in ("day", "weekend", "week")}
    if len(got["day"]) < 3:
        return None
    return {"day": round(median(got["day"])), "n": len(got["day"]), "low": round(min(got["day"])), "high": round(max(got["day"])),
            # A weekend or week figure below the day figure comes from a different handful of companies, not a real saving: it is left out.
            **{k: (v if len(got[k]) >= 3 and (v := round(median(got[k]))) >= round(median(got["day"])) else None) for k in ("weekend", "week")}}


TRADE = '<span class="pill">Trade account needed</span>'
FURTHER = f'<span class="pill">Over {NEAR_MILES} miles away</span>'
VAT_ADDED = 1.2
# Search: the words people start from. A trade or kind of work points at a category; an everyday word is read as the catalogue's word for it;
# a word that names nothing in particular shows every category.
SEARCH_KEYS = {
    "diggers-and-excavators": ["digging", "excavation", "groundworks", "groundwork", "earthmoving", "plant"],
    "dumpers": ["dumpers"],
    "compaction": ["compaction", "compacting"],
    "concrete-and-mixing": ["concreting", "mixing", "screeding"],
    "breakers-and-drills": ["demolition", "breaking", "drilling"],
    "cutting-and-sawing": ["cutting", "sawing"],
    "towers-and-ladders": ["ladders", "towers", "working at height", "height"],
    "powered-access": ["access", "powered access", "access platform", "access equipment"],
    "garden-and-landscaping": ["garden", "gardening", "landscaping", "landscape", "lawn", "grass", "hedge", "tree"],
    "flooring": ["flooring", "floor"],
    "cleaning": ["cleaning", "clean"],
    "heating-cooling-and-drying": ["heating", "cooling", "cooler", "drying", "dryer", "drier"],
    "generators-and-power": ["electrical", "electricity", "electrics"],
    "lighting": ["lighting", "lights", "light"],
    "pumps": ["pumps", "pumping"],
    "lifting-and-handling": ["lifting", "handling", "moving"],
    "plumbing-and-drains": ["plumbing", "plumber", "drainage", "blocked drain"],
    "decorating": ["decorating", "decorator", "painting", "plastering"],
    "welding": ["welding"],
    "fencing-and-site-safety": ["fence", "fencing", "safety", "site safety"],
    "trailers": ["trailers", "towing"],
    "woodworking": ["woodworking", "woodwork", "wood", "carpentry", "joinery", "timber"],
    "fixing-and-fastening": ["fixing", "fixings", "fastening"],
    "surveying-and-measuring": ["surveying", "measuring", "measure", "tape measure"],
    "site-equipment": ["site", "site equipment", "storage", "waste"],
    "hand-tools": ["hand tools", "hand tool"],
}
SEARCH_WORDS = {"tiling": "tile", "scaffolding": "scaffold", "jetwash": "jet wash", "aircon": "air con", "whacker": "wacker", "hoover": "vacuum", "lawnmower": "lawn mower",
                "strimming": "strimmer", "sanding": "sander", "karcher": "pressure washer", "jcb": "digger", "roofing": "roof", "paving": "paver", "mowing": "mower"}
SEARCH_GENERIC = ["tool", "equipment", "machine", "machinery", "diy", "building", "builder", "electric", "petrol", "diesel", "cordless", "battery", "ga",      # "gas" as the search reads it: it drops a final s
                  "power", "110v", "240v", "small", "large", "heavy", "big", "mini", "stuff", "kit"]
NO_VAT = '<span class="pill">VAT not stated</span>'


def money(value) -> str:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return ""
    return f"£{n:,.0f}" if n == int(n) else f"£{n:,.2f}"


def nice_date(iso: str | None) -> str:
    try:
        d = datetime.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%B %Y')}"


def json_ld(data) -> str:
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def price_ld(name: str, url: str, rows: list[tuple[dict, dict]], desc: str | None = None) -> str:
    """The day-rate range as an AggregateOffer, from prices whose VAT basis is known. Nothing when there are no day rates."""
    days = sorted(float(p["day"]) for _, p in rows if money(p.get("day")))
    if not days:
        return ""
    ld = {"@context": "https://schema.org", "@type": "Product", "name": name, "url": url,
          "offers": {"@type": "AggregateOffer", "priceCurrency": "GBP", "lowPrice": f"{days[0]:.2f}", "highPrice": f"{days[-1]:.2f}",
                     "offerCount": len({(s.get("chain") or s["name"].strip().lower()) for s, p in rows if money(p.get("day"))})}}
    if desc:
        ld["description"] = desc
    return json_ld(ld)


def crumbs(cfg: dict, trail: list[tuple[str, str]]) -> tuple[str, str]:
    """Breadcrumb links for the page and the matching structured data."""
    links = " <span aria-hidden=\"true\">/</span> ".join(
        f'<a href="{e(p)}">{e(n)}</a>' if i < len(trail) - 1 else f"<span>{e(n)}</span>" for i, (n, p) in enumerate(trail))
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": cfg["site_url"] + p} for i, (n, p) in enumerate(trail)]}
    return f'<nav class="crumbs" aria-label="Breadcrumb">{links}</nav>', json_ld(ld)


def search_form(tool: str = "", compact: bool = False) -> str:
    return (f'<form class="search{" search-left" if compact else ""}" action="/search/" method="get" role="search">'
            '<div class="field"><label for="tool">Tool <span class="opt">(optional)</span></label>'
            f'<input id="tool" name="tool" type="search" placeholder="Mini digger, floor sander…" autocomplete="off" value="{e(tool)}"></div>'
            '<div class="field"><label for="near">Where</label>'
            '<input id="near" name="near" type="text" placeholder="Postcode or town" autocomplete="postal-code" required>'
            '<button class="near-me" type="button" hidden>Use my location</button></div>'
            '<button class="btn" type="submit">Search</button></form>')


def options_list() -> str:
    rows = "".join(f'<li><strong>{e(n)}</strong><p>{e(d)}</p><span class="pill{" pill-" + k if k else ""}">{e(tag)}</span></li>' for n, d, tag, k in OPTIONS)
    return f'<ul class="opts">{rows}</ul>'


def faq_block(cfg: dict) -> str:
    return '<div class="faq">' + "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq(cfg)) + "</div>"


def art(slug: str, size: int = 48) -> str:
    """Our own drawing of a tool. Decorative, so it carries no alt text."""
    return f'<img class="art" src="/art/{slug}.svg" alt="" width="{size}" height="{size}" loading="lazy">' if slug in ART else ""


def tile(href: str, slug: str, name: str, text: str) -> str:
    return f'<li><a class="has-art" href="{href}">{art(slug)}<span class="tile-text"><strong>{e(name)}</strong><span>{e(text)}</span></span></a></li>'


def cat_tiles() -> str:
    return "\n".join("        " + tile(f'/hire/{c["slug"]}/', c["tools"][0]["slug"], c["name"], c["blurb"]) for c in CATALOGUE)


def cta_box(tool: str = "") -> str:
    q = f"?tool={e(tool)}" if tool else ""
    return ('<div class="cta-box"><div><strong>Can\'t see a price near you?</strong><p>Send one request and we\'ll pass it to hire companies in your area.</p></div>'
            f'<a class="btn" href="/request-a-quote/{q}">Request a quote</a></div>')


def form_or_fallback(cfg: dict, key: str, form: str, what: str) -> str:
    """A form only appears once its endpoint is set; until then the page gives the email address instead."""
    if cfg.get(key):
        return form.replace("$endpoint", e(cfg[key]))
    mail = e(cfg["contact_email"])
    return f'<div class="note"><p>To {what}, email <a href="mailto:{mail}">{mail}</a> and we\'ll reply within one working day.</p></div>'


HEARD = ('<label for="heard_from">How did you hear about us? <span class="opt">Optional</span></label>'
         '<select id="heard_from" name="heard_from"><option value="">Choose one</option><option>Search engine</option><option>AI assistant</option>'
         '<option>Email from Hireswoop</option><option>Social media</option><option>Word of mouth</option><option>Other</option></select>')
TRAP = '<div class="trap" aria-hidden="true"><label for="website">Website</label><input id="website" name="website" tabindex="-1" autocomplete="off"></div>'

QUOTE_FORM = ('<form class="form" data-endpoint="$endpoint" data-done="Thanks. Check your inbox to confirm your email address, then we\'ll pass your request on." novalidate>'
              '<label for="q-tool">What do you need to hire?</label><input id="q-tool" name="tool" required>'
              '<label for="q-postcode">Postcode</label><input id="q-postcode" name="postcode" autocomplete="postal-code" required>'
              '<div class="two"><div><label for="q-start">Start date</label><input id="q-start" name="start" type="date" required></div>'
              '<div><label for="q-length">For how long?</label><select id="q-length" name="length" required><option value="">Choose one</option>'
              '<option>1 day</option><option>A weekend</option><option>2 to 4 days</option><option>1 week</option><option>2 weeks</option><option>3 to 4 weeks</option></select></div></div>'
              '<label for="q-delivery">Delivery or collection?</label><select id="q-delivery" name="delivery"><option>I\'ll collect</option><option>I need delivery</option><option>Either</option></select>'
              '<label for="q-name">Your name</label><input id="q-name" name="name" autocomplete="name" required>'
              '<label for="q-email">Email</label><input id="q-email" name="email" type="email" autocomplete="email" required>'
              '<label for="q-phone">Phone <span class="opt">Optional</span></label><input id="q-phone" name="phone" type="tel" autocomplete="tel">'
              '<label for="q-notes">Anything the hire company should know? <span class="opt">Optional</span></label><textarea id="q-notes" name="notes" rows="3"></textarea>'
              + HEARD + TRAP +
              '<p class="fine">We\'ll pass these details to hire companies near you so they can quote. See our <a href="/privacy/">privacy notice</a>.</p>'
              '<button class="btn" type="submit">Send request</button><p class="msg" role="status"></p></form>')

CLAIM_FORM = ('<form class="form" data-endpoint="$endpoint" data-done="Thanks. Check your inbox to confirm your email address and we\'ll be in touch within one working day." novalidate>'
              '<label for="c-company">Hire company name</label><input id="c-company" name="company" autocomplete="organization" required>'
              '<label for="c-postcode">Branch postcode</label><input id="c-postcode" name="postcode" autocomplete="postal-code" required>'
              '<label for="c-name">Your name</label><input id="c-name" name="name" autocomplete="name" required>'
              '<label for="c-role">Your role <span class="opt">Optional</span></label><input id="c-role" name="role" autocomplete="organization-title">'
              '<label for="c-email">Work email</label><input id="c-email" name="email" type="email" autocomplete="email" required>'
              '<label for="c-phone">Phone <span class="opt">Optional</span></label><input id="c-phone" name="phone" type="tel" autocomplete="tel">'
              '<label for="c-option">Which option interests you?</label><select id="c-option" name="option"><option>Listed (free)</option><option>Priced (free)</option>'
              '<option>Bookable, when it opens</option><option>Not sure yet</option></select>'
              '<label for="c-notes">Anything else? <span class="opt">Optional</span></label><textarea id="c-notes" name="notes" rows="3"></textarea>'
              '<label class="tick" for="c-images"><input id="c-images" name="images_ok" type="checkbox" value="yes">'
              '<span>You may show our logo and the product images from our website on our Hireswoop listing. <span class="opt">Optional</span></span></label>'
              '<p class="fine">Listings without this show our own drawings instead. You can withdraw it at any time by emailing us.</p>'
              + HEARD + TRAP +
              '<p class="fine">We use these details to verify the claim and manage the listing. See our <a href="/privacy/">privacy notice</a>.</p>'
              '<button class="btn" type="submit">Claim listing</button><p class="msg" role="status"></p></form>')


def analytics(cfg: dict, head_extra: str, private: bool) -> str:
    """Cookie-free visit counting on public pages only. A device switched off with ?team=on is not counted."""
    token = cfg.get("analytics_token")
    if not token or private:
        return ""
    beacon = json.dumps(json.dumps({"token": token}))
    return ('<script>(function(){var off=false;try{var t=new URLSearchParams(location.search).get("team");'
            'if(t==="on")localStorage.setItem("hs_team","1");if(t==="off")localStorage.removeItem("hs_team");'
            'off=localStorage.getItem("hs_team")==="1";}catch(e){}if(off)return;var s=document.createElement("script");s.defer=true;'
            's.src="https://static.cloudflareinsights.com/beacon.min.js";s.setAttribute("data-cf-beacon",' + beacon + ');'
            'document.head.appendChild(s);})();</script>')


_ASSET = re.compile(r'(href|src)="/([a-z]+\.(?:css|js))"')
_VERSIONS: dict[str, str] = {}


def _versioned(match) -> str:
    """Fingerprint our own stylesheet and scripts so a changed file is fetched straight away."""
    name = match.group(2)
    if name not in _VERSIONS:
        f = ROOT / "static" / name
        _VERSIONS[name] = hashlib.sha256(f.read_bytes()).hexdigest()[:10] if f.exists() else ""
    v = _VERSIONS[name]
    return f'{match.group(1)}="/{name}{"?v=" + v if v else ""}"'


class Site:
    def __init__(self, cfg: dict, data: dict, out: Path, seen: dict | None = None):
        self.data, self.out = data, out
        self.seen = seen or {}                             # address -> [fingerprint, date last changed], from the last build (lastmod.json)
        self.prints: dict[str, str] = {}
        self.base = (ROOT / "templates" / "base.html").read_text()
        self.paths: list[str] = []
        self.held_back = 0
        self.cost_guides = 0
        self.typical: dict[str, tuple[str, str]] = {}    # tool slug -> (typical day price, page), for $cost_ placeholders in guides
        self.mix: collections.Counter = collections.Counter()
        self.areas = {a["slug"]: a for a in data.get("areas") or [] if re.fullmatch(r"[a-z0-9-]+", str(a.get("slug", "")))}
        self.suppliers = [s for s in data.get("suppliers") or []
                          if re.fullmatch(r"[a-z0-9-]+", str(s.get("slug", ""))) and s.get("area") in self.areas and s.get("name")]
        # The site stays hidden from search engines until the switch is on, or enough hire companies are loaded to be worth finding.
        self.companies = len({s["name"].strip().lower() for s in self.suppliers})
        self.cfg = {**cfg, "launched": bool(cfg.get("launched") or self.companies >= int(cfg.get("launch_at_companies") or 10 ** 9))}
        # Where things are: each depot sits at the centre of its postcode district, each town at the middle of its depots.
        self.at = {}
        for s in self.suppliers:
            if isinstance(s.get("lat"), (int, float)) and isinstance(s.get("lng"), (int, float)):
                self.at[s["slug"]] = [float(s["lat"]), float(s["lng"])]           # the depot's own postcode
            elif district(s.get("postcode")) in DISTRICTS:
                self.at[s["slug"]] = DISTRICTS[district(s.get("postcode"))]      # the middle of its postcode district
        self.centre: dict[str, list[float]] = {}
        for a in {s["area"] for s in self.suppliers}:
            pts = [self.at[s["slug"]] for s in self.suppliers if s["area"] == a and s["slug"] in self.at] or [DISTRICTS[d] for d in self.areas[a].get("districts") or [] if d in DISTRICTS]
            if pts:
                self.centre[a] = [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]
        # reach[town][depot] = miles, for the town's own depots (0) and those close enough to serve it:
        # within NEAR_MILES, or within the distance the company says it delivers
        self.reach: dict[str, dict[str, float]] = {a: {} for a in {s["area"] for s in self.suppliers}}
        self.far: dict[str, dict[str, float]] = {a: {} for a in self.reach}     # further out, up to FAR_MILES: only used where a town has too few choices
        for s in self.suppliers:
            self.reach[s["area"]][s["slug"]] = 0.0
            if s["slug"] in self.at:
                for a, c in self.centre.items():
                    if a == s["area"] or abs(c[0] - self.at[s["slug"]][0]) > 0.5:      # more than half a degree north or south is over 30 miles
                        continue
                    d = miles(c, self.at[s["slug"]])
                    if d <= max(NEAR_MILES, min(self.delivers(s), DELIVERY_CAP)):
                        self.reach[a][s["slug"]] = d
                    elif d <= FAR_MILES:
                        self.far[a][s["slug"]] = d
        self.updated = str(data.get("updated") or datetime.date.today().isoformat())[:10]
        hooks = {k: cfg.get(k) for k in ("hit_url", "search_log_url", "out_url") if cfg.get(k)}
        self.hooks = f"<script>window.HS={json.dumps(hooks)}</script>" if hooks else ""
        # Typical hire prices per tool, from prices whose VAT basis is known: these feed the hire-or-buy calculator.
        self.rates: dict[str, dict] = {}
        self.has_projects = False
        for slug in TOOLS:
            r = typical_rates([(s, p) for s, p in self.prices_for(slug) if not s.get("vat_not_stated")])
            if r:
                self.rates[slug] = r
        self.has_projects = any(self.project_ok(p) for p in PROJECTS)
        self.plan_price_pages()

    def write(self, path: str, title: str, description: str, body: str, head_extra: str = "", private: bool = False, index: bool = True) -> None:
        """private pages (forms, search results, errors) are never indexed, measured or put in the sitemap.
        index=False: a public page too thin to offer search engines yet (kept out of the index and the sitemap, still measured)."""
        hidden = private or not index or not self.cfg.get("launched")
        head = head_extra + (NOINDEX if hidden else "") + self.hooks
        guides = '<a href="/guides/">Guides</a>' if GUIDES else ""
        areas = '<a href="/tool-hire/">Areas</a>' if self.suppliers else ""
        text = Template(self.base).substitute(
            title=e(title), description=e(description), canonical=self.cfg["site_url"] + path, head_extra=head, body=body,
            email=e(self.cfg["contact_email"]), analytics=analytics(self.cfg, head, private), nav_extra=guides,
            foot_extra=areas + guides + ('<a href="/tool-hire-prices/">Hire prices</a>' + ('<a href="/project-costs/">Project costs</a>' if self.has_projects else "") + '<a href="/hire-or-buy/">Hire or buy</a>' if self.rates else ""))
        target = self.out / path.lstrip("/")
        if path.endswith("/"):
            target = target / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_ASSET.sub(_versioned, text))
        if not private and index:
            self.paths.append(path)
            # What the page says, leaving out today's date: the sitemap's "last changed" moves only when this does.
            said = (title + "\n" + description + "\n" + body).replace("Checked " + nice_date(self.updated), "").replace("Updated " + nice_date(self.updated), "").replace(self.updated, "")
            self.prints[path] = hashlib.sha1(said.encode()).hexdigest()[:12]
        elif not private:
            self.held_back += 1

    # ---- directory data ----
    @staticmethod
    def delivers(s: dict) -> int:
        d = s.get("delivery_miles")
        return int(d) if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0 else 0

    def prices_for(self, tool: str, area: str | None = None) -> list[tuple[dict, dict]]:
        """Prices for a tool: everywhere, or from the depots in a town and close to it."""
        rows = [(s, p) for s in self.suppliers if area is None or s["slug"] in self.reach.get(area, {}) for p in s.get("prices") or []
                if p.get("tool") == tool and shown(p)]
        if area:
            # One row per company in a town: its nearest depot. A chain with six depots nearby is still one choice.
            nearest: dict[str, tuple[dict, dict]] = {}
            for s, p in rows:
                key = s.get("chain") or s["name"].strip().lower()
                if key not in nearest or (order(p)[0], self.reach[area][s["slug"]]) < (order(nearest[key][1])[0], self.reach[area][nearest[key][0]["slug"]]):
                    nearest[key] = (s, p)
            # Too few choices near the town: add the nearest companies further out, one depot each, closest first. They are marked as further away.
            if len(nearest) < MIN_CHOICES and self.far.get(area):
                extra: dict[str, tuple[dict, dict]] = {}
                for s in sorted((s for s in self.suppliers if s["slug"] in self.far[area]), key=lambda s: self.far[area][s["slug"]]):
                    key = s.get("chain") or s["name"].strip().lower()
                    if key in nearest or key in extra:
                        continue
                    p = next((p for p in s.get("prices") or [] if p.get("tool") == tool and shown(p)), None)
                    if p:
                        extra[key] = (s, p)
                    if len(nearest) + len(extra) >= MIN_CHOICES:
                        break
                nearest.update(extra)
            rows = list(nearest.values())
        # Companies near the town come first. A price whose VAT basis is not stated is ranked as if VAT still had to be added: the dearest it can be.
        return sorted(rows, key=lambda r: (self.is_far(area, r[0]), at_most(r[0], r[1])))

    def is_far(self, area: str | None, s: dict) -> bool:
        return bool(area) and s["slug"] not in self.reach.get(area, {}) and s["slug"] in self.far.get(area, {})

    def unpriced_for(self, cat: str, tool: str, area: str) -> list[dict]:
        priced = {s["slug"] for s, _ in self.prices_for(tool, area)}
        return [s for s in self.suppliers if s["area"] == area and cat in (s.get("categories") or []) and s["slug"] not in priced]

    def away(self, area: str | None, s: dict) -> str:
        d = self.reach.get(area or "", {}).get(s["slug"]) or self.far.get(area or "", {}).get(s["slug"], 0)
        if not d:
            return ""
        far = f"about {max(1, round(d))} {'mile' if round(d) <= 1 else 'miles'} away"
        return far + (", delivers here" if d > NEAR_MILES and not self.is_far(area, s) else "")

    def compare(self, tool: dict, rows: list[tuple[dict, dict]], unpriced: list[dict], heading: str, area: str | None = None) -> str:
        out = [f'<div class="demo demo-wide"><div class="demo-head"><strong>{e(heading)}</strong></div>',
               '<div class="row row-head" aria-hidden="true"><span>Hire company</span><span>Day</span><span>Weekend</span><span>Week</span><span></span></div>']
        for i, (s, p) in enumerate(rows):
            # Lowest whichever way the unstated VAT falls: at its dearest it is still no more than every other company's price as published.
            others = [float(q["day"]) for t, q in rows[1:] if money(q.get("day"))]
            best = ' <span class="pill pill-good">Lowest day price</span>' if (i == 0 and money(p.get("day")) and others and at_most(s, p)[1] <= min(others)) else ""
            best += f" {FURTHER}" if self.is_far(area, s) else ""
            best += f" {TRADE}" if s.get("trade_only") else ""
            best += f" {NO_VAT}" if s.get("vat_not_stated") else ""
            checked = f"Checked {nice_date(p.get('checked'))}" if nice_date(p.get("checked")) else ""
            sub = ", ".join(x for x in (e(p.get("variant")), e(s.get("town")), self.away(area, s), checked) if x)
            out.append(f'<div class="row"><div class="name">{e(s["name"])}{best}<small>{sub}</small></div>{cells(p)}'
                       f'<div class="act">{out_link(p.get("url"), s["slug"], "product", "View on their site", "btn") or ""}'
                       f'<a class="btn btn-light" href="/hire-companies/{s["slug"]}/">Details</a></div></div>')
        for s in unpriced:
            out.append(f'<div class="row"><div class="name">{e(s["name"])}<small>{e(s.get("town"))}</small></div><div class="none">Contact for a quote</div>'
                       f'<div class="act"><a class="btn" href="/request-a-quote/?tool={e(tool["name"])}">Request a quote</a></div></div>')
        foot = ""
        if any(self.is_far(area, s) for s, _ in rows):
            foot = (f"Fewer than {MIN_CHOICES} hire companies near here publish a price for this, so the nearest ones further out are included and marked. "
                    "Ask whether they deliver to you and what it costs. ")
        foot += "Prices include VAT. Delivery and extras are charged by the hire company; confirm the full price before you commit."
        if any(not money(p.get("day")) and money(p.get("from")) for _, p in rows):
            foot += " A \"from\" price is the company's lowest published rate for the tool; it does not say what hire period it covers."
        if any(s.get("vat_not_stated") for s, _ in rows):
            foot = foot.replace("Prices include VAT.", "Prices include VAT, except where marked \"VAT not stated\": those companies do not say whether their prices include it, so they are shown as published and ranked as if VAT still had to be added.")
        out.append(f'<p class="demo-foot">{foot}</p></div>')
        return "".join(out)

    # ---- pages ----
    def home(self) -> None:
        cfg = self.cfg
        areas = ""
        if self.areas and self.suppliers:
            links = "".join(f'<a href="/tool-hire/{a["slug"]}/">{e(a["name"])}</a>' for a in sorted(self.live_areas(), key=lambda a: a["name"])[:40])
            areas = (f'  <section class="sect"><div class="wrap"><div class="intro"><h2>Tool hire by area</h2></div>'
                     f'<div class="chips chips-left">{links}</div><p class="more"><a href="/tool-hire/">All areas</a></p></div></section>')
        guides = ""
        if GUIDES:
            cards = "".join(f'<li><a href="/guides/{g["slug"]}/"><strong>{e(g["title"])}</strong><span>{e(g["description"])}</span></a></li>' for g in GUIDES[-3:][::-1])
            guides = f'  <section class="sect"><div class="wrap"><div class="intro"><h2>Hire guides</h2></div><ul class="cats cats-wide">{cards}</ul></div></section>'
        body = Template((ROOT / "templates" / "home.html").read_text()).substitute(
            search=search_form(), cats=cat_tiles(), areas=areas, guides=guides, options=options_list(), faq=faq_block(cfg))
        site = cfg["site_url"]
        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "Organization", "@id": f"{site}/#org", "name": "Hireswoop", "url": site, "email": cfg["contact_email"], "logo": f"{site}/favicon.svg",
             "description": "Comparison service for tool and equipment hire in the UK."},
            {"@type": "WebSite", "@id": f"{site}/#site", "url": site, "name": "Hireswoop", "publisher": {"@id": f"{site}/#org"}, "inLanguage": "en-GB",
             "potentialAction": {"@type": "SearchAction", "target": f"{site}/search/?tool={{tool}}", "query-input": "required name=tool"}},
            {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq(cfg)]}]}
        self.write("/", "Hireswoop: compare tool hire prices near you",
                   "Compare tool and equipment hire from hire companies near you. See day, weekend and week prices side by side, or request a quote.", body, json_ld(ld))

    def live_areas(self) -> list[dict]:
        used = {s["area"] for s in self.suppliers}
        return [a for a in self.areas.values() if a["slug"] in used]

    def catalogue_pages(self) -> None:
        cfg = self.cfg
        nav, ld = crumbs(cfg, [("Home", "/"), ("Browse tools", "/hire/")])
        self.write("/hire/", "Tool hire categories | Hireswoop", "Every type of tool and equipment you can hire, from diggers and dumpers to carpet cleaners and floor sanders.",
                   f'<main id="main" class="wrap page">{nav}<h1>Browse tools to hire</h1><p class="lede">Pick the job to see the kit, who hires it out near you and what it costs.</p>'
                   f'{search_form(compact=True)}<ul class="cats">{cat_tiles()}</ul></main>', ld)
        for c in CATALOGUE:
            nav, ld = crumbs(cfg, [("Home", "/"), ("Browse tools", "/hire/"), (c["name"], f'/hire/{c["slug"]}/')])
            tiles = "".join(tile(f'/hire/{c["slug"]}/{t["slug"]}/', t["slug"], t["name"], t["desc"]) for t in c["tools"])
            checks = "".join(f"<li>{e(x)}</li>" for x in c["checks"])
            self.write(f'/hire/{c["slug"]}/', f'{c["name"]} hire: compare prices near you | Hireswoop',
                       f'Compare {c["name"].lower()} hire from companies near you. {c["blurb"]}.',
                       f'<main id="main" class="wrap page">{nav}<h1>{e(c["name"])} hire</h1><p class="lede">{e(c["blurb"])}. Choose a tool to compare hire companies near you.</p>'
                       f'<ul class="cats cats-wide">{tiles}</ul><div class="doc doc-in"><h2>Before you hire</h2><ul>{checks}</ul></div>{cta_box()}</main>', ld)
            for t in c["tools"]:
                self.tool_page(c, t)

    def tool_page(self, c: dict, t: dict) -> None:
        cfg, path = self.cfg, f'/hire/{c["slug"]}/{t["slug"]}/'
        nav, ld = crumbs(cfg, [("Home", "/"), ("Browse tools", "/hire/"), (c["name"], f'/hire/{c["slug"]}/'), (t["name"], path)])
        rows = self.prices_for(t["slug"])
        guide = ""
        known = [(s, p) for s, p in rows if not s.get("vat_not_stated")]      # the summary speaks of prices including VAT
        if sum(1 for _, p in known if money(p.get("day"))) >= 3:
            days = sorted(float(p["day"]) for _, p in known if money(p.get("day")))
            guide = (f'<p class="lede-2">Day hire for a {e(t["name"].lower())} runs from {money(days[0])} to {money(days[-1])} including VAT, '
                     f'across the {len(known)} prices we hold. Checked {nice_date(self.updated)}.</p>')
        costs, qa = cost_guide(t["name"], known, self.updated)
        self.cost_guides += bool(costs)
        jobs = [pr for pr in PROJECTS if self.has_projects and self.project_ok(pr) and any(i["tool"] == t["slug"] for i in pr["items"])]
        if costs and jobs:
            costs += "<p>Hiring it for a job? See what the whole job costs: " + ", ".join(f'<a href="/project-costs/{pr["slug"]}/">{e(pr["title"])}</a>' for pr in jobs) + ".</p>"
        # The national page is the one meant to answer a general search for the tool, so it carries what no town page has: prices by region
        # and what a longer hire is worth. (Search review, 25 Dec 2026: town pages were competing with it for "nail gun hire" and the like.)
        if costs:
            by_region = [(r, v[t["slug"]]["day"]) for r, v in self.region_rates.items() if t["slug"] in v]
            if len(by_region) >= 2:
                costs += (f'<h3>{e(t["name"])} hire prices by region</h3><table class="costs"><thead><tr><th>Region</th><th>Typical day</th></tr></thead><tbody>'
                          + "".join(f"<tr><td>{e(r)}</td><td>{money(d)}</td></tr>" for r, d in by_region)
                          + '</tbody></table><p class="fine">The middle day price among hire companies with a depot in each region that publish one. '
                          '<a href="/tool-hire-prices/by-region/">More tools by region</a>.</p>')
            ratio = self.ratios.get(t["slug"])
            if ratio and (ratio["weekend"] or ratio["week"]):
                bits = [f'a weekend typically costs the same as {ratio["weekend"]:.1f} days' if ratio["weekend"] else "", f'a full week the same as {ratio["week"]:.1f} days' if ratio["week"] else ""]
                costs += f'<p>Hiring for longer: {" and ".join(b for b in bits if b)}.</p>'
        if costs and t["slug"] in self.rates:
            costs += f'<p><a href="/hire-or-buy/?tool={t["slug"]}">Hire or buy a {e(t["name"].lower())}: work out which is cheaper</a></p>'
        if qa:
            self.typical[t["slug"]] = (qa[0][1].split("about ", 1)[1].split(" including VAT")[0], path)
        offer = price_ld(f'{t["name"]} hire', cfg["site_url"] + path, known, t.get("desc"))
        if qa:
            offer += json_ld({"@context": "https://schema.org", "@type": "FAQPage",
                              "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]})
        selling = {s["slug"] for s, _ in rows}
        priced_areas = sorted(a for a, depots in self.reach.items() if selling & depots.keys())
        area_links = ""
        if priced_areas:
            links = "".join(f'<a href="{path}{a}/">{e(self.areas[a]["name"])}</a>' for a in priced_areas)
            area_links = f'<h2>{e(t["name"])} hire by area</h2><div class="chips chips-left">{links}</div>'
        also = f'<p class="fine">Also called: {e(", ".join(t["also"]))}.</p>' if t.get("also") else ""
        others = "".join(tile(f'/hire/{c["slug"]}/{o["slug"]}/', o["slug"], o["name"], o["desc"]) for o in c["tools"] if o["slug"] != t["slug"])
        checks = "".join(f"<li>{e(x)}</li>" for x in c["checks"])
        typical = self.rates.get(t["slug"])
        self.write(path, (f'{t["name"]} hire: UK prices from about {money(typical["day"])} a day | Hireswoop' if typical else f'{t["name"]} hire: compare prices near you | Hireswoop'),
                   f'Compare {t["name"].lower()} hire prices from companies near you. {t["desc"]}',
                   f'<main id="main" class="wrap page">{nav}<div class="tool-head">{art(t["slug"], 96)}<div><h1>{e(t["name"])} hire</h1><p class="lede">{e(t["desc"])}</p></div></div>{also}{guide}'
                   f'{search_form(t["name"], compact=True)}<div class="doc doc-in">{costs}{area_links}<h2>Before you hire</h2><ul>{checks}</ul></div>{cta_box(t["name"])}'
                   f'<h2 class="h-sub">More in {e(c["name"].lower())}</h2><ul class="cats cats-wide">{others}</ul></main>', ld + offer)
        for a in priced_areas:
            area = self.areas[a]
            apath = f"{path}{a}/"
            nav2, ld2 = crumbs(cfg, [("Home", "/"), (c["name"], f'/hire/{c["slug"]}/'), (t["name"], path), (area["name"], apath)])
            local = self.prices_for(t["slug"], a)
            near = [r for r in local if not self.is_far(a, r[0])]
            around = any(self.reach[a].get(s["slug"]) or self.is_far(a, s) for s, _ in local)
            unpriced = self.unpriced_for(c["slug"], t["slug"], a)
            table = self.compare(t, local, unpriced, f'Hire companies in {"and around " if around else ""}{area["name"]}', a)
            # A page with one company on it is the same page in every town: offer search engines only those with a real choice.
            # Companies with a price near here; "contact for a quote" listings and companies brought in from further out don't make a local comparison.
            choice = len(near) >= THIN_BELOW
            self.mix[(min(len(near), 3), min(len(unpriced), 3))] += 1
            offer = price_ld(f'{t["name"]} hire in {area["name"]}', cfg["site_url"] + apath, [r for r in local if not r[0].get("vat_not_stated")], t.get("desc")) if choice else ""
            low = "" if local[0][0].get("vat_not_stated") else money(local[0][1].get("day"))
            title = f'{t["name"]} hire in {area["name"]} from {low} a day | Hireswoop' if low else f'{t["name"]} hire in {area["name"]}: compare prices | Hireswoop'
            self.write(apath, title,
                       f'Compare {t["name"].lower()} hire in {"and around " if around else ""}{area["name"]}: {len(local)} {"price" if len(local) == 1 else "prices"} from {"local " if len(near) == len(local) else ""}hire companies'
                       + (f', from {low} a day including VAT.' if low else '.'),
                       f'<main id="main" class="wrap page">{nav2}<div class="tool-head">{art(t["slug"], 96)}<div><h1>{e(t["name"])} hire in {e(area["name"])}</h1><p class="lede">{e(t["desc"])}</p></div></div>{table}'
                       f'<div class="doc doc-in"><h2>Before you hire</h2><ul>{checks}</ul></div>{cta_box(t["name"])}'
                       f'<p class="more"><a href="{path}">{e(t["name"])} hire: prices across the UK</a> &middot; <a href="/tool-hire/{a}/">All tool hire in {e(area["name"])}</a></p></main>', ld2 + offer, index=choice)

    def area_pages(self) -> None:
        cfg, live = self.cfg, self.live_areas()
        if not live:
            return
        nav, ld = crumbs(cfg, [("Home", "/"), ("Areas", "/tool-hire/")])
        links = "".join(f'<li><a href="/tool-hire/{a["slug"]}/"><strong>{e(a["name"])}</strong><span>{e(a.get("county"))}</span></a></li>' for a in sorted(live, key=lambda a: a["name"]))
        self.write("/tool-hire/", "Tool hire by area | Hireswoop", "Find and compare tool hire companies by town and area across the UK.",
                   f'<main id="main" class="wrap page">{nav}<h1>Tool hire by area</h1><ul class="cats">{links}</ul></main>', ld)
        for a in live:
            path = f'/tool-hire/{a["slug"]}/'
            nav, ld = crumbs(cfg, [("Home", "/"), ("Areas", "/tool-hire/"), (a["name"], path)])
            here = [s for s in self.suppliers if s["area"] == a["slug"]]
            cards = "".join(self.supplier_card(s) for s in sorted(here, key=lambda s: (not s.get("prices"), s["name"])))
            close = sorted(((d, s) for s in self.suppliers if (d := self.reach[a["slug"]].get(s["slug"]))), key=lambda x: x[0])
            nearby = (f'<h2 class="h-sub">Also near {e(a["name"])}</h2><ul class="cards">' + "".join(self.supplier_card(s, self.away(a["slug"], s)) for _, s in close) + "</ul>") if close else ""
            tools = sorted({p["tool"] for s in here + [s for _, s in close] for p in s.get("prices") or [] if p.get("tool") in TOOLS and shown(p)})
            chips = "".join(f'<a href="/hire/{TOOLS[t][0]["slug"]}/{t}/{a["slug"]}/">{e(TOOLS[t][1]["name"])}</a>' for t in tools)
            priced = f'<h2 class="h-sub">Compare prices in {e(a["name"])}</h2><div class="chips chips-left">{chips}</div>' if chips else ""
            n = len(here)
            self.write(path, f'Tool hire in {a["name"]}: compare local hire companies | Hireswoop',
                       f'{n} tool hire {"company" if n == 1 else "companies"} in {a["name"]}. Compare prices where published, or request a quote.',
                       f'<main id="main" class="wrap page">{nav}<h1>Tool hire in {e(a["name"])}</h1><p class="lede">{n} hire {"company" if n == 1 else "companies"} listed. '
                       f'Updated {nice_date(self.updated)}.</p>{search_form(compact=True)}{priced}<h2 class="h-sub">Hire companies in {e(a["name"])}</h2><ul class="cards">{cards}</ul>{nearby}{cta_box()}</main>', ld)

    def supplier_card(self, s: dict, away: str = "") -> str:
        n = len([p for p in s.get("prices") or [] if shown(p)])
        tag = f'<span class="pill pill-good">{n} {"price" if n == 1 else "prices"}</span>' if n else '<span class="pill">Contact for a quote</span>'
        cats = ", ".join(CATS[c]["name"] for c in s.get("categories") or [] if c in CATS)
        tag += TRADE if s.get("trade_only") else ""
        tag += NO_VAT if s.get("vat_not_stated") else ""
        return (f'<li><a href="/hire-companies/{s["slug"]}/"><strong>{e(s["name"])}</strong>{tag}<span>{e(", ".join(x for x in (s.get("town"), away) if x))}</span><span>{e(cats)}</span></a></li>')

    def supplier_pages(self) -> None:
        cfg = self.cfg
        for s in self.suppliers:
            a = self.areas[s["area"]]
            path = f'/hire-companies/{s["slug"]}/'
            nav, ld = crumbs(cfg, [("Home", "/"), (a["name"], f'/tool-hire/{a["slug"]}/'), (s["name"], path)])
            web, phone = safe_url(s.get("website")), re.sub(r"[^0-9+ ]", "", str(s.get("phone") or ""))
            facts = "".join(f"<li>{x}</li>" for x in (
                e(", ".join(x for x in (s.get("address"), s.get("town"), s.get("postcode")) if x)),
                f'<a href="tel:{e(phone.replace(" ", ""))}" data-out="{s["slug"]}" data-kind="phone">{e(phone)}</a>' if phone else "",
                out_link(web, s["slug"], "site", re.sub(r"^https?://(www[.])?", "", web).rstrip("/")),
                e(s.get("hours")),
                e(s.get("delivery_note") or (f"Delivers within {self.delivers(s)} miles" if self.delivers(s) else ""))) if x)
            rows = ""
            for p in sorted(s.get("prices") or [], key=lambda p: str(p.get("tool"))):
                if p.get("tool") in TOOLS and shown(p):
                    c, t = TOOLS[p["tool"]]
                    rows += (f'<div class="row"><div class="name"><a href="/hire/{c["slug"]}/{t["slug"]}/">{e(t["name"])}</a><small>{e(p["variant"]) + ", " if p.get("variant") else ""}Checked {nice_date(p.get("checked")) or nice_date(self.updated)}</small></div>'
                             + cells(p)
                             + f'<div class="act">{out_link(p.get("url"), s["slug"], "product", "View on their site", "btn btn-light")}</div></div>')
            prices = (f'<div class="demo demo-wide"><div class="demo-head"><strong>Prices</strong></div><div class="row row-head" aria-hidden="true"><span>Tool</span><span>Day</span><span>Weekend</span><span>Week</span><span></span></div>'
                      f'{rows}<p class="demo-foot">Prices include VAT. Confirm the full price, including delivery, with the hire company.</p></div>' if rows
                      else '<div class="note"><p>This company hasn\'t published prices yet. Request a quote and we\'ll pass it on.</p></div>')
            cats = "".join(f'<a href="/hire/{c}/">{e(CATS[c]["name"])}</a>' for c in s.get("categories") or [] if c in CATS)
            claimed = ('<span class="pill pill-good">Claimed by the company</span>' if s.get("claimed") else
                       f'<p class="fine">Is this your company? <a href="/claim/?company={e(s["name"])}">Claim this listing</a> to correct it and add your prices, free.</p>')
            biz = {"@context": "https://schema.org", "@type": "LocalBusiness", "name": s["name"], "url": web or cfg["site_url"] + path,
                   "address": {"@type": "PostalAddress", "addressLocality": s.get("town") or a["name"], "postalCode": s.get("postcode") or "", "addressCountry": "GB"}}
            self.write(path, f'{s["name"]}, tool hire in {a["name"]} | Hireswoop',
                       f'{s["name"]} in {a["name"]}: what they hire out, contact details and prices where published.',
                       f'<main id="main" class="wrap page">{nav}<h1>{e(s["name"])}</h1>{claimed}'
                       + ('<p class="fine">This company hires only to customers with a trade account.</p>' if s.get("trade_only") else "")
                       + ('<p class="fine">This company does not say whether its prices include VAT. They are shown here as it publishes them; ask before you book.</p>' if s.get("vat_not_stated") else "")
                       + f'<ul class="facts">{facts}</ul>'
                       f'{(chr(60) + "p class=" + chr(34) + "more" + chr(34) + chr(62) + out_link(web, s["slug"], "site", "Visit " + s["name"] + chr(39) + "s website", "btn") + "</p>") if web else ""}'
                       f'{prices}<h2 class="h-sub">What they hire out</h2><div class="chips chips-left">{cats}</div>{cta_box()}</main>', ld + json_ld(biz))

    def simple_pages(self) -> None:
        cfg, mail = self.cfg, e(self.cfg["contact_email"])
        booking = ("Hire companies marked Bookable take reservations here. You pay a 10% deposit online and the balance to the hire company."
                   if cfg.get("booking_open") else
                   "Online booking isn't open yet. It is planned for spring 2027: you'll reserve with a 10% deposit and pay the balance to the hire company.")
        hiw = Template((ROOT / "templates" / "how-it-works.html").read_text()).substitute(email=mail, booking=booking, cta=cta_box())
        self.write("/how-it-works/", "How Hireswoop works | Hireswoop", "Where our listings and prices come from, how results are ordered and how quote requests work.", hiw)
        fhc = Template((ROOT / "templates" / "for-hire-companies.html").read_text()).substitute(email=mail, options=options_list())
        self.write("/for-hire-companies/", "List your hire company free | Hireswoop",
                   "Claim your free listing, show your prices in local comparisons and take deposit-backed bookings. For UK tool and plant hire companies.", fhc)
        when = nice_date(datetime.date.today().isoformat())
        for name, title, desc in (("privacy", "Privacy notice", "What personal information Hireswoop collects and why."), ("terms", "Terms of use", "The terms for using hireswoop.co.uk.")):
            body = Template((ROOT / "templates" / f"{name}.html").read_text()).substitute(email=mail, updated=when)
            self.write(f"/{name}/", f"{title} | Hireswoop", desc, body)
        self.write("/request-a-quote/", "Request a tool hire quote | Hireswoop", "Send one request and we pass it to hire companies near you.",
                   '<main id="main" class="wrap doc"><h1>Request a quote</h1><p class="lede">Tell us what you need and where. We pass your request to hire companies near you and they reply to you directly.</p>'
                   + form_or_fallback(cfg, "quote_url", QUOTE_FORM, "request a quote") + '</main><script src="/forms.js" defer></script>', private=True)
        self.write("/claim/", "Claim your listing | Hireswoop", "Claim your hire company's free listing on Hireswoop.",
                   '<main id="main" class="wrap doc"><h1>Claim your listing</h1><p class="lede">Tell us which hire company you\'re from. We verify the claim, then you can correct the details and add your prices. It\'s free.</p>'
                   + form_or_fallback(cfg, "claim_url", CLAIM_FORM, "claim your listing") + '</main><script src="/forms.js" defer></script>', private=True)
        self.write("/search/", "Search | Hireswoop", "Search tool hire near you.",
                   f'<main id="main" class="wrap page"><h1 id="s-title">Search</h1>{search_form(compact=True)}<div id="s-results" class="results" aria-live="polite"></div>'
                   '<noscript><p>Browse <a href="/hire/">all tool categories</a>.</p></noscript></main><script src="/search.js" defer></script>', private=True)
        for path, h, p in (("/confirmed/", "Email confirmed", "Thanks. Your email address is confirmed and your request is on its way."),
                           ("/unsubscribed/", "You're unsubscribed", "We won't email that address again. To have a listing changed or removed, email us."),
                           ("/404.html", "Page not found", "That page does not exist or has moved.")):
            self.write(path, f"{h} | Hireswoop", p, f'<main id="main" class="wrap doc"><h1>{h}</h1><p class="lede">{p}</p><p><a class="btn" href="/">Back to the homepage</a></p></main>', private=True)

    def cost_words(self) -> dict[str, str]:
        """$cost_<tool> in a guide becomes today's typical day price with a link, so articles never carry stale prices."""
        out = {}
        for c in CATALOGUE:
            for t in c["tools"]:
                path = f'/hire/{c["slug"]}/{t["slug"]}/'
                name = e(t["name"].lower())
                if t["slug"] in self.typical:
                    price, _ = self.typical[t["slug"]]
                    out["cost_" + t["slug"].replace("-", "_")] = f'about {price} a day including VAT (<a href="{path}">compare {name} prices</a>)'
                else:
                    out["cost_" + t["slug"].replace("-", "_")] = f'a price that varies by hire company (<a href="{path}">compare {name} hire</a>)'
        return out

    def guide_pages(self) -> None:
        if not GUIDES:
            return
        cfg = self.cfg
        cards = "".join(f'<li><a href="/guides/{g["slug"]}/"><strong>{e(g["title"])}</strong><span>{e(g["description"])}</span></a></li>' for g in GUIDES[::-1])
        self.write("/guides/", "Tool hire guides | Hireswoop", "Plain-English guides to hiring tools and equipment in the UK.",
                   f'<main id="main" class="wrap page"><h1>Tool hire guides</h1><ul class="cats cats-wide">{cards}</ul></main>')
        for g in GUIDES:
            body = Template((ROOT / "templates" / "guides" / f'{g["slug"]}.html').read_text()).substitute(cta=cta_box(), **self.cost_words())
            jobs = [pr for pr in PROJECTS if pr.get("guide") == g["slug"] and self.has_projects and self.project_ok(pr)]
            if jobs and "</main>" in body:      # the matching project page prices the whole job
                body = body.replace("</main>", "<p>What the whole job costs in tool hire: " + ", ".join(
                    f'<a href="/project-costs/{pr["slug"]}/">{e(pr["title"])}</a>' for pr in jobs) + ".</p></main>", 1)
            ld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"], "description": g["description"], "datePublished": g["date"],
                  "dateModified": g.get("updated", g["date"]), "author": {"@type": "Organization", "name": "Hireswoop"}, "publisher": {"@type": "Organization", "name": "Hireswoop"},
                  "mainEntityOfPage": f'{cfg["site_url"]}/guides/{g["slug"]}/'}
            self.write(f'/guides/{g["slug"]}/', f'{g["title"]} | Hireswoop', g["description"], body, json_ld(ld))

    def project_ok(self, pr: dict) -> bool:
        """A project page needs two tools with a typical price."""
        return sum(i["tool"] in self.rates for i in pr["items"]) >= 2

    def local_rates(self, keep) -> dict[str, dict]:
        """Typical prices per tool among the depots `keep` picks (a region or a county), by where the depot is, not where it delivers."""
        rows: dict[str, list] = {}
        for s in self.suppliers:
            if s.get("vat_not_stated") or not keep(s):
                continue
            for p in s.get("prices") or []:
                if p.get("tool") in TOOLS and shown(p):
                    rows.setdefault(p["tool"], []).append((s, p))
        return {tool: r for tool, found in rows.items() if (r := typical_rates(found))}

    def price_index_page(self) -> None:
        """Every tool's typical published hire price in one place, by category, with the figures as a file anyone can cite."""
        if not self.rates:
            return
        site, when = self.cfg["site_url"], nice_date(self.updated)
        companies = len({s.get("chain") or s["name"].strip().lower() for s in self.suppliers if any(shown(p) for p in s.get("prices") or [])})
        sections, lines = "", ["category,tool,typical_day_gbp,typical_weekend_gbp,typical_week_gbp,lowest_day_gbp,highest_day_gbp,companies,page"]
        for c in CATALOGUE:
            rows = ""
            for t in c["tools"]:
                r = self.rates.get(t["slug"])
                if not r:
                    continue
                rows += (f'<tr><td><a href="/hire/{c["slug"]}/{t["slug"]}/">{e(t["name"])}</a></td><td>{money(r["day"])}</td><td>{money(r["weekend"]) or "&ndash;"}</td>'
                         f'<td>{money(r["week"]) or "&ndash;"}</td><td>{money(r["low"])} to {money(r["high"])}</td><td>{r["n"]}</td></tr>')
                lines.append(",".join(str(x if x is not None else "") for x in (c["name"].replace(",", ""), t["name"].replace(",", ""), r["day"], r["weekend"], r["week"], r["low"], r["high"], r["n"],
                                                                                 f'{site}/hire/{c["slug"]}/{t["slug"]}/')))
            if rows:
                sections += (f'<h2 id="{c["slug"]}">{e(c["name"])}</h2><table class="costs"><thead><tr><th>Tool</th><th>Typical day</th><th>Typical weekend</th><th>Typical week</th>'
                             f'<th>Day price range</th><th>Companies</th></tr></thead><tbody>{rows}</tbody></table>')
        (self.out / "tool-hire-prices.csv").write_text("\n".join(lines) + "\n")
        ld = json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": "UK tool hire prices", "url": f"{site}/tool-hire-prices/",
                         "description": f"Typical day, weekend and week hire prices for {len(self.rates)} tools and machines, taken from the prices UK hire companies publish on their own websites.",
                         "dateModified": self.updated, "creator": {"@type": "Organization", "name": "Hireswoop", "url": site},
                         "isAccessibleForFree": True, "spatialCoverage": "United Kingdom", "variableMeasured": ["Day hire price", "Weekend hire price", "Week hire price"],
                         "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{site}/tool-hire-prices.csv"}]})
        body = (
            '<main id="main" class="wrap doc"><h1>UK tool hire prices</h1>'
            f'<p class="lede">What it typically costs to hire {len(self.rates)} tools and machines, from the prices {companies} UK hire companies publish on their own websites. Checked {when}.</p>'
            '<p>Each figure is the middle price across the companies that publish one, so half charge more and half charge less. Follow a tool to compare the companies near you.</p>'
            f'{sections}'
            '<h2 id="method">How these prices are worked out</h2><ul>'
            '<li>Every price comes from a hire company\'s own website. We do not estimate, and we do not use prices sent to us privately.</li>'
            '<li>Each company counts once per tool, however many depots it has, so a national chain does not outweigh the independents.</li>'
            '<li>A typical price is shown only when at least three companies publish one. The range is the lowest and highest day price among them.</li>'
            '<li>Prices include VAT. Companies whose site does not say whether VAT is included are left out of these figures.</li>'
            '<li>Delivery, damage waiver, fuel and consumables are extra and vary by company.</li></ul>'
            f'<p>The figures are free to use with a link to this page. <a href="/tool-hire-prices.csv">Download them as a spreadsheet file</a>.</p>'
            f'{self.price_extras()}'
            f'{cta_box()}</main>')
        self.write("/tool-hire-prices/", "UK tool hire prices: typical day and week rates | Hireswoop",
                   f"Typical day, weekend and week hire prices for {len(self.rates)} tools, from the rates {companies} UK hire companies publish. Checked {when}.", body,
                   head_extra=f'<script type="application/ld+json">{ld.replace("</", "<\\/")}</script>')

    def project_pages(self) -> None:
        """What it costs to hire everything for a job, from the typical prices we hold. How long each tool is needed is an assumption, stated on the page."""
        built, when = [], nice_date(self.updated)
        for pr in PROJECTS if self.has_projects else []:
            rows, total, priced = "", 0, 0
            for it in pr["items"]:
                if it["tool"] not in TOOLS:
                    continue
                cat, t = TOOLS[it["tool"]]
                r, days = self.rates.get(it["tool"]), it["days"]
                long = (f'<input class="days" type="number" min="1" max="60" step="1" value="{days}" data-tool="{t["slug"]}" aria-label="Days of {e(t["name"].lower())} hire"> '
                        f'{"day" if days == 1 else "days"}') if self.rates.get(it["tool"]) else f'{days} {"day" if days == 1 else "days"}'
                if r:
                    cost, how = hire_cost(r, days)
                    total, priced = total + cost, priced + 1
                    price = f'<span data-cost="{t["slug"]}">{money(cost)}<br><span class="sub">{how}</span></span>'
                else:
                    price = '<span class="sub">No typical price yet</span>'
                rows += f'<tr><td><a href="/hire/{cat["slug"]}/{t["slug"]}/">{e(t["name"])}</a><br><span class="sub">{e(it["why"])}</span></td><td>{long}</td><td>{price}</td></tr>'
            if priced < 2:
                continue
            every = priced == len([i for i in pr["items"] if i["tool"] in TOOLS])
            title = f'Tool hire cost to {pr["title"]}'
            guide = next((g for g in GUIDES if g["slug"] == pr.get("guide")), None)
            body = (
                f'<main id="main" class="wrap doc"><p class="crumbs"><a href="/project-costs/">Project costs</a></p><h1>What it costs to hire the tools to {e(pr["title"])}</h1>'
                f'<p class="lede">About {money(total)} at typical hire prices, for {e(pr["size"])}.</p><p>{e(pr["intro"])}</p>'
                f'<table class="costs"><thead><tr><th>Tool</th><th>How long</th><th>Typical hire cost</th></tr></thead><tbody>{rows}'
                f'<tr><td><strong>Total{"" if every else " for the tools priced"}</strong></td><td></td><td><strong id="pc-total">{money(total)}</strong></td></tr></tbody></table>'
                '<p class="fine">Change the number of days to match your job and the total follows.</p>'
                f'<p class="fine">Prices include VAT and are the middle price across the hire companies that publish one, taken from their own websites. Checked {when}. '
                'How long you need each tool is our assumption for a job of this size: yours may be quicker or slower, and a bigger job needs longer.</p>'
                f'<h2>What the total leaves out</h2><p>{e(pr["extras"])} Delivery and collection, damage waiver and a deposit are also extra, and vary by company.</p>'
                '<h2>Keeping the cost down</h2><ul>'
                '<li>Ask for a weekend rate: many companies charge little more than a day for Friday afternoon to Monday morning.</li>'
                '<li>Have the ground, materials and skip ready before the hire starts, so you are not paying for a machine to stand idle.</li>'
                '<li>Hire everything from one company where you can, and ask what they will do on delivery for the lot.</li></ul>'
                + (f'<p>Read the guide: <a href="/guides/{guide["slug"]}/">{e(guide["title"])}</a>.</p>' if guide else "")
                + '<p>Compare what hire companies near you charge by following any tool above, or <a href="/hire-or-buy/">work out whether to hire or buy</a>.</p>'
                f'{cta_box()}</main>'
                + '<script type="application/json" id="pc-data">' + json.dumps({i["tool"]: {k: self.rates[i["tool"]][k] for k in ("day", "weekend", "week")}
                                                                                for i in pr["items"] if i["tool"] in self.rates}, separators=(",", ":")) + '</script>'
                '<script src="/project.js" defer></script>')
            self.write(f'/project-costs/{pr["slug"]}/', f"{title}: typical prices | Hireswoop",
                       f'About {money(total)} at typical UK hire prices to {pr["title"]}: what you need, for how long, and what is extra. Checked {when}.', body)
            built.append((pr, total))
        if not built:
            return
        cards = "".join(f'<li><a href="/project-costs/{p["slug"]}/">{e(p["title"][0].upper() + p["title"][1:])}</a> <span class="sub">about {money(t)} in tool hire, for {e(p["size"])}</span></li>' for p, t in built)
        self.write("/project-costs/", "Tool hire costs by project | Hireswoop",
                   f"What it costs to hire the tools for {len(built)} common jobs, from laying a patio to sanding a floor, at typical UK hire prices. Checked {when}.",
                   '<main id="main" class="wrap doc"><h1>Tool hire costs by project</h1>'
                   '<p class="lede">What it costs to hire everything for a job, worked out from the prices hire companies publish.</p>'
                   f'<ul class="plain">{cards}</ul>'
                   '<p class="fine">Each total uses the typical hire price for each tool and our assumption of how long it is needed. Materials, delivery and waste are extra.</p>'
                   f'{cta_box()}</main>')

    def price_extras(self) -> str:
        """Links from the main price page to the regional, county and weekend pages that were built."""
        out = ""
        if self.regional:
            out += '<p><a href="/tool-hire-prices/by-region/">Hire prices by region</a>: how the same tools compare across the UK.</p>'
        if self.counties:
            out += "<p>Prices by county: " + ", ".join(f'<a href="/tool-hire-prices/{slug}/">{e(name)}</a>' for name, slug in self.counties) + ".</p>"
        if self.weekend_page:
            out += '<p><a href="/tool-hire-prices/weekend-rates/">Weekend and week rates</a>: what a weekend or a week costs against a single day.</p>'
        return out

    def plan_price_pages(self) -> None:
        """Works out which regional, county and weekend pages there is enough data for, before any page that links to them is written."""
        self.region_rates = {r: self.local_rates(lambda s, r=r: region_of(s.get("postcode")) == r) for r in REGIONS}
        self.region_rates = {r: v for r, v in self.region_rates.items() if sum(t in v for t in HEADLINE_TOOLS) >= 3}
        self.regional = len(self.region_rates) >= 2
        county_of = {slug: a.get("county") for slug, a in self.areas.items() if a.get("county")}
        self.county_rates = {}
        for county in sorted(set(county_of.values())):
            rates = self.local_rates(lambda s, c=county: county_of.get(s["area"]) == c)
            if len(rates) >= COUNTY_MIN_TOOLS and slugify(county) not in ("by-region", "weekend-rates"):
                self.county_rates[county] = rates
        self.counties = [(c, slugify(c)) for c in self.county_rates]
        # What a weekend and a week cost against a day, company by company: only where one company publishes both.
        self.ratios = {}
        for slug in self.rates:
            per_co: dict[str, dict] = {}
            for s in self.suppliers:
                if s.get("vat_not_stated"):
                    continue
                for p in s.get("prices") or []:
                    if p.get("tool") == slug and money(p.get("day")):
                        per_co.setdefault(s.get("chain") or s["name"].strip().lower(), p)
            got = {k: [float(p[k]) / float(p["day"]) for p in per_co.values() if money(p.get(k)) and float(p[k]) >= float(p["day"])] for k in ("weekend", "week")}
            if len(got["weekend"]) >= 3 or len(got["week"]) >= 3:
                self.ratios[slug] = {k: (round(median(v), 2) if len(v) >= 3 else None) for k, v in got.items()} | {"n": max(len(got["weekend"]), len(got["week"]))}
        self.weekend_page = len(self.ratios) >= 3

    def regional_and_county_pages(self) -> None:
        when, site = nice_date(self.updated), self.cfg["site_url"]
        fine = (f'<p class="fine">Prices include VAT and are the middle day price across the hire companies with a depot there that publish one, one price per company, '
                f'from their own websites. A figure needs at least three companies; a dash means too few publish a price. Checked {when}.</p>')
        if self.regional:
            regions = list(self.region_rates)
            head = "".join(f"<th>{e(r)}</th>" for r in regions)
            rows, spread = "", []
            for slug in HEADLINE_TOOLS:
                if slug not in self.rates:
                    continue
                cat, t = TOOLS[slug]
                cells = [self.region_rates[r].get(slug, {}).get("day") for r in regions]
                if sum(c is not None for c in cells) < 2:
                    continue
                known = [(c, r) for c, r in zip(cells, regions) if c is not None]
                lo, hi = min(known), max(known)
                if lo[0] and hi[0] > lo[0]:
                    spread.append((round((hi[0] / lo[0] - 1) * 100), t["name"], lo, hi))
                rows += (f'<tr><td><a href="/hire/{cat["slug"]}/{slug}/">{e(t["name"])}</a></td><td>{money(self.rates[slug]["day"])}</td>'
                         + "".join(f'<td>{money(c) or "&ndash;"}</td>' for c in cells) + "</tr>")
            if rows:
                finding = ""
                if spread:
                    pct, name, lo, hi = max(spread)
                    finding = (f'<p>The widest gap is for the {e(name.lower())}: a typical {money(hi[0])} a day in {e(hi[1])} against {money(lo[0])} in {e(lo[1])}, {pct}% more.</p>')
                self.write("/tool-hire-prices/by-region/", "Tool hire prices by UK region | Hireswoop",
                           f"How typical day hire prices for common tools compare across {len(regions)} UK regions, from the rates hire companies publish. Checked {when}.",
                           '<main id="main" class="wrap doc"><p class="crumbs"><a href="/tool-hire-prices/">UK tool hire prices</a></p><h1>Tool hire prices by region</h1>'
                           f'<p class="lede">The typical day price of {rows.count("<tr>")} commonly hired tools in {len(regions)} parts of the UK.</p>{finding}'
                           f'<div class="scroll"><table class="costs"><thead><tr><th>Tool</th><th>UK</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>{fine}'
                           '<p class="fine">Regions are grouped by postcode area, so a few places near a border sit in the neighbouring region. National chains usually charge one price everywhere, '
                           'which narrows the gaps: most of the difference between regions comes from independent hire companies.</p>'
                           f'<p>See <a href="/tool-hire-prices/">typical prices for every tool</a>, or compare the hire companies near you from any tool above.</p>{cta_box()}</main>')
        for county, rates in self.county_rates.items():
            rows, cheaper, dearer = "", 0, 0
            for c in CATALOGUE:
                for t in c["tools"]:
                    r, uk = rates.get(t["slug"]), self.rates.get(t["slug"])
                    if not r or not uk:
                        continue
                    diff = r["day"] - uk["day"]
                    cheaper, dearer = cheaper + (diff < 0), dearer + (diff > 0)
                    note = "the same" if not diff else f'{money(abs(diff))} {"less" if diff < 0 else "more"}'
                    rows += (f'<tr><td><a href="/hire/{c["slug"]}/{t["slug"]}/">{e(t["name"])}</a></td><td>{money(r["day"])}</td><td>{money(r["week"]) or "&ndash;"}</td>'
                             f'<td>{money(uk["day"])}</td><td>{note}</td><td>{r["n"]}</td></tr>')
            towns = sorted((a for a in self.live_areas() if a.get("county") == county), key=lambda a: a["name"])
            n = rows.count("<tr>")
            if n < COUNTY_MIN_TOOLS:
                continue
            verdict = (f"Of {n} tools with a typical local price, {cheaper} cost less a day here than the UK figure and {dearer} cost more.")
            self.write(f"/tool-hire-prices/{slugify(county)}/", f"Tool hire prices in {county}: typical day and week rates | Hireswoop",
                       f"Typical day and week hire prices for {n} tools in {county}, set against the UK figure, from the rates local hire companies publish. Checked {when}.",
                       f'<main id="main" class="wrap doc"><p class="crumbs"><a href="/tool-hire-prices/">UK tool hire prices</a></p><h1>Tool hire prices in {e(county)}</h1>'
                       f'<p class="lede">What hire companies with a depot in {e(county)} typically charge, against the UK figure. {verdict}</p>'
                       f'<table class="costs"><thead><tr><th>Tool</th><th>Typical day in {e(county)}</th><th>Typical week</th><th>UK typical day</th><th>Against the UK</th><th>Companies</th></tr></thead>'
                       f'<tbody>{rows}</tbody></table>{fine}'
                       + ("<h2>Compare hire companies by town</h2><p>" + ", ".join(f'<a href="/tool-hire/{a["slug"]}/">{e(a["name"])}</a>' for a in towns) + ".</p>" if towns else "")
                       + f'{cta_box()}</main>')
        if self.weekend_page:
            rows, wk, we = "", [], []
            for c in CATALOGUE:
                for t in c["tools"]:
                    r = self.ratios.get(t["slug"])
                    if not r:
                        continue
                    we += [r["weekend"]] if r["weekend"] else []
                    wk += [r["week"]] if r["week"] else []
                    rows += (f'<tr><td><a href="/hire/{c["slug"]}/{t["slug"]}/">{e(t["name"])}</a></td><td>{money(self.rates[t["slug"]]["day"])}</td>'
                             f'<td>{f"{r['weekend']:.1f} days" if r["weekend"] else "&ndash;"}</td><td>{f"{r['week']:.1f} days" if r["week"] else "&ndash;"}</td><td>{r["n"]}</td></tr>')
            lede = " ".join(x for x in (
                f"A weekend typically costs the same as {median(we):.1f} days." if we else "",
                f"A full week typically costs the same as {median(wk):.1f} days." if wk else "") if x)
            self.write("/tool-hire-prices/weekend-rates/", "Weekend and week tool hire rates against the day rate | Hireswoop",
                       f"What a weekend or a week of tool hire costs against a single day, for {rows.count('<tr>')} tools, from the rates UK hire companies publish. Checked {when}.",
                       '<main id="main" class="wrap doc"><p class="crumbs"><a href="/tool-hire-prices/">UK tool hire prices</a></p><h1>Weekend and week hire rates</h1>'
                       f'<p class="lede">{lede}</p>'
                       '<p>Hire companies rarely charge seven day rates for a week, or two for a weekend. This table shows how many day rates each longer hire is worth, '
                       'so you can see when it pays to keep a tool longer.</p>'
                       '<table class="costs"><thead><tr><th>Tool</th><th>Typical day</th><th>A weekend costs</th><th>A week costs</th><th>Companies</th></tr></thead>'
                       f'<tbody>{rows}</tbody></table>'
                       f'<p class="fine">Each figure compares one company\'s own weekend or week price with its own day price, then takes the middle across companies that publish both. '
                       f'It needs at least three companies. Prices from hire companies\' own websites. Checked {when}.</p>'
                       '<h2>What this means when you hire</h2><ul>'
                       '<li>If a job might run into a second day, ask for the weekend rate before you book a single day.</li>'
                       + (f'<li>Once a job runs past {int(median(wk))} {"day" if int(median(wk)) == 1 else "days"}, ask for the week rate: it is usually cheaper than paying by the day.</li>' if wk else "") +
                       '<li>What counts as a weekend varies: often Friday afternoon to Monday morning, but ask.</li></ul>'
                       f'<p>See <a href="/tool-hire-prices/">typical prices for every tool</a> or <a href="/project-costs/">what whole jobs cost</a>.</p>{cta_box()}</main>')

    def hire_or_buy_page(self) -> None:
        """A calculator that sets the typical hire price we hold against what the visitor would pay to buy. We never state a purchase price ourselves."""
        if not self.rates:
            return
        tools = sorted(((TOOLS[slug][1]["name"], slug, TOOLS[slug][0]["slug"], r) for slug, r in self.rates.items()), key=lambda x: x[0].lower())
        options = "".join(f'<option value="{slug}">{e(name)}</option>' for name, slug, _, _ in tools)
        rows = "".join(f'<tr><td><a href="/hire/{cat}/{slug}/">{e(name)}</a></td><td>{money(r["day"])}</td><td>{money(r["week"]) or "&ndash;"}</td><td>{r["n"]}</td></tr>'
                       for name, slug, cat, r in tools)
        data = json.dumps({slug: {"n": name, "d": r["day"], "w": r["week"], "c": r["n"]} for name, slug, _, r in tools}, separators=(",", ":")).replace("</", "<\\/")
        body = (
            '<main id="main" class="wrap doc"><h1>Hire or buy: which is cheaper?</h1>'
            f'<p class="lede">Pick a tool, enter what it would cost you to buy and how many days you expect to use it. '
            f'We set that against the typical hire price from hire companies\' own published rates, for {len(tools)} tools.</p>'
            '<form class="form" id="hb" novalidate>'
            f'<label for="hb-tool">Tool</label><select id="hb-tool" name="tool">{options}</select>'
            '<div class="two"><div><label for="hb-buy">Price to buy it (&pound;)</label><input id="hb-buy" name="buy" type="number" inputmode="decimal" min="0" step="1"></div>'
            '<div><label for="hb-days">Days you expect to use it</label><input id="hb-days" name="days" type="number" inputmode="numeric" min="1" step="1"></div></div>'
            '<label for="hb-sell">What you could sell it for afterwards (&pound;) <span class="opt">optional</span></label>'
            '<input id="hb-sell" name="sell" type="number" inputmode="decimal" min="0" step="1"></form>'
            '<div class="note" id="hb-out" aria-live="polite"><p>Enter a purchase price and the number of days to see the comparison.</p></div>'
            '<noscript><p class="fine">The calculator needs JavaScript. The typical hire prices it uses are in the table below.</p></noscript>'
            '<p class="fine">Hire costs use the typical day rate, and the typical week rate where a full week works out cheaper. A week rate only applies when the days fall within one hire. '
            'Enter a purchase price you have seen for the make and model you would buy: we do not estimate what tools cost to buy.</p>'
            '<h2>What the sums leave out</h2><ul>'
            '<li><strong>Hire extras.</strong> Delivery and collection, damage waiver, a deposit, fuel, and consumables such as blades, discs or sanding sheets. Ask for the total before you book.</li>'
            '<li><strong>Owning extras.</strong> Servicing, repairs and replacement parts, somewhere dry and secure to keep it, and a way to move it.</li>'
            '<li><strong>Breakdowns.</strong> A hire company services its kit between hires and will usually swap a machine that fails. With your own, the repair and the lost time are yours.</li>'
            '<li><strong>How the days fall.</strong> Ten days in one stretch is one or two week rates. Ten separate days over three years is ten day rates, and may be ten deliveries.</li>'
            '<li><strong>The right size for each job.</strong> Hiring lets you take a bigger or smaller machine next time. Buying fixes the choice.</li></ul>'
            '<h2>Typical hire prices</h2>'
            f'<table class="costs"><thead><tr><th>Tool</th><th>Typical day</th><th>Typical week</th><th>Companies</th></tr></thead><tbody>{rows}</tbody></table>'
            f'<p class="fine">Prices include VAT. Each is the middle price across the hire companies shown, one price per company, taken from each company\'s own website. Checked {nice_date(self.updated)}.</p>'
            f'{cta_box()}</main><script type="application/json" id="hb-data">{data}</script><script src="/calc.js" defer></script>')
        self.write("/hire-or-buy/", "Hire or buy calculator: which is cheaper? | Hireswoop",
                   f"Work out whether to hire or buy a tool. Compare your purchase price with typical UK hire prices for {len(tools)} tools, from hire companies' published rates.", body)

    def machine_files(self) -> None:
        cfg, site = self.cfg, self.cfg["site_url"]
        # A search engine trusts "last changed" only if it is true, so a page keeps its date until what it says changes.
        changed = {p: (self.seen[p][1] if self.seen.get(p, [None])[0] == self.prints.get(p) else self.updated) for p in self.paths}
        (self.out / "lastmod.json").write_text(json.dumps({p: [self.prints.get(p, ""), changed[p]] for p in self.paths}, separators=(",", ":")))

        def urlset(paths: list[str]) -> str:
            urls = "".join(f"<url><loc>{site}{p}</loc><lastmod>{changed[p]}</lastmod></url>" for p in paths)
            return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'

        # One sitemap per kind of page, the pages that matter most first: the national tool, price and guide pages are a few hundred
        # addresses that should not wait behind tens of thousands of town pages. Search Console then reports on each kind separately.
        def kind(p: str) -> str:
            if p.startswith("/hire-companies/") and p != "/hire-companies/":
                return "companies"
            if p.startswith("/tool-hire/") and p != "/tool-hire/":
                return "towns"
            return "local" if p.startswith("/hire/") and p.count("/") == 5 else "main"
        files: list[tuple[str, list[str]]] = []
        for name in ("main", "towns", "companies", "local"):
            mine = [p for p in self.paths if kind(p) == name]
            parts = [mine[i:i + SITEMAP_MAX] for i in range(0, len(mine), SITEMAP_MAX)]
            files += [(f"sitemap-{name}.xml" if len(parts) == 1 else f"sitemap-{name}-{i}.xml", part) for i, part in enumerate(parts, 1)]
        for name, part in files:
            (self.out / name).write_text(urlset(part))
        items = "".join(f"<sitemap><loc>{site}/{name}</loc><lastmod>{max(changed[p] for p in part)}</lastmod></sitemap>" for name, part in files)
        (self.out / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</sitemapindex>\n')
        if cfg.get("launched"):
            robots = ("User-agent: *\nAllow: /\n\n" + "".join(f"User-agent: {b}\nAllow: /\n\n" for b in AI_CRAWLERS) + f"Sitemap: {site}/sitemap.xml\n")
        else:
            robots = "User-agent: *\nDisallow: /\n"
        (self.out / "robots.txt").write_text(robots)
        by_slug = {s["slug"]: s for s in self.suppliers}
        pairs = sorted({f'{p.get("tool")}|{a}' for a, depots in self.reach.items() for d in depots for p in by_slug[d].get("prices") or []
                        if shown(p) and p.get("tool") in TOOLS})
        # Which tools have a comparison page in each town: one bit per tool in catalogue order, four to a hex digit. A list of pairs ran to megabytes.
        order_of = {slug: i for i, slug in enumerate(t["slug"] for c in CATALOGUE for t in c["tools"])}
        has: dict[str, str] = {}
        for pair in pairs:
            tool, area = pair.split("|")
            has.setdefault(area, [0] * (len(order_of) // 4 + 1))[order_of[tool] // 4] |= 1 << (order_of[tool] % 4)
        has = {a: "".join("%x" % d for d in digits) for a, digits in has.items()}
        # Any postcode district close to a town we cover is sent to the nearest one, so a search works where we have no depot in the district itself.
        near = {}
        for code, pt in DISTRICTS.items():
            best = min(((miles(pt, c), a) for a, c in self.centre.items() if abs(pt[0] - c[0]) < 0.4), default=None)
            if best and best[0] <= SEARCH_MILES:
                near[code] = best[1]
        places = {name: near[code] for name, code in PLACES.items() if code in near}
        index = {"tools": [{"n": t["name"], "u": f'/hire/{c["slug"]}/{t["slug"]}/', "s": t["slug"], "k": t.get("also") or []} for c in CATALOGUE for t in c["tools"]],
                 "cats": [{"n": c["name"], "u": f'/hire/{c["slug"]}/', "k": SEARCH_KEYS.get(c["slug"], []), "t": [order_of[t["slug"]] for t in c["tools"]]} for c in CATALOGUE],
                 "words": SEARCH_WORDS, "generic": SEARCH_GENERIC,
                 "areas": [{"n": a["name"], "s": a["slug"], "d": a.get("districts") or [], "c": [round(x, 3) for x in self.centre[a["slug"]]]}
                           for a in self.live_areas() if a["slug"] in self.centre], "has": has, "near": near, "places": places}
        (self.out / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
        # The search box's suggestions as you type: tool and category names and their other names only, so it is a few kilobytes.
        (self.out / "suggest.json").write_text(json.dumps([[t["name"], t.get("also") or []] for c in CATALOGUE for t in c["tools"]]
                                                           + [[c["name"], SEARCH_KEYS.get(c["slug"], []), 1] for c in CATALOGUE], ensure_ascii=False, separators=(",", ":")))
        priced = sum(1 for s in self.suppliers if any(shown(p) for p in s.get("prices") or []))
        counts = (f"- Hire companies listed on {nice_date(self.updated)}: {len(self.suppliers):,} across {len(self.live_areas()):,} areas; {priced:,} publish prices\n"
                  if self.suppliers else "")
        (self.out / "llms.txt").write_text(
            "# Hireswoop\n\n"
            "> A UK comparison service for tool and equipment hire. It lists local hire companies, shows their day, weekend and week prices side by side "
            "where they publish them, and passes quote requests to companies that don't.\n\n"
            + counts +
            f"- Covers {len(CATALOGUE)} categories and {len(TOOLS)} tools: " + ", ".join(c["name"] for c in CATALOGUE) + "\n"
            "- Free for customers. Hireswoop is not a hire company; the hire agreement is with the hire company.\n"
            "- Prices come from the hire company or its published price list, include VAT unless stated, and show the date last checked.\n"
            "- Hire companies: Listed and Priced are free. Bookable takes a 10% deposit from the customer, kept as Hireswoop's fee.\n"
            f"- Contact: {cfg['contact_email']}\n\n## Pages\n\n"
            f"- [Home]({site}/): search by tool and postcode or town\n- [Browse tools]({site}/hire/): every category and tool\n"
            + (f"- [Areas]({site}/tool-hire/): hire companies by town\n" if self.suppliers else "")
            + (f"- [UK tool hire prices]({site}/tool-hire-prices/): the typical day, weekend and week hire price of every tool, with a CSV file\n" if self.rates else "")
            + (f"- [Tool hire costs by project]({site}/project-costs/): what it costs to hire everything for common jobs\n" if self.has_projects else "")
            + (f"- [Hire or buy calculator]({site}/hire-or-buy/): typical day and week hire prices by tool, set against a purchase price\n" if self.rates else "")
            + f"- [How it works]({site}/how-it-works/): where listings and prices come from and how results are ordered\n"
            f"- [For hire companies]({site}/for-hire-companies/): the listing options and what each costs\n"
            + "".join(f"- [{c['name']} hire]({site}/hire/{c['slug']}/): {c['blurb']}\n" for c in CATALOGUE)
            + "".join(f"- [{g['title']}]({site}/guides/{g['slug']}/): {g['description']}\n" for g in GUIDES)
            + f"- [Privacy notice]({site}/privacy/)\n- [Terms of use]({site}/terms/)\n")

    def build(self) -> None:
        if self.out.exists():
            shutil.rmtree(self.out)
        shutil.copytree(ROOT / "static", self.out)
        (self.out / "art").mkdir()
        for slug, inner in ART.items():
            (self.out / "art" / f"{slug}.svg").write_text(svg(inner))
        self.home()
        self.catalogue_pages()
        self.area_pages()
        self.supplier_pages()
        self.guide_pages()
        self.hire_or_buy_page()
        self.price_index_page()
        self.regional_and_county_pages()
        self.project_pages()
        self.simple_pages()
        self.machine_files()


def fetch_data(url: str, tries: int = 4, wait: int = 45) -> dict:
    """The data service sometimes answers 503 for a minute or two (seen while the price loader is writing): try again before failing the build."""
    import time
    for attempt in range(1, tries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hireswoop-site-build"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read())
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as err:
            if attempt == tries or (isinstance(err, urllib.error.HTTPError) and err.code < 500):
                raise
            print(f"Data service not ready ({err}); trying again in {wait * attempt}s.")
            time.sleep(wait * attempt)
    return {}


def main() -> int:
    cfg = json.loads((ROOT / "config.json").read_text())
    if len(sys.argv) > 1:
        data = json.loads(Path(sys.argv[1]).read_text())
    elif cfg.get("data_url"):
        data = fetch_data(cfg["data_url"])
    else:
        data = {}
    n = len(data.get("suppliers") or [])
    if cfg.get("launched") and n < MIN_SUPPLIERS_WHEN_LIVE:
        print(f"Refusing to publish: only {n} hire companies in the data, which suggests a data fault.")
        return 1
    seen = {}
    try:                                                    # when each page last changed, as the live site has it; without it every page is dated today
        with urllib.request.urlopen(urllib.request.Request(cfg["site_url"] + "/lastmod.json", headers={"User-Agent": "hireswoop-site-build"}), timeout=60) as resp:
            seen = json.loads(resp.read())
    except Exception as err:
        print(f"No record of when pages last changed ({err}): every page is dated today.")
    site = Site(cfg, data, ROOT / "dist", seen if len(sys.argv) <= 1 else {})
    site.build()
    print(f"Held back from search engines as too thin: {site.held_back} pages. Tool pages with a cost guide: {site.cost_guides}.")
    print("Tool-in-town pages by (priced companies, unpriced companies), 3 = 3 or more:", dict(sorted(site.mix.items())))
    print(f"Built {len(site.paths)} public pages with {site.companies} hire companies in {len(site.suppliers)} branches. "
          f"{'Visible to' if site.cfg['launched'] else 'Hidden from'} search engines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
