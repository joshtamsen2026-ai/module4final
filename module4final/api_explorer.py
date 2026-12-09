"""A command-line tour of three public REST APIs: JSONPlaceholder, PokeAPI, Open-Meteo.

The tour makes twelve calls. For each one it prints the method and URI, the status
line, key response headers, and a one-line summary of the payload rather than a raw
JSON dump. Network failures, HTTP errors, and malformed bodies are captured as values
and reported, so one bad call never ends the run.

Usage:
    python api_explorer.py

Exit status is 0 when every call behaves as expected (the deliberate 404 probe
included) and 1 otherwise. Every call is a read except one POST to JSONPlaceholder,
which simulates the write without storing anything.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from http import HTTPStatus
from typing import Any, Final, Literal, Self, TextIO, TypeAlias

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

JSON: TypeAlias = Any  # A decoded JSON document; its shape is never trusted.
HttpMethod: TypeAlias = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
QueryParams: TypeAlias = Mapping[str, str | int | float]
Summarizer: TypeAlias = Callable[[JSON], str]

JSONPLACEHOLDER_URL: Final = "https://jsonplaceholder.typicode.com"
POKEAPI_URL: Final = "https://pokeapi.co/api/v2"
GEOCODING_SEARCH_URL: Final = "https://geocoding-api.open-meteo.com/v1/search"
GEOCODING_LOOKUP_URL: Final = "https://geocoding-api.open-meteo.com/v1/get"
FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"

USER_AGENT: Final = "module4-api-explorer/1.0"
TIMEOUT_SECONDS: Final = 15
MAX_RETRIES: Final = 2
BACKOFF_FACTOR: Final = 0.4
RETRY_ON_STATUS: Final = frozenset(
    {
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.INTERNAL_SERVER_ERROR,
        HTTPStatus.BAD_GATEWAY,
        HTTPStatus.SERVICE_UNAVAILABLE,
        HTTPStatus.GATEWAY_TIMEOUT,
    }
)
RATE_LIMIT_HEADERS: Final = (
    "X-RateLimit-Limit",
    "X-RateLimit-Remaining",
    "Retry-After",
)
ERROR_DETAIL_CHARS: Final = 180
EMPTY_BODIES: Final = frozenset({"", "{}", "[]"})

# Exceptions a summarizer raises when a payload does not have the documented shape.
SHAPE_ERRORS: Final = (KeyError, IndexError, TypeError, ValueError, AttributeError)

NEW_POST: Final = {"title": "API Explorer", "body": "A sample resource", "userId": 1}
CURRENT_WEATHER_FIELDS: Final = (
    "temperature_2m",
    "relative_humidity_2m",
    "apparent_temperature",
    "is_day",
    "precipitation",
    "weather_code",
    "wind_speed_10m",
)


@dataclass(frozen=True, slots=True)
class ApiResult:
    """The outcome of one HTTP exchange, with every failure captured as data.

    `response` is None when no HTTP response arrived at all (DNS failure, refused
    connection, timeout). `error` explains any failure; `data` is the decoded body.
    """

    response: requests.Response | None
    data: JSON = None
    error: str | None = None

    @property
    def succeeded(self) -> bool:
        """True when the server answered with a non-error (below 400) status."""
        return self.response is not None and self.response.ok


class ApiClient:
    """A requests session with timeouts, safe retries, and errors returned as values."""

    def __init__(self, timeout: float = TIMEOUT_SECONDS) -> None:
        self.timeout = timeout
        self._session = build_session()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._session.close()

    def request(
        self,
        method: HttpMethod,
        url: str,
        *,
        params: QueryParams | None = None,
        json_body: Mapping[str, JSON] | None = None,
    ) -> ApiResult:
        """Send one request. Never raises for network, HTTP, or decoding failures."""
        try:
            response = self._session.request(
                method, url, params=params, json=json_body, timeout=self.timeout
            )
        except requests.exceptions.Timeout:
            return ApiResult(None, error=f"Timed out after {self.timeout:g}s")
        except requests.exceptions.ConnectionError as exc:
            return ApiResult(None, error=f"Connection failed: {exc}")
        except requests.exceptions.RequestException as exc:
            return ApiResult(None, error=f"Request failed: {exc}")
        return _to_result(response)


def build_session() -> requests.Session:
    """Build the shared session: JSON headers plus a safe retry policy."""
    session = requests.Session()
    # Content negotiation: ask for JSON explicitly rather than relying on defaults.
    session.headers.update({"Accept": "application/json", "User-Agent": USER_AGENT})
    retry = Retry(
        total=MAX_RETRIES,
        connect=MAX_RETRIES,
        read=MAX_RETRIES,
        status=MAX_RETRIES,
        backoff_factor=BACKOFF_FACTOR,
        status_forcelist=RETRY_ON_STATUS,
        # GET is safe and idempotent, so repeating it after a transient failure cannot
        # change server state. POST is neither: a retry could create the resource twice.
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def _to_result(response: requests.Response) -> ApiResult:
    if not response.ok:
        return ApiResult(response, error=_error_detail(response))
    if response.status_code == HTTPStatus.NO_CONTENT or not response.content:
        return ApiResult(response)
    try:
        return ApiResult(response, data=response.json())
    except requests.exceptions.JSONDecodeError:
        return ApiResult(response, error="The server response was not valid JSON")


def _error_detail(response: requests.Response) -> str:
    detail = " ".join(response.text.split())[:ERROR_DETAIL_CHARS]
    return "the server returned no error details" if detail in EMPTY_BODIES else detail


@dataclass(slots=True)
class Explorer:
    """Sends calls through an ApiClient, prints each exchange, and tallies outcomes."""

    client: ApiClient
    out: TextIO = field(default_factory=lambda: sys.stdout)
    calls: int = 0
    unexpected: int = 0

    def section(self, title: str) -> None:
        self._emit(f"\n{title}")

    def note(self, text: str) -> None:
        self._emit(f"  {text}")

    def call(
        self,
        method: HttpMethod,
        url: str,
        summarize: Summarizer,
        *,
        params: QueryParams | None = None,
        json_body: Mapping[str, JSON] | None = None,
        expect: HTTPStatus | None = None,
    ) -> ApiResult:
        """Send a request, report it, and record whether it behaved as expected.

        `expect` is the status the call should produce. Left as None, any non-error
        status counts as success.
        """
        target = requests.Request(method, url, params=params).prepare().url
        self._emit(f"\n  {method} {target}")
        result = self.client.request(method, url, params=params, json_body=json_body)
        self.calls += 1
        if not self._report(result, summarize, expect):
            self.unexpected += 1
        return result

    def outcome(self) -> str:
        if self.unexpected == 0:
            return f"all {self.calls} calls behaved as expected"
        return f"{self.unexpected} of {self.calls} calls did not behave as expected"

    def _report(
        self, result: ApiResult, summarize: Summarizer, expect: HTTPStatus | None
    ) -> bool:
        response = result.response
        if response is None:
            self._emit(f"  Status: unavailable | {result.error}")
            self._emit("  Content-Type: unavailable (no HTTP response)")
            self._emit(
                "  Summary: request did not complete; continuing with the next call."
            )
            return False

        self._emit(f"  Status: {response.status_code} {response.reason}")
        self._emit(
            f"  Content-Type: {response.headers.get('Content-Type', '(not provided)')}"
        )
        for header in RATE_LIMIT_HEADERS:
            if header in response.headers:
                self._emit(f"  {header}: {response.headers[header]}")

        as_expected = (
            response.status_code == expect if expect is not None else result.succeeded
        )
        if not result.succeeded:
            verdict = "failed as expected" if as_expected else "request failed"
            self._emit(f"  Summary: {verdict}; {result.error}")
            return as_expected
        if result.error:
            self._emit(f"  Summary: {result.error}")
            return False
        try:
            summary = summarize(result.data)
        except SHAPE_ERRORS as exc:
            self._emit(
                f"  Summary: response received, but its shape was unexpected ({exc})."
            )
            return False
        if expect is not None and not as_expected:
            summary += f" (expected {expect.value} {expect.phrase})"
        self._emit(f"  Summary: {summary}")
        return as_expected

    def _emit(self, line: str) -> None:
        print(line, file=self.out)


# Summarizers turn a decoded payload into one readable line. They index the documented
# shape directly; Explorer catches SHAPE_ERRORS, so an unexpected payload is reported
# instead of crashing the run.


def summarize_collection(data: JSON, noun: str, key: str, limit: int = 3) -> str:
    if not isinstance(data, list):
        raise TypeError("expected a JSON array")
    sample = [
        str(item.get(key, "(unnamed)"))
        for item in data[:limit]
        if isinstance(item, dict)
    ]
    suffix = f"; sample: {', '.join(sample)}" if sample else ""
    return f"{len(data)} {noun}{suffix}"


def summarize_first_title(data: JSON, noun: str) -> str:
    first = data[0].get("title", "(untitled)") if data else "(none)"
    return f"{len(data)} {noun}; first title: {first}"


def summarize_user(data: JSON) -> str:
    return f"{data.get('name')} ({data.get('username')}), {data.get('email')}"


def summarize_created_post(data: JSON) -> str:
    return f"created post id={data.get('id')}, title={data.get('title')!r}"


def summarize_post(data: JSON) -> str:
    return f"post {data.get('id')}: {data.get('title')!r}"


def summarize_pokemon_page(data: JSON) -> str:
    names = ", ".join(item.get("name", "?") for item in data.get("results", []))
    return f"{data.get('count')} Pokemon total; page contains {names}"


def summarize_pokemon(data: JSON) -> str:
    abilities = ", ".join(
        entry["ability"]["name"] for entry in data.get("abilities", [])
    )
    size = f"height={data.get('height')}, weight={data.get('weight')}"
    return f"{data.get('name')}: {size}; abilities={abilities}"


def summarize_type(data: JSON, limit: int = 5) -> str:
    members = ", ".join(
        entry["pokemon"]["name"] for entry in data.get("pokemon", [])[:limit]
    )
    return f"type={data.get('name')}; sample Pokemon: {members}"


def summarize_location_search(data: JSON) -> str:
    results = data.get("results") or []
    if not results:
        return "No matching locations found."
    first = results[0]
    return (
        f"{len(results)} matching locations; first result: "
        f"{first.get('name')} ({first.get('country')})"
    )


def summarize_location(data: JSON) -> str:
    return (
        f"{data.get('name')} ({data.get('country')}): "
        f"population {data.get('population')}, timezone {data.get('timezone')}"
    )


def summarize_current_weather(data: JSON) -> str:
    current, units = data.get("current", {}), data.get("current_units", {})

    def reading(name: str, default_unit: str) -> str:
        return f"{current.get(name)}{units.get(name, default_unit)}"

    return (
        f"{data.get('timezone', 'local time')}: {reading('temperature_2m', '°C')}, "
        f"wind {reading('wind_speed_10m', 'km/h')}, "
        f"weather code {current.get('weather_code')}"
    )


# These extractors decide whether a follow-up call happens at all, so unlike the
# summarizers they validate every step of the shape instead of relying on SHAPE_ERRORS.


def first_type_url(pokemon: JSON) -> str | None:
    types = pokemon.get("types") if isinstance(pokemon, dict) else None
    first = types[0] if isinstance(types, list) and types else None
    type_ref = first.get("type") if isinstance(first, dict) else None
    url = type_ref.get("url") if isinstance(type_ref, dict) else None
    return url if isinstance(url, str) else None


def first_location(search: JSON) -> Mapping[str, Any] | None:
    results = search.get("results") if isinstance(search, dict) else None
    first = results[0] if isinstance(results, list) and results else None
    if isinstance(first, dict) and {"latitude", "longitude"} <= first.keys():
        return first
    return None


def explore_jsonplaceholder(explorer: Explorer) -> None:
    explorer.section("JSONPLACEHOLDER  |  simulated social content API")
    base = JSONPLACEHOLDER_URL

    # A collection resource: GET on the plural noun returns every user.
    explorer.call(
        "GET", f"{base}/users", partial(summarize_collection, noun="users", key="name")
    )

    # Query parameters filter a collection while keeping the resource path stable.
    explorer.call(
        "GET",
        f"{base}/posts",
        partial(summarize_first_title, noun="posts for user 3"),
        params={"userId": 3},
    )

    # A specific resource: the ID in the path selects exactly one user.
    explorer.call("GET", f"{base}/users/1", summarize_user)

    # A nested resource: user 1's posts, scoped under their parent user.
    explorer.call(
        "GET",
        f"{base}/users/1/posts",
        partial(summarize_collection, noun="posts for user 1", key="title", limit=2),
    )

    # POST adds a resource to the collection, and 201 Created confirms it was made.
    # JSONPlaceholder only simulates the write, so the new post is never stored.
    explorer.call(
        "POST",
        f"{base}/posts",
        summarize_created_post,
        json_body=NEW_POST,
        expect=HTTPStatus.CREATED,
    )

    # A resource that does not exist, requested on purpose to exercise the 404 path.
    explorer.call("GET", f"{base}/posts/0", summarize_post, expect=HTTPStatus.NOT_FOUND)


def explore_pokeapi(explorer: Explorer) -> None:
    explorer.section("POKEAPI  |  Pokemon reference API")

    # Pagination: `limit` asks for one small page instead of the whole collection.
    explorer.call(
        "GET", f"{POKEAPI_URL}/pokemon", summarize_pokemon_page, params={"limit": 5}
    )
    pokemon = explorer.call("GET", f"{POKEAPI_URL}/pokemon/25", summarize_pokemon)

    # PokeAPI links related resources by URL (hypermedia), so the client follows the
    # link it was given instead of building the type's URI itself.
    if pokemon.succeeded and (type_url := first_type_url(pokemon.data)):
        explorer.call("GET", type_url, summarize_type)


def explore_open_meteo(explorer: Explorer) -> None:
    explorer.section("OPEN-METEO  |  location search, lookup, and weather forecast")

    # Search is a filtered collection: query parameters narrow every place to matches.
    search = explorer.call(
        "GET",
        GEOCODING_SEARCH_URL,
        summarize_location_search,
        params={"name": "Tokyo", "count": 3, "language": "en", "format": "json"},
    )
    location = first_location(search.data) if search.succeeded else None
    if location is None:
        explorer.note("Forecast skipped: geocoding did not return usable coordinates.")
        return

    # Fetching one match by its ID reads a single resource: the same collection/item
    # split as /users versus /users/1.
    if location.get("id") is not None:
        explorer.call(
            "GET",
            GEOCODING_LOOKUP_URL,
            summarize_location,
            params={"id": location["id"]},
        )

    # The forecast takes coordinates, so one response's data drives the next request.
    explorer.call(
        "GET",
        FORECAST_URL,
        summarize_current_weather,
        params={
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "current": ",".join(CURRENT_WEATHER_FIELDS),
            "timezone": "auto",
            "forecast_days": 1,
        },
    )


def main() -> int:
    """Run the full tour and return the process exit status."""
    print("API EXPLORER  |  Module 4 REST API field notes")
    print("=" * 58)
    with ApiClient() as client:
        explorer = Explorer(client)
        try:
            for explore in (
                explore_jsonplaceholder,
                explore_pokeapi,
                explore_open_meteo,
            ):
                explore(explorer)
        except KeyboardInterrupt:
            print("\nInterrupted; results so far are shown above.", file=sys.stderr)
            return 130
    print(
        f"\nExploration finished: {explorer.outcome()}. "
        "See api_documentation.md for endpoint notes."
    )
    return 0 if explorer.unexpected == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
