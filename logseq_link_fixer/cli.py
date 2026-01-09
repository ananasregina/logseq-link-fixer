import typer
from pathlib import Path
from typing import Optional
import sys
from dotenv import load_dotenv

from logseq_link_fixer.parser import MarkdownParser
from logseq_link_fixer.analyzer import LLMAnalyzer
from logseq_link_fixer.filesystem import FilesystemManager
from logseq_link_fixer.backup import BackupManager

app = typer.Typer(
    help="AI-powered Logseq link fixer using Z.AI GLM 4.7"
)


@app.command()
def analyze(
    wiki_path: Path = typer.Argument(
        ...,
        help="Path to your Logseq wiki directory",
        exists=True
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        "-d",
        help="Show changes without applying them"
    ),
    backup: bool = typer.Option(
        True,
        "--backup/--no-backup",
        "-b/-B",
        help="Create backup before applying changes"
    ),
    analyze_links: bool = typer.Option(
        True,
        "--analyze-links/--no-analyze-links",
        help="Analyze and fix broken wikilinks"
    ),
    consolidate: bool = typer.Option(
        False,
        "--consolidate/--no-consolidate",
        "-c/-C",
        help="Analyze and suggest page consolidation"
    ),
    normalize_language: bool = typer.Option(
        False,
        "--normalize-language/--no-normalize-language",
        "-n/-N",
        help="Normalize content to Spanish (Spain)"
    ),
    api_key: Optional[str] = typer.Option(
        None,
        "--api-key",
        help="Z.AI API key (or set ZAI_API_KEY env var)"
    )
):
    load_dotenv()
    
    if dry_run:
        typer.secho("Running in DRY RUN mode - no changes will be made", fg="blue")
    
    if backup and not dry_run:
        typer.secho("Creating backup...", fg="yellow")
        backup_manager = BackupManager(wiki_path)
        try:
            backup_path = backup_manager.create_backup()
            typer.secho(f"✓ Backup created at: {backup_path}", fg="green")
        except Exception as e:
            typer.secho(f"✗ Backup failed: {e}", fg="red")
            raise typer.Exit(1)
    
    try:
        analyzer = LLMAnalyzer(api_key=api_key)
    except ValueError as e:
        typer.secho(f"✗ {e}", fg="red")
        typer.secho("Set ZAI_API_KEY environment variable or use --api-key option", fg="yellow")
        raise typer.Exit(1)
    
    parser = MarkdownParser()
    fs_manager = FilesystemManager(dry_run=dry_run)
    
    typer.secho(f"\nAnalyzing wiki at: {wiki_path}", fg="cyan")
    typer.secho("=" * 60)
    
    pages_info = parser.extract_all_pages(wiki_path)
    available_pages = [p.filename for p in pages_info]
    
    typer.secho(f"Found {len(pages_info)} markdown files", fg="green")
    
    if analyze_links:
        typer.secho("\nAnalyzing wikilinks...", fg="cyan")
        
        for i, page in enumerate(pages_info, 1):
            typer.secho(f"  [{i}/{len(pages_info)}] Analyzing {page.filename}...")
            
            wikilinks_text = [link.link_text for link in page.wikilinks]
            
            if wikilinks_text:
                try:
                    page_path = wiki_path / page.filename
                    with open(page_path, 'r', encoding='utf-8') as f:
                        page_content = f.read()
                    
                    analysis = analyzer.analyze_page_links(
                        page,
                        page_content,
                        wikilinks_text,
                        available_pages
                    )
                    
                    corrections = analysis.link_corrections
                    if corrections:
                        typer.secho(f"    Found {len(corrections)} issue(s)", fg="yellow")
                        fs_manager.apply_link_corrections(
                            wiki_path / page.filename,
                            corrections
                        )
                except Exception as e:
                    typer.secho(f"    Error analyzing {page.filename}: {e}", fg="red")
            else:
                typer.secho(f"    No wikilinks found")
    
    if consolidate:
        typer.secho("\nAnalyzing consolidation opportunities...", fg="cyan")
        
        pages_data = []
        for page in pages_info:
            pages_data.append({
                'filename': page.filename,
                'title': page.title,
                'language': page.language.value,
                'summary': page.content_summary,
                'key_concepts': page.key_concepts,
                'wikilinks': page.wikilinks
            })
        
        try:
            consolidation = analyzer.analyze_consolidation(pages_data)
            
            typer.secho(f"\nConsolidation Plan:", fg="cyan")
            typer.secho(f"  Summary: {consolidation.summary}")
            typer.secho(f"  Estimated Risk: {consolidation.estimated_risk}")
            typer.secho(f"  Pages to analyze: {len(consolidation.pages_to_consolidate)}")
            
            if not dry_run:
                for page_consolidation in consolidation.pages_to_consolidate:
                    page_path = wiki_path / page_consolidation.page_filename
                    
                    if page_consolidation.action == "merge_into" and page_consolidation.merge_target:
                        typer.secho(f"  Merging {page_consolidation.page_filename} into {page_consolidation.merge_target}")
                    elif page_consolidation.action == "delete":
                        typer.secho(f"  Deleting {page_consolidation.page_filename}")
                    elif page_consolidation.action == "rename" and page_consolidation.new_name:
                        old_path = page_path
                        new_path = wiki_path / page_consolidation.new_name
                        fs_manager.rename_page(old_path, new_path)
                        typer.secho(f"  Renaming {page_consolidation.page_filename} to {page_consolidation.new_name}")
            
        except Exception as e:
            typer.secho(f"Error analyzing consolidation: {e}", fg="red")
    
    if normalize_language:
        typer.secho("\nNormalizing languages to Spanish (Spain)...", fg="cyan")
        
        for i, page in enumerate(pages_info, 1):
            if page.language.value != "es":
                typer.secho(f"  [{i}/{len(pages_info)}] Normalizing {page.filename} ({page.language.value} -> es)...")
                
                try:
                    with open(wiki_path / page.filename, 'r', encoding='utf-8') as f:
                        content = f.read()
                    
                    normalization = analyzer.normalize_to_spanish(content, page.language)
                    
                    if not dry_run:
                        fs_manager.update_page_content(
                            wiki_path / page.filename,
                            normalization.normalized_text
                        )
                        typer.secho(f"    Normalized successfully", fg="green")
                except Exception as e:
                    typer.secho(f"    Error normalizing {page.filename}: {e}", fg="red")
            else:
                typer.secho(f"  [{i}/{len(pages_info)}] Skipping {page.filename} (already Spanish)")
    
    if fs_manager.operations:
        fs_manager.print_operations_summary()
        
        if not dry_run:
            fs_manager.save_operations_log()
            typer.secho(f"\n✓ Applied {fs_manager.changes_made} changes", fg="green")
    else:
        typer.secho("\nNo changes needed", fg="green")


