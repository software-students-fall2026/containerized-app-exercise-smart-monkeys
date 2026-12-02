MonkeyMoves - Machine Learning Client

The machine learning client processes webcam images submitted through
the Flask web application. It uses MediaPipe to recognize rock, paper
and scissors gestures, determines game outcomes, and stores the results
in MongoDB.

Environment
-----------

The Docker image uses Python 3.12 and installs dependencies from
requirements.txt. The gesture recognition model is downloaded and
verified using SHA-256 during the image build.

Do not commit the downloaded model or local Python environments.

Gesture Recognition
-------------------

Supported MediaPipe gesture categories:

- Closed_Fist: Rock
- Open_Palm: Paper
- Victory: Scissors

Minimum recognition confidence:

- Rock: 70%
- Paper: 50%
- Scissors: 70%

Unsupported gestures, insufficient confidence, no detected hands,
and multiple detected hands are rejected.

Runtime
-------

The default Docker command starts the persistent ML worker using:

    python -m worker

The worker claims pending rounds from MongoDB, performs recognition,
determines the outcome, and stores the completed result.

Interrupted processing rounds are automatically recovered on worker
startup and after database operation failures.

Use the full Docker Compose configuration for normal application usage.

Testing
-------

From the repository root, build the ML image:

    docker build -t monkeymoves-ml:test ./machine-learning-client

Run automated tests with coverage:

    docker run --rm --network none monkeymoves-ml:test python -m pytest -p no:cacheprovider --cov=. --cov-report=term-missing --cov-fail-under=80

Run formatting and linting checks:

    docker run --rm monkeymoves-ml:test python -m black --check .
    docker run --rm monkeymoves-ml:test python -m pylint --persistent=n --recursive=y .

The test suite covers gesture recognition, game logic, image validation,
database operations, model downloading, worker recovery, and real gesture
images.

The latest verified ML test suite contains 111 passing tests with
98.68% code coverage, exceeding the required minimum of 80%.

For full application setup, environment configuration, integration
testing and troubleshooting, refer to the project README.md and
docs/docker-setup.md.