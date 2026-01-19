"""
Video Assembler

Combines audio tracks and images into final video output using FFmpeg.
Supports static images, slideshows with transitions, and Ken Burns effects.
"""

import subprocess
import shutil
from pathlib import Path
from typing import Optional

from ..utils.logging import get_logger
from ..utils.models import AudioTrack, ImageSlide, VideoProject, Topic

logger = get_logger(__name__)


class VideoAssembler:
    """
    Assembles final video from audio and images using FFmpeg.

    Supports multiple visual modes:
    - Static: Single image for entire video
    - Slideshow: Multiple images with crossfade transitions
    - Ken Burns: Subtle zoom/pan animation on static images
    """

    def __init__(
        self,
        resolution: str = "1920x1080",
        framerate: int = 30,
        video_codec: str = "libx264",
        audio_codec: str = "aac",
        audio_bitrate: str = "192k",
        crf: int = 23,  # Quality (lower = better, 18-28 typical)
    ):
        """
        Initialize the video assembler.

        Args:
            resolution: Output resolution (e.g., "1920x1080")
            framerate: Output framerate
            video_codec: Video codec (libx264 recommended)
            audio_codec: Audio codec (aac for YouTube compatibility)
            audio_bitrate: Audio bitrate
            crf: Constant Rate Factor for quality control
        """
        self.resolution = resolution
        self.framerate = framerate
        self.video_codec = video_codec
        self.audio_codec = audio_codec
        self.audio_bitrate = audio_bitrate
        self.crf = crf

        # Verify FFmpeg is available
        self._verify_ffmpeg()

    def _verify_ffmpeg(self):
        """Verify FFmpeg is installed and accessible."""
        if not shutil.which("ffmpeg"):
            raise RuntimeError(
                "FFmpeg not found. Please install FFmpeg: "
                "apt-get install ffmpeg (Ubuntu) or brew install ffmpeg (Mac)"
            )

    async def assemble_static(
        self,
        audio_track: AudioTrack,
        image_path: Path,
        output_path: Path,
    ) -> VideoProject:
        """
        Assemble video with a single static image.

        This is the most efficient option and recommended for
        maximum file size optimization.

        Args:
            audio_track: Audio track to use
            image_path: Path to hero image
            output_path: Path for output video

        Returns:
            VideoProject with assembly details
        """
        logger.info(f"Assembling static video: {output_path}")
        logger.info(f"Audio duration: {audio_track.total_duration_seconds:.1f}s")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        width, height = map(int, self.resolution.split("x"))

        # FFmpeg command for static image + audio
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", str(image_path),
            "-i", str(audio_track.file_path),
            "-c:v", self.video_codec,
            "-tune", "stillimage",
            "-c:a", self.audio_codec,
            "-b:a", self.audio_bitrate,
            "-pix_fmt", "yuv420p",
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
            "-shortest",
            "-crf", str(self.crf),
            "-preset", "medium",
            str(output_path),
        ]

        logger.debug(f"FFmpeg command: {' '.join(cmd)}")

        process = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

        if process.returncode != 0:
            logger.error(f"FFmpeg error: {process.stderr}")
            raise RuntimeError(f"FFmpeg failed: {process.stderr}")

        # Get file size
        file_size = output_path.stat().st_size

        logger.info(f"Video assembled: {output_path} ({file_size / 1024 / 1024:.1f} MB)")

        return VideoProject(
            topic_id=audio_track.topic_id,
            title=audio_track.topic_id,  # Will be updated later
            audio_track=audio_track,
            slides=[
                ImageSlide(
                    slide_number=0,
                    file_path=image_path,
                    start_time_seconds=0,
                    duration_seconds=audio_track.total_duration_seconds,
                )
            ],
            hero_image_path=image_path,
            output_path=output_path,
            resolution=self.resolution,
            framerate=self.framerate,
            duration_seconds=audio_track.total_duration_seconds,
            file_size_bytes=file_size,
        )

    async def assemble_slideshow(
        self,
        audio_track: AudioTrack,
        image_paths: list[Path],
        output_path: Path,
        slide_duration: float = 300.0,  # 5 minutes per slide
        transition_duration: float = 2.0,
        transition_type: str = "crossfade",
    ) -> VideoProject:
        """
        Assemble video with slideshow of images.

        Images transition smoothly using crossfade effects.

        Args:
            audio_track: Audio track to use
            image_paths: List of image paths for slideshow
            output_path: Path for output video
            slide_duration: Duration per slide in seconds
            transition_duration: Transition duration in seconds
            transition_type: Type of transition (crossfade, fade)

        Returns:
            VideoProject with assembly details
        """
        logger.info(f"Assembling slideshow video: {output_path}")
        logger.info(f"Slides: {len(image_paths)}, Duration per slide: {slide_duration}s")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        width, height = map(int, self.resolution.split("x"))
        total_duration = audio_track.total_duration_seconds

        # Calculate actual slide durations to fit audio
        num_slides = len(image_paths)
        if num_slides == 0:
            raise ValueError("No images provided for slideshow")

        # Adjust slide duration to fit total audio
        actual_slide_duration = total_duration / num_slides

        # Build complex filter for crossfades
        filter_complex = self._build_slideshow_filter(
            num_slides=num_slides,
            slide_duration=actual_slide_duration,
            transition_duration=transition_duration,
            width=width,
            height=height,
        )

        # Build input arguments
        inputs = []
        for img_path in image_paths:
            inputs.extend(["-loop", "1", "-t", str(actual_slide_duration + transition_duration), "-i", str(img_path)])

        # Add audio input
        inputs.extend(["-i", str(audio_track.file_path)])

        # FFmpeg command
        cmd = [
            "ffmpeg", "-y",
            *inputs,
            "-filter_complex", filter_complex,
            "-map", "[outv]",
            "-map", f"{len(image_paths)}:a",
            "-c:v", self.video_codec,
            "-c:a", self.audio_codec,
            "-b:a", self.audio_bitrate,
            "-pix_fmt", "yuv420p",
            "-crf", str(self.crf),
            "-preset", "medium",
            "-shortest",
            str(output_path),
        ]

        logger.debug(f"FFmpeg command: {' '.join(cmd)}")

        process = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

        if process.returncode != 0:
            logger.error(f"FFmpeg error: {process.stderr}")
            # Fall back to static video with first image
            logger.warning("Falling back to static video assembly")
            return await self.assemble_static(
                audio_track=audio_track,
                image_path=image_paths[0],
                output_path=output_path,
            )

        file_size = output_path.stat().st_size
        logger.info(f"Slideshow video assembled: {output_path} ({file_size / 1024 / 1024:.1f} MB)")

        # Build slide metadata
        slides = []
        current_time = 0.0
        for i, img_path in enumerate(image_paths):
            slides.append(
                ImageSlide(
                    slide_number=i,
                    file_path=img_path,
                    start_time_seconds=current_time,
                    duration_seconds=actual_slide_duration,
                    transition_type=transition_type,
                )
            )
            current_time += actual_slide_duration

        return VideoProject(
            topic_id=audio_track.topic_id,
            title=audio_track.topic_id,
            audio_track=audio_track,
            slides=slides,
            hero_image_path=image_paths[0],
            output_path=output_path,
            resolution=self.resolution,
            framerate=self.framerate,
            duration_seconds=total_duration,
            file_size_bytes=file_size,
        )

    def _build_slideshow_filter(
        self,
        num_slides: int,
        slide_duration: float,
        transition_duration: float,
        width: int,
        height: int,
    ) -> str:
        """
        Build FFmpeg filter_complex string for slideshow with crossfades.

        Args:
            num_slides: Number of slides
            slide_duration: Duration per slide
            transition_duration: Crossfade duration
            width: Output width
            height: Output height

        Returns:
            filter_complex string
        """
        filters = []

        # Scale and pad each input
        for i in range(num_slides):
            filters.append(
                f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={self.framerate}[v{i}]"
            )

        # Build crossfade chain
        if num_slides == 1:
            filters.append(f"[v0]copy[outv]")
        else:
            # First crossfade
            offset = slide_duration - transition_duration
            filters.append(
                f"[v0][v1]xfade=transition=fade:duration={transition_duration}:offset={offset}[vx0]"
            )

            # Subsequent crossfades
            for i in range(2, num_slides):
                offset = (i * slide_duration) - (i * transition_duration) + transition_duration * (i - 1)
                offset = max(offset, slide_duration * (i - 1))  # Ensure positive offset
                prev = f"vx{i-2}"
                curr = f"v{i}"
                out = f"vx{i-1}" if i < num_slides - 1 else "outv"
                filters.append(
                    f"[{prev}][{curr}]xfade=transition=fade:duration={transition_duration}:offset={offset:.2f}[{out}]"
                )

            # If only 2 slides, rename output
            if num_slides == 2:
                filters[-1] = filters[-1].replace("[vx0]", "[outv]")

        return ";".join(filters)

    async def assemble_ken_burns(
        self,
        audio_track: AudioTrack,
        image_path: Path,
        output_path: Path,
        zoom_factor: float = 1.1,
        pan_direction: str = "right",
    ) -> VideoProject:
        """
        Assemble video with Ken Burns effect (slow zoom/pan).

        Creates subtle movement on a static image for visual interest.

        Args:
            audio_track: Audio track to use
            image_path: Path to image
            output_path: Path for output video
            zoom_factor: Maximum zoom (1.0 = no zoom, 1.1 = 10% zoom)
            pan_direction: Direction of pan (left, right, up, down)

        Returns:
            VideoProject with assembly details
        """
        logger.info(f"Assembling Ken Burns video: {output_path}")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        width, height = map(int, self.resolution.split("x"))
        duration = audio_track.total_duration_seconds

        # Build zoompan filter
        # This creates a slow zoom from 1.0 to zoom_factor over the video duration
        zoom_frames = int(duration * self.framerate)

        # Calculate zoom increment per frame
        zoom_per_frame = (zoom_factor - 1.0) / zoom_frames

        # Pan calculation based on direction
        if pan_direction == "right":
            x_expr = f"(iw-iw/zoom)/2+((iw-iw/zoom)/2)*on/{zoom_frames}"
            y_expr = "(ih-ih/zoom)/2"
        elif pan_direction == "left":
            x_expr = f"(iw-iw/zoom)/2-((iw-iw/zoom)/2)*on/{zoom_frames}"
            y_expr = "(ih-ih/zoom)/2"
        elif pan_direction == "down":
            x_expr = "(iw-iw/zoom)/2"
            y_expr = f"(ih-ih/zoom)/2+((ih-ih/zoom)/2)*on/{zoom_frames}"
        else:  # up
            x_expr = "(iw-iw/zoom)/2"
            y_expr = f"(ih-ih/zoom)/2-((ih-ih/zoom)/2)*on/{zoom_frames}"

        zoompan_filter = (
            f"zoompan=z='1+{zoom_per_frame}*on':x='{x_expr}':y='{y_expr}':"
            f"d={zoom_frames}:s={width}x{height}:fps={self.framerate}"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(image_path),
            "-i", str(audio_track.file_path),
            "-filter_complex", f"[0:v]{zoompan_filter}[v]",
            "-map", "[v]",
            "-map", "1:a",
            "-c:v", self.video_codec,
            "-c:a", self.audio_codec,
            "-b:a", self.audio_bitrate,
            "-pix_fmt", "yuv420p",
            "-crf", str(self.crf),
            "-preset", "medium",
            "-t", str(duration),
            str(output_path),
        ]

        logger.debug(f"FFmpeg command: {' '.join(cmd)}")

        process = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )

        if process.returncode != 0:
            logger.error(f"FFmpeg error: {process.stderr}")
            # Fall back to static
            logger.warning("Ken Burns failed, falling back to static")
            return await self.assemble_static(
                audio_track=audio_track,
                image_path=image_path,
                output_path=output_path,
            )

        file_size = output_path.stat().st_size
        logger.info(f"Ken Burns video assembled: {output_path} ({file_size / 1024 / 1024:.1f} MB)")

        return VideoProject(
            topic_id=audio_track.topic_id,
            title=audio_track.topic_id,
            audio_track=audio_track,
            slides=[
                ImageSlide(
                    slide_number=0,
                    file_path=image_path,
                    start_time_seconds=0,
                    duration_seconds=duration,
                )
            ],
            hero_image_path=image_path,
            output_path=output_path,
            resolution=self.resolution,
            framerate=self.framerate,
            duration_seconds=duration,
            file_size_bytes=file_size,
        )

    async def generate_thumbnail(
        self,
        video_path: Path,
        output_path: Path,
        timestamp: float = 10.0,
    ) -> Path:
        """
        Generate a thumbnail from the video.

        Args:
            video_path: Path to video file
            output_path: Path for thumbnail image
            timestamp: Time in video to extract frame

        Returns:
            Path to thumbnail
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            "ffmpeg", "-y",
            "-ss", str(timestamp),
            "-i", str(video_path),
            "-vframes", "1",
            "-q:v", "2",
            str(output_path),
        ]

        process = subprocess.run(cmd, capture_output=True, text=True)

        if process.returncode != 0:
            logger.error(f"Thumbnail generation failed: {process.stderr}")
            raise RuntimeError(f"Failed to generate thumbnail: {process.stderr}")

        logger.info(f"Thumbnail generated: {output_path}")
        return output_path

    def get_video_info(self, video_path: Path) -> dict:
        """
        Get video file information using ffprobe.

        Args:
            video_path: Path to video file

        Returns:
            Dict with video information
        """
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]

        process = subprocess.run(cmd, capture_output=True, text=True)

        if process.returncode != 0:
            raise RuntimeError(f"ffprobe failed: {process.stderr}")

        import json
        return json.loads(process.stdout)
