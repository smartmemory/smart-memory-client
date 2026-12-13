"""AUDIT-LOG-FU-CLIENT-1 F2: an opened export response is closed whatever happens to the lines."""

import warnings
from pathlib import Path

import httpx
import pytest

from smartmemory_client.audit_log import _drain_lines, _write_lines


class _Stream(httpx.SyncByteStream):
    def __iter__(self):
        yield b'{"a":1}\n{"a":2}\n'


def _response():
    return httpx.Response(200, stream=_Stream())


def test_failed_destination_closes_response(tmp_path: Path):
    response = _response()
    lines = _drain_lines(response)
    with pytest.raises(FileNotFoundError):
        _write_lines(lines, tmp_path / "missing-parent" / "audit.jsonl")
    lines.close()
    assert response.is_closed


def test_close_unstarted_stream_closes_response():
    response = _response()
    _drain_lines(response).close()
    assert response.is_closed


def test_dropped_unstarted_stream_closes_response():
    response = _response()
    stream = _drain_lines(response)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        del stream
    assert response.is_closed


def test_break_early_then_close():
    response = _response()
    stream = _drain_lines(response)
    first = next(stream)
    stream.close()
    assert response.is_closed and first == '{"a":1}'


def test_full_iteration_yields_all_lines_and_closes():
    response = _response()
    assert list(_drain_lines(response)) == ['{"a":1}', '{"a":2}']
    assert response.is_closed
