"""Tells Bing (and through it ChatGPT search, Copilot and DuckDuckGo) about new and changed pages, straight after a deploy.
IndexNow: https://www.indexnow.org. Google does not take part; it finds pages from the sitemap."""
import datetime
import json
import re
import sys
import urllib.request
from pathlib import Path

CFG = json.loads((Path(__file__).parent / "config.json").read_text())
HOST = CFG["site_url"].split("//")[1]
KEY = CFG["indexnow_key"]
DAILY = re.compile(rf"^https://{re.escape(HOST)}/(|tool-hire/.*|hire/[^/]+/[^/]+/[^/]+/|hire-companies/.*)$")


def urls(sitemap: str, everything: bool) -> list[str]:
    found = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    return [u for u in found if everything or DAILY.match(u)]


def main(argv: list[str]) -> int:
    if "Disallow: /" in open("dist/robots.txt").read():        # the build decides when the site is visible
        print(json.dumps({"submitted": 0, "reason": "not launched"}))
        return 0
    everything = "--all" in argv or datetime.date.today().weekday() == 0     # every page on Mondays, price pages daily
    text = open("dist/sitemap.xml").read()
    if "<sitemapindex" in text:                                  # split sitemap: read every part
        parts = [Path("dist") / u.rsplit("/", 1)[1] for u in re.findall(r"<loc>([^<]+)</loc>", text)]
        missing = [x.name for x in parts if not x.exists()]
        if missing:                                              # never fail the deploy over this: say so and send what is there
            print(json.dumps({"missing_sitemaps": missing}))
        text = "".join(x.read_text() for x in parts if x.exists())
    batch = urls(text, everything)[:10000]
    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt", "urlList": batch}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            print(json.dumps({"submitted": len(batch), "status": res.status}))
    except Exception as exc:  # noqa: BLE001 - search engines being slow must never fail the site deploy
        print(json.dumps({"submitted": 0, "error": str(exc)[:200]}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
