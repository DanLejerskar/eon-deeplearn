# EON DeepLearn™ - Long-form Educational Content Engine

**Version 1.0 | January 2026**

An automated system for converting EON Reality's Virtual Campus curriculum into long-form YouTube educational content at scale.

## Overview

EON DeepLearn transforms 9,000+ educational topics into 6-hour deep-dive videos optimized for passive learning, background listening, and sleep learning. Production costs of $3.50-7.50 per video enable full library conversion for approximately $50,000-75,000.

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│    Content      │     │     Script      │     │     Voice       │
│   Ingestion     │────▶│   Generation    │────▶│   Synthesis     │
│ (Virtual Campus)│     │   (Claude API)  │     │ (Coqui XTTS v2) │
└─────────────────┘     └─────────────────┘     └─────────────────┘
                                                         │
                                                         ▼
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│     Output      │     │     Visual      │     │                 │
│   Publishing    │◀────│    Assembly     │◀────│    Audio Files  │
│  (YouTube API)  │     │    (FFmpeg)     │     │                 │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

## Quick Start

### 1. Install Dependencies

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install requirements
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp config/.env.example config/.env
# Edit config/.env with your API keys
```

### 3. Run Single Video (Manual)

```bash
# Process a single topic
python -m src.orchestration.run_single --topic-id "welding-safety-101"
```

### 4. Run Full Pipeline (Celery)

```bash
# Start Redis
docker run -d -p 6379:6379 redis:alpine

# Start Celery worker
celery -A src.orchestration.celery_app worker --loglevel=info

# Start Celery beat (scheduler)
celery -A src.orchestration.celery_app beat --loglevel=info

# Submit batch job
python -m src.orchestration.submit_batch --topics-file data/topics/batch.json
```

## Project Structure

```
eon-deeplearn/
├── src/
│   ├── ingestion/          # Virtual Campus API integration
│   ├── script_gen/         # Claude API script generation
│   ├── voice_synthesis/    # Coqui XTTS v2 audio generation
│   ├── visual_assembly/    # FFmpeg video composition
│   ├── publishing/         # YouTube API upload
│   ├── orchestration/      # Celery pipeline coordination
│   └── utils/              # Shared utilities
├── config/                 # Configuration files
├── data/                   # Working data directories
│   ├── topics/            # Input topic JSON files
│   ├── scripts/           # Generated scripts
│   ├── audio/             # Generated audio files
│   ├── images/            # Generated/sourced images
│   └── videos/            # Final video outputs
├── docs/                   # Documentation
└── tests/                  # Unit and integration tests
```

## Configuration

See `config/.env.example` for all configuration options:

- `ANTHROPIC_API_KEY` - Claude API key for script generation
- `OPENAI_API_KEY` - DALL-E 3 API key for image generation (optional)
- `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET` - YouTube Data API credentials
- `REDIS_URL` - Redis connection for Celery
- `GPU_PROVIDER` - runpod | lambda | local

## Cost Estimates

| Component | Cost per 6hr Video | Notes |
|-----------|-------------------|-------|
| Claude API (script) | $2.00 - $4.00 | ~90K words output |
| Coqui XTTS v2 (GPU) | $0.50 - $1.00 | ~3hr on RTX 4090 |
| Image generation | $0.04 - $0.50 | 5-10 images per video |
| FFmpeg encoding | $0.10 - $0.20 | ~20 min CPU |
| Storage & transfer | $0.20 - $0.30 | ~4GB per video |
| **TOTAL** | **$3.50 - $7.50** | Conservative: $5/video |

## License

Proprietary - EON Reality Inc.
