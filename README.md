
[![ML Build and Test](https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys/actions/workflows/ml-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys/actions/workflows/ml-ci.yml)
[![Web Build and Test](https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys/actions/workflows/web-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys/actions/workflows/web-ci.yml)
[![Compose CI](https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys/actions/workflows/compose-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys/actions/workflows/compose-ci.yml)

# MonkeyMoves

MonkeyMoves is an interactive Rock Paper Scissors game that uses machine learning to recognize hand gestures through a webcam. Players compete against a computer opponent by making a rock, paper, or scissors gesture instead of selecting a move manually.

The application captures an image of the player's hand, analyzes it using MediaPipe, determines the winner, and displays the results through a web interface. Players can also view recognition confidence, game history, and statistics.

This project was developed by Team Smart Monkeys for the NYU Software Engineering course.

## Team Members

| Team Member | Contribution |
| --- | --- |
| [Rayyan](https://github.com/RayyanAhmed21) | Machine learning, game logic, interactive gameplay, reliability and integration testing |
| [Biniam](https://github.com/BTSM10) | MongoDB integration, ML worker, database reliability and interrupted-round recovery |
| [Rwan](https://github.com/rz3007) | Flask backend, REST APIs, automated testing and project documentation |
| [Bereket](https://github.com/Bereket-454) | Frontend interface, webcam functionality and dashboard integration |
| [Abel](https://github.com/Abel200595) | Docker infrastructure, continuous integration, container testing and persistence verification |

## Features

- Webcam-based rock, paper, and scissors recognition.
- Interactive player-versus-computer gameplay.
- Machine learning confidence scores.
- Game results and recent round history.
- Scoreboard displaying wins, losses, draws, and total completed rounds.
- Persistent game data stored in MongoDB.
- Automatic recovery of interrupted game rounds.
- Independent web and machine learning test suites.
- Containerized deployment using Docker Compose.

## System Architecture

MonkeyMoves consists of three independent Docker containers that communicate through a shared Docker network.

| Service | Technology | Responsibility |
| --- | --- | --- |
| `web-app` | Python, Flask, HTML, CSS, JavaScript | Provides the game interface, validates image uploads, and exposes REST APIs. |
| `machine-learning-client` | Python, MediaPipe, PyMongo | Recognizes hand gestures, processes pending rounds, and determines game outcomes. |
| `db` | MongoDB | Stores game rounds, recognition results, and timestamps. |

### Application Workflow

1. The player starts their webcam through the browser.
2. The frontend captures a JPEG image of the player's hand.
3. Flask validates the image and creates a pending round in MongoDB.
4. The machine learning worker claims the pending round.
5. MediaPipe analyzes the image and identifies the player's gesture.
6. The computer selects a move and the game logic determines the outcome.
7. The worker saves the result in MongoDB.
8. The frontend polls the Flask API and displays the result, confidence score, history, and statistics.

```mermaid
flowchart TD
    A[Browser and Webcam] -->|JPEG image| B[Flask Web Application]
    B -->|Create pending round| C[(MongoDB)]
    C -->|Claim pending round| D[Machine Learning Worker]
    D --> E[MediaPipe Gesture Recognition]
    E --> F[Rock Paper Scissors Game Logic]
    F -->|Save result| C
    C -->|Retrieve results| B
    B -->|JSON response| A
```

Machine learning inference runs in the ML container rather than the Flask server.

## Getting Started

### Prerequisites

Install the following before running the application:

- [Git](https://git-scm.com/downloads)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) for macOS or Windows, or Docker Engine with the Compose plugin on Linux.
- A modern web browser with webcam support.
- A working webcam.
- An internet connection for the initial Docker image build and model download.

Python dependencies are installed inside the Docker containers. A separate local Python installation is not required when running the application through Docker Compose.

### 1. Clone the Repository

```bash
git clone https://github.com/software-students-fall2026/containerized-app-exercise-smart-monkeys.git
cd containerized-app-exercise-smart-monkeys
```

### 2. Configure Environment Variables

Create a local `.env` file using the provided `.env.example`.

On macOS or Linux:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

The default configuration is:

```env
WEB_PORT=5000
MONGO_DB=monkeymoves
```

| Variable | Default | Description |
| --- | --- | --- |
| `WEB_PORT` | `5000` | Port used to access the web application on the host machine. |
| `MONGO_DB` | `monkeymoves` | MongoDB database name. |
| `MONGO_URI` | Generated by Docker Compose | Internal MongoDB connection URI used by Flask and the ML worker. |

Docker Compose constructs the MongoDB connection URI automatically. With the default settings, it is:

```text
mongodb://db:27017/monkeymoves
```

No external API keys or database credentials are required for the default local development configuration.

The `.env` file should remain local and should not be committed to version control.

### 3. Start the Application

Make sure Docker is running. From the repository root, execute:

```bash
docker compose up --build --wait --wait-timeout 180
```

This command builds and starts all three containers.

The initial build may take several minutes because the machine learning dependencies and gesture recognition model must be downloaded.

Check the container status:

```bash
docker compose ps
```

### 4. Open MonkeyMoves

Open the following address in your browser:

http://localhost:5000

If port 5000 is already in use, change `WEB_PORT` in `.env` to an available port, such as `5001`, and restart the application.

### 5. Play the Game

1. Click **Start Camera**.
2. Allow the browser to access your webcam.
3. Click **Play Round**.
4. Keep one complete hand visible in front of the camera.
5. Make a rock, paper, or scissors gesture and hold it when the interface displays **SHOOT!**
6. Wait for the machine learning worker to process the image.
7. View your recognized gesture, the computer's move, the outcome, and the AI confidence score.
8. Play additional rounds to update the scoreboard and game history.
9. Click **Stop Camera** when finished.

Use good lighting and keep your hand fully visible for better recognition.

## Gesture Recognition

MonkeyMoves uses MediaPipe's gesture recognition model to classify hand gestures.

| Gesture | MediaPipe Category | Minimum Confidence |
| --- | --- | ---: |
| Rock | Closed_Fist | 70% |
| Paper | Open_Palm | 50% |
| Scissors | Victory | 70% |

Paper uses a separately calibrated confidence threshold to improve recognition during gameplay.

A round is rejected when no valid gesture is detected, multiple hands are visible, or recognition confidence falls below the required threshold.

Invalid rounds are recorded in game history but do not affect the scoreboard.

## Database Setup and Persistence

MongoDB runs automatically as the `db` service in Docker Compose.

No starter data or manual database initialization is required. Game records are created when players submit rounds.

The application uses a named Docker volume, `mongo-data`, to preserve database records when containers are stopped or recreated.

To stop the application while preserving game data:

```bash
docker compose down
```

To remove the containers and delete all stored game data:

```bash
docker compose down --volumes
```

**Warning:** Removing the volume permanently deletes the application's stored game history and statistics.

## REST API

The Flask backend exposes the following endpoints:

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/` | Displays the MonkeyMoves game interface. |
| GET | `/health` | Checks Flask and MongoDB connectivity. |
| POST | `/api/rounds` | Submits a JPEG image for processing. |
| GET | `/api/rounds/<round_id>` | Retrieves an individual round's status and results. |
| GET | `/api/rounds` | Retrieves the 20 most recent rounds. |
| GET | `/api/stats` | Retrieves statistics for completed rounds. |

### Image Upload Requirements

- Images must be submitted as multipart form data using the field name `image`.
- Only valid JPEG images are accepted.
- The maximum image size is 1 MiB.
- The maximum decoded image size is 4,000,000 pixels.

A successful submission returns HTTP `202 Accepted` with the round ID and its initial status.

### Round Statuses

| Status | Description |
| --- | --- |
| `pending` | Waiting to be processed by the ML worker. |
| `processing` | Currently being analyzed. |
| `completed` | Successfully recognized and evaluated. |
| `invalid` | No valid gesture was detected. |
| `failed` | Processing could not be completed. |

Interrupted rounds may return from `processing` to `pending` during automatic recovery.

Stored image data is removed when a round reaches a terminal status. Raw images are not included in public round API responses.

## Testing

Both Python subsystems use pytest and enforce a minimum code coverage requirement of 80%.

Run the following commands from the repository root with Docker running.

### Web Application Tests

Build the web application test image:

```bash
docker build -t monkeymoves-web:test ./web-app
```

Run the tests and generate a coverage report:

```bash
docker run --rm -e COVERAGE_FILE=/tmp/.coverage monkeymoves-web:test python -m pytest -p no:cacheprovider --cov=. --cov-report=term-missing --cov-fail-under=80
```

### Machine Learning Tests

Build the machine learning test image:

```bash
docker build -t monkeymoves-ml:test ./machine-learning-client
```

Run the tests and generate a coverage report:

```bash
docker run --rm --network none monkeymoves-ml:test python -m pytest -p no:cacheprovider --cov=. --cov-report=term-missing --cov-fail-under=80
```

### Code Formatting and Linting

The project uses Black for formatting and Pylint for static code analysis.

Run the machine learning code quality checks:

```bash
docker run --rm monkeymoves-ml:test python -m black --check .
docker run --rm monkeymoves-ml:test python -m pylint --persistent=n --recursive=y .
```

Run the web application code quality checks:

```bash
docker run --rm monkeymoves-web:test python -m black --check .
docker run --rm monkeymoves-web:test python -m pylint --persistent=n --recursive=y .
```

### Integration Testing

Integration tests verify communication between the web application, MongoDB, and the machine learning worker.

The integration checks cover:

- HTTP image submission and database storage.
- Gesture recognition and game result processing.
- Result polling, game history, and statistics.
- Database persistence after container recreation.
- Automatic recovery of interrupted rounds.
- Image cleanup and database consistency.
- Timeout handling and database failures.

See the [Docker setup and integration testing guide](docs/docker-setup.md) for detailed instructions.

## Continuous Integration

GitHub Actions automatically builds and tests the application when changes are submitted to or merged into the main branch.

| Workflow | Purpose |
| --- | --- |
| [Web CI](.github/workflows/web-ci.yml) | Builds the Flask image, runs tests, enforces coverage, and verifies database connectivity. |
| [ML CI](.github/workflows/ml-ci.yml) | Builds the ML image, runs tests, enforces coverage, and checks code quality. |
| [Compose CI](.github/workflows/compose-ci.yml) | Verifies full-stack operation, persistence, gesture recognition, and interrupted round recovery. |

## Repository Structure

```text
.
├── .github/workflows/          # Continuous integration workflows
├── docs/                       # Developer documentation
├── integration/                # Full-stack integration tests
├── machine-learning-client/
│   ├── tests/                  # Machine learning unit tests
│   ├── Dockerfile
│   ├── download_model.py       # Gesture recognition model setup
│   ├── game.py                 # Rock Paper Scissors game logic
│   ├── ml_db.py                # ML database operations
│   ├── model.py                # Gesture recognition
│   ├── worker.py               # Background round processing
│   └── requirements.txt
├── web-app/
│   ├── static/                 # JavaScript and CSS
│   ├── templates/              # HTML game interface
│   ├── tests/                  # Flask and database tests
│   ├── app.py                  # Flask routes and REST APIs
│   ├── web_db.py               # Web database operations
│   ├── Dockerfile
│   └── requirements.txt
├── .env.example                # Example environment configuration
├── compose.yaml                # Three-container configuration
└── README.md
```

## Troubleshooting

### Docker Is Not Running

Start Docker Desktop or the Docker Engine before running Compose.

### Port 5000 Is Already in Use

Change the port in `.env`:

```env
WEB_PORT=5001
```

Restart the containers and open http://localhost:5001.

### Webcam Does Not Start

- Allow camera access in your browser.
- Verify that your operating system permits browser camera access.
- Close other applications that may be using the webcam.
- Access the application through localhost.

### Gesture Is Not Recognized

- Use good lighting.
- Keep one complete hand visible.
- Avoid showing multiple hands.
- Hold the gesture steady during image capture.

### Round Remains Pending or Processing

Check whether the ML worker is running:

```bash
docker compose ps
docker compose logs machine-learning-client
```

The worker automatically recovers interrupted processing rounds on startup and after database operation failures.

### Database Connection Problems

Check the application health endpoint:

http://localhost:5000/health

View the container logs:

```bash
docker compose logs db
docker compose logs web-app
```

HTTP `503` indicates that the database is unavailable.

## Known Limitations

- Gesture recognition accuracy depends on lighting, camera quality, and hand positioning.
- The recovery mechanism assumes a single active ML worker.
- Interrupted rounds may be processed more than once before a result is successfully saved.
- Recovery does not detect a worker that hangs indefinitely without restarting or raising an exception.
- The application is designed for local development and classroom demonstration rather than production deployment.

## Developer Workflow

1. Pull the latest changes from `main`.
2. Create a feature branch for your assigned issue.
3. Implement and test your changes.
4. Run the relevant formatting and linting checks.
5. Open a pull request against the team's `main` branch.
6. Request a teammate review.
7. Merge after approval and successful CI checks.

## Additional Documentation

- [REST API Documentation](docs/api.md)
- [Docker Setup and Integration Testing](docs/docker-setup.md)
- [Linting Workflow](docs/lint-workflow.md)
- [Original Project Instructions](instructions.md)
