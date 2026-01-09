import re
from pathlib import Path
from typing import List, Optional
import markdown
from .models import Wikilink, PageInfo, LanguageCode


class MarkdownParser:
    def __init__(self):
        self.wikilink_pattern = re.compile(r'\[\[([^\]]+)\]\]')
        self.heading_pattern = re.compile(r'^#+\s+(.+)$', re.MULTILINE)

    def parse_file(self, filepath: Path) -> PageInfo:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        filename = filepath.name
        wikilinks = self.extract_wikilinks(content)
        title = self.extract_title(content, filename)
        language = self.detect_language(content)
        content_summary = self.summarize_content(content)
        key_concepts = self.extract_key_concepts(content)

        return PageInfo(
            filename=filename,
            title=title,
            language=language,
            content_summary=content_summary,
            key_concepts=key_concepts,
            wikilinks=wikilinks
        )

    def extract_wikilinks(self, content: str) -> List[Wikilink]:
        wikilinks = []
        lines = content.split('\n')
        
        for line_num, line in enumerate(lines, 1):
            matches = self.wikilink_pattern.finditer(line)
            
            for match in matches:
                link_content = match.group(1)
                link_text = match.group(0)
                
                target_page, display_text = self.parse_link_content(link_content)
                context = self.get_context(content, line_num)
                
                wikilinks.append(Wikilink(
                    link_text=link_text,
                    target_page=target_page,
                    display_text=display_text,
                    line_number=line_num,
                    context=context
                ))
        
        return wikilinks

    def parse_link_content(self, link_content: str) -> tuple[str, Optional[str]]:
        if '|' in link_content:
            parts = link_content.split('|', 1)
            target = parts[0].strip()
            display = parts[1].strip()
            return target, display
        return link_content.strip(), None

    def extract_title(self, content: str, filename: str) -> str:
        match = self.heading_pattern.search(content)
        if match:
            return match.group(1).strip()
        
        return Path(filename).stem

    def detect_language(self, content: str) -> LanguageCode:
        spanish_indicators = ['¿', 'ñ', 'á', 'é', 'í', 'ó', 'ú', 'ü', 'el ', 'la ', 'los ', 'las ', 
                          ' de ', ' en ', ' por ', ' para ', ' con ', ' que ', ' y ']
        english_indicators = ['the ', ' and ', ' of ', ' in ', ' to ', ' for ', ' with ', ' on ', ' at ']
        french_indicators = ['le ', 'la ', 'les ', ' de ', ' et ', ' en ', ' pour ', ' avec ', ' que ']
        portuguese_indicators = ['o ', 'a ', 'os ', 'as ', ' de ', ' e ', ' em ', ' para ', ' com ']
        italian_indicators = ['il ', 'la ', 'lo ', 'i ', ' di ', ' e ', ' in ', ' per ', ' con ']
        german_indicators = ['der ', 'die ', 'das ', ' und ', ' in ', ' von ', ' mit ', ' für ']

        content_lower = content.lower()
        
        scores = {
            LanguageCode.ES: sum(1 for ind in spanish_indicators if ind in content_lower),
            LanguageCode.EN: sum(1 for ind in english_indicators if ind in content_lower),
            LanguageCode.FR: sum(1 for ind in french_indicators if ind in content_lower),
            LanguageCode.PT: sum(1 for ind in portuguese_indicators if ind in content_lower),
            LanguageCode.IT: sum(1 for ind in italian_indicators if ind in content_lower),
            LanguageCode.DE: sum(1 for ind in german_indicators if ind in content_lower),
        }
        
        if not scores:
            return LanguageCode.OTHER
        
        max_score = max(scores.values())
        if max_score == 0:
            return LanguageCode.OTHER
        
        for language, score in scores.items():
            if score == max_score:
                return language
        
        return LanguageCode.OTHER

    def summarize_content(self, content: str, max_length: int = 200) -> str:
        lines = content.split('\n')
        first_paragraph = ''
        
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith('#') and not stripped.startswith('```'):
                first_paragraph += stripped + ' '
                if len(first_paragraph) >= max_length:
                    break
        
        if len(first_paragraph) > max_length:
            return first_paragraph[:max_length].rstrip() + '...'
        return first_paragraph.rstrip()

    def extract_key_concepts(self, content: str) -> List[str]:
        concepts = []
        
        bold_pattern = re.compile(r'\*\*([^*]+)\*\*')
        code_pattern = re.compile(r'`([^`]+)`')
        
        bold_matches = bold_pattern.findall(content)
        concepts.extend(bold_matches[:10])
        
        if len(concepts) < 10:
            code_matches = code_pattern.findall(content)
            concepts.extend(code_matches[:10 - len(concepts)])
        
        if len(concepts) < 5:
            heading_matches = self.heading_pattern.findall(content)
            concepts.extend(heading_matches[:5 - len(concepts)])
        
        return concepts[:10]

    def get_context(self, content: str, line_num: int, context_lines: int = 2) -> str:
        lines = content.split('\n')
        start = max(0, line_num - context_lines - 1)
        end = min(len(lines), line_num + context_lines)
        return '\n'.join(lines[start:end])

    def extract_all_pages(self, directory: Path) -> List[PageInfo]:
        pages = []
        md_files = directory.rglob('*.md')
        
        for md_file in md_files:
            try:
                page_info = self.parse_file(md_file)
                pages.append(page_info)
            except Exception as e:
                print(f"Error parsing {md_file}: {e}")
        
        return pages
