"""One-off aggregate checks only. No site, messages, user profiles or saved HTML."""
from bs4 import BeautifulSoup
from taps.fetch import FetchError, UntappdClient, playwright_fetcher
from taps.state import UntappdRec
from taps.timeutil import utcnow
from taps.sources.untappd_checkins import parse_checkins, parse_compact_checkins, parse_venue_location
from taps.sources.untappd_menu import parse_menu_page

paths = ["v/las-cervezas-del-mercado/2509868", "v/autenticraft/11667633"]
fetch, close = playwright_fetcher()
client = UntappdClient(UntappdRec(), 2, utcnow(), fetch)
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
        print("CHECK", path, len(checks), max((c.created_at for c in checks), default=None))
finally:
    print("PAGES", client.untappd.pages_today)
    close()
