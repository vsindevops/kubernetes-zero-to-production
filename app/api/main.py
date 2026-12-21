"""Scoreboard API: keeps the score of one cricket innings in PostgreSQL.

This is the `api` part of the app used in every lesson of
Kubernetes Zero to Production.

Settings come only from environment variables:
  PORT          the port the API listens on (default 8000)
  MATCH_TITLE   the match name shown on the page
  TEAM_A        the batting side, e.g. IND
  TEAM_B        the bowling side, e.g. AUS
  DB_HOST       where PostgreSQL runs (default localhost)
  DB_NAME       the database name (default scoreboard)
  DB_USER       the database user (default scoreboard)
  DB_PASSWORD   the database password
"""
import signal
import sys

# Python runs as PID 1 in the container, and PID 1 ignores any signal it has
# no handler for. Until the web server is up and takes over, stop at once on
# SIGTERM; otherwise a stop request in the first second is lost, and
# Kubernetes waits the full 30 seconds before it kills the container.
signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))

import logging
import os
import random
import socket
import threading
import time
from contextlib import asynccontextmanager

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


def port_setting(name, default):
    raw = os.environ.get(name, default)
    try:
        port = int(raw)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise SystemExit(f"invalid setting {name}={raw!r}: must be a port number")
    return port


VERSION = os.environ.get("APP_VERSION", "dev")
POD = socket.gethostname()
PORT = port_setting("PORT", "8000")
TITLE = os.environ.get("MATCH_TITLE", "Friendly match")
TEAM_A = os.environ.get("TEAM_A", "HOME")
TEAM_B = os.environ.get("TEAM_B", "AWAY")
DB = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "dbname": os.environ.get("DB_NAME", "scoreboard"),
    "user": os.environ.get("DB_USER", "scoreboard"),
    "password": os.environ.get("DB_PASSWORD", ""),
}
BALLS_PER_INNINGS = 120  # a T20 innings: 20 overs of 6 balls

SCHEMA = """
CREATE TABLE IF NOT EXISTS balls (
    id        bigserial   PRIMARY KEY,
    runs      smallint    NOT NULL CHECK (runs BETWEEN 0 AND 6),
    wide      boolean     NOT NULL DEFAULT false,
    wicket    boolean     NOT NULL DEFAULT false,
    bowled_at timestamptz NOT NULL DEFAULT now()
)
"""


class UTCFormatter(logging.Formatter):
    converter = time.gmtime


LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {
            "()": UTCFormatter,
            "fmt": "%(asctime)s %(levelname)-7s %(message)s",
            "datefmt": "%Y-%m-%dT%H:%M:%SZ",
        }
    },
    "handlers": {
        "stdout": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stdout"}
    },
    "loggers": {
        "uvicorn": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
        "uvicorn.access": {"handlers": [], "level": "WARNING", "propagate": False},
        "scoreboard": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
    },
}
log = logging.getLogger("scoreboard")


# --- database -----------------------------------------------------------------

_db_slots = threading.BoundedSemaphore(10)  # at most 10 database connections at once


def connect():
    return psycopg.connect(**DB, connect_timeout=3, autocommit=True)


def reason(error):
    """The first line of a database error, short enough for one log line."""
    return str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__


def setup_database():
    """Create the table once the database answers. Runs in the background, so
    the API starts even when the database isn't ready yet."""
    while True:
        try:
            with connect() as conn:
                conn.execute(SCHEMA)
            log.info("database ready: table balls is in place")
            return
        except psycopg.Error as error:
            log.warning("database not ready (%s); retrying in 2s", reason(error))
            time.sleep(2)


def with_db(work):
    """Run work(conn) on a fresh connection. If the database was replaced and
    the table is gone, create it again and retry once."""
    with _db_slots:
        try:
            with connect() as conn:
                try:
                    return work(conn)
                except psycopg.errors.UndefinedTable:
                    log.warning("table balls is missing (a new, empty database?); creating it")
                    conn.execute(SCHEMA)
                    return work(conn)
        except psycopg.OperationalError as error:
            raise HTTPException(503, f"database not ready: {reason(error)}")


