const video = document.getElementById("webcam");
const cameraStatus = document.getElementById("camera-status");

const startButton = document.getElementById("start-camera");
const playButton = document.getElementById("play-round");
const stopButton = document.getElementById("stop-camera");
const canvas = document.getElementById("capture-canvas");

const MAX_IMAGE_SIZE = 1024 * 1024;
const POLL_INTERVAL_MS = 1000;
const ROUND_TIMEOUT_MS = 45000;
const REQUEST_TIMEOUT_MS = 10000;

const COUNTDOWN_INTERVAL_MS = 800;

const demoMode =
    new URLSearchParams(window.location.search).get("demo") === "1";

let cameraStream = null;
let isPlaying = false;
let isStarting = false;

function delay(milliseconds) {
    return new Promise(resolve => {
        setTimeout(resolve, milliseconds);
    });
}

function updateControls() {
    const cameraReady = Boolean(cameraStream?.active);

    startButton.disabled =
        demoMode || cameraReady || isStarting || isPlaying;

    playButton.disabled =
        demoMode || !cameraReady || isStarting || isPlaying;

    stopButton.disabled =
        !cameraReady || isStarting || isPlaying;
}

// Start the camera once and reuse it between rounds.
async function startCamera() {
    if (cameraStream || isStarting || isPlaying || demoMode) {
        return;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
        cameraStatus.textContent =
            "Camera access requires localhost or HTTPS.";
        return;
    }

    isStarting = true;
    updateControls();

    cameraStatus.textContent = "Requesting camera permission...";

    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false
        });

        cameraStream = stream;
        video.srcObject = stream;

        for (const track of stream.getVideoTracks()) {
            track.addEventListener("ended", () => {
                if (cameraStream === stream) {
                    stopCamera();
                    cameraStatus.textContent = "Camera disconnected.";
                }
            });
        }

        await video.play();

        cameraStatus.textContent =
            "Camera ready! Press Play Round.";

    } catch (error) {
        stopCamera();

        if (error.name === "NotAllowedError") {
            cameraStatus.textContent = "Camera permission denied.";
        } else if (error.name === "NotFoundError") {
            cameraStatus.textContent = "No camera found.";
        } else {
            cameraStatus.textContent = "Unable to start the camera.";
        }

        console.error("Camera error:", error);

    } finally {
        isStarting = false;
        updateControls();
    }
}

function stopCamera() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }

    video.srcObject = null;

    if (!isPlaying) {
        cameraStatus.textContent = "Camera stopped.";
    }

    updateControls();
}

// Capture one JPEG without drawing overlays onto the image.
async function captureGesture() {
    if (!cameraStream?.active || video.readyState < 2) {
        throw new Error("Camera is not ready.");
    }

    if (!video.videoWidth || !video.videoHeight) {
        throw new Error("No camera frame available.");
    }

    const scale = Math.min(
        1,
        960 / Math.max(video.videoWidth, video.videoHeight)
    );

    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);

    const context = canvas.getContext("2d");

    if (!context) {
        throw new Error("Unable to capture an image.");
    }

    context.drawImage(
        video,
        0,
        0,
        canvas.width,
        canvas.height
    );

    for (const quality of [0.85, 0.7, 0.5, 0.3]) {
        const blob = await new Promise(resolve => {
            canvas.toBlob(resolve, "image/jpeg", quality);
        });

        if (blob && blob.size <= MAX_IMAGE_SIZE) {
            return blob;
        }
    }

    throw new Error("Image exceeds the 1 MiB limit.");
}

