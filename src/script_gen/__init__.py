"""Script Generation module for EON DeepLearn."""

from .script_generator import ScriptGenerator
from .prompts import SCRIPT_GENERATION_PROMPT, RECAP_PROMPT

__all__ = ["ScriptGenerator", "SCRIPT_GENERATION_PROMPT", "RECAP_PROMPT"]
