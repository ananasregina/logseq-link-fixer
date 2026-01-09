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

    def apply_link_corrections(self, filepath: Path, corrections: List[LinkCorrection]) -> bool:
        if not corrections:
            return False
        
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        modified = False
        
        for correction in corrections:
            line_num = correction.original_link.line_number - 1
            if line_num >= len(lines):
                continue
            
            old_link = correction.original_link.link_text
            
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
            
            if old_link in lines[line_num]:
                lines[line_num] = lines[line_num].replace(old_link, new_link)
                modified = True
                
                operation = {
                    'type': 'link_correction',
                    'file': str(filepath),
                    'line': line_num + 1,
                    'old': old_link,
                    'new': new_link,
                    'reason': correction.reason,
                    'action': correction.action
                }
                self.operations.append(operation)
                self.changes_made += 1
        
        if modified and not self.dry_run:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines))
            return True
        
        return modified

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
            print(f"Warning: Source file does not exist, cannot split: {source_file}")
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
            print(f"Warning: Source file does not exist, cannot rename: {old_path}")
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
                print(f"Error renaming file {old_path} to {new_path}: {e}")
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
