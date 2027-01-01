import json
import re
from pathlib import Path

import build

ROOT = Path(__file__).parent.parent
SAMPLE = json.loads((ROOT / "tests" / "sample_data.json").read_text())
CFG = json.loads((ROOT / "config.json").read_text())


def make(tmp_path, data=None, **cfg):
    site = build.Site({**CFG, **cfg}, SAMPLE if data is None else data, tmp_path / "dist")
    site.build()
    return site, tmp_path / "dist"


def has(ix, tool, area):
    """Reads the search index the way search.js does: one bit per tool, in the order of ix["tools"], four to a hex digit."""
    at = [t["s"] for t in ix["tools"]].index(tool)
    return bool(int((ix["has"].get(area) or "")[at >> 2:(at >> 2) + 1] or "0", 16) >> (at & 3) & 1)


def read(out, path):
    return (out / path.strip("/") / "index.html").read_text() if not path.endswith(".html") else (out / path.strip("/")).read_text()


def test_money_and_dates():
    assert build.money(108) == "£108" and build.money(42.5) == "£42.50" and build.money(None) == "" and build.money("x") == ""
    assert build.nice_date("2027-01-05") == "5 January 2027" and build.nice_date("soon") == ""


def test_builds_with_no_directory_data(tmp_path):
    site, out = make(tmp_path, data={})
    home = read(out, "/")
    assert "Compare tool hire prices near you" in home and "Tool hire by area" not in home
    assert not (out / "tool-hire").exists() and not (out / "hire-companies").exists()
    for c in build.CATALOGUE:
        assert (out / "hire" / c["slug"] / "index.html").exists()
        for t in c["tools"]:
            assert (out / "hire" / c["slug"] / t["slug"] / "index.html").exists()


def test_every_internal_link_resolves(tmp_path):
    _, out = make(tmp_path, launched=True)
    for page in out.rglob("*.html"):
        for href in re.findall(r'href="(/[^"#?]*)', page.read_text()):
            target = out / href.lstrip("/")
            assert target.is_file() or (target / "index.html").is_file(), f"{page.relative_to(out)} links to missing {href}"


def test_comparison_orders_by_day_price_and_lists_unpriced(tmp_path):
    _, out = make(tmp_path)
    page = read(out, "/hire/diggers-and-excavators/mini-digger/tonbridge/")
    assert page.index("Sample Hire One") < page.index("Sample Hire Two") < page.index("Contact for a quote")
    assert "Lowest day price" in page and "£108" in page and "Checked 5 January 2027" in page
    assert "from £108 a day" in page and "1.5 tonne, Tonbridge, Checked 5 January 2027" in page
    assert "1.5 tonne, Checked 5 January 2027" in read(out, "/hire-companies/sample-hire-one/")
    # A price in another area does not leak into this one.
    assert "Sample Hire Four" not in page


def test_untrusted_text_is_escaped_and_bad_links_dropped(tmp_path):
    _, out = make(tmp_path)
    page = read(out, "/hire-companies/sample-hire-three/")
    assert "<b>Hire</b>" not in page and "Sample &lt;b&gt;Hire&lt;/b&gt; &amp; Three" in page
    assert "javascript:" not in page
    assert not (out / "hire-companies" / "Bad Slug").exists() and not (out / "hire-companies" / "no-area").exists()
    assert "not-a-tool" not in read(out, "/hire-companies/sample-hire-four/")


def test_links_through_to_the_company_are_tagged_and_countable(tmp_path):
    _, out = make(tmp_path, out_url="https://example.test/out")
    page = read(out, "/hire/diggers-and-excavators/mini-digger/tonbridge/")
    assert 'href="https://example.co.uk/hire/mini-digger?size=1.5&amp;utm_source=hireswoop&amp;utm_medium=referral" data-out="sample-hire-one" data-kind="product"' in page
    company = read(out, "/hire-companies/sample-hire-one/")
    assert 'href="https://example.co.uk?utm_source=hireswoop&amp;utm_medium=referral" data-out="sample-hire-one" data-kind="site"' in company
    assert 'data-out="sample-hire-one" data-kind="phone"' in company and "Visit Sample Hire One&#x27;s website" in company
    assert '"out_url": "https://example.test/out"' in company
    assert "data-out" not in read(out, "/hire-companies/sample-hire-three/")       # its only link was not a plain web address


def test_unclaimed_listing_invites_a_claim(tmp_path):
    _, out = make(tmp_path)
    assert "Claim this listing" in read(out, "/hire-companies/sample-hire-two/")
    assert "Claimed by the company" in read(out, "/hire-companies/sample-hire-one/")


