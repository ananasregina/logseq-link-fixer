import shutil
from pathlib import Path
from typing import Optional, List
from datetime import datetime
import hashlib


class BackupManager:
    def __init__(self, source_dir: Path, backup_dir: Optional[Path] = None):
        self.source_dir = Path(source_dir)
        self.backup_dir = Path(backup_dir) if backup_dir else self.source_dir.parent / f"{self.source_dir.name}_backup"
        self.backup_info_file = self.backup_dir / "backup_info.json"
        self.current_backup_path: Optional[Path] = None

    def create_backup(self) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = self.backup_dir / timestamp
        
        if backup_path.exists():
            raise FileExistsError(f"Backup directory already exists: {backup_path}")
        
        backup_path.mkdir(parents=True, exist_ok=True)
        
        print(f"Creating backup of {self.source_dir} to {backup_path}...")
        
        md_files = list(self.source_dir.rglob("*.md"))
        
        for i, md_file in enumerate(md_files, 1):
            rel_path = md_file.relative_to(self.source_dir)
            dest_file = backup_path / rel_path
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(md_file, dest_file)
            
            if i % 50 == 0:
                print(f"  Backed up {i}/{len(md_files)} files...")
        
        print(f"Backup complete: {len(md_files)} files backed up")
        
        info = {
            'timestamp': datetime.now().isoformat(),
            'source': str(self.source_dir.absolute()),
            'files_count': len(md_files),
            'backup_path': str(backup_path.absolute())
        }
        
        import json
        with open(self.backup_info_file, 'w', encoding='utf-8') as f:
            json.dump(info, f, indent=2)
        
        self.current_backup_path = backup_path
        return backup_path

    def restore_backup(self, backup_path: Optional[Path] = None) -> bool:
        restore_from = Path(backup_path) if backup_path else self.current_backup_path
        
        if not restore_from or not restore_from.exists():
            raise FileNotFoundError(f"Backup directory not found: {restore_from}")
        
        print(f"Restoring from {restore_from} to {self.source_dir}...")
        
        if self.source_dir.exists():
            print("Warning: Source directory exists. Removing existing files...")
            md_files = list(self.source_dir.rglob("*.md"))
            for md_file in md_files:
                md_file.unlink()
        
        md_files = list(restore_from.rglob("*.md"))
        
        for i, md_file in enumerate(md_files, 1):
            rel_path = md_file.relative_to(restore_from)
            dest_file = self.source_dir / rel_path
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(md_file, dest_file)
            
            if i % 50 == 0:
                print(f"  Restored {i}/{len(md_files)} files...")
        
        print(f"Restore complete: {len(md_files)} files restored")
        return True

    def list_backups(self) -> List[dict]:
        if not self.backup_dir.exists():
            return []
        
        backups = []
        for item in self.backup_dir.iterdir():
            if item.is_dir() and not item.name.endswith('.json'):
                info_file = item / "backup_info.json"
                backup_info = {
                    'path': str(item),
                    'name': item.name,
                    'timestamp': None,
                    'files_count': None
                }
                
                if info_file.exists():
                    try:
                        import json
                        with open(info_file, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        backup_info['timestamp'] = data.get('timestamp')
                        backup_info['files_count'] = data.get('files_count')
                    except Exception:
                        pass
                else:
                    try:
                        backup_info['timestamp'] = datetime.fromisoformat(item.name)
                    except ValueError:
                        pass
                    
                    backup_info['files_count'] = len(list(item.rglob("*.md")))
                
                backups.append(backup_info)
        
        return sorted(backups, key=lambda x: x['name'], reverse=True)

    def compare_checksums(self) -> dict:
        if not self.current_backup_path or not self.current_backup_path.exists():
            return {'error': 'No backup available for comparison'}
        
        source_checksums = {}
        backup_checksums = {}
        
        md_files = list(self.source_dir.rglob("*.md"))
        
        for md_file in md_files:
            with open(md_file, 'rb') as f:
                checksum = hashlib.md5(f.read()).hexdigest()
            source_checksums[str(md_file.relative_to(self.source_dir))] = checksum
        
        for md_file in self.current_backup_path.rglob("*.md"):
            with open(md_file, 'rb') as f:
                checksum = hashlib.md5(f.read()).hexdigest()
            backup_checksums[str(md_file.relative_to(self.current_backup_path))] = checksum
        
        differences = []
        
        all_files = set(source_checksums.keys()) | set(backup_checksums.keys())
        
        for file in all_files:
            if file not in source_checksums:
                differences.append({'file': file, 'status': 'deleted_in_source'})
            elif file not in backup_checksums:
                differences.append({'file': file, 'status': 'new_in_source'})
            elif source_checksums[file] != backup_checksums[file]:
                differences.append({'file': file, 'status': 'modified'})
        
        return {
            'source_files': len(source_checksums),
            'backup_files': len(backup_checksums),
            'differences': differences,
            'identical': len(all_files) - len(differences)
        }

    def cleanup_old_backups(self, keep_count: int = 5):
        if not self.backup_dir.exists():
            return
        
        backups = self.list_backups()
        
        if len(backups) <= keep_count:
            print(f"No old backups to clean up (keeping {keep_count}, have {len(backups)})")
            return
        
        to_delete = backups[keep_count:]
        
        print(f"Cleaning up {len(to_delete)} old backup(s)...")
        
        for backup in to_delete:
            backup_path = Path(backup['path'])
            try:
                shutil.rmtree(backup_path)
                print(f"  Deleted: {backup['name']}")
            except Exception as e:
                print(f"  Error deleting {backup['name']}: {e}")

    def create_test_copy(self) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        test_copy_dir = self.source_dir.parent / f"{self.source_dir.name}_test_{timestamp}"
        
        print(f"Creating test copy at {test_copy_dir}...")
        
        shutil.copytree(self.source_dir, test_copy_dir, ignore=shutil.ignore_patterns('.git'))
        
        print(f"Test copy created with {len(list(test_copy_dir.rglob('*.md')))} files")
        return test_copy_dir
