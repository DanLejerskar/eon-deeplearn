"""Voice Synthesis module for EON DeepLearn."""

from .tts_engine import TTSEngine, CoquiXTTSEngine
from .audio_processor import AudioProcessor

__all__ = ["TTSEngine", "CoquiXTTSEngine", "AudioProcessor"]
