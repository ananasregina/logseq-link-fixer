import pytest
from pathlib import Path
import tempfile
import shutil

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from logseq_link_fixer.parser import MarkdownParser
from logseq_link_fixer.backup import BackupManager


@pytest.fixture
def test_wiki_dir(tmp_path):
    wiki_dir = tmp_path / "test_wiki"
    wiki_dir.mkdir()
    
    (wiki_dir / "page1.md").write_text("""# Page 1

This is a test page about [[Python programming]].

## Key Concepts
- *List comprehension*
- *Decorators*

See also [[Page 2]] and [[nonexistent page]].
""")

    (wiki_dir / "page2.md").write_text("""# Página 2

Esta página está en español. 

El ordenador es importante para la programación.

## Conceptos clave
- *Variables*
- *Funciones*

Véase también [[Page 1]] y [[otra página que no existe]].
""")

    (wiki_dir / "page3.md").write_text("""# Page 3

This page discusses [[JavaScript]] and [[Python programming]].

Some [[links|with display text]].

```
[[code block link]]
```
""")

    return wiki_dir


@pytest.fixture
def backup_dir(tmp_path):
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    return backup_dir


class TestMarkdownParser:
    def test_extract_wikilinks(self, test_wiki_dir):
        parser = MarkdownParser()
        page1 = parser.parse_file(test_wiki_dir / "page1.md")
        
        assert len(page1.wikilinks) == 3
        link_targets = [link.target_page for link in page1.wikilinks]
        assert "Python programming" in link_targets
        assert "Page 2" in link_targets
        assert "nonexistent page" in link_targets

    def test_parse_link_with_display_text(self, test_wiki_dir):
        parser = MarkdownParser()
        page3 = parser.parse_file(test_wiki_dir / "page3.md")
        
        display_link = next(
            (link for link in page3.wikilinks if link.display_text),
            None
        )
        assert display_link is not None
        assert display_link.target_page == "links"
        assert display_link.display_text == "with display text"

    def test_detect_language_spanish(self, test_wiki_dir):
        parser = MarkdownParser()
        page2 = parser.parse_file(test_wiki_dir / "page2.md")
        
        assert page2.language.value == "es"

    def test_detect_language_english(self, test_wiki_dir):
        parser = MarkdownParser()
        page1 = parser.parse_file(test_wiki_dir / "page1.md")
        
        assert page1.language.value == "en"

    def test_extract_title_from_heading(self, test_wiki_dir):
        parser = MarkdownParser()
        page1 = parser.parse_file(test_wiki_dir / "page1.md")
        
        assert page1.title == "Page 1"

    def test_summarize_content(self, test_wiki_dir):
        parser = MarkdownParser()
        page1 = parser.parse_file(test_wiki_dir / "page1.md")
        
        assert len(page1.content_summary) > 0
        assert "test page" in page1.content_summary.lower()

    def test_extract_key_concepts(self, test_wiki_dir):
        parser = MarkdownParser()
        page1 = parser.parse_file(test_wiki_dir / "page1.md")
        
        assert len(page1.key_concepts) > 0
        assert any("List comprehension" in c for c in page1.key_concepts)

    def test_extract_all_pages(self, test_wiki_dir):
        parser = MarkdownParser()
        pages = parser.extract_all_pages(test_wiki_dir)
        
        assert len(pages) == 3
        filenames = [p.filename for p in pages]
        assert "page1.md" in filenames
        assert "page2.md" in filenames
        assert "page3.md" in filenames


class TestBackupManager:
    def test_create_backup(self, test_wiki_dir, backup_dir):
        manager = BackupManager(test_wiki_dir, backup_dir)
        
        backup_path = manager.create_backup()
        
        assert backup_path.exists()
        assert backup_path.is_dir()
        
        backed_files = list(backup_path.rglob("*.md"))
        assert len(backed_files) == 3
        
        assert manager.backup_info_file.exists()

    def test_restore_backup(self, test_wiki_dir, backup_dir):
        manager = BackupManager(test_wiki_dir, backup_dir)
        backup_path = manager.create_backup()
        
        original_content = (test_wiki_dir / "page1.md").read_text()
        (test_wiki_dir / "page1.md").write_text("Modified content")
        
        assert (test_wiki_dir / "page1.md").read_text() == "Modified content"
        
        restored = manager.restore_backup(backup_path)
        
        assert restored is True
        assert (test_wiki_dir / "page1.md").read_text() == original_content

    def test_create_test_copy(self, test_wiki_dir, tmp_path):
        manager = BackupManager(test_wiki_dir)
        
        test_copy = manager.create_test_copy()
        
        assert test_copy.exists()
        assert test_copy.is_dir()
        
        original_files = set(f.name for f in test_wiki_dir.rglob("*.md"))
        copy_files = set(f.name for f in test_copy.rglob("*.md"))
        
        assert original_files == copy_files

    def test_list_backups(self, test_wiki_dir, backup_dir):
        manager = BackupManager(test_wiki_dir, backup_dir)
        
        manager.create_backup()
        manager.create_backup()
        
        backups = manager.list_backups()
        
        assert len(backups) == 2
        assert all('name' in b for b in backups)
        assert all('path' in b for b in backups)

    def test_cleanup_old_backups(self, test_wiki_dir, backup_dir):
        manager = BackupManager(test_wiki_dir, backup_dir)
        
        for _ in range(3):
            manager.create_backup()
        
        manager.cleanup_old_backups(keep_count=2)
        
        backups = manager.list_backups()
        assert len(backups) == 2


class TestIntegration:
    def test_dry_run_does_not_modify_files(self, test_wiki_dir, tmp_path):
        from logseq_link_fixer.filesystem import FilesystemManager
        from logseq_link_fixer.models import LinkCorrection, Wikilink, LinkStatus
        
        fs_manager = FilesystemManager(dry_run=True)
        
        original_content = (test_wiki_dir / "page1.md").read_text()
        
        correction = LinkCorrection(
            original_link=Wikilink(
                link_text="[[nonexistent page]]",
                target_page="nonexistent page",
                display_text=None,
                line_number=9,
                context="See also [[nonexistent page]]."
            ),
            suggested_target="page1",
            action="fix",
            reason="Link points to non-existent page",
            status=LinkStatus.BROKEN
        )
        
        result = fs_manager.apply_link_corrections(test_wiki_dir / "page1.md", [correction])
        
        assert fs_manager.dry_run is True
        assert result is not None
        assert len(fs_manager.operations) > 0
        assert (test_wiki_dir / "page1.md").read_text() == original_content

    def test_actual_run_modifies_files(self, test_wiki_dir, tmp_path):
        from logseq_link_fixer.filesystem import FilesystemManager
        from logseq_link_fixer.models import LinkCorrection, Wikilink, LinkStatus
        
        fs_manager = FilesystemManager(dry_run=False)
        
        original_content = (test_wiki_dir / "page1.md").read_text()
        
        correction = LinkCorrection(
            original_link=Wikilink(
                link_text="[[nonexistent page]]",
                target_page="nonexistent page",
                display_text=None,
                line_number=9,
                context="See also [[nonexistent page]]."
            ),
            suggested_target="page1",
            action="fix",
            reason="Link points to non-existent page",
            status=LinkStatus.BROKEN
        )
        
        result = fs_manager.apply_link_corrections(test_wiki_dir / "page1.md", [correction])
        
        assert result['modified'] is True
        assert fs_manager.dry_run is False
        assert (test_wiki_dir / "page1.md").read_text() != original_content
