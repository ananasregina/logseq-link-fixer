# Logseq Link Fixer

AI-powered tool to fix and optimize markdown wikilinks in Logseq wikis using Z.AI GLM 4.5 model with Instructor for structured output.

## Features

- **Link Analysis**: Automatically detect and fix broken or incorrect wikilinks
- **Page Consolidation**: Intelligently merge duplicate pages and split overly broad topics
- **Language Normalization**: Convert polylingual content to standardized Spanish (Spain)
- **Smart File Renaming**: Rename pages to Spanish with automatic link updates across the wiki
- **Resume Capability**: Resume interrupted runs from where they left off
- **State Tracking**: Track progress file-by-file with detailed status
- **Dry-Run Mode**: Preview changes before applying them
- **Automatic Backups**: Safe operations with automatic backup creation
- **Operations Logging**: JSON logs with detailed change history
- **Comprehensive Testing**: Non-destructive testing using backup copies

## Requirements

- Python 3.10+
- uv (recommended) or pip
- Z.AI API key

## Installation

```bash
cd logseq-link-fixer

# Using uv (recommended)
uv pip install -e .

# Using pip
pip install -e .
```

## Configuration

Set your Z.AI API key and optionally the model:

```bash
# Option 1: Environment variables
export ZAI_API_KEY="your-api-key-here"
export MODEL="glm-4.5-air"  # Optional, defaults to glm-4.5-air

# Option 2: .env file
echo "ZAI_API_KEY=your-api-key-here" > .env
echo "MODEL=glm-4.5-air" >> .env
```

The model can also be specified on the command line using the `--model` option, which takes priority over the environment variable.

## Usage

### Basic Analysis with Dry-Run

Always run in dry-run mode first to preview changes:

```bash
# Analyze links only (default)
logseq-fixer analyze /path/to/your/logseq/wiki --dry-run

# Analyze links and suggest consolidation
logseq-fixer analyze /path/to/your/logseq/wiki --dry-run --consolidate

# Normalize to Spanish (Spain)
logseq-fixer analyze /path/to/your/logseq/wiki --dry-run --normalize-language

# All together
logseq-fixer analyze /path/to/your/logseq/wiki --dry-run --consolidate --normalize-language
```

### Apply Changes

After reviewing dry-run output, remove `--dry-run` to apply changes:

```bash
# Create backup and apply link fixes
logseq-fixer analyze /path/to/your/logseq/wiki

# Backup and apply all optimizations
logseq-fixer analyze /path/to/your/logseq/wiki --consolidate --normalize-language
```

After applying changes, an operations log is saved as `operations_log_YYYYMMDD_HHMMSS.json` with a complete record of all modifications.

### Resuming Interrupted Runs

If a run is interrupted, you can resume from where it left off:

```bash
# Resume from previous interrupted run
logseq-fixer analyze /path/to/your/logseq/wiki --resume

# The tool will skip already-processed files and continue
# State is preserved in .logseq-fixer-state.json
```

**Important**: When resuming, the same options (dry-run status) must be used. You cannot resume a dry-run with a real run, or vice versa.

### Testing with Safe Copy

Create a test copy of your wiki to experiment safely:

```bash
# Create test copy
logseq-fixer test-wiki /path/to/your/logseq/wiki

# Then analyze the test copy
logseq-fixer analyze /path/to/your/logseq/wiki_test_20250108_143052 --dry-run
```

### Backup Management

List and manage backups:

```bash
# List all backups
logseq-fixer list-backups /path/to/your/logseq/wiki

# Restore from backup (uses latest by default)
logseq-fixer restore-backup /path/to/your/logseq/wiki

# Restore specific backup
logseq-fixer restore-backup /path/to/your/logseq/wiki --backup-path ../wiki_backup/20250108_120000

# Clean up old backups (keep last 5)
logseq-fixer cleanup-backups /path/to/your/logseq/wiki --keep 5
```

## CLI Options

### `analyze` command

Analyze and fix your Logseq wiki.

**Arguments:**
- `WIKI_PATH`: Path to your Logseq wiki directory

**Options:**
- `--dry-run, -d`: Show changes without applying them (recommended first)
- `--resume, -r`: Resume from a previous interrupted run
- `--backup, -b` / `--no-backup, -B`: Create backup before applying changes (default: on, skipped on resume)
- `--analyze-links, --no-analyze-links`: Analyze and fix broken wikilinks (default: on)
- `--consolidate, -c` / `--no-consolidate, -C`: Analyze and suggest page consolidation
- `--normalize-language, -n` / `--no-normalize-language, -N`: Normalize content to Spanish (Spain)
- `--api-key`: Z.AI API key (overrides ZAI_API_KEY env var)
- `--model`: LLM model to use (overrides MODEL env var, default: glm-4.5-air)

