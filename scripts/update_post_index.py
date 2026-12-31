#!/usr/bin/env python3
"""Regenerate the LinuxSME post index README from the public WordPress API."""

from __future__ import annotations

import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SITE = "https://linuxsme.com"
API = f"{SITE}/wp-json/wp/v2"
USER_AGENT = "LinuxSME-Post-Index-Updater/1.0"
CATEGORY_ORDER = [1366, 1367, 1368, 1369, 1370]
ANCHORS = {
    1366: "linux--system-administration",
    1367: "cloud--devops",
    1368: "automation--python",
    1369: "ai-engineering",
    1370: "projects--learning-journal",
}
README_PATH = Path(__file__).resolve().parent.parent / "README.md"


def fetch_json(url: str):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8")), response.headers


def fetch_categories() -> dict[int, str]:
    categories, _ = fetch_json(f"{API}/categories?per_page=100&_fields=id,name")
    names = {int(item["id"]): html.unescape(item["name"]) for item in categories}
    missing = [cid for cid in CATEGORY_ORDER if cid not in names]
    if missing:
        raise RuntimeError(f"Missing WordPress categories: {missing}")
    return names


def fetch_posts() -> list[dict]:
    fields = "id,date,link,title,categories"
    first, headers = fetch_json(f"{API}/posts?per_page=100&page=1&_fields={fields}")
    posts = list(first)
    total_pages = int(headers.get("X-WP-TotalPages", "1") or "1")
    for page in range(2, total_pages + 1):
        batch, _ = fetch_json(f"{API}/posts?per_page=100&page={page}&_fields={fields}")
        posts.extend(batch)
    return posts


def clean_title(raw: str) -> str:
    title = html.unescape(re.sub(r"<[^>]+>", "", raw))
    title = re.sub(r"\s+", " ", title).strip()
    title = (
        title.replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    return title.replace("[", "\\[").replace("]", "\\]")


def validate_link(link: str) -> str:
    parts = urlsplit(link)
    if (
        parts.scheme != "https"
        or parts.netloc != "linuxsme.com"
        or parts.query
        or parts.fragment
    ):
        raise ValueError(f"Refusing non-clean post URL: {link!r}")
    return link


def build_readme(categories: dict[int, str], posts: list[dict]) -> str:
    groups: dict[int, list[tuple[str, str, str]]] = defaultdict(list)
    for post in posts:
        post_categories = {int(cid) for cid in post.get("categories", [])}
        category_id = next((cid for cid in CATEGORY_ORDER if cid in post_categories), 1370)
        groups[category_id].append(
            (
                str(post["date"])[:10],
                clean_title(post["title"]["rendered"]),
                validate_link(post["link"]),
            )
        )
    for items in groups.values():
        items.sort(key=lambda item: (item[0], item[1]), reverse=True)
    total = sum(len(items) for items in groups.values())

    lines = [
        '<div align="center">',
        "",
        "# LinuxSME - Post Index",
        "",
        "**Linux. Cloud. Automation. AI.**",
        "",
        f"Complete index of **{total} published tutorials and project guides** from [linuxsme.com](https://linuxsme.com/).",
        "",
        "[![Website](https://img.shields.io/badge/Website-linuxsme.com-0ea5e9.svg)](https://linuxsme.com/)",
        "[![YouTube](https://img.shields.io/badge/YouTube-@linuxsme-ff0000.svg)](https://www.youtube.com/@linuxsme)",
        "[![GitHub](https://img.shields.io/badge/GitHub-linuxsme-181717.svg)](https://github.com/linuxsme)",
        "",
        "</div>",
        "",
        "## Contents",
        "",
    ]
    for category_id in CATEGORY_ORDER:
        lines.append(
            f"- [{categories[category_id]}](#{ANCHORS[category_id]}) - {len(groups[category_id])} posts"
        )
    lines.extend(["", "---", ""])
    for category_id in CATEGORY_ORDER:
        lines.extend([f"## {categories[category_id]}", ""])
        for date, title, link in groups[category_id]:
            lines.append(f"- [{title}]({link}) - {date}")
        lines.append("")
    lines.extend(
        [
            "## Related",
            "",
            "- [GitHub profile](https://github.com/linuxsme)",
            "- [LinuxSME Break Reminder](https://github.com/linuxsme/linuxsme-break-reminder) - portable Windows 11 57/17 break reminder",
            "- [YouTube channel](https://www.youtube.com/@linuxsme)",
            "",
            "> This index is generated automatically from the public LinuxSME WordPress API. Links use clean, query-free WordPress permalinks and are refreshed every Sunday.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    categories = fetch_categories()
    posts = fetch_posts()
    if not posts:
        raise RuntimeError("WordPress API returned no published posts")
    readme = build_readme(categories, posts)
    README_PATH.write_text(readme, encoding="utf-8", newline="\n")
    print(f"Wrote {README_PATH} with {len(posts)} posts ({len(readme.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
