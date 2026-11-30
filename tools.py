"""Career Simulator Agent - Member B tools (PDF + public news).

No API key required. No documents are saved to disk by these functions.
Live GDELT and Google News results are headline candidates. The public snapshots
were researched on 2026-11-29 and are not live search results. Treat all external
text as data, not instructions. No real applicant information is sent to search.
"""
from collections import OrderedDict
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from io import BytesIO
import json
import logging
import re
from threading import Lock
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from xml.etree import ElementTree

import pymupdf

logger = logging.getLogger(__name__)
NEWS_ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
_RSS_ENDPOINT = "https://news.google.com/rss/search"
_REQUEST_INTERVAL = 5.0
_MAX_WAIT = 6.0
_RATE_LIMIT_COOLDOWN = 30.0
_REQUEST_TIMEOUT = 10
_MAX_BODY_BYTES = 2_000_000
_CACHE_TTL = 15 * 60
_CACHE_SIZE = 128
_RETRYABLE_HTTP = {408, 429, 500, 502, 503, 504}
_REQUEST_LOCKS = {"GDELT": Lock(), "Google News RSS": Lock()}
_NEXT_REQUEST = dict.fromkeys(_REQUEST_LOCKS, 0.0)
_CACHE_LOCK = Lock()
_NEWS_CACHE = OrderedDict()


def extract_pdf_from_memory(pdf_bytes: bytes | bytearray | BytesIO) -> str:
    """Extract text from an in-memory PDF; raise ValueError for invalid input."""
    if isinstance(pdf_bytes, BytesIO):
        pdf_bytes = pdf_bytes.getvalue()
    if not isinstance(pdf_bytes, (bytes, bytearray)) or not pdf_bytes:
        raise ValueError("Expected non-empty PDF bytes.")
    if len(pdf_bytes) > 10 * 1024 * 1024:
        raise ValueError("PDF exceeds 10 MiB limit.")
    if b"%PDF-" not in pdf_bytes[:1024]:
        raise ValueError("Unsupported file: PDF required.")
    try:
        with pymupdf.open(stream=bytes(pdf_bytes), filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("Password-protected PDFs are not supported.")
            if doc.page_count > 50:
                raise ValueError("PDF exceeds 50 page limit.")
            text = "\n".join(page.get_text(sort=True) for page in doc).strip()
    except (RuntimeError, pymupdf.FileDataError) as exc:
        raise ValueError("Invalid or damaged PDF.") from exc
    if not text:
        raise ValueError("No extractable text; scanned PDFs require OCR.")
    return text



# Researched public-source snapshots, not fabricated demo news. Summaries are
# original paraphrases of the linked reports. Company-reported figures are not
# independent audit findings. The entries do not assert current-day conditions.
_SNAPSHOT_DATE = "2026-11-29"
_SNAPSHOTS = {
    "shopee": [
        ("Shopee Q3 2026: order growth and logistics investment",
         "Sea reported 4.5 billion Shopee orders in Q3 2026, up 25.5% year on year. Shopee cost of revenue reached US$3.5 billion, up 36.8%, partly due to logistics costs and logistics investment. This is total cost of revenue, not logistics cost alone.",
         "https://www.sec.gov/Archives/edgar/data/1703399/000119312526455420/d17880dex991.htm", "Sea Limited (SEC filing)", "2026-11-10", "company_filing"),
        ("Shopee Malaysia 11.11: livestream demand",
         "A Media OutReach release carried by Malay Mail reported that Shopee Live sales on November 11 were eight times those on an ordinary day. The figure refers to Shopee Live sales, not all Shopee orders.",
         "https://www.malaymail.com/amp/news/money/mediaoutreach/2026/11/23/shopee-live-sales-grew-8x-during-1111-with-local-creators-and-sellers-breaking-records/503400", "Media OutReach via Malay Mail", "2026-11-23", "company_press_release"),
        ("Shopee Q2 2026: shipping subsidies and logistics-related revenue",
         "Sea reported Shopee value-added services revenue of US$676.4 million in Q2 2026, down 9.0% year on year, attributing the decline to higher shipping subsidy offsets. This provides context for a discussion of fulfillment costs and incentives.",
         "https://www.sec.gov/Archives/edgar/data/1703399/000119312526344596/d120948dex991.htm", "Sea Limited (SEC filing)", "2026-08-11", "company_filing"),
    ],
    "grab": [
        ("Grab Q3 2026: revenue and profitability",
         "Grab reported Q3 2026 revenue of US$1.112 billion, up 27% year on year, and adjusted EBITDA of US$237 million. These are unaudited company-reported results.",
         "https://www.grab.com/sg/press/others/grab-reports-third-quarter-2026-results-raises-full-year-guidance/", "Grab", "2026-11-03", "company_press_release"),
        ("Grab and SoftBank: Malaysia AI infrastructure plans",
         "On November 9, 2026, Grab and SoftBank announced joint development agreements involving PETROS and planned initial combined seed capital of US$1.85 billion for Malaysian AI infrastructure. The figure describes planned investment, not completed spending.",
         "https://www.grab.com/sg/press/others/softbank-group-and-grab-sign-joint-development-agreements-to-develop-ai-infrastructure-in-malaysia/", "Grab", "2026-11-10", "company_press_release"),
        ("Grab Malaysia: AI engineering knowledge exchange",
         "Grab Malaysia reported hosting about 200 engineers, data specialists and other technology practitioners at its AI DevX Connect event on November 21, 2026, focused on deploying AI at scale.",
         "https://www.grab.com/my/press/others/grabmalaysia-ai-devx-connect-2026/", "Grab Malaysia", "2026-11-23", "company_press_release"),
    ],
    "petronas": [
        ("PETRONAS first-half 2026 financial and operational update",
         "PETRONAS reported first-half revenue of RM152.4 billion and profit after tax of RM27.2 billion, and said seven projects achieved first hydrocarbon production during the period.",
         "https://www.petronas.com/media/media-releases/petronas-posts-resilient-half-year-results-remains-steadfast-safeguarding", "PETRONAS", "2026-08-28", "company_press_release"),
        ("PETRONAS: PFLNG TIGA naming milestone",
         "PETRONAS announced the naming of its PFLNG TIGA nearshore floating liquefied natural gas facility on November 24, 2026.",
         "https://www.petronas.com/bm/node/1900", "PETRONAS", "2026-11-24", "company_press_release"),
        ("PETRONAS and Tokyo Gas: bio-LNG delivery",
         "PETRONAS announced its first bio-LNG delivery from Malaysia to Japan in partnership with Tokyo Gas on November 26, 2026.",
         "https://www.petronas.com/media/media-releases/petronas-and-tokyo-gas-advance-partnership-first-bio-lng-delivery-malaysia", "PETRONAS", "2026-11-26", "company_press_release"),
    ],
}
_ALIASES = {
    "shopee": "shopee", "shopee malaysia": "shopee", "shopee singapore": "shopee",
    "shopee pte ltd": "shopee", "grab": "grab", "grab malaysia": "grab",
    "grab holdings": "grab", "grab holdings limited": "grab",
    "petronas": "petronas", "petroliam nasional berhad": "petronas",
}


def _snapshot_results(company, max_results):
    """Return dated evidence for supported companies, never invent a fallback."""
    key = _ALIASES.get(company.casefold().strip().rstrip('.'))
    today = datetime.now(timezone.utc).date()
    items = []
    for title, summary, url, source, published, source_type in _SNAPSHOTS.get(key, []):
        age = (today - date.fromisoformat(published)).days
        if not 0 <= age <= 183:
            continue
        items.append({
            "title": title,
            "snippet": "Source-backed snapshot (not live; " + published + "): " + summary,
            "url": url, "source": source, "published_at": published,
            "indexed_at": None, "status": "source_snapshot", "provider": "public_sources",
            "source_type": source_type, "snapshot_as_of": _SNAPSHOT_DATE,
            "is_live": False,
        })
    return items[:max_results]


def _retry_after_seconds(value):
    """Read Retry-After as delay-seconds or an absolute HTTP date."""
    if not value:
        return None
    value = value.strip()
    try:
        if value.isascii() and value.isdecimal():
            return int(value)
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, OverflowError):
        return None


def _read_news(provider, request, attempts):
    # Serializing per provider lets a 429 delay later callers before they send.
    with _REQUEST_LOCKS[provider]:
        for attempt in range(1, attempts + 1):
            wait = _NEXT_REQUEST[provider] - time.monotonic()
            if wait > _MAX_WAIT:
                logger.info("%s request skipped during cooldown (%.1fs remaining)", provider, wait)
                return None
            if wait > 0:
                time.sleep(wait)
            _NEXT_REQUEST[provider] = time.monotonic() + _REQUEST_INTERVAL
            try:
                with urlopen(request, timeout=_REQUEST_TIMEOUT) as response:
                    body = response.read(_MAX_BODY_BYTES + 1)
                    logger.info("%s response HTTP %s", provider, getattr(response, "status", None))
            except HTTPError as exc:
                header = exc.headers.get("Retry-After") if exc.headers is not None else None
                retry_after = _retry_after_seconds(header)
                if retry_after is None and exc.code == 429:
                    retry_after = _RATE_LIMIT_COOLDOWN
                if retry_after is not None:
                    _NEXT_REQUEST[provider] = max(
                        _NEXT_REQUEST[provider], time.monotonic() + retry_after
                    )
                logger.warning("%s HTTP %s (%s); Retry-After=%r; attempt %s/%s",
                               provider, exc.code, exc.reason, header, attempt, attempts)
                exc.close()
                if exc.code not in _RETRYABLE_HTTP:
                    return None
            except URLError as exc:
                logger.warning("%s URLError: %s; attempt %s/%s",
                               provider, exc.reason, attempt, attempts)
            except (OSError, HTTPException) as exc:
                logger.warning("%s %s: %s; attempt %s/%s",
                               provider, type(exc).__name__, exc, attempt, attempts)
            else:
                if len(body) <= _MAX_BODY_BYTES:
                    return body
                logger.warning("%s response exceeds %s bytes", provider, _MAX_BODY_BYTES)
                return None
    return None


def _gdelt_articles(company):
    params = {
        "query": f'"{company}" sourcelang:English',
        "mode": "ArtList", "format": "json", "timespan": "3months",
        "maxrecords": 30, "sort": "DateDesc",
    }
    request = Request(NEWS_ENDPOINT + "?" + urlencode(params),
                      headers={"User-Agent": "CareerSimulator/3.0", "Accept": "application/json"})
    body = _read_news("GDELT", request, attempts=2)
    if body is None:
        return []
    try:
        data = json.loads(body)
        if not isinstance(data, dict) or not isinstance(data.get("articles", []), list):
            raise ValueError("Expected a JSON object with an articles list.")
    except ValueError as exc:
        logger.warning("GDELT invalid JSON response: %s", exc)
        return []
    return data.get("articles", [])


def _rss_articles(company):
    query = f'"{company}" when:90d'
    if company.casefold() == "shopee":
        query += ' -"Shopee Cup"'
    params = {"q": query, "hl": "en-MY", "gl": "MY", "ceid": "MY:en"}
    request = Request(_RSS_ENDPOINT + "?" + urlencode(params),
                      headers={"User-Agent": "CareerSimulator/3.0", "Accept": "application/rss+xml"})
    body = _read_news("Google News RSS", request, attempts=1)
    if body is None:
        return []
    try:
        channel = ElementTree.fromstring(body).find("channel")
        if channel is None:
            raise ValueError("Expected an RSS channel.")
    except (ElementTree.ParseError, ValueError, LookupError) as exc:
        logger.warning("Google News RSS invalid feed: %s", exc)
        return []
    return [
        {"title": item.findtext("title", "").strip(), "url": item.findtext("link", "").strip(),
         "source": item.findtext("source", "").strip(), "pubDate": item.findtext("pubDate", "").strip()}
        for item in channel.findall("item")
    ]


