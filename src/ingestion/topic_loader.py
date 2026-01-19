"""
Topic Loader

Loads topics from various sources: Virtual Campus API, local JSON files,
or mock data for testing.
"""

import json
from pathlib import Path
from typing import Optional, Union

from ..utils.logging import get_logger
from ..utils.models import Topic
from .virtual_campus_client import VirtualCampusClient, MockVirtualCampusClient

logger = get_logger(__name__)


class TopicLoader:
    """
    Unified interface for loading topics from different sources.
    """

    def __init__(
        self,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        topics_dir: Optional[Path] = None,
        use_mock: bool = False,
    ):
        """
        Initialize the topic loader.

        Args:
            api_url: Virtual Campus API URL (optional)
            api_key: API authentication key (optional)
            topics_dir: Directory containing local JSON topic files
            use_mock: Use mock client for testing
        """
        self.api_url = api_url
        self.api_key = api_key
        self.topics_dir = topics_dir
        self.use_mock = use_mock

        if topics_dir:
            self.topics_dir = Path(topics_dir)
            self.topics_dir.mkdir(parents=True, exist_ok=True)

    async def load_topic(self, topic_id: str) -> Topic:
        """
        Load a topic by ID from the best available source.

        Priority:
        1. Local JSON file (if exists)
        2. Virtual Campus API (if configured)
        3. Mock data (if use_mock=True)

        Args:
            topic_id: Unique topic identifier

        Returns:
            Topic object

        Raises:
            ValueError: If topic cannot be found
        """
        # Try local file first
        if self.topics_dir:
            local_path = self.topics_dir / f"{topic_id}.json"
            if local_path.exists():
                logger.info(f"Loading topic from local file: {local_path}")
                return self._load_from_file(local_path)

        # Try API
        if self.api_url and self.api_key and not self.use_mock:
            logger.info(f"Loading topic from Virtual Campus API: {topic_id}")
            async with VirtualCampusClient(self.api_url, self.api_key) as client:
                return await client.get_topic(topic_id)

        # Fall back to mock
        if self.use_mock:
            logger.info(f"Loading topic from mock client: {topic_id}")
            async with MockVirtualCampusClient() as client:
                return await client.get_topic(topic_id)

        raise ValueError(
            f"Cannot load topic '{topic_id}': No source available. "
            "Configure API credentials, provide local file, or enable mock mode."
        )

    def _load_from_file(self, path: Path) -> Topic:
        """
        Load a topic from a local JSON file.

        Args:
            path: Path to JSON file

        Returns:
            Topic object
        """
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return Topic.model_validate(data)

    def save_topic(self, topic: Topic) -> Path:
        """
        Save a topic to a local JSON file.

        Args:
            topic: Topic object to save

        Returns:
            Path to saved file
        """
        if not self.topics_dir:
            raise ValueError("topics_dir not configured")

        path = self.topics_dir / f"{topic.id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(topic.model_dump(mode="json"), f, indent=2, default=str)

        logger.info(f"Saved topic to: {path}")
        return path

    async def load_batch(
        self,
        topic_ids: list[str],
        continue_on_error: bool = True,
    ) -> tuple[list[Topic], list[str]]:
        """
        Load multiple topics.

        Args:
            topic_ids: List of topic IDs to load
            continue_on_error: If True, continue loading even if some fail

        Returns:
            Tuple of (loaded topics, failed topic IDs)
        """
        topics = []
        failed = []

        for topic_id in topic_ids:
            try:
                topic = await self.load_topic(topic_id)
                topics.append(topic)
            except Exception as e:
                logger.error(f"Failed to load topic {topic_id}: {e}")
                if continue_on_error:
                    failed.append(topic_id)
                else:
                    raise

        return topics, failed

    async def list_available_topics(
        self,
        category: Optional[str] = None,
    ) -> list[dict]:
        """
        List available topics from all sources.

        Args:
            category: Optional category filter

        Returns:
            List of topic summaries
        """
        topics = []

        # List local files
        if self.topics_dir and self.topics_dir.exists():
            for path in self.topics_dir.glob("*.json"):
                try:
                    with open(path, "r") as f:
                        data = json.load(f)
                    if category is None or data.get("category") == category:
                        topics.append({
                            "id": data.get("id", path.stem),
                            "title": data.get("title", "Unknown"),
                            "category": data.get("category", "Unknown"),
                            "source": "local",
                        })
                except Exception as e:
                    logger.warning(f"Failed to read {path}: {e}")

        # List from API
        if self.api_url and self.api_key and not self.use_mock:
            try:
                async with VirtualCampusClient(self.api_url, self.api_key) as client:
                    api_topics = await client.list_topics(category=category)
                    for t in api_topics:
                        t["source"] = "api"
                        topics.append(t)
            except Exception as e:
                logger.warning(f"Failed to list topics from API: {e}")

        return topics


