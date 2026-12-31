"""The latest entries of a list of RSS or Atom feeds."""

import re
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = [
    "https://feeds.bbci.co.uk/news/rss.xml",
    "https://news.ycombinator.com/rss",
]
ENTRIES = 8  # for each feed
ATOM = "{http://www.w3.org/2005/Atom}"


def text(value):
    """One line of plain text: feeds are external, their titles are not Markdown."""
    return re.sub(r"([\\`*_\[\]<>~|])", r"\\\1", " ".join((value or "").split()))


def link(value):
    value = (value or "").strip()
    return value if re.fullmatch(r"https?://[^\s<>]+", value) else ""


def read(url):
    request = urllib.request.Request(url, headers={"User-Agent": "rss-reader"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(5_000_000)


def parse(xml):
    """The title of the feed and its (title, link) entries."""
    root = ET.fromstring(xml)
    if root.tag == ATOM + "feed":
        entries = []
        for entry in root.iter(ATOM + "entry"):
            links = [
                node.get("href")
                for node in entry.iter(ATOM + "link")
                if node.get("rel", "alternate") == "alternate"
            ]
            entries.append((entry.findtext(ATOM + "title"), links[0] if links else ""))
        return root.findtext(ATOM + "title"), entries
    return root.findtext("channel/title"), [
        (item.findtext("title"), item.findtext("link")) for item in root.iter("item")
    ]


def main(args, ctx=None):
    sections, count, errors = [], 0, []
    for url in FEEDS:
        try:
            title, entries = parse(read(url))
        except Exception as e:
            errors.append(f"{url}: {e}")
            sections.append(f"## {text(url)}\n\nNot available: {text(str(e))}")
            continue
        lines = []
        for name, address in entries[:ENTRIES]:
            name, address = text(name) or "Untitled", link(address)
            lines.append(f"- [{name}](<{address}>)" if address else f"- {name}")
        count += len(lines)
        body = "\n".join(lines) or "No entries."
        sections.append(f"## {text(title) or text(url)}\n\n{body}")
    if errors and len(errors) == len(FEEDS):
        raise RuntimeError("; ".join(errors))
    return {
        "title": f"{count} headlines",
        "content": "\n\n".join(sections),
    }
