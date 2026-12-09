"""Offline tests for api_explorer.

No test touches the internet. An autouse fixture mounts a fake transport on every
session the program builds, so each HTTP exchange is answered from a canned reply and
any request without one fails the test. The retry tests use a local HTTP server.
"""

# cspell:words Leanne Ervin Bauch Bret Antonette Shanna Yesenia Clementine
# cspell:words bulbasaur ivysaur raichu magnemite magneton voltorb generationtime

from __future__ import annotations

import io
import json
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TypeAlias
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import requests
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

import api_explorer
from api_explorer import SHAPE_ERRORS, ApiClient, Explorer

# Captured at import, before the autouse fixture below replaces it for each test.
REAL_BUILD_SESSION = api_explorer.build_session

JSON_CONTENT_TYPE = "application/json; charset=utf-8"
NO_DETAILS = "the server returned no error details"
EXAMPLE = "https://api.example.test"
JSONPLACEHOLDER = "https://jsonplaceholder.typicode.com"
POKEAPI = "https://pokeapi.co/api/v2"
GEOCODING = "https://geocoding-api.open-meteo.com/v1"
FORECAST = "https://api.open-meteo.com/v1/forecast"


# --------------------------------------------------------------------------- fakes


@dataclass(frozen=True)
class Reply:
    """A canned HTTP response: JSON `body`, or raw `text`, or no body at all."""

    status: int = HTTPStatus.OK
    body: Any = None
    text: str | None = None
    headers: dict[str, str] = field(default_factory=dict)

    def build(self, request: requests.PreparedRequest) -> requests.Response:
        if self.text is not None:
            content, content_type = self.text.encode(), "text/html; charset=utf-8"
        elif self.body is not None:
            content, content_type = json.dumps(self.body).encode(), JSON_CONTENT_TYPE
        else:
            content, content_type = b"", None
        response = requests.Response()
        response.status_code = self.status
        response.reason = HTTPStatus(self.status).phrase
        response.url = request.url or ""
        response.request = request
        response.encoding = "utf-8"
        response.raw = io.BytesIO(content)
        defaults = {"Content-Type": content_type} if content_type else {}
        response.headers = CaseInsensitiveDict({**defaults, **self.headers})
        return response


# A route answers with a Reply, or raises (a requests error, or KeyboardInterrupt).
Route: TypeAlias = Reply | BaseException


@dataclass(frozen=True)
class Sent:
    request: requests.PreparedRequest
    timeout: object

    @property
    def target(self) -> str:
        return f"{self.request.method} {self.request.url}"


class FakeTransport(BaseAdapter):
    """Answers requests from `routes`, keyed by "METHOD scheme://host/path"."""

    def __init__(self) -> None:
        super().__init__()
        self.routes: dict[str, Route] = {}
        self.sent: list[Sent] = []
        self.closed = False

    def send(
        self,
        request: requests.PreparedRequest,
        stream: bool = False,
        timeout: object = None,
        verify: object = True,
        cert: object = None,
        proxies: object = None,
    ) -> requests.Response:
        del stream, verify, cert, proxies  # part of the adapter contract; unused here
        self.sent.append(Sent(request, timeout))
        url = urlsplit(request.url or "")
        key = f"{request.method} {url.scheme}://{url.netloc}{url.path}"
        if key not in self.routes:
            pytest.fail(f"unexpected request: {key}")
        route = self.routes[key]
        if isinstance(route, BaseException):
            raise route
        return route.build(request)

    def close(self) -> None:
        self.closed = True

    @property
    def targets(self) -> list[str]:
        return [sent.target for sent in self.sent]


@pytest.fixture(autouse=True)
def transport(monkeypatch: pytest.MonkeyPatch) -> FakeTransport:
    """Route every session the program builds through a fresh FakeTransport."""
    fake = FakeTransport()

    def build_offline_session() -> requests.Session:
        session = REAL_BUILD_SESSION()
        session.mount("https://", fake)
        session.mount("http://", fake)
        return session

    monkeypatch.setattr(api_explorer, "build_session", build_offline_session)
    return fake


@pytest.fixture
def client() -> Iterator[ApiClient]:
    with ApiClient() as api:
        yield api


@pytest.fixture
def out() -> io.StringIO:
    return io.StringIO()


@pytest.fixture
def explorer(client: ApiClient, out: io.StringIO) -> Explorer:
    return Explorer(client, out=out)


