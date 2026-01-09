from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum


class LinkStatus(str, Enum):
    VALID = "valid"
    BROKEN = "broken"
    REDIRECT = "redirect"
    DUPLICATE = "duplicate"
    SHOULD_MERGE = "should_merge"


class LanguageCode(str, Enum):
    ES = "es"
    EN = "en"
    FR = "fr"
    DE = "de"
    IT = "it"
    PT = "pt"
    OTHER = "other"


class Wikilink(BaseModel):
    link_text: str = Field(..., description="The raw wikilink text from the markdown file")
    target_page: str = Field(..., description="The target page name extracted from the link")
    display_text: Optional[str] = Field(None, description="Optional display text if link has format [[target|display]]")
    line_number: int = Field(..., description="Line number where the link appears")
    context: str = Field(..., description="Surrounding text context for the link")


class LinkCorrection(BaseModel):
    original_link: Wikilink
    suggested_target: Optional[str] = Field(None, description="Suggested corrected target page name")
    action: str = Field(..., description="Action to take: 'keep', 'fix', 'remove', 'merge'")
    reason: str = Field(..., description="Reason for this correction")
    status: LinkStatus = Field(..., description="Status of the link")


class PageInfo(BaseModel):
    filename: str = Field(..., description="The markdown filename")
    title: str = Field(..., description="Extracted page title (usually first heading)")
    language: LanguageCode = Field(..., description="Detected language of the content")
    content_summary: str = Field(..., description="Brief summary of the page content")
    key_concepts: List[str] = Field(default_factory=list, description="Key concepts/topics in this page")
    wikilinks: List[Wikilink] = Field(default_factory=list, description="All wikilinks found in the page")


class PageAnalysis(BaseModel):
    page: PageInfo
    link_corrections: List[LinkCorrection] = Field(default_factory=list, description="Suggested corrections for links")
    issues: List[str] = Field(default_factory=list, description="Issues identified in the page")
    suggestions: List[str] = Field(default_factory=list, description="General improvement suggestions")


class ConsolidationAction(str, Enum):
    KEEP_AS_IS = "keep_as_is"
    MERGE_INTO = "merge_into"
    SPLIT = "split"
    RENAME = "rename"
    DELETE = "delete"


class PageConsolidation(BaseModel):
    page_filename: str = Field(..., description="Filename of the page to analyze")
    action: ConsolidationAction = Field(..., description="Suggested action for this page")
    merge_target: Optional[str] = Field(None, description="If merging, target page filename")
    new_name: Optional[str] = Field(None, description="If renaming, new filename")
    reason: str = Field(..., description="Reason for this consolidation action")
    normalized_content: Optional[str] = Field(None, description="Content normalized to Spanish (Spain)")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score for this suggestion")


class ConsolidationPlan(BaseModel):
    pages_to_consolidate: List[PageConsolidation] = Field(..., description="List of pages with consolidation actions")
    new_pages_to_create: List[str] = Field(default_factory=list, description="New pages that should be created")
    pages_to_delete: List[str] = Field(default_factory=list, description="Pages that should be deleted after merging")
    summary: str = Field(..., description="Overall summary of the consolidation plan")
    estimated_risk: str = Field(..., description="Risk assessment: 'low', 'medium', 'high'")


class LanguageNormalization(BaseModel):
    original_language: LanguageCode = Field(..., description="Detected original language")
    normalized_text: str = Field(..., description="Text normalized to Spanish (Spain)")
    terminology_changes: List[tuple] = Field(default_factory=list, description="List of (original, normalized) term changes")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence in normalization")


class BatchAnalysisResult(BaseModel):
    total_pages: int = Field(..., description="Total number of pages analyzed")
    pages_with_issues: int = Field(..., description="Number of pages with identified issues")
    total_links: int = Field(..., description="Total number of wikilinks found")
    broken_links: int = Field(..., description="Number of broken links found")
    consolidation_plan: Optional[ConsolidationPlan] = Field(None, description="Suggested consolidation plan")
    languages_found: List[LanguageCode] = Field(default_factory=list, description="Languages detected across all pages")
