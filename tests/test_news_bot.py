import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from xml.sax.saxutils import escape

from news_bot import (
    Feed,
    NewsItem,
    build_message,
    collect_news,
    parse_rss,
    run_once,
    send_telegram_message,
)


def rss_xml(items):
    elements = "".join(
        f"<item><title>{escape(title)}</title><link>{escape(link)}</link></item>"
        for title, link in items
    )
    return f'<?xml version="1.0"?><rss><channel>{elements}</channel></rss>'.encode()


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


class NewsBotTests(unittest.TestCase):
    def test_parse_rss_extracts_items(self):
        payload = rss_xml([("First news", "https://example.com/1")])
        items = parse_rss(payload, "Test")
        self.assertEqual(
            items,
            [NewsItem(source="Test", title="First news", link="https://example.com/1")],
        )

    def test_collect_news_skips_sent_and_duplicate_links(self):
        feeds = (Feed("A", "https://feed-a", 1), Feed("B", "https://feed-b", 1))
        payloads = {
            "https://feed-a": rss_xml(
                [("Old", "https://example.com/old"), ("New", "https://example.com/new")]
            ),
            "https://feed-b": rss_xml(
                [("Duplicate", "https://example.com/new"), ("Other", "https://example.com/other")]
            ),
        }
        items = collect_news(
            feeds,
            {"https://example.com/old"},
            fetcher=lambda url: payloads[url],
        )
        self.assertEqual(
            [item.link for item in items],
            ["https://example.com/new", "https://example.com/other"],
        )

    def test_collect_news_continues_after_feed_error(self):
        feeds = (Feed("A", "https://feed-a", 1), Feed("B", "https://feed-b", 1))

        def fetcher(url):
            if url == "https://feed-a":
                raise URLError("failed")
            return rss_xml([("Other", "https://example.com/other")])

        with self.assertLogs(level="WARNING"):
            items = collect_news(feeds, set(), fetcher=fetcher)
        self.assertEqual([item.link for item in items], ["https://example.com/other"])

    def test_build_message_respects_telegram_length_limit(self):
        items = [
            NewsItem("Source", "Title " * 1000, "https://example.com/" + "x" * 5000),
            NewsItem("Source", "Short", "https://example.com/short"),
        ]
        message, selected = build_message(items)
        self.assertLessEqual(len(message), 4000)
        self.assertEqual(selected, [items[1]])
        self.assertIn("Short", message)

    def test_run_once_sends_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            feed = Feed("Test", "https://feed", 1)
            payload = rss_xml([("First", "https://example.com/1")])
            messages = []

            def sender(token, chat_id, text):
                messages.append((token, chat_id, text))

            count = run_once(
                "token",
                "chat",
                state_path,
                feeds=(feed,),
                fetcher=lambda url: payload,
                sender=sender,
            )
            second_count = run_once(
                "token",
                "chat",
                state_path,
                feeds=(feed,),
                fetcher=lambda url: payload,
                sender=sender,
            )
            self.assertEqual(count, 1)
            self.assertEqual(second_count, 0)
            self.assertEqual(len(messages), 1)
            self.assertEqual(json.loads(state_path.read_text()), ["https://example.com/1"])

    def test_run_once_does_not_save_state_when_sender_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            feed = Feed("Test", "https://feed", 1)
            payload = rss_xml([("First", "https://example.com/1")])

            def sender(token, chat_id, text):
                raise RuntimeError("failed")

            with self.assertRaises(RuntimeError):
                run_once(
                    "token",
                    "chat",
                    state_path,
                    feeds=(feed,),
                    fetcher=lambda url: payload,
                    sender=sender,
                )
            self.assertFalse(state_path.exists())

    def test_send_telegram_message_uses_send_message_payload(self):
        with patch("news_bot.urlopen", return_value=FakeResponse(b'{"ok": true}')) as mocked:
            send_telegram_message("secret-token", "chat", "hello")
        request = mocked.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://api.telegram.org/botsecret-token/sendMessage",
        )
        payload = json.loads(request.data)
        self.assertEqual(payload["chat_id"], "chat")
        self.assertEqual(payload["text"], "hello")
        self.assertTrue(payload["disable_web_page_preview"])

    def test_telegram_error_does_not_expose_token(self):
        error = HTTPError(
            "https://api.telegram.org/botsecret-token/sendMessage",
            401,
            "Unauthorized",
            None,
            None,
        )
        with patch("news_bot.urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as context:
                send_telegram_message("secret-token", "chat", "hello")
        self.assertNotIn("secret-token", str(context.exception))


if __name__ == "__main__":
    unittest.main()