// Perform one complete countdown and game round.
async function playRound() {
    if (isPlaying || !cameraStream?.active || demoMode) {
        return;
    }

    isPlaying = true;
    updateControls();

    playButton.textContent = "Playing...";

    playerMoveElement.textContent = "Waiting for your move";
    computerMoveElement.textContent = "?";
    confidenceElement.textContent = "AI Confidence: —";
    delete outcomeElement.dataset.result;

    roundMessageElement.textContent =
        "Prepare your hand gesture.";

    try {
        for (const word of ["ROCK...", "PAPER...", "SCISSORS..."]) {
            if (!cameraStream?.active) {
                throw new Error("Camera disconnected.");
            }

            outcomeElement.textContent = word;
            cameraStatus.textContent = "Get your move ready!";

            await delay(COUNTDOWN_INTERVAL_MS);
        }

        outcomeElement.textContent = "SHOOT!";
        cameraStatus.textContent = "Hold your gesture steady.";

        await delay(COUNTDOWN_INTERVAL_MS);

        const imageBlob = await captureGesture();

        if (!cameraStream?.active) {
            throw new Error("Camera disconnected.");
        }

        outcomeElement.textContent = "Analyzing...";
        roundMessageElement.textContent =
            "The AI is recognizing your gesture.";

        await submitGesture(imageBlob);

    } catch (error) {
        outcomeElement.textContent = "Round unavailable";
        roundMessageElement.textContent = error.message;
        cameraStatus.textContent = error.message;

        console.error("Game error:", error);

    } finally {
        isPlaying = false;
        playButton.textContent = "Play Again";
        updateControls();
    }
}

startButton.addEventListener("click", startCamera);
playButton.addEventListener("click", playRound);
stopButton.addEventListener("click", stopCamera);

window.addEventListener("pagehide", stopCamera);

updateControls();

// ========================================
// REAL FLASK API
// ========================================

// Send a request to Flask with a timeout
async function apiRequest(url, options = {}) {
    const controller = new AbortController();

    const timeout = setTimeout(() => {
        controller.abort();
    }, REQUEST_TIMEOUT_MS);

    try {
        const response = await fetch(url, {
            ...options,
            signal: controller.signal
        });

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error(
                "Invalid server response. Open the app through Flask on port 5000."
            );
        }

        if (!response.ok) {
            throw new Error(
                data.error || `Server error: ${response.status}`
            );
        }

        return data;

    } catch (error) {
        if (error.name === "AbortError") {
            throw new Error("Server request timed out.");
        }

        if (error instanceof TypeError) {
            throw new Error(
                "Cannot connect to the Flask server. Check that the application is running."
            );
        }

        throw error;

    } finally {
        clearTimeout(timeout);
    }
}

// Wait for the machine learning worker
async function waitForRound(roundId) {
    const deadline = Date.now() + ROUND_TIMEOUT_MS;

    while (Date.now() < deadline) {
        const round = await apiRequest(
            `/api/rounds/${encodeURIComponent(roundId)}`
        );

        renderRound(round);

        if (["completed", "invalid", "failed"].includes(round.status)) {
            return round;
        }

        if (!["pending", "processing"].includes(round.status)) {
            throw new Error("Unexpected round status from server.");
        }

        cameraStatus.textContent =
            "AI is analyzing your hand gesture...";

        const remaining = deadline - Date.now();

        if (remaining <= 0) {
            break;
        }

        await new Promise(resolve => {
            setTimeout(
                resolve,
                Math.min(POLL_INTERVAL_MS, remaining)
            );
        });
    }

    throw new Error(
        "The round timed out. It may still be processing."
    );
}

// Refresh scoreboard and history from the database
async function refreshDashboard() {
    const [statsResult, historyResult] = await Promise.allSettled([
        apiRequest("/api/stats"),
        apiRequest("/api/rounds")
    ]);

    if (statsResult.status === "fulfilled") {
        renderStats(statsResult.value);
    } else {
        console.error(
            "Could not load statistics:",
            statsResult.reason
        );
    }

    if (historyResult.status === "fulfilled") {
        renderHistory(historyResult.value.rounds);
    } else {
        console.error(
            "Could not load game history:",
            historyResult.reason
        );

        const historyList =
            document.getElementById("round-history");

        const message = document.createElement("li");
        message.textContent = "Unable to load game history.";

        historyList.replaceChildren(message);
    }
}

// Submit a captured JPEG to the real backend

// Submit exactly one captured frame for each game round.
async function submitGesture(imageBlob) {

    const formData = new FormData();

    formData.append(
        "image",
        imageBlob,
        "gesture.jpg"
    );

    const submission = await apiRequest("/api/rounds", {
        method: "POST",
        body: formData
    });

    if (!submission.id) {
        throw new Error("Server did not return a round ID.");
    }

    let round;

    try {
        round = await waitForRound(submission.id);
    } catch (error) {
        throw new Error(
            `${error.message} Check game history before playing again.`
        );
    }

    await refreshDashboard();

    if (round.status === "completed") {
        cameraStatus.textContent =
            "Round complete! Ready to play again.";
    } else {
        cameraStatus.textContent =
            round.error ||
            "Gesture not recognized. Please try again.";
    }

    return round;
}

