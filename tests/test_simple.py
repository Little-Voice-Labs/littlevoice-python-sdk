"""The simple surface: audio from a path, URL or bytes; positional calls; plain score option
names (and their old aliases); and the bundled samples."""

from __future__ import annotations

import hashlib
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import httpx
import pytest

import littlevoice
from littlevoice import APIConnectionError, APIError, AsyncLittleVoice, LittleVoice, LittleVoiceError, samples
from littlevoice import _base

from .conftest import SCORE_BODY, MakeAsyncClient, MakeClient, multipart, respond

AUDIO = b"OggS-fake-audio"
REPO = Path(__file__).resolve().parent.parent

SAMPLE_SHA1 = {
    "word": "0317bd6dbc4d525479087f413bc9bf2867beae22",
    "reading": "86f334dcd52f27874260827431e9d3b4c6560b3b",
    "explanation": "021f5dbb97e360f1b0525b98eff273c0a0fcf8f6",
}


# --- a local server that serves audio and answers the API -------------------------------------


class Seen:
    def __init__(self) -> None:
        self.requests: List[Tuple[str, str, Dict[str, str], bytes]] = []
        self.api_status: List[int] = []  # statuses for the next API calls (then 200)
        self.lock = threading.Lock()

    def of(self, method: str) -> List[Tuple[str, str, Dict[str, str], bytes]]:
        return [r for r in self.requests if r[0] == method]


class Server:
    def __init__(self, seen: Seen, port: int) -> None:
        self.seen = seen
        self.url = f"http://127.0.0.1:{port}"