# --- the score ----------------------------------------------------------------

def label(runs, wide, wicket):
    if wicket:
        return "W"
    if wide:
        return "wd"
    return str(runs)


def read_score(conn):
    runs, wickets, legal = conn.execute(
        "SELECT COALESCE(SUM(runs + CASE WHEN wide THEN 1 ELSE 0 END), 0),"
        " COUNT(*) FILTER (WHERE wicket),"
        " COUNT(*) FILTER (WHERE NOT wide)"
        " FROM balls"
    ).fetchone()
    last = conn.execute("SELECT runs, wide, wicket FROM balls ORDER BY id DESC LIMIT 6").fetchall()
    return {
        "title": TITLE,
        "batting": TEAM_A,
        "bowling": TEAM_B,
        "runs": runs,
        "wickets": wickets,
        "balls": legal,
        "overs": f"{legal // 6}.{legal % 6}",
        "run_rate": round(runs * 6 / legal, 2) if legal else 0.0,
        "last_balls": [label(*ball) for ball in reversed(last)],
        "innings_over": legal >= BALLS_PER_INNINGS or wickets >= 10,
        "version": VERSION,
        "served_by": POD,
    }


class Ball(BaseModel):
    runs: int = Field(default=0, ge=0, le=6)
    wide: bool = False
    wicket: bool = False


# A ball with no details: roughly how a T20 innings goes.
RANDOM_BALLS = (
    [Ball(runs=0)] * 33 + [Ball(runs=1)] * 30 + [Ball(runs=2)] * 10 + [Ball(runs=3)] * 2
    + [Ball(runs=4)] * 12 + [Ball(runs=6)] * 6 + [Ball(wide=True)] * 3 + [Ball(wicket=True)] * 4
)


# --- season stats (memory) and the predictor (CPU) ------------------------------

SEASON_BYTES = 20 * 1024 * 1024  # one season of ball-by-ball data: 20 MB
CHUNK_BYTES = 64 * 1024
# One byte per ball: 0-4 and 6 are runs, 5 is a wide, 7 is a wicket.
_OUTCOME_TABLE = bytes([0] * 90 + [1] * 77 + [2] * 26 + [3] * 5 + [4] * 31 + [6] * 15 + [5] * 5 + [7] * 7)
_seasons = {}  # season number -> its data, kept in memory like a cache
_seasons_lock = threading.Lock()


def load_season(season):
    """Make one season of data. Filled in small chunks, so memory grows by
    the season's 20 MB and no more."""
    rng = random.Random(season)
    data = bytearray(SEASON_BYTES)
    for start in range(0, SEASON_BYTES, CHUNK_BYTES):
        data[start:start + CHUNK_BYTES] = rng.randbytes(CHUNK_BYTES).translate(_OUTCOME_TABLE)
    return data


def memory_mb():
    try:
        with open("/proc/self/statm") as statm:
            resident_pages = int(statm.read().split()[1])
        return round(resident_pages * os.sysconf("SC_PAGE_SIZE") / 1048576, 1)
    except OSError:
        return None


# Chance of each result for one ball, as running totals: dot, 1, 2, 3, 4, 6, wicket.
_PREDICT_EDGES = ((0.35, 0, 0), (0.65, 1, 0), (0.75, 2, 0), (0.77, 3, 0), (0.89, 4, 0), (0.95, 6, 0), (1.0, 0, 1))


def play(runs, wickets, balls, rng, target=None):
    """Play an innings out, ball by ball, from where it stands. A chasing side
    stops as soon as it passes the target."""
    while balls < BALLS_PER_INNINGS and wickets < 10 and (target is None or runs < target):
        r = rng.random()
        for edge, add, out in _PREDICT_EDGES:
            if r < edge:
                runs += add
                wickets += out
                break
        balls += 1
    return runs


# --- the app ------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app):
    threading.Thread(target=setup_database, name="db-setup", daemon=True).start()
    yield
    log.info("scoreboard-api stopped")