def printed(out: io.StringIO) -> list[str]:
    return out.getvalue().splitlines()


def never_called(_: Any) -> str:
    pytest.fail("the summarizer must not run for a failed call")


# ------------------------------------------------------------------ real payloads
# Trimmed copies of what the three APIs actually return.

USERS = [
    {
        "id": 1,
        "name": "Leanne Graham",
        "username": "Bret",
        "email": "Sincere@april.biz",
    },
    {
        "id": 2,
        "name": "Ervin Howell",
        "username": "Antonette",
        "email": "Shanna@melissa.tv",
    },
    {
        "id": 3,
        "name": "Clementine Bauch",
        "username": "Samantha",
        "email": "Nathan@yesenia.net",
    },
]
POSTS_BY_USER_3 = [
    {"userId": 3, "id": 21, "title": "third user, first post", "body": "..."},
    {"userId": 3, "id": 22, "title": "third user, second post", "body": "..."},
]
USER_1_POSTS = [
    {"userId": 1, "id": 1, "title": "first post", "body": "..."},
    {"userId": 1, "id": 2, "title": "second post", "body": "..."},
]
CREATED_POST = {
    "title": "API Explorer",
    "body": "A sample resource",
    "userId": 1,
    "id": 101,
}
POKEMON_PAGE = {
    "count": 1351,
    "next": f"{POKEAPI}/pokemon?offset=2&limit=2",
    "previous": None,
    "results": [
        {"name": "bulbasaur", "url": f"{POKEAPI}/pokemon/1/"},
        {"name": "ivysaur", "url": f"{POKEAPI}/pokemon/2/"},
    ],
}
PIKACHU = {
    "id": 25,
    "name": "pikachu",
    "height": 4,
    "weight": 60,
    "abilities": [
        {"ability": {"name": "static", "url": f"{POKEAPI}/ability/9/"}, "slot": 1},
        {
            "ability": {"name": "lightning-rod", "url": f"{POKEAPI}/ability/31/"},
            "slot": 3,
        },
    ],
    "types": [{"slot": 1, "type": {"name": "electric", "url": f"{POKEAPI}/type/13/"}}],
}
ELECTRIC = {
    "id": 13,
    "name": "electric",
    "pokemon": [
        {"pokemon": {"name": name, "url": f"{POKEAPI}/pokemon/{name}/"}, "slot": 1}
        for name in (
            "pikachu",
            "raichu",
            "magnemite",
            "magneton",
            "voltorb",
            "electrode",
        )
    ],
}
TOKYO = {
    "id": 1850147,
    "name": "Tokyo",
    "latitude": 35.6895,
    "longitude": 139.69171,
    "country": "Japan",
    "timezone": "Asia/Tokyo",
    "population": 9733276,
}
TOKYO_SEARCH = {"results": [TOKYO], "generationtime_ms": 0.6}
TOKYO_WEATHER = {
    "latitude": 35.7,
    "longitude": 139.6875,
    "timezone": "Asia/Tokyo",
    "current_units": {
        "temperature_2m": "°C",
        "wind_speed_10m": "km/h",
        "weather_code": "wmo code",
    },
    "current": {
        "time": "2026-12-08T10:00",
        "temperature_2m": 10.3,
        "wind_speed_10m": 4.0,
        "weather_code": 51,
    },
}


# ------------------------------------------------------------------------ ApiClient


def test_decodes_a_json_body(transport: FakeTransport, client: ApiClient) -> None:
    transport.routes[f"GET {EXAMPLE}/items"] = Reply(body=[{"id": 1}, {"id": 2}])

    result = client.request("GET", f"{EXAMPLE}/items")

    assert result.succeeded
    assert result.data == [{"id": 1}, {"id": 2}]
    assert result.error is None


def test_every_request_asks_for_json_and_carries_a_timeout(
    transport: FakeTransport,
) -> None:
    transport.routes[f"GET {EXAMPLE}/items"] = Reply(body=[])

    with ApiClient(timeout=7) as client:
        client.request("GET", f"{EXAMPLE}/items")

    (sent,) = transport.sent
    assert sent.request.headers["Accept"] == "application/json"
    assert sent.request.headers["User-Agent"].startswith("module4-api-explorer/")
    assert sent.timeout == 7


def test_leaving_the_with_block_closes_the_connections(
    transport: FakeTransport,
) -> None:
    with ApiClient():
        assert not transport.closed
    assert transport.closed


