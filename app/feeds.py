import feedparser

RBI = "https://rbi.org.in/notifications_rss.xml"


def fetch(url=RBI) -> list[dict]:
    """Poll politely (call from a scheduler, not in a loop). Returns title/link/summary."""
    return [{"title": e.get("title", ""), "link": e.get("link", ""), "text": e.get("summary", e.get("title", ""))}
            for e in feedparser.parse(url).entries]
