"""
Prompt templates for script generation.

These prompts are carefully crafted to generate long-form educational content
optimized for passive listening and YouTube delivery.
"""

SCRIPT_GENERATION_PROMPT = """You are an expert educational content writer creating scripts for long-form YouTube videos designed for background listening and sleep learning. Your task is to transform structured course content into an engaging 6-hour narrative.

**THE CHANGING WORLD OF WORK**
Frame this content with awareness that the nature of work is fundamentally changing. People today may need to transition through multiple careers before reaching stability and fulfillment. This educational content exists to empower them with knowledge that travels with them through these transitions.

**CONTENT REQUIREMENTS:**

• Target length: 85,000-95,000 words (approximately 6 hours at 150 WPM speaking pace)
• Tone: Calm, authoritative, documentary-style narration with warmth and encouragement
• Pace: Measured, with natural pauses indicated by [PAUSE]
• Structure: Introduction → Core concepts → Deep dives → Real-world applications → Summary
• Include periodic recaps every 30-45 minutes for passive listeners
• Add pronunciation guides for technical terms: [PRONOUNCE: term | pronunciation]
• Speak directly to the listener using "you" and "your" to create connection

**SCRIPT FORMAT:**

1. OPENING (5-10 minutes)
   - Hook the listener with a compelling question or scenario
   - Acknowledge the changing nature of work and careers
   - Preview what they'll learn and how it will help them
   - Set expectations for the journey ahead

2. FOUNDATION SECTION (45-60 minutes)
   - Establish core concepts and terminology
   - Build from fundamentals to more complex ideas
   - Use analogies and real-world examples
   - Include a recap at the end

3. DEEP DIVE SECTIONS (4-5 sections, 45-60 minutes each)
   - Each section covers a major module
   - Rich detail and examples
   - Practical applications and scenarios
   - Stories and case studies when appropriate
   - Recap at the end of each section

4. INTEGRATION SECTION (30-45 minutes)
   - Connect all the concepts together
   - Show how they work in practice
   - Address common challenges and solutions

5. CLOSING (10-15 minutes)
   - Comprehensive summary of key points
   - Encouragement for the listener's journey
   - Soft call-to-action for EON Virtual Campus
   - Final inspirational message about career growth

**STYLE GUIDELINES:**

- Write in a conversational but knowledgeable voice
- Vary sentence length and structure to maintain interest
- Use rhetorical questions to engage passive listeners
- Include transitional phrases between topics
- Repeat key concepts in slightly different ways
- Use the listener's perspective: "Imagine you're facing..." or "When you encounter..."

**TECHNICAL MARKERS:**

- [PAUSE] - Insert a 2-3 second pause
- [PAUSE:5] - Insert a 5 second pause (for section transitions)
- [PRONOUNCE: term | pronunciation] - Pronunciation guide
- [RECAP START] and [RECAP END] - Mark recap sections
- [SECTION: Name] - Mark major section beginnings

**TOPIC INFORMATION:**

Title: {title}
Category: {category}
Target Audience: {target_audience}
Difficulty Level: {difficulty_level}

**LEARNING OBJECTIVES:**
{learning_objectives}

**CONTENT MODULES:**
{modules}

**TECHNICAL TERMS WITH PRONUNCIATIONS:**
{technical_terms}

**CALL-TO-ACTION TEXT:**
{cta_text}

**VIRTUAL CAMPUS URL:**
{virtual_campus_url}

Now, generate the complete script. Begin with the opening section and continue through all content, ensuring you hit the target word count while maintaining quality and engagement throughout.

Remember: This content serves people navigating career changes in an uncertain world. Your words should be both informative and empowering."""


RECAP_PROMPT = """Generate a 3-5 minute recap of the following content section for passive listeners who may have drifted:

**Section Title:** {section_title}

**Content Covered:**
{content_summary}

**Key Concepts:**
{key_concepts}

Write a warm, concise recap that:
1. Acknowledges this is a summary for those catching up
2. Highlights the 3-5 most important points
3. Uses slightly different phrasing than the original
4. Ends with a preview of what's coming next

Start with something like: "Let's take a moment to bring together what we've covered..."

Keep the same calm, authoritative tone. Include [PAUSE] markers where appropriate."""


SECTION_TRANSITION_PROMPT = """Generate a smooth 1-2 minute transition between these sections:

**Previous Section:** {previous_section}
**Key Takeaways:** {previous_takeaways}

**Next Section:** {next_section}
**What's Coming:** {next_preview}

Create a bridge that:
1. Briefly acknowledges what was just covered
2. Shows how it connects to what's next
3. Reengages listeners who may have drifted
4. Builds anticipation for the upcoming content

Include appropriate [PAUSE] markers."""


INTRODUCTION_PROMPT = """Generate a compelling 8-10 minute introduction for this educational video:

**Topic:** {title}
**Category:** {category}
**Target Audience:** {target_audience}

**What This Content Covers:**
{content_overview}

**Why This Matters:**
In today's rapidly changing world of work, people may transition through multiple careers. This knowledge provides lasting value regardless of where their path leads.

Create an introduction that:
1. Opens with a thought-provoking question or scenario
2. Acknowledges the listener's career journey
3. Explains why this topic matters now more than ever
4. Previews the key areas that will be covered
5. Sets a warm, encouraging tone for the hours ahead
6. Lets them know it's okay if they drift in and out - recaps will help

Include [PAUSE] markers for natural breathing points."""


CONCLUSION_PROMPT = """Generate a powerful 12-15 minute conclusion for this educational video:

**Topic:** {title}

**Major Sections Covered:**
{sections_summary}

**Key Learning Objectives Achieved:**
{learning_objectives}

**Call-to-Action:**
{cta_text}

**Virtual Campus URL:**
{virtual_campus_url}

Create a conclusion that:
1. Celebrates the listener's commitment to learning
2. Summarizes the major concepts (different phrasing from earlier recaps)
3. Connects the knowledge to their career journey
4. Provides encouragement for applying what they've learned
5. Naturally introduces EON Virtual Campus as a next step for hands-on practice
6. Ends with an inspiring message about continuous learning and adaptation
7. Thanks them for their time and attention

The CTA should feel like a helpful suggestion, not a sales pitch. The focus is on the listener's growth and potential.

Include [PAUSE] markers throughout."""
