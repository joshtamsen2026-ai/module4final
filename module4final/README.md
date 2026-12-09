# Module 4 Project: API Explorer & Study Tracker API Design

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Part 1: Run the API Explorer

```powershell
python api_explorer.py
```

The program makes 12 calls across JSONPlaceholder, PokeAPI, and Open-Meteo. It demonstrates collection, specific-resource, filtered (query parameter), nested, and simulated-create (POST) requests, plus a deliberate 404, a related-resource link, a location search and lookup by ID, and a weather forecast. Each call reports the HTTP method and URI, status, response headers, and a concise summary. Transient GET failures receive limited retries; request failures are displayed without stopping the remaining exploration. The run ends with a tally of how many calls behaved as expected and exits with status 0 when all of them did (the deliberate 404 included), 1 otherwise, or 130 if interrupted with Ctrl+C.

See [api_documentation.md](api_documentation.md) for endpoint shapes and observations. JSONPlaceholder simulates writes and does not persist the sample post.

## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

The suite runs offline in a few seconds. A fake transport answers every HTTP request with a canned copy of a real API response, so the tests cover the documented calls and their order, the printed report format, error handling, exit codes, and how each response feeds the next request. The retry tests run the real retry policy against a local test server: a GET is retried after a `503`, and a POST is never retried.

## Part 2: Study Tracker Design

See [api_design.md](api_design.md) for the completed Study Tracker API design, based on the supplied six-section template.

## Project files

- `api_explorer.py` — typed, runnable API exploration CLI
- `api_documentation.md` — endpoint notes and behavior
- `api_design.md` — completed Study Tracker API design
- `requirements.txt` — Python dependency list
- `tests/test_api_explorer.py`, `pytest.ini`, `requirements-dev.txt` — offline test suite and its settings
- `mypy.ini`, `cspell.json` — editor type-check and spell-check settings
