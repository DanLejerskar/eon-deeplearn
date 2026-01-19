"""
Metadata Generator

Generates SEO-optimized titles, descriptions, tags, and timestamps
for YouTube video uploads.
"""

from typing import Optional
from ..utils.logging import get_logger
from ..utils.models import Topic, Script, VideoProject, YouTubeMetadata

logger = get_logger(__name__)


class MetadataGenerator:
    """
    Generates optimized YouTube metadata for DeepLearn videos.

    Creates SEO-friendly titles, descriptions with timestamps,
    and relevant tags for maximum discoverability.
    """

    def __init__(
        self,
        virtual_campus_url: str = "https://virtualcampus.eon.com",
        channel_name: str = "EON DeepLearn",
        default_language: str = "en",
    ):
        """
        Initialize the metadata generator.

        Args:
            virtual_campus_url: URL for Virtual Campus CTA
            channel_name: YouTube channel name
            default_language: Default content language
        """
        self.virtual_campus_url = virtual_campus_url
        self.channel_name = channel_name
        self.default_language = default_language

    def generate_metadata(
        self,
        topic: Topic,
        script: Script,
        video_project: VideoProject,
    ) -> YouTubeMetadata:
        """
        Generate complete YouTube metadata for a video.

        Args:
            topic: Original topic data
            script: Generated script
            video_project: Assembled video project

        Returns:
            YouTubeMetadata ready for upload
        """
        logger.info(f"Generating metadata for: {topic.title}")

        # Generate title
        title = self._generate_title(topic)

        # Generate description with timestamps
        chapters = self._generate_chapters(script)
        description = self._generate_description(topic, script, chapters)

        # Generate tags
        tags = self._generate_tags(topic)

        return YouTubeMetadata(
            topic_id=topic.id,
            title=title,
            description=description,
            tags=tags,
            category_id=27,  # Education
            privacy_status="public",
            default_language=self.default_language,
            made_for_kids=False,
            chapters=chapters,
            virtual_campus_link=self.virtual_campus_url,
        )

    def _generate_title(self, topic: Topic) -> str:
        """
        Generate SEO-optimized title.

        Format: "{Topic} - Complete Guide | 6-Hour Deep Dive"
        Max 100 characters for YouTube.
        """
        base_title = topic.title

        # Try full format first
        full_title = f"{base_title} - Complete Guide | 6-Hour Deep Dive"
        if len(full_title) <= 100:
            return full_title

        # Try shorter format
        short_title = f"{base_title} | Complete 6-Hour Course"
        if len(short_title) <= 100:
            return short_title

        # Truncate if necessary
        if len(base_title) > 80:
            base_title = base_title[:77] + "..."

        return f"{base_title} | Full Course"

    def _generate_description(
        self,
        topic: Topic,
        script: Script,
        chapters: list[dict],
    ) -> str:
        """
        Generate comprehensive description with timestamps and CTAs.

        Max 5000 characters for YouTube.
        """
        lines = []

        # Opening hook
        lines.append(f"🎓 Master {topic.title} in this comprehensive 6-hour deep dive.")
        lines.append("")

        # Brief description
        lines.append(topic.description[:300] if len(topic.description) > 300 else topic.description)
        lines.append("")

        # Learning objectives
        lines.append("📚 What you'll learn:")
        for obj in topic.learning_objectives[:5]:
            lines.append(f"• {obj.description}")
        lines.append("")

        # Chapters/Timestamps
        lines.append("⏱️ CHAPTERS:")
        for chapter in chapters:
            lines.append(f"{chapter['time']} - {chapter['title']}")
        lines.append("")

        # About the content
        lines.append("📖 ABOUT THIS CONTENT:")
        lines.append(f"This comprehensive guide covers {topic.title} from fundamentals to advanced concepts. ")
        lines.append("Perfect for background listening, sleep learning, or focused study sessions.")
        lines.append("")

        # Career context
        lines.append("💼 WHY THIS MATTERS:")
        lines.append("In today's rapidly changing world of work, continuous learning is essential. ")
        lines.append("This knowledge will serve you through multiple career transitions and help you stay competitive.")
        lines.append("")

        # CTA
        lines.append("🚀 READY FOR HANDS-ON LEARNING?")
        lines.append(f"Take your skills to the next level with immersive XR experiences at EON Virtual Campus:")
        lines.append(f"👉 {self.virtual_campus_url}")
        lines.append("")

        # Tags for SEO
        lines.append(f"#{topic.category.replace(' ', '')} #Education #Learning #{topic.title.split()[0]}")
        lines.append("")

        # Disclaimer
        lines.append("---")
        lines.append(f"© EON Reality Inc. | {self.channel_name}")
        lines.append("This content is designed for educational purposes.")

        description = "\n".join(lines)

        # Ensure we don't exceed 5000 characters
        if len(description) > 5000:
            description = description[:4990] + "..."

        return description

    def _generate_chapters(self, script: Script) -> list[dict]:
        """
        Generate chapter timestamps from script sections.

        Returns list of {"time": "00:00:00", "title": "Chapter name"}
        """
        chapters = [{"time": "00:00:00", "title": "Introduction"}]

        for section in script.sections:
            if not section.is_recap:
                chapters.append({
                    "time": section.start_time_estimate,
                    "title": section.title,
                })

        # Add conclusion
        duration_minutes = script.estimated_duration_minutes
        hours = duration_minutes // 60
        minutes = duration_minutes % 60
        conclusion_time = f"{hours:02d}:{minutes-10:02d}:00" if minutes > 10 else f"{hours-1:02d}:50:00"

        chapters.append({
            "time": conclusion_time,
            "title": "Conclusion & Next Steps",
        })

        return chapters

    def _generate_tags(self, topic: Topic) -> list[str]:
        """
        Generate relevant tags for discoverability.

        YouTube allows up to 500 characters total for tags.
        """
        tags = []

        # Primary tags from topic
        tags.append(topic.title.lower())
        tags.append(topic.category.lower())
        if topic.subcategory:
            tags.append(topic.subcategory.lower())

        # Standard educational tags
        educational_tags = [
            "education",
            "learning",
            "course",
            "tutorial",
            "training",
            "professional development",
            "career development",
            "skills",
            "deep dive",
            "comprehensive guide",
            "full course",
            "background learning",
            "sleep learning",
        ]
        tags.extend(educational_tags)

        # Extract key terms from learning objectives
        for obj in topic.learning_objectives[:3]:
            words = obj.description.lower().split()
            for word in words:
                if len(word) > 4 and word not in tags:
                    tags.append(word)

        # Extract from key concepts
        for module in topic.modules:
            for concept in module.key_concepts:
                if concept.lower() not in tags:
                    tags.append(concept.lower())

        # Add EON branding
        tags.extend(["eon reality", "eon deeplearn", "virtual campus", "xr learning"])

        # Limit to 500 characters total
        final_tags = []
        total_length = 0
        for tag in tags:
            if total_length + len(tag) + 1 <= 490:  # Leave some buffer
                final_tags.append(tag)
                total_length += len(tag) + 1
            else:
                break

        return final_tags


def generate_seo_filename(topic: Topic) -> str:
    """
    Generate an SEO-friendly filename for the video.

    Args:
        topic: Topic data

    Returns:
        Clean filename string
    """
    import re

    # Start with title
    filename = topic.title.lower()

    # Replace spaces and special characters
    filename = re.sub(r"[^a-z0-9]+", "-", filename)

    # Remove leading/trailing hyphens
    filename = filename.strip("-")

    # Limit length
    if len(filename) > 100:
        filename = filename[:100].rsplit("-", 1)[0]

    return f"{filename}-complete-guide"
