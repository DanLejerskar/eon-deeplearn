"""
Script Generator

Uses Claude API to transform structured topic content into engaging
long-form educational scripts optimized for passive listening.
"""

import re
from datetime import datetime
from typing import Optional

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from ..utils.logging import get_logger
from ..utils.models import Topic, Script, ScriptSection, NarratorProfile
from .prompts import (
    SCRIPT_GENERATION_PROMPT,
    RECAP_PROMPT,
    INTRODUCTION_PROMPT,
    CONCLUSION_PROMPT,
    SECTION_TRANSITION_PROMPT,
)

logger = get_logger(__name__)


class ScriptGenerator:
    """
    Generates long-form educational scripts using Claude API.

    Transforms structured topic content into engaging narratives
    suitable for 6-hour YouTube videos designed for passive learning.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-20250514",
        target_word_count: int = 90000,
        recap_interval_minutes: int = 30,
        virtual_campus_url: str = "https://virtualcampus.eon.com",
        cta_text: str = "Ready for hands-on learning? Visit EON Virtual Campus for immersive XR experiences.",
    ):
        """
        Initialize the script generator.

        Args:
            api_key: Anthropic API key
            model: Claude model to use
            target_word_count: Target word count (~6 hours at 150 WPM)
            recap_interval_minutes: How often to include recaps
            virtual_campus_url: URL for Virtual Campus CTA
            cta_text: Call-to-action text
        """
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.target_word_count = target_word_count
        self.recap_interval_minutes = recap_interval_minutes
        self.virtual_campus_url = virtual_campus_url
        self.cta_text = cta_text

    async def generate_script(
        self,
        topic: Topic,
        narrator_profile: NarratorProfile = NarratorProfile.PRIMARY,
    ) -> Script:
        """
        Generate a complete script for a topic.

        For very long scripts, this uses a chunked approach:
        1. Generate introduction
        2. Generate each major section
        3. Generate transitions and recaps
        4. Generate conclusion
        5. Assemble full script

        Args:
            topic: Topic with content to transform
            narrator_profile: Voice profile for TTS hints

        Returns:
            Complete Script object
        """
        logger.info(f"Generating script for topic: {topic.id}")
        logger.info(f"Target word count: {self.target_word_count:,}")

        # Calculate target words per section
        num_modules = len(topic.modules)
        intro_words = 2000  # ~12 minutes
        conclusion_words = 2500  # ~15 minutes
        recap_words = 800  # ~5 minutes per recap
        num_recaps = max(1, num_modules)
        total_recap_words = recap_words * num_recaps

        available_for_modules = self.target_word_count - intro_words - conclusion_words - total_recap_words
        words_per_module = available_for_modules // max(1, num_modules)

        logger.info(f"Structure: {num_modules} modules, ~{words_per_module:,} words each")

        sections = []
        full_text_parts = []
        current_word_count = 0
        current_time_estimate = 0  # minutes

        # Generate introduction
        logger.info("Generating introduction...")
        intro = await self._generate_introduction(topic)
        intro_word_count = len(intro.split())
        current_word_count += intro_word_count
        current_time_estimate += intro_word_count // 150
        full_text_parts.append(intro)
        full_text_parts.append("\n\n[PAUSE:5]\n\n")

        # Generate each module section
        for i, module in enumerate(topic.modules):
            logger.info(f"Generating section {i+1}/{num_modules}: {module.title}")

            # Add transition if not first section
            if i > 0:
                transition = await self._generate_transition(
                    previous_section=topic.modules[i-1].title,
                    previous_takeaways=topic.modules[i-1].key_concepts[:3],
                    next_section=module.title,
                    next_preview=module.content[:200],
                )
                trans_words = len(transition.split())
                current_word_count += trans_words
                current_time_estimate += trans_words // 150
                full_text_parts.append(transition)
                full_text_parts.append("\n\n[PAUSE]\n\n")

            # Generate main section content
            section_content = await self._generate_section(
                topic=topic,
                module=module,
                target_words=words_per_module,
                section_number=i + 1,
            )

            section_word_count = len(section_content.split())
            current_word_count += section_word_count

            section = ScriptSection(
                title=module.title,
                content=section_content,
                word_count=section_word_count,
                start_time_estimate=self._format_time(current_time_estimate),
                is_recap=False,
            )
            sections.append(section)

            current_time_estimate += section_word_count // 150
            full_text_parts.append(f"[SECTION: {module.title}]\n\n")
            full_text_parts.append(section_content)
            full_text_parts.append("\n\n[PAUSE:5]\n\n")

            # Generate recap after each section
            logger.info(f"Generating recap for: {module.title}")
            recap = await self._generate_recap(
                section_title=module.title,
                content_summary=module.content,
                key_concepts=module.key_concepts,
            )

            recap_word_count = len(recap.split())
            current_word_count += recap_word_count

            recap_section = ScriptSection(
                title=f"Recap: {module.title}",
                content=recap,
                word_count=recap_word_count,
                start_time_estimate=self._format_time(current_time_estimate),
                is_recap=True,
            )
            sections.append(recap_section)

            current_time_estimate += recap_word_count // 150
            full_text_parts.append("[RECAP START]\n\n")
            full_text_parts.append(recap)
            full_text_parts.append("\n\n[RECAP END]\n\n")
            full_text_parts.append("[PAUSE:3]\n\n")

        # Generate conclusion
        logger.info("Generating conclusion...")
        conclusion = await self._generate_conclusion(topic, sections)
        conclusion_word_count = len(conclusion.split())
        current_word_count += conclusion_word_count
        full_text_parts.append(conclusion)

        # Assemble full script
        full_text = "".join(full_text_parts)

        # Extract pronunciation guides from the topic
        pronunciation_guides = topic.technical_terms.copy()

        script = Script(
            topic_id=topic.id,
            title=topic.title,
            narrator_profile=narrator_profile,
            introduction=intro,
            sections=sections,
            conclusion=conclusion,
            call_to_action=self.cta_text,
            full_text=full_text,
            total_word_count=current_word_count,
            estimated_duration_minutes=current_word_count // 150,
            pronunciation_guides=pronunciation_guides,
            generated_at=datetime.utcnow(),
            model_used=self.model,
        )

        logger.info(f"Script generated: {current_word_count:,} words, ~{current_word_count // 150} minutes")
        return script

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
    )
    async def _generate_introduction(self, topic: Topic) -> str:
        """Generate the introduction section."""
        prompt = INTRODUCTION_PROMPT.format(
            title=topic.title,
            category=topic.category,
            target_audience=topic.target_audience,
            content_overview="\n".join([m.title for m in topic.modules]),
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
    )
    async def _generate_section(
        self,
        topic: Topic,
        module,
        target_words: int,
        section_number: int,
    ) -> str:
        """Generate content for a single section/module."""
        prompt = f"""You are writing Section {section_number} of an educational script about "{topic.title}".

