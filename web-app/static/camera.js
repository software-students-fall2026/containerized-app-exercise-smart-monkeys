
const video = document.getElementById("webcam");
const cameraStatus = document.getElementById("camera-status");

const startButton = document.getElementById("start-camera");
const captureButton = document.getElementById("capture-btn");
const submitButton = document.getElementById("submit-gesture");
const stopButton = document.getElementById("stop-camera");

const canvas = document.getElementById("capture-canvas");
const capturedImage = document.getElementById("captured-image");

const MAX_IMAGE_SIZE = 1024 * 1024; // 1 MiB
const POLL_INTERVAL_MS = 1000;
const ROUND_TIMEOUT_MS = 45000;
const REQUEST_TIMEOUT_MS = 10000;

const demoMode =
    new URLSearchParams(window.location.search).get("demo") === "1";

let cameraStream = null;
let capturedImageBlob = null;
let capturedImageUrl = null;
let isSubmitting = false;

// ========================================
// CAMERA CONTROLS
// ========================================

// Start the webcam
async function startCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
        cameraStatus.textContent =
            "Camera access requires localhost or HTTPS and a supported browser.";
        return;
    }

    startButton.disabled = true;
    cameraStatus.textContent = "Requesting camera permission...";

    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false
        });

        video.srcObject = cameraStream;
        await video.play();

        cameraStatus.textContent = "Camera is ready!";
        captureButton.disabled = isSubmitting;
        stopButton.disabled = false;

    } catch (error) {
        stopCamera();

        if (error.name === "NotAllowedError") {
            cameraStatus.textContent =
                "Camera permission denied. Please allow camera access.";
        } else if (error.name === "NotFoundError") {
            cameraStatus.textContent =
                "No camera was found on this device.";
        } else {
            cameraStatus.textContent =
                "Unable to start camera. Please try again.";
        }

        console.error("Camera error:", error);
    }
}

// Stop the webcam and release the device
function stopCamera() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }

    video.srcObject = null;

    startButton.disabled = false;
    captureButton.disabled = true;
    stopButton.disabled = true;

    if (!isSubmitting) {
        cameraStatus.textContent = "Camera stopped.";
    }
}

startButton.addEventListener("click", startCamera);
stopButton.addEventListener("click", stopCamera);

// Release the camera when leaving the page
window.addEventListener("pagehide", () => {
    stopCamera();

    if (capturedImageUrl) {
        URL.revokeObjectURL(capturedImageUrl);
        capturedImageUrl = null;
    }
});

// ========================================
// GESTURE CAPTURE
// ========================================

// Capture a single webcam frame as JPEG
async function captureGesture() {
    if (isSubmitting) {
        return;
    }

    if (!cameraStream || !video.videoWidth) {
        cameraStatus.textContent = "Start the camera first.";
        return;
    }

    captureButton.disabled = true;
    submitButton.disabled = true;

    // Prevent submitting an older image if capture fails
    capturedImageBlob = null;

    try {
        // Resize image while preserving proportions
        const scale = Math.min(1, 960 / video.videoWidth);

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

        let imageBlob = null;

        // Compress JPEG until it fits within 1 MiB
        for (const quality of [0.85, 0.7, 0.5, 0.3]) {
            const blob = await new Promise(resolve => {
                canvas.toBlob(resolve, "image/jpeg", quality);
            });

            if (blob && blob.size <= MAX_IMAGE_SIZE) {
                imageBlob = blob;
                break;
            }
        }

        if (!imageBlob) {
            throw new Error(
                "Image exceeds the 1 MiB limit. Please try again."
            );
        }

        // Store image for the real API request
        capturedImageBlob = imageBlob;

        if (capturedImageUrl) {
            URL.revokeObjectURL(capturedImageUrl);
        }

        capturedImageUrl = URL.createObjectURL(imageBlob);

        capturedImage.src = capturedImageUrl;
        capturedImage.hidden = false;

        submitButton.disabled = false;

        cameraStatus.textContent =
            "Gesture captured successfully! Ready to submit.";

        console.log(
            "Captured JPEG size:",
            imageBlob.size,
            "bytes"
        );

    } catch (error) {
        cameraStatus.textContent = error.message;
        console.error("Capture error:", error);

    } finally {
        captureButton.disabled = !cameraStream || isSubmitting;
    }
}

captureButton.addEventListener("click", captureGesture);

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
        "The round timed out. Capture a new gesture and try again."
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
async function submitGesture() {
    if (isSubmitting) {
        return;
    }

    if (!capturedImageBlob) {
        cameraStatus.textContent = "Capture a gesture first.";
        return;
    }

    if (demoMode) {
        cameraStatus.textContent =
            "Demo preview only. Open the Flask app at localhost:5000 to play.";
        return;
    }

    isSubmitting = true;
    submitButton.disabled = true;
    captureButton.disabled = true;

    cameraStatus.textContent = "Submitting your gesture...";

    let submissionAccepted = false;

    try {
        const formData = new FormData();

        formData.append(
            "image",
            capturedImageBlob,
            "gesture.jpg"
        );

        // POST the real image to Flask
        const submission = await apiRequest("/api/rounds", {
            method: "POST",
            body: formData
        });

        if (!submission.id) {
            throw new Error(
                "Server did not return a round ID."
            );
        }

        submissionAccepted = true;

        cameraStatus.textContent =
            "Gesture submitted. Waiting for AI...";

        // Poll until the ML worker finishes
        const round = await waitForRound(submission.id);

        // Refresh history and stats for terminal results
        await refreshDashboard();

        if (round.status === "completed") {
            cameraStatus.textContent =
                "Round completed! See your result below.";
        } else {
            cameraStatus.textContent =
                round.error ||
                "Gesture not recognized. Capture a new gesture and retry.";
        }

    } catch (error) {
        cameraStatus.textContent = error.message;
        console.error("Game error:", error);

        // A submitted round might still be processing.
        if (submissionAccepted) {
            roundMessageElement.textContent =
                "Result unavailable. Refresh the page to check history.";
        }

    } finally {
        isSubmitting = false;
        captureButton.disabled = !cameraStream;

        // Avoid accidentally submitting the same round twice.
        if (submissionAccepted) {
            capturedImageBlob = null;
        }

        submitButton.disabled =
            submissionAccepted || !capturedImageBlob;
    }
}

submitButton.addEventListener("click", submitGesture);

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
    roundMessageElement.textContent =
        `Round status: ${round.status || "unknown"}`;

    if (round.status !== "completed") {
        playerMoveElement.textContent = "—";
        computerMoveElement.textContent = "—";

        outcomeElement.textContent =
            round.error || "Waiting for result...";

        confidenceElement.textContent =
            "AI Confidence: —";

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