def test_areas_without_companies_get_no_page(tmp_path):
    _, out = make(tmp_path)
    assert (out / "tool-hire" / "tonbridge" / "index.html").exists() and not (out / "tool-hire" / "empty-town").exists()


def test_forms_only_appear_once_their_endpoint_is_set(tmp_path):
    _, out = make(tmp_path, claim_url="", quote_url="")
    assert "<form class=\"form\"" not in read(out, "/claim/") and "mailto:hello@hireswoop.co.uk" in read(out, "/claim/")
    _, out = make(tmp_path, claim_url="https://example.test/claim", quote_url="https://example.test/quote")
    claim, quote = read(out, "/claim/"), read(out, "/request-a-quote/")
    assert 'data-endpoint="https://example.test/claim"' in claim and 'name="heard_from"' in claim and 'name="website"' in claim
    assert 'data-endpoint="https://example.test/quote"' in quote


def test_hidden_from_search_engines_until_launched(tmp_path):
    _, out = make(tmp_path, launched=False)
    assert build.NOINDEX in read(out, "/") and "Disallow: /" in (out / "robots.txt").read_text()
    _, out = make(tmp_path, launched=True)
    assert build.NOINDEX not in read(out, "/")
    robots = (out / "robots.txt").read_text()
    assert "Disallow" not in robots and all(bot in robots for bot in build.AI_CRAWLERS) and "sitemap.xml" in robots


def test_private_pages_are_never_indexed_measured_or_in_the_sitemap(tmp_path):
    site, out = make(tmp_path, launched=True, analytics_token="abc123")
    sitemap = sitemaps(out)
    for path in ("/claim/", "/request-a-quote/", "/search/", "/404.html", "/confirmed/", "/unsubscribed/"):
        page = read(out, path)
        assert build.NOINDEX in page and "cloudflareinsights" not in page and f"{path}</loc>" not in sitemap
    assert "cloudflareinsights" in read(out, "/") and "hs_team" in read(out, "/")
    assert "/hire/diggers-and-excavators/mini-digger/</loc>" in sitemap
    assert "/hire/diggers-and-excavators/mini-digger/tonbridge/</loc>" not in sitemap       # two local companies: for visitors, not for search engines (the bar is three)


def test_search_index_and_llms(tmp_path):
    _, out = make(tmp_path)
    ix = json.loads((out / "search.json").read_text())
    assert len(ix["tools"]) == len(build.TOOLS) and has(ix, "mini-digger", "tonbridge") and not has(ix, "floor-sander", "nowhere") and "pairs" not in ix
    assert {a["s"] for a in ix["areas"]} == {"tonbridge", "maidstone"}
    llms = (out / "llms.txt").read_text()
    assert "Hire companies listed on 10 January 2027: 4 across 2 areas; 3 publish prices" in llms and "/hire/cleaning/" in llms


def test_tracking_hooks_only_when_configured(tmp_path):
    _, out = make(tmp_path, hit_url="", search_log_url="", out_url="")
    assert "window.HS" not in read(out, "/")
    _, out = make(tmp_path, hit_url="https://example.test/hit", search_log_url="https://example.test/log")
    assert '"hit_url": "https://example.test/hit"' in read(out, "/")


def test_booking_wording_follows_the_switch(tmp_path):
    _, out = make(tmp_path)
    assert "planned for spring 2027" in read(out, "/how-it-works/")
    _, out = make(tmp_path, booking_open=True)
    assert "planned for spring 2027" not in read(out, "/how-it-works/")


def test_catalogue_is_well_formed():
    slugs = [t["slug"] for c in build.CATALOGUE for t in c["tools"]]
    assert len(slugs) == len(set(slugs))
    for c in build.CATALOGUE:
        assert re.fullmatch(r"[a-z0-9-]+", c["slug"]) and len(c["checks"]) >= 3 and len(c["tools"]) >= 4
        for t in c["tools"]:
            assert re.fullmatch(r"[a-z0-9-]+", t["slug"]) and 20 <= len(t["desc"]) <= 160 and "—" not in t["desc"]


def test_every_tool_has_our_own_drawing(tmp_path):
    _, out = make(tmp_path, data={})
    for c in build.CATALOGUE:
        for t in c["tools"]:
            drawing = (out / "art" / f'{t["slug"]}.svg').read_text()
            assert drawing.startswith("<svg") and "http://www.w3.org/2000/svg" in drawing and "<script" not in drawing and "href" not in drawing
            assert f'/art/{t["slug"]}.svg' in read(out, f'/hire/{c["slug"]}/{t["slug"]}/')
    assert 'class="has-art"' in read(out, "/hire/")


