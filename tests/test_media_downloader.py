from email.message import Message

from media_combiner.downloader import filename_from_url, resolve_destination


def test_filename_from_url_decodes_path():
    assert filename_from_url("https://cdn.example.test/a%20b/file.webp?x=1") == "file.webp"


def test_resolve_destination_uses_directory_or_file(tmp_path):
    headers = Message()

    assert resolve_destination(tmp_path / "raw", "https://x.test/pic.jpg", headers) == (
        tmp_path / "raw" / "pic.jpg"
    )
    assert resolve_destination(tmp_path / "pic.bin", "https://x.test/pic.jpg", headers) == (
        tmp_path / "pic.bin"
    )
