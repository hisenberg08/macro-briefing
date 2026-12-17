import feedparser
import html
from datetime import datetime, timezone

USER_AGENT = "Mozilla/5.0 (compatible; PersonalMarketBriefing/1.0)"

FEEDS = {
    "Free Macro & Markets Podcasts": [
        ("Bloomberg Odd Lots", "https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/8a94442e-5a74-4fa2-8b8d-ae27003a8d6b/982f5071-765c-403d-969d-ae27003a8d83/podcast.rss"),
        ("Macro Hive Conversations", "https://libsyn.com"),
        ("MacroVoices", "https://podbean.com"),
        ("IMF Podcasts", "https://libsyn.com"),
    ],
    "Central Bank & Institutional Blogs (10–15 Min Reads)": [
        ("NY Fed: Liberty Street Economics", "https://newyorkfed.org"),
        ("St. Louis Fed: On the Economy", "https://stlouisfed.org"),
        ("Bank of England: Bank Underground", "https://bankunderground.co.uk"),
        ("VoxEU (CEPR)", "https://cepr.org/rss/vox-content"),
    ],
    "Independent Macro & Market Blogs": [
        ("Klement on Investing", "https://substack.com"),
        ("Marginal Revolution", "https://marginalrevolution.com"),
        ("Calculated Risk", "https://substack.com"),
    ]
}

cards_html = ""
for category, sources in FEEDS.items():
    items_html = ""
    for label, url in sources:
        try:
            feed = feedparser.parse(url, agent=USER_AGENT)
            for entry in feed.entries[:3]:  # Latest 3 items per source
                title = html.escape(entry.get("title", "No Title"))
                link = html.escape(entry.get("link", "#"))
                published = html.escape(entry.get("published", "")[:16])
                items_html += f"""
                <li class="item">
                    <a href="{link}" target="_blank" rel="noopener">{title}</a>
                    <span class="meta">{html.escape(label)}{f' • {published}' if published else ''}</span>
                </li>"""
        except Exception as e:
            items_html += f'<li class="item"><span class="meta">Could not load {html.escape(label)}</span></li>'
            
    cards_html += f"<section class='card'><h2>{html.escape(category)}</h2><ul>{items_html}</ul></section>"

updated_time = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Global Markets & Macro Briefing</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; max-width: 860px; margin: 2rem auto; padding: 0 1rem; line-height: 1.5; }}
  h1 {{ font-size: 1.6rem; margin-bottom: 0.25rem; color: #f8fafc; }}
  .updated {{ color: #94a3b8; font-size: 0.85rem; margin-bottom: 2rem; }}
  .card {{ background: #1e293b; border-radius: 10px; padding: 1.25rem 1.5rem; margin-bottom: 1.5rem; border: 1px solid #334155; }}
  h2 {{ font-size: 1.1rem; color: #38bdf8; margin-top: 0; border-bottom: 1px solid #334155; padding-bottom: 0.5rem; }}
  ul {{ list-style: none; padding: 0; margin: 0; }}
  .item {{ padding: 0.7rem 0; border-bottom: 1px solid #334155; }}
  .item:last-child {{ border-bottom: none; }}
  a {{ color: #f8fafc; text-decoration: none; font-weight: 500; display: block; margin-bottom: 0.15rem; }}
  a:hover {{ color: #38bdf8; }}
  .meta {{ font-size: 0.8rem; color: #94a3b8; }}
</style>
</head>
<body>
  <h1>Global Markets & Macro Briefing</h1>
  <div class="updated">Last updated: {updated_time}</div>
  {cards_html}
</body>
</html>"""

with open("index.html", "w", encoding="utf-8") as f:
    f.write(page)
