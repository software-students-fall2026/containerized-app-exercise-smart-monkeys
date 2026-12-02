# Flask container setup

This step packages the merged Flask backend and checks it against MongoDB.
Compose starts Flask, MongoDB and the ML worker (`python -m worker`) together.

## Image and configuration

- Build context: `web-app/`; base: `python:3.12-slim-bookworm`.
- Dependencies come from Rwan's pinned `requirements.txt`; no Pipenv is used.
- `app.py` provides the Flask application. It listens on `0.0.0.0:5000` inside
  the container, with debugging and automatic reload disabled.
- Processes run as UID/GID 10001. Local environment files and caches are excluded
  by `.dockerignore`; provide `MONGO_URI` at runtime rather than baking it in.
- The image health check calls `/health`. This endpoint returns 200 when MongoDB
  is reachable and 503 when unavailable. An unhealthy status alone does not
  automatically restart the container.
- The Flask development server is for the local class demo, not public hosting.
- The image includes tests and development dependencies so CI tests the same image.

## Start with Compose

With Docker running, copy `.env.example` to `.env` once, keeping existing settings.
Set `WEB_PORT` if 5000 is busy; `MONGO_DB` sets the database name.

```bash
docker compose up --build --wait --wait-timeout 180
docker compose down
```

Check `http://localhost:5000/health` (or your chosen port). MongoDB has no host port.
`down` preserves data; `down --volumes` deletes it. Keep the same project name to
reuse the volume. Stop old manual containers first; their volume is not migrated.
CI also writes a uniquely identified test record, removes and recreates the containers
without deleting the volume, then verifies and removes that record. A missing or
changed record fails the check. The full-stack CI also tests real recognition and result persistence.
The final CI cleanup deletes the disposable test volume even after a failure;
it does not affect your local database.

## Run containers separately

Install/start a Docker engine first. From the repository root:

```bash
docker build -t monkeymoves-web:dev ./web-app
docker network create monkeymoves-web-dev
docker volume create monkeymoves-web-dev-data
docker run -d --name monkeymoves-db-dev --network monkeymoves-web-dev \
  --network-alias db -v monkeymoves-web-dev-data:/data/db mongo:8.0.16
docker run -d --name monkeymoves-web-dev --network monkeymoves-web-dev \
  -p 127.0.0.1:5000:5000 \
  -e MONGO_URI=mongodb://db:27017/monkeymoves \
  monkeymoves-web:dev
```


Wait for `docker ps` to show the web container as healthy, then check
`http://localhost:5000/health`. MongoDB has no published host port. The named volume
retains its data when the containers are removed. If localhost port 5000 is busy,
change only the host port in the mapping (for example `127.0.0.1:5001:5000`).

This standalone setup supports the game interface, health endpoint, image
submission, round retrieval, game history, and statistics endpoints.
However, without the ML worker, submitted rounds remain pending.
Use the full three-container Docker Compose setup for complete gameplay.

See the [API documentation](api.md) for endpoint details.

View logs with `docker logs monkeymoves-web-dev`. To stop and remove these two
containers and their network, preserving the database volume:

```bash
docker rm -f monkeymoves-web-dev monkeymoves-db-dev
docker network rm monkeymoves-web-dev
```

## Tests and CI

`.github/workflows/web-ci.yml` runs on PRs to main and pushes to main. It builds
the actual web image, runs the existing web tests with at least 80% coverage
(excluding test files through `.coveragerc`), and checks the smoke script style.
It then starts a private MongoDB/web network, waits for healthy status, checks
non-root execution and performs a real HTTP JPEG upload. The smoke test queries
MongoDB to verify the pending record and exact JPEG bytes, then deletes only its
own record. Finally CI stops MongoDB and checks that `/health` returns 503.
Test containers and their anonymous volumes are removed even after a failure.

`integration/web_smoke_test.py` uses a generated solid-color JPEG, not a webcam
photo. It validates transport and storage, not hand recognition. Run it only
against a disposable test database with the ML worker stopped, since it expects
the uploaded round to remain pending. `MONGO_URI` must target the same database
as the Flask server; `BASE_URL` defaults to `http://127.0.0.1:5000`.

To run the unit tests in the image:

```bash
docker run --rm -e COVERAGE_FILE=/tmp/.coverage monkeymoves-web:dev \
  python -m pytest -p no:cacheprovider --cov=. \
  --cov-report=term-missing --cov-fail-under=80
```

A green hosted web CI run and teammate review are required before merging.
Local Python tests alone do not establish that a Docker image builds and runs.

## Three-container integration (#15)

