"""
Audio Processing Utilities

Handles audio manipulation, normalization, format conversion,
and quality validation for the voice synthesis pipeline.
"""

from pathlib import Path
from typing import Optional, Tuple
import numpy as np

from ..utils.logging import get_logger

logger = get_logger(__name__)


class AudioProcessor:
    """
    Utility class for audio processing operations.

    Handles normalization, format conversion, quality checks,
    and audio manipulation for the DeepLearn pipeline.
    """

    def __init__(
        self,
        sample_rate: int = 24000,
        target_lufs: float = -16.0,
        min_duration: float = 0.1,  # seconds
    ):
        """
        Initialize the audio processor.

        Args:
            sample_rate: Target sample rate for all operations
            target_lufs: Target loudness in LUFS
            min_duration: Minimum valid segment duration
        """
        self.sample_rate = sample_rate
        self.target_lufs = target_lufs
        self.min_duration = min_duration

    def load_audio(self, path: Path) -> Tuple[np.ndarray, int]:
        """
        Load audio file and return data with sample rate.

        Args:
            path: Path to audio file

        Returns:
            Tuple of (audio_data, sample_rate)
        """
        import soundfile as sf

        audio, sr = sf.read(str(path))

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        return audio, sr

    def save_audio(
        self,
        audio: np.ndarray,
        path: Path,
        sample_rate: Optional[int] = None,
    ) -> Path:
        """
        Save audio data to file.

        Args:
            audio: Audio data array
            path: Output path
            sample_rate: Sample rate (defaults to self.sample_rate)

        Returns:
            Path to saved file
        """
        import soundfile as sf

        sr = sample_rate or self.sample_rate
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        sf.write(str(path), audio, sr)
        return path

    def resample(
        self,
        audio: np.ndarray,
        original_sr: int,
        target_sr: Optional[int] = None,
    ) -> np.ndarray:
        """
        Resample audio to target sample rate.

        Args:
            audio: Input audio data
            original_sr: Original sample rate
            target_sr: Target sample rate (defaults to self.sample_rate)

        Returns:
            Resampled audio data
        """
        import librosa

        target_sr = target_sr or self.sample_rate

        if original_sr == target_sr:
            return audio

        return librosa.resample(audio, orig_sr=original_sr, target_sr=target_sr)

    def normalize_loudness(
        self,
        audio: np.ndarray,
        sample_rate: Optional[int] = None,
        target_lufs: Optional[float] = None,
    ) -> Tuple[np.ndarray, float]:
        """
        Normalize audio to target loudness.

        Args:
            audio: Input audio data
            sample_rate: Sample rate
            target_lufs: Target loudness (defaults to self.target_lufs)

        Returns:
            Tuple of (normalized_audio, achieved_loudness)
        """
        import pyloudnorm as pyln

        sr = sample_rate or self.sample_rate
        target = target_lufs or self.target_lufs

        meter = pyln.Meter(sr)
        current_loudness = meter.integrated_loudness(audio)

        if np.isinf(current_loudness):
            logger.warning("Audio is silent, skipping normalization")
            return audio, float("-inf")

        normalized = pyln.normalize.loudness(audio, current_loudness, target)

        # Prevent clipping
        peak = np.max(np.abs(normalized))
        if peak > 0.99:
            normalized = normalized * (0.99 / peak)

        final_loudness = meter.integrated_loudness(normalized)

        return normalized, final_loudness

    def apply_fade(
        self,
        audio: np.ndarray,
        fade_in_ms: float = 50,
        fade_out_ms: float = 50,
        sample_rate: Optional[int] = None,
    ) -> np.ndarray:
        """
        Apply fade in and fade out to audio.

        Args:
            audio: Input audio data
            fade_in_ms: Fade in duration in milliseconds
            fade_out_ms: Fade out duration in milliseconds
            sample_rate: Sample rate

        Returns:
            Audio with fades applied
        """
        sr = sample_rate or self.sample_rate

        fade_in_samples = int(fade_in_ms * sr / 1000)
        fade_out_samples = int(fade_out_ms * sr / 1000)

        result = audio.copy()

        # Apply fade in
        if fade_in_samples > 0 and fade_in_samples < len(result):
            fade_in = np.linspace(0, 1, fade_in_samples)
            result[:fade_in_samples] *= fade_in

        # Apply fade out
        if fade_out_samples > 0 and fade_out_samples < len(result):
            fade_out = np.linspace(1, 0, fade_out_samples)
            result[-fade_out_samples:] *= fade_out

        return result

    def concatenate_with_crossfade(
        self,
        audio_segments: list[np.ndarray],
        crossfade_ms: float = 50,
        sample_rate: Optional[int] = None,
    ) -> np.ndarray:
        """
        Concatenate audio segments with crossfade transitions.

        Args:
            audio_segments: List of audio arrays to concatenate
            crossfade_ms: Crossfade duration in milliseconds
            sample_rate: Sample rate

        Returns:
            Concatenated audio with crossfades
        """
        if not audio_segments:
            return np.array([])

        if len(audio_segments) == 1:
            return audio_segments[0]

        sr = sample_rate or self.sample_rate
        crossfade_samples = int(crossfade_ms * sr / 1000)

        result = audio_segments[0].copy()

        for segment in audio_segments[1:]:
            if len(result) < crossfade_samples or len(segment) < crossfade_samples:
                # Not enough samples for crossfade, just concatenate
                result = np.concatenate([result, segment])
                continue

            # Create crossfade
            fade_out = np.linspace(1, 0, crossfade_samples)
            fade_in = np.linspace(0, 1, crossfade_samples)

            # Apply fades
            result[-crossfade_samples:] *= fade_out
            segment_start = segment[:crossfade_samples] * fade_in

            # Overlap and add
            result[-crossfade_samples:] += segment_start

            # Append the rest
            result = np.concatenate([result, segment[crossfade_samples:]])

        return result

    def insert_silence(
        self,
        audio: np.ndarray,
        position_samples: int,
        duration_ms: float,
        sample_rate: Optional[int] = None,
    ) -> np.ndarray:
        """
        Insert silence at a specific position.

        Args:
            audio: Input audio data
            position_samples: Position to insert silence
            duration_ms: Silence duration in milliseconds
            sample_rate: Sample rate

        Returns:
            Audio with silence inserted
        """
        sr = sample_rate or self.sample_rate
        silence_samples = int(duration_ms * sr / 1000)
        silence = np.zeros(silence_samples, dtype=audio.dtype)

        return np.concatenate([
            audio[:position_samples],
            silence,
            audio[position_samples:],
        ])

    def create_silence(
        self,
        duration_seconds: float,
        sample_rate: Optional[int] = None,
    ) -> np.ndarray:
        """
        Create a silence segment.

        Args:
            duration_seconds: Duration in seconds
            sample_rate: Sample rate

        Returns:
            Array of zeros representing silence
        """
        sr = sample_rate or self.sample_rate
        samples = int(duration_seconds * sr)
        return np.zeros(samples, dtype=np.float32)

    def get_duration(
        self,
        audio: np.ndarray,
        sample_rate: Optional[int] = None,
    ) -> float:
        """
        Get audio duration in seconds.

        Args:
            audio: Audio data
            sample_rate: Sample rate

        Returns:
            Duration in seconds
        """
        sr = sample_rate or self.sample_rate
        return len(audio) / sr

    def validate_audio(
        self,
        audio: np.ndarray,
        sample_rate: Optional[int] = None,
    ) -> dict:
        """
        Validate audio and return quality metrics.

        Args:
            audio: Audio data to validate
            sample_rate: Sample rate

        Returns:
            Dict with validation results and metrics
        """
        sr = sample_rate or self.sample_rate
        duration = len(audio) / sr

        result = {
            "valid": True,
            "duration_seconds": duration,
            "sample_rate": sr,
            "samples": len(audio),
            "peak_amplitude": float(np.max(np.abs(audio))),
            "rms_amplitude": float(np.sqrt(np.mean(audio**2))),
            "is_silent": False,
            "is_clipping": False,
            "warnings": [],
        }

        # Check for silence
        if result["rms_amplitude"] < 0.001:
            result["is_silent"] = True
            result["warnings"].append("Audio appears to be silent")

        # Check for clipping
        if result["peak_amplitude"] > 0.99:
            result["is_clipping"] = True
            result["warnings"].append("Audio may be clipping")

        # Check minimum duration
        if duration < self.min_duration:
            result["valid"] = False
            result["warnings"].append(f"Duration too short: {duration:.3f}s")

        # Check for NaN or Inf
        if np.any(np.isnan(audio)) or np.any(np.isinf(audio)):
            result["valid"] = False
            result["warnings"].append("Audio contains NaN or Inf values")

        return result

    def convert_to_wav(
        self,
        input_path: Path,
        output_path: Path,
        target_sr: Optional[int] = None,
    ) -> Path:
        """
        Convert any supported audio format to WAV.

        Args:
            input_path: Input audio file
            output_path: Output WAV path
            target_sr: Target sample rate (defaults to self.sample_rate)

        Returns:
            Path to output file
        """
        audio, sr = self.load_audio(input_path)

        target_sr = target_sr or self.sample_rate
        if sr != target_sr:
            audio = self.resample(audio, sr, target_sr)

        return self.save_audio(audio, output_path, target_sr)

    def get_file_info(self, path: Path) -> dict:
        """
        Get audio file information.

        Args:
            path: Path to audio file

        Returns:
            Dict with file information
        """
        import soundfile as sf

        info = sf.info(str(path))

        return {
            "path": str(path),
            "format": info.format,
            "subtype": info.subtype,
            "channels": info.channels,
            "sample_rate": info.samplerate,
            "frames": info.frames,
            "duration_seconds": info.duration,
            "duration_formatted": self._format_duration(info.duration),
        }

    def _format_duration(self, seconds: float) -> str:
        """Format duration as HH:MM:SS."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
