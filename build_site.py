"""Builds the website from data/results.json.

site/index.html  - single self-contained file (GitHub Pages, or just double-click it)
site/page.html + site/data.json - the same page with data kept separate
"""
import json, pathlib, shutil

ROOT = pathlib.Path(__file__).resolve().parent.parent
site = ROOT / "site"
site.mkdir(exist_ok=True)
page = (ROOT / "src" / "template.html").read_text()
data = (ROOT / "data" / "results.json").read_text()
head = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"></head><body>\n')
inline = "<script>window.__DATA__=" + data.replace("</", "<\\/") + "</script>\n"
(site / "index.html").write_text(head + page.replace("<script>\n(async", inline + "<script>\n(async") + "</body></html>\n")
(site / "page.html").write_text(page)
shutil.copy(ROOT / "data" / "results.json", site / "data.json")
print("site built:", (site / "index.html").stat().st_size // 1024, "KB")
