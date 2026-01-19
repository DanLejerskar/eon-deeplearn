"""
Celery Application Configuration

Defines the Celery app instance and configuration for
distributed task processing in the DeepLearn pipeline.
"""

import os
from celery import Celery

# Get Redis URL from environment or use default
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Create Celery app
celery_app = Celery(
    "eon_deeplearn",
    broker=os.getenv("CELERY_BROKER_URL", REDIS_URL),
    backend=os.getenv("CELERY_RESULT_BACKEND", REDIS_URL),
    include=[
        "src.orchestration.tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    # Task execution settings
    task_acks_late=True,  # Acknowledge after completion
    task_reject_on_worker_lost=True,
    task_time_limit=7200,  # 2 hours max per task
    task_soft_time_limit=6600,  # Soft limit at 1:50

    # Worker settings
    worker_prefetch_multiplier=1,  # Only prefetch 1 task at a time
    worker_max_tasks_per_child=10,  # Restart worker after 10 tasks (memory cleanup)

    # Result settings
    result_expires=86400,  # Results expire after 24 hours

    # Queue settings
    task_default_queue="default",
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "cpu": {"exchange": "cpu", "routing_key": "cpu"},
        "gpu": {"exchange": "gpu", "routing_key": "gpu"},
        "upload": {"exchange": "upload", "routing_key": "upload"},
    },

    # Task routing
    task_routes={
        "src.orchestration.tasks.ingest_content": {"queue": "cpu"},
        "src.orchestration.tasks.generate_script": {"queue": "cpu"},
        "src.orchestration.tasks.synthesize_voice": {"queue": "gpu"},
        "src.orchestration.tasks.generate_images": {"queue": "gpu"},
        "src.orchestration.tasks.assemble_video": {"queue": "cpu"},
        "src.orchestration.tasks.publish_video": {"queue": "upload"},
    },

    # Beat schedule for periodic tasks (optional)
    beat_schedule={
        "cleanup-old-files": {
            "task": "src.orchestration.tasks.cleanup_old_files",
            "schedule": 3600.0,  # Every hour
        },
    },
)

# Configure for different environments
if os.getenv("ENV") == "production":
    celery_app.conf.update(
        # Production settings
        worker_concurrency=4,
        task_always_eager=False,
    )
else:
    celery_app.conf.update(
        # Development settings
        worker_concurrency=2,
        task_always_eager=os.getenv("CELERY_ALWAYS_EAGER", "false").lower() == "true",
    )


def get_celery_app() -> Celery:
    """Get the configured Celery app instance."""
    return celery_app