def create_sample_topic_file(output_dir: Union[str, Path]) -> Path:
    """
    Create a sample topic JSON file for testing.

    Args:
        output_dir: Directory to save the file

    Returns:
        Path to created file
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    sample_topic = {
        "id": "career-transition-data-analytics",
        "title": "Career Transition: Breaking Into Data Analytics",
        "description": "A comprehensive guide for professionals looking to transition into data analytics careers, covering essential skills, tools, and strategies for success in this growing field.",
        "category": "Career Development",
        "subcategory": "Technology Careers",
        "learning_objectives": [
            {
                "id": "obj_1",
                "description": "Understand the data analytics landscape and career opportunities",
                "level": "understand"
            },
            {
                "id": "obj_2",
                "description": "Identify core technical skills required for data analytics roles",
                "level": "understand"
            },
            {
                "id": "obj_3",
                "description": "Develop a learning roadmap for acquiring data analytics competencies",
                "level": "create"
            },
            {
                "id": "obj_4",
                "description": "Build a portfolio demonstrating data analytics capabilities",
                "level": "apply"
            },
            {
                "id": "obj_5",
                "description": "Navigate the job search process for data analytics positions",
                "level": "apply"
            }
        ],
        "modules": [
            {
                "id": "mod_1",
                "title": "The Data Analytics Landscape",
                "content": """
                Data analytics has emerged as one of the most sought-after career paths of the 21st century.
                Organizations across every industry are recognizing the value of data-driven decision making,
                creating unprecedented demand for skilled analysts.

                The field encompasses several specializations:

                1. Business Analytics: Focuses on using data to solve business problems and optimize operations.
                   Requires strong communication skills to translate findings for stakeholders.

                2. Marketing Analytics: Analyzes customer behavior, campaign performance, and market trends.
                   Critical for modern digital marketing strategies.

                3. Financial Analytics: Applies data analysis to financial planning, risk assessment, and
                   investment decisions. Often requires domain expertise in finance.

                4. Healthcare Analytics: Examines patient outcomes, operational efficiency, and clinical research.
                   Growing rapidly with the digitization of health records.

                5. Operations Analytics: Optimizes supply chain, logistics, and manufacturing processes.
                   Strong overlap with industrial engineering principles.

                Career outlook statistics show consistent growth:
                - 25% projected job growth through 2030 (Bureau of Labor Statistics)
                - Median salary of $82,000 for data analysts (varies by location and experience)
                - Over 300,000 open positions in the United States alone

                The democratization of data tools means that career changers from diverse backgrounds
                can successfully transition into analytics with dedicated effort.
                """,
                "key_concepts": ["career specializations", "job market outlook", "industry demand"],
                "duration_minutes": 45
            },
            {
                "id": "mod_2",
                "title": "Core Technical Skills",
                "content": """
                Success in data analytics requires a combination of technical competencies. While the
                specific tools vary by organization, certain foundational skills are universally valuable.

                Essential Technical Skills:

                1. Spreadsheet Proficiency (Excel/Google Sheets)
                   - Advanced formulas: VLOOKUP, INDEX/MATCH, array formulas
                   - Pivot tables and data summarization
                   - Data visualization with charts
                   - This is often the entry point for analytics work

                2. SQL (Structured Query Language)
                   - The language of data retrieval
                   - SELECT, JOIN, GROUP BY, subqueries
                   - Window functions for advanced analysis
                   - Critical for working with databases

                3. Python or R for Analysis
                   - Python: pandas, numpy, matplotlib, seaborn
                   - R: tidyverse, ggplot2, dplyr
                   - Statistical analysis and automation
                   - Most job postings require at least one

                4. Data Visualization Tools
                   - Tableau: Industry leader for business intelligence
                   - Power BI: Microsoft's visualization platform
                   - Looker, Qlik, or similar tools
                   - Storytelling with data is crucial

                5. Statistical Fundamentals
                   - Descriptive statistics: mean, median, standard deviation
                   - Inferential statistics: hypothesis testing, confidence intervals
                   - Correlation vs. causation understanding
                   - A/B testing methodology

                6. Basic Understanding of Databases
                   - Relational database concepts
                   - Data warehousing principles
                   - ETL (Extract, Transform, Load) processes

                The learning order matters: Start with spreadsheets and SQL, then add Python/R,
                then visualization tools. Statistics should be learned in parallel.
                """,
                "key_concepts": ["SQL", "Python", "data visualization", "statistics", "Excel"],
                "duration_minutes": 60
            },
            {
                "id": "mod_3",
                "title": "Building Your Learning Roadmap",
                "content": """
                A structured approach to learning accelerates the transition to data analytics.
                Most successful career changers follow a 6-12 month intensive learning path.

                Recommended Learning Phases:

                Phase 1: Foundations (Months 1-2)
                - Excel advanced features and data manipulation
                - SQL fundamentals through interactive platforms
                - Basic statistics concepts
                - Resources: Khan Academy, SQLZoo, Excel tutorials

                Phase 2: Programming Basics (Months 3-4)
                - Python basics: syntax, data structures, functions
                - pandas for data manipulation
                - matplotlib/seaborn for visualization
                - Resources: DataCamp, Codecademy, freeCodeCamp

                Phase 3: Applied Analysis (Months 5-6)
                - Working with real datasets
                - Exploratory data analysis (EDA) techniques
                - Statistical analysis in Python
                - Introduction to machine learning concepts
                - Resources: Kaggle, Coursera, edX

                Phase 4: Visualization & Communication (Months 7-8)
                - Tableau or Power BI certification
                - Dashboard design principles
                - Data storytelling techniques
                - Presentation skills for technical findings
                - Resources: Tableau Public, Microsoft Learn

                Phase 5: Integration & Portfolio (Months 9-12)
                - End-to-end project completion
                - Portfolio website development
                - Contributing to open-source projects
                - Networking in data communities

                Time investment varies: Full-time learners may complete in 6 months,
                while those learning alongside work typically need 12-18 months.
                Consistency matters more than speed.
                """,
                "key_concepts": ["learning path", "skill progression", "resource selection", "time management"],
                "duration_minutes": 55
            },
            {
                "id": "mod_4",
                "title": "Building Your Portfolio",
                "content": """
                A strong portfolio demonstrates practical skills and differentiates you from
                candidates with only coursework credentials. Quality trumps quantity.

                Portfolio Components:

                1. GitHub Profile
                   - Clean, well-documented repositories
                   - README files explaining each project
                   - Consistent commit history showing ongoing work
                   - Proper use of .gitignore and project structure

                2. Project Selection Strategy
                   - 3-5 high-quality projects are sufficient
                   - Show range: cleaning, analysis, visualization, modeling
                   - Include at least one industry-relevant project
                   - Document your thought process, not just code

                3. Types of Compelling Projects
                   a) Data Cleaning Project: Take messy real-world data and
                      document your cleaning process thoroughly
                   b) Exploratory Analysis: Deep dive into a dataset with
                      clear questions and findings
                   c) Dashboard/Visualization: Interactive visualization
                      telling a data story
                   d) Predictive Model: Simple machine learning with clear
                      business application
                   e) Domain-Specific Project: Related to target industry

                4. Portfolio Website
                   - Simple, clean design (GitHub Pages works well)
                   - Project summaries with key findings
                   - About section highlighting background and goals
                   - Link to LinkedIn and GitHub

                5. Writing About Your Work
                   - Blog posts explaining your analysis
                   - Medium, LinkedIn articles, or personal blog
                   - Shows communication skills
                   - Builds professional presence

                Common mistakes to avoid:
                - Using only tutorial datasets (Titanic, Iris)
                - Code without explanation
                - Incomplete projects
                - Poor code organization
                """,
                "key_concepts": ["GitHub", "project selection", "portfolio website", "documentation"],
                "duration_minutes": 50
            },
            {
                "id": "mod_5",
                "title": "Navigating the Job Search",
                "content": """
                The job search for data analytics positions requires strategic preparation
                and persistent effort. Understanding the hiring process gives you an advantage.

                Resume Optimization:

                1. Format for ATS (Applicant Tracking Systems)
                   - Simple formatting, standard fonts
                   - Keywords from job descriptions
                   - Quantified achievements where possible
                   - Relevant coursework and certifications listed

                2. Highlight Transferable Skills
                   - Problem-solving examples from current/past roles
                   - Data-related work even if informal
                   - Business acumen and domain knowledge
                   - Communication and presentation experience

                Interview Preparation:

                1. Technical Interviews
                   - SQL queries (practice on StrataScratch, LeetCode)
                   - Python/R coding challenges
                   - Case studies: how would you analyze X?
                   - Statistics questions and interpretation

                2. Behavioral Interviews
                   - STAR method for responses
                   - Examples of analytical thinking
                   - Collaboration and communication stories
                   - Learning agility demonstrations

                3. Take-Home Assignments
                   - Common in analytics hiring
                   - Document your approach thoroughly
                   - Show business thinking, not just technical skill
                   - Clean, reproducible code

                Job Search Channels:

                1. LinkedIn: Optimize profile, engage with content
                2. Company career pages: Apply directly
                3. Networking: Industry events, meetups, informational interviews
                4. Recruiters: Build relationships with analytics-focused recruiters
                5. Job boards: Indeed, Glassdoor, DataJobs

                Salary Negotiation:
                - Research market rates (Glassdoor, Levels.fyi)
                - Consider total compensation, not just base
                - Career changers may start lower but can negotiate after proving value
                - Don't undersell transferable experience
                """,
                "key_concepts": ["resume optimization", "technical interviews", "networking", "salary negotiation"],
                "duration_minutes": 55
            }
        ],
        "assessments": [
            {
                "id": "asmt_1",
                "question": "What is typically considered the most essential technical skill for entry-level data analysts?",
                "answer": "SQL (Structured Query Language)",
                "explanation": "SQL is used in virtually every data analytics role to query databases and is often the primary screening criterion."
            },
            {
                "id": "asmt_2",
                "question": "How many high-quality portfolio projects are recommended?",
                "answer": "3-5 projects",
                "explanation": "Quality over quantity - a few well-documented, diverse projects demonstrate skills better than many incomplete ones."
            }
        ],
        "technical_terms": {
            "SQL": "S-Q-L or sequel (Structured Query Language)",
            "ETL": "E-T-L (Extract, Transform, Load)",
            "EDA": "E-D-A (Exploratory Data Analysis)",
            "ATS": "A-T-S (Applicant Tracking System)",
            "pandas": "PAN-duhz (Python library)",
            "Tableau": "tab-LOH",
            "API": "A-P-I (Application Programming Interface)"
        },
        "difficulty_level": "beginner",
        "estimated_duration_hours": 6.0,
        "target_audience": "Professionals seeking to transition into data analytics careers from other fields, particularly those with some analytical or business background."
    }

    output_path = output_dir / f"{sample_topic['id']}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(sample_topic, f, indent=2)

    logger.info(f"Created sample topic file: {output_path}")
    return output_path
