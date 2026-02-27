# WebFlow OS

An AI-powered workspace combining autonomous browsing, deep research, real-time voice interactions, and emotion-aware responses.

## Features

### Core Capabilities

- **Yutori Browsing** - Cloud browser automation that navigates websites, extracts data, and completes tasks autonomously
- **Research Tasks** - Deep multi-source research with comprehensive reports and analysis across the web
- **Tavily Search** - AI-optimized web search with intelligent filtering and AI-generated answers
- **Tavily Extract** - Extract and parse clean, structured content from any webpage for AI processing
- **Emotion Detection** - Real-time emotion analysis powered by Modulate Velma-2 that adapts AI responses to your mood
- **Real-Time Voice** - Natural voice conversations with streaming responses and live transcription
- **Persistent Memory** - AI remembers context across sessions for personalized interactions
- **Screen Sharing** - Share your screen for visual context and collaborative problem-solving

### Use Cases

- **Market Research** - Automate competitive analysis, gather pricing data, and monitor industry trends
- **Lead Generation** - Browse company websites, extract contact info, and build prospect lists automatically
- **Content Curation** - Search, extract, and summarize articles from across the web
- **Price Monitoring** - Track product prices across e-commerce sites
- **Academic Research** - Deep research on topics with multi-source analysis
- **Customer Support** - Emotion-aware AI that adapts tone based on user sentiment

### Who Is This For?

- **Startup Founders** - Automate research and competitor analysis without hiring a team
- **Sales Teams** - Generate leads, research prospects, and prepare for calls with AI-powered insights
- **Content Creators** - Research topics and gather sources for articles and videos
- **Researchers** - Conduct deep web research with comprehensive analysis
- **Developers** - Automate browser testing, scrape documentation, and build AI-powered workflows
- **Product Managers** - Gather user feedback, analyze competitors, and research market opportunities

## Tech Stack

- **Frontend**: React + Vite
- **Backend**: Python (FastAPI)
- **Voice AI**: Google Gemini Live API / ADK
- **Emotion Detection**: Modulate Velma-2 STT
- **Web Search**: Tavily API
- **Browser Automation**: Yutori API, Playwright
- **Cloud**: Google Cloud

## Project Structure

```
├── agents/
│   └── app/
│       ├── frontend/          # React frontend
│       ├── chat_agent/        # Chat agent implementation
│       ├── chatkit_integration/  # ChatKit server
│       ├── tavily_tools_adk.py   # Tavily search/extract tools
│       ├── yutori_tools.py       # Yutori browsing/research tools
│       ├── velma_stt_service.py  # Emotion detection service
│       ├── browser_service.py    # Browser automation
│       └── main.py               # Main application entry
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.12+
- Node.js 18+
- API Keys:
  - `GOOGLE_API_KEY` - Gemini API
  - `TAVILY_API_KEY` - Tavily search
  - `YUTORI_API_KEY` - Yutori browsing
  - `VELMA_API_KEY` - Modulate emotion detection
  - `OPENAI_API_KEY` - OpenAI (for instruction generation)

### Installation

1. Clone the repository
```bash
git clone <repo-url>
cd webflow-os
```

2. Install Python dependencies
```bash
cd agents
uv sync
```

3. Install frontend dependencies
```bash
cd agents/app/frontend
npm install
```

4. Set up environment variables
```bash
cp agents/app/.env.example agents/app/.env
# Edit .env with your API keys
```

### Running the Application

1. Start the backend server
```bash
cd agents
uv run python -m app.main
```

2. Start the frontend (in a separate terminal)
```bash
cd agents/app/frontend
npm run dev
```

3. Open http://localhost:5173 in your browser

## API Integrations

### Tavily API
- `tavily_search` - AI-optimized web search with answers
- `tavily_extract` - Extract content from URLs
- `tavily_crawl` - Crawl websites and extract content

### Yutori API
- `n1 browsing` - Open Chromium browser and starts browsing
- `create_browsing_task` - Launch cloud browser for web tasks
- `create_research_task` - Deep multi-source research

### Modulate Velma-2
- Real-time speech-to-text with emotion detection
- Supports: Happy, Sad, Angry, Fearful, Surprised, Disgusted, Neutral

## License

MIT
