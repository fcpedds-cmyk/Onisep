from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

URL = "https://www.onisep.fr/"
OUTPUT_FILE = Path("flux-onisep.xml")
MAX_ITEMS = 10
IMAGE_WIDTH = None  # None pour ne pas forcer une largeur fixe dans le XML

UNWANTED_TEXTS = (
    "ajouter aux favoris",
    "retirer des favoris",
    "acheter",
)


def cdata(text: str) -> str:
    return f"<![CDATA[{text.replace(']]>', ']]]]><![CDATA[>')}]]>"


def escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def clean_text(raw: str) -> str:
    txt = " ".join(raw.split())
    lower_txt = txt.lower()
    for unwanted in UNWANTED_TEXTS:
        idx = lower_txt.find(unwanted)
        while idx != -1:
            txt = f"{txt[:idx]} {txt[idx + len(unwanted):]}"
            txt = " ".join(txt.split())
            lower_txt = txt.lower()
            idx = lower_txt.find(unwanted)
    return txt.strip()


def build_feed() -> None:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    }

    resp = requests.get(URL, headers=headers, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    cards = soup.select("#a-la-une a.card[href]")

    items_xml = []
    seen_links = set()

    for card in cards:
        if len(items_xml) >= MAX_ITEMS:
            break

        classes = card.get("class") or []
        if "block-hidden" in classes:
            continue

        href = urljoin(URL, card.get("href", "").strip())
        if not href or href in seen_links:
            continue

        heading_el = card.select_one("h1, h2, h3, h4")
        if heading_el:
            title = heading_el.get_text(" ", strip=True)
        else:
            title = card.get("title", "").strip() or card.get_text(" ", strip=True)

        title = clean_text(title)
        if not title:
            continue

        img_el = card.select_one("picture img[src], img[src]")
        img_url = ""
        if img_el:
            src = img_el.get("src") or img_el.get("data-src") or ""
            if src.strip():
                img_url = urljoin(URL, src.strip())

        text_blocks = []
        for el in card.select("p, span, time"):
            txt = clean_text(el.get_text(" ", strip=True))
            if txt and txt != title and txt not in text_blocks:
                text_blocks.append(txt)
        summary = " — ".join(text_blocks[:2])

        seen_links.add(href)

        width_attr = f' width="{IMAGE_WIDTH}"' if IMAGE_WIDTH else ""
        img_html = (
            f'<p><img src="{escape_xml(img_url)}" alt="{escape_xml(title)}"{width_attr} /></p>'
            if img_url
            else ""
        )
        summary_html = f"<p>{escape_xml(summary)}</p>" if summary else ""
        description_html = f"{img_html}{summary_html}"

        enclosure_xml = (
            f'      <enclosure url="{escape_xml(img_url)}" length="0" type="image/jpeg" />\n'
            if img_url
            else ""
        )

        now_rfc2822 = format_datetime(datetime.now(timezone.utc))
        item_block = (
            "    <item>\n"
            f"      <title>{escape_xml(title)}</title>\n"
            f"      <link>{escape_xml(href)}</link>\n"
            f'      <guid isPermaLink="true">{escape_xml(href)}</guid>\n'
            f"      <pubDate>{now_rfc2822}</pubDate>\n"
            f"{enclosure_xml}"
            f"      <description>{cdata(description_html)}</description>\n"
            "    </item>"
        )
        items_xml.append(item_block)

    now_rfc2822 = format_datetime(datetime.now(timezone.utc))
    rss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        "    <title>Onisep - À la une</title>\n"
        f"    <link>{escape_xml(URL)}</link>\n"
        "    <description>Actualités et orientation extraits depuis l'Onisep</description>\n"
        "    <language>fr</language>\n"
        f"    <lastBuildDate>{now_rfc2822}</lastBuildDate>\n"
        + "\n".join(items_xml)
        + "\n  </channel>\n"
        "</rss>\n"
    )

    OUTPUT_FILE.write_text(rss_xml, encoding="utf-8")
    print(f"Généré {OUTPUT_FILE} avec {len(items_xml)} article(s).")


if __name__ == "__main__":
    build_feed()