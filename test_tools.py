from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import io
import json
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
import pymupdf
import pytest
import tools
from tools import extract_pdf_from_memory, fetch_company_intel


@pytest.fixture(autouse=True)
def news_state(monkeypatch):
    """Give each test a fresh cache, a fixed UTC date, and simulated waits."""
    class Clock:
        now = 0.0
        utc_now = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)

        def sleep(self, seconds):
            self.now += seconds

    clock = Clock()

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return clock.utc_now.replace(tzinfo=None)
            return clock.utc_now.astimezone(tz)

    monkeypatch.setattr(tools, "datetime", FrozenDateTime)
    monkeypatch.setattr(tools, "time", SimpleNamespace(monotonic=lambda: clock.now, sleep=clock.sleep))
    monkeypatch.setattr(tools, "_NEXT_REQUEST", dict.fromkeys(tools._REQUEST_LOCKS, 0.0))
    monkeypatch.setattr(tools, "_NEWS_CACHE", tools.OrderedDict())
    return clock


def make_pdf(*texts):
    with pymupdf.open() as doc:
        for text in texts:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        return doc.tobytes()


def test_single_pdf():
    assert extract_pdf_from_memory(make_pdf('Python SQL')) == 'Python SQL'


def test_multi_pdf():
    text = extract_pdf_from_memory(io.BytesIO(make_pdf('Page one', 'Page two')))
    assert 'Page one' in text and 'Page two' in text


@pytest.mark.parametrize('data', [b'', b'not a pdf', b'%PDF-1.7\ninvalid'])
def test_invalid_pdf(data):
    with pytest.raises(ValueError):
        extract_pdf_from_memory(data)


def test_blank_pdf():
    with pytest.raises(ValueError, match='No extractable text'):
        extract_pdf_from_memory(make_pdf(''))


def test_pdf_size_limit_uses_mib():
    pdf = make_pdf("Size boundary")
    body, trailer = pdf.rsplit(b"startxref", 1)
    max_bytes = 10 * 1024 * 1024
    # Pad before startxref so the existing cross-reference offsets stay valid.
    at_limit = body + b" " * (max_bytes - len(pdf)) + b"startxref" + trailer
    assert len(at_limit) == max_bytes
    assert extract_pdf_from_memory(at_limit) == "Size boundary"
    with pytest.raises(ValueError, match=r"^PDF exceeds 10 MiB limit\.$"):
        extract_pdf_from_memory(at_limit + b" ")


def test_pdf_page_limit_is_unchanged():
    assert extract_pdf_from_memory(make_pdf(*(["Page marker"] * 50))).count("Page marker") == 50
    with pytest.raises(ValueError, match=r"^PDF exceeds 50 page limit\.$"):
        extract_pdf_from_memory(make_pdf(*(["Page marker"] * 51)))


def test_news_mock():
    # Synthetic fixtures only; never represent these as actual news.
    a = {'title': 'ExampleCorp logistics fixture', 'url': 'https://example.com/a', 'seendate': '20261129T080000Z'}
    data = {'articles': [a, a, {'title': 'Unrelated story', 'url': 'https://example.com/b'}]}
    with patch('tools.urlopen', return_value=io.BytesIO(json.dumps(data).encode())):
        results = fetch_company_intel('ExampleCorp', 'Logistics Analyst')
    assert len(results) == 1
    assert results[0]['title'] == a['title']
    assert results[0]['url'] == a['url']
    assert results[0]['published_at'] is None
    assert 'Headline only' in results[0]['snippet']


def test_news_timeout():
    with patch('tools.urlopen', side_effect=TimeoutError):
        assert fetch_company_intel('ExampleCorp') == []


def test_news_network_error():
    with patch('tools.urlopen', side_effect=URLError('offline')):
        assert fetch_company_intel('ExampleCorp') == []


def test_news_empty():
    with patch('tools.urlopen', side_effect=[io.BytesIO(b'{"articles":[]}'), io.BytesIO(b'<rss><channel/></rss>')]):
        assert fetch_company_intel('ExampleCorp') == []


def test_news_invalid_json():
    with patch('tools.urlopen', side_effect=[io.BytesIO(b'not json'), io.BytesIO(b'not XML')]):
        assert fetch_company_intel('ExampleCorp') == []