def test_claim_form_asks_permission_for_images_and_never_assumes_it(tmp_path):
    _, out = make(tmp_path, claim_url="https://example.test/claim")
    claim = read(out, "/claim/")
    assert 'name="images_ok" type="checkbox" value="yes"' in claim and "checked" not in claim
    assert "given us permission" in read(out, "/terms/")


def test_site_becomes_visible_once_enough_companies_are_loaded(tmp_path):
    many = {**SAMPLE, "suppliers": [{**SAMPLE["suppliers"][0], "slug": f"co-{i}", "name": f"Company {i}"} for i in range(100)]}
    _, out = make(tmp_path / "a", data={**many, "suppliers": many["suppliers"][:99]}, launched=False, launch_at_companies=100)
    assert "Disallow: /" in (out / "robots.txt").read_text() and "noindex" in read(out, "/")
    _, out = make(tmp_path / "b", data=many, launched=False, launch_at_companies=100)
    assert "Disallow: /" not in (out / "robots.txt").read_text() and "noindex" not in read(out, "/")
    two_branches = {**SAMPLE, "suppliers": [{**SAMPLE["suppliers"][0], "slug": f"co-{i}", "name": "One Company"} for i in range(100)]}
    _, out = make(tmp_path / "c", data=two_branches, launched=False, launch_at_companies=100)
    assert "Disallow: /" in (out / "robots.txt").read_text()                # 100 branches of one company is still one company


def test_a_depot_in_the_next_town_shows_on_this_towns_pages_with_its_distance(tmp_path):
    far = {"slug": "far-hire-leeds", "name": "Far Hire", "area": "leeds", "town": "Leeds", "postcode": "LS1 1AA", "prices": [{"tool": "wood-chipper", "day": 90}]}
    close = {"slug": "close-hire-sevenoaks", "name": "Close Hire", "area": "sevenoaks", "town": "Sevenoaks", "postcode": "TN13 1AA", "prices": [{"tool": "wood-chipper", "day": 80}]}
    data = {**SAMPLE, "areas": SAMPLE["areas"] + [{"slug": "leeds", "name": "Leeds", "districts": ["LS1"]}, {"slug": "sevenoaks", "name": "Sevenoaks", "districts": ["TN13"]}],
            "suppliers": SAMPLE["suppliers"] + [far, close]}
    site, out = make(tmp_path, data=data)
    page = read(out, "/hire/garden-and-landscaping/wood-chipper/tonbridge/")
    assert "Close Hire" in page and "miles away" in page and "in and around Tonbridge" in page and "Far Hire" not in page
    area = read(out, "/tool-hire/tonbridge/")
    assert "Also near Tonbridge" in area and "Close Hire" in area and "Far Hire" not in area
    index = json.loads((out / "search.json").read_text())
    assert has(index, "wood-chipper", "tonbridge") and index["near"]["TN12"] in ("tonbridge", "sevenoaks") and "BT1" not in index["near"]
    assert build.miles([51.19, 0.277], [51.276, 0.185]) < 8


def test_exact_positions_delivery_reach_and_one_row_per_company(tmp_path):
    area = lambda slug, name, d: {"slug": slug, "name": name, "districts": [d]}
    price = [{"tool": "wood-chipper", "day": 80}]
    maidstone = {"slug": "wide-hire-maidstone", "name": "Wide Hire", "area": "maidstone", "town": "Maidstone", "postcode": "ME14 1AA", "lat": 51.27, "lng": 0.52,
                 "delivery_miles": 25, "delivery_note": "Delivers across Kent, up to 25 miles", "prices": price}
    chain_a = {"slug": "chain-sevenoaks", "name": "Chain Hire Sevenoaks", "chain": "hss", "area": "sevenoaks", "town": "Sevenoaks", "postcode": "TN13 1AA", "prices": price}
    chain_b = {"slug": "chain-tunbridge-wells", "name": "Chain Hire Tunbridge Wells", "chain": "hss", "area": "tunbridge-wells", "town": "Tunbridge Wells", "postcode": "TN1 1AA", "prices": price}
    data = {**SAMPLE, "areas": SAMPLE["areas"] + [area("maidstone", "Maidstone", "ME14"), area("sevenoaks", "Sevenoaks", "TN13"), area("tunbridge-wells", "Tunbridge Wells", "TN1")],
            "suppliers": SAMPLE["suppliers"] + [maidstone, chain_a, chain_b]}
    site, out = make(tmp_path, data=data)
    assert site.at["wide-hire-maidstone"] == [51.27, 0.52]
    page = read(out, "/hire/garden-and-landscaping/wood-chipper/tonbridge/")
    assert "Wide Hire" in page and "delivers here" in page                      # over 10 miles away, inside its delivery distance
    assert page.count("Chain Hire") == 1                                        # the nearer of the chain's two depots only
    assert "Delivers across Kent" in read(out, "/hire-companies/wide-hire-maidstone/")


