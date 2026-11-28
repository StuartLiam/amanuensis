#!/usr/bin/env python3
"""Say whether a Bash command looks like it writes a file. Read by allowed_actions_guard.sh.

    bash_writes.py < command      prints the reason and exits 0 when it looks like a write, prints nothing otherwise

A /task state without Edit and Write may not change files, and Bash must not be the way around
that. The check reads the command text. It flags:

  - a redirect to a file (`>`, `>>`, `&>`), `tee`, and the file-changing commands in WRITE_CMDS
  - `sed`/`perl`/`awk`/`ruby` with an in-place flag, `find -delete`, `find -exec <write cmd>`
  - `xargs <write cmd>`, and a write cmd inside `$( )`, backticks or `bash -c`
  - an inline `python -c`/`node -e` or a heredoc body that calls a write API

Writes whose targets all sit under /tmp are allowed (scratch files), and so is `/dev/null`.
Quoted text and heredoc bodies are not read as shell, so `grep '>' f` and `a > b` in a python
heredoc pass.

ponytail: a heuristic on text. It cannot see a write made by a script the command runs
(`python3 tool.py`), or by an interpreter through an API PY_WRITE/NODE_WRITE do not list.
Upgrade path: run the read-only states' Bash in a read-only sandbox (bwrap or Claude Code's own).
"""
import os
import re
import shlex
import sys

WRITE_CMDS = {"tee", "cp", "mv", "rm", "rmdir", "touch", "mkdir", "ln", "install", "truncate", "dd", "chmod",
              "chown", "chgrp", "patch", "rsync", "unlink", "shred", "mkfifo"}
DEST_ONLY = {"cp", "install", "rsync", "ln"}
WRAPPERS = {"sudo", "env", "command", "time", "nohup", "exec", "nice", "setsid", "builtin"}
INPLACE = {"sed", "perl", "awk", "gawk", "ruby"}
SHELLS = {"bash", "sh", "zsh", "dash", "fish"}
PY_WRITE = re.compile(
    r"\.write_text\(|\.write_bytes\(|\bopen\([^)]*,\s*['\"][^'\"]*[wax+]|(?<!stdout)(?<!stderr)\.write\(|"
    r"\bshutil\.(copy\w*|move|rmtree)\b|\bos\.(remove|unlink|rename|replace|makedirs|mkdir|rmdir|removedirs|system|popen)\b|"
    r"\.(mkdir|touch|unlink|rmdir|rename|replace)\(")
NODE_WRITE = re.compile(r"\b(writeFile|appendFile|createWriteStream|rmSync|rm|unlinkSync|mkdirSync|renameSync|copyFile|cpSync)\w*\(")
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_]\w*)\1")
REDIRECT = re.compile(r"(\d*|&)>>?(?!>)\s*(&?)([^\s;&|<>]*)")
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
SPLIT = re.compile(r"&&|\|\||;|\||\n|&(?![>&\d])")


def scratch(target: str) -> bool:
    t = target.strip("'\"")
    return t in ("/dev/null", "/dev/stderr", "/dev/stdout") or t.startswith("/tmp/")


def split_heredocs(cmd: str):
    """(the command without heredoc bodies, [(line that opened it, body)])."""
    shell, bodies, tag, opener, body = [], [], None, "", []
    for line in cmd.split("\n"):
        if tag is not None:
            if line.strip() == tag:
                bodies.append((opener, "\n".join(body)))
                tag, body = None, []
            else:
                body.append(line)
            continue
        shell.append(line)
        m = HEREDOC.search(line)
        if m:
            tag, opener = m.group(2), line
    if tag is not None:
        bodies.append((opener, "\n".join(body)))
    return "\n".join(shell), bodies


def blank_quotes(s: str) -> str:
    return re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: "Q" * len(m.group()), s)


def tokens(seg: str) -> list:
    try:
        return shlex.split(seg)
    except ValueError:
        return seg.split()


def inline_code(text: str):
    """A write API in inline interpreter code, or None."""
    m = PY_WRITE.search(text) or NODE_WRITE.search(text)
    return f"inline code calls {m.group().strip()}" if m else None


def check_segment(seg: str):
    toks = tokens(seg)
    i = 0
    while i < len(toks) and (re.match(r"^\w+=", toks[i]) or toks[i] in WRAPPERS):
        i += 1
    if i >= len(toks):
        return None
    cmd, args = os.path.basename(toks[i]), toks[i + 1:]
    flat = [a for a in args if not a.startswith("-")]
    piped = cmd == "xargs" and bool(flat)  # the targets arrive on stdin, so no target is not a safe target
    if piped:
        cmd, args = os.path.basename(flat[0]), flat[1:]
        flat = [a for a in args if not a.startswith("-")]
    if cmd in WRITE_CMDS:
        targets = [a[3:] if a.startswith("of=") else a for a in flat]
        if cmd in DEST_ONLY:
            targets = targets[-1:]  # `cp a /tmp/b` reads a and writes /tmp/b
        if (targets or piped) and not (targets and all(scratch(t) for t in targets)):
            return f"runs {cmd} on {', '.join(targets) or 'its input'}"
    if cmd in INPLACE and any(re.match(r"^-[A-Za-z]*i|^--in-place", a) for a in args):
        return f"runs {cmd} in place"
    if cmd == "find":
        if any(a == "-delete" or a.startswith("-fprint") for a in args):
            return "runs find with -delete or -fprint"
        for j, a in enumerate(args):
            if a in ("-exec", "-execdir") and j + 1 < len(args) and os.path.basename(args[j + 1]) in WRITE_CMDS:
                return f"runs find -exec {args[j + 1]}"
    if cmd in SHELLS and "-c" in args and args.index("-c") + 1 < len(args):
        return check(args[args.index("-c") + 1])
    if re.match(r"^(python[\d.]*|node|ruby|perl)$", cmd):
        for flag in ("-c", "-e"):
            if flag in args and args.index(flag) + 1 < len(args):
                return inline_code(args[args.index(flag) + 1])
    return None


def check(cmd: str):
    """The reason `cmd` looks like a file write, or None."""
    shell, bodies = split_heredocs(cmd)
    for opener, body in bodies:
        why = check(body) if SHELLS & {os.path.basename(t) for t in tokens(opener)} else inline_code(body)
        if why:
            return why
    for m in SUBST.finditer(shell):
        why = check(m.group(1) or m.group(2))
        if why:
            return why
    blank = blank_quotes(shell)
    for m in REDIRECT.finditer(blank):
        target = shell[m.start(3):m.end(3)]
        if m.group(2) and (target.isdigit() or target == "-"):
            continue  # 2>&1
        if target and not scratch(target):
            return f"redirects to {target.strip(chr(39) + chr(34))}"
    last = 0
    for start, end in [m.span() for m in SPLIT.finditer(blank)] + [(len(shell), len(shell))]:
        why = check_segment(shell[last:start])
        if why:
            return why
        last = end
    return None


if __name__ == "__main__":
    why = check(sys.stdin.read())
    if why:
        print(why)