def test_sends_query_parameters_and_a_json_body(
    transport: FakeTransport, client: ApiClient
) -> None:
    transport.routes[f"POST {EXAMPLE}/items"] = Reply(
        HTTPStatus.CREATED, body={"id": 9}
    )

    result = client.request(
        "POST", f"{EXAMPLE}/items", params={"dry_run": 1}, json_body={"name": "pen"}
    )

    (sent,) = transport.sent
    assert parse_qs(urlsplit(sent.request.url or "").query) == {"dry_run": ["1"]}
    assert sent.request.headers["Content-Type"] == "application/json"
    assert json.loads(sent.request.body or b"") == {"name": "pen"}
    assert result.data == {"id": 9}


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(Reply(HTTPStatus.NO_CONTENT), id="204"),
        pytest.param(Reply(HTTPStatus.OK), id="200-empty-body"),
    ],
)
def test_an_empty_success_has_no_data(
    transport: FakeTransport, client: ApiClient, reply: Reply
) -> None:
    transport.routes[f"DELETE {EXAMPLE}/items/1"] = reply

    result = client.request("DELETE", f"{EXAMPLE}/items/1")

    assert result.succeeded
    assert result.data is None
    assert result.error is None


def test_a_success_that_is_not_json_is_reported(
    transport: FakeTransport, client: ApiClient
) -> None:
    transport.routes[f"GET {EXAMPLE}/"] = Reply(
        text="<!DOCTYPE html><title>Home</title>"
    )

    result = client.request("GET", f"{EXAMPLE}/")

    assert result.succeeded
    assert result.data is None
    assert result.error == "The server response was not valid JSON"


def test_error_details_are_flattened_onto_one_short_line(
    transport: FakeTransport, client: ApiClient
) -> None:
    page = "Internal error\n\n    while reading\tthe database " + "x" * 400
    transport.routes[f"GET {EXAMPLE}/items"] = Reply(
        HTTPStatus.INTERNAL_SERVER_ERROR, text=page
    )

    result = client.request("GET", f"{EXAMPLE}/items")

    assert not result.succeeded
    assert result.error is not None
    assert result.error.startswith("Internal error while reading the database xxx")
    assert len(result.error) < 200


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(Reply(HTTPStatus.NOT_FOUND, text=""), id="empty-body"),
        pytest.param(Reply(HTTPStatus.NOT_FOUND, body={}), id="empty-object"),
        pytest.param(Reply(HTTPStatus.NOT_FOUND, body=[]), id="empty-array"),
    ],
)
def test_an_empty_error_body_gets_a_placeholder(
    transport: FakeTransport, client: ApiClient, reply: Reply
) -> None:
    transport.routes[f"GET {EXAMPLE}/items/0"] = reply

    result = client.request("GET", f"{EXAMPLE}/items/0")

    assert result.error == NO_DETAILS


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        # ConnectTimeout is also a ConnectionError, so it pins the handler order.
        pytest.param(
            requests.exceptions.ConnectTimeout("no answer"),
            "Timed out after 15s",
            id="connect-timeout",
        ),
        pytest.param(
            requests.exceptions.ReadTimeout("slow"),
            "Timed out after 15s",
            id="read-timeout",
        ),
        pytest.param(
            requests.exceptions.ConnectionError("refused"),
            "Connection failed: refused",
            id="refused",
        ),
        pytest.param(
            requests.exceptions.TooManyRedirects("loop"),
            "Request failed: loop",
            id="other",
        ),
    ],
)
def test_transport_failures_become_results(
    transport: FakeTransport,
    client: ApiClient,
    failure: requests.RequestException,
    message: str,
) -> None:
    transport.routes[f"GET {EXAMPLE}/items"] = failure

    result = client.request("GET", f"{EXAMPLE}/items")

    assert result.response is None
    assert not result.succeeded
    assert result.error == message


# -------------------------------------------------------------------- retry policy
# These run the real retrying adapter against a server on 127.0.0.1.


@dataclass
class LocalServer:
    """Replies with `statuses` in order (the last one repeats) and logs each method."""

    url: str = ""
    statuses: list[int] = field(default_factory=lambda: [HTTPStatus.OK])
    hits: list[str] = field(default_factory=list)

    def next_status(self) -> int:
        return self.statuses[min(len(self.hits), len(self.statuses)) - 1]


