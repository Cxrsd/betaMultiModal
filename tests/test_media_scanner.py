from media_combiner.scanner import parse_srcset, scan_html


def test_parse_srcset_urls():
    assert parse_srcset("a.jpg 1x, b.webp 2x") == ["a.jpg", "b.webp"]


def test_scan_html_extracts_common_media_links():
    html = """
    <html>
      <head>
        <meta property="og:image" content="/cover.jpg">
        <link rel="preload" href="https://cdn.example.test/song.opus">
      </head>
      <body>
        <img srcset="/small.webp 1x, /large.webp 2x">
        <video poster="/poster.png"><source src="/movie.mp4"></video>
        <div style="background-image: url('/bg.avif')"></div>
        <script>{"url":"https:\\/\\/cdn.example.test\\/raw.m4a"}</script>
      </body>
    </html>
    """

    candidates = scan_html(html, base_url="https://example.test/page")
    urls = {candidate.url: candidate.kind for candidate in candidates}

    assert urls["https://example.test/cover.jpg"] == "image"
    assert urls["https://cdn.example.test/song.opus"] == "audio"
    assert urls["https://example.test/large.webp"] == "image"
    assert urls["https://example.test/movie.mp4"] == "video"
    assert urls["https://example.test/bg.avif"] == "image"
    assert urls["https://cdn.example.test/raw.m4a"] == "audio"
