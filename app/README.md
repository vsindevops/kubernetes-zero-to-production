# The Scoreboard app

One app for the whole series: a live cricket scoreboard in three parts.

| Part | Image | Listens on | Its job |
|---|---|---|---|
| `web` | `ghcr.io/vsindevops/scoreboard-web` | 8080 | nginx: serves the page, and passes `/api/` to the API |
| `api` | `ghcr.io/vsindevops/scoreboard-api` | 8000 | Python (FastAPI): keeps the score in the database |
| `db` | `postgres:18.7-alpine` | 5432 | PostgreSQL: stores every ball |

The page shows the score, the overs, the run rate and the last six balls, plus a scorer's panel to add a ball. It asks the API for the score every 2 seconds.

## Run it on Docker

From this folder:

```bash
docker compose up -d
```

Open <http://localhost:4000>. To stop it and delete its data:

```bash
docker compose down -v
```

`docker compose up -d --build` builds both images from the source here instead of pulling them.

## Settings

Every setting is an environment variable.

| Setting | Part | Default | What it does |
|---|---|---|---|
| `API_URL` | web | `http://localhost:8000` | Where nginx sends `/api/` requests. No slash at the end. |
| `PORT` | api | `8000` | The port the API listens on |
| `DB_HOST` | api | `localhost` | Where PostgreSQL is |
| `DB_NAME` | api | `scoreboard` | The database name |
| `DB_USER` | api | `scoreboard` | The database user |
| `DB_PASSWORD` | api | empty | The database password |
| `MATCH_TITLE` | api | `IND vs AUS, 1st T20` | The match name on the page |
| `TEAM_A` | api | `IND` | The batting side |
| `TEAM_B` | api | `AUS` | The bowling side |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | db | none | Read by the official `postgres` image when it creates the database |

The password `change-me` in the lesson files is for the lab only. Lesson 8 moves it into a Secret.

## The API

| Endpoint | What it does |
|---|---|
| `GET /api/score` | The score, worked out from every ball stored so far |
| `POST /api/ball` | Adds a ball: `{"runs": 4}`, `{"wide": true}` or `{"wicket": true}`. With no body, a random ball. |
| `GET /api/version` | The version, and the name of the pod (or container) that answered |
| `GET /api/healthz` | `200` while the process answers |
| `GET /api/readyz` | `200` once the database answers too; `503` until then |
| `GET /api/stats?seasons=N` | Stats over `N` past seasons. Each season loaded stays in memory: 20 MB each. |
| `GET /api/predict?sims=N` | Win probability by simulation. About a second of CPU with the default 50,000 runs. |
| `GET /api/docs` | Interactive docs for all of the above |

For example, with the app on port 4000:

```bash
curl -s localhost:4000/api/score
curl -s -X POST localhost:4000/api/ball -H 'Content-Type: application/json' -d '{"runs":4}'
```

## How it behaves

- The API starts even when the database isn't ready, and retries every 2 seconds. `/api/readyz` answers `503` until it connects.
- It creates its table when the database first answers, and again if the database is replaced by an empty one.
- It listens on IPv6 and IPv4 at once, so `localhost` works for every client.
- On `SIGTERM` it finishes the requests in flight, then stops (within 20 seconds). It also stops at once if `SIGTERM` comes while it's still starting up.
- It logs one line per request to stdout.
- When the page can't get the score, it says why (for example `API error: 502 Bad Gateway`) and keeps the last score on screen.

## Versions

| | Version |
|---|---|
| Image tag `1.0.0` | lessons 1 to 15 |
| Python | 3.14.11 (`python:3.14.11-slim-trixie`, pinned by digest) |
| FastAPI | 0.168.1 |
| uvicorn | 0.58.0 |
| psycopg | 3.3.10 |
| nginx | 1.30.6 (`nginxinc/nginx-unprivileged:1.30.6-alpine`, pinned by digest) |
| PostgreSQL | 18.7 (`postgres:18.7-alpine`) |

Every Python package, including the ones FastAPI pulls in, is pinned in [`api/requirements.txt`](api/requirements.txt).