// ========================================
// GAME DASHBOARD
// ========================================

const playerMoveElement =
    document.getElementById("player-move");

const computerMoveElement =
    document.getElementById("computer-move");

const outcomeElement =
    document.getElementById("round-outcome");

const confidenceElement =
    document.getElementById("confidence");

const roundMessageElement =
    document.getElementById("round-message");

// Format hand gestures for display
function formatMove(move) {
    if (!move) {
        return "—";
    }

    const symbols = {
        rock: "✊",
        paper: "✋",
        scissors: "✌️"
    };

    const name = String(move).toLowerCase();

    return `${symbols[name] || ""} ${name}`.trim();
}

// Display the latest round
function renderRound(round) {
    outcomeElement.dataset.result = round.status === "completed" ? round.outcome || "" : "";

    if (["pending", "processing"].includes(round.status)) {
        outcomeElement.textContent = "Analyzing...";
        cameraStatus.textContent = "AI is analyzing your hand gesture...";
        roundMessageElement.textContent =
            "The AI is recognizing your gesture.";
        return;
    }

    if (round.status !== "completed") {
        playerMoveElement.textContent = "—";
        computerMoveElement.textContent = "?";

        outcomeElement.textContent =
            round.error || "Round unavailable";

        roundMessageElement.textContent =
            "Please try again.";

        confidenceElement.textContent = "AI Confidence: —";

        return;
    }

    playerMoveElement.textContent =
        formatMove(round.player_move);

    computerMoveElement.textContent =
        formatMove(round.computer_move);

    const outcomes = {
        win: "🎉 You Win!",
        loss: "😅 Computer Wins!",
        draw: "🤝 It's a Draw!"
    };

    outcomeElement.textContent =
        outcomes[round.outcome] || "Unknown result";

    roundMessageElement.textContent =
        "Round complete!";

    confidenceElement.textContent =
        typeof round.confidence === "number"
            ? `AI Confidence: ${(round.confidence * 100).toFixed(1)}%`
            : "AI Confidence: —";
}

// Display wins, losses, draws, and total
function renderStats(stats) {
    for (const key of ["wins", "losses", "draws", "total"]) {
        const element =
            document.getElementById(`stat-${key}`);

        if (element) {
            element.textContent =
                typeof stats[key] === "number"
                    ? stats[key]
                    : "—";
        }
    }
}

// Display the most recent rounds
function renderHistory(rounds) {
    const historyList =
        document.getElementById("round-history");

    historyList.replaceChildren();

    if (!Array.isArray(rounds) || rounds.length === 0) {
        const empty = document.createElement("li");
        empty.textContent = "No rounds played yet.";

        historyList.appendChild(empty);
        return;
    }

    rounds.forEach(round => {
        const item = document.createElement("li");

        if (round.status === "completed") {
            item.textContent =
                `${formatMove(round.player_move)} vs ` +
                `${formatMove(round.computer_move)} — ` +
                `${String(round.outcome || "unknown").toUpperCase()}`;
        } else {
            item.textContent =
                `Round ${String(round.id || "").slice(0, 8)}: ` +
                `${round.status || "unknown"}`;
        }

        historyList.appendChild(item);
    });
}

// ========================================
// INITIAL DASHBOARD LOADING
// ========================================

// Sample data is only shown when ?demo=1 is in the URL.
// It is never presented as a real AI result.
if (demoMode) {
    renderRound({
        status: "completed",
        player_move: "rock",
        computer_move: "scissors",
        outcome: "win",
        confidence: 0.95
    });

    renderStats({
        wins: 3,
        losses: 1,
        draws: 1,
        total: 5
    });

    renderHistory([
        {
            status: "completed",
            player_move: "rock",
            computer_move: "scissors",
            outcome: "win"
        },
        {
            status: "completed",
            player_move: "paper",
            computer_move: "paper",
            outcome: "draw"
        },
        {
            status: "completed",
            player_move: "scissors",
            computer_move: "rock",
            outcome: "loss"
        }
    ]);

    roundMessageElement.textContent =
        "DEMO PREVIEW ONLY — Sample data, not a real game.";

} else {
    // Load actual history and stats from Flask.
    refreshDashboard();
}
