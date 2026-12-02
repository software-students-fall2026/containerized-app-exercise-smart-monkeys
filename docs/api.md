# MonkeyMoves API Documentation

The MonkeyMoves REST API connects the browser interface to the Flask backend and MongoDB database. Machine learning processing is performed asynchronously by a separate worker.

## Base URL

The default local development URL is:

`http://localhost:5000`

If `WEB_PORT` is changed in `.env`, use the configured port instead.

## Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/` | Render the game interface |
| GET | `/health` | Check application and database readiness |
| POST | `/api/rounds` | Submit a new game round |
| GET | `/api/rounds/<round_id>` | Retrieve an individual round |
| GET | `/api/rounds` | Retrieve the 20 most recent rounds |
| GET | `/api/stats` | Retrieve completed round statistics |

## GET /

Renders the MonkeyMoves game interface using the Flask HTML template.

**Successful response:** HTTP 200 with HTML content.

## GET /health

Checks whether the application can connect to MongoDB.

### Successful Response — 200 OK

```json
{
  "status": "ok"
}
```

### Unavailable Response — 503 Service Unavailable

```json
{
  "status": "unavailable"
}
```

This endpoint checks Flask and database readiness, not gesture recognition accuracy or ML worker availability.

## POST /api/rounds

Submits a webcam image for asynchronous machine learning processing.

### Request Requirements

- Content type: `multipart/form-data`
- Form field: `image`
- File type: JPEG (`image/jpeg`)
- Maximum image size: 1 MiB (1,048,576 bytes)
- Maximum decoded image size: 4,000,000 pixels

The server also validates the actual image contents to reject malformed JPEG files.

### Example Request

```bash
curl -X POST http://localhost:5000/api/rounds \
  -F "image=@gesture.jpg;type=image/jpeg"
```

Replace `gesture.jpg` with the path to an existing JPEG image.

### Successful Response — 202 Accepted

```json
{
  "id": "example-round-id",
  "status": "pending"
}
```

The response indicates that the round was successfully stored. It does not mean that gesture recognition has finished.

Use the returned ID to retrieve the round's processing status and results.

### Error Responses

| HTTP Status | Error |
| --- | --- |
| 400 | Image is required |
| 400 | Only JPEG images are accepted |
| 400 | Invalid JPEG image |
| 413 | Image exceeds 1 MiB limit |
| 413 | Request exceeds upload limit |
| 503 | Database unavailable |

Example:

```json
{
  "error": "Image is required"
}
```

## GET /api/rounds/<round_id>

Retrieves the status and results of an individual game round.

### Example Request

```bash
curl http://localhost:5000/api/rounds/example-round-id
```

Replace `example-round-id` with the ID returned when submitting a round.

### Pending Round — 200 OK

```json
{
  "id": "example-round-id",
  "status": "pending",
  "player_move": null,
  "computer_move": null,
  "confidence": null,
  "outcome": null,
  "error": null,
  "created_at": "2026-12-02T18:00:00+00:00",
  "finished_at": null
}
```

### Completed Round — 200 OK

```json
{
  "id": "example-round-id",
  "status": "completed",
  "player_move": "rock",
  "computer_move": "scissors",
  "confidence": 0.96,
  "outcome": "win",
  "error": null,
  "created_at": "2026-12-02T18:00:00+00:00",
  "finished_at": "2026-12-02T18:00:02+00:00"
}
```

The IDs, timestamps, moves, and confidence values shown above are illustrative examples.

### Response Fields

| Field | Description |
| --- | --- |
| `id` | Unique game round identifier |
| `status` | Current processing status |
| `player_move` | Recognized player gesture |
| `computer_move` | Computer's selected move |
| `confidence` | Machine learning recognition confidence |
| `outcome` | Game outcome: win, loss, or draw |
| `error` | Error message, if applicable |
| `created_at` | Round creation timestamp |
| `finished_at` | Round completion timestamp, when available |

Timestamps are serialized as ISO 8601 UTC strings. Fields that are not yet available may contain `null`.

Raw webcam images are never included in public round responses.

### Error Responses

| HTTP Status | Error |
| --- | --- |
| 404 | Round not found |
| 503 | Database unavailable |

## GET /api/rounds

Returns up to 20 recent game rounds, ordered from newest to oldest.

### Example Request

```bash
curl http://localhost:5000/api/rounds
```

### Example Response — 200 OK

```json
{
  "rounds": [
    {
      "id": "example-round-id",
      "status": "completed",
      "player_move": "rock",
      "computer_move": "scissors",
      "confidence": 0.96,
      "outcome": "win",
      "error": null,
      "created_at": "2026-12-02T18:00:00+00:00",
      "finished_at": "2026-12-02T18:00:02+00:00"
    }
  ]
}
```

If no rounds exist, the API returns:

```json
{
  "rounds": []
}
```

A database failure returns HTTP 503.

## GET /api/stats

Returns aggregate statistics for completed game rounds.

### Example Request

```bash
curl http://localhost:5000/api/stats
```

### Example Response — 200 OK

```json
{
  "wins": 5,
  "losses": 3,
  "draws": 2,
  "total": 10
}
```

Pending, processing, invalid, and failed rounds are excluded from these statistics.

When no completed rounds exist, all values are zero.

A database failure returns HTTP 503.

## Round Lifecycle

| Status | Description |
| --- | --- |
| `pending` | Waiting for the ML worker |
| `processing` | Claimed by the ML worker |
| `completed` | Gesture recognized and game outcome calculated |
| `invalid` | No valid gesture detected |
| `failed` | An error occurred during processing |

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> processing
    processing --> completed
    processing --> invalid
    processing --> failed
    processing --> pending: Recovery
    completed --> [*]
    invalid --> [*]
    failed --> [*]
```

The frontend polls the individual round endpoint until a terminal status is returned.

The terminal statuses are `completed`, `invalid`, and `failed`.

Interrupted processing rounds may return to `pending` during automatic worker recovery.

## Image Handling

Webcam images are temporarily stored in MongoDB for processing by the machine learning worker.

Images are removed from the stored round document when processing reaches a terminal status. Game results and associated metadata remain available.

## Error Handling

API errors are returned as JSON objects containing an `error` field, except for the health endpoint, which returns a `status` field.

Clients should check the HTTP response status before processing the response.

## Related Documentation

- [Project README](../README.md)
- [Docker Setup and Integration Testing](docker-setup.md)
