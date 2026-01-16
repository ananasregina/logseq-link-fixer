import typer
from pathlib import Path
from typing import Optional, List
import sys
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv

from logseq_link_fixer.parser import MarkdownParser
from logseq_link_fixer.analyzer import LLMAnalyzer
from logseq_link_fixer.filesystem import FilesystemManager
from logseq_link_fixer.backup import BackupManager
from logseq_link_fixer.state_manager import StateManager
from logseq_link_fixer.models import FileOperationStatus, ProcessedFile

sys.path.insert(0, str(Path(__file__).parent.parent))
from logseq_link_fixer.logger import Logger
from logseq_link_fixer.concurrency import AdaptiveSemaphore

from rich.console import Console, Group
from rich.progress import (
    Progress,
    SpinnerColumn,
    TextColumn,
    BarColumn,
    TaskProgressColumn,
    TimeRemainingColumn,
)
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.text import Text

console = Console()

app = typer.Typer(
    help="AI-powered Logseq link fixer using Z.AI GLM 4.5"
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
    resume: bool = typer.Option(
        False,
        "--resume",
        "-r",
        help="Resume from a previous interrupted run"
    ),
    backup: bool = typer.Option(
        True,
        "--backup/--no-backup",
        "-b/-B",
        help="Create backup before applying changes (skipped on resume)"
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
    ),
    model: Optional[str] = typer.Option(
        None,
        "--model",
        help="LLM model to use (or set MODEL env var, default: glm-4.5-air)"
    ),
    parallelism: Optional[int] = typer.Option(
        None,
        "--parallelism",
        "-p",
        help="Number of parallel LLM calls (default: 1 or PARALLELISM env var)"
    )
):
    load_dotenv()
    
    # Get parallelism from option, env, or default to 1
    if parallelism is None:
        parallelism_env = os.getenv("PARALLELISM", "1")
        try:
            parallelism = int(parallelism_env)
        except ValueError:
            parallelism = 1
    
    adaptive_limiter = AdaptiveSemaphore(parallelism)
    lock = threading.Lock()
    state_manager = StateManager(wiki_path)
    operations = []
    
    backup_manager = BackupManager(wiki_path)
    log_dir = backup_manager.backup_dir / "logs"
    logger = Logger(log_dir)
    logger.log_info(f"Starting logseq-fixer for wiki: {wiki_path}")
    
    if resume:
        if not state_manager.state_exists():
            typer.echo("No previous state found to resume from")
            raise typer.Exit(1)
        
        previous_state = state_manager.load_state()
        if not previous_state:
            typer.echo("Failed to load previous state")
            raise typer.Exit(1)
        
        if dry_run and not previous_state.dry_run:
            typer.echo("Cannot resume a non-dry-run session with --dry-run")
            raise typer.Exit(1)
        
        if not dry_run and previous_state.dry_run:
            typer.echo("Cannot resume a dry-run session without --dry-run")
            raise typer.Exit(1)
        
        typer.echo(f"Resuming from previous run...")
        typer.echo(f"  Started: {previous_state.timestamp}")
        typer.echo(f"  Operations: {', '.join(previous_state.operations)}")
        progress = state_manager.get_progress_summary()
        typer.echo(f"  Progress: {progress['completed']}/{progress['total_files']} files completed")
        if progress['failed'] > 0:
            typer.echo(f"  Failed: {progress['failed']} files")
        
        dry_run = previous_state.dry_run
        analyze_links = "analyze_links" in previous_state.operations
        consolidate = "consolidate" in previous_state.operations
        normalize_language = "normalize_language" in previous_state.operations
        operations = previous_state.operations
        
        backup = False
    else:
        if state_manager.state_exists():
            typer.echo("Previous state file found")
            typer.echo("  Use --resume to continue from where you left off")
            typer.echo("  Or remove .logseq-fixer-state.json to start fresh")
            raise typer.Exit(1)
        
        if analyze_links:
            operations.append("analyze_links")
        if consolidate:
            operations.append("consolidate")
        if normalize_language:
            operations.append("normalize_language")
    
    if dry_run:
        typer.echo("Running in DRY RUN mode - no changes will be made")
    
    if backup and not dry_run and not resume:
        typer.echo("Creating backup...")
        backup_manager = BackupManager(wiki_path)
        try:
            backup_path = backup_manager.create_backup()
            typer.echo(f"Backup created at: {backup_path}")
        except Exception as e:
            typer.echo(f"Backup failed: {e}")
            raise typer.Exit(1)
    
    try:
        analyzer = LLMAnalyzer(api_key=api_key, model=model)
    except ValueError as e:
        typer.echo(f"{e}")
        typer.echo("Set ZAI_API_KEY environment variable or use --api-key option")
        raise typer.Exit(1)
    
    parser = MarkdownParser()
    fs_manager = FilesystemManager(dry_run=dry_run)
    
    typer.echo(f"\nAnalyzing wiki at: {wiki_path}")
    typer.echo("=" * 60)
    
    pages_info = parser.extract_all_pages(wiki_path)
    available_pages = [p.filename for p in pages_info]
    
    if not resume:
        state_manager.create_state(
            dry_run=dry_run,
            operations=operations,
            total_files=len(pages_info)
        )
    
    typer.echo(f"Found {len(pages_info)} markdown files")
    
    def handle_error(error_msg: str, filename: str, operation: str):
        typer.echo(f"    Error: {error_msg}")
        state_manager.update_file_status(
            filename=filename,
            status=FileOperationStatus.FAILED,
            last_operation=operation,
            error=error_msg
        )
        raise typer.Exit(1)
    
    if analyze_links and "analyze_links" not in state_manager.state.completed_operations:
        typer.echo("\nAnalyzing wikilinks...")
        state_manager.set_current_operation("analyze_links")
        
        pending_files = state_manager.get_pending_files([p.filename for p in pages_info], "analyze_links")
        typer.echo(f"Processing {len(pending_files)} pending files...")
        
        total_links_found = 0
        total_corrections_generated = 0
        total_corrections_applied = 0
        files_processed = 0
        
        error_log = []
        
        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeRemainingColumn(),
            console=console,
        )
        
        layout = Layout()
        layout.split_column(
            Layout(name="progress", ratio=2),
            Layout(name="errors", size=8)
        )
        
        def update_tui():
            log_text = Text.from_markup("\n".join(error_log[-6:]))
            layout["errors"].update(Panel(log_text, title="Activity & Error Log", border_style="blue"))
            layout["progress"].update(progress)

        with Live(layout, refresh_per_second=4) as live:
            total_task = progress.add_task("[cyan]Overall Progress", total=len(pending_files))
            file_tasks = {}
            
            def process_link_file(filename: str, index: int, total_pending: int):
                nonlocal total_links_found, total_corrections_generated, total_corrections_applied, files_processed
                
                page = next(p for p in pages_info if p.filename == filename)
                
                with lock:
                    file_tasks[filename] = progress.add_task(f"[white]Analyzing {page.filename}", total=1)
                    update_tui()
                
                wikilinks = page.wikilinks
                wikilinks_text = [link.link_text for link in wikilinks]
                
                file_info = {
                    'filename': page.filename,
                    'wikilinks_count': len(wikilinks),
                    'language': page.language.value
                }
                
                with lock:
                    logger.log_file_start(page.filename, file_info)
                
                if wikilinks:
                    with lock:
                        total_links_found += len(wikilinks)
                    
                    try:
                        with lock:
                            logger.log_wikilinks_found(
                                page.filename,
                                [w.model_dump() for w in wikilinks]
                            )
                        
                        page_path = wiki_path / page.filename
                        with open(page_path, 'r', encoding='utf-8') as f:
                            page_content = f.read()
                        
                        # Use adaptive limiter for LLM call
                        max_llm_retries = 3
                        for llm_attempt in range(max_llm_retries):
                            adaptive_limiter.acquire()
                            try:
                                analysis = analyzer.analyze_page_links(
                                    page,
                                    page_content,
                                    wikilinks_text,
                                    available_pages
                                )
                                
                                # Check for errors in analysis (analyzer currently catches and returns issues)
                                if any("Analysis failed" in issue for issue in analysis.issues):
                                    error_msg = analysis.issues[0]
                                    if "429" in error_msg or "rate limit" in error_msg.lower():
                                        new_limit = adaptive_limiter.report_error(is_rate_limit=True)
                                        with lock:
                                            error_log.append(f"[yellow]Rate limit on {filename}, limit reduced to {new_limit}[/yellow]")
                                            update_tui()
                                        time.sleep(2 ** llm_attempt) # Exponential backoff
                                        continue
                                    elif "500" in error_msg or "Network error" in error_msg:
                                        adaptive_limiter.report_error(is_rate_limit=False)
                                        with lock:
                                            error_log.append(f"[orange3]Network error on {filename}, retrying...[/orange3]")
                                            update_tui()
                                        time.sleep(1)
                                        continue
                                    else:
                                        with lock:
                                            # Clean up instructor error blocks
                                            clean_msg = error_msg
                                            if "<last_exception>" in error_msg:
                                                clean_msg = error_msg.split("<last_exception>")[-1].split("</last_exception>")[0].strip()
                                            elif "<failed_attempts>" in error_msg:
                                                clean_msg = "Analysis failed after retries"
                                            
                                            error_log.append(f"[red]Failed: {filename}: {clean_msg[:120]}[/red]")
                                            update_tui()
                                        break
                                
                                adaptive_limiter.report_success()
                                break
                            except Exception as e:
                                adaptive_limiter.report_error(is_rate_limit=False)
                                with lock:
                                    error_log.append(f"[red]Error on {filename}: {str(e)[:100]}[/red]")
                                    update_tui()
                                break
                            finally:
                                adaptive_limiter.release()
                        else:
                            # If we exhausted retries
                            raise Exception(f"Failed to analyze {filename} after {max_llm_retries} attempts")

                        corrections = analysis.link_corrections
                        issues = analysis.issues
                        changes_count = len(corrections)
                        
                        with lock:
                            total_corrections_generated += changes_count
                            result = {'corrections_applied': 0, 'modified': False}
                            
                            if corrections:
                                with lock:
                                    error_log.append(f"[yellow]Found {changes_count} issues in {page.filename}[/yellow]")
                                    update_tui()
                                
                                logger.log_corrections_generated(
                                    page.filename,
                                    [c.model_dump() for c in corrections]
                                )
                                
                                result = fs_manager.apply_link_corrections(
                                    wiki_path / page.filename,
                                    corrections,
                                    logger
                                )
                                
                                if result['modified']:
                                    total_corrections_applied += result['corrections_applied']
                                    with lock:
                                        error_log.append(f"[green]Applied {result['corrections_applied']} corrections to {page.filename}[/green]")
                                        update_tui()
                            # elif issues:
                            #    progress.console.print(f"[blue]    {page.filename}: Found {len(issues)} issue(s) (no corrections needed)")
                            
                            file_result = {
                                'filename': page.filename,
                                'links_found': len(wikilinks),
                                'issues_found': len(issues),
                                'corrections_generated': len(corrections),
                                'corrections_applied': result.get('corrections_applied', 0),
                                'modified': result.get('modified', False)
                            }
                            logger.log_file_complete(page.filename, file_result)
                            
                            state_manager.update_file_status(
                                filename=page.filename,
                                status=FileOperationStatus.LINKS_CORRECTED,
                                last_operation="analyze_links",
                                changes_made=result.get('corrections_applied', 0)
                            )
                            files_processed += 1
                            progress.update(file_tasks[filename], completed=1, description=f"[green]Done: {page.filename}")
                            progress.advance(total_task)
                            
                    except Exception as e:
                        with lock:
                            logger.log_error(f"Error processing {page.filename}", {
                                'error': str(e),
                                'filename': page.filename
                            })
                            error_log.append(f"[bold red]    {page.filename}: Critical Error: {str(e)[:100]}[/bold red]")
                            state_manager.update_file_status(
                                filename=page.filename,
                                status=FileOperationStatus.FAILED,
                                last_operation="analyze_links",
                                error=str(e)
                            )
                            progress.update(file_tasks[filename], description=f"[red]Failed: {page.filename}")
                            progress.advance(total_task)
                else:
                    with lock:
                        state_manager.update_file_status(
                            filename=page.filename,
                            status=FileOperationStatus.SKIPPED,
                            last_operation="analyze_links"
                        )
                        # progress.console.print(f"[dim]    {page.filename}: No wikilinks found")
                        logger.log_file_complete(page.filename, {
                            'filename': page.filename,
                            'links_found': 0,
                            'skipped': True
                        })
                        progress.update(file_tasks[filename], completed=1, description=f"[dim]Skipped: {page.filename}")
                        progress.advance(total_task)

            if parallelism > 1 and len(pending_files) > 1:
                # We can't print easily inside Live without corrupting it if we use console.print
                # but Live works fine if we just update the model.
                with ThreadPoolExecutor(max_workers=parallelism) as executor:
                    futures = [executor.submit(process_link_file, filename, i, len(pending_files)) 
                              for i, filename in enumerate(pending_files, 1)]
                    for future in as_completed(futures):
                        try:
                            future.result()
                        except Exception as e:
                            with lock:
                                error_log.append(f"[bold red]Thread error: {e}[/bold red]")
            else:
                for i, filename in enumerate(pending_files, 1):
                    process_link_file(filename, i, len(pending_files))
        
        link_summary = {
            'total_files_processed': files_processed,
            'total_links_found': total_links_found,
            'total_corrections_generated': total_corrections_generated,
            'total_corrections_applied': total_corrections_applied,
            'success_rate': f"{(total_corrections_applied / total_corrections_generated * 100):.1f}%" if total_corrections_generated > 0 else "N/A"
        }
        logger.log_analysis("link_analysis_summary", "Link analysis operation summary", link_summary)
        
        state_manager.mark_operation_complete("analyze_links")
        state_manager.set_current_operation(None)
    
    if consolidate and "consolidate" not in state_manager.state.completed_operations:
        typer.echo("\nAnalyzing consolidation opportunities...")
        state_manager.set_current_operation("consolidate")
        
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
            
            typer.echo(f"\nConsolidation Plan:")
            typer.echo(f"  Summary: {consolidation.summary}")
            typer.echo(f"  Estimated Risk: {consolidation.estimated_risk}")
            typer.echo(f"  Pages to analyze: {len(consolidation.pages_to_consolidate)}")
            
            changes_made = 0
            if not dry_run:
                for page_consolidation in consolidation.pages_to_consolidate:
                    page_path = wiki_path / page_consolidation.page_filename
                    
                    try:
                        if page_consolidation.action == "merge_into" and page_consolidation.merge_target:
                            typer.echo(f"  Merging {page_consolidation.page_filename} into {page_consolidation.merge_target}")
                            if page_path.exists():
                                source_content = page_path.read_text(encoding='utf-8')
                                target_path = wiki_path / page_consolidation.merge_target
                                if target_path.exists():
                                    target_content = target_path.read_text(encoding='utf-8')
                                    merged = source_content + "\n\n---\n\n" + target_content
                                    fs_manager.update_page_content(target_path, merged)
                                    fs_manager.delete_page(page_path)
                                    changes_made += 1
                            else:
                                typer.echo(f"    Warning: Source file does not exist, skipping: {page_path}")
                                
                        elif page_consolidation.action == "delete":
                            typer.echo(f"  Deleting {page_consolidation.page_filename}")
                            if page_path.exists():
                                fs_manager.delete_page(page_path)
                                changes_made += 1
                            else:
                                typer.echo(f"    Warning: File does not exist, skipping: {page_path}")
                                
                        elif page_consolidation.action == "rename" and page_consolidation.new_name:
                            old_path = page_path
                            new_path = wiki_path / page_consolidation.new_name
                            if fs_manager.rename_page(old_path, new_path):
                                typer.echo(f"  Renaming {page_consolidation.page_filename} to {page_consolidation.new_name}")
                                changes_made += 1
                                
                    except Exception as e:
                        typer.echo(f"  Error processing {page_consolidation.page_filename}: {e}")
                        continue
            
            state_manager.mark_operation_complete("consolidate")
            state_manager.set_current_operation(None)
            
        except Exception as e:
            typer.echo(f"Error analyzing consolidation: {e}")
            handle_error(str(e), "consolidation_batch", "consolidate")
    
    if normalize_language and "normalize_language" not in state_manager.state.completed_operations:
        typer.echo("\nNormalizing languages to Spanish (Spain)...")
        state_manager.set_current_operation("normalize_language")
        
        pending_files = state_manager.get_pending_files([p.filename for p in pages_info], "normalize_language")
        typer.echo(f"Processing {len(pending_files)} pending files...")
        
        error_log = []

        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeRemainingColumn(),
            console=console,
        )
        
        layout = Layout()
        layout.split_column(
            Layout(name="progress", ratio=2),
            Layout(name="errors", size=8)
        )
        
        def update_tui_norm():
            log_text = Text.from_markup("\n".join(error_log[-6:]))
            layout["errors"].update(Panel(log_text, title="Activity & Error Log", border_style="blue"))
            layout["progress"].update(progress)

        with Live(layout, refresh_per_second=4) as live:
            total_task = progress.add_task("[cyan]Overall Progress", total=len(pending_files))
            file_tasks = {}

            def process_normalization_file(filename: str, index: int, total_pending: int):
                page = next(p for p in pages_info if p.filename == filename)
                
                with lock:
                    file_tasks[filename] = progress.add_task(f"[white]Normalizing {page.filename}", total=1)
                    update_tui_norm()
                
                if page.language.value != "es":
                    file_path = wiki_path / page.filename
                    
                    if not file_path.exists():
                        with lock:
                            error_log.append(f"[yellow]    {page.filename}: Warning: File does not exist, skipping[/yellow]")
                            state_manager.update_file_status(
                                filename=page.filename,
                                status=FileOperationStatus.FAILED,
                                last_operation="normalize_language"
                            )
                            progress.update(file_tasks[filename], description=f"[yellow]Skipped: {page.filename}")
                            progress.advance(total_task)
                        return

                    try:
                        # Use adaptive limiter for LLM call
                        max_llm_retries = 3
                        for llm_attempt in range(max_llm_retries):
                            adaptive_limiter.acquire()
                            try:
                                with lock:
                                    with open(file_path, 'r', encoding='utf-8') as f:
                                        content = f.read()
                                
                                normalization = analyzer.normalize_to_spanish(content, page.language)
                                
                                # Check for errors in normalization (analyzer returns confidence 0.0 on fail)
                                if normalization.confidence == 0.0:
                                    with lock:
                                        error_log.append(f"[red]Normalization failed on {filename}[/red]")
                                        update_tui_norm()
                                    break
                                
                                adaptive_limiter.report_success()
                                break
                            except Exception as e:
                                if "429" in str(e) or "rate limit" in str(e).lower():
                                    new_limit = adaptive_limiter.report_error(is_rate_limit=True)
                                    with lock:
                                        error_log.append(f"[yellow]Rate limit on {filename}, limit reduced to {new_limit}[/yellow]")
                                        update_tui_norm()
                                    time.sleep(2 ** llm_attempt)
                                    continue
                                else:
                                    adaptive_limiter.report_error(is_rate_limit=False)
                                    with lock:
                                        error_log.append(f"[red]Error on {filename}: {str(e)[:100]}[/red]")
                                        update_tui_norm()
                                    break
                            finally:
                                adaptive_limiter.release()
                        
                        with lock:
                            changes_made_count = 0
                            # Handle content normalization
                            if not dry_run:
                                fs_manager.update_page_content(
                                    file_path,
                                    normalization.normalized_text
                                )
                                with lock:
                                    error_log.append(f"[green]{page.filename}: Content normalized[/green]")
                                    update_tui_norm()
                            changes_made_count += 1
                            
                            # Handle filename normalization
                            if normalization.suggested_filename:
                                new_filename = f"{normalization.suggested_filename}.md"
                                new_path = wiki_path / new_filename
                                
                                if new_filename != page.filename:
                                    with lock:
                                        error_log.append(f"[blue]{page.filename}: Renaming to {new_filename}[/blue]")
                                        update_tui_norm()
                                    
                                    if not dry_run:
                                        if fs_manager.rename_page_with_links(wiki_path, file_path, new_path):
                                            state_manager.update_file_status(
                                                filename=new_filename,
                                                status=FileOperationStatus.NORMALIZED,
                                                last_operation="normalize_language",
                                                changes_made=changes_made_count + 1
                                            )
                                        else:
                                            with lock:
                                                error_log.append(f"[red]{filename}: Rename failed[/red]")
                                                update_tui_norm()
                                            state_manager.update_file_status(
                                                filename=page.filename,
                                                status=FileOperationStatus.NORMALIZED,
                                                last_operation="normalize_language",
                                                changes_made=changes_made_count
                                            )
                                    else:
                                        # progress.console.print(f"[dim]    {page.filename}: [Dry-run] Would rename to: {new_filename}")
                                        state_manager.update_file_status(
                                            filename=page.filename,
                                            status=FileOperationStatus.NORMALIZED,
                                            last_operation="normalize_language",
                                            changes_made=changes_made_count
                                        )
                                else:
                                    state_manager.update_file_status(
                                        filename=page.filename,
                                        status=FileOperationStatus.NORMALIZED,
                                        last_operation="normalize_language",
                                        changes_made=changes_made_count
                                    )
                            else:
                                state_manager.update_file_status(
                                    filename=page.filename,
                                    status=FileOperationStatus.NORMALIZED,
                                    last_operation="normalize_language",
                                    changes_made=changes_made_count
                                )
                            progress.update(file_tasks[filename], completed=1, description=f"[green]Done: {page.filename}")
                            progress.advance(total_task)
                    except Exception as e:
                        with lock:
                            error_log.append(f"[bold red]    {page.filename}: Critical Error: {str(e)[:100]}[/bold red]")
                            state_manager.update_file_status(
                                filename=page.filename,
                                status=FileOperationStatus.FAILED,
                                last_operation="normalize_language",
                                error=str(e)
                            )
                            progress.update(file_tasks[filename], description=f"[red]Failed: {page.filename}")
                            progress.advance(total_task)
                else:
                    with lock:
                        state_manager.update_file_status(
                            filename=page.filename,
                            status=FileOperationStatus.SKIPPED,
                            last_operation="normalize_language"
                        )
                        # progress.console.print(f"[dim]  Skipping {page.filename} (already Spanish)")
                        progress.update(file_tasks[filename], completed=1, description=f"[dim]Skipped: {page.filename}")
                        progress.advance(total_task)

            if parallelism > 1 and len(pending_files) > 1:
                with ThreadPoolExecutor(max_workers=parallelism) as executor:
                    futures = [executor.submit(process_normalization_file, filename, i, len(pending_files)) 
                              for i, filename in enumerate(pending_files, 1)]
                    for future in as_completed(futures):
                        try:
                            future.result()
                        except Exception as e:
                            with lock:
                                error_log.append(f"[bold red]Thread error: {e}[/bold red]")
            else:
                for i, filename in enumerate(pending_files, 1):
                    process_normalization_file(filename, i, len(pending_files))
        
        state_manager.mark_operation_complete("normalize_language")
        state_manager.set_current_operation(None)
    
    state_manager.cleanup()
    
    final_summary = {
        'run_timestamp': logger.run_id,
        'wiki_path': str(wiki_path),
        'dry_run': dry_run,
        'total_files': len(pages_info),
        'operations_performed': operations,
        'total_changes_made': fs_manager.changes_made,
        'operations_log_count': len(fs_manager.operations)
    }
    logger.log_run_summary(final_summary)
    logger.close()
    
    if fs_manager.operations:
        fs_manager.print_operations_summary()
        
        if not dry_run:
            fs_manager.save_operations_log()
            typer.echo(f"\nApplied {fs_manager.changes_made} changes")
            typer.echo(f"\nLogs saved to: {log_dir}")
    else:
        typer.echo("\nNo changes needed")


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
