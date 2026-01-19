"""
EON DeepLearn Configuration Settings

Central configuration management using Pydantic Settings.
All settings can be overridden via environment variables or .env file.
"""

from pathlib import Path
from typing import Literal, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Main configuration class for EON DeepLearn."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # =========================================================================
    # API Keys
    # =========================================================================
    anthropic_api_key: str = Field(..., description="Anthropic Claude API key")
    openai_api_key: Optional[str] = Field(None, description="OpenAI API key for DALL-E 3")

    # =========================================================================
    # Virtual Campus API
    # =========================================================================
    virtual_campus_api_url: str = Field(
        "https://api.virtualcampus.eon.com/v1",
        description="Virtual Campus API base URL"
    )
    virtual_campus_api_key: Optional[str] = Field(None, description="Virtual Campus API key")

    # =========================================================================
    # YouTube API
    # =========================================================================
    youtube_client_id: Optional[str] = Field(None)
    youtube_client_secret: Optional[str] = Field(None)
    youtube_refresh_token: Optional[str] = Field(None)
    youtube_category_id: int = Field(27, description="YouTube category (27=Education)")
    youtube_privacy_status: Literal["public", "private", "unlisted"] = Field("public")
    youtube_default_language: str = Field("en")

    # =========================================================================
    # Redis / Celery
    # =========================================================================
    redis_url: str = Field("redis://localhost:6379/0")
    celery_broker_url: Optional[str] = Field(None)
    celery_result_backend: Optional[str] = Field(None)

    @field_validator("celery_broker_url", "celery_result_backend", mode="before")
    @classmethod
    def default_celery_urls(cls, v, info):
        if v is None:
            return info.data.get("redis_url", "redis://localhost:6379/0")
        return v

    # =========================================================================
    # GPU Compute
    # =========================================================================
    gpu_provider: Literal["runpod", "lambda", "local"] = Field("local")
    runpod_api_key: Optional[str] = Field(None)
    runpod_gpu_type: str = Field("NVIDIA RTX 4090")
    lambda_api_key: Optional[str] = Field(None)

    # =========================================================================
    # Voice Synthesis
    # =========================================================================
    voice_reference_primary: Optional[Path] = Field(None)
    voice_reference_technical: Optional[Path] = Field(None)
    voice_reference_conversational: Optional[Path] = Field(None)

    tts_model: str = Field("tts_models/multilingual/multi-dataset/xtts_v2")
    tts_language: str = Field("en")
    tts_chunk_size: int = Field(250, description="Words per chunk for TTS")

    audio_sample_rate: int = Field(24000)
    audio_loudness_target: float = Field(-16.0, description="Target LUFS")

    # =========================================================================
    # Image Generation
    # =========================================================================
    image_provider: Literal["dalle3", "sdxl", "placeholder"] = Field("dalle3")
    sdxl_model_path: Optional[Path] = Field(None)

    image_width: int = Field(1920)
    image_height: int = Field(1080)
    images_per_video: int = Field(8, description="Number of images for slideshow")

    # =========================================================================
    # Video Settings
    # =========================================================================
    video_resolution: str = Field("1920x1080")
    video_framerate: int = Field(30)
    video_codec: str = Field("libx264")
    audio_codec: str = Field("aac")
    audio_bitrate: str = Field("192k")

    slide_duration: int = Field(300, description="Seconds per slide (5 min default)")
    slide_transition: Literal["crossfade", "fade", "none"] = Field("crossfade")
    slide_transition_duration: float = Field(2.0, description="Transition duration in seconds")

    # =========================================================================
    # Content Settings
    # =========================================================================
    target_word_count: int = Field(90000, description="Target ~6 hours at 150 WPM")
    recap_interval_minutes: int = Field(30)
    default_narrator: Literal["primary", "technical", "conversational"] = Field("primary")

    # =========================================================================
    # Paths
    # =========================================================================
    data_dir: Path = Field(Path("./data"))
    output_dir: Path = Field(Path("./data/videos"))
    scripts_dir: Path = Field(Path("./data/scripts"))
    audio_dir: Path = Field(Path("./data/audio"))
    images_dir: Path = Field(Path("./data/images"))
    topics_dir: Path = Field(Path("./data/topics"))

    # =========================================================================
    # Logging
    # =========================================================================
    log_level: str = Field("INFO")
    log_file: Optional[Path] = Field(Path("./logs/deeplearn.log"))

    # =========================================================================
    # CTA Settings
    # =========================================================================
    virtual_campus_url: str = Field("https://virtualcampus.eon.com")
    cta_text: str = Field(
        "Ready for hands-on learning? Visit EON Virtual Campus for immersive XR experiences."
    )

    def ensure_directories(self):
        """Create all required directories if they don't exist."""
        for path in [
            self.data_dir,
            self.output_dir,
            self.scripts_dir,
            self.audio_dir,
            self.images_dir,
            self.topics_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)

        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)


# Global settings instance
settings = Settings()
