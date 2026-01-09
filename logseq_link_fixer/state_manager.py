import json
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from pydantic import ValidationError

from .models import (
    ProcessingState,
    ProcessedFile,
    FileOperationStatus
)


class StateManager:
    STATE_FILE = ".logseq-fixer-state.json"
    
    def __init__(self, wiki_path: Path):
        self.wiki_path = Path(wiki_path)
        self.state_file_path = self.wiki_path / self.STATE_FILE
        self.state: Optional[ProcessingState] = None
    
    def state_exists(self) -> bool:
        return self.state_file_path.exists()
    
    def load_state(self) -> Optional[ProcessingState]:
        if not self.state_exists():
            return None
        
        try:
            with open(self.state_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.state = ProcessingState(**data)
            return self.state
        except (json.JSONDecodeError, ValidationError) as e:
            print(f"Error loading state file: {e}")
            return None
    
    def create_state(
        self,
        dry_run: bool,
        operations: List[str],
        total_files: int
    ) -> ProcessingState:
        self.state = ProcessingState(
            wiki_path=str(self.wiki_path),
            dry_run=dry_run,
            timestamp=datetime.now().isoformat(),
            operations=operations,
            total_files=total_files,
            processed_files=[],
            completed_operations=[],
            current_operation=None,
            current_file_index=0
        )
        self.save_state()
        return self.state
    
    def save_state(self):
        if not self.state:
            raise ValueError("No state to save")
        
        with open(self.state_file_path, 'w', encoding='utf-8') as f:
            json.dump(self.state.model_dump(mode='json'), f, indent=2, ensure_ascii=False)
    
    def update_file_status(
        self,
        filename: str,
        status: FileOperationStatus,
        last_operation: str,
        changes_made: int = 0,
        error: Optional[str] = None
    ):
        if not self.state:
            raise ValueError("No state to update")
        
        existing_file = self.state.get_file_status(filename)
        
        processed_file = ProcessedFile(
            filename=filename,
            status=status,
            last_operation=last_operation,
            timestamp=datetime.now().isoformat(),
            changes_made=changes_made,
            error=error
        )
        
        if existing_file:
            index = next(i for i, f in enumerate(self.state.processed_files) if f.filename == filename)
            self.state.processed_files[index] = processed_file
        else:
            self.state.processed_files.append(processed_file)
        
        self.save_state()
    
    def mark_operation_complete(self, operation: str):
        if not self.state:
            raise ValueError("No state to update")
        
        if operation not in self.state.completed_operations:
            self.state.completed_operations.append(operation)
        
        self.save_state()
    
    def set_current_operation(self, operation: Optional[str]):
        if not self.state:
            raise ValueError("No state to update")
        
        self.state.current_operation = operation
        self.save_state()
    
    def set_current_file_index(self, index: int):
        if not self.state:
            raise ValueError("No state to update")
        
        self.state.current_file_index = index
        self.save_state()
    
    def get_pending_files(self, all_files: List[str], operation: str) -> List[str]:
        if not self.state:
            return all_files
        
        pending = []
        for filename in all_files:
            if not self.state.is_file_completed_for_operation(filename, operation):
                pending.append(filename)
        
        return pending
    
    def get_progress_summary(self) -> dict:
        if not self.state:
            return {}
        
        completed = len(self.state.processed_files)
        failed = len([f for f in self.state.processed_files if f.status == FileOperationStatus.FAILED])
        remaining = self.state.total_files - completed
        
        return {
            'total_files': self.state.total_files,
            'completed': completed,
            'failed': failed,
            'remaining': remaining,
            'operations_enabled': self.state.operations,
            'completed_operations': self.state.completed_operations,
            'current_operation': self.state.current_operation,
            'dry_run': self.state.dry_run
        }
    
    def cleanup(self):
        if self.state_file_path.exists():
            self.state_file_path.unlink()
        self.state = None