def test_shopee_snapshot_offline():
    with patch('tools.urlopen', side_effect=AssertionError('Unexpected network access')):
        items = fetch_company_intel('Shopee', 'Operations Analyst', mode='snapshot')
    assert len(items) == 3
    assert all(x['status'] == 'source_snapshot' and not x['is_live'] for x in items)
    assert all(x['url'].startswith('https://') and x['published_at'] for x in items)
    assert '4.5 billion' in items[0]['snippet']


def test_auto_fallback_uses_real_snapshot():
    with patch('tools.urlopen', side_effect=TimeoutError):
        items = fetch_company_intel('Shopee Malaysia')
    assert len(items) == 3 and not items[0]['is_live']


def test_live_only_never_returns_snapshot():
    with patch('tools.urlopen', side_effect=TimeoutError):
        assert fetch_company_intel('Shopee', mode='live') == []


@pytest.mark.parametrize('company', ['Grab', 'PETRONAS'])
def test_other_company_snapshots(company):
    items = fetch_company_intel(company, mode='snapshot')
    assert len(items) == 3
    assert all(x['status'] == 'source_snapshot' and x['published_at'] for x in items)


def test_grab_snapshots_use_source_page_publication_dates():
    items = {item['title']: item for item in fetch_company_intel('Grab', mode='snapshot')}
    infrastructure = items['Grab and SoftBank: Malaysia AI infrastructure plans']
    devx = items['Grab Malaysia: AI engineering knowledge exchange']
    assert infrastructure['published_at'] == '2026-11-10'
    assert 'November 9, 2026' in infrastructure['snippet']
    assert devx['published_at'] == '2026-11-23'
    assert 'November 21, 2026' in devx['snippet']


@pytest.mark.parametrize('age_days, expected_dates', [
    (183, ['2026-11-23']),
    (184, []),
])
def test_snapshot_expiry_boundary(news_state, age_days, expected_dates):
    news_state.utc_now = datetime(2026, 11, 23, tzinfo=timezone.utc) + timedelta(days=age_days)
    items = fetch_company_intel('Grab', mode='snapshot')
    assert [item['published_at'] for item in items] == expected_dates


def test_unknown_company_snapshot_is_empty():
    assert fetch_company_intel('Unknown Example Company', mode='snapshot') == []


def gdelt_response(*titles):
    articles = [
        {"title": title, "url": f"https://example.com/article/{i}", "seendate": "20261129T080000Z"}
        for i, title in enumerate(titles)
    ]
    return io.BytesIO(json.dumps({"articles": articles}).encode())


def rss_response():
    return io.BytesIO(b"""<rss version="2.0"><channel>
        <item>
            <title>Shopee Cup match highlights fixture</title>
            <link>https://example.com/match</link>
        </item>
        <item>
            <title>Shopee logistics &amp; hiring fixture</title>
            <link>https://news.google.com/rss/articles/example</link>
            <source url="https://example.com/">Fixture News</source>
            <pubDate>Sun, 29 Nov 2026 08:00:00 GMT</pubDate>
        </item>
        <item>
            <title>Shopee direct link fixture</title>
            <link>https://example.com/direct</link>
            <source url="https://example.com/">Fixture News</source>
            <pubDate>unknown</pubDate>
        </item>
        <item>
            <title>Unrelated story</title><link>https://example.com/unrelated</link>
        </item>
        <item>
            <title>Shopee missing link</title><source url="https://example.com/">Fixture News</source>
        </item>
    </channel></rss>""")


def test_rss_fallback_preserves_metadata_and_marks_aggregate_links():
    with patch("tools.urlopen", side_effect=[gdelt_response("Shopee Cup fixture"), rss_response()]) as get:
        results = fetch_company_intel("Shopee Malaysia", "Logistics Analyst", mode="live")

    requests = [call.args[0] for call in get.call_args_list]
    assert [urlsplit(request.full_url).hostname for request in requests] == [
        "api.gdeltproject.org", "news.google.com"
    ]
    assert parse_qs(urlsplit(requests[1].full_url).query)["q"] == ['"shopee" when:90d -"Shopee Cup"']
    aggregate, direct = results
    assert aggregate == {
        "title": "Shopee logistics & hiring fixture",
        "snippet": "Headline only (article summary unavailable): Shopee logistics & hiring fixture"
                   " [Google News aggregation link; original URL unavailable]",
        "url": "https://news.google.com/rss/articles/example",
        "source": "Fixture News",
        "published_at": "2026-11-29T08:00:00+00:00",
        "indexed_at": None,
        "status": "retrieved_unverified",
        "provider": "Google News RSS",
        "source_type": "aggregation_link",
        "snapshot_as_of": None,
        "is_live": True,
    }
    assert direct["url"] == "https://example.com/direct"
    assert direct["published_at"] is None and direct["source_type"] == "news_index"


