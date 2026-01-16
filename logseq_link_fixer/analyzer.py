import instructor
from openai import OpenAI
from typing import List, Optional
import os
from dotenv import load_dotenv

from .models import (
    PageAnalysis, 
    PartialPageAnalysis,
    LinkCorrection, 
    LinkStatus,
    ConsolidationPlan,
    PageConsolidation,
    ConsolidationAction,
    LanguageNormalization,
    LanguageCode,
    PageInfo
)


class LLMAnalyzer:
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        load_dotenv()
        
        self.api_key = api_key or os.getenv("ZAI_API_KEY")
        if not self.api_key:
            raise ValueError("ZAI_API_KEY not found in environment variables or provided")
        
        self.model = model or os.getenv("MODEL", "glm-4.5-air")
        
        self.client = OpenAI(
            api_key=self.api_key,
            base_url="https://api.z.ai/api/coding/paas/v4"
        )
        self.analyzer = instructor.from_openai(self.client)
        
    def _call_llm_with_retry(self, response_model, messages, temperature, max_retries=1):
        """
        Make LLM call with retry logic for validation errors.
        
        Retries once (by default) if LLM produces invalid structured output.
        Non-validation errors (network, auth) are raised immediately.
        
        Args:
            response_model: Pydantic model for structured output
            messages: Chat messages for the LLM
            temperature: Temperature for generation
            max_retries: Number of retries after initial attempt (default 1)
        
        Returns:
            Validated response model instance
        
        Raises:
            Exception: If all retries fail or non-retryable error occurs
        """
        for attempt in range(max_retries + 1):
            try:
                return self.analyzer.chat.completions.create(
                    model=self.model,
                    response_model=response_model,
                    messages=messages,
                    temperature=temperature
                )
            except Exception as e:
                # Only retry on validation errors (LLM produced bad output)
                if ("validation error" in str(e).lower() and 
                    attempt < max_retries):
                    print(f"LLM validation error on attempt {attempt + 1}/{max_retries + 1}, retrying...: {str(e)[:150]}")
                    continue
                else:
                    # Don't retry on network/auth errors or after max retries
                    raise
    
    def analyze_page_links(self, page_info: PageInfo, page_content: str, 
                        wikilinks: List[str], available_pages: List[str]) -> PageAnalysis:
        links_text = "\n".join(f"- {link}" for link in wikilinks)
        pages_text = "\n".join(f"- {page}" for page in available_pages)
        
        wikilinks_with_line_numbers = []
        for link in page_info.wikilinks:
            wikilinks_with_line_numbers.append(f"- {link.link_text} (line {link.line_number})")
        wikilinks_detailed = "\n".join(wikilinks_with_line_numbers)
        
        system_prompt = """You are an expert at analyzing Logseq wikis and markdown documentation. 
Analyze the page content and identify issues with wikilinks.

Your task is to:
1. Check if wikilinks point to existing pages
2. Identify broken or incorrect links
3. Suggest corrections ONLY for problematic links that need changes
4. Note any issues or improvements needed

IMPORTANT - When to return link_corrections:
- ONLY return corrections for links that actually NEED to be changed
- Do NOT return 'keep' corrections for valid links - skip them entirely
- Only include corrections with action: 'fix', 'remove', or 'merge'
- If there are NO problematic links, return an EMPTY array: "link_corrections": []
- NEVER include null values in the link_corrections array

For each link correction, you MUST include:
- original_link: The full Wikilink object with link_text, target_page, display_text, line_number, and context
- suggested_target: The corrected page name (REQUIRED for 'fix' and 'merge' actions, null for 'remove')
- action: One of 'fix', 'remove', 'merge' (NEVER 'keep')
- reason: Explanation for this correction
- status: One of 'valid', 'broken', 'redirect', 'duplicate', 'should_merge'

IMPORTANT: When creating original_link Wikilink objects, you MUST include line_number as an integer (not null). Use the line numbers provided in the input.

Return the following fields: link_corrections, issues, suggestions.

CRITICAL JSON FORMAT REQUIREMENTS:
- link_corrections MUST be a JSON array (even if empty)
- Empty array format: "link_corrections": []
- NEVER pass null values inside the array
- If no corrections needed: {"link_corrections": [], "issues": [...], "suggestions": [...]}"""
        
        user_prompt = f"""Analyze the following page for wikilink issues:

Page Filename: {page_info.filename}

Available Pages:
{pages_text}

Page Content:
{page_content[:3000]}

Wikilinks Found (with line numbers):
{wikilinks_detailed}

Provide a detailed analysis of link issues and corrections."""

        try:
            partial_response = self._call_llm_with_retry(
                response_model=PartialPageAnalysis,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3
            )
            
            # Filter out any None values that might have slipped through
            filtered_corrections = [c for c in partial_response.link_corrections if c is not None]
            
            return PageAnalysis(
                page=page_info,
                link_corrections=filtered_corrections,
                issues=partial_response.issues or [],
                suggestions=partial_response.suggestions or []
            )
        except Exception as e:
            # print(f"LLM parsing error: {e}")
            return PageAnalysis(
                page=page_info,
                link_corrections=[],
                issues=[f"Analysis failed: {str(e)}"],
                suggestions=[]
            )

    def analyze_consolidation(self, pages_info: List[dict]) -> ConsolidationPlan:
        pages_summary = "\n\n".join([
            f"File: {p['filename']}\nTitle: {p['title']}\nLanguage: {p['language']}\n"
            f"Summary: {p['summary']}\nKey Concepts: {', '.join(p['key_concepts'][:5])}\n"
            f"Wikilinks: {len(p['wikilinks'])} links"
            for p in pages_info
        ])
        
        system_prompt = """You are an expert at organizing and consolidating knowledge in Logseq wikis.
Analyze the provided pages and suggest a consolidation plan.

Your task is to:
1. Identify duplicate or overlapping content across pages
2. Suggest pages that should be merged
3. Suggest pages that should be split into smaller topics
4. Identify pages that are too broad or too narrow
5. Note any renaming suggestions for clarity

IMPORTANT: All normalized content must be in Spanish (Spain) European Spanish.
Use proper Spanish terminology, grammar, and spelling.

Return a structured consolidation plan with confidence scores."""
        
        user_prompt = f"""Analyze these pages for consolidation opportunities:

{pages_summary}

Provide a consolidation plan that:
- Merges related/duplicate pages
- Splits overly broad pages
- Renames for clarity
- Normalizes all content to Spanish (Spain)"""

        response = self._call_llm_with_retry(
            response_model=ConsolidationPlan,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.4
        )
        
        return response

    def normalize_to_spanish(self, text: str, source_language: LanguageCode) -> LanguageNormalization:
        language_names = {
            LanguageCode.ES: "Spanish",
            LanguageCode.EN: "English",
            LanguageCode.FR: "French",
            LanguageCode.DE: "German",
            LanguageCode.IT: "Italian",
            LanguageCode.PT: "Portuguese",
            LanguageCode.OTHER: "Unknown"
        }
        
        if not text.strip() or len(text.strip()) < 5:
            return LanguageNormalization(
                original_language=source_language,
                normalized_text=text,
                terminology_changes=[],
                confidence=1.0,
                suggested_filename=None
            )
        
        system_prompt = """You are an expert translator specializing in European Spanish (Spain).
Normalize the provided text to proper Spanish (Spain).

Your task is to:
1. Translate if the text is in another language
2. Use Spain-specific terminology and expressions (not Latin American)
3. Maintain the original meaning and structure
4. Keep markdown formatting intact

Examples:
- Use "ordenador" instead of "computadora"
- Use "coche" instead of "carro"
- Use "móvil" instead of "celular"
- Use "coger" instead of "tomar" (when appropriate)
- Use Spain's spelling conventions (e.g., "dirección" not "dirección")

IMPORTANT: You MUST return all required fields:
- original_language: One of 'es', 'en', 'fr', 'de', 'it', 'pt', or 'other'
- normalized_text: The translated/normalized text
- confidence: A number between 0.0 and 1.0
- terminology_changes: A list of tuples showing (original_term, normalized_term) for each change made
- suggested_filename: Suggested Spanish filename (WITHOUT .md extension), or null if filename should not change

Filename Guidelines:
- Translate filename if it's English and describes content (e.g., "Career Timeline" → "Cronología Profesional")
- Keep filename as-is for proper names, dates, or technical terms (e.g., "TinaNet", "2026-01-08", "Python")
- Avoid non-Spanish characters where possible
- Keep it concise and meaningful
- Return null if filename shouldn't change

Filename Examples:
- "Career Timeline" → "Cronología Profesional"
- "Personal Development" → "Desarrollo Personal"
- "TinaNet Awakening" → null (proper name, keep as-is)
- "2026-01-08 Daily Notes" → "2026-01-08 Diario" (keep date)
- "API Documentation" → "Documentación API" (acronym kept)

If the text is empty or contains no actual content (just punctuation), return it as-is with confidence 1.0."""
        
        user_prompt = f"""Normalize the following text from {language_names.get(source_language, 'unknown')} 
to European Spanish (Spain):

Original Text:
{text[:2000]}

Provide the normalized Spanish version and list any terminology changes."""

        try:
            response = self._call_llm_with_retry(
                response_model=LanguageNormalization,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.2
            )
            
            return response
        except Exception as e:
            return LanguageNormalization(
                original_language=source_language,
                normalized_text=text,
                terminology_changes=[],
                confidence=0.0,
                suggested_filename=None
            )

    def analyze_batch(self, pages: List[dict], available_pages: List[str]) -> dict:
        analyses = []
        issues_count = 0
        total_links = 0
        broken_links = 0
        
        for page in pages:
            wikilinks = [link['link_text'] for link in page['wikilinks']]
            try:
                analysis = self.analyze_page_links(
                    page['filename'],
                    page['content'][:2000],
                    wikilinks,
                    available_pages
                )
                analyses.append(analysis)
                issues_count += len(analysis.issues)
                total_links += len(page['wikilinks'])
                broken_links += len([c for c in analysis.link_corrections 
                                  if c.status in [LinkStatus.BROKEN, LinkStatus.REDIRECT]])
            except Exception as e:
                print(f"Error analyzing {page['filename']}: {e}")
        
        try:
            consolidation = self.analyze_consolidation(pages)
        except Exception as e:
            print(f"Error analyzing consolidation: {e}")
            consolidation = None
        
        return {
            'analyses': analyses,
            'consolidation': consolidation,
            'total_pages': len(pages),
            'pages_with_issues': len([a for a in analyses if a.issues]),
            'total_links': total_links,
            'broken_links': broken_links
        }
