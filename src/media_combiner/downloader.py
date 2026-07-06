from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.message import Message
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class DownloadRecord:
    url: str
    path: str
    sha256: str
    size: int
    status: int | None
    content_type: str | None
    created_at: str


def download_url(url: str, output: Path, *, referer: str | None = None) -> DownloadRecord:
    headers = {"User-Agent": "media-combiner/0.1"}
    if referer:
        headers["Referer"] = referer
    request = Request(url, headers=headers)
    with urlopen(request, timeout=60) as response:
        data = response.read()
        status = getattr(response, "status", None)
        content_type = response.headers.get("Content-Type")
        destination = resolve_destination(output, url, response.headers)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)

    digest = hashlib.sha256(data).hexdigest()
    record = DownloadRecord(
        url=url,
        path=str(destination.resolve()),
        sha256=digest,
        size=len(data),
        status=status,
        content_type=content_type,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    write_manifest(destination.parent / "manifest.json", record)
    return record


def resolve_destination(output: Path, url: str, headers: Message) -> Path:
    if output.suffix:
        return output
    filename = filename_from_headers(headers) or filename_from_url(url)
    return output / filename


def filename_from_headers(headers: Message) -> str | None:
    value = headers.get("Content-Disposition")
    if not value:
        return None
    marker = "filename="
    if marker not in value:
        return None
    filename = value.split(marker, 1)[1].strip().strip('"')
    return Path(filename).name or None


def filename_from_url(url: str) -> str:
    path = unquote(urlparse(url).path)
    name = Path(path).name
    if name:
        return name
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return f"download-{digest}.bin"


def write_manifest(path: Path, record: DownloadRecord) -> None:
    if path.exists():
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {"version": 1, "downloads": []}
    else:
        manifest = {"version": 1, "downloads": []}
    manifest.setdefault("downloads", []).append(asdict(record))
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