### `test-wiki` command

Create a safe test copy of your wiki.

**Arguments:**
- `WIKI_PATH`: Path to your Logseq wiki directory

### `restore-backup` command

Restore your wiki from a backup.

**Arguments:**
- `WIKI_PATH`: Path to your Logseq wiki directory

**Options:**
- `--backup-path, -b`: Specific backup to restore (uses latest if not specified)

### `list-backups` command

List available backups.

**Arguments:**
- `WIKI_PATH`: Path to your Logseq wiki directory

### `cleanup-backups` command

Remove old backups.

**Arguments:**
- `WIKI_PATH`: Path to your Logseq wiki directory

**Options:**
- `--keep, -k`: Number of recent backups to keep (default: 5)

## How It Works

### Link Analysis

1. Parses all markdown files to extract wikilinks
2. Compares link targets against available pages
3. Uses Z.AI GLM 4.5 to analyze link context
4. Provides structured corrections with reasons

### Page Consolidation

1. Analyzes page content, titles, and wikilinks
2. Identifies duplicate or overlapping topics
3. Suggests merges, splits, and renames
4. Normalizes content to Spanish (Spain)

### Language Normalization

- Detects original language using simple heuristics
- Translates content to European Spanish
- Uses Spain-specific terminology (not Latin American)
- Preserves markdown formatting
- **Smart File Renaming**: Suggests Spanish filenames and automatically updates all wikilinks across the wiki pointing to renamed pages

### State Management & Resume

- Progress tracking file-by-file using `.logseq-fixer-state.json`
- Resume interrupted runs from last processed file
- Tracks which operations were completed for each file
- Handles failures gracefully with retry logic
- Automatic cleanup on successful completion

### Safety Features

- **Dry-Run Mode**: All operations logged without modifications
- **Automatic Backups**: Timestamped backups before changes
- **Checksum Verification**: Compare backups before restore
- **Test Copies**: Isolated environment for experimentation
- **Collision Detection**: Prevents file overwrites during renaming
- **Operations Logging**: JSON logs with full change history

## Running Tests

```bash
# Install test dependencies
pip install pytest pytest-cov

# Run all tests
pytest tests/

# Run with coverage
pytest tests/ --cov=logseq_link_fixer --cov-report=html
```

## Examples

### Fix Broken Links

```bash
# Preview changes
logseq-fixer analyze ~/Documents/Logseq --dry-run

# Apply
logseq-fixer analyze ~/Documents/Logseq
```

### Consolidate Duplicate Pages

```bash
# Suggest consolidations
logseq-fixer analyze ~/Documents/Logseq --dry-run --consolidate

# Review output and apply
logseq-fixer analyze ~/Documents/Logseq --consolidate
```

### Normalize Language to Spanish

```bash
# For polylingual wikis
logseq-fixer analyze ~/Documents/Logseq --normalize-language

# This will:
# - Translate content to European Spanish
# - Suggest Spanish filenames
# - Automatically update all wikilinks pointing to renamed files
```

### Complete Workflow

```bash
# 1. Create test copy
logseq-fixer test-wiki ~/Documents/Logseq

# 2. Dry-run analysis
logseq-fixer analyze ~/Documents/Logseq_test_* --dry-run --consolidate --normalize-language

# 3. Review changes in operations log

# 4. Apply to real wiki
logseq-fixer analyze ~/Documents/Logseq --consolidate --normalize-language

# 5. If interrupted, resume
logseq-fixer analyze ~/Documents/Logseq --resume
```

## Troubleshooting

### API Key Issues

```
Error: ZAI_API_KEY not found in environment variables or provided
```

**Solution**: Set the environment variable or use `--api-key` option.

### Model Configuration

```
Error: Invalid model name or model not found
```

**Solution**: Verify the model name is correct. The model must be available on the Z.AI API. Set the `MODEL` environment variable or use the `--model` CLI option to specify a valid model (default: glm-4.5-air).

### Import Errors

```
ImportError: No module named 'logseq_link_fixer'
```

**Solution**: Install in development mode: `pip install -e .`

### Backup Already Exists

```
FileExistsError: Backup directory already exists
```

**Solution**: Use a different timestamp or manually remove the backup directory.

### Previous State Found

```
Previous state file found
  Use --resume to continue from where you left off
  Or remove .logseq-fixer-state.json to start fresh
```

**Solution**: Either use `--resume` to continue, or delete `.logseq-fixer-state.json` to start fresh.

### Cannot Resume with Different Mode

```
Cannot resume a non-dry-run session with --dry-run
```

**Solution**: When resuming, use the same mode (dry-run or actual run) as the original session. You cannot switch modes when resuming.

## License

MIT License - see LICENSE.txt for details.

## Contributing

Contributions welcome! Please feel free to submit issues or pull requests.