@pytest.fixture
def server() -> Iterator[Server]:
    seen = Seen()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def _record(self, body: bytes = b"") -> None:
            with seen.lock:
                seen.requests.append((self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, body))

        def _send(self, status: int, body: bytes, headers: Optional[Dict[str, str]] = None) -> None:
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            if "Content-Length" not in (headers or {}):
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self) -> None:  # noqa: N802
            self._record()
            path = self.path.split("?")[0]
            if path.startswith("/clips/"):
                self._send(200, AUDIO, {"Content-Type": "audio/ogg"})
            elif path == "/redirect":
                self._send(302, b"", {"Location": "/clips/moved.ogg"})
            elif path == "/missing.ogg":
                self._send(404, b"not here")
            elif path == "/huge.ogg":
                self._send(200, b"x" * 10, {"Content-Length": str(60 * 1024 * 1024)})
            elif path == "/stream.ogg":
                # no Content-Length: chunked, so only the running count can catch the size
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                try:
                    for _ in range(20):
                        chunk = b"y" * 1024
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                    self.wfile.write(b"0\r\n\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self._send(404, b"")

        def do_POST(self) -> None:  # noqa: N802
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self._record(body)
            with seen.lock:
                status = seen.api_status.pop(0) if seen.api_status else 200
            if status != 200:
                err = {"error": {"code": "model_not_loaded", "message": "loading"}}
                self._send(status, json.dumps(err).encode(), {"Content-Type": "application/json"})
                return
            self._send(200, json.dumps(SCORE_BODY).encode(), {"Content-Type": "application/json"})

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield Server(seen, httpd.server_address[1])
    finally:
        httpd.shutdown()
        httpd.server_close()


def uploaded(seen: Seen) -> Tuple[Optional[str], bytes]:
    """(filename, content) of the audio part of the last API POST."""
    _, _, headers, body = seen.of("POST")[-1]
    req = httpx.Request("POST", "http://x", headers={"content-type": headers["content-type"]}, content=body)
    req.read()
    name, content, _ = multipart(req)["audio"]
    return name, content


# --- URL audio --------------------------------------------------------------------------------


def test_url_audio_is_downloaded_without_the_api_key(server: Server) -> None:
    with LittleVoice(api_key="lv_test_secret", base_url=server.url) as lv:
        lv.score(f"{server.url}/clips/ship%20red.ogg?sig=abc#frag", "ship")
    gets, posts = server.seen.of("GET"), server.seen.of("POST")
    assert len(gets) == 1 and len(posts) == 1
    get_headers = gets[0][2]
    assert "authorization" not in get_headers
    assert "littlevoice" not in get_headers.get("user-agent", "")
    assert not any(k.startswith("x-littlevoice") for k in get_headers)
    assert posts[0][2]["authorization"] == "Bearer lv_test_secret"
    assert uploaded(server.seen) == ("ship red.ogg", AUDIO)


def test_url_audio_skips_the_http_clients_own_auth_and_headers(server: Server) -> None:
    http = httpx.Client(headers={"Authorization": "Bearer from-client", "X-Extra": "1"}, auth=("u", "p"))
    with LittleVoice(api_key="lv_test_secret", base_url=server.url, http_client=http) as lv:
        lv.score(httpx.URL(f"{server.url}/clips/a.ogg"), "ship")
    http.close()
    get_headers = server.seen.of("GET")[0][2]
    assert "authorization" not in get_headers and "x-extra" not in get_headers


def test_url_follows_redirects(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        lv.score(server.url + "/redirect", "ship")
    assert [r[1] for r in server.seen.of("GET")] == ["/redirect", "/clips/moved.ogg"]
    # named after the URL that was given (its last path segment)
    assert uploaded(server.seen) == ("redirect", AUDIO)


def test_url_scheme_is_case_insensitive_and_filename_wins(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        lv.score("HTTP" + server.url[4:] + "/clips/x.ogg", "ship", filename="mine.webm")
    assert uploaded(server.seen) == ("mine.webm", AUDIO)


def test_url_without_a_last_segment_is_named_audio(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        with pytest.raises(LittleVoiceError):
            lv.score(server.url + "/", "ship")  # 404 from the test server
    assert _base.url_filename("https://h.example/") == "audio"
    assert _base.url_filename("https://h.example") == "audio"
    assert _base.url_filename("https://h.example/a/b.wav?x=1#y") == "b.wav"


def test_url_404_raises_the_base_error_and_sends_nothing(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        with pytest.raises(LittleVoiceError) as info:
            lv.phonemes(f"{server.url}/missing.ogg")
    assert not isinstance(info.value, APIError)
    assert str(info.value) == f"Could not download audio from {server.url}/missing.ogg: HTTP 404"
    assert server.seen.of("POST") == []


def test_download_errors_never_show_the_query_string(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        with pytest.raises(LittleVoiceError) as info:
            lv.score(f"{server.url}/missing.ogg?X-Amz-Signature=secret#frag", "ship")
    assert str(info.value) == f"Could not download audio from {server.url}/missing.ogg: HTTP 404"
    with LittleVoice(base_url="http://127.0.0.1:9") as lv:
        with pytest.raises(APIConnectionError) as conn:
            lv.score("http://user:pw@127.0.0.1:9/a.ogg?token=secret", "ship")
    assert "secret" not in str(conn.value) and "pw" not in str(conn.value)
    assert str(conn.value).startswith("Could not download audio from http://127.0.0.1:9/a.ogg")
    assert _base.safe_url("https://h.example:8443/a/b.ogg?sig=1#x") == "https://h.example:8443/a/b.ogg"


def test_url_over_50_mb_by_content_length(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        with pytest.raises(LittleVoiceError, match="larger than 50 MB") as info:
            lv.transcribe(f"{server.url}/huge.ogg")
    assert not isinstance(info.value, APIError)
    assert server.seen.of("POST") == []


def test_url_over_the_limit_while_reading(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_base, "MAX_DOWNLOAD_BYTES", 10 * 1024)
    with LittleVoice(base_url=server.url) as lv:
        with pytest.raises(LittleVoiceError, match="Could not download audio"):
            lv.explain(f"{server.url}/stream.ogg")
    assert server.seen.of("POST") == []


def test_url_connection_failure_is_a_connection_error() -> None:
    with LittleVoice(base_url="http://127.0.0.1:9") as lv:
        with pytest.raises(APIConnectionError, match="Could not download audio from http://127.0.0.1:9/a.ogg"):
            lv.score("http://127.0.0.1:9/a.ogg", "ship")


def test_url_is_downloaded_once_and_retries_resend_the_bytes(server: Server) -> None:
    server.seen.api_status = [503]
    with LittleVoice(base_url=server.url, _sleep=lambda s: None) as lv:
        lv.read(f"{server.url}/clips/r.ogg", "The cat.")
    assert len(server.seen.of("GET")) == 1 and len(server.seen.of("POST")) == 2
    assert uploaded(server.seen) == ("r.ogg", AUDIO)


def test_argument_errors_come_before_the_download(server: Server) -> None:
    with LittleVoice(base_url=server.url) as lv:
        with pytest.raises(ValueError):
            lv.score(f"{server.url}/clips/a.ogg", "ship", scores=False, pass_score=60)
        with pytest.raises(ValueError):
            lv.read(f"{server.url}/clips/a.ogg", " ")
    assert server.seen.requests == []


def test_url_download_uses_the_client_timeout(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(httpx.Response(200, content=AUDIO), respond(body=SCORE_BODY), timeout=7.5)
    lv.score("https://files.example/a.ogg", "ship")
    get = rec.requests[0]
    assert get.method == "GET" and str(get.url) == "https://files.example/a.ogg"
    assert get.extensions["timeout"]["read"] == 7.5
    assert "authorization" not in get.headers
    assert multipart(rec.last)["audio"][:2] == ("a.ogg", AUDIO)


def test_url_download_is_not_retried(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(httpx.Response(503, content=b""))
    with pytest.raises(LittleVoiceError, match="HTTP 503"):
        lv.score("https://files.example/a.ogg", "ship")
    assert len(rec.requests) == 1 and sleeps.calls == []


@pytest.mark.anyio
async def test_async_url_audio(server: Server) -> None:
    async with AsyncLittleVoice(api_key="lv_test_secret", base_url=server.url) as lv:
        await lv.score(f"{server.url}/clips/word.ogg", "ship", scores=True)
        with pytest.raises(LittleVoiceError, match="HTTP 404"):
            await lv.read(f"{server.url}/missing.ogg", "The cat.")
        with pytest.raises(LittleVoiceError, match="larger than 50 MB"):
            await lv.phonemes(f"{server.url}/huge.ogg")
    gets = server.seen.of("GET")
    assert len(gets) == 3 and all("authorization" not in g[2] for g in gets)
    assert len(server.seen.of("POST")) == 1
    assert uploaded(server.seen) == ("word.ogg", AUDIO)


@pytest.mark.anyio
async def test_async_url_skips_the_http_clients_auth(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    http = httpx.AsyncClient(headers={"Authorization": "Bearer from-client"})
    monkeypatch.setattr(_base, "MAX_DOWNLOAD_BYTES", 10 * 1024)
    async with AsyncLittleVoice(api_key="lv_test_secret", base_url=server.url, http_client=http) as lv:
        await lv.explain(f"{server.url}/clips/e.ogg")
        with pytest.raises(LittleVoiceError, match="larger than"):
            await lv.transcribe(f"{server.url}/stream.ogg")
    await http.aclose()
    assert all("authorization" not in g[2] for g in server.seen.of("GET"))


# --- path and bytes ---------------------------------------------------------------------------


def test_path_str_pathlike_and_bytes(make_client: MakeClient, tmp_path: Path) -> None:
    clip = tmp_path / "ship.ogg"
    clip.write_bytes(AUDIO)
    lv, rec, _ = make_client(*[respond(body=SCORE_BODY) for _ in range(4)])
    lv.score(str(clip), "ship")
    assert multipart(rec.last)["audio"][:2] == ("ship.ogg", AUDIO)
    lv.score(clip, "ship")
    assert multipart(rec.last)["audio"][:2] == ("ship.ogg", AUDIO)
    lv.score(AUDIO, "ship")
    assert multipart(rec.last)["audio"][:2] == ("audio", AUDIO)
    lv.score(bytearray(AUDIO), "ship", filename="b.ogg")
    assert multipart(rec.last)["audio"][:2] == ("b.ogg", AUDIO)
    assert len(rec.requests) == 4  # no download for a path or bytes


# --- positional calls and plain option names --------------------------------------------------


def test_positional_score_and_read(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY), respond(body=SCORE_BODY))
    lv.score(AUDIO, "ship")
    assert multipart(rec.last)["text"][1] == b"ship"
    lv.read(AUDIO, "The cat sat.")
    assert str(rec.last.url).endswith("/v1/read") and multipart(rec.last)["passage"][1] == b"The cat sat."


@pytest.mark.anyio
async def test_async_positional_score_and_read(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(respond(body=SCORE_BODY), respond(body=SCORE_BODY))
    async with lv:
        await lv.score(AUDIO, "ship", scores=True, pass_score=60, allowed_errors=1)
        assert {k: v[1] for k, v in multipart(rec.last).items() if k != "audio"} == {
            "text": b"ship",
            "mode": b"gop",
            "gop_threshold": b"60",
            "tolerance": b"1",
        }
        await lv.read(AUDIO, "The cat sat.")
        assert multipart(rec.last)["passage"][1] == b"The cat sat."


def fields(rec: Any) -> Dict[str, bytes]:
    return {k: v[1] for k, v in multipart(rec.last).items() if k not in ("audio", "text")}


@pytest.mark.parametrize(
    "kwargs, wire",
    [
        ({"scores": True}, {"mode": b"gop"}),
        ({"scores": False}, {"mode": b"match"}),
        ({"pass_score": 70}, {"mode": b"gop", "gop_threshold": b"70"}),
        ({"scores": True, "pass_score": 70.5}, {"mode": b"gop", "gop_threshold": b"70.5"}),
        ({"allowed_errors": 2}, {"tolerance": b"2"}),
        ({"allowed_errors": 0}, {"tolerance": b"0"}),
        # old names still work, unchanged on the wire
        ({"mode": "gop", "gop_threshold": 40}, {"mode": b"gop", "gop_threshold": b"40"}),
        ({"mode": "match", "tolerance": 1}, {"mode": b"match", "tolerance": b"1"}),
        ({"gop_threshold": 40}, {"gop_threshold": b"40"}),
        # new name and old alias together are fine when they agree
        ({"scores": True, "mode": "gop"}, {"mode": b"gop"}),
        ({"scores": False, "mode": "match"}, {"mode": b"match"}),
        ({"pass_score": 60, "gop_threshold": 60}, {"mode": b"gop", "gop_threshold": b"60"}),
        ({"pass_score": 60, "mode": "gop"}, {"mode": b"gop", "gop_threshold": b"60"}),
        ({"allowed_errors": 1, "tolerance": 1}, {"tolerance": b"1"}),
        ({}, {}),
    ],
)
def test_plain_option_names_on_the_wire(make_client: MakeClient, kwargs: Dict[str, Any], wire: Dict[str, bytes]) -> None:
    lv, rec, _ = make_client(respond(body=SCORE_BODY))
    lv.score(AUDIO, "ship", **kwargs)
    assert fields(rec) == wire


@pytest.mark.parametrize(
    "kwargs, exc",
    [
        ({"scores": True, "mode": "match"}, ValueError),
        ({"scores": False, "mode": "gop"}, ValueError),
        ({"scores": False, "pass_score": 60}, ValueError),
        ({"mode": "match", "pass_score": 60}, ValueError),
        ({"pass_score": 60, "gop_threshold": 50}, ValueError),
        ({"allowed_errors": 1, "tolerance": 2}, ValueError),
        ({"pass_score": 0}, ValueError),
        ({"pass_score": 101}, ValueError),
        ({"pass_score": "50"}, TypeError),
        ({"allowed_errors": -1}, ValueError),
        ({"allowed_errors": 1.5}, TypeError),
        ({"scores": "yes"}, TypeError),
    ],
)
def test_plain_option_errors(make_client: MakeClient, kwargs: Dict[str, Any], exc: type) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(exc):
        lv.score(AUDIO, "ship", **kwargs)
    assert rec.requests == []


# --- bundled samples --------------------------------------------------------------------------


def test_samples_are_the_right_bytes() -> None:
    assert littlevoice.samples is samples
    for name, sample in (("word", samples.word), ("reading", samples.reading), ("explanation", samples.explanation)):
        assert hashlib.sha1(sample.audio).hexdigest() == SAMPLE_SHA1[name]
        assert sample.audio[:4] == b"OggS" and sample.filename == f"{name}.ogg"
    assert samples.word.text == "ship red"
    assert samples.reading.passage == (
        "The cat sat on the mat. It was a sunny day, so the cat went to sleep in the sun."
    )
    assert samples.explanation.prompt == "How did you solve 23 + 18?"
    assert list(samples.explanation.key_terms) == ["tens", "regroup", "because"]
    with pytest.raises(AttributeError):
        samples.word.text = "x"  # type: ignore[misc]


def test_samples_as_one_line_calls(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(*[respond(body=SCORE_BODY) for _ in range(3)])
    lv.score(samples.word.audio, samples.word.text, scores=True, filename=samples.word.filename)
    assert multipart(rec.last)["audio"][:2] == ("word.ogg", samples.word.audio)
    lv.read(samples.reading.audio, samples.reading.passage)
    lv.explain(samples.explanation.audio, prompt=samples.explanation.prompt, key_terms=samples.explanation.key_terms)
    assert multipart(rec.last)["key_terms"][1] == b'["tens", "regroup", "because"]'


def test_samples_are_in_the_built_wheel(tmp_path: Path) -> None:
    builders = pytest.importorskip("hatchling.builders.wheel")
    wheel = builders.WheelBuilder(str(REPO))
    built = list(wheel.build(directory=str(tmp_path), versions=["standard"]))
    with zipfile.ZipFile(built[0]) as zf:
        names = set(zf.namelist())
        for name in SAMPLE_SHA1:
            data = zf.read(f"littlevoice/samples/{name}.ogg")
            assert hashlib.sha1(data).hexdigest() == SAMPLE_SHA1[name]
    assert "littlevoice/samples/__init__.py" in names
