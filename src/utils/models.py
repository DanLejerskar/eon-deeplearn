"""
Data models for EON DeepLearn.

Pydantic models representing the core data structures used throughout the pipeline.
"""

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field


class NarratorProfile(str, Enum):
    """Available narrator voice profiles."""
    PRIMARY = "primary"  # Calm, authoritative British accent
    TECHNICAL = "technical"  # Clear, precise American accent
    CONVERSATIONAL = "conversational"  # Warm, approachable voice


class TopicStatus(str, Enum):
    """Processing status of a topic."""
    PENDING = "pending"
    INGESTING = "ingesting"
    SCRIPTING = "scripting"
    SYNTHESIZING = "synthesizing"
    ASSEMBLING = "assembling"
    PUBLISHING = "publishing"
    COMPLETED = "completed"
    FAILED = "failed"


class LearningObjective(BaseModel):
    """A single learning objective for a topic."""
    id: str
    description: str
    level: str = Field(default="understand", description="Bloom's taxonomy level")


class Module(BaseModel):
    """A content module within a topic."""
    id: str
    title: str
    content: str
    key_concepts: list[str] = Field(default_factory=list)
    duration_minutes: int = Field(default=30)


class Assessment(BaseModel):
    """An assessment question for a topic."""
    id: str
    question: str
    answer: str
    explanation: Optional[str] = None


class Topic(BaseModel):
    """
    Complete topic data structure from Virtual Campus.

    This is the input format for the Content Ingestion stage.
    """
    id: str = Field(..., description="Unique topic identifier")
    title: str = Field(..., description="Topic display title")
    description: str = Field(..., description="Brief topic description")
    category: str = Field(..., description="Primary category (e.g., 'Manufacturing', 'Healthcare')")
    subcategory: Optional[str] = Field(None, description="Subcategory for classification")

    learning_objectives: list[LearningObjective] = Field(default_factory=list)
    modules: list[Module] = Field(default_factory=list)
    assessments: list[Assessment] = Field(default_factory=list)

    prerequisites: list[str] = Field(default_factory=list, description="IDs of prerequisite topics")
    technical_terms: dict[str, str] = Field(
        default_factory=dict,
        description="Technical terms with pronunciations: {'term': 'pronunciation'}"
    )

    difficulty_level: str = Field(default="intermediate")
    estimated_duration_hours: float = Field(default=6.0)
    target_audience: str = Field(default="Professionals seeking career development")

    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    version: str = Field(default="1.0")

    # Processing state
    status: TopicStatus = Field(default=TopicStatus.PENDING)

    def to_script_context(self) -> dict:
        """Convert topic to context dict for script generation prompt."""
        return {
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "learning_objectives": [obj.description for obj in self.learning_objectives],
            "modules": [
                {
                    "title": m.title,
                    "content": m.content,
                    "key_concepts": m.key_concepts,
                }
                for m in self.modules
            ],
            "technical_terms": self.technical_terms,
            "target_audience": self.target_audience,
            "difficulty_level": self.difficulty_level,
        }


class ScriptSection(BaseModel):
    """A section of the generated script."""
    title: str
    content: str
    word_count: int
    start_time_estimate: str = Field(description="Estimated timestamp (e.g., '01:30:00')")
    is_recap: bool = Field(default=False)


class Script(BaseModel):
    """
    Generated script for a topic.

    Output of the Script Generation stage.
    """
    topic_id: str
    title: str
    narrator_profile: NarratorProfile = Field(default=NarratorProfile.PRIMARY)

    # Script content
    introduction: str
    sections: list[ScriptSection] = Field(default_factory=list)
    conclusion: str
    call_to_action: str

    # Full script text with markers
    full_text: str = Field(..., description="Complete script with [PAUSE] and pronunciation markers")

    # Metadata
    total_word_count: int
    estimated_duration_minutes: int
    pronunciation_guides: dict[str, str] = Field(default_factory=dict)

    generated_at: datetime = Field(default_factory=datetime.utcnow)
    model_used: str = Field(default="claude-3-sonnet-20240229")


class AudioSegment(BaseModel):
    """
    An audio segment produced by voice synthesis.
    """
    segment_id: int
    file_path: Path
    duration_seconds: float
    word_count: int
    start_offset_seconds: float = Field(default=0.0)

    # Quality metrics
    sample_rate: int = Field(default=24000)
    loudness_lufs: Optional[float] = None


class AudioTrack(BaseModel):
    """
    Complete audio track for a topic.

    Output of the Voice Synthesis stage.
    """
    topic_id: str
    file_path: Path
    segments: list[AudioSegment] = Field(default_factory=list)

    total_duration_seconds: float
    sample_rate: int = Field(default=24000)
    loudness_lufs: float = Field(default=-16.0)

    narrator_profile: NarratorProfile
    voice_reference_used: Optional[Path] = None

    generated_at: datetime = Field(default_factory=datetime.utcnow)


class ImageSlide(BaseModel):
    """A single image slide for the video."""
    slide_number: int
    file_path: Path
    prompt_used: Optional[str] = None
    start_time_seconds: float
    duration_seconds: float
    transition_type: str = Field(default="crossfade")


class VideoProject(BaseModel):
    """
    Video project combining audio and visuals.

    Output of the Visual Assembly stage.
    """
    topic_id: str
    title: str

    # Component files
    audio_track: AudioTrack
    slides: list[ImageSlide] = Field(default_factory=list)
    hero_image_path: Optional[Path] = None

    # Output
    output_path: Path
    thumbnail_path: Optional[Path] = None

    # Video specs
    resolution: str = Field(default="1920x1080")
    framerate: int = Field(default=30)
    duration_seconds: float
    file_size_bytes: Optional[int] = None

    assembled_at: datetime = Field(default_factory=datetime.utcnow)


class YouTubeMetadata(BaseModel):
    """
    Metadata for YouTube upload.

    Used by the Output Publishing stage.
    """
    topic_id: str

    # Video metadata
    title: str = Field(..., max_length=100)
    description: str = Field(..., max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=500)

    # Settings
    category_id: int = Field(default=27, description="27 = Education")
    privacy_status: str = Field(default="public")
    default_language: str = Field(default="en")
    made_for_kids: bool = Field(default=False)

    # Timestamps for description
    chapters: list[dict] = Field(
        default_factory=list,
        description="List of {'time': '00:00:00', 'title': 'Chapter name'}"
    )

    # URLs
    virtual_campus_link: str = Field(default="https://virtualcampus.eon.com")

    # Upload result
    video_id: Optional[str] = None
    video_url: Optional[str] = None
    uploaded_at: Optional[datetime] = None


class PipelineJob(BaseModel):
    """
    A complete pipeline job tracking all stages.
    """
    job_id: str
    topic_id: str
    status: TopicStatus = Field(default=TopicStatus.PENDING)

    # Stage outputs
    topic: Optional[Topic] = None
    script: Optional[Script] = None
    audio_track: Optional[AudioTrack] = None
    video_project: Optional[VideoProject] = None
    youtube_metadata: Optional[YouTubeMetadata] = None

    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Error tracking
    error_message: Optional[str] = None
    error_stage: Optional[str] = None
    retry_count: int = Field(default=0)

    def duration_seconds(self) -> Optional[float]:
        """Calculate job duration if completed."""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
