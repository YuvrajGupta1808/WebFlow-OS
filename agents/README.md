# Agents

Real-time streaming agent backend (WebSocket, text and audio).

## Architecture: one agent, image + audio in → audio out

There is **one agent** (`commentator_agent` in `app/google_search_agent/agent.py`). It is a single multimodal Live API session:

- **Inputs**
  - **Audio:** User’s voice streamed over the WebSocket (binary PCM). The agent hears the user in real time.
  - **Image:** Screenshots of the user’s browser (or camera images) sent as base64 in JSON. The agent “sees” the screen and can comment on it.
  - **Text (optional):** Typed messages sent as JSON for chat-style input.

- **Output**
  - **Audio:** The agent responds with synthesized speech (native audio model), streamed back over the WebSocket so the client can play it. Optionally, output is also transcribed to text for the UI.

So the pipeline is: **one agent** that takes **image + audio** (and optionally text) and produces **audio** (and optional text transcript). No separate “vision” vs “voice” agents; the same agent handles both modalities in a single session.

## Setup

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) recommended

```bash
cd agents
uv sync
```

## Config

Create `app/.env`:

```env
GOOGLE_GENAI_USE_VERTEXAI=FALSE
GOOGLE_API_KEY=your_api_key
# Optional: DEMO_AGENT_MODEL=gemini-2.5-flash-native-audio-preview-12-2025
# Optional: AGENT_MODE=commentator  # or: translation, explanation, reader
```

## Run

From the `app` directory:

```bash
cd app
uv run --project .. uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000