**Section Title:** {module.title}

**Target Length:** Approximately {target_words:,} words

**Source Content to Expand:**
{module.content}

**Key Concepts to Cover:**
{', '.join(module.key_concepts)}

**Technical Terms (include pronunciation when first used):**
{chr(10).join([f"- {term}: [PRONOUNCE: {term} | {pron}]" for term, pron in topic.technical_terms.items()])}

**Target Audience:** {topic.target_audience}

**Writing Guidelines:**
- Maintain a calm, authoritative, documentary-style tone
- Speak directly to the listener using "you"
- Expand on the source content with examples, analogies, and practical applications
- Include [PAUSE] markers at natural breathing points
- Vary sentence length and structure
- Make it engaging for passive/background listening
- Connect concepts to real-world career applications
- Include transitional phrases between sub-topics

Write the complete section content now. Do not include the section title - just the content."""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=16000,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
    )
    async def _generate_recap(
        self,
        section_title: str,
        content_summary: str,
        key_concepts: list[str],
    ) -> str:
        """Generate a recap for a section."""
        prompt = RECAP_PROMPT.format(
            section_title=section_title,
            content_summary=content_summary[:1500],  # Truncate if too long
            key_concepts="\n".join([f"- {c}" for c in key_concepts]),
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
    )
    async def _generate_transition(
        self,
        previous_section: str,
        previous_takeaways: list[str],
        next_section: str,
        next_preview: str,
    ) -> str:
        """Generate a transition between sections."""
        prompt = SECTION_TRANSITION_PROMPT.format(
            previous_section=previous_section,
            previous_takeaways=", ".join(previous_takeaways),
            next_section=next_section,
            next_preview=next_preview,
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
    )
    async def _generate_conclusion(
        self,
        topic: Topic,
        sections: list[ScriptSection],
    ) -> str:
        """Generate the conclusion section."""
        sections_summary = "\n".join([
            f"- {s.title}" for s in sections if not s.is_recap
        ])

        objectives_summary = "\n".join([
            f"- {obj.description}" for obj in topic.learning_objectives
        ])

        prompt = CONCLUSION_PROMPT.format(
            title=topic.title,
            sections_summary=sections_summary,
            learning_objectives=objectives_summary,
            cta_text=self.cta_text,
            virtual_campus_url=self.virtual_campus_url,
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    def _format_time(self, minutes: int) -> str:
        """Format minutes as HH:MM:SS timestamp."""
        hours = minutes // 60
        mins = minutes % 60
        return f"{hours:02d}:{mins:02d}:00"


def parse_script_markers(script_text: str) -> dict:
    """
    Parse markers from script text for downstream processing.

    Returns dict with:
    - pauses: List of (position, duration) tuples
    - pronunciations: Dict of term -> pronunciation
    - sections: List of section names
    - recaps: List of (start_pos, end_pos) for recap sections
    """
    result = {
        "pauses": [],
        "pronunciations": {},
        "sections": [],
        "recaps": [],
    }

    # Find all [PAUSE] and [PAUSE:N] markers
    pause_pattern = r'\[PAUSE(?::(\d+))?\]'
    for match in re.finditer(pause_pattern, script_text):
        duration = int(match.group(1)) if match.group(1) else 2
        result["pauses"].append((match.start(), duration))

    # Find all [PRONOUNCE: term | pronunciation] markers
    pron_pattern = r'\[PRONOUNCE:\s*([^|]+)\s*\|\s*([^\]]+)\]'
    for match in re.finditer(pron_pattern, script_text):
        term = match.group(1).strip()
        pronunciation = match.group(2).strip()
        result["pronunciations"][term] = pronunciation

    # Find all [SECTION: Name] markers
    section_pattern = r'\[SECTION:\s*([^\]]+)\]'
    for match in re.finditer(section_pattern, script_text):
        result["sections"].append(match.group(1).strip())

    # Find recap sections
    recap_start_pattern = r'\[RECAP START\]'
    recap_end_pattern = r'\[RECAP END\]'
    starts = [m.start() for m in re.finditer(recap_start_pattern, script_text)]
    ends = [m.end() for m in re.finditer(recap_end_pattern, script_text)]
    result["recaps"] = list(zip(starts, ends))

    return result


def clean_script_for_tts(script_text: str) -> str:
    """
    Remove or convert markers for TTS processing.

    - Removes [PAUSE] markers (handled separately)
    - Converts [PRONOUNCE: term | pronunciation] to just the term
    - Removes [SECTION:] and [RECAP] markers
    """
    # Remove pause markers
    text = re.sub(r'\[PAUSE(?::\d+)?\]', '', script_text)

    # Replace pronunciation markers with just the term
    text = re.sub(r'\[PRONOUNCE:\s*([^|]+)\s*\|[^\]]+\]', r'\1', text)

    # Remove section markers
    text = re.sub(r'\[SECTION:[^\]]+\]', '', text)

    # Remove recap markers
    text = re.sub(r'\[RECAP (?:START|END)\]', '', text)

    # Clean up extra whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)

    return text.strip()
