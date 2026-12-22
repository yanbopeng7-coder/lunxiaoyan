# -*- coding: utf-8 -*-
"""Copy the Flask frontend into docs/ for GitHub Pages."""
from __future__ import print_function
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(ROOT, "docs")
STATIC_SRC = os.path.join(ROOT, "static")
INDEX_SRC = os.path.join(ROOT, "templates", "index.html")
KEEP = (
    "论小研-演示.mp4",
    "字幕.srt",
    "论小研-技术文档.pdf",
)
SITE = "https://yanbopeng7-coder.github.io/lunxiaoyan/"


def main():
    kept = {}
    os.makedirs(DOCS, exist_ok=True)
    for name in KEEP:
        path = os.path.join(DOCS, name)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                kept[name] = f.read()
    static_docs = os.path.join(DOCS, "static")
    if os.path.isdir(static_docs):
        shutil.rmtree(static_docs)
    shutil.copyfile(INDEX_SRC, os.path.join(DOCS, "index.html"))
    shutil.copytree(STATIC_SRC, os.path.join(DOCS, "static"))
    with open(os.path.join(DOCS, ".nojekyll"), "w") as f:
        f.write("")
    with open(os.path.join(DOCS, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("User-agent: *\nAllow: /\nSitemap: %ssitemap.xml\n" % SITE)
    with open(os.path.join(DOCS, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            "  <url><loc>%s</loc></url>\n"
            "  <url><loc>%s论小研-技术文档.pdf</loc></url>\n"
            "  <url><loc>%s论小研-演示.mp4</loc></url>\n"
            "</urlset>\n" % (SITE, SITE, SITE)
        )
    for name, data in kept.items():
        with open(os.path.join(DOCS, name), "wb") as f:
            f.write(data)
    print("GitHub Pages files written to docs/")


if __name__ == "__main__":
    main()