def test_from_and_week_only_prices_follow_day_rates_and_trade_only_is_marked(tmp_path):
    base = SAMPLE["suppliers"][0]
    rows = [{**base, "slug": "day-co", "name": "Day Co", "prices": [{"tool": "mini-digger", "day": 120, "week": 300}]},
            {**base, "slug": "from-co", "name": "From Co", "trade_only": True, "prices": [{"tool": "mini-digger", "from": 40}]},
            {**base, "slug": "week-co", "name": "Week Co", "prices": [{"tool": "mini-digger", "week": 250}]}]
    _, out = make(tmp_path, {**SAMPLE, "suppliers": rows})
    page = read(out, f"/hire/diggers-and-excavators/mini-digger/{base['area']}/")
    assert page.index("Day Co") < page.index("From Co") < page.index("Week Co")
    assert "From £40" in page and "Period not stated" in page and "does not say what hire period" in page
    assert "Lowest day price" not in page and "Trade account needed" in page and "from £120 a day" in page
    company = read(out, "/hire-companies/from-co/")
    assert "From £40" in company and "only to customers with a trade account" in company


def test_a_price_with_vat_not_stated_is_ranked_at_its_dearest_and_only_called_lowest_when_it_is_either_way(tmp_path):
    base = SAMPLE["suppliers"][0]
    def page_with(unsaid):
        rows = [{**base, "slug": "known-co", "name": "Known Co", "prices": [{"tool": "mini-digger", "day": 120}]},
                {**base, "slug": "other-co", "name": "Other Co", "prices": [{"tool": "mini-digger", "day": 130}]},
                {**base, "slug": "unsaid-co", "name": "Unsaid Co", "vat_not_stated": True, "prices": [{"tool": "mini-digger", "day": unsaid}]}]
        _, out = make(tmp_path / str(unsaid), {**SAMPLE, "suppliers": rows})
        return out, read(out, f"/hire/diggers-and-excavators/mini-digger/{base['area']}/")
    out, page = page_with(90)                                   # 108 with VAT added: lowest either way, so it leads and says so
    assert page.index("Unsaid Co") < page.index("Lowest day price") < page.index("Known Co") < page.index("Other Co")
    assert "VAT not stated" in page and "ranked as if VAT still had to be added" in page and "£90" in page and "£108" not in page
    assert "does not say whether its prices include VAT" in read(out, "/hire-companies/unsaid-co/")
    _, page = page_with(110)                                    # 110 or 132: nobody can be called lowest
    assert page.index("Known Co") < page.index("Other Co") < page.index("Unsaid Co") and "Lowest day price" not in page
    _, page = page_with(125)                                    # dearer than Known Co either way
    assert page.index("Known Co") < page.index("Lowest day price") < page.index("Other Co") < page.index("Unsaid Co")


def test_a_company_placed_by_its_town_district_is_found_nearby(tmp_path):
    base = SAMPLE["suppliers"][0]
    full = base["postcode"]
    rows = [{**base, "slug": "town-co", "name": "Town Co", "postcode": build.district(full), "address": None, "lat": None, "lng": None,
             "delivery_note": "Delivery only, no trade counter", "prices": [{"tool": "mini-digger", "day": 99}]}]
    _, out = make(tmp_path, {**SAMPLE, "suppliers": rows})
    page = read(out, f"/hire/diggers-and-excavators/mini-digger/{base['area']}/")
    assert "Town Co" in page and "£99" in page
    assert "Delivery only, no trade counter" in read(out, "/hire-companies/town-co/")


def test_search_works_by_town_alone_and_offers_the_visitors_location(tmp_path):
    _, out = make(tmp_path)
    home = read(out, "/")
    assert 'name="tool"' in home and 'name="tool" type="search" placeholder="Mini digger, floor sander…" autocomplete="off" value="" required' not in home
    assert 'class="near-me"' in home
    ix = json.loads((out / "search.json").read_text())
    assert ix["areas"] and all(len(a["c"]) == 2 for a in ix["areas"])


