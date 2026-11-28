#!/usr/bin/env bash
# PreToolUse gate on the Bash tool: hard-denies any git subcommand that isn't on the
# read-only allowlist below. Allowlist, not denylist, on purpose — enumerating every
# state/history/remote-modifying git subcommand (add, commit, push, reset, rm, mv,
# checkout, restore, branch -d/-D, tag -d, merge, rebase, cherry-pick, stash push/pop/
# drop, clean, apply, submodule update, config --set, remote add, fetch, pull, ...) is
# a losing game; anything not explicitly known-safe is denied.
#
# Also denies non-git ways of achieving the same thing `git clone` would (curl/wget/etc.
# a repo-archive/tarball/zipball URL from a known code host). `git clone` is blocked here
# specifically to keep a human in the loop before an entire external, unreviewed codebase
# lands on this machine -- routing around that via curl+tar defeats the reason it's
# blocked just as much as running the clone would. This is necessarily a denylist of
# known archive-download URL shapes, not a claim that it catches every possible route.
set -euo pipefail

IS_ENABLED=false   # set to false here to disable this gate for maintenance

if [ "$IS_ENABLED" != "true" ]; then
  echo '{}'
  exit 0
fi

READONLY_SUBCOMMANDS="status diff log show blame ls-files ls-tree rev-parse describe shortlog grep cat-file whatchanged reflog"

input=$(cat)
command=$(jq -r '.tool_input.command // empty' <<<"$input")

if [ -z "$command" ]; then
  echo '{}'
  exit 0
fi

deny() {
  jq -n --arg reason "$1" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: $reason
    }
  }'
  exit 0
}

# Every `git <word>` occurrence anywhere in the command string (handles &&, ;, |,
# subshells). Skips a handful of common no-argument global flags (--no-pager, -p,
# --paginate) that can precede the subcommand.
offenders=""
while read -r subcmd; do
  [ -z "$subcmd" ] && continue
  case " $READONLY_SUBCOMMANDS " in
    *" $subcmd "*) ;;
    *) offenders="$offenders $subcmd" ;;
  esac
done < <(grep -oP '(?<![\w./-])git\s+(--no-pager\s+|-p\s+|--paginate\s+)*\K[a-zA-Z-]+' <<<"$command" || true)

if [ -n "$offenders" ]; then
  deny "Read-only git guard: '$command' invokes git subcommand(s)$offenders, not on the read-only allowlist ($READONLY_SUBCOMMANDS). This hook hard-denies anything that can modify state, history, or a remote. If this command is genuinely read-only, add its subcommand to READONLY_SUBCOMMANDS in hooks/guards/git_readonly_guard.sh."
fi

# Repo-archive download endpoints on common code hosts -- the curl/wget-shaped
# equivalent of `git clone`.
archive_pattern='(github\.com/[^[:space:]]+/(archive|tarball|zipball)/|codeload\.github\.com|api\.github\.com/repos/[^[:space:]]+/(tarball|zipball)|gitlab\.com/[^[:space:]]+/-/archive/|bitbucket\.org/[^[:space:]]+/get/|sourceforge\.net/.*/download)'
if grep -qiP "$archive_pattern" <<<"$command"; then
  deny "Read-only git guard: '$command' downloads a repo archive/tarball, the same clone-equivalent this hook blocks 'git clone' for. Fetching an entire external, unreviewed codebase onto this machine isn't read-only just because the tool doing the fetching isn't literally git -- ask the user to fetch it themselves, or get explicit go-ahead first."
fi

echo '{}'