@pytest.fixture
def local_server() -> Iterator[LocalServer]:
    state = LocalServer()

    class Handler(BaseHTTPRequestHandler):
        def _respond(self) -> None:
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            state.hits.append(self.command)
            body = b"{}"
            self.send_response(state.next_status())
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = _respond

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state.url = f"http://127.0.0.1:{server.server_port}/"
    yield state
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture
def retrying_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[ApiClient]:
    """A client using the real retry policy, extended to plain-HTTP local servers."""

    def build_local_session() -> requests.Session:
        session = REAL_BUILD_SESSION()
        session.trust_env = False  # never route loopback traffic through a proxy
        session.mount("http://", session.get_adapter("https://"))
        return session

    monkeypatch.setattr(api_explorer, "build_session", build_local_session)
    with ApiClient(timeout=5) as api:
        yield api


def test_a_get_is_retried_after_a_transient_503(
    local_server: LocalServer, retrying_client: ApiClient
) -> None:
    local_server.statuses = [HTTPStatus.SERVICE_UNAVAILABLE, HTTPStatus.OK]

    result = retrying_client.request("GET", local_server.url)

    assert result.succeeded
    assert local_server.hits == ["GET", "GET"]


def test_a_get_gives_up_after_two_retries(
    local_server: LocalServer, retrying_client: ApiClient
) -> None:
    local_server.statuses = [HTTPStatus.SERVICE_UNAVAILABLE]

    result = retrying_client.request("GET", local_server.url)

    assert result.response is None
    assert result.error is not None
    assert result.error.startswith("Request failed:")
    assert local_server.hits == ["GET", "GET", "GET"]


def test_a_post_is_never_retried(
    local_server: LocalServer, retrying_client: ApiClient
) -> None:
    local_server.statuses = [HTTPStatus.SERVICE_UNAVAILABLE]

    result = retrying_client.request(
        "POST", local_server.url, json_body={"title": "once"}
    )

    assert result.response is not None
    assert result.response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert local_server.hits == ["POST"]


# ------------------------------------------------------------------------- Explorer