def test_one_company_tool_pages_are_kept_out_of_search_and_real_choices_carry_a_price_range(tmp_path):
    site, out = make(tmp_path, launched=True)
    sitemap = sitemaps(out)
    pages = [p for p in out.glob("hire/*/*/*/index.html")]
    assert pages
    for f in pages:
        html = f.read_text()
        path = "/" + str(f.parent.relative_to(out)) + "/"
        thin = 'name="robots" content="noindex"' in html
        assert thin == (path not in sitemap.replace(CFG["site_url"], ""))
        if not thin:
            assert '"AggregateOffer"' in html or "a day" not in html
    assert site.held_back + len(site.paths) > len(site.paths) or all('noindex' not in f.read_text() for f in pages)


def sitemaps(out) -> str:
    """Every address the sitemaps list, whichever file it is in."""
    index = (out / "sitemap.xml").read_text()
    return "".join((out / name).read_text() for name in re.findall(r"<loc>[^<]*/(sitemap-[^<]+)</loc>", index))


def test_sitemaps_are_one_per_kind_of_page_with_the_main_pages_first_and_split_when_long(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "SITEMAP_MAX", 50)
    site, out = make(tmp_path, launched=True)
    index = (out / "sitemap.xml").read_text()
    names = re.findall(r"/(sitemap-[^<]+)</loc>", index)
    assert "<sitemapindex" in index and names[0].startswith("sitemap-main") and any(n.startswith("sitemap-companies") for n in names)
    assert sitemaps(out).count("<loc>") == len(site.paths) == len(set(site.paths))
    main = "".join((out / n).read_text() for n in names if n.startswith("sitemap-main"))
    assert "/hire/diggers-and-excavators/mini-digger/</loc>" in main and "/hire-companies/" + SAMPLE["suppliers"][0]["slug"] not in main


def test_a_page_keeps_its_last_changed_date_until_what_it_says_changes(tmp_path):
    first = build.Site({**CFG, "launched": True}, {**SAMPLE, "updated": "2027-01-01"}, tmp_path / "a" / "dist")
    first.build()
    seen = json.loads((tmp_path / "a" / "dist" / "lastmod.json").read_text())
    assert set(seen) == set(first.paths) and all(v[1] == "2027-01-01" for v in seen.values())
    dearer = json.loads(json.dumps(SAMPLE))
    s0 = dearer["suppliers"][0]
    s0["prices"][0]["day"] = s0["prices"][0]["day"] + 7
    second = build.Site({**CFG, "launched": True}, {**dearer, "updated": "2027-01-09"}, tmp_path / "b" / "dist", seen)
    second.build()
    now = json.loads((tmp_path / "b" / "dist" / "lastmod.json").read_text())
    company = f'/hire-companies/{s0["slug"]}/'
    assert now[company][1] == "2027-01-09" and now["/how-it-works/"][1] == "2027-01-01"      # the company's page changed; a page that says the same keeps its date
    assert f'{company}</loc><lastmod>2027-01-09' in sitemaps(tmp_path / "b" / "dist") and '/how-it-works/</loc><lastmod>2027-01-01' in sitemaps(tmp_path / "b" / "dist")


def test_cost_guide_counts_each_company_once_and_needs_three():
    import build as b
    mk = lambda name, day, week=None, chain=None: ({"name": name, "slug": name, "chain": chain}, {"day": day, "week": week})
    rows = [mk("a", 40, 120), mk("b", 50, 150), mk("c", 60, 180, "TP"), mk("d", 70, None, "TP")]   # c and d are one chain
    html, qa = b.cost_guide("Mini digger", rows, "2026-12-18")
    assert "How much does mini digger hire cost?" in html and len(qa) == 2
    assert "£50" in qa[0][1] and "3 hire companies" in qa[0][1]
    assert b.cost_guide("Mini digger", rows[:2], "2026-12-18") == ("", [])


def test_typical_rates_count_each_company_once_and_need_three():
    mk = lambda name, day, week=None, chain=None: ({"name": name, "slug": name, "chain": chain}, {"day": day, "week": week})
    rows = [mk("a", 40, 120), mk("b", 50, 150), mk("c", 60, 180, "TP"), mk("d", 70, None, "TP")]   # c and d are one chain
    assert build.typical_rates(rows) == {"day": 50, "n": 3, "low": 40, "high": 60, "weekend": None, "week": 150}
    assert build.typical_rates(rows[:2]) is None


def test_hire_or_buy_page_uses_only_prices_we_hold(tmp_path):
    site, out = make(tmp_path)
    page = read(out, "/hire-or-buy/")
    data = json.loads(re.search(r'<script type="application/json" id="hb-data">(.*?)</script>', page).group(1))
    assert set(data) == set(site.rates) and "mini-digger" in data
    assert data["mini-digger"]["d"] == site.rates["mini-digger"]["day"] and data["mini-digger"]["c"] >= 3
    assert "we do not estimate what tools cost to buy" in page and 'src="/calc.js' in page
    assert "/hire-or-buy/" in site.paths and "/hire-or-buy/" in (out / "llms.txt").read_text()
    assert '/hire-or-buy/?tool=mini-digger' in read(out, "/hire/diggers-and-excavators/mini-digger/")
    assert "/hire-or-buy/" in read(out, "/")                                   # footer link


