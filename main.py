#!/usr/bin/env python3
"""
EON DeepLearn™ - Main Entry Point for Replit

This is the main entry point for running DeepLearn on Replit.
Run this file to process a topic through the complete pipeline.
"""

import os
import sys
import asyncio

# Ensure the src directory is in the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.orchestration.pipeline import DeepLearnPipeline
from src.utils.logging import setup_logging


async def main():
    """Main entry point for Replit."""

    # Setup logging
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))

    print("=" * 60)
    print("EON DeepLearn™ - Long-form Educational Content Engine")
    print("=" * 60)
    print()

    # Configuration from environment variables
    topic_id = os.getenv("TOPIC_ID", "career-transition-data-analytics")
    use_mock_tts = os.getenv("USE_MOCK_TTS", "true").lower() == "true"
    use_mock_publish = os.getenv("USE_MOCK_PUBLISH", "true").lower() == "true"
    assembly_mode = os.getenv("ASSEMBLY_MODE", "slideshow")

    print(f"Topic ID: {topic_id}")
    print(f"Mock TTS: {use_mock_tts}")
    print(f"Mock Publish: {use_mock_publish}")
    print(f"Assembly Mode: {assembly_mode}")
    print()

    # Check for required API keys
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("⚠️  WARNING: ANTHROPIC_API_KEY not set!")
        print("   Script generation will fail without it.")
        print("   Add it to Replit Secrets or .env file.")
        print()

    # Create and run pipeline
    pipeline = DeepLearnPipeline()

    try:
        job = await pipeline.process_topic(
            topic_id=topic_id,
            use_mock_content=True,  # Use mock content for now
            use_mock_tts=use_mock_tts,
            use_mock_publish=use_mock_publish,
            assembly_mode=assembly_mode,
        )

        print()
        print("=" * 60)
        print("✅ PIPELINE COMPLETE!")
        print("=" * 60)
        print(f"Job ID: {job.job_id}")
        print(f"Status: {job.status.value}")
        print(f"Duration: {job.duration_seconds():.0f} seconds")

        if job.script:
            print(f"Script Words: {job.script.total_word_count:,}")

        if job.video_project:
            print(f"Video Size: {job.video_project.file_size_bytes / 1024 / 1024:.1f} MB")
            print(f"Video Path: {job.video_project.output_path}")

        if job.youtube_metadata:
            print(f"Video URL: {job.youtube_metadata.video_url}")

        print("=" * 60)
        return 0

    except Exception as e:
        print()
        print("=" * 60)
        print("❌ PIPELINE FAILED")
        print("=" * 60)
        print(f"Error: {e}")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