def test_each_call_prints_method_uri_status_content_type_and_summary(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    transport.routes[f"GET {EXAMPLE}/items"] = Reply(body=[{"id": 1}, {"id": 2}])

    explorer.call(
        "GET",
        f"{EXAMPLE}/items",
        lambda items: f"{len(items)} items",
        params={"page": 2},
    )

    assert printed(out) == [
        "",
        "  GET https://api.example.test/items?page=2",
        "  Status: 200 OK",
        "  Content-Type: application/json; charset=utf-8",
        "  Summary: 2 items",
    ]
    assert (explorer.calls, explorer.unexpected) == (1, 0)


def test_rate_limit_headers_are_printed_when_the_server_sends_them(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    headers = {"Retry-After": "30", "X-RateLimit-Limit": "600.0"}
    transport.routes[f"GET {EXAMPLE}/items"] = Reply(body=[], headers=headers)

    explorer.call("GET", f"{EXAMPLE}/items", lambda _: "ok")

    assert printed(out)[4:6] == ["  X-RateLimit-Limit: 600.0", "  Retry-After: 30"]
    assert not any("X-RateLimit-Remaining" in line for line in printed(out))


def test_a_missing_content_type_is_noted(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    transport.routes[f"DELETE {EXAMPLE}/items/1"] = Reply(HTTPStatus.NO_CONTENT)

    explorer.call("DELETE", f"{EXAMPLE}/items/1", lambda _: "deleted")

    assert printed(out)[2:] == [
        "  Status: 204 No Content",
        "  Content-Type: (not provided)",
        "  Summary: deleted",
    ]


def test_a_call_with_no_response_says_so_and_moves_on(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    transport.routes[f"GET {EXAMPLE}/items"] = requests.exceptions.ConnectionError(
        "refused"
    )

    explorer.call("GET", f"{EXAMPLE}/items", never_called)

    assert printed(out)[2:] == [
        "  Status: unavailable | Connection failed: refused",
        "  Content-Type: unavailable (no HTTP response)",
        "  Summary: request did not complete; continuing with the next call.",
    ]
    assert explorer.unexpected == 1


@pytest.mark.parametrize(
    ("expect", "summary", "unexpected"),
    [
        pytest.param(
            HTTPStatus.NOT_FOUND,
            f"  Summary: failed as expected; {NO_DETAILS}",
            0,
            id="expected",
        ),
        pytest.param(
            None, f"  Summary: request failed; {NO_DETAILS}", 1, id="not-expected"
        ),
    ],
)
def test_a_404_is_a_surprise_only_when_it_was_not_expected(
    transport: FakeTransport,
    explorer: Explorer,
    out: io.StringIO,
    expect: HTTPStatus | None,
    summary: str,
    unexpected: int,
) -> None:
    transport.routes[f"GET {EXAMPLE}/items/0"] = Reply(HTTPStatus.NOT_FOUND, body={})

    explorer.call("GET", f"{EXAMPLE}/items/0", never_called, expect=expect)

    assert printed(out)[-1] == summary
    assert explorer.unexpected == unexpected


def test_a_success_with_the_wrong_status_is_flagged(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    transport.routes[f"GET {EXAMPLE}/posts/1"] = Reply(body=USER_1_POSTS[0])

    explorer.call(
        "GET",
        f"{EXAMPLE}/posts/1",
        api_explorer.summarize_post,
        expect=HTTPStatus.NOT_FOUND,
    )

    assert (
        printed(out)[-1] == "  Summary: post 1: 'first post' (expected 404 Not Found)"
    )
    assert explorer.unexpected == 1


def test_an_unexpected_shape_is_reported_instead_of_crashing(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    transport.routes[f"GET {EXAMPLE}/users"] = Reply(body=USERS[0])
    summarize = partial(api_explorer.summarize_collection, noun="users", key="name")

    explorer.call("GET", f"{EXAMPLE}/users", summarize)

    assert printed(out)[-1] == (
        "  Summary: response received, but its shape was unexpected "
        "(expected a JSON array)."
    )
    assert explorer.unexpected == 1


def test_a_success_that_is_not_json_counts_as_unexpected(
    transport: FakeTransport, explorer: Explorer, out: io.StringIO
) -> None:
    transport.routes[f"GET {EXAMPLE}/"] = Reply(text="<html></html>")

    explorer.call("GET", f"{EXAMPLE}/", never_called)

    assert printed(out)[-1] == "  Summary: The server response was not valid JSON"
    assert explorer.unexpected == 1


def test_the_tally_counts_calls_that_misbehaved(
    transport: FakeTransport, explorer: Explorer
) -> None:
    transport.routes[f"GET {EXAMPLE}/ok"] = Reply(body=[])
    transport.routes[f"GET {EXAMPLE}/broken"] = Reply(HTTPStatus.BAD_GATEWAY, text="")

    explorer.call("GET", f"{EXAMPLE}/ok", lambda _: "ok")
    assert explorer.outcome() == "all 1 calls behaved as expected"

    explorer.call("GET", f"{EXAMPLE}/broken", never_called)
    assert explorer.outcome() == "1 of 2 calls did not behave as expected"


# ---------------------------------------------------------------------- summarizers


@pytest.mark.parametrize(
    ("summarize", "payload", "expected"),
    [
        pytest.param(
            partial(api_explorer.summarize_collection, noun="users", key="name"),
            USERS,
            "3 users; sample: Leanne Graham, Ervin Howell, Clementine Bauch",
            id="collection",
        ),
        pytest.param(
            partial(
                api_explorer.summarize_collection, noun="posts", key="title", limit=1
            ),
            USER_1_POSTS,
            "2 posts; sample: first post",
            id="collection-limit",
        ),
        pytest.param(
            partial(api_explorer.summarize_collection, noun="rows", key="name"),
            [{"id": 1}, "stray", {"name": "kept"}],
            "3 rows; sample: (unnamed), kept",
            id="collection-irregular-items",
        ),
        pytest.param(
            partial(api_explorer.summarize_collection, noun="users", key="name"),
            [],
            "0 users",
            id="collection-empty",
        ),
        pytest.param(
            partial(api_explorer.summarize_first_title, noun="posts for user 3"),
            POSTS_BY_USER_3,
            "2 posts for user 3; first title: third user, first post",
            id="first-title",
        ),
        pytest.param(
            partial(api_explorer.summarize_first_title, noun="posts for user 3"),
            [],
            "0 posts for user 3; first title: (none)",
            id="first-title-empty",
        ),
        pytest.param(
            api_explorer.summarize_user,
            USERS[0],
            "Leanne Graham (Bret), Sincere@april.biz",
            id="user",
        ),
        pytest.param(
            api_explorer.summarize_created_post,
            CREATED_POST,
            "created post id=101, title='API Explorer'",
            id="created-post",
        ),
        pytest.param(
            api_explorer.summarize_pokemon_page,
            POKEMON_PAGE,
            "1351 Pokemon total; page contains bulbasaur, ivysaur",
            id="pokemon-page",
        ),
        pytest.param(
            api_explorer.summarize_pokemon,
            PIKACHU,
            "pikachu: height=4, weight=60; abilities=static, lightning-rod",
            id="pokemon",
        ),
        pytest.param(
            api_explorer.summarize_type,
            ELECTRIC,
            "type=electric; sample Pokemon: "
            "pikachu, raichu, magnemite, magneton, voltorb",
            id="type-first-five",
        ),
        pytest.param(
            api_explorer.summarize_location_search,
            TOKYO_SEARCH,
            "1 matching locations; first result: Tokyo (Japan)",
            id="location-search",
        ),
        pytest.param(
            # Open-Meteo leaves `results` out entirely when nothing matches.
            api_explorer.summarize_location_search,
            {"generationtime_ms": 0.4},
            "No matching locations found.",
            id="location-search-no-match",
        ),
        pytest.param(
            api_explorer.summarize_location,
            TOKYO,
            "Tokyo (Japan): population 9733276, timezone Asia/Tokyo",
            id="location",
        ),
        pytest.param(
            api_explorer.summarize_current_weather,
            TOKYO_WEATHER,
            "Asia/Tokyo: 10.3°C, wind 4.0km/h, weather code 51",
            id="weather",
        ),
        pytest.param(
            api_explorer.summarize_current_weather,
            {
                "timezone": "GMT",
                "current": {"temperature_2m": -2.5, "wind_speed_10m": 12},
            },
            "GMT: -2.5°C, wind 12km/h, weather code None",
            id="weather-default-units",
        ),
    ],
)
def test_summaries(
    summarize: Callable[[Any], str], payload: Any, expected: str
) -> None:
    assert summarize(payload) == expected


SUMMARIZERS = [
    pytest.param(
        partial(api_explorer.summarize_collection, noun="items", key="name"),
        id="collection",
    ),
    pytest.param(
        partial(api_explorer.summarize_first_title, noun="posts"), id="first-title"
    ),
    pytest.param(api_explorer.summarize_user, id="user"),
    pytest.param(api_explorer.summarize_created_post, id="created-post"),
    pytest.param(api_explorer.summarize_post, id="post"),
    pytest.param(api_explorer.summarize_pokemon_page, id="pokemon-page"),
    pytest.param(api_explorer.summarize_pokemon, id="pokemon"),
    pytest.param(api_explorer.summarize_type, id="type"),
    pytest.param(api_explorer.summarize_location_search, id="location-search"),
    pytest.param(api_explorer.summarize_location, id="location"),
    pytest.param(api_explorer.summarize_current_weather, id="weather"),
]
JUNK: list[Any] = [
    None,
    42,
    "text",
    [],
    {},
    [1, 2],
    {"results": "x"},
    {"abilities": [{}]},
    {"pokemon": [None]},
]


@pytest.mark.parametrize("summarize", SUMMARIZERS)
@pytest.mark.parametrize("payload", JUNK, ids=repr)
def test_a_wrong_shape_raises_only_errors_the_explorer_contains(
    summarize: Callable[[Any], str], payload: Any
) -> None:
    try:
        summary = summarize(payload)
    except SHAPE_ERRORS:
        return
    assert isinstance(summary, str)


# ----------------------------------------------------------------------- extractors


def test_first_type_url_follows_the_link_the_api_gave() -> None:
    assert api_explorer.first_type_url(PIKACHU) == "https://pokeapi.co/api/v2/type/13/"


@pytest.mark.parametrize(
    "pokemon",
    [
        None,
        [],
        {},
        {"types": []},
        {"types": "electric"},
        {"types": ["electric"]},
        {"types": [{"type": "electric"}]},
        {"types": [{"type": {"name": "electric"}}]},
        {"types": [{"type": {"url": 13}}]},
    ],
    ids=repr,
)
def test_first_type_url_rejects_malformed_pokemon(pokemon: Any) -> None:
    assert api_explorer.first_type_url(pokemon) is None


def test_first_location_picks_the_first_match() -> None:
    osaka = {
        **TOKYO,
        "id": 1853909,
        "name": "Osaka",
        "latitude": 34.69,
        "longitude": 135.5,
    }
    assert api_explorer.first_location({"results": [TOKYO, osaka]}) == TOKYO


@pytest.mark.parametrize(
    "search",
    [
        None,
        [],
        {},
        {"results": []},
        {"results": "Tokyo"},
        {"results": ["Tokyo"]},
        {"results": [{"latitude": 35.7}]},
        {"results": [{"longitude": 139.7}]},
    ],
    ids=repr,
)
def test_first_location_rejects_results_without_coordinates(search: Any) -> None:
    assert api_explorer.first_location(search) is None


# ----------------------------------------------------------------- the whole tour

TOUR_TARGETS = [
    "GET https://jsonplaceholder.typicode.com/users",
    "GET https://jsonplaceholder.typicode.com/posts?userId=3",
    "GET https://jsonplaceholder.typicode.com/users/1",
    "GET https://jsonplaceholder.typicode.com/users/1/posts",
    "POST https://jsonplaceholder.typicode.com/posts",
    "GET https://jsonplaceholder.typicode.com/posts/0",
    "GET https://pokeapi.co/api/v2/pokemon?limit=5",
    "GET https://pokeapi.co/api/v2/pokemon/25",
    "GET https://pokeapi.co/api/v2/type/13/",
    "GET https://geocoding-api.open-meteo.com/v1/search?name=Tokyo&count=3&language=en&format=json",
    "GET https://geocoding-api.open-meteo.com/v1/get?id=1850147",
    (
        "GET https://api.open-meteo.com/v1/forecast?latitude=35.6895&longitude=139.69171"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day"
        ",precipitation,weather_code,wind_speed_10m&timezone=auto&forecast_days=1"
    ),
]

# The block the printed presentation quotes, line for line.
POST_BLOCK = """
  POST https://jsonplaceholder.typicode.com/posts
  Status: 201 Created
  Content-Type: application/json; charset=utf-8
  Summary: created post id=101, title='API Explorer'
"""


@pytest.fixture
def tour(transport: FakeTransport) -> FakeTransport:
    transport.routes.update(
        {
            f"GET {JSONPLACEHOLDER}/users": Reply(body=USERS),
            f"GET {JSONPLACEHOLDER}/posts": Reply(body=POSTS_BY_USER_3),
            f"GET {JSONPLACEHOLDER}/users/1": Reply(body=USERS[0]),
            f"GET {JSONPLACEHOLDER}/users/1/posts": Reply(body=USER_1_POSTS),
            f"POST {JSONPLACEHOLDER}/posts": Reply(
                HTTPStatus.CREATED, body=CREATED_POST
            ),
            f"GET {JSONPLACEHOLDER}/posts/0": Reply(HTTPStatus.NOT_FOUND, body={}),
            f"GET {POKEAPI}/pokemon": Reply(body=POKEMON_PAGE),
            f"GET {POKEAPI}/pokemon/25": Reply(body=PIKACHU),
            f"GET {POKEAPI}/type/13/": Reply(body=ELECTRIC),
            f"GET {GEOCODING}/search": Reply(body=TOKYO_SEARCH),
            f"GET {GEOCODING}/get": Reply(body=TOKYO),
            f"GET {FORECAST}": Reply(body=TOKYO_WEATHER),
        }
    )
    return transport


def test_the_tour_makes_the_twelve_documented_calls_in_order(
    tour: FakeTransport,
) -> None:
    assert api_explorer.main() == 0
    assert [unquote(target) for target in tour.targets] == TOUR_TARGETS


def test_the_tour_posts_the_sample_resource(tour: FakeTransport) -> None:
    api_explorer.main()

    (post,) = [sent for sent in tour.sent if sent.request.method == "POST"]
    assert json.loads(post.request.body or b"") == {
        "title": "API Explorer",
        "body": "A sample resource",
        "userId": 1,
    }


def test_the_tour_feeds_each_response_into_the_next_request(
    tour: FakeTransport,
) -> None:
    sydney = {
        **TOKYO,
        "id": 2147714,
        "name": "Sydney",
        "latitude": -33.87,
        "longitude": 151.21,
    }
    steel = {"slot": 1, "type": {"name": "steel", "url": f"{POKEAPI}/type/9/"}}
    tour.routes[f"GET {GEOCODING}/search"] = Reply(body={"results": [sydney]})
    tour.routes[f"GET {POKEAPI}/pokemon/25"] = Reply(body={**PIKACHU, "types": [steel]})
    tour.routes[f"GET {POKEAPI}/type/9/"] = Reply(body={**ELECTRIC, "name": "steel"})

    assert api_explorer.main() == 0

    assert f"GET {POKEAPI}/type/9/" in tour.targets
    assert f"GET {GEOCODING}/get?id=2147714" in tour.targets
    forecast = parse_qs(urlsplit(tour.sent[-1].request.url or "").query)
    assert forecast["latitude"] == ["-33.87"]
    assert forecast["longitude"] == ["151.21"]


@pytest.mark.usefixtures("tour")
def test_the_tour_reports_every_call_and_a_clean_tally(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert api_explorer.main() == 0

    output = capsys.readouterr().out
    assert output.count("\n  Status: ") == 12
    assert POST_BLOCK in output
    assert f"\n  Summary: failed as expected; {NO_DETAILS}\n" in output
    assert output.endswith(
        "\nExploration finished: all 12 calls behaved as expected. "
        "See api_documentation.md for endpoint notes.\n"
    )


@pytest.mark.parametrize(
    ("route", "reply"),
    [
        pytest.param(
            f"GET {JSONPLACEHOLDER}/users",
            Reply(HTTPStatus.SERVICE_UNAVAILABLE, text="maintenance"),
            id="server-error",
        ),
        pytest.param(
            f"GET {JSONPLACEHOLDER}/posts/0",
            Reply(body={"userId": 1, "id": 0, "title": "ghost", "body": ""}),
            id="404-probe-found-a-post",
        ),
        pytest.param(
            f"POST {JSONPLACEHOLDER}/posts",
            Reply(body=CREATED_POST),
            id="200-instead-of-201",
        ),
        pytest.param(
            f"GET {FORECAST}",
            requests.exceptions.ConnectionError("offline"),
            id="no-response",
        ),
    ],
)
def test_the_tour_exits_1_when_any_call_misbehaves(
    tour: FakeTransport, capsys: pytest.CaptureFixture[str], route: str, reply: Route
) -> None:
    tour.routes[route] = reply

    assert api_explorer.main() == 1
    assert "\nExploration finished: 1 of 12 calls did not behave as expected." in (
        capsys.readouterr().out
    )


def test_ctrl_c_stops_the_tour_with_status_130(
    tour: FakeTransport, capsys: pytest.CaptureFixture[str]
) -> None:
    tour.routes[f"GET {POKEAPI}/pokemon"] = KeyboardInterrupt()

    assert api_explorer.main() == 130

    captured = capsys.readouterr()
    assert "Interrupted" in captured.err
    assert "Exploration finished" not in captured.out
    assert not any(target.startswith(f"GET {GEOCODING}") for target in tour.targets)


def test_a_pokemon_without_types_skips_the_link_follow(tour: FakeTransport) -> None:
    tour.routes[f"GET {POKEAPI}/pokemon/25"] = Reply(body={**PIKACHU, "types": []})

    assert api_explorer.main() == 0
    assert len(tour.sent) == 11
    assert not any("/type/" in target for target in tour.targets)


def test_a_search_without_matches_skips_the_lookup_and_forecast(
    tour: FakeTransport, capsys: pytest.CaptureFixture[str]
) -> None:
    tour.routes[f"GET {GEOCODING}/search"] = Reply(body={"generationtime_ms": 0.4})

    assert api_explorer.main() == 0

    assert tour.targets[-1].startswith(f"GET {GEOCODING}/search?")
    output = capsys.readouterr().out
    assert (
        "\n  Forecast skipped: geocoding did not return usable coordinates.\n" in output
    )
    assert "all 10 calls behaved as expected" in output


def test_a_match_without_an_id_still_gets_a_forecast(tour: FakeTransport) -> None:
    unnamed = {key: value for key, value in TOKYO.items() if key != "id"}
    tour.routes[f"GET {GEOCODING}/search"] = Reply(body={"results": [unnamed]})

    assert api_explorer.main() == 0

    assert not any(target.startswith(f"GET {GEOCODING}/get") for target in tour.targets)
    assert tour.targets[-1].startswith(f"GET {FORECAST}?")