def test_no_hire_or_buy_page_without_enough_prices(tmp_path):
    site, out = make(tmp_path, data={})
    assert not (out / "hire-or-buy").exists() and "/hire-or-buy/" not in read(out, "/")


def test_a_town_short_of_choices_borrows_the_nearest_companies_further_out_and_marks_them(tmp_path):
    area = lambda slug, name, d: {"slug": slug, "name": name, "districts": [d]}
    depot = lambda name, town, lat, lng, day: {"slug": f"{name}-{town}".lower().replace(" ", "-"), "name": name, "area": town.lower(), "town": town,
                                                "postcode": "ZZ1 1ZZ", "lat": lat, "lng": lng, "prices": [{"tool": "wood-chipper", "day": day}]}
    home = depot("Home Hire", "Tonbridge", 51.19, 0.277, 95)
    out15 = depot("Fifteen Hire", "Maidstone", 51.27, 0.60, 60)          # about 15 miles east: cheaper, but further away
    out20 = depot("Twenty Hire", "Ashford", 51.15, 0.74, 70)             # about 20 miles
    out24 = depot("Twentyfour Hire", "Wye", 51.18, 0.83, 50)             # about 24 miles: a third choice is already found, so it is left out
    leeds = depot("Leeds Hire", "Leeds", 53.80, -1.55, 40)
    areas = [area("tonbridge", "Tonbridge", "TN9"), area("maidstone", "Maidstone", "ME14"), area("ashford", "Ashford", "TN23"), area("wye", "Wye", "TN25"), area("leeds", "Leeds", "LS1")]
    site, out = make(tmp_path, data={"updated": "2026-12-23", "areas": areas, "suppliers": [home, out15, out20, out24, leeds]})
    page = read(out, "/hire/garden-and-landscaping/wood-chipper/tonbridge/")
    assert [n for n in ("Home Hire", "Fifteen Hire", "Twenty Hire", "Twentyfour Hire", "Leeds Hire") if n in page] == ["Home Hire", "Fifteen Hire", "Twenty Hire"]
    assert page.index("Home Hire") < page.index("Fifteen Hire") < page.index("Twenty Hire")          # near first, whatever the price
    assert page.count("Over 10 miles away") == 2 and "about 15 miles away" in page and "nearest ones further out are included" in page
    assert "/hire/garden-and-landscaping/wood-chipper/tonbridge/" not in site.paths                   # one company nearby is still too thin for search engines
    # A town with three choices nearby borrows nothing.
    more = [depot("Second Hire", "Tonbridge", 51.20, 0.28, 80), depot("Third Hire", "Tonbridge", 51.18, 0.27, 85)]
    site, out = make(tmp_path / "b", data={"updated": "2026-12-23", "areas": areas, "suppliers": [home, out15, out20, leeds] + more})
    page = read(out, "/hire/garden-and-landscaping/wood-chipper/tonbridge/")
    assert "Fifteen Hire" not in page and "Over 10 miles away" not in page and "/hire/garden-and-landscaping/wood-chipper/tonbridge/" in site.paths


def test_hire_cost_picks_the_cheapest_way_to_cover_the_days():
    r = {"day": 100, "weekend": 130, "week": 300}
    assert build.hire_cost(r, 1) == (100, "1 day at the day rate") and build.hire_cost(r, 2) == (130, "the weekend rate")
    assert build.hire_cost(r, 3)[0] == 300 and build.hire_cost(r, 7) == (300, "1 week at the week rate") and build.hire_cost(r, 8)[0] == 400
    assert build.hire_cost({"day": 100, "weekend": None, "week": None}, 3) == (300, "3 days at the day rate")


