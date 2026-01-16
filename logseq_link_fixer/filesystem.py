import shutil
from pathlib import Path
from typing import List, Dict, Optional
import json
from datetime import datetime

from .models import LinkCorrection, PageConsolidation


class FilesystemManager:
    def __init__(self, dry_run: bool = False, backup_dir: Optional[Path] = None):
        self.dry_run = dry_run
        self.backup_dir = backup_dir or Path("backup_wiki")
        self.operations = []
        self.changes_made = 0

    def apply_link_corrections(self, filepath: Path, corrections: List[LinkCorrection], 
                            logger=None) -> dict:
        if not corrections:
            return {'success': False, 'modified': False, 'corrections_applied': 0}
        
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        modified = False
        corrections_applied = 0
        results = {
            'success': False,
            'modified': False,
            'corrections_applied': 0,
            'correction_results': []
        }
        
        for correction in corrections:
            line_num = correction.original_link.line_number - 1
            if line_num >= len(lines):
                if logger:
                    logger.log_warning(f"Line number {correction.original_link.line_number} out of range for {filepath.name}")
                continue
            
            old_link = correction.original_link.link_text
            line_before = lines[line_num]
            
            # Skip 'keep' actions and corrections without a valid target
            if correction.action == 'keep':
                continue
            if not correction.suggested_target:
                continue
            
            # Handle different action types
            if correction.action == 'remove':
                # Remove the link entirely
                lines[line_num] = lines[line_num].replace(old_link, '')
                new_link = '[REMOVED]'
            elif correction.action in ['fix', 'merge']:
                # Fix or merge the link to a new target
                new_link = f"[[{correction.suggested_target}]]"
                if correction.original_link.display_text:
                    new_link = f"[[{correction.suggested_target}|{correction.original_link.display_text}]]"
            else:
                continue
            
            correction_success = False
            
            if old_link in lines[line_num]:
                lines[line_num] = lines[line_num].replace(old_link, new_link)
                line_after = lines[line_num]
                modified = True
                correction_success = True
                corrections_applied += 1
                
                operation = {
                    'type': 'link_correction',
                    'file': str(filepath),
                    'line': line_num + 1,
                    'old': old_link,
                    'new': new_link,
                    'reason': correction.reason,
                    'action': correction.action,
                    'line_before': line_before,
                    'line_after': line_after
                }
                self.operations.append(operation)
                self.changes_made += 1
            else:
                if logger:
                    logger.log_warning(f"Link '{old_link}' not found at line {line_num + 1} in {filepath.name}")
            
            result = {
                'line_number': line_num + 1,
                'old_link': old_link,
                'new_link': new_link if correction_success else None,
                'action': correction.action,
                'success': correction_success,
                'line_before': line_before,
                'line_after': lines[line_num] if correction_success else None
            }
            results['correction_results'].append(result)
            
            if logger:
                logger.log_correction_attempt(
                    str(filepath),
                    {
                        'original_link': correction.original_link.model_dump(),
                        'suggested_target': correction.suggested_target,
                        'action': correction.action,
                        'reason': correction.reason
                    },
                    correction_success,
                    line_before,
                    lines[line_num] if correction_success else None
                )
        
        results['success'] = True
        results['modified'] = modified
        results['corrections_applied'] = corrections_applied
        
        if modified and not self.dry_run:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines))
        
        return results

    def merge_pages(self, source_files: List[Path], target_file: Path, 
                   page_contents: List[str]) -> bool:
        if not source_files:
            return False
        
        # Check if all source files exist
        missing_files = [f for f in source_files if not f.exists()]
        if missing_files:
            print(f"Warning: Cannot merge, source files do not exist: {missing_files}")
            return False
        
        merged_content = "\n\n---\n\n".join(page_contents)
        
        operation = {
            'type': 'merge_pages',
            'sources': [str(f) for f in source_files],
            'target': str(target_file),
            'action': 'merge'
        }
        self.operations.append(operation)
        self.changes_made += 1
        
        if not self.dry_run:
            target_file.parent.mkdir(parents=True, exist_ok=True)
            with open(target_file, 'w', encoding='utf-8') as f:
                f.write(merged_content)
            return True
        
        return False

    def split_page(self, source_file: Path, split_content: Dict[str, str]) -> bool:
        if not split_content:
            return False
        
        if not source_file.exists():
            # print(f"Warning: Source file does not exist, cannot split: {source_file}")
            return False
        
        operation = {
            'type': 'split_page',
            'source': str(source_file),
            'new_files': list(split_content.keys()),
            'action': 'split'
        }
        self.operations.append(operation)
        self.changes_made += 1
        
        if not self.dry_run:
            for new_filename, content in split_content.items():
                new_path = source_file.parent / new_filename
                with open(new_path, 'w', encoding='utf-8') as f:
                    f.write(content)
            return True
        
        return False

    def rename_page(self, old_path: Path, new_path: Path) -> bool:
        if old_path == new_path:
            return False
        
        if not old_path.exists():
            # print(f"Warning: Source file does not exist, cannot rename: {old_path}")
            return False
        
        operation = {
            'type': 'rename_page',
            'old': str(old_path),
            'new': str(new_path),
            'action': 'rename'
        }
        self.operations.append(operation)
        self.changes_made += 1
        
        if not self.dry_run:
            try:
                old_path.rename(new_path)
                return True
            except OSError as e:
                # print(f"Error renaming file {old_path} to {new_path}: {e}")
                return False
        
        return False

    def delete_page(self, filepath: Path) -> bool:
        if not filepath.exists():
            return False
        
        operation = {
            'type': 'delete_page',
            'file': str(filepath),
            'action': 'delete'
        }
        self.operations.append(operation)
        self.changes_made += 1
        
        if not self.dry_run:
            filepath.unlink()
            return True
        
        return False

    def update_page_content(self, filepath: Path, new_content: str) -> bool:
        operation = {
            'type': 'update_content',
            'file': str(filepath),
            'action': 'update'
        }
        self.operations.append(operation)
        self.changes_made += 1
        
        if not self.dry_run:
            filepath.parent.mkdir(parents=True, exist_ok=True)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(new_content)
            return True
        
        return False

    def print_operations_summary(self):
        if not self.operations:
            print("No operations would be performed.")
            return
        
        print(f"\n{'='*60}")
        print(f"Operations Summary (Dry Run: {self.dry_run})")
        print(f"{'='*60}\n")
        
        by_type = {}
        for op in self.operations:
            op_type = op['type']
            if op_type not in by_type:
                by_type[op_type] = []
            by_type[op_type].append(op)
        
        for op_type, ops in by_type.items():
            print(f"\n{op_type.replace('_', ' ').title()} ({len(ops)}):")
            for i, op in enumerate(ops[:5], 1):
                if op_type == 'link_correction':
                    print(f"  {i}. {Path(op['file']).name}:{op['line']}")
                    print(f"     {op['old']} -> {op['new']}")
                    print(f"     Reason: {op['reason']}")
                else:
                    print(f"  {i}. {op}")
            
            if len(ops) > 5:
                print(f"  ... and {len(ops) - 5} more")
        
        print(f"\n{'='*60}")
        print(f"Total operations: {self.changes_made}")
        print(f"{'='*60}\n")

    def save_operations_log(self, log_file: Optional[Path] = None):
        if not self.operations:
            return
        
        if not log_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            log_file = Path(f"operations_log_{timestamp}.json")
        
        log_data = {
            'timestamp': datetime.now().isoformat(),
            'dry_run': self.dry_run,
            'total_changes': self.changes_made,
            'operations': self.operations
        }
        
        with open(log_file, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, indent=2, ensure_ascii=False)
        
        print(f"Operations log saved to: {log_file}")
    
    def reset(self):
        self.operations = []
        self.changes_made = 0
    
    def find_pages_linking_to(self, wiki_path: Path, target_page: str) -> List[Path]:
        """
        Find all markdown files that contain wikilinks to target page.
        
        Args:
            wiki_path: Root directory of the wiki
            target_page: Target page name (e.g., "Career Timeline")
        
        Returns:
            List of file paths that contain links to target_page
        """
        from .models import Wikilink, LinkStatus, LinkCorrection
        
        linking_pages = []
        for md_file in wiki_path.rglob('*.md'):
            try:
                with open(md_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                # Check for wikilinks to target (with or without .md extension)
                # Handle both [[target]] and [[target.md]] formats
                if f"[[{target_page}]]" in content or f"[[{target_page}.md]]" in content:
                    linking_pages.append(md_file)
            except Exception:
                continue
        return linking_pages
    
    def create_link_corrections_for_rename(self, file_path: Path, old_name: str, new_name: str) -> List[LinkCorrection]:
        """
        Generate LinkCorrection objects for all links that need updating due to filename change.
        
        Args:
            file_path: File to scan for links
            old_name: Old page name (e.g., "Career Timeline")
            new_name: New page name (e.g., "Cronología Profesional")
        
        Returns:
            List of LinkCorrection objects with action='fix'
        """
        from .models import Wikilink, LinkStatus, LinkCorrection
        import re
        
        corrections = []
        
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        
        for line_num, line in enumerate(lines, 1):
            # Find wikilinks pointing to old_name
            for link_match in re.finditer(r'\[\[([^\]]+)\]\]', line):
                link_content = link_match.group(1)
                target, _ = link_content.split('|') if '|' in link_content else (link_content, None)
                
                # Check if this link points to old_name
                if target == old_name or target == f"{old_name}.md":
                    context = self._get_context(lines, line_num)
                    
                    corrections.append(LinkCorrection(
                        original_link=Wikilink(
                            link_text=f"[[{link_content}]]",
                            target_page=target,
                            display_text=None,
                            line_number=line_num,
                            context=context
                        ),
                        suggested_target=new_name,
                        action='fix',
                        reason=f'Update link from renamed page "{old_name}" to "{new_name}"',
                        status=LinkStatus.BROKEN
                    ))
        
        return corrections
    
    def _get_context(self, lines: List[str], line_num: int, context_lines: int = 2) -> str:
        """Helper method to get context around a line number."""
        start = max(0, line_num - context_lines - 1)
        end = min(len(lines), line_num + context_lines)
        return '\n'.join(lines[start:end])
    
    def rename_page_with_links(self, wiki_path: Path, old_path: Path, new_path: Path, update_links: bool = True) -> bool:
        """
        Rename page and optionally update all wikilinks pointing to it across the wiki.
        
        Args:
            wiki_path: Root wiki directory for finding linking pages
            old_path: Current file path (with .md extension)
            new_path: New file path (with .md extension)
            update_links: Whether to update links in other files (default: True)
        
        Returns:
            True if successful, False otherwise
        """
        if old_path == new_path:
            return False
        
        if not old_path.exists():
            print(f"Warning: Source file does not exist: {old_path}")
            return False
        
        # Check for collision
        if new_path.exists():
            # print(f"Warning: Target file already exists, skipping rename: {new_path}")
            return False
        
        old_name = old_path.stem
        new_name = new_path.stem
        
        # Find all pages that link to old_name
        linking_pages = self.find_pages_linking_to(wiki_path, old_name) if update_links else []
        
        # Create link corrections for each linking page
        total_corrections = 0
        for linking_page in linking_pages:
            # Skip the file being renamed itself
            if linking_page == old_path:
                continue
            corrections = self.create_link_corrections_for_rename(linking_page, old_name, new_name)
            if corrections:
                self.apply_link_corrections(linking_page, corrections)
                total_corrections += len(corrections)
        
        # Perform the rename
        result = self.rename_page(old_path, new_path)
        
        if result:
            # print(f"  Renamed {old_path.name} to {new_path.name}")
            # if update_links and total_corrections > 0:
            #     print(f"  Updated {total_corrections} links across {len(linking_pages)} pages")
            pass
        
        return result