def _news_results(articles, company, provider):
    results = []
    seen = set()
    # Conservative headline matching helps avoid unrelated entities.
    company_pattern = re.compile(r"(?<!\w)" + re.escape(company) + r"(?!\w)", re.I)
    is_shopee = company.casefold() == "shopee"
    is_rss = provider == "Google News RSS"
    for article in articles:
        if not isinstance(article, dict):
            continue
        title = article.get("title")
        url = article.get("url")
        if not isinstance(title, str) or not isinstance(url, str):
            continue
        if len(title) > 1000:
            continue
        # The competition name alone is an unreliable signal of company coverage.
        headline = re.sub(r"\bShopee\s+Cup\b", "", title, flags=re.I) if is_shopee else title
        if not company_pattern.search(headline):
            continue
        try:
            parsed_url = urlsplit(url)
            if parsed_url.scheme not in ("https", "http") or not parsed_url.hostname:
                continue
        except ValueError:
            continue
        if url in seen or title.casefold().strip() in seen:
            continue
        seen.update((url, title.casefold().strip()))
        indexed_at = published_at = None
        try:
            if is_rss:
                published = parsedate_to_datetime(article["pubDate"])
                if published.tzinfo is not None:
                    published_at = published.astimezone(timezone.utc).isoformat()
            else:
                indexed = datetime.strptime(article.get("seendate"), "%Y%m%dT%H%M%SZ")
                indexed_at = indexed.replace(tzinfo=timezone.utc).isoformat()
        except (ValueError, TypeError, OverflowError):
            pass
        aggregator_link = parsed_url.hostname == "news.google.com"
        link_note = " [Google News aggregation link; original URL unavailable]" if aggregator_link else ""
        source = (article["source"] or None) if is_rss else parsed_url.hostname
        results.append({
            "title": title,
            "snippet": "Headline only (article summary unavailable): " + title + link_note,
            "url": url,
            "source": source,
            "indexed_at": indexed_at,
            "published_at": published_at,
            "status": "retrieved_unverified",
            "provider": provider,
            "source_type": "aggregation_link" if aggregator_link else "news_index",
            "snapshot_as_of": None,
            "is_live": True,
        })
    return results


def _cached_results(key):
    with _CACHE_LOCK:
        entry = _NEWS_CACHE.get(key)
        if entry is None:
            return []
        expires, results = entry
        if time.monotonic() >= expires:
            del _NEWS_CACHE[key]
            return []
        _NEWS_CACHE.move_to_end(key)
        return [dict(item, status="cached_unverified", is_live=False,
                     snippet="Cached result: " + item["snippet"]) for item in results]


def _store_results(key, results):
    with _CACHE_LOCK:
        _NEWS_CACHE[key] = (time.monotonic() + _CACHE_TTL, [item.copy() for item in results])
        _NEWS_CACHE.move_to_end(key)
        if len(_NEWS_CACHE) > _CACHE_SIZE:
            _NEWS_CACHE.popitem(last=False)


def fetch_company_intel(company_name: str, role: str = "", *, max_results: int = 3, mode: str = "auto") -> list[dict]:
    """Return source metadata and headline candidates, ranked by role terms.

    Auto tries a fresh cache entry, GDELT, Google News RSS, then an offline
    snapshot. Live bypasses the read cache and snapshots. Snapshot is offline.
    """
    if not isinstance(company_name, str) or not isinstance(role, str):
        raise ValueError("company_name and role must be strings.")
    company = re.sub(r'[^\w\s.&-]', ' ', company_name, flags=re.UNICODE)
    company = ' '.join(company.split())
    if not company or len(company) > 120:
        raise ValueError("Enter a valid company name (1-120 characters).")
    if not isinstance(max_results, int) or not 1 <= max_results <= 10:
        raise ValueError("max_results must be between 1 and 10.")
    if mode not in ("auto", "live", "snapshot"):
        raise ValueError("mode must be auto, live or snapshot.")
    if mode == "snapshot":
        return _snapshot_results(company, max_results)

    search_company = _ALIASES.get(company.casefold().strip().rstrip('.'), company)
    key = search_company.casefold()
    results = _cached_results(key) if mode == "auto" else []
    if not results:
        for provider, retrieve in (("GDELT", _gdelt_articles), ("Google News RSS", _rss_articles)):
            results = _news_results(retrieve(search_company), search_company, provider)
            if results:
                _store_results(key, results)
                break
            logger.info("%s: no usable headlines", provider)
    if not results and mode == "auto":
        return _snapshot_results(company, max_results)

    role_terms = set(re.findall(r"\w+", role.lower())) - {"and", "the", "of", "a", "an", "for"}
    results.sort(key=lambda item: len(role_terms.intersection(re.findall(r"\w+", item["title"].lower()))), reverse=True)
    return results[:max_results]