def test_price_index_and_project_costs_come_only_from_prices_we_hold(tmp_path):
    co = lambda name, lat, tools: {"slug": name.lower().replace(" ", "-"), "name": name, "area": "tonbridge", "town": "Tonbridge", "postcode": "TN9 1AA", "lat": lat, "lng": 0.277,
                                   "prices": [{"tool": t, "day": d, "week": w} for t, d, w in tools]}
    data = {"updated": "2026-12-24", "areas": [{"slug": "tonbridge", "name": "Tonbridge", "districts": ["TN9"]}], "suppliers": [
        co("A Hire", 51.19, [("floor-sander", 40, 120), ("edging-sander", 30, 90)]),
        co("B Hire", 51.20, [("floor-sander", 50, 150), ("edging-sander", 34, 100)]),
        co("C Hire", 51.18, [("floor-sander", 60, 180), ("edging-sander", 38, 110), ("industrial-vacuum", 20, 60)])]}
    site, out = make(tmp_path, data=data)
    index = read(out, "/tool-hire-prices/")
    assert "Floor sander" in index and "£40 to £60" in index and "Industrial vacuum</a>" not in index            # one company is not a typical price
    csv = (out / "tool-hire-prices.csv").read_text().splitlines()
    assert csv[0].startswith("category,tool,typical_day_gbp") and any(",Floor sander,50,,150,40,60,3," in line for line in csv) and len(csv) == 3
    assert '"@type": "Dataset"' in index and "/tool-hire-prices/" in site.paths
    page = read(out, "/project-costs/sand-a-wooden-floor/")
    assert "£100" in page and "£68" in page and '<strong id="pc-total">£168</strong>' in page and 'data-tool="floor-sander"' in page and "/project.js" in page and "No typical price yet" in page and "Total for the tools priced" in page
    assert "sand-a-wooden-floor" in read(out, "/project-costs/") and "lay-a-patio" not in read(out, "/project-costs/")   # a job with no priced tools gets no page
    assert not (out / "project-costs" / "lay-a-patio").exists() and "/project-costs/" in read(out, "/")
    for p in build.PROJECTS:
        assert all(i["tool"] in build.TOOLS and i["days"] >= 1 for i in p["items"]), p["slug"]
        assert p.get("guide") is None or any(g["slug"] == p["guide"] for g in build.GUIDES), p["slug"]


def test_a_week_figure_below_the_day_figure_is_left_out():
    mk = lambda name, day, week: ({"name": name, "slug": name}, {"day": day, "week": week})
    assert build.typical_rates([mk("a", 5, None), mk("b", 5, 4), mk("c", 6, 4), mk("d", 9, 3)])["week"] is None


def test_regional_county_and_weekend_pages_need_enough_local_prices_and_are_linked(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "COUNTY_MIN_TOOLS", 3)
    tools = ["floor-sander", "carpet-cleaner", "pressure-washer"]
    def co(name, area, pc, lat, lng, day):
        return {"slug": name.lower().replace(" ", "-"), "name": name, "area": area, "town": area.title(), "postcode": pc, "lat": lat, "lng": lng,
                "prices": [{"tool": t, "day": day + i * 10, "weekend": (day + i * 10) * 1.5, "week": (day + i * 10) * 3} for i, t in enumerate(tools)]}
    data = {"updated": "2026-12-24", "areas": [{"slug": "tonbridge", "name": "Tonbridge", "county": "Kent", "districts": ["TN9"]},
                                                {"slug": "leeds", "name": "Leeds", "county": "West Yorkshire", "districts": ["LS1"]}],
            "suppliers": [co("K One", "tonbridge", "TN9 1AA", 51.19, 0.277, 40), co("K Two", "tonbridge", "TN9 1AB", 51.20, 0.28, 50), co("K Three", "tonbridge", "TN9 1AC", 51.18, 0.27, 60),
                          co("L One", "leeds", "LS1 1AA", 53.80, -1.55, 30), co("L Two", "leeds", "LS1 1AB", 53.81, -1.54, 34), co("L Three", "leeds", "LS1 1AC", 53.79, -1.56, 38)]}
    site, out = make(tmp_path, data=data)
    region = read(out, "/tool-hire-prices/by-region/")
    assert "<th>South East</th>" in region and "<th>Yorkshire and the Humber</th>" in region and "<th>London</th>" not in region
    assert "£50 a day in South East against £34 in Yorkshire and the Humber, 47% more" in region
    kent = read(out, "/tool-hire-prices/kent/")
    assert "Tool hire prices in Kent" in kent and "£11 more" in kent and '/tool-hire/tonbridge/' in kent and "Leeds" not in kent        # the UK middle of 30, 34, 38, 40, 50, 60 is 39; Kent is 50
    weekend = read(out, "/tool-hire-prices/weekend-rates/")
    assert "A weekend typically costs the same as 1.5 days." in weekend and "A full week typically costs the same as 3.0 days." in weekend
    index = read(out, "/tool-hire-prices/")
    assert all(link in index for link in ("/tool-hire-prices/by-region/", "/tool-hire-prices/kent/", "/tool-hire-prices/west-yorkshire/", "/tool-hire-prices/weekend-rates/"))
    assert {"/tool-hire-prices/by-region/", "/tool-hire-prices/kent/", "/tool-hire-prices/weekend-rates/"} <= set(site.paths)
    assert build.region_of("tn9 1aa") == "South East" and build.region_of("E1 6AN") == "London" and build.region_of("EH1 1AA") == "Scotland" and build.region_of(None) is None
    assert set(build.HEADLINE_TOOLS) <= set(build.TOOLS)


