"""
Image Generator

Generates hero images and slideshow images for video content
using DALL-E 3, Stable Diffusion, or placeholder images.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
import httpx
from PIL import Image, ImageDraw, ImageFont

from ..utils.logging import get_logger
from ..utils.models import Topic

logger = get_logger(__name__)


class ImageGenerator(ABC):
    """Abstract base class for image generators."""

    @abstractmethod
    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1920,
        height: int = 1080,
    ) -> Path:
        """Generate a single image from a prompt."""
        pass

    @abstractmethod
    async def generate_slideshow_images(
        self,
        topic: Topic,
        output_dir: Path,
        num_images: int = 8,
    ) -> list[Path]:
        """Generate multiple images for a slideshow."""
        pass


class DALLEImageGenerator(ImageGenerator):
    """
    DALL-E 3 Image Generator.

    Uses OpenAI's DALL-E 3 API to generate high-quality,
    topic-specific images for educational videos.
    """

    def __init__(
        self,
        api_key: str,
        width: int = 1920,
        height: int = 1080,
    ):
        """
        Initialize DALL-E generator.

        Args:
            api_key: OpenAI API key
            width: Default image width
            height: Default image height
        """
        self.api_key = api_key
        self.default_width = width
        self.default_height = height

        # DALL-E 3 only supports specific sizes, we'll resize after
        self.dalle_size = "1792x1024"  # Closest to 16:9

    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1920,
        height: int = 1080,
    ) -> Path:
        """
        Generate a single image using DALL-E 3.

        Args:
            prompt: Image generation prompt
            output_path: Path to save the image
            width: Target width (will resize)
            height: Target height (will resize)

        Returns:
            Path to generated image
        """
        import openai

        client = openai.OpenAI(api_key=self.api_key)

        # Enhance prompt for educational context
        enhanced_prompt = self._enhance_prompt(prompt)

        logger.info(f"Generating DALL-E image: {prompt[:50]}...")

        try:
            response = client.images.generate(
                model="dall-e-3",
                prompt=enhanced_prompt,
                size=self.dalle_size,
                quality="standard",
                n=1,
            )

            image_url = response.data[0].url

            # Download the image
            async with httpx.AsyncClient() as http_client:
                img_response = await http_client.get(image_url)
                img_response.raise_for_status()

            # Save and resize
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            temp_path = output_path.with_suffix(".temp.png")
            temp_path.write_bytes(img_response.content)

            # Resize to target dimensions
            with Image.open(temp_path) as img:
                resized = img.resize((width, height), Image.LANCZOS)
                resized.save(output_path, "PNG")

            temp_path.unlink()

            logger.info(f"Generated image saved: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"DALL-E generation failed: {e}")
            raise

    async def generate_slideshow_images(
        self,
        topic: Topic,
        output_dir: Path,
        num_images: int = 8,
    ) -> list[Path]:
        """
        Generate multiple images for a slideshow.

        Creates varied images based on the topic and its modules.

        Args:
            topic: Topic to generate images for
            output_dir: Directory for output images
            num_images: Number of images to generate

        Returns:
            List of paths to generated images
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        prompts = self._generate_prompts(topic, num_images)
        paths = []

        for i, prompt in enumerate(prompts):
            output_path = output_dir / f"slide_{i:02d}.png"

            try:
                path = await self.generate_image(prompt, output_path)
                paths.append(path)
            except Exception as e:
                logger.warning(f"Failed to generate slide {i}: {e}")
                # Generate placeholder as fallback
                path = await PlaceholderImageGenerator().generate_image(
                    prompt, output_path
                )
                paths.append(path)

        return paths

    def _enhance_prompt(self, prompt: str) -> str:
        """Enhance prompt for educational, professional imagery."""
        return (
            f"{prompt}. Professional educational style, clean modern design, "
            f"suitable for a documentary or training video. High quality, "
            f"detailed illustration or photorealistic render. No text or watermarks."
        )

    def _generate_prompts(self, topic: Topic, num_images: int) -> list[str]:
        """Generate varied prompts based on topic content."""
        prompts = []

        # Hero/intro image
        prompts.append(
            f"A professional hero image representing {topic.title}. "
            f"Category: {topic.category}. Modern, inspiring, educational."
        )

        # Module-based prompts
        for i, module in enumerate(topic.modules[:num_images-2]):
            prompts.append(
                f"Educational illustration for {module.title}. "
                f"Key concepts: {', '.join(module.key_concepts[:3])}. "
                f"Professional training style."
            )

        # Conclusion image
        prompts.append(
            f"Inspiring conclusion image for learning about {topic.title}. "
            f"Shows growth, achievement, and professional development."
        )

        # Pad with general topic images if needed
        while len(prompts) < num_images:
            prompts.append(
                f"Professional educational image related to {topic.category}. "
                f"Modern, clean design for training content."
            )

        return prompts[:num_images]