The worker and game rules come from Biniam/Rayyan's merged implementations.
`/health` and the worker health check verify database connectivity; the integration
check verifies actual inference. Run against a disposable database with no other
rounds. It tests eight real end-to-end image scenarios: a public scissors sample,
real rock, paper and scissors images, an unsupported gesture, no hand,
multiple hands, and a generated blank image.

The integration checks verify gesture-specific confidence thresholds,
correct game outcomes, result polling, game history, statistics,
database persistence and removal of stored image bytes.

```bash
export COMPOSE_PROJECT_NAME=monkeymoves-check WEB_PORT=18080 MONGO_DB=monkeymoves_check
curl -fL --max-time 30 -o /tmp/victory.jpg https://storage.googleapis.com/mediapipe-tasks/gesture_recognizer/victory.jpg
```

Verify SHA-256 `6ac265f3ace6a6c4ac4a9079b63fcce4ab6517272afb1e430857f55ef324fde6`
using `shasum -a 256 /tmp/victory.jpg` (macOS) or `sha256sum` (Linux), then:

```bash
docker compose up --build --wait --wait-timeout 180
docker compose cp integration/. web-app:/tmp/checks
docker compose cp /tmp/victory.jpg web-app:/tmp/victory.jpg
docker compose cp machine-learning-client/tests/fixtures/. web-app:/tmp/gesture-fixtures
docker compose exec -T web-app python /tmp/checks/game_smoke_test.py run --image /tmp/victory.jpg --fixtures /tmp/gesture-fixtures
docker compose cp web-app:/tmp/game-results.json /tmp/game-results.json
docker compose down
docker compose up --wait --wait-timeout 180
docker compose cp integration/. web-app:/tmp/checks
docker compose cp /tmp/game-results.json web-app:/tmp/game-results.json
docker compose exec -T web-app python /tmp/checks/game_smoke_test.py verify
docker compose down --volumes
unset COMPOSE_PROJECT_NAME WEB_PORT MONGO_DB
```

The snapshot stays outside the containers so exact saved results can be compared
after recreation. The verification removes only its test rounds. CI repeats this
flow, includes timeout/error regression checks, and always removes its test volume.
The independent web/ML workflows enforce 80% coverage; the ML test command is
explicit because the image now starts a persistent worker by default (#10).

The frontend is integrated with the Flask backend. Players can capture
webcam images, submit game rounds, view recognition results, and access
game history and statistics through the browser interface.

See the [project README](../README.md) for gameplay instructions.

## Interrupted round recovery (#13)

The ML worker automatically recovers interrupted game rounds on startup and
after a database operation fails. Recovery resets rounds with a `processing`
status to `pending`, preserving their original image data and creation
timestamps.

When a database operation fails, the worker waits five seconds before
retrying. Recovery must succeed before the worker claims another pending
round. Recovered rounds are processed again using the existing oldest-first
claiming mechanism.

Recovery does not modify pending, completed, invalid or failed rounds.
Image data is removed when a round reaches a terminal status.

Repeated recovery operations are idempotent: once interrupted rounds have
been reset to pending, subsequent recovery operations do not modify them
unless they have been claimed again.

### Recovery limitations

- Recovery assumes a single active ML worker. Do not run multiple worker
  instances against the same database.
- Lease-based recovery and worker ownership tracking are not implemented.
- An interrupted round may be processed more than once, and its randomly
  selected computer move may change if the previous result was not saved.
- Recovery does not detect a worker that hangs without raising an exception
  or restarting.

Recovery behavior is covered by unit tests for startup recovery, database
failures, retry ordering and interrupted round reprocessing. Local integration
testing also verified recovery using real MongoDB documents and a simulated
database exception.

### Container-level recovery testing

`integration/check_recovery.py` verifies automatic recovery using the real
Flask application, MongoDB and ML worker running in Docker Compose.

The integration check stops the ML worker, inserts a simulated interrupted
round with a valid scissors JPEG, and creates a completed control round.
After restarting the worker, the check verifies:

- Automatic recovery and successful gesture recognition.
- Correct game outcome and confidence score.
- Consistency between API results and stored MongoDB documents.
- Preservation of the original creation timestamp.
- Removal of image data after processing.
- Preservation of the previously completed control round.
- Cleanup of the test records after successful verification.

The three-container GitHub Actions workflow runs this check after the
existing persistence verification. A failed assertion fails the CI job,
and the existing cleanup step removes the disposable test resources.

The recovery check was also successfully executed locally using Docker
Compose and real ML inference. It simulates an interrupted database state
rather than causing an actual unexpected worker crash or network outage.
Database exception handling and retry behavior are tested separately.
