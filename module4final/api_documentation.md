# API Explorer — Field Notes

This document records the endpoints exercised by `api_explorer.py`. Response shapes below show the fields used by the program; live data can change.

## JSONPlaceholder

- **Base URL:** `https://jsonplaceholder.typicode.com`
- **Authentication:** None.
- **Rate limits observed:** Every response included `X-RateLimit-Limit: 3600000` and an `X-RateLimit-Remaining` count just below it. These are observations from test runs, not a guarantee of future quotas.

| Method | Path | Description | Example response shape |
| --- | --- | --- | --- |
| GET | `/users` | List users (collection) | Array of `{ id, name, username, email, ... }` |
| GET | `/posts?userId=3` | Filter posts by author (query parameter) | Array of `{ userId, id, title, body }` |
| GET | `/users/1` | Read one user (specific resource) | Object with `name`, `username`, `email`, and nested address/company |
| GET | `/users/1/posts` | Read a user's posts (nested resource) | Array of post objects |
| POST | `/posts` | Submit a sample post; returns `201 Created` | Object echoing `title`, `body`, `userId`, with a new `id` (101) |

**Error-handling check:** The explorer also requests `GET /posts/0`, a post that does not exist. The server answers `404 Not Found`; the explorer prints the status and moves on to the next call.

**Surprise:** POST returns `201 Created` and a new ID, but this service simulates writes; the post is not persisted. The 404 response body was also just `{}`, with no error message, so a client has to rely on the status code alone.

## PokeAPI

- **Base URL:** `https://pokeapi.co/api/v2`
- **Authentication:** None.
- **Rate limits observed:** None. No PokeAPI response included rate-limit headers, so no quota was visible to the client.

| Method | Path | Description | Example response shape |
| --- | --- | --- | --- |
| GET | `/pokemon?limit=5` | Read one page of the Pokemon collection | Object with `count`, pagination links, and `results: [{ name, url }]` |
| GET | `/pokemon/25` | Read Pikachu | Object with `name`, `height`, `weight`, `abilities`, `types`, and many other fields |
| GET | URL from `/pokemon/25` `types[0].type.url` | Follow related type resource | Object with `name` and a `pokemon` array of Pokemon references |

**Surprise:** Relationships are represented with URLs inside the response, so the client follows the embedded type URL to inspect related data.

## Open-Meteo

- **Base URLs:** `https://geocoding-api.open-meteo.com` (geocoding) and `https://api.open-meteo.com` (weather forecast)
- **Authentication:** None for the non-commercial geocoding and forecast calls used here.
- **Rate limits observed:** The forecast host returned `X-RateLimit-Limit: 600.0` and `X-RateLimit-Remaining: 599.0`. The geocoding host returned no rate-limit headers.

| Method | Path | Description | Example response shape |
| --- | --- | --- | --- |
| GET | `/v1/search?name=Tokyo&count=3&language=en&format=json` | Search for locations by name (filtered collection) | Object with `results` array containing `id`, `name`, `country`, `latitude`, `longitude`, and other location fields |
| GET | `/v1/get?id=1850147` | Read one location by the ID the search returned (specific resource) | Object with `id`, `name`, `country`, `latitude`, `longitude`, `timezone`, `population` |
| GET | `/v1/forecast?latitude=...&longitude=...&current=...&timezone=auto&forecast_days=1` | Fetch current weather for the first match's coordinates | Object with `timezone`, `current_units`, and `current` values such as `temperature_2m`, `wind_speed_10m`, and `weather_code` |

**Surprise:** Weather calls take coordinates, not place names, so the explorer first searches for a place and then passes the returned latitude and longitude into the forecast request. The rate-limit headers also arrive as decimals (`600.0`) rather than whole numbers.

## Request behavior

For every HTTP call, the explorer prints the method and complete URI, status and reason, Content-Type, available rate-limit headers, and a concise data summary. Connection failures, timeouts, non-JSON responses, and non-success statuses are reported without stopping later requests. Safe GET requests have limited retries; POST is never automatically retried. Calls with a known outcome declare the status they expect (`201 Created` for the POST, `404 Not Found` for `/posts/0`), so the deliberate 404 is reported as "failed as expected" and the closing tally counts only genuine surprises.

## API version note

The original REST Countries v3.1 URLs were tested during development and returned an HTTP 200 deprecation payload directing clients to a new authenticated API version. The project now uses Open-Meteo as its third API to keep all demonstrated calls usable without credentials.
