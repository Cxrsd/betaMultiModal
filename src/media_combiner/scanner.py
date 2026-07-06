from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from .models import MediaCandidate

MEDIA_EXTENSIONS = {
    ".avif": "image",
    ".gif": "image",
    ".jpeg": "image",
    ".jpg": "image",
    ".png": "image",
    ".svg": "image",
    ".webp": "image",
    ".aac": "audio",
    ".flac": "audio",
    ".m3u8": "playlist",
    ".m4a": "audio",
    ".mp3": "audio",
    ".oga": "audio",
    ".ogg": "audio",
    ".opus": "audio",
    ".wav": "audio",
    ".m4v": "video",
    ".mov": "video",
    ".mp4": "video",
    ".mpeg": "video",
    ".mpg": "video",
    ".webm": "video",
}

URL_IN_STYLE_RE = re.compile(r"url\((?P<quote>['\"]?)(?P<url>.*?)(?P=quote)\)")
URL_LITERAL_RE = re.compile(
    r"https?:\\?/\\?/[^'\"<>\s)]+|https?://[^'\"<>\s)]+",
    re.IGNORECASE,
)


def scan_html(html_text: str, *, base_url: str | None = None) -> list[MediaCandidate]:
    parser = _MediaHTMLParser(base_url=base_url)
    parser.feed(html_text)
    parser.close()

    literal_text = html.unescape(html_text).replace("\\/", "/")
    for match in URL_LITERAL_RE.finditer(literal_text):
        url = _clean_url(match.group(0))
        if _is_usable_url(url):
            parser.add_candidate(
                url,
                kind=classify_url(url),
                source="literal",
            )
    return sorted(parser.candidates.values(), key=lambda item: (item.kind, item.url))


def read_html_source(source: str) -> tuple[str, str | None]:
    path = Path(source)
    if path.exists():
        return path.read_text(encoding="utf-8"), path.resolve().as_uri()
    if source.startswith(("http://", "https://")):
        request = Request(
            source,
            headers={"User-Agent": "media-combiner/0.1"},
        )
        with urlopen(request, timeout=30) as response:
            content_type = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(content_type, errors="replace"), source
    raise FileNotFoundError(f"HTML source not found: {source}")


def classify_url(url: str, *, tag: str | None = None, attribute: str | None = None) -> str:
    path = urlparse(url).path.casefold()
    suffix = Path(path).suffix
    if suffix in MEDIA_EXTENSIONS:
        return MEDIA_EXTENSIONS[suffix]
    if tag in {"img", "picture"}:
        return "image"
    if tag in {"audio"}:
        return "audio"
    if tag in {"video"}:
        return "video"
    if attribute == "poster":
        return "image"
    return "asset"


def parse_srcset(value: str) -> list[str]:
    urls: list[str] = []
    for part in value.split(","):
        candidate = part.strip().split()
        if candidate:
            urls.append(candidate[0])
    return urls


class _MediaHTMLParser(HTMLParser):
    def __init__(self, *, base_url: str | None) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.candidates: dict[tuple[str, str, str], MediaCandidate] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.casefold(): value or "" for name, value in attrs}
        for attribute in ("src", "href", "poster"):
            if attributes.get(attribute):
                self._add_from_attribute(tag, attribute, attributes[attribute])
        for attribute in ("srcset", "imagesrcset"):
            if attributes.get(attribute):
                for url in parse_srcset(attributes[attribute]):
                    self._add_from_attribute(tag, attribute, url)
        if tag == "meta" and attributes.get("content"):
            name = attributes.get("property") or attributes.get("name") or ""
            if any(marker in name.casefold() for marker in ("image", "video", "audio")):
                self._add_from_attribute(tag, "content", attributes["content"])
        if attributes.get("style"):
            for match in URL_IN_STYLE_RE.finditer(attributes["style"]):
                self._add_from_attribute(tag, "style", match.group("url"))

    def _add_from_attribute(self, tag: str, attribute: str, value: str) -> None:
        url = _normalize_url(value, self.base_url)
        if not _is_usable_url(url):
            return
        self.add_candidate(
            url,
            kind=classify_url(url, tag=tag, attribute=attribute),
            source="html",
            tag=tag,
            attribute=attribute,
        )

    def add_candidate(
        self,
        url: str,
        *,
        kind: str,
        source: str,
        tag: str | None = None,
        attribute: str | None = None,
    ) -> None:
        key = (url, kind)
        self.candidates.setdefault(
            key,
            MediaCandidate(
                url=url,
                kind=kind,
                source=source,
                tag=tag,
                attribute=attribute,
            ),
        )


def _normalize_url(value: str, base_url: str | None) -> str:
    return _clean_url(urljoin(base_url or "", html.unescape(value).replace("\\/", "/")))


def _clean_url(value: str) -> str:
    return value.strip().strip("'\"")


def _is_usable_url(url: str) -> bool:
    if not url:
        return False
    scheme = urlparse(url).scheme.casefold()
    return scheme in {"http", "https", "file"}
