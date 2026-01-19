"""
Text-to-Speech Engine

Wrapper for Coqui XTTS v2 that handles chunked synthesis,
voice cloning, and audio generation for long-form content.
"""

import re
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
import numpy as np

from ..utils.logging import get_logger
from ..utils.models import Script, AudioSegment, AudioTrack, NarratorProfile

logger = get_logger(__name__)


class TTSEngine(ABC):
    """Abstract base class for TTS engines."""

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_reference: Optional[Path] = None,
    ) -> AudioSegment:
        """Synthesize text to audio."""
        pass

    @abstractmethod
    async def synthesize_script(
        self,
        script: Script,
        output_dir: Path,
        voice_reference: Optional[Path] = None,
    ) -> AudioTrack:
        """Synthesize a complete script to audio."""
        pass


class CoquiXTTSEngine(TTSEngine):
    """
    Coqui XTTS v2 Text-to-Speech Engine.

    Provides high-quality voice synthesis with voice cloning capabilities.
    Designed for long-form content generation with consistent voice profiles.
    """

    def __init__(
        self,
        model_name: str = "tts_models/multilingual/multi-dataset/xtts_v2",
        language: str = "en",
        chunk_size: int = 250,  # words per chunk
        sample_rate: int = 24000,
        device: str = "cuda",  # cuda or cpu
    ):
        """
        Initialize the XTTS engine.

        Args:
            model_name: Coqui TTS model identifier
            language: Target language code
            chunk_size: Words per synthesis chunk (250 is optimal for XTTS)
            sample_rate: Output audio sample rate
            device: Compute device (cuda for GPU, cpu for CPU)
        """
        self.model_name = model_name
        self.language = language
        self.chunk_size = chunk_size
        self.sample_rate = sample_rate
        self.device = device

        self._model = None
        self._is_initialized = False

    def _ensure_initialized(self):
        """Lazy initialization of the TTS model."""
        if self._is_initialized:
            return

        logger.info(f"Loading Coqui XTTS model: {self.model_name}")
        logger.info(f"Device: {self.device}")

        try:
            from TTS.api import TTS

            self._model = TTS(model_name=self.model_name, progress_bar=True)

            # Move to specified device
            if self.device == "cuda":
                import torch
                if torch.cuda.is_available():
                    self._model = self._model.to("cuda")
                    logger.info("Model loaded on CUDA GPU")
                else:
                    logger.warning("CUDA not available, falling back to CPU")
                    self.device = "cpu"
            else:
                logger.info("Model loaded on CPU")

            self._is_initialized = True

        except ImportError as e:
            logger.error(f"Failed to import TTS: {e}")
            raise RuntimeError(
                "Coqui TTS not installed. Run: pip install TTS"
            ) from e

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_reference: Optional[Path] = None,
    ) -> AudioSegment:
        """
        Synthesize a single text chunk to audio.

        Args:
            text: Text to synthesize
            output_path: Path for output audio file
            voice_reference: Path to reference audio for voice cloning

        Returns:
            AudioSegment with file info
        """
        self._ensure_initialized()

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        logger.debug(f"Synthesizing {len(text.split())} words to {output_path}")

        try:
            if voice_reference and Path(voice_reference).exists():
                # Use voice cloning
                self._model.tts_to_file(
                    text=text,
                    file_path=str(output_path),
                    speaker_wav=str(voice_reference),
                    language=self.language,
                )
            else:
                # Use default voice
                self._model.tts_to_file(
                    text=text,
                    file_path=str(output_path),
                    language=self.language,
                )

            # Get audio duration
            import soundfile as sf
            info = sf.info(str(output_path))
            duration = info.duration

            return AudioSegment(
                segment_id=0,
                file_path=output_path,
                duration_seconds=duration,
                word_count=len(text.split()),
                sample_rate=self.sample_rate,
            )

        except Exception as e:
            logger.error(f"TTS synthesis failed: {e}")
            raise

    async def synthesize_script(
        self,
        script: Script,
        output_dir: Path,
        voice_reference: Optional[Path] = None,
    ) -> AudioTrack:
        """
        Synthesize a complete script to audio.

        Handles chunking, pause insertion, and segment concatenation.

        Args:
            script: Complete script to synthesize
            output_dir: Directory for output files
            voice_reference: Path to reference audio for voice cloning

        Returns:
            AudioTrack with complete audio and metadata
        """
        self._ensure_initialized()

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Synthesizing script: {script.title}")
        logger.info(f"Total words: {script.total_word_count:,}")
        logger.info(f"Estimated duration: {script.estimated_duration_minutes} minutes")

        # Clean script and extract pause markers
        from ..script_gen.script_generator import clean_script_for_tts, parse_script_markers

        markers = parse_script_markers(script.full_text)
        clean_text = clean_script_for_tts(script.full_text)

        # Split into chunks
        chunks = self._split_into_chunks(clean_text, markers["pauses"])

        logger.info(f"Split into {len(chunks)} chunks")

        segments = []
        current_offset = 0.0

        for i, (chunk_text, pause_after) in enumerate(chunks):
            if not chunk_text.strip():
                continue

            logger.info(f"Synthesizing chunk {i+1}/{len(chunks)} ({len(chunk_text.split())} words)")

            # Generate segment
            segment_path = output_dir / f"segment_{i:04d}.wav"

            segment = await self.synthesize(
                text=chunk_text,
                output_path=segment_path,
                voice_reference=voice_reference,
            )

            segment.segment_id = i
            segment.start_offset_seconds = current_offset

            segments.append(segment)
            current_offset += segment.duration_seconds

            # Add pause if needed
            if pause_after > 0:
                current_offset += pause_after

        # Concatenate all segments with pauses
        final_path = output_dir / f"{script.topic_id}_full.wav"
        total_duration = await self._concatenate_segments(
            segments=segments,
            pauses=[c[1] for c in chunks],
            output_path=final_path,
        )

        # Normalize audio
        normalized_path = output_dir / f"{script.topic_id}_normalized.wav"
        loudness = await self._normalize_audio(final_path, normalized_path)

        return AudioTrack(
            topic_id=script.topic_id,
            file_path=normalized_path,
            segments=segments,
            total_duration_seconds=total_duration,
            sample_rate=self.sample_rate,
            loudness_lufs=loudness,
            narrator_profile=script.narrator_profile,
            voice_reference_used=voice_reference,
        )

    def _split_into_chunks(
        self,
        text: str,
        pause_markers: list[tuple[int, int]],
    ) -> list[tuple[str, int]]:
        """
        Split text into synthesis chunks, respecting pause markers.

        Args:
            text: Full text to split
            pause_markers: List of (position, duration) for pauses

        Returns:
            List of (chunk_text, pause_after_seconds) tuples
        """
        # Split by sentences first
        sentences = re.split(r'(?<=[.!?])\s+', text)

        chunks = []
        current_chunk = []
        current_word_count = 0

        for sentence in sentences:
            sentence_words = len(sentence.split())

            # If adding this sentence exceeds chunk size, start new chunk
            if current_word_count + sentence_words > self.chunk_size and current_chunk:
                chunks.append((" ".join(current_chunk), 0))
                current_chunk = []
                current_word_count = 0

            current_chunk.append(sentence)
            current_word_count += sentence_words

        # Don't forget the last chunk
        if current_chunk:
            chunks.append((" ".join(current_chunk), 0))

        # Add pause durations based on markers
        # This is a simplified approach - in production, you'd map
        # marker positions to chunk boundaries more precisely
        if pause_markers and len(chunks) > 1:
            pause_interval = len(chunks) // len(pause_markers)
            for i, (pos, duration) in enumerate(pause_markers):
                chunk_idx = min(i * pause_interval + pause_interval - 1, len(chunks) - 1)
                text, _ = chunks[chunk_idx]
                chunks[chunk_idx] = (text, duration)

        return chunks

    async def _concatenate_segments(
        self,
        segments: list[AudioSegment],
        pauses: list[int],
        output_path: Path,
    ) -> float:
        """
        Concatenate audio segments with pauses between them.

        Args:
            segments: List of audio segments
            pauses: Pause duration after each segment (seconds)
            output_path: Path for output file

        Returns:
            Total duration in seconds
        """
        import soundfile as sf

        all_audio = []
        total_duration = 0.0

        for i, segment in enumerate(segments):
            # Read segment audio
            audio, sr = sf.read(str(segment.file_path))
            all_audio.append(audio)
            total_duration += len(audio) / sr

            # Add silence for pause
            if i < len(pauses) and pauses[i] > 0:
                silence = np.zeros(int(pauses[i] * sr))
                all_audio.append(silence)
                total_duration += pauses[i]

            # Add small crossfade gap (50ms)
            if i < len(segments) - 1:
                gap = np.zeros(int(0.05 * sr))
                all_audio.append(gap)
                total_duration += 0.05

        # Concatenate all audio
        final_audio = np.concatenate(all_audio)

        # Write output
        sf.write(str(output_path), final_audio, self.sample_rate)

        logger.info(f"Concatenated audio: {total_duration:.1f}s ({total_duration/60:.1f} min)")
        return total_duration

    async def _normalize_audio(
        self,
        input_path: Path,
        output_path: Path,
        target_lufs: float = -16.0,
    ) -> float:
        """
        Normalize audio to target loudness.

        Args:
            input_path: Input audio file
            output_path: Output normalized audio file
            target_lufs: Target loudness in LUFS

        Returns:
            Actual loudness achieved
        """
        import soundfile as sf
        import pyloudnorm as pyln

        # Read audio
        audio, sr = sf.read(str(input_path))

        # Measure current loudness
        meter = pyln.Meter(sr)
        current_loudness = meter.integrated_loudness(audio)

        logger.info(f"Current loudness: {current_loudness:.1f} LUFS")

        # Normalize to target
        normalized_audio = pyln.normalize.loudness(audio, current_loudness, target_lufs)

        # Prevent clipping
        peak = np.max(np.abs(normalized_audio))
        if peak > 0.99:
            normalized_audio = normalized_audio * (0.99 / peak)
            logger.warning(f"Applied peak limiting (peak was {peak:.3f})")

        # Verify final loudness
        final_loudness = meter.integrated_loudness(normalized_audio)
        logger.info(f"Final loudness: {final_loudness:.1f} LUFS")

        # Write output
        sf.write(str(output_path), normalized_audio, sr)

        return final_loudness


