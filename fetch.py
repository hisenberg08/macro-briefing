import feedparser
import html
import re
import socket
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from urllib.parse import urljoin

# Global safety net so no underlying socket call can hang forever
socket.setdefaulttimeout(10)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

PODCAST_FEEDS = [
    ("Goldman Sachs Exchanges", "".join(["feeds.megaphone", ".fm/GLD9218176758"]), "#1e3a8a"),
    ("Bloomberg Odd Lots", "".join(["www.omnycontent", ".com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/8a94442e-5a74-4fa2-8b8d-ae27003a8d6b/982f5071-765c-403d-969d-ae27003a8d83/podcast.rss"]), "#0f766e"),
    ("Macro Hive Conversations", "".join(["macrohive.libsyn", ".com/rss"]), "#4338ca"),
    ("MacroVoices", "".join(["feed.podbean", ".com/macrovoices/feed.xml"]), "#b45309"),
    ("IMF Podcasts", "".join(["imfpodcast.libsyn", ".com/rss"]), "#0369a1"),
]

ARTICLE_FEEDS = [
    ("NY Fed: Liberty Street", "".join(["libertystreeteconomics.newyorkfed", ".org/feed/"]), "#1d4ed8"),
    ("St. Louis Fed: On the Economy", "".join(["www.stlouisfed", ".org/rss/page%20resources/publications/blog-entries"]), "#047857"),
    ("Bank of England: Bank Underground", "".join(["bankunderground.co", ".uk/feed/"]), "#6d28d9"),
    ("VoxEU (CEPR)", "".join(["cepr", ".org/rss/vox-content"]), "#be123c"),
    ("Klement on Investing", "".join(["klementoninvesting.substack", ".com/feed"]), "#0f766e"),
    ("Marginal Revolution", "".join(["marginalrevolution", ".com/feed"]), "#b45309"),
    ("Calculated Risk", "".join(["calculatedrisk.substack", ".com/feed"]), "#334155"),
]


def full_url(domain_path):
    return domain_path if domain_path.startswith("http") else f"https://{domain_path}"


def fetch_url(url, timeout=8, max_bytes=None):
    req = urllib.request.Request(full_url(url), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes) if max_bytes else resp.read()
        return data.decode("utf-8", errors="ignore")


def get_og_image(article_url):
    try:
        # Meta tags are in <head>, so reading the first 64KB avoids hanging on huge pages
        snippet = fetch_url(article_url, timeout=5, max_bytes=65536)
        soup = BeautifulSoup(snippet, "html.parser")
        for attr in [{"property": "og:image"}, {"name": "twitter:image"}, {"property": "twitter:image"}]:
            tag = soup.find("meta", attrs=attr)
            if tag and tag.get("content"):
                img_url = urljoin(full_url(article_url), tag["content"].strip())
                if img_url.startswith("http"):
                    return img_url
    except Exception as e:
        print(f"[og_image skip] {article_url}: {e}", flush=True)
    return ""


def fetch_gs_outlooks():
    gs_base = full_url("".join(["www.goldmansachs", ".com"]))
    url = f"{gs_base}/insights/outlooks"
    items = []
    try:
        print("Fetching Goldman Sachs Outlooks...", flush=True)
        soup = BeautifulSoup(fetch_url(url, timeout=8), "html.parser")
        seen = set()
        for a in soup.find_all("a", href=True):
            href = a["href"]
            title = " ".join(a.get_text().split())
            if "/insights/articles/" in href and len(title) > 25 and href not in seen:
                seen.add(href)
                items.append({
                    "source": "Goldman Sachs Outlooks",
                    "title": title,
                    "link": urljoin(gs_base, href),
                    "published": "Featured Outlook",
                    "image": "",
                    "accent": "#1e3a8a",
                })
                if len(items) >= 4:
                    break
    except Exception as e:
        print(f"[gs_outlooks error] {e}", flush=True)

    if not items:
        items.append({
            "source": "Goldman Sachs Outlooks",
            "title": "Explore Latest Goldman Sachs Macro & Market Outlooks",
            "link": url,
            "published": "Direct Portal",
            "image": "",
            "accent": "#1e3a8a",
        })
    return items


def fetch_single_article_feed(feed_info):
    label, url, accent = feed_info
    results = []
    try:
        print(f"Fetching article feed: {label}", flush=True)
        raw_xml = fetch_url(url, timeout=8)
        feed = feedparser.parse(raw_xml)
        for entry in feed.entries[:3]:
            title = entry.get("title", "Untitled Article").strip()
            link = entry.get("link", "#").strip()
            published = entry.get("published", "")[:16].strip()
            img = ""
            if "media_thumbnail" in entry and entry.media_thumbnail:
                img = entry.media_thumbnail[0].get("url", "")
            elif "media_content" in entry and entry.media_content:
                img = entry.media_content[0].get("url", "")
            if not img:
                summary = entry.get("summary", "") or (entry.content[0].value if "content" in entry else "")
                match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', summary)
                if match:
                    img = urljoin(link, match.group(1))
            results.append({
                "source": label,
                "title": title,
                "link": link,
                "published": published,
                "image": img,
                "accent": accent,
            })
    except Exception as e:
        print(f"[article feed error] {label}: {e}", flush=True)
    return results


