MonkeyMoves - Web Application

The web application provides the browser-based Rock Paper Scissors
interface, webcam image submission, REST API, game history, and
statistics dashboard.

Technology
----------

- Python 3.12
- Flask
- PyMongo
- HTML, CSS and JavaScript
- pytest and pytest-flask

The web application communicates with MongoDB to store submitted
rounds and retrieve results produced by the separate ML worker.

Run the complete application using Docker Compose from the
repository root:

    docker compose up --build --wait --wait-timeout 180

Open http://localhost:5000 in a supported web browser.

Testing
-------

Build the web application image:

    docker build -t monkeymoves-web:test ./web-app

Run automated tests with coverage:

    docker run --rm -e COVERAGE_FILE=/tmp/.coverage monkeymoves-web:test python -m pytest -p no:cacheprovider --cov=. --cov-report=term-missing --cov-fail-under=80

The latest verified web test suite contains 52 passing tests with
98.32% code coverage.

Refer to the main README.md for complete setup instructions and
docs/api.md for REST API documentation.