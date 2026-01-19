"""
Virtual Campus API Client

Handles communication with EON Reality's Virtual Campus API to extract
topic content, learning objectives, and structured educational materials.
"""

import httpx
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential

from ..utils.logging import get_logger
from ..utils.models import Topic, LearningObjective, Module, Assessment

logger = get_logger(__name__)


class VirtualCampusClient:
    """
    Client for interacting with the Virtual Campus API.

    Supports both live API calls and loading from local JSON files
    for development/testing.
    """

    def __init__(
        self,
        api_url: str,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
    ):
        """
        Initialize the Virtual Campus client.

        Args:
            api_url: Base URL for the Virtual Campus API
            api_key: API authentication key
            timeout: Request timeout in seconds
        """
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"

        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            base_url=self.api_url,
            headers=self.headers,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client:
            await self._client.aclose()

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("Client not initialized. Use 'async with' context manager.")
        return self._client

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def get_topic(self, topic_id: str) -> Topic:
        """
        Fetch a single topic by ID.

        Args:
            topic_id: Unique topic identifier

        Returns:
            Topic object with full content

        Raises:
            httpx.HTTPError: If API request fails
        """
        logger.info(f"Fetching topic: {topic_id}")

        response = await self.client.get(f"/topics/{topic_id}")
        response.raise_for_status()

        data = response.json()
        return self._parse_topic(data)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def list_topics(
        self,
        category: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """
        List available topics with optional filtering.

        Args:
            category: Filter by category
            limit: Maximum results to return
            offset: Pagination offset

        Returns:
            List of topic summaries (id, title, category)
        """
        params = {"limit": limit, "offset": offset}
        if category:
            params["category"] = category

        response = await self.client.get("/topics", params=params)
        response.raise_for_status()

        return response.json().get("topics", [])

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def get_topic_content(self, topic_id: str) -> dict:
        """
        Fetch detailed content for a topic.

        Args:
            topic_id: Unique topic identifier

        Returns:
            Raw content dictionary with modules, objectives, etc.
        """
        response = await self.client.get(f"/topics/{topic_id}/content")
        response.raise_for_status()

        return response.json()

    async def get_prerequisites(self, topic_id: str) -> list[str]:
        """
        Get prerequisite topic IDs for a given topic.

        Args:
            topic_id: Unique topic identifier

        Returns:
            List of prerequisite topic IDs
        """
        response = await self.client.get(f"/topics/{topic_id}/prerequisites")
        response.raise_for_status()

        return response.json().get("prerequisites", [])

    def _parse_topic(self, data: dict) -> Topic:
        """
        Parse API response into Topic model.

        Args:
            data: Raw API response dictionary

        Returns:
            Validated Topic object
        """
        # Parse learning objectives
        objectives = [
            LearningObjective(
                id=obj.get("id", f"obj_{i}"),
                description=obj.get("description", obj.get("text", "")),
                level=obj.get("level", "understand"),
            )
            for i, obj in enumerate(data.get("learning_objectives", []))
        ]

        # Parse modules
        modules = [
            Module(
                id=mod.get("id", f"mod_{i}"),
                title=mod.get("title", f"Module {i+1}"),
                content=mod.get("content", ""),
                key_concepts=mod.get("key_concepts", []),
                duration_minutes=mod.get("duration_minutes", 30),
            )
            for i, mod in enumerate(data.get("modules", []))
        ]

        # Parse assessments
        assessments = [
            Assessment(
                id=asmt.get("id", f"asmt_{i}"),
                question=asmt.get("question", ""),
                answer=asmt.get("answer", ""),
                explanation=asmt.get("explanation"),
            )
            for i, asmt in enumerate(data.get("assessments", []))
        ]

        # Extract technical terms with pronunciations
        technical_terms = {}
        for term in data.get("technical_terms", []):
            if isinstance(term, dict):
                technical_terms[term.get("term", "")] = term.get("pronunciation", "")
            elif isinstance(term, str):
                technical_terms[term] = term  # No pronunciation guide

        return Topic(
            id=data.get("id", ""),
            title=data.get("title", ""),
            description=data.get("description", ""),
            category=data.get("category", "General"),
            subcategory=data.get("subcategory"),
            learning_objectives=objectives,
            modules=modules,
            assessments=assessments,
            prerequisites=data.get("prerequisites", []),
            technical_terms=technical_terms,
            difficulty_level=data.get("difficulty_level", "intermediate"),
            estimated_duration_hours=data.get("estimated_duration_hours", 6.0),
            target_audience=data.get("target_audience", "Professionals seeking career development"),
        )


class MockVirtualCampusClient(VirtualCampusClient):
    """
    Mock client for testing without actual API access.

    Returns predefined sample topics for development and testing.
    """

    def __init__(self):
        super().__init__(api_url="http://mock.local", api_key=None)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    async def get_topic(self, topic_id: str) -> Topic:
        """Return a mock topic for testing."""
        logger.info(f"Loading mock topic: {topic_id}")

        # Return a sample topic for demonstration
        return Topic(
            id=topic_id,
            title="Introduction to Industrial Welding Safety",
            description="A comprehensive guide to safety protocols, equipment, and best practices in industrial welding environments.",
            category="Manufacturing",
            subcategory="Welding",
            learning_objectives=[
                LearningObjective(
                    id="obj_1",
                    description="Identify common hazards in welding environments",
                    level="understand",
                ),
                LearningObjective(
                    id="obj_2",
                    description="Demonstrate proper use of personal protective equipment (PPE)",
                    level="apply",
                ),
                LearningObjective(
                    id="obj_3",
                    description="Explain ventilation requirements for different welding processes",
                    level="understand",
                ),
                LearningObjective(
                    id="obj_4",
                    description="Recognize signs of welding-related health issues",
                    level="analyze",
                ),
                LearningObjective(
                    id="obj_5",
                    description="Implement fire prevention protocols in welding areas",
                    level="apply",
                ),
            ],
            modules=[
                Module(
                    id="mod_1",
                    title="Fundamentals of Welding Safety",
                    content="""
                    Welding is one of the most common industrial processes, joining metals through the application
                    of heat, pressure, or both. While essential to manufacturing, construction, and repair
                    industries, welding presents significant safety hazards that must be understood and mitigated.

                    The primary hazards in welding environments include:
                    - Intense heat and flames that can cause burns
                    - Bright light and UV radiation damaging eyes and skin
                    - Toxic fumes and gases affecting respiratory health
                    - Electric shock from welding equipment
                    - Fire and explosion risks from flammable materials
                    - Noise exposure leading to hearing damage

                    Understanding these hazards is the first step toward creating a safe welding environment.
                    Every welder must be trained to recognize potential dangers before they begin work.
                    """,
                    key_concepts=["hazard identification", "risk assessment", "safety culture"],
                    duration_minutes=45,
                ),
                Module(
                    id="mod_2",
                    title="Personal Protective Equipment (PPE)",
                    content="""
                    Personal Protective Equipment forms the last line of defense between the welder and
                    potential hazards. Proper PPE selection and use is critical for safety.

                    Essential welding PPE includes:

                    1. Welding Helmet: Auto-darkening helmets with appropriate shade numbers (10-13 for arc welding)
                       protect eyes from intense light. The helmet must cover the entire face and neck.

                    2. Safety Glasses: Worn under the helmet for additional eye protection from flying debris
                       and when inspecting welds with the helmet raised.

                    3. Welding Gloves: Heavy-duty leather gloves protect hands from heat, sparks, and sharp edges.
                       Different glove types are suitable for different welding processes.

                    4. Protective Clothing: Flame-resistant jackets, aprons, and leggings made of leather or
                       treated cotton. Clothing should be free of frays, holes, and pockets that could catch sparks.

                    5. Respiratory Protection: Depending on the welding process and materials, respirators
                       ranging from simple particulate masks to supplied air respirators may be required.

                    6. Hearing Protection: Earplugs or earmuffs when noise levels exceed 85 decibels.

                    7. Safety Footwear: Steel-toed boots with metatarsal guards protect feet from falling
                       objects and hot metal.
                    """,
                    key_concepts=["helmet selection", "glove types", "respiratory protection", "flame-resistant clothing"],
                    duration_minutes=60,
                ),
                Module(
                    id="mod_3",
                    title="Ventilation and Fume Control",
                    content="""
                    Welding fumes contain a complex mixture of metallic oxides, silicates, and fluorides
                    that can cause serious respiratory illness. Proper ventilation is essential for
                    maintaining safe air quality.

                    Ventilation strategies include:

                    1. Natural Ventilation: Adequate in outdoor settings or large, well-ventilated shops
                       for low-toxicity materials. Generally not sufficient for indoor welding.

                    2. Local Exhaust Ventilation (LEV): Captures fumes at the source before they enter
                       the welder's breathing zone. Includes:
                       - Flexible extraction arms positioned 4-6 inches from the weld
                       - Downdraft tables that pull fumes downward
                       - Portable fume extractors for field work

                    3. General Dilution Ventilation: Uses fans to dilute contaminated air with fresh air.
                       Supplementary to LEV, not a replacement.

                    Specific hazards by material:
                    - Stainless steel: Hexavalent chromium (carcinogen)
                    - Galvanized steel: Zinc oxide (metal fume fever)
                    - Lead-coated metals: Lead poisoning
                    - Cadmium plating: Cadmium toxicity (potentially fatal)

                    OSHA Permissible Exposure Limits (PELs) must be monitored, and engineering controls
                    implemented when exposures exceed safe levels.
                    """,
                    key_concepts=["LEV systems", "fume extraction", "PELs", "material-specific hazards"],
                    duration_minutes=50,
                ),
                Module(
                    id="mod_4",
                    title="Fire Prevention and Emergency Response",
                    content="""
                    Welding is responsible for approximately 6% of industrial fires. Hot work permits,
                    fire watches, and emergency preparedness are essential components of welding safety.

                    Fire Prevention Measures:

                    1. Hot Work Permits: Required before welding in areas not designated as welding areas.
                       The permit process ensures proper precautions are taken.

                    2. Fire Watch: A trained person who monitors for fires during and after welding.
                       Must remain for at least 30 minutes after welding concludes.

                    3. Clearing the Area: Remove all flammable materials within 35 feet of welding.
                       If materials cannot be removed, cover with fire-resistant blankets.

                    4. Checking for Hidden Hazards: Inspect walls, floors, and ceilings for combustible
                       materials that could ignite from heat conduction.

                    5. Fire Extinguishers: Appropriate class extinguisher must be within 50 feet.
                       ABC dry chemical extinguishers are suitable for most welding environments.

                    Emergency Response:
                    - Know the location of fire alarms and extinguishers
                    - Understand evacuation routes and assembly points
                    - Know how to treat thermal burns and eye injuries
                    - Understand emergency shutdown procedures for welding equipment
                    """,
                    key_concepts=["hot work permits", "fire watch", "clearance distances", "emergency procedures"],
                    duration_minutes=55,
                ),
                Module(
                    id="mod_5",
                    title="Electrical Safety in Welding",
                    content="""
                    Electric shock is a serious hazard in arc welding, where voltages range from
                    20-100 volts during welding and up to 80 volts open circuit. While these voltages
                    seem low, they can be lethal under the right conditions.

                    Factors increasing shock risk:
                    - Wet conditions (sweat, rain, standing water)
                    - Damaged insulation on cables or electrode holders
                    - Worn gloves or clothing
                    - Working in confined spaces with conductive surfaces
                    - Using equipment with faulty grounding

                    Electrical Safety Practices:

                    1. Equipment Inspection: Check cables, connectors, and electrode holders daily.
                       Replace any damaged components immediately.

                    2. Proper Grounding: Ensure work clamp makes good contact with the workpiece.
                       Ground cable should be as short as practical.

                    3. Dry Conditions: Keep work area as dry as possible. Use rubber mats in damp areas.
                       Never weld while standing in water.

                    4. Insulation: Wear dry gloves and keep body insulated from the workpiece.
                       Use insulated electrode holders and work clamps.

                    5. Equipment Shutdown: Turn off equipment when not in use and when changing electrodes.
                       Never drape electrode holder over shoulder or touch with bare hands.

                    6. Confined Spaces: Use voltage reducers (VRDs) in confined spaces.
                       Have a standby person monitoring the welder.
                    """,
                    key_concepts=["voltage hazards", "grounding", "VRDs", "equipment inspection"],
                    duration_minutes=45,
                ),
            ],
            assessments=[
                Assessment(
                    id="asmt_1",
                    question="What shade number is appropriate for arc welding?",
                    answer="Shade 10-13, depending on amperage",
                    explanation="Higher amperages require darker shades to protect against UV radiation.",
                ),
                Assessment(
                    id="asmt_2",
                    question="How far should flammable materials be cleared from welding operations?",
                    answer="35 feet (approximately 11 meters)",
                    explanation="This distance is specified by OSHA and provides adequate protection from sparks.",
                ),
                Assessment(
                    id="asmt_3",
                    question="How long should a fire watch remain after welding concludes?",
                    answer="At least 30 minutes",
                    explanation="Smoldering materials may take time to ignite, requiring continued monitoring.",
                ),
            ],
            technical_terms={
                "LEV": "L-E-V (Local Exhaust Ventilation)",
                "PEL": "P-E-L (Permissible Exposure Limit)",
                "VRD": "V-R-D (Voltage Reducing Device)",
                "PPE": "P-P-E (Personal Protective Equipment)",
                "hexavalent chromium": "hex-AH-vay-lent CROW-mee-um",
                "OSHA": "OH-sha (Occupational Safety and Health Administration)",
                "arc welding": "ARK welding",
                "MIG welding": "MIG welding (Metal Inert Gas)",
                "TIG welding": "TIG welding (Tungsten Inert Gas)",
            },
            difficulty_level="beginner",
            estimated_duration_hours=6.0,
            target_audience="New welders, manufacturing workers, and safety professionals seeking foundational knowledge in welding safety practices.",
        )

    async def list_topics(
        self,
        category: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """Return mock topic list."""
        return [
            {"id": "welding-safety-101", "title": "Introduction to Industrial Welding Safety", "category": "Manufacturing"},
            {"id": "data-analytics-fundamentals", "title": "Data Analytics Fundamentals", "category": "Technology"},
            {"id": "healthcare-compliance", "title": "Healthcare Compliance Basics", "category": "Healthcare"},
        ]
