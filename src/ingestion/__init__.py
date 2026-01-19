"""Content Ingestion module for EON DeepLearn."""

from .virtual_campus_client import VirtualCampusClient
from .topic_loader import TopicLoader

__all__ = ["VirtualCampusClient", "TopicLoader"]
