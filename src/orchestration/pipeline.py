"""
DeepLearn Pipeline

High-level pipeline class for running the complete video generation
workflow either locally or via Celery.
"""

import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional, Literal

from ..utils.logging import get_logger, setup_logging
from ..utils.models import Topic, Script, AudioTrack, VideoProject, YouTubeMetadata, PipelineJob, TopicStatus

logger = get_logger(__name__)


class DeepLearnPipeline:
    """
    High-level pipeline orchestrator for EON DeepLearn.

    Supports both local execution (for development/testing)
    and distributed execution via Celery (for production).
    """

    def __init__(
        self,
        data_dir: Path = Path("./data"),
        anthropic_api_key: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        virtual_campus_url: str = "https://virtualcampus.eon.com",
        use_celery: bool = False,
    ):
        """
        Initialize the pipeline.

        Args:
            data_dir: Base directory for data storage
            anthropic_api_key: Claude API key
            openai_api_key: OpenAI API key for DALL-E
            virtual_campus_url: Virtual Campus URL for CTAs
            use_celery: Use Celery for distributed processing
        """
        self.data_dir = Path(data_dir)
        self.anthropic_api_key = anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")
        self.openai_api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        self.virtual_campus_url = virtual_campus_url
        self.use_celery = use_celery

        # Ensure directories exist
        for subdir in ["topics", "scripts", "audio", "images", "videos", "published"]:
            (self.data_dir / subdir).mkdir(parents=True, exist_ok=True)

        setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))

    async def process_topic(
        self,
        topic_id: str,
        use_mock_content: bool = True,
        use_mock_tts: bool = False,
        use_mock_publish: bool = True,
        assembly_mode: Literal["static", "slideshow", "ken_burns"] = "slideshow",
        num_images: int = 8,
    ) -> PipelineJob:
        """
        Process a single topic through the complete pipeline.

        Args:
            topic_id: Topic to process
            use_mock_content: Use mock content for testing
            use_mock_tts: Use mock TTS (no GPU required)
            use_mock_publish: Use mock YouTube publisher
            assembly_mode: Video assembly mode
            num_images: Number of images for slideshow

        Returns:
            PipelineJob with complete results
        """
        job = PipelineJob(
            job_id=f"{topic_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}",
            topic_id=topic_id,
            status=TopicStatus.PENDING,
            created_at=datetime.utcnow(),
        )

        logger.info(f"Starting pipeline for topic: {topic_id}")
        logger.info(f"Job ID: {job.job_id}")

        try:
            job.started_at = datetime.utcnow()

            # Stage 1: Content Ingestion
            job.status = TopicStatus.INGESTING
            topic = await self._ingest_content(topic_id, use_mock_content)
            job.topic = topic
            logger.info(f"✓ Stage 1 complete: Ingested '{topic.title}'")

            # Stage 2: Script Generation
            job.status = TopicStatus.SCRIPTING
            script = await self._generate_script(topic)
            job.script = script
            logger.info(f"✓ Stage 2 complete: Generated {script.total_word_count:,} word script")

            # Stage 3a & 3b: Voice Synthesis and Image Generation (can run in parallel)
            job.status = TopicStatus.SYNTHESIZING

            # Run in parallel if not using celery
            audio_task = self._synthesize_voice(script, use_mock_tts)
            images_task = self._generate_images(topic, num_images)

            audio_track, image_paths = await asyncio.gather(audio_task, images_task)
            logger.info(f"✓ Stage 3 complete: {audio_track.total_duration_seconds:.0f}s audio, {len(image_paths)} images")

            # Stage 4: Video Assembly
            job.status = TopicStatus.ASSEMBLING
            video_project = await self._assemble_video(
                audio_track=audio_track,
                image_paths=image_paths,
                topic=topic,
                mode=assembly_mode,
            )
            job.video_project = video_project
            logger.info(f"✓ Stage 4 complete: {video_project.file_size_bytes / 1024 / 1024:.1f} MB video")

            # Stage 5: Publishing
            job.status = TopicStatus.PUBLISHING
            metadata = await self._publish_video(
                topic=topic,
                script=script,
                video_project=video_project,
                use_mock=use_mock_publish,
            )
            job.youtube_metadata = metadata
            logger.info(f"✓ Stage 5 complete: Published to {metadata.video_url}")

            # Success!
            job.status = TopicStatus.COMPLETED
            job.completed_at = datetime.utcnow()

            duration = job.duration_seconds()
            logger.info(f"✅ Pipeline complete! Total time: {duration:.0f}s ({duration/60:.1f} min)")

            # Save job record
            self._save_job(job)

            return job

        except Exception as e:
            logger.error(f"Pipeline failed: {e}")
            job.status = TopicStatus.FAILED
            job.error_message = str(e)
            job.error_stage = job.status.value
            self._save_job(job)
            raise

    async def _ingest_content(self, topic_id: str, use_mock: bool) -> Topic:
        """Stage 1: Ingest content from Virtual Campus or mock."""
        from ..ingestion import TopicLoader

        loader = TopicLoader(
            api_url=os.getenv("VIRTUAL_CAMPUS_API_URL"),
            api_key=os.getenv("VIRTUAL_CAMPUS_API_KEY"),
            topics_dir=self.data_dir / "topics",
            use_mock=use_mock,
        )

        topic = await loader.load_topic(topic_id)
        loader.save_topic(topic)

        return topic

    async def _generate_script(self, topic: Topic) -> Script:
        """Stage 2: Generate script using Claude."""
        from ..script_gen import ScriptGenerator

        generator = ScriptGenerator(
            api_key=self.anthropic_api_key,
            target_word_count=int(os.getenv("TARGET_WORD_COUNT", 90000)),
            virtual_campus_url=self.virtual_campus_url,
        )

        script = await generator.generate_script(topic)

        # Save script
        script_path = self.data_dir / "scripts" / f"{topic.id}_script.json"
        with open(script_path, "w") as f:
            json.dump(script.model_dump(mode="json"), f, indent=2, default=str)

        # Also save readable text
        text_path = self.data_dir / "scripts" / f"{topic.id}_script.txt"
        with open(text_path, "w") as f:
            f.write(script.full_text)

        return script

    async def _synthesize_voice(self, script: Script, use_mock: bool) -> AudioTrack:
        """Stage 3a: Synthesize voice using Coqui XTTS or mock."""
        from ..voice_synthesis import CoquiXTTSEngine, MockTTSEngine

        audio_dir = self.data_dir / "audio" / script.topic_id

        if use_mock:
            engine = MockTTSEngine()
        else:
            engine = CoquiXTTSEngine(
                model_name=os.getenv("TTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2"),
                language=os.getenv("TTS_LANGUAGE", "en"),
                device=os.getenv("TTS_DEVICE", "cuda"),
            )

        # Get voice reference if available
        voice_ref = None
        voice_ref_path = os.getenv("VOICE_REFERENCE_PRIMARY")
        if voice_ref_path and Path(voice_ref_path).exists():
            voice_ref = Path(voice_ref_path)

        audio_track = await engine.synthesize_script(
            script=script,
            output_dir=audio_dir,
            voice_reference=voice_ref,
        )

        return audio_track

    async def _generate_images(self, topic: Topic, num_images: int) -> list[Path]:
        """Stage 3b: Generate slideshow images."""
        from ..visual_assembly import get_image_generator

        provider = os.getenv("IMAGE_PROVIDER", "placeholder")
        generator = get_image_generator(provider, self.openai_api_key)

        images_dir = self.data_dir / "images" / topic.id

        image_paths = await generator.generate_slideshow_images(
            topic=topic,
            output_dir=images_dir,
            num_images=num_images,
        )

        return image_paths

    async def _assemble_video(
        self,
        audio_track: AudioTrack,
        image_paths: list[Path],
        topic: Topic,
        mode: str,
    ) -> VideoProject:
        """Stage 4: Assemble video from audio and images."""
        from ..visual_assembly import VideoAssembler

        assembler = VideoAssembler(
            resolution=os.getenv("VIDEO_RESOLUTION", "1920x1080"),
            framerate=int(os.getenv("VIDEO_FRAMERATE", 30)),
        )

        output_path = self.data_dir / "videos" / f"{topic.id}.mp4"

        if mode == "slideshow" and image_paths:
            video_project = await assembler.assemble_slideshow(
                audio_track=audio_track,
                image_paths=image_paths,
                output_path=output_path,
            )
        elif mode == "ken_burns" and image_paths:
            video_project = await assembler.assemble_ken_burns(
                audio_track=audio_track,
                image_path=image_paths[0],
                output_path=output_path,
            )
        else:
            video_project = await assembler.assemble_static(
                audio_track=audio_track,
                image_path=image_paths[0] if image_paths else None,
                output_path=output_path,
            )

        # Update title
        video_project.title = topic.title

        # Generate thumbnail
        thumbnail_path = self.data_dir / "videos" / f"{topic.id}_thumb.jpg"
        await assembler.generate_thumbnail(output_path, thumbnail_path)
        video_project.thumbnail_path = thumbnail_path

        return video_project

    async def _publish_video(
        self,
        topic: Topic,
        script: Script,
        video_project: VideoProject,
        use_mock: bool,
    ) -> YouTubeMetadata:
        """Stage 5: Publish to YouTube."""
        from ..publishing import YouTubePublisher, MockYouTubePublisher, MetadataGenerator

        # Generate metadata
        metadata_gen = MetadataGenerator(virtual_campus_url=self.virtual_campus_url)
        metadata = metadata_gen.generate_metadata(topic, script, video_project)

        # Publish
        if use_mock:
            publisher = MockYouTubePublisher()
        else:
            publisher = YouTubePublisher(
                client_id=os.getenv("YOUTUBE_CLIENT_ID"),
                client_secret=os.getenv("YOUTUBE_CLIENT_SECRET"),
            )

        updated_metadata = await publisher.upload_video(video_project, metadata)

        # Upload thumbnail
        if video_project.thumbnail_path:
            await publisher.upload_thumbnail(
                updated_metadata.video_id,
                video_project.thumbnail_path,
            )

        # Save publishing result
        publish_path = self.data_dir / "published" / f"{topic.id}.json"
        with open(publish_path, "w") as f:
            json.dump(updated_metadata.model_dump(mode="json"), f, indent=2, default=str)

        return updated_metadata

    def _save_job(self, job: PipelineJob):
        """Save job record to disk."""
        jobs_dir = self.data_dir / "jobs"
        jobs_dir.mkdir(parents=True, exist_ok=True)

        job_path = jobs_dir / f"{job.job_id}.json"
        with open(job_path, "w") as f:
            # Serialize without the large nested objects
            job_data = {
                "job_id": job.job_id,
                "topic_id": job.topic_id,
                "status": job.status.value,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "error_message": job.error_message,
                "error_stage": job.error_stage,
                "duration_seconds": job.duration_seconds(),
            }
            json.dump(job_data, f, indent=2)


