"""Reject empty or mixed-city output and prepare the two public pages."""
import json
from pathlib import Path

from bs4 import BeautifulSoup

site = Path("site")
data = json.loads((site / "data.json").read_text())
stats = json.loads((site / "stats.json").read_text())
if not data["rows"] or data["generated_at"] != stats["generated_at"] or not stats["periods"]["all"]:
    raise SystemExit("Пустая выдача или статистика от другого запуска")
if not any(p["last_ok"] and not p["failing"] for p in data["places"]):
    raise SystemExit("Нет успешно проверенных мест")
for name, payload in (("index.html", data), ("stats.html", stats)):
    city = payload["city"]
    if city["id"] != "valencia" or city["timezone"] != "Europe/Madrid":
        raise SystemExit("Неверный город")
    page = BeautifulSoup((Path("engine/site") / name).read_text(), "html.parser")
    labels = city["i18n"]["ru"]
    for node in page.select("[data-i18n]"):
        key = node["data-i18n"]
        if key in labels:
            node.string = labels[key]
    page.select_one("meta[name=description]")["content"] = labels["meta.description"]
    if name == "index.html":
        page.select_one("#footer-sources").clear()
        for selector in ("#footer-matches", "#tab-shops", "#legend-shop"):
            page.select_one(selector)["hidden"] = ""
    (site / name).write_text(str(page))
print("Баров:", len(data["places"]), "позиций:", len(data["rows"]), "обновлено:", data["generated_at"])
