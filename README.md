# AI Disk Organizer

AI Disk Organizer is a test project for evaluating how Codex can scan a disk, capture details about stored content, and recommend ways to optimize storage usage.

## Purpose

The goal of this project is to explore an AI-assisted workflow for disk analysis:

- Scan directories and files across a selected disk or folder.
- Capture useful metadata about the contents.
- Identify what is taking up space.
- Detect duplicate, stale, or low-value files.
- Recommend actions to improve organization and storage efficiency.

## Project Idea

This project is intended as an experiment in combining filesystem inspection with AI-driven analysis. A future implementation could:

1. Read the structure of a target directory.
2. Measure file sizes, types, ages, and locations.
3. Summarize storage usage patterns.
4. Flag optimization opportunities.
5. Generate recommendations such as:
   - removing temporary files
   - archiving old content
   - compressing large assets
   - deleting duplicates
   - reorganizing folders by content type or usage frequency

## Expected Features

- Directory and file scanning
- File metadata collection
- Size-based usage reporting
- Duplicate or near-duplicate detection
- Large-file and old-file identification
- AI-generated storage optimization suggestions
- Human-readable reports

## Example Use Cases

- Find the folders consuming the most space.
- Detect old downloads or unused media files.
- Review duplicate documents or images.
- Recommend cleanup targets before a disk fills up.
- Produce a summary report for manual review.

## Possible Workflow

1. Select a root path to scan.
2. Traverse all files and folders under that path.
3. Store metadata such as:
   - file path
   - file size
   - extension or type
   - created or modified timestamp
   - hash for duplicate detection
4. Build a summary of disk usage.
5. Pass that summary to Codex for analysis.
6. Return a set of optimization recommendations.

## Suggested Output

The system could generate output such as:

- Top 20 largest files
- Top 10 largest folders
- Duplicate file groups
- Old files not modified in a long time
- Files grouped by type
- Recommended cleanup actions with estimated space savings

## Future Roadmap

- Add a scanner for local directories
- Add reporting in Markdown or HTML
- Add configurable ignore rules
- Add duplicate detection using hashes
- Add an AI recommendation layer
- Add a safe review mode before deletion or archival actions
- Add visualization for disk usage trends

## Safety Notes

This project should prioritize analysis and recommendations first. Any destructive action such as deleting, moving, or compressing files should require explicit user confirmation.

## Status

This repository currently serves as the starting point for the idea and documentation. Implementation can be added incrementally as the scanning and recommendation workflow is defined.
