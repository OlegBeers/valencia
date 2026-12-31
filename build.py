"""Reject empty or mixed-city output and prepare the public pages."""
from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import yaml

from catalog import enrich_catalog


def validate_sources(config, raw_state, generated_at, rows=()):
    if "untappd:browser" in raw_state.get("alerts", {}):
        raise SystemExit("Не запустился браузер для Untappd")
    sources = raw_state["sources"]
    untappd = raw_state.get("untappd", {})
    madrid = ZoneInfo("Europe/Madrid")
    gen_day = datetime.fromisoformat(generated_at).astimezone(madrid).date()
    last = untappd.get("last_attempt")
    # Sarb was added after the entire first day's budget had already been spent.
    defer_sarb = (
        gen_day.isoformat() == untappd.get("pages_date") == "2026-12-29"
        and untappd.get("pages_today", 0) >= config["settings"]["untappd_daily_pages"]
        and last and datetime.fromisoformat(last).astimezone(madrid).date() == gen_day
    )
    required = {
        f"{source}:{place['id']}"
        for place in config["places"] if place.get("enabled", True)
        for source in place["sources"]
    }
    required.update(f"untappd_brewery:{b['brewery_id']}" for b in config["breweries"])
    if defer_sarb and "untappd_checkins:sarb-supermercado" not in sources:
        required.discard("untappd_checkins:sarb-supermercado")
    failed = []
    for key in sorted(required):
        rec = sources.get(key, {})
        if rec.get("baseline_done") and rec.get("last_ok"):
            if rec.get("fail_streak") == 0:
                continue
            # A rejected catalogue must neither overwrite the last complete one nor freeze other places.
            source, _, place = key.partition(":")
            if (source in {"estucerveza", "cervezasonline", "untappd_menu"}
                    and (rec.get("fail_streak") or 0) > 0 and rec.get("last_full") == rec["last_ok"]):
                saved = [r for r in rows if r.get("place_id") == place and r.get("source") == source]
                if saved and all(r.get("check_failed") and r.get("checked_at") == rec["last_ok"] for r in saved):
                    print(f"::warning::Последняя полная проверка {key} {rec['last_ok']}")
                    continue
        failed.append(key)
    if failed:
        raise SystemExit(f"Нет успешной проверки для {failed}")


def main():
    site = Path("site")
    data = json.loads((site / "data.json").read_text())
    stats = json.loads((site / "stats.json").read_text())
    if not data["rows"] or data["generated_at"] != stats["generated_at"] or not stats["periods"]["all"]["summary"]["checkins"]:
        raise SystemExit("Пустая выдача или статистика от другого запуска")
    config = yaml.safe_load(Path("places.yaml").read_text())
    raw_state = json.loads(Path("state.json").read_text())
    validate_sources(config, raw_state, data["generated_at"], data["rows"])
    if not any(p["last_ok"] and not p["failing"] for p in data["places"]):
        raise SystemExit("Нет успешно проверенных мест")
    for name, payload in (("index.html", data), ("stats.html", stats)):
        city = payload["city"]
        if city["id"] != "valencia" or city["timezone"] != "Europe/Madrid":
            raise SystemExit("Неверный город")
        page = BeautifulSoup((Path("engine/site") / name).read_text(), "html.parser")
        page.body["data-city"] = json.dumps(city, ensure_ascii=False)
        labels = city["i18n"]["ru"]
        for node in page.select("[data-i18n]"):
            key = node["data-i18n"]
            if key in labels:
                node.string = labels[key]
        page.select_one("meta[name=description]")["content"] = labels["meta.description"]
        if name == "index.html":
            ext_shops = [
                p["name"] for p in config["places"]
                if p.get("enabled", True) and not all(s.startswith("untappd_") for s in p["sources"])
            ]
            sources_node = page.select_one("#footer-sources")
            sources_node.clear()
            sources_node.string = ", ".join(["Untappd", *ext_shops])
            has_shops = any(p["section"] == "shops" for p in data["places"])
            if has_shops:
                review = Path("engine/site/matches.html").read_text()
                (site / "matches.html").write_text(review.replace('"matches-', '"valencia.matches-'))
            else:
                for selector in ("#footer-matches", "#tab-shops", "#legend-shop"):
                    page.select_one(selector)["hidden"] = ""
        (site / name).write_text(str(page))
    enrich_catalog(data["rows"])
    (site / "data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Мест:", len(data["places"]), "позиций:", len(data["rows"]), "обновлено:", data["generated_at"])


if __name__ == "__main__":
    main()
