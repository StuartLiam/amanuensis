---
name: dossier
description: Writes down what's worth remembering about a folder into resources/, as small topic files, per the INDEX.md structure the resources hooks enforce. Use when the user says "/dossier <folder>", "dossier this folder", or asks to record/save notes about a folder for future lookup.
---

Governed by `NORTH_STAR.md` at the plugin root, same as everything else in this repo. If anything below ever seems to drift from it, `NORTH_STAR.md` wins.

The user has invoked `/dossier` to review a folder and record what's in it, for future lookup. Argument (a folder path, relative to the project root or absolute; if empty, ask which folder):

$ARGUMENTS

Don't log every file — that's a dead end: reading a copy of the folder takes as long as reading the folder itself. For each thing you write down, ask: would a future session learn this faster by reading the note than by reading the source? Things that usually pass: an unwritten naming convention, the one file that explains how the pieces fit together, a rule nothing else states outright. Things that usually fail: a summary of a file whose own content is already short and clear, or restating what the code already says plainly.

Whatever passes, describe properly — not a one-line gloss — but split it into small files rather than one long one, grouped by topic instead of mirrored 1:1 from the source folder, wherever that's faster to scan later.

## Steps

1. Resolve the project root (`git rev-parse --show-toplevel`, falling back to cwd) and its name (basename of the root) — this is the same `resources/<project-name>/` folder `register_project.sh` already created for this session.
2. Resolve the target folder's path relative to the project root, and its mirrored path under `${CLAUDE_PLUGIN_ROOT}/resources/<project-name>/<relative-path>/`.
3. Read the target folder's contents and pick out what would actually save a future session time to have written down, leaving out anything that wouldn't.
4. Group what you're keeping by topic, not by source file — split it into small files or subfolders so each one covers a single thing and is easy to find later.
5. Write the content files, then write `INDEX.md` at each resources folder level used:
   - `## <FolderName>` header, naming the folder.
   - One `### <entry-name>` heading per file/subfolder it contains, each followed immediately by a description substantial enough to actually locate what's needed without opening the file.
6. Keep every file under the 200-line cap `resources_structure_guard.sh` enforces — split into more files/subfolders rather than cutting content that earned its place.
7. Tell the user what was recorded and where (the resources paths), what was left out and why, and how the information was regrouped if it diverged from the source layout — a few lines.