app = FastAPI(title="Scoreboard API", version=VERSION, lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    client = request.client.host.removeprefix("::ffff:") if request.client else "-"
    log.info("%s %s %s %d %.0fms", client, request.method, request.url.path,
             response.status_code, (time.perf_counter() - start) * 1000)
    return response


@app.get("/api/score")
def get_score():
    """The current score, worked out from every ball stored so far."""
    return with_db(read_score)


@app.post("/api/ball")
def add_ball(ball: Ball | None = None):
    """Add one ball. Send {"runs": 4}, {"wide": true} or {"wicket": true};
    send nothing for a random ball."""
    ball = ball or random.choice(RANDOM_BALLS)

    def write(conn):
        if read_score(conn)["innings_over"]:
            raise HTTPException(409, "the innings is over")
        conn.execute("INSERT INTO balls (runs, wide, wicket) VALUES (%s, %s, %s)",
                     (ball.runs, ball.wide, ball.wicket))
        return read_score(conn)

    return with_db(write)


@app.get("/api/version")
def get_version():
    """The version, and the name of the pod (or container) that answered."""
    return {"version": VERSION, "pod": POD}


@app.get("/api/healthz")
def healthz():
    """I'm alive: the process is running and answering."""
    return {"status": "ok"}


@app.get("/api/readyz")
def readyz():
    """I'm ready: the database answers too."""
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
        return {"status": "ready"}
    except psycopg.Error as error:
        return JSONResponse(status_code=503, content={"status": "not ready", "reason": reason(error)})


@app.get("/api/stats")
def season_stats(seasons: int = Query(default=1, ge=1, le=100)):
    """Stats over past seasons. Each season loaded stays in memory (about 20 MB)."""
    with _seasons_lock:
        for season in range(1, seasons + 1):
            if season not in _seasons:
                _seasons[season] = load_season(season)
        counts = [0] * 8
        for season in range(1, seasons + 1):
            data = _seasons[season]
            for code in range(8):
                counts[code] += data.count(code)
    legal = sum(counts) - counts[5]
    runs = sum(code * counts[code] for code in (1, 2, 3, 4, 6)) + counts[5]
    return {
        "seasons": seasons,
        "balls": legal,
        "runs": runs,
        "boundaries": counts[4] + counts[6],
        "wickets": counts[7],
        "memory_mb": memory_mb(),
        "served_by": POD,
    }


@app.get("/api/predict")
def predict(sims: int = Query(default=50000, ge=100, le=1_000_000)):
    """Win probability by simulation: plays the rest of this innings and the
    whole chase `sims` times. CPU heavy on purpose."""
    now = with_db(read_score)
    start = time.perf_counter()
    rng = random.Random()
    totals, wins = [], 0
    for _ in range(sims):
        total = play(now["runs"], now["wickets"], now["balls"], rng)
        chased = play(0, 0, 0, rng, target=total + 1)
        wins += chased < total
        totals.append(total)
    totals.sort()
    return {
        "batting_win_probability": round(wins / sims, 3),
        "projected_total": round(sum(totals) / sims),
        "likely_range": [totals[sims // 10], totals[sims * 9 // 10]],
        "simulations": sims,
        "seconds": round(time.perf_counter() - start, 2),
        "served_by": POD,
    }


def listen_socket(port):
    """One socket for IPv6 and IPv4 together, so `localhost` works whichever
    address a client tries first (nginx tries ::1 first). Where IPv6 is
    switched off, IPv4 only."""
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        address = ("::", port)
    except OSError:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        address = ("0.0.0.0", port)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(address)
    except OSError:
        sock.close()
        raise
    return sock


if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config(
        app, port=PORT, log_config=LOG_CONFIG, access_log=False,
        server_header=False, timeout_graceful_shutdown=20))
    log.info("scoreboard-api %s starting (host %s, port %d)", VERSION, POD, PORT)
    try:
        listener = listen_socket(PORT)
    except OSError as error:
        log.error("cannot listen on port %d: %s", PORT, error)
        raise SystemExit(1)
    server.run(sockets=[listener])