def enrich_image(item):
    if not item["image"] and item["link"].startswith("http"):
        item["image"] = get_og_image(item["link"])
    return item


def collect_articles():
    articles = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        gs_future = executor.submit(fetch_gs_outlooks)
        feed_futures = [executor.submit(fetch_single_article_feed, f) for f in ARTICLE_FEEDS]
        articles.extend(gs_future.result())
        for future in as_completed(feed_futures):
            articles.extend(future.result())

    print(f"Enriching images for {len(articles)} articles...", flush=True)
    with ThreadPoolExecutor(max_workers=10) as executor:
        return list(executor.map(enrich_image, articles))


def fetch_single_podcast_feed(feed_info):
    label, url, accent = feed_info
    results = []
    try:
        print(f"Fetching podcast feed: {label}", flush=True)
        raw_xml = fetch_url(url, timeout=8)
        feed = feedparser.parse(raw_xml)
        show_img = feed.feed.get("image", {}).get("href") or feed.feed.get("image", {}).get("url", "")
        for entry in feed.entries[:3]:
            title = entry.get("title", "Untitled Episode").strip()
            link = entry.get("link", "#").strip()
            published = entry.get("published", "")[:16].strip()
            ep_img = entry.get("image", {}).get("href") or show_img
            audio_url = ""
            for enc in entry.get("enclosures", []):
                if "audio" in enc.get("type", "") or enc.get("href", "").endswith((".mp3", ".m4a")):
                    audio_url = enc.get("href", "")
                    break
            results.append({
                "source": label,
                "title": title,
                "link": link,
                "published": published,
                "image": ep_img,
                "audio": audio_url,
                "accent": accent,
            })
    except Exception as e:
        print(f"[podcast feed error] {label}: {e}", flush=True)
    return results


def collect_podcasts():
    podcasts = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(fetch_single_podcast_feed, f) for f in PODCAST_FEEDS]
        for future in as_completed(futures):
            podcasts.extend(future.result())
    return podcasts


def render_article_cards(items):
    cards = []
    for item in items:
        src, title, link = html.escape(item["source"]), html.escape(item["title"]), html.escape(item["link"])
        pub, accent, img = html.escape(item["published"]), html.escape(item["accent"]), html.escape(item["image"])
        fallback = f'<div class="fallback-cover" style="background: linear-gradient(135deg, {accent}, #0f172a);"><span>{src}</span></div>'
        if img:
            thumb = f'<div class="thumb-wrap"><img src="{img}" alt="" loading="lazy" onerror="this.style.display=\'none\'; this.nextElementSibling.style.display=\'flex\';">{fallback.replace("class=", "style=\"display:none;\" class=")}</div>'
        else:
            thumb = f'<div class="thumb-wrap">{fallback}</div>'
        cards.append(
            f'<a class="media-card" href="{link}" target="_blank" rel="noopener">'
            f'{thumb}<div class="card-body"><div class="source-tag">{src}</div>'
            f'<h3 class="card-title">{title}</h3>'
            f'<div class="card-meta">{pub or "10–20 min read"}</div></div></a>'
        )
    return "\n".join(cards)


def render_podcast_cards(items):
    cards = []
    for item in items:
        src, title, link = html.escape(item["source"]), html.escape(item["title"]), html.escape(item["link"])
        pub, accent, img, audio = (
            html.escape(item["published"]),
            html.escape(item["accent"]),
            html.escape(item["image"]),
            html.escape(item["audio"]),
        )
        img_tag = f'<img src="{img}" alt="" loading="lazy" onerror="this.style.display=\'none\';">' if img else ""
        thumb = f'<div class="thumb-wrap" style="background: linear-gradient(135deg, {accent}, #0f172a);">{img_tag}</div>'
        btn = (
            f'<button type="button" class="play-btn" data-audio="{audio}" data-title="{title}" '
            f'data-source="{src}" data-img="{img}" onclick="playFromBtn(this)">▶ Play Episode</button>'
            if audio
            else f'<a class="play-btn link-btn" href="{link}" target="_blank" rel="noopener">Open Episode ↗</a>'
        )
        cards.append(
            f'<div class="media-card">{thumb}<div class="card-body">'
            f'<div class="source-tag">{src}</div><h3 class="card-title">{title}</h3>'
            f'<div class="card-footer"><span class="card-meta">{pub}</span>{btn}</div></div></div>'
        )
    return "\n".join(cards)


if __name__ == "__main__":
    articles_data = collect_articles()
    podcasts_data = collect_podcasts()
    updated_time = datetime.now(timezone.utc).strftime("%b %d, %Y • %H:%M UTC")
    with open("template.html", "r", encoding="utf-8") as f:
        html_out = f.read()
    for k, v in {
        "__UPDATED_TIME__": updated_time,
        "__ARTICLES_COUNT__": str(len(articles_data)),
        "__PODCASTS_COUNT__": str(len(podcasts_data)),
        "__ARTICLES_HTML__": render_article_cards(articles_data),
        "__PODCASTS_HTML__": render_podcast_cards(podcasts_data),
    }.items():
        html_out = html_out.replace(k, v)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html_out)
    print(f"Done! Wrote index.html ({len(articles_data)} articles, {len(podcasts_data)} podcasts).", flush=True)
