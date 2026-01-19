"""
Celery Tasks for DeepLearn Pipeline

Defines individual pipeline stages as Celery tasks for
distributed processing and fault tolerance.
"""

import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional

from celery import shared_task, chain, group
from celery.utils.log import get_task_logger

from .celery_app import celery_app

logger = get_task_logger(__name__)

# Helper to run async functions in sync context
def run_async(coro):
    """Run an async coroutine in sync context."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def ingest_content(self, topic_id: str, use_mock: bool = False) -> dict:
    """
    Stage 1: Ingest content from Virtual Campus.

    Args:
        topic_id: Topic identifier to fetch
        use_mock: Use mock client for testing

    Returns:
        Dict with topic data
    """
    logger.info(f"Ingesting content for topic: {topic_id}")

    try:
        from ..ingestion import TopicLoader

        loader = TopicLoader(
            api_url=os.getenv("VIRTUAL_CAMPUS_API_URL"),
            api_key=os.getenv("VIRTUAL_CAMPUS_API_KEY"),
            topics_dir=Path(os.getenv("DATA_DIR", "./data")) / "topics",
            use_mock=use_mock,
        )

        topic = run_async(loader.load_topic(topic_id))

        # Save topic to file for downstream tasks
        topics_dir = Path(os.getenv("DATA_DIR", "./data")) / "topics"
        topics_dir.mkdir(parents=True, exist_ok=True)

        topic_path = topics_dir / f"{topic_id}.json"
        with open(topic_path, "w") as f:
            json.dump(topic.model_dump(mode="json"), f, indent=2, default=str)

        logger.info(f"Content ingestion complete: {topic.title}")

        return {
            "topic_id": topic_id,
            "title": topic.title,
            "topic_path": str(topic_path),
            "modules_count": len(topic.modules),
            "status": "ingested",
        }

    except Exception as e:
        logger.error(f"Content ingestion failed: {e}")
        raise self.retry(exc=e)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=120)
def generate_script(self, ingestion_result: dict) -> dict:
    """
    Stage 2: Generate script using Claude API.

    Args:
        ingestion_result: Output from ingest_content task

    Returns:
        Dict with script data
    """
    topic_id = ingestion_result["topic_id"]
    topic_path = ingestion_result["topic_path"]

    logger.info(f"Generating script for topic: {topic_id}")

    try:
        from ..utils.models import Topic
        from ..script_gen import ScriptGenerator

        # Load topic
        with open(topic_path, "r") as f:
            topic = Topic.model_validate(json.load(f))

        # Generate script
        generator = ScriptGenerator(
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            model=os.getenv("SCRIPT_MODEL", "claude-sonnet-4-20250514"),
            target_word_count=int(os.getenv("TARGET_WORD_COUNT", 90000)),
            virtual_campus_url=os.getenv("VIRTUAL_CAMPUS_URL", "https://virtualcampus.eon.com"),
            cta_text=os.getenv("CTA_TEXT", "Ready for hands-on learning? Visit EON Virtual Campus."),
        )

        script = run_async(generator.generate_script(topic))

        # Save script
        scripts_dir = Path(os.getenv("DATA_DIR", "./data")) / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)

        script_path = scripts_dir / f"{topic_id}_script.json"
        with open(script_path, "w") as f:
            json.dump(script.model_dump(mode="json"), f, indent=2, default=str)

        # Also save raw text for review
        text_path = scripts_dir / f"{topic_id}_script.txt"
        with open(text_path, "w") as f:
            f.write(script.full_text)

        logger.info(f"Script generated: {script.total_word_count:,} words, ~{script.estimated_duration_minutes} min")

        return {
            **ingestion_result,
            "script_path": str(script_path),
            "script_text_path": str(text_path),
            "word_count": script.total_word_count,
            "estimated_duration_minutes": script.estimated_duration_minutes,
            "status": "scripted",
        }

    except Exception as e:
        logger.error(f"Script generation failed: {e}")
        raise self.retry(exc=e)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=300)
def synthesize_voice(self, script_result: dict, use_mock: bool = False) -> dict:
    """
    Stage 3: Synthesize voice using Coqui XTTS v2.

    This task runs on GPU workers.

    Args:
        script_result: Output from generate_script task
        use_mock: Use mock TTS for testing

    Returns:
        Dict with audio data
    """
    topic_id = script_result["topic_id"]
    script_path = script_result["script_path"]

    logger.info(f"Synthesizing voice for topic: {topic_id}")

    try:
        from ..utils.models import Script
        from ..voice_synthesis import CoquiXTTSEngine, MockTTSEngine

        # Load script
        with open(script_path, "r") as f:
            script = Script.model_validate(json.load(f))

        # Create TTS engine
        if use_mock:
            engine = MockTTSEngine()
        else:
            engine = CoquiXTTSEngine(
                model_name=os.getenv("TTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2"),
                language=os.getenv("TTS_LANGUAGE", "en"),
                chunk_size=int(os.getenv("TTS_CHUNK_SIZE", 250)),
                device=os.getenv("TTS_DEVICE", "cuda"),
            )

        # Get voice reference if available
        voice_ref = None
        voice_ref_path = os.getenv("VOICE_REFERENCE_PRIMARY")
        if voice_ref_path and Path(voice_ref_path).exists():
            voice_ref = Path(voice_ref_path)

        # Synthesize
        audio_dir = Path(os.getenv("DATA_DIR", "./data")) / "audio" / topic_id
        audio_dir.mkdir(parents=True, exist_ok=True)

        audio_track = run_async(engine.synthesize_script(
            script=script,
            output_dir=audio_dir,
            voice_reference=voice_ref,
        ))

        # Save audio track metadata
        audio_meta_path = audio_dir / "audio_track.json"
        with open(audio_meta_path, "w") as f:
            json.dump(audio_track.model_dump(mode="json"), f, indent=2, default=str)

        logger.info(f"Voice synthesis complete: {audio_track.total_duration_seconds:.1f}s")

        return {
            **script_result,
            "audio_dir": str(audio_dir),
            "audio_path": str(audio_track.file_path),
            "audio_meta_path": str(audio_meta_path),
            "audio_duration_seconds": audio_track.total_duration_seconds,
            "status": "synthesized",
        }

    except Exception as e:
        logger.error(f"Voice synthesis failed: {e}")
        raise self.retry(exc=e)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def generate_images(self, script_result: dict, num_images: int = 8) -> dict:
    """
    Stage 3b: Generate slideshow images.

    Can run in parallel with voice synthesis on GPU workers.

    Args:
        script_result: Output from generate_script task
        num_images: Number of images to generate

    Returns:
        Dict with image paths
    """
    topic_id = script_result["topic_id"]
    topic_path = script_result["topic_path"]

    logger.info(f"Generating images for topic: {topic_id}")

    try:
        from ..utils.models import Topic
        from ..visual_assembly import get_image_generator

        # Load topic
        with open(topic_path, "r") as f:
            topic = Topic.model_validate(json.load(f))

        # Create image generator
        provider = os.getenv("IMAGE_PROVIDER", "placeholder")
        api_key = os.getenv("OPENAI_API_KEY")

        generator = get_image_generator(provider, api_key)

        # Generate images
        images_dir = Path(os.getenv("DATA_DIR", "./data")) / "images" / topic_id
        images_dir.mkdir(parents=True, exist_ok=True)

        image_paths = run_async(generator.generate_slideshow_images(
            topic=topic,
            output_dir=images_dir,
            num_images=num_images,
        ))

        logger.info(f"Generated {len(image_paths)} images")

        return {
            "topic_id": topic_id,
            "images_dir": str(images_dir),
            "image_paths": [str(p) for p in image_paths],
            "image_count": len(image_paths),
        }

    except Exception as e:
        logger.error(f"Image generation failed: {e}")
        raise self.retry(exc=e)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=120)
def assemble_video(
    self,
    voice_result: dict,
    images_result: Optional[dict] = None,
    assembly_mode: str = "slideshow",
) -> dict:
    """
    Stage 4: Assemble final video from audio and images.

    Args:
        voice_result: Output from synthesize_voice task
        images_result: Output from generate_images task (optional)
        assembly_mode: 'static', 'slideshow', or 'ken_burns'

    Returns:
        Dict with video data
    """
    topic_id = voice_result["topic_id"]

    logger.info(f"Assembling video for topic: {topic_id}")

    try:
        from ..utils.models import AudioTrack
        from ..visual_assembly import VideoAssembler

        # Load audio track
        with open(voice_result["audio_meta_path"], "r") as f:
            audio_track = AudioTrack.model_validate(json.load(f))

        # Create assembler
        assembler = VideoAssembler(
            resolution=os.getenv("VIDEO_RESOLUTION", "1920x1080"),
            framerate=int(os.getenv("VIDEO_FRAMERATE", 30)),
        )

        # Output path
        videos_dir = Path(os.getenv("DATA_DIR", "./data")) / "videos"
        videos_dir.mkdir(parents=True, exist_ok=True)
        output_path = videos_dir / f"{topic_id}.mp4"

        # Assemble based on mode
        if assembly_mode == "slideshow" and images_result:
            image_paths = [Path(p) for p in images_result["image_paths"]]
            video_project = run_async(assembler.assemble_slideshow(
                audio_track=audio_track,
                image_paths=image_paths,
                output_path=output_path,
                slide_duration=float(os.getenv("SLIDE_DURATION", 300)),
                transition_duration=float(os.getenv("SLIDE_TRANSITION_DURATION", 2)),
            ))
        elif assembly_mode == "ken_burns" and images_result:
            video_project = run_async(assembler.assemble_ken_burns(
                audio_track=audio_track,
                image_path=Path(images_result["image_paths"][0]),
                output_path=output_path,
            ))
        else:
            # Static mode - use first image or generate placeholder
            if images_result and images_result["image_paths"]:
                image_path = Path(images_result["image_paths"][0])
            else:
                # Generate placeholder
                from ..visual_assembly import PlaceholderImageGenerator
                from ..utils.models import Topic

                with open(voice_result["topic_path"], "r") as f:
                    topic = Topic.model_validate(json.load(f))

                images_dir = Path(os.getenv("DATA_DIR", "./data")) / "images" / topic_id
                images_dir.mkdir(parents=True, exist_ok=True)
                image_path = images_dir / "hero.png"

                gen = PlaceholderImageGenerator()
                run_async(gen.generate_image(topic.title, image_path))

            video_project = run_async(assembler.assemble_static(
                audio_track=audio_track,
                image_path=image_path,
                output_path=output_path,
            ))

        # Generate thumbnail
        thumbnail_path = videos_dir / f"{topic_id}_thumb.jpg"
        run_async(assembler.generate_thumbnail(
            video_path=output_path,
            output_path=thumbnail_path,
            timestamp=30.0,
        ))

        # Save video project metadata
        meta_path = videos_dir / f"{topic_id}_video.json"
        with open(meta_path, "w") as f:
            json.dump(video_project.model_dump(mode="json"), f, indent=2, default=str)

        logger.info(f"Video assembled: {video_project.file_size_bytes / 1024 / 1024:.1f} MB")

        return {
            **voice_result,
            "video_path": str(output_path),
            "video_meta_path": str(meta_path),
            "thumbnail_path": str(thumbnail_path),
            "video_size_bytes": video_project.file_size_bytes,
            "video_duration_seconds": video_project.duration_seconds,
            "status": "assembled",
        }

    except Exception as e:
        logger.error(f"Video assembly failed: {e}")
        raise self.retry(exc=e)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=300)
def publish_video(self, assembly_result: dict, use_mock: bool = True) -> dict:
    """
    Stage 5: Publish video to YouTube.

    Args:
        assembly_result: Output from assemble_video task
        use_mock: Use mock publisher for testing

    Returns:
        Dict with publishing results
    """
    topic_id = assembly_result["topic_id"]

    logger.info(f"Publishing video for topic: {topic_id}")

    try:
        from ..utils.models import Topic, Script, VideoProject
        from ..publishing import YouTubePublisher, MockYouTubePublisher, MetadataGenerator

        # Load required data
        with open(assembly_result["topic_path"], "r") as f:
            topic = Topic.model_validate(json.load(f))

        with open(assembly_result["script_path"], "r") as f:
            script = Script.model_validate(json.load(f))

        with open(assembly_result["video_meta_path"], "r") as f:
            video_project = VideoProject.model_validate(json.load(f))

        # Generate metadata
        metadata_gen = MetadataGenerator(
            virtual_campus_url=os.getenv("VIRTUAL_CAMPUS_URL", "https://virtualcampus.eon.com"),
        )
        metadata = metadata_gen.generate_metadata(topic, script, video_project)

        # Create publisher
        if use_mock:
            publisher = MockYouTubePublisher()
        else:
            publisher = YouTubePublisher(
                client_id=os.getenv("YOUTUBE_CLIENT_ID"),
                client_secret=os.getenv("YOUTUBE_CLIENT_SECRET"),
                credentials_path=Path(os.getenv("YOUTUBE_CREDENTIALS_PATH", "./config/client_secrets.json")),
            )

        # Upload video
        updated_metadata = run_async(publisher.upload_video(
            video_project=video_project,
            metadata=metadata,
        ))

        # Upload thumbnail
        if assembly_result.get("thumbnail_path"):
            run_async(publisher.upload_thumbnail(
                video_id=updated_metadata.video_id,
                thumbnail_path=Path(assembly_result["thumbnail_path"]),
            ))

        # Save publishing result
        publish_path = Path(os.getenv("DATA_DIR", "./data")) / "published" / f"{topic_id}.json"
        publish_path.parent.mkdir(parents=True, exist_ok=True)
        with open(publish_path, "w") as f:
            json.dump(updated_metadata.model_dump(mode="json"), f, indent=2, default=str)

        logger.info(f"Video published: {updated_metadata.video_url}")

        return {
            **assembly_result,
            "video_id": updated_metadata.video_id,
            "video_url": updated_metadata.video_url,
            "publish_meta_path": str(publish_path),
            "status": "published",
            "completed_at": datetime.utcnow().isoformat(),
        }

    except Exception as e:
        logger.error(f"Video publishing failed: {e}")
        raise self.retry(exc=e)


@celery_app.task
def process_topic(
    topic_id: str,
    use_mock_tts: bool = False,
    use_mock_publish: bool = True,
    assembly_mode: str = "slideshow",
    num_images: int = 8,
) -> dict:
    """
    Complete pipeline task that chains all stages.

    Args:
        topic_id: Topic to process
        use_mock_tts: Use mock TTS for testing
        use_mock_publish: Use mock YouTube publisher
        assembly_mode: Video assembly mode
        num_images: Number of slideshow images

    Returns:
        Final pipeline result
    """
    logger.info(f"Starting complete pipeline for topic: {topic_id}")

    # Create the pipeline chain
    # Note: generate_images runs in parallel with synthesize_voice
    pipeline = chain(
        ingest_content.s(topic_id, use_mock=True),
        generate_script.s(),
        group(
            synthesize_voice.s(use_mock=use_mock_tts),
            generate_images.s(num_images=num_images),
        ),
        assemble_video.s(assembly_mode=assembly_mode),
        publish_video.s(use_mock=use_mock_publish),
    )

    # Execute pipeline
    result = pipeline.apply_async()
    return result.get()


@celery_app.task
def cleanup_old_files(max_age_days: int = 7) -> dict:
    """
    Periodic task to clean up old temporary files.

    Args:
        max_age_days: Delete files older than this

    Returns:
        Cleanup statistics
    """
    import time
    from pathlib import Path

    logger.info(f"Cleaning up files older than {max_age_days} days")

    data_dir = Path(os.getenv("DATA_DIR", "./data"))
    cutoff = time.time() - (max_age_days * 86400)

    deleted = {"audio_segments": 0, "temp_files": 0, "bytes_freed": 0}

    # Clean up audio segments (keep only final files)
    audio_dir = data_dir / "audio"
    if audio_dir.exists():
        for segment_file in audio_dir.glob("*/segment_*.wav"):
            if segment_file.stat().st_mtime < cutoff:
                size = segment_file.stat().st_size
                segment_file.unlink()
                deleted["audio_segments"] += 1
                deleted["bytes_freed"] += size

    logger.info(f"Cleanup complete: {deleted}")
    return deleted
