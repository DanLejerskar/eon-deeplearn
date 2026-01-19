#!/usr/bin/env python3
"""
Single Topic Runner

Command-line tool to process a single topic through the DeepLearn pipeline.
Useful for testing and manual production runs.
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.orchestration.pipeline import DeepLearnPipeline
from src.utils.logging import setup_logging


async def main():
    parser = argparse.ArgumentParser(
        description="Process a single topic through EON DeepLearn pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process with all mock (testing)
  python run_single.py welding-safety-101 --mock-tts --mock-publish

  # Process with real TTS (requires GPU)
  python run_single.py welding-safety-101 --mock-publish

  # Full production run
  python run_single.py welding-safety-101

  # Use static image instead of slideshow
  python run_single.py welding-safety-101 --mode static --mock-tts
        """
    )

    parser.add_argument(
        "topic_id",
        help="Topic ID to process (e.g., 'welding-safety-101')"
    )

    parser.add_argument(
        "--mock-content",
        action="store_true",
        default=True,
        help="Use mock content instead of Virtual Campus API (default: True)"
    )

    parser.add_argument(
        "--mock-tts",
        action="store_true",
        help="Use mock TTS (no GPU required, generates silent audio)"
    )

    parser.add_argument(
        "--mock-publish",
        action="store_true",
        default=True,
        help="Use mock YouTube publisher (default: True)"
    )

    parser.add_argument(
        "--mode",
        choices=["static", "slideshow", "ken_burns"],
        default="slideshow",
        help="Video assembly mode (default: slideshow)"
    )

    parser.add_argument(
        "--images",
        type=int,
        default=8,
        help="Number of slideshow images (default: 8)"
    )

    parser.add_argument(
        "--data-dir",
        type=str,
        default="./data",
        help="Data directory (default: ./data)"
    )

    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO)"
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging(log_level=args.log_level)

    print("=" * 60)
    print("EON DeepLearn™ - Single Topic Runner")
    print("=" * 60)
    print(f"Topic ID: {args.topic_id}")
    print(f"Assembly Mode: {args.mode}")
    print(f"Mock TTS: {args.mock_tts}")
    print(f"Mock Publish: {args.mock_publish}")
    print("=" * 60)
    print()

    # Create pipeline
    pipeline = DeepLearnPipeline(
        data_dir=Path(args.data_dir),
    )

    try:
        # Run pipeline
        job = await pipeline.process_topic(
            topic_id=args.topic_id,
            use_mock_content=args.mock_content,
            use_mock_tts=args.mock_tts,
            use_mock_publish=args.mock_publish,
            assembly_mode=args.mode,
            num_images=args.images,
        )

        # Print results
        print()
        print("=" * 60)
        print("✅ PIPELINE COMPLETE")
        print("=" * 60)
        print(f"Job ID: {job.job_id}")
        print(f"Status: {job.status.value}")
        print(f"Duration: {job.duration_seconds():.0f} seconds ({job.duration_seconds()/60:.1f} min)")
        print()

        if job.script:
            print(f"Script: {job.script.total_word_count:,} words")
            print(f"Estimated Duration: {job.script.estimated_duration_minutes} minutes")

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
