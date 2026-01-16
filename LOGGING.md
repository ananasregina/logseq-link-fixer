# Logseq Link Fixer - Logging System

This document describes the enhanced logging system added for debugging and analysis purposes.

## Log Location

Logs are automatically saved to the backup directory alongside backups:
```
{wiki_name}_backup/logs/
```

## Log Files

### 1. Analysis Log (`analysis_{timestamp}.json`)
Structured JSON log containing all analysis events. Each entry includes:
- `timestamp`: ISO 8601 timestamp
- `level`: Log level (INFO, WARNING, ERROR)
- `message`: Human-readable message
- `type`: Event type (file_start, file_complete, wikilinks_found, etc.)
- `data`: Event-specific data

### 2. Debug Log (`debug_{timestamp}.log`)
Detailed plain-text log for debugging, including:
- File processing start/completion
- Detailed error information

## Event Types Logged

### file_start
Triggered when processing starts for a file.
```json
{
  "filename": "page1.md",
  "wikilinks_count": 3,
  "language": "en"
}
```

### wikilinks_found
Logs all wikilinks detected in a file.
```json
{
  "filename": "page1.md",
  "count": 3,
  "wikilinks": [
    {
      "line_number": 5,
      "link_text": "[[Python]]",
      "target_page": "Python"
    }
  ]
}
```

### corrections_generated
Logs corrections suggested by LLM.
```json
{
  "filename": "page1.md",
  "count": 2,
  "corrections": [
    {
      "line_number": 5,
      "old_link": "[[broken link]]",
      "new_target": "correct target",
      "action": "fix",
      "reason": "Link points to non-existent page"
    }
  ]
}
```

### correction_attempt
Logs attempt to apply a correction.
```json
{
  "filename": "page1.md",
  "line_number": 5,
  "old_link": "[[broken link]]",
  "new_link": "[[correct target]]",
  "action": "fix",
  "success": true,
  "line_content_before": "text [[broken link]]",
  "line_content_after": "text [[correct target]]"
}
```

### file_complete
Logs completion of file processing.
```json
{
  "filename": "page1.md",
  "links_found": 3,
  "issues_found": 2,
  "corrections_generated": 2,
  "corrections_applied": 2,
  "modified": true
}
```

### link_analysis_summary
Summary of link analysis operation.
```json
{
  "total_files_processed": 50,
  "total_links_found": 234,
  "total_corrections_generated": 45,
  "total_corrections_applied": 42,
  "success_rate": "93.3%"
}
```

### run_summary
Final summary of the entire run.
```json
{
  "run_timestamp": "20260110_120000",
  "wiki_path": "/path/to/wiki",
  "dry_run": false,
  "total_files": 100,
  "operations_performed": ["analyze_links"],
  "total_changes_made": 42,
  "operations_log_count": 42
}
```

## Analyzing Logs

### Tailing Logs During Run
```bash
tail -f {wiki_name}_backup/logs/debug_{timestamp}.log
```

### Post-Run Analysis

After a run completes, you can analyze the JSON logs to:

1. **Verify Corrections Were Applied**: Compare `corrections_generated` with `corrections_applied` for each file
2. **Identify Failed Corrections**: Look for `correction_attempt` events with `"success": false`
3. **Debug Line Number Mismatches**: Check `line_content_before` vs actual file content
4. **Measure Success Rate**: Calculate from `link_analysis_summary` event

Example analysis query:
```bash
# Count successful vs failed corrections
cat analysis_*.json | jq -r 'select(.type=="correction_attempt") | .data.success' | sort | uniq -c

# Find files with issues
cat analysis_*.json | jq -r 'select(.type=="file_complete" and .data.modified==false) | .data.filename'
```

## Troubleshooting

### Problem: Same files showing issues every run

**Check the logs:**
1. Find the file in `correction_attempt` events
2. Compare `line_content_before` with actual file content
3. If they don't match, the LLM line numbers are incorrect

**Root cause:** The file content changed between LLM analysis and correction application, or line numbers are wrong.

### Problem: Corrections not being applied

**Check the logs for:**
1. `correction_attempt` events with `"success": false`
2. Look at `line_content_before` to verify link exists
3. If link doesn't exist at specified line, line numbers are off

### Problem: High correction failure rate

**Check:**
1. Link analysis summary for `success_rate`
2. Look for patterns in failed corrections
3. Verify LLM is returning consistent line numbers with `wikilinks_found` events
