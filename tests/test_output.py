from songscribe.output import _to_srt, format_clock
from songscribe.transcription import TranscriptSegment


def test_formats_timestamps():
    assert format_clock(65.9) == "01:05"
    result = _to_srt(
        [TranscriptSegment(1.25, 62.003, "line", confidence=0.8)]
    )
    assert "00:00:01,250 --> 00:01:02,003" in result