@app.command()
def test_wiki(
    wiki_path: Path = typer.Argument(
        ...,
        help="Path to your Logseq wiki directory for testing",
        exists=True
    )
):
    typer.secho("Creating test copy for safe testing...", fg="cyan")
    
    backup_manager = BackupManager(wiki_path)
    test_copy = backup_manager.create_test_copy()
    
    typer.secho(f"✓ Test copy created at: {test_copy}", fg="green")
    typer.secho(f"\nYou can now run analysis on the test copy:", fg="yellow")
    typer.secho(f"  logseq-fixer analyze {test_copy} --dry-run", fg="cyan")


@app.command()
def restore_backup(
    wiki_path: Path = typer.Argument(
        ...,
        help="Path to your Logseq wiki directory",
        exists=True
    ),
    backup_path: Optional[Path] = typer.Option(
        None,
        "--backup-path",
        "-b",
        help="Specific backup to restore (uses latest if not specified)"
    )
):
    typer.secho(f"Restoring backup for wiki at: {wiki_path}", fg="cyan")
    
    backup_manager = BackupManager(wiki_path)
    
    try:
        success = backup_manager.restore_backup(backup_path)
        
        if success:
            typer.secho("✓ Backup restored successfully", fg="green")
        else:
            typer.secho("✗ Backup restore failed", fg="red")
    except Exception as e:
        typer.secho(f"✗ Error restoring backup: {e}", fg="red")
        raise typer.Exit(1)


@app.command()
def list_backups(
    wiki_path: Path = typer.Argument(
        ...,
        help="Path to your Logseq wiki directory",
        exists=True
    )
):
    backup_manager = BackupManager(wiki_path)
    backups = backup_manager.list_backups()
    
    if not backups:
        typer.secho("No backups found", fg="yellow")
        return
    
    typer.secho(f"\nFound {len(backups)} backup(s):", fg="cyan")
    typer.secho("=" * 60)
    
    for i, backup in enumerate(backups, 1):
        typer.secho(f"\n{i}. {backup['name']}")
        if backup['timestamp']:
            typer.secho(f"   Created: {backup['timestamp']}")
        if backup['files_count']:
            typer.secho(f"   Files: {backup['files_count']}")


@app.command()
def cleanup_backups(
    wiki_path: Path = typer.Argument(
        ...,
        help="Path to your Logseq wiki directory",
        exists=True
    ),
    keep: int = typer.Option(
        5,
        "--keep",
        "-k",
        help="Number of recent backups to keep"
    )
):
    backup_manager = BackupManager(wiki_path)
    backup_manager.cleanup_old_backups(keep_count=keep)


def main():
    app()


if __name__ == "__main__":
    main()
