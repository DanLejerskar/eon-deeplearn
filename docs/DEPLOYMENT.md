# EON DeepLearn Deployment Guide

This guide covers deploying EON DeepLearn for production use, including GPU cloud setup on RunPod and Lambda Labs.

## Table of Contents

1. [Quick Start (Local Development)](#quick-start-local-development)
2. [Production Architecture](#production-architecture)
3. [RunPod Deployment](#runpod-deployment)
4. [Lambda Labs Deployment](#lambda-labs-deployment)
5. [Celery Worker Setup](#celery-worker-setup)
6. [YouTube API Setup](#youtube-api-setup)
7. [Monitoring & Maintenance](#monitoring--maintenance)

---

## Quick Start (Local Development)

### Prerequisites

- Python 3.10+
- FFmpeg
- Redis (for Celery)
- CUDA-compatible GPU (optional, for real TTS)

### Installation

```bash
# Clone repository
git clone https://github.com/eonreality/eon-deeplearn.git
cd eon-deeplearn

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: .\venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp config/.env.example config/.env
# Edit config/.env with your API keys
```

### Run Single Topic (Mock Mode)

```bash
# Process a topic with mock TTS and mock YouTube upload
python -m src.orchestration.pipeline welding-safety-101 --mock-tts --mock-publish

# This will:
# 1. Load mock topic data
# 2. Generate real script via Claude API
# 3. Create mock audio (silent file)
# 4. Generate placeholder images
# 5. Assemble video with FFmpeg
# 6. Simulate YouTube upload
```

### Run with Real TTS (Requires GPU)

```bash
# With CUDA GPU available
python -m src.orchestration.pipeline welding-safety-101 --mock-publish

# This uses Coqui XTTS v2 for real voice synthesis
```

---

## Production Architecture

```
                                    ┌─────────────────┐
                                    │   Redis Queue   │
                                    │   (Broker)      │
                                    └────────┬────────┘
                                             │
           ┌─────────────────────────────────┼─────────────────────────────────┐
           │                                 │                                 │
           ▼                                 ▼                                 ▼
┌──────────────────┐            ┌──────────────────┐            ┌──────────────────┐
│   CPU Worker     │            │   GPU Worker     │            │  Upload Worker   │
│   (Any VPS)      │            │   (RunPod)       │            │  (Any VPS)       │
│                  │            │                  │            │                  │
│ - Ingestion      │            │ - Voice Synth    │            │ - YouTube API    │
│ - Script Gen     │            │ - Image Gen      │            │ - Metadata       │
│ - Video Assembly │            │                  │            │                  │
└──────────────────┘            └──────────────────┘            └──────────────────┘
```

### Component Requirements

| Component | Specs | Estimated Cost |
|-----------|-------|----------------|
| Redis | 1GB RAM | $5-10/month |
| CPU Worker | 4 vCPU, 8GB RAM | $20-40/month |
| GPU Worker | RTX 4090, 24GB VRAM | $0.30-0.50/hour |
| Storage | 100GB+ SSD | $10-20/month |

---

## RunPod Deployment

RunPod provides on-demand GPU instances ideal for voice synthesis.

### 1. Create RunPod Account

1. Sign up at [runpod.io](https://runpod.io)
2. Add billing information
3. Generate API key from Settings > API Keys

### 2. Create GPU Pod Template

```bash
# Using RunPod CLI
pip install runpod

# Create template
runpod template create \
  --name "eon-deeplearn-gpu" \
  --image "pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime" \
  --gpu-type "NVIDIA RTX 4090" \
  --volume-size 50 \
  --ports "8888,6379"
```

### 3. Pod Setup Script

Create a startup script (`runpod_setup.sh`):

```bash
#!/bin/bash

# Update system
apt-get update && apt-get install -y ffmpeg git redis-server

# Clone repository
git clone https://github.com/eonreality/eon-deeplearn.git /workspace/eon-deeplearn
cd /workspace/eon-deeplearn

# Install Python dependencies
pip install -r requirements.txt

# Download TTS model (cached to volume)
python -c "from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/xtts_v2')"

# Start Redis
redis-server --daemonize yes

# Start Celery GPU worker
celery -A src.orchestration.celery_app worker \
  --loglevel=info \
  --queues=gpu \
  --concurrency=1 \
  --hostname=gpu-worker@%h
```

### 4. Start GPU Pod on Demand

```python
import runpod

runpod.api_key = "your_api_key"

# Start pod when needed
pod = runpod.create_pod(
    name="deeplearn-gpu-worker",
    image_name="pytorch/pytorch:2.1.0-cuda12.1-cudnn8-runtime",
    gpu_type_id="NVIDIA RTX 4090",
    volume_in_gb=50,
    docker_args="bash /workspace/runpod_setup.sh",
)

# Stop when done to save costs
runpod.stop_pod(pod["id"])
```

### 5. Auto-scaling Configuration

For production, use RunPod's serverless feature:

```python
# serverless_handler.py
import runpod
from src.voice_synthesis import CoquiXTTSEngine

def handler(event):
    """RunPod serverless handler for TTS."""
    script_text = event["input"]["script_text"]
    output_path = event["input"]["output_path"]

    engine = CoquiXTTSEngine()
    result = engine.synthesize(script_text, output_path)

    return {"output": str(result.file_path)}

runpod.serverless.start({"handler": handler})
```

---

## Lambda Labs Deployment

Lambda Labs offers GPU cloud instances with simpler pricing.

### 1. Create Lambda Account

1. Sign up at [lambdalabs.com](https://lambdalabs.com/cloud)
2. Add SSH key for instance access
3. Generate API key

### 2. Launch Instance

```bash
# Using Lambda CLI
pip install lambda-cloud

# List available instances
lambda instances list-available

# Launch RTX 4090 instance
lambda instances launch \
  --instance-type "gpu_1x_rtx4090" \
  --region "us-west-1" \
  --ssh-key-name "your-key"
```

### 3. Instance Setup

SSH into the instance and run:

```bash
#!/bin/bash

# Clone and setup
git clone https://github.com/eonreality/eon-deeplearn.git
cd eon-deeplearn

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Install FFmpeg
sudo apt-get update && sudo apt-get install -y ffmpeg redis-server

# Configure environment
cp config/.env.example config/.env
nano config/.env  # Add your API keys

# Start services
redis-server --daemonize yes

# Start GPU worker
celery -A src.orchestration.celery_app worker \
  --loglevel=info \
  --queues=gpu \
  --concurrency=1
```

### 4. Cost Optimization

Lambda instances are billed hourly. Use scripts to start/stop:

```python
# lambda_manager.py
import subprocess
import time

def start_gpu_worker():
    """Start Lambda instance for GPU work."""
    result = subprocess.run([
        "lambda", "instances", "launch",
        "--instance-type", "gpu_1x_rtx4090",
        "--region", "us-west-1",
        "--ssh-key-name", "deeplearn-key"
    ], capture_output=True)

    instance_id = result.stdout.decode().strip()
    return instance_id

def stop_gpu_worker(instance_id):
    """Stop Lambda instance."""
    subprocess.run([
        "lambda", "instances", "terminate",
        "--id", instance_id
    ])
```

---

## Celery Worker Setup

### Redis Setup

```bash
# Docker (recommended)
docker run -d --name redis -p 6379:6379 redis:alpine

# Or install directly
sudo apt-get install redis-server
sudo systemctl start redis
```

### Start Workers

```bash
# CPU Worker (ingestion, script gen, video assembly)
celery -A src.orchestration.celery_app worker \
  --loglevel=info \
  --queues=cpu,default \
  --concurrency=4

# GPU Worker (voice synthesis, image generation)
celery -A src.orchestration.celery_app worker \
  --loglevel=info \
  --queues=gpu \
  --concurrency=1

# Upload Worker (YouTube publishing)
celery -A src.orchestration.celery_app worker \
  --loglevel=info \
  --queues=upload \
  --concurrency=2

# Beat Scheduler (periodic tasks)
celery -A src.orchestration.celery_app beat \
  --loglevel=info
```

### Flower Monitoring

```bash
# Start Flower web UI
celery -A src.orchestration.celery_app flower \
  --port=5555

# Access at http://localhost:5555
```

### Systemd Service (Production)

Create `/etc/systemd/system/celery-cpu.service`:

```ini
[Unit]
Description=Celery CPU Worker
After=network.target redis.service

[Service]
Type=forking
User=deeplearn
Group=deeplearn
WorkingDirectory=/opt/eon-deeplearn
ExecStart=/opt/eon-deeplearn/venv/bin/celery -A src.orchestration.celery_app worker \
  --loglevel=info --queues=cpu,default --concurrency=4 --detach
ExecStop=/opt/eon-deeplearn/venv/bin/celery -A src.orchestration.celery_app control shutdown
Restart=always

[Install]
WantedBy=multi-user.target
```

---

## YouTube API Setup

### 1. Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create new project: "EON DeepLearn"
3. Enable YouTube Data API v3

### 2. Create OAuth2 Credentials

1. Go to APIs & Services > Credentials
2. Create OAuth client ID
3. Application type: Desktop app
4. Download `client_secrets.json`

### 3. Configure Application

```bash
# Copy credentials
cp ~/Downloads/client_secrets.json config/client_secrets.json

# Update .env
echo 'YOUTUBE_CREDENTIALS_PATH=./config/client_secrets.json' >> config/.env
```

### 4. First-Time Authentication

```python
from src.publishing import YouTubePublisher

publisher = YouTubePublisher(
    credentials_path="./config/client_secrets.json"
)

# This will open browser for OAuth consent
publisher.authenticate()

# Token is saved to config/youtube_token.pickle
```

### 5. Quota Management

YouTube API has daily quotas:
- 10,000 units/day (default)
- Videos.insert costs 1,600 units
- ~6 uploads/day with default quota

Request quota increase at [Google Cloud Console](https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas).

---

## Monitoring & Maintenance

### Log Management

```bash
# View Celery worker logs
tail -f /var/log/celery/worker.log

# View application logs
tail -f ./logs/deeplearn.log
```

### Health Checks

```python
# health_check.py
import redis
from celery import Celery

def check_redis():
    r = redis.Redis()
    return r.ping()

def check_celery():
    app = Celery()
    return app.control.ping()

def check_gpu():
    import torch
    return torch.cuda.is_available()
```

### Cleanup Tasks

```bash
# Manual cleanup of old files
python -c "
from src.orchestration.tasks import cleanup_old_files
cleanup_old_files(max_age_days=7)
"

# Or via Celery
celery -A src.orchestration.celery_app call src.orchestration.tasks.cleanup_old_files
```

### Backup Strategy

```bash
# Backup important data
rsync -av ./data/published/ /backup/published/
rsync -av ./data/videos/ /backup/videos/
rsync -av ./config/ /backup/config/
```

---

## Cost Optimization Tips

1. **Use Mock Mode for Testing**: Always test with `--mock-tts` before using GPU
2. **Batch Processing**: Process multiple topics in one GPU session
3. **Spot/Preemptible Instances**: Use when available for 50-70% savings
4. **Storage Cleanup**: Run cleanup tasks regularly
5. **Right-size Workers**: CPU workers don't need GPU instances
6. **Schedule GPU Work**: Run GPU tasks during off-peak hours

---

## Troubleshooting

### Common Issues

**TTS Model Download Fails**
```bash
# Clear cache and retry
rm -rf ~/.local/share/tts
python -c "from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/xtts_v2')"
```

**CUDA Out of Memory**
```python
# Reduce chunk size
TTS_CHUNK_SIZE=150  # Instead of 250
```

**FFmpeg Errors**
```bash
# Verify installation
ffmpeg -version
# Should show version info

# Common fix
sudo apt-get install --reinstall ffmpeg
```

**Redis Connection Failed**
```bash
# Check Redis is running
redis-cli ping
# Should return PONG

# Restart if needed
sudo systemctl restart redis
```

---

## Support

For issues or questions:
- Create GitHub issue
- Contact: support@eonreality.com