def test_cache_reranks_results_and_expires(news_state):
    with patch("tools.urlopen", return_value=gdelt_response("Shopee hiring fixture", "Shopee logistics fixture")) as get:
        first = fetch_company_intel("Shopee", "Hiring", max_results=1)
        first[0]["title"] = "Changed by caller"
        cached = fetch_company_intel("Shopee Malaysia", "Logistics", max_results=2)
    assert get.call_count == 1
    assert [item["title"] for item in cached] == ["Shopee logistics fixture", "Shopee hiring fixture"]
    assert all(item["status"] == "cached_unverified" and not item["is_live"] for item in cached)
    assert all(item["snippet"].startswith("Cached result: ") for item in cached)

    news_state.now = tools._CACHE_TTL
    with patch("tools.urlopen", return_value=gdelt_response("Shopee refreshed fixture")) as get:
        refreshed = fetch_company_intel("Shopee")
    assert get.call_count == 1
    assert refreshed[0]["is_live"] and refreshed[0]["title"] == "Shopee refreshed fixture"


def test_live_bypasses_cached_rss_and_never_returns_historical_data():
    with patch("tools.urlopen", side_effect=[gdelt_response(), rss_response()]):
        live = fetch_company_intel("Shopee", mode="live")
    with patch("tools.urlopen", side_effect=AssertionError("Cache hit must be offline")):
        cached = fetch_company_intel("Shopee")
    assert live[0]["is_live"]
    assert cached[0]["provider"] == "Google News RSS" and not cached[0]["is_live"]

    with patch("tools.urlopen", side_effect=[gdelt_response(), io.BytesIO(b"<rss><channel/></rss>")]) as get:
        assert fetch_company_intel("Shopee", mode="live") == []
    assert get.call_count == 2


def test_gdelt_spaces_requests_and_retries_once(news_state):
    calls = []

    def respond(request, *, timeout):
        calls.append((urlsplit(request.full_url).hostname, news_state.now))
        if len(calls) <= 2:
            raise HTTPError(request.full_url, 503, "Unavailable", {"Retry-After": "2"}, None)
        return io.BytesIO(b"<rss><channel/></rss>")

    with patch("tools.urlopen", side_effect=respond):
        assert fetch_company_intel("ExampleCorp", mode="live") == []

    assert calls == [("api.gdeltproject.org", 0), ("api.gdeltproject.org", 5), ("news.google.com", 5)]


@pytest.mark.parametrize("retry_after", [None, "120", "http-date"])
def test_gdelt_cooldown_is_shared_and_falls_back_to_rss(retry_after, caplog, news_state):
    if retry_after == "http-date":
        retry_after = format_datetime(news_state.utc_now + timedelta(minutes=2), usegmt=True)
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    with patch("tools.urlopen", side_effect=[
        HTTPError(tools.NEWS_ENDPOINT, 429, "Too Many Requests", headers, None),
        rss_response(), io.BytesIO(b"<rss><channel/></rss>"),
    ]) as get:
        assert fetch_company_intel("Shopee")[0]["provider"] == "Google News RSS"
        assert fetch_company_intel("Grab")[0]["status"] == "source_snapshot"

    hosts = [urlsplit(call.args[0].full_url).hostname for call in get.call_args_list]
    assert hosts == ["api.gdeltproject.org", "news.google.com", "news.google.com"]
    assert "GDELT HTTP 429 (Too Many Requests)" in caplog.text
    if retry_after is not None:
        assert retry_after in caplog.text


def test_network_reason_and_bad_rss_are_logged_before_snapshot(caplog):
    with patch("tools.urlopen", side_effect=[
        URLError("DNS lookup failed"), URLError("DNS lookup failed"), io.BytesIO(b"<rss><broken"),
    ]) as get:
        results = fetch_company_intel("PETRONAS")

    assert get.call_count == 3
    assert results and all(item["status"] == "source_snapshot" and not item["is_live"] for item in results)
    assert "GDELT URLError: DNS lookup failed" in caplog.text
    assert "Google News RSS invalid feed" in caplog.text