class PlaceholderImageGenerator(ImageGenerator):
    """
    Placeholder Image Generator.

    Creates simple placeholder images with text for testing
    or when image generation APIs are unavailable.
    """

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        background_color: str = "#1a1a2e",
        text_color: str = "#eaeaea",
        accent_color: str = "#4a90d9",
    ):
        """
        Initialize placeholder generator.

        Args:
            width: Default image width
            height: Default image height
            background_color: Background color hex
            text_color: Text color hex
            accent_color: Accent color for decorations
        """
        self.width = width
        self.height = height
        self.background_color = background_color
        self.text_color = text_color
        self.accent_color = accent_color

    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1920,
        height: int = 1080,
    ) -> Path:
        """
        Generate a placeholder image with text.

        Args:
            prompt: Text to display on image
            output_path: Path to save the image
            width: Image width
            height: Image height

        Returns:
            Path to generated image
        """
        # Create image with gradient background
        img = Image.new("RGB", (width, height), self.background_color)
        draw = ImageDraw.Draw(img)

        # Add gradient effect using rectangle overlays
        for i in range(height // 3):
            alpha = int(30 * (1 - i / (height // 3)))
            overlay_color = self._adjust_brightness(self.accent_color, 0.3 + (i / height))
            draw.rectangle(
                [0, i, width, i + 1],
                fill=overlay_color,
            )

        # Add decorative elements
        self._add_decorations(draw, width, height)

        # Add text
        self._add_text(draw, prompt[:100], width, height)

        # Add EON branding
        self._add_branding(draw, width, height)

        # Save
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(output_path, "PNG")

        logger.info(f"Generated placeholder image: {output_path}")
        return output_path

    async def generate_slideshow_images(
        self,
        topic: Topic,
        output_dir: Path,
        num_images: int = 8,
    ) -> list[Path]:
        """
        Generate placeholder slideshow images.

        Args:
            topic: Topic to generate images for
            output_dir: Directory for output images
            num_images: Number of images to generate

        Returns:
            List of paths to generated images
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        paths = []

        # Generate intro slide
        intro_path = output_dir / "slide_00.png"
        await self.generate_image(topic.title, intro_path)
        paths.append(intro_path)

        # Generate module slides
        for i, module in enumerate(topic.modules[:num_images-2]):
            slide_path = output_dir / f"slide_{i+1:02d}.png"
            await self.generate_image(module.title, slide_path)
            paths.append(slide_path)

        # Generate conclusion slide
        conclusion_path = output_dir / f"slide_{num_images-1:02d}.png"
        await self.generate_image(f"Mastering {topic.title}", conclusion_path)
        paths.append(conclusion_path)

        # Pad with additional slides if needed
        while len(paths) < num_images:
            idx = len(paths)
            slide_path = output_dir / f"slide_{idx:02d}.png"
            await self.generate_image(f"{topic.category} - Section {idx}", slide_path)
            paths.append(slide_path)

        return paths[:num_images]

    def _add_decorations(self, draw: ImageDraw, width: int, height: int):
        """Add decorative elements to the image."""
        # Add corner accents
        accent_size = 150

        # Top-left corner lines
        draw.line([(0, accent_size), (0, 0), (accent_size, 0)],
                  fill=self.accent_color, width=3)

        # Bottom-right corner lines
        draw.line([(width, height - accent_size), (width, height),
                   (width - accent_size, height)],
                  fill=self.accent_color, width=3)

        # Add subtle grid pattern
        grid_spacing = 100
        grid_color = self._adjust_brightness(self.background_color, 1.1)
        for x in range(0, width, grid_spacing):
            draw.line([(x, 0), (x, height)], fill=grid_color, width=1)
        for y in range(0, height, grid_spacing):
            draw.line([(0, y), (width, y)], fill=grid_color, width=1)

    def _add_text(self, draw: ImageDraw, text: str, width: int, height: int):
        """Add centered text to the image."""
        # Try to use a nice font, fall back to default
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
            font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 36)
        except Exception:
            font_large = ImageFont.load_default()
            font_small = ImageFont.load_default()

        # Word wrap the text
        words = text.split()
        lines = []
        current_line = []

        for word in words:
            current_line.append(word)
            test_line = " ".join(current_line)
            bbox = draw.textbbox((0, 0), test_line, font=font_large)
            if bbox[2] > width * 0.8:
                current_line.pop()
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = [word]

        if current_line:
            lines.append(" ".join(current_line))

        # Calculate total text height
        line_height = 90
        total_height = len(lines) * line_height
        start_y = (height - total_height) // 2

        # Draw each line centered
        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=font_large)
            text_width = bbox[2] - bbox[0]
            x = (width - text_width) // 2
            y = start_y + i * line_height
            draw.text((x, y), line, fill=self.text_color, font=font_large)

    def _add_branding(self, draw: ImageDraw, width: int, height: int):
        """Add EON branding to corner."""
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
        except Exception:
            font = ImageFont.load_default()

        brand_text = "EON DeepLearn™"
        bbox = draw.textbbox((0, 0), brand_text, font=font)
        text_width = bbox[2] - bbox[0]

        x = width - text_width - 40
        y = height - 60

        # Draw with slight shadow effect
        draw.text((x + 2, y + 2), brand_text, fill="#000000", font=font)
        draw.text((x, y), brand_text, fill=self.accent_color, font=font)

    def _adjust_brightness(self, hex_color: str, factor: float) -> str:
        """Adjust brightness of a hex color."""
        hex_color = hex_color.lstrip("#")
        r, g, b = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

        r = min(255, max(0, int(r * factor)))
        g = min(255, max(0, int(g * factor)))
        b = min(255, max(0, int(b * factor)))

        return f"#{r:02x}{g:02x}{b:02x}"


def get_image_generator(
    provider: str,
    api_key: Optional[str] = None,
) -> ImageGenerator:
    """
    Factory function to get the appropriate image generator.

    Args:
        provider: 'dalle3', 'sdxl', or 'placeholder'
        api_key: API key for DALL-E

    Returns:
        Configured ImageGenerator instance
    """
    if provider == "dalle3":
        if not api_key:
            raise ValueError("OpenAI API key required for DALL-E 3")
        return DALLEImageGenerator(api_key)

    elif provider == "sdxl":
        # SDXL would require local model setup - fall back to placeholder
        logger.warning("SDXL not implemented, using placeholder")
        return PlaceholderImageGenerator()

    elif provider == "placeholder":
        return PlaceholderImageGenerator()

    else:
        raise ValueError(f"Unknown image provider: {provider}")
