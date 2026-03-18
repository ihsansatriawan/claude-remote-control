import pytest

from src.utils.messaging import split_message, format_output, OutputType


class TestSplitMessage:
    def test_short_message_no_split(self):
        chunks = split_message("hello world", max_size=4096)
        assert chunks == ["hello world"]

    def test_splits_at_newline(self):
        msg = "line1\n" * 1000  # ~6000 chars
        chunks = split_message(msg, max_size=100)
        for chunk in chunks:
            assert len(chunk) <= 100
        assert "".join(c.rstrip() for c in chunks).replace("\n", "") == "line1" * 1000

    def test_splits_at_space_when_no_newline(self):
        msg = "word " * 1000  # ~5000 chars
        chunks = split_message(msg, max_size=100)
        for chunk in chunks:
            assert len(chunk) <= 100

    def test_hard_cut_when_no_boundary(self):
        msg = "a" * 200
        chunks = split_message(msg, max_size=100)
        assert len(chunks) == 2
        assert chunks[0] == "a" * 100
        assert chunks[1] == "a" * 100

    def test_labels_chunks(self):
        msg = "line\n" * 2000
        chunks = split_message(msg, max_size=100, label=True)
        assert chunks[0].startswith("[1/")
        assert chunks[-1].startswith(f"[{len(chunks)}/")


class TestFormatOutput:
    def test_format_success(self):
        result = format_output("done", OutputType.SUCCESS)
        assert result.startswith("\u2705")

    def test_format_error(self):
        result = format_output("fail", OutputType.ERROR)
        assert result.startswith("\u274c")

    def test_format_code_wraps_in_block(self):
        result = format_output("print(1)", OutputType.CODE)
        assert "```" in result
