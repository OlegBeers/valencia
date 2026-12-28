"""One-off aggregate checks only. No site, messages, user profiles or saved HTML."""
import re
from bs4 import BeautifulSoup
from taps.fetch import FetchError, UntappdClient, playwright_fetcher
from taps.state import UntappdRec
from taps.timeutil import utcnow
from taps.sources.untappd_checkins import parse_checkins, parse_compact_checkins, parse_venue_location
from taps.sources.untappd_menu import parse_menu_page

paths = """
v/valhalla-valencia/12473736
v/olhops-craft-beer-house/2486494
v/bukowski-craft-beer-bar/11235945
v/the-market-craft-beer/1581131
v/tyris-on-tap/2560483
v/ruzanuvol/502592
v/beers-travels/5192951
v/fatalist-craft-beer-bar/12500904
v/zeta-bar/13337244
v/olhoeps-craft-beer-lab/9331730
Tyris
ZetaBeer
CosaNostraBrewingCo
AntigaArtesana
w/olhoeps/439872
H2LBrewingCo
b/cervezas-fernandez-pons-suc-de-lluna/2235064
b/ork-craft-beer-goblin/5351283
""".split()
fetch, close = playwright_fetcher()
client = UntappdClient(UntappdRec(), 20, utcnow(), fetch)
try:
    for path in paths:
        url = "https://untappd.com/" + path
        try:
            html = client.get(url)
        except FetchError as exc:
            print("CHECK", path, exc.kind)
            if client.blocked:
                break
            continue
        soup = BeautifulSoup(html, "html.parser")
        checks = parse_checkins(html)
        if path.startswith("v/"):
            checks = checks or parse_compact_checkins(html, int(path.split("/")[-1]), path, url)
            menu = parse_menu_page(html)
            print("MENU", path, parse_venue_location(html), len(menu.items), menu.tabs, menu.updated_at,
                  [p.get_text(" ", strip=True) for p in soup.select("div.beer-prices p")[:3]])
        else:
            print("LINKS", path, sorted(set(re.findall(r'/(?:w/[^/"]+/|brewery/)\d+', html)))[:8],
                  sorted({a["href"] for a in soup.select('a[href^="/v/"]')
                          if any(k in a["href"] for k in ("mercado", "autenticraft", "valencia"))}))
        print("CHECK", path, len(checks), max((c.created_at for c in checks), default=None))
finally:
    print("PAGES", client.untappd.pages_today)
    close()