async def run_pipeline(
    topic_id: str,
    use_mock_tts: bool = True,
    use_mock_publish: bool = True,
    assembly_mode: str = "slideshow",
) -> PipelineJob:
    """
    Convenience function to run the pipeline.

    Args:
        topic_id: Topic to process
        use_mock_tts: Use mock TTS
        use_mock_publish: Use mock publisher
        assembly_mode: Video assembly mode

    Returns:
        Completed PipelineJob
    """
    pipeline = DeepLearnPipeline()
    return await pipeline.process_topic(
        topic_id=topic_id,
        use_mock_tts=use_mock_tts,
        use_mock_publish=use_mock_publish,
        assembly_mode=assembly_mode,
    )


# CLI entry point
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run EON DeepLearn Pipeline")
    parser.add_argument("topic_id", help="Topic ID to process")
    parser.add_argument("--mock-tts", action="store_true", help="Use mock TTS")
    parser.add_argument("--mock-publish", action="store_true", default=True, help="Use mock publisher")
    parser.add_argument("--mode", choices=["static", "slideshow", "ken_burns"], default="slideshow")

    args = parser.parse_args()

    job = asyncio.run(run_pipeline(
        topic_id=args.topic_id,
        use_mock_tts=args.mock_tts,
        use_mock_publish=args.mock_publish,
        assembly_mode=args.mode,
    ))

    print(f"\n{'='*60}")
    print(f"Pipeline Complete!")
    print(f"{'='*60}")
    print(f"Job ID: {job.job_id}")
    print(f"Status: {job.status.value}")
    print(f"Duration: {job.duration_seconds():.0f} seconds")
    if job.youtube_metadata:
        print(f"Video URL: {job.youtube_metadata.video_url}")
    print(f"{'='*60}")
