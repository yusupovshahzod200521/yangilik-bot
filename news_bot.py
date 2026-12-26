import argparse
import json
import logging
import os
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

TELEGRAM_API_URL = "https://api.telegram.org"
MAX_TELEGRAM_MESSAGE_LENGTH = 4000
MAX_TITLE_LENGTH = 200
USER_AGENT = "YangilikBot/1.0"


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    limit: int


@dataclass(frozen=True)
class NewsItem:
    source: str
    title: str
    link: str


FEEDS = (
    Feed(
        name="O‘zbekiston",
        url="https://news.google.com/rss?hl=uz&gl=UZ&ceid=UZ:uz",
        limit=3,
    ),
    Feed(
        name="Jahon",
        url="https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
        limit=2,
    ),
)


def fetch_bytes(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=20) as response:
        return response.read()


def parse_rss(payload: bytes, source: str) -> list[NewsItem]:
    root = ET.fromstring(payload)
    items = []
    for element in root.findall("./channel/item"):
        title = " ".join((element.findtext("title") or "").split())
        link = (element.findtext("link") or element.findtext("guid") or "").strip()
        if title and link:
            items.append(NewsItem(source=source, title=title, link=link))
    return items


def collect_news(
    feeds: Sequence[Feed],
    sent_links: set[str],
    fetcher: Callable[[str], bytes] | None = None,
) -> list[NewsItem]:
    fetcher = fetcher or fetch_bytes
    seen = set(sent_links)
    selected = []
    for feed in feeds:
        try:
            candidates = parse_rss(fetcher(feed.url), feed.name)
        except (OSError, ET.ParseError) as error:
            logging.warning("Could not read %s feed: %s", feed.name, error)
            continue
        count = 0
        for item in candidates:
            if item.link in seen:
                continue
            selected.append(item)
            seen.add(item.link)
            count += 1
            if count >= feed.limit:
                break
    return selected


def render_message(items: Sequence[NewsItem]) -> str:
    groups = {}
    for item in items:
        groups.setdefault(item.source, []).append(item)
    sections = ["📰 Yangiliklar"]
    for source, source_items in groups.items():
        lines = [source]
        for index, item in enumerate(source_items, start=1):
            title = item.title
            if len(title) > MAX_TITLE_LENGTH:
                title = title[: MAX_TITLE_LENGTH - 3] + "..."
            lines.append(f"{index}. {title}\n{item.link}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def build_message(items: Sequence[NewsItem]) -> tuple[str, list[NewsItem]]:
    selected = []
    for item in items:
        candidate = selected + [item]
        if len(render_message(candidate)) <= MAX_TELEGRAM_MESSAGE_LENGTH:
            selected = candidate
    if not selected:
        return "", []
    return render_message(selected), selected


def load_sent_links(path: Path) -> set[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, json.JSONDecodeError) as error:
        logging.warning("Could not read state file %s: %s", path, error)
        return set()
    if not isinstance(data, list):
        return set()
    return {item for item in data if isinstance(item, str)}


def save_sent_links(path: Path, links: set[str]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(sorted(links), ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    url = f"{TELEGRAM_API_URL}/bot{token}/sendMessage"
    payload = json.dumps(
        {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    ).encode("utf-8")
    request = Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RuntimeError(f"Telegram API returned HTTP {error.code}") from None
    except (URLError, OSError):
        raise RuntimeError("Could not connect to Telegram API") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("Telegram API returned invalid JSON") from None
    if not isinstance(result, dict) or not result.get("ok"):
        raise RuntimeError("Telegram API rejected the message")


def run_once(
    token: str,
    chat_id: str,
    state_path: Path,
    feeds: Sequence[Feed] = FEEDS,
    fetcher: Callable[[str], bytes] | None = None,
    sender: Callable[[str, str, str], None] | None = None,
) -> int:
    sender = sender or send_telegram_message
    sent_links = load_sent_links(state_path)
    items = collect_news(feeds, sent_links, fetcher)
    message, selected = build_message(items)
    if not message:
        logging.info("No new news items")
        return 0
    sender(token, chat_id, message)
    save_sent_links(state_path, sent_links | {item.link for item in selected})
    logging.info("Sent %d news items", len(selected))
    return len(selected)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RSS news to Telegram bot")
    parser.add_argument("--once", action="store_true", help="Run one news delivery")
    parser.add_argument(
        "--interval",
        type=int,
        default=7200,
        help="Seconds between runs when not using --once",
    )
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be greater than zero")
    return args


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    args = parse_args()
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
    state_path = Path(os.environ.get("NEWS_BOT_STATE_FILE", ".news_bot_state.json"))
    if args.once:
        try:
            run_once(token, chat_id, state_path)
        except Exception as error:
            logging.error("News run failed: %s", error)
            raise SystemExit(1) from None
        return
    while True:
        try:
            run_once(token, chat_id, state_path)
        except Exception as error:
            logging.error("News run failed: %s", error)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
