import instructor
from openai import OpenAI
from typing import List, Optional
import os
from dotenv import load_dotenv

from .models import (
    PageAnalysis, 
    LinkCorrection, 
    LinkStatus,
    ConsolidationPlan,
    PageConsolidation,
    ConsolidationAction,
    LanguageNormalization,
    LanguageCode
)


class LLMAnalyzer:
    def __init__(self, api_key: Optional[str] = None):
        load_dotenv()
        
        self.api_key = api_key or os.getenv("ZAI_API_KEY")
        if not self.api_key:
            raise ValueError("ZAI_API_KEY not found in environment variables or provided")
        
        self.client = OpenAI(
            api_key=self.api_key,
            base_url="https://api.z.ai/api/paas/v4/"
        )
        self.analyzer = instructor.from_openai(self.client)
        
    def analyze_page_links(self, page_filename: str, page_content: str, 
                        wikilinks: List[str], available_pages: List[str]) -> PageAnalysis:
        links_text = "\n".join(f"- {link}" for link in wikilinks)
        pages_text = "\n".join(f"- {page}" for page in available_pages)
        
        system_prompt = """You are an expert at analyzing Logseq wikis and markdown documentation. 
Analyze the page content and identify issues with wikilinks.

Your task is to:
1. Check if wikilinks point to existing pages
2. Identify broken or incorrect links
3. Suggest corrections for problematic links
4. Note any issues or improvements needed

Return a structured analysis with corrections and suggestions."""
        
        user_prompt = f"""Analyze the following page for wikilink issues:

Page Filename: {page_filename}

Available Pages:
{pages_text}

Page Content:
{page_content[:3000]}

Wikilinks Found:
{links_text}

Provide a detailed analysis of link issues and corrections."""

        response = self.analyzer.chat.completions.create(
            model="glm-4.7",
            response_model=PageAnalysis,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.3
        )
        
        return response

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

        response = self.analyzer.chat.completions.create(
            model="glm-4.7",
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

Return structured output with the normalized text and terminology changes."""
        
        user_prompt = f"""Normalize the following text from {language_names.get(source_language, 'unknown')} 
to European Spanish (Spain):

Original Text:
{text[:2000]}

Provide the normalized Spanish version and list any terminology changes."""

        response = self.analyzer.chat.completions.create(
            model="glm-4.7",
            response_model=LanguageNormalization,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.2
        )
        
        return response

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