class MockTTSEngine(TTSEngine):
    """
    Mock TTS engine for testing without GPU.

    Generates silence with appropriate duration based on word count.
    Useful for testing the pipeline without actual TTS synthesis.
    """

    def __init__(self, sample_rate: int = 24000, words_per_minute: int = 150):
        self.sample_rate = sample_rate
        self.words_per_minute = words_per_minute

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_reference: Optional[Path] = None,
    ) -> AudioSegment:
        """Generate silence matching expected duration."""
        import soundfile as sf

        word_count = len(text.split())
        duration = (word_count / self.words_per_minute) * 60  # seconds

        # Generate silence
        samples = int(duration * self.sample_rate)
        audio = np.zeros(samples, dtype=np.float32)

        # Add very quiet noise to avoid completely silent file issues
        audio += np.random.randn(samples).astype(np.float32) * 0.0001

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_path), audio, self.sample_rate)

        return AudioSegment(
            segment_id=0,
            file_path=output_path,
            duration_seconds=duration,
            word_count=word_count,
            sample_rate=self.sample_rate,
        )

    async def synthesize_script(
        self,
        script: Script,
        output_dir: Path,
        voice_reference: Optional[Path] = None,
    ) -> AudioTrack:
        """Generate mock audio for entire script."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Mock synthesizing script: {script.title}")

        # Calculate total duration
        total_duration = (script.total_word_count / self.words_per_minute) * 60

        # Generate single mock audio file
        output_path = output_dir / f"{script.topic_id}_mock.wav"

        segment = await self.synthesize(
            text=script.full_text,
            output_path=output_path,
        )

        return AudioTrack(
            topic_id=script.topic_id,
            file_path=output_path,
            segments=[segment],
            total_duration_seconds=total_duration,
            sample_rate=self.sample_rate,
            loudness_lufs=-16.0,
            narrator_profile=script.narrator_profile,
        )