def test_tool_pages_and_guides_link_to_the_job_they_are_part_of(tmp_path):
    co = lambda name, lat: {"slug": name.lower().replace(" ", "-"), "name": name, "area": "tonbridge", "town": "Tonbridge", "postcode": "TN9 1AA", "lat": lat, "lng": 0.277,
                            "prices": [{"tool": "floor-sander", "day": 50}, {"tool": "edging-sander", "day": 30}]}
    data = {"updated": "2026-12-24", "areas": [{"slug": "tonbridge", "name": "Tonbridge", "districts": ["TN9"]}], "suppliers": [co("A Hire", 51.19), co("B Hire", 51.20), co("C Hire", 51.18)]}
    site, out = make(tmp_path, data=data)
    assert '/project-costs/sand-a-wooden-floor/' in read(out, "/hire/flooring/floor-sander/")
    assert '/project-costs/sand-a-wooden-floor/' in read(out, "/guides/sanding-a-wooden-floor-with-hired-sanders/")
    assert '/project-costs/' not in read(out, "/guides/hiring-a-carpet-cleaner/").split("<footer")[0]


def test_the_national_tool_page_carries_regional_prices_and_town_pages_link_to_it(tmp_path):
    def co(name, area, pc, lat, lng, day):
        return {"slug": name.lower().replace(" ", "-"), "name": name, "area": area, "town": area.title(), "postcode": pc, "lat": lat, "lng": lng,
                "prices": [{"tool": t, "day": day + i * 10, "weekend": (day + i * 10) * 1.5} for i, t in enumerate(["floor-sander", "carpet-cleaner", "pressure-washer"])]}
    data = {"updated": "2026-12-25", "areas": [{"slug": "tonbridge", "name": "Tonbridge", "districts": ["TN9"]}, {"slug": "leeds", "name": "Leeds", "districts": ["LS1"]}],
            "suppliers": [co("K One", "tonbridge", "TN9 1AA", 51.19, 0.277, 40), co("K Two", "tonbridge", "TN9 1AB", 51.20, 0.28, 50), co("K Three", "tonbridge", "TN9 1AC", 51.18, 0.27, 60),
                          co("L One", "leeds", "LS1 1AA", 53.80, -1.55, 30), co("L Two", "leeds", "LS1 1AB", 53.81, -1.54, 34), co("L Three", "leeds", "LS1 1AC", 53.79, -1.56, 38)]}
    site, out = make(tmp_path, data=data)
    national = read(out, "/hire/flooring/floor-sander/")
    assert "<title>Floor sander hire: UK prices from about £39 a day | Hireswoop</title>" in national
    assert "Floor sander hire prices by region" in national and "<td>South East</td><td>£50</td>" in national and "a weekend typically costs the same as 1.5 days" in national
    town = read(out, "/hire/flooring/floor-sander/tonbridge/")
    assert '<a href="/hire/flooring/floor-sander/">Floor sander hire: prices across the UK</a>' in town and "/hire/flooring/floor-sander/tonbridge/" in site.paths


def test_the_search_box_has_tool_suggestions_to_draw_on(tmp_path):
    _, out = make(tmp_path)
    rows = json.loads((out / "suggest.json").read_text())
    assert ["Sledgehammer", ["sledge hammer", "14lb sledge hammer", "sledge"]] in rows and len(rows) == sum(len(c["tools"]) + 1 for c in build.CATALOGUE) and ["Hand tools", ["hand tools", "hand tool"], 1] in rows
    assert '<script src="/suggest.js' in read(out, "/") and (out / "suggest.js").exists()


def test_search_starting_words_point_at_real_categories_and_catalogue_words(tmp_path):
    _, out = make(tmp_path)
    ix = json.loads((out / "search.json").read_text())
    assert set(build.SEARCH_KEYS) <= {c["slug"] for c in build.CATALOGUE}
    garden = next(c for c in ix["cats"] if c["u"] == "/hire/garden-and-landscaping/")
    assert "gardening" in garden["k"] and ix["tools"][garden["t"][0]]["s"] == "rotavator"
    names = " ".join(t["n"].lower() + " " + " ".join(t["k"]).lower() for t in ix["tools"])
    assert all(any(w in names for w in v.split()) for v in ix["words"].values()) and "tool" in ix["generic"]
