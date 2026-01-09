# Logseq Link Fixer

AI-powered tool to fix and optimize markdown wikilinks in Logseq wikis using Z.AI GLM 4.7 model with Instructor for structured output.

## Features

- **Link Analysis**: Automatically detect and fix broken or incorrect wikilinks
- **Page Consolidation**: Intelligently merge duplicate pages and split overly broad topics
- **Language Normalization**: Convert polylingual content to standardized Spanish (Spain)
- **Dry-Run Mode**: Preview changes before applying them
- **Automatic Backups**: Safe operations with automatic backup creation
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

Set your Z.AI API key:

```bash
# Option 1: Environment variable
export ZAI_API_KEY="your-api-key-here"

# Option 2: .env file
echo "ZAI_API_KEY=your-api-key-here" > .env
```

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
- `--backup, -b` / `--no-backup, -B`: Create backup before applying changes (default: on)
- `--analyze-links, --no-analyze-links`: Analyze and fix broken wikilinks (default: on)
- `--consolidate, -c` / `--no-consolidate, -C`: Analyze and suggest page consolidation
- `--normalize-language, -n` / `--no-normalize-language, -N`: Normalize content to Spanish (Spain)
- `--api-key`: Z.AI API key (overrides ZAI_API_KEY env var)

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
3. Uses Z.AI GLM 4.7 to analyze link context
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

### Safety Features

- **Dry-Run Mode**: All operations logged without modifications
- **Automatic Backups**: Timestamped backups before changes
- **Checksum Verification**: Compare backups before restore
- **Test Copies**: Isolated environment for experimentation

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
```

## Troubleshooting

### API Key Issues

```
Error: ZAI_API_KEY not found in environment variables or provided
```

**Solution**: Set the environment variable or use `--api-key` option.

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

## License

MIT License - see LICENSE.txt for details.

## Contributing

Contributions welcome! Please feel free to submit issues or pull requests.
