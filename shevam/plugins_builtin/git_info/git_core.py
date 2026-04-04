"""
plugins_builtin/git_info/git_core.py

All git operations via subprocess (no external git libraries needed).
Every public function returns plain Python dicts/dataclasses and
logs errors to ~/.shevam/shevam.log — it never raises to callers.
"""

from __future__ import annotations

import subprocess
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# ── logger shim (works even before shevam is installed) ──────────────────────

def _log_err(msg: str, detail: str = "") -> None:
    try:
        from shevam.error_log import log_error
        log_error("git_info", msg, detail=detail)
    except Exception:
        pass


def _log_warn(msg: str) -> None:
    try:
        from shevam.error_log import log_warn
        log_warn("git_info", msg)
    except Exception:
        pass


# ── git availability ──────────────────────────────────────────────────────────

GIT = shutil.which("git") or "git"


def _run(*args: str, cwd: str, timeout: int = 6) -> tuple[bool, str]:
    """Run a git command, return (success, stdout-or-stderr)."""
    try:
        result = subprocess.run(
            [GIT, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode == 0:
            return True, result.stdout.strip()
        return False, result.stderr.strip()
    except FileNotFoundError:
        _log_err("git binary not found", detail=f"cwd={cwd} args={args}")
        return False, "git not found"
    except subprocess.TimeoutExpired:
        _log_warn(f"git timeout: {' '.join(args)} in {cwd}")
        return False, "timeout"
    except Exception as e:
        _log_err(f"git subprocess error: {e}", detail=f"cwd={cwd} args={args}")
        return False, str(e)


def _is_git_repo(path: str) -> bool:
    ok, _ = _run("rev-parse", "--git-dir", cwd=path)
    return ok


# ── Data shapes ───────────────────────────────────────────────────────────────

@dataclass
class FileChange:
    xy: str          # two-char porcelain status e.g. "M ", " M", "??"
    path: str
    orig_path: str = ""   # for renames

    @property
    def area(self) -> str:
        if self.xy == "??":
            return "untracked"
        if self.xy[0] != " " and self.xy[0] != "?":
            return "staged"
        return "unstaged"

    @property
    def label(self) -> str:
        codes = {
            "M": "modified", "A": "added", "D": "deleted",
            "R": "renamed",  "C": "copied", "U": "conflict",
            "?": "untracked",
        }
        ch = self.xy[0] if self.area in ("staged", "untracked") else self.xy[1]
        return codes.get(ch, ch)


@dataclass
class CommitInfo:
    hash: str
    short: str
    msg: str
    author: str
    email: str
    date: str
    refs: str = ""


@dataclass
class BranchInfo:
    name: str
    is_head: bool
    upstream: str
    ahead: int
    behind: int
    last_hash: str
    last_msg: str


@dataclass
class RepoStatus:
    path: str
    is_repo: bool
    branch: str = "—"
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    staged: list[FileChange]    = field(default_factory=list)
    unstaged: list[FileChange]  = field(default_factory=list)
    untracked: list[FileChange] = field(default_factory=list)
    conflicts: list[FileChange] = field(default_factory=list)
    last_commit: CommitInfo | None = None
    stash_count: int = 0
    remotes: list[str] = field(default_factory=list)
    nearest_tag: str = ""
    error: str = ""

    @property
    def is_clean(self) -> bool:
        return not (self.staged or self.unstaged or self.untracked or self.conflicts)

    @property
    def change_count(self) -> int:
        return len(self.staged) + len(self.unstaged) + len(self.untracked)

    @property
    def status_label(self) -> str:
        if not self.is_repo:
            return "not a repo"
        if self.error:
            return f"error"
        if self.is_clean:
            return "clean"
        parts = []
        if self.staged:    parts.append(f"{len(self.staged)}S")
        if self.unstaged:  parts.append(f"{len(self.unstaged)}M")
        if self.untracked: parts.append(f"{len(self.untracked)}?")
        if self.conflicts: parts.append(f"{len(self.conflicts)}!")
        return " ".join(parts)


# ── Status ────────────────────────────────────────────────────────────────────

def repo_status(path: str) -> RepoStatus:
    if not path or not Path(path).is_dir():
        return RepoStatus(path=path, is_repo=False, error="path does not exist")

    if not _is_git_repo(path):
        return RepoStatus(path=path, is_repo=False)

    st = RepoStatus(path=path, is_repo=True)

    # Branch
    ok, out = _run("rev-parse", "--abbrev-ref", "HEAD", cwd=path)
    if ok:
        st.branch = out
    else:
        ok2, out2 = _run("symbolic-ref", "--short", "HEAD", cwd=path)
        st.branch = out2 if ok2 else "HEAD"

    # Upstream + ahead/behind
    if st.branch and st.branch != "HEAD":
        ok, up = _run("rev-parse", "--abbrev-ref",
                      f"{st.branch}@{{upstream}}", cwd=path)
        if ok:
            st.upstream = up
            ok2, ab = _run("rev-list", "--left-right", "--count",
                           f"{st.branch}...{up}", cwd=path)
            if ok2:
                parts = ab.split()
                try:
                    st.ahead  = int(parts[0])
                    st.behind = int(parts[1])
                except (IndexError, ValueError):
                    pass

    # Working tree status (porcelain v1)
    ok, out = _run("status", "--porcelain", "-uall", cwd=path)
    if ok:
        for line in out.splitlines():
            if len(line) < 3:
                continue
            xy   = line[:2]
            rest = line[3:]
            # Handle renames: "R old -> new"
            if " -> " in rest:
                parts    = rest.split(" -> ", 1)
                orig     = parts[0]
                new_path = parts[1]
            else:
                orig     = ""
                new_path = rest
            fc = FileChange(xy=xy, path=new_path, orig_path=orig)
            if xy == "??":
                st.untracked.append(fc)
            elif "U" in xy or xy in ("DD", "AA"):
                st.conflicts.append(fc)
            elif xy[0] != " ":
                st.staged.append(fc)
            else:
                st.unstaged.append(fc)
    else:
        _log_err(f"git status failed in {path}", detail=out)
        st.error = out

    # Last commit
    ok, out = _run(
        "log", "-1",
        "--pretty=format:%H%x00%s%x00%an%x00%ae%x00%ai%x00%D",
        cwd=path,
    )
    if ok and out:
        parts = out.split("\x00")
        while len(parts) < 6:
            parts.append("")
        st.last_commit = CommitInfo(
            hash=parts[0], short=parts[0][:7],
            msg=parts[1][:80], author=parts[2], email=parts[3],
            date=parts[4][:16], refs=parts[5],
        )

    # Stash count
    ok, out = _run("stash", "list", cwd=path)
    if ok:
        st.stash_count = len([l for l in out.splitlines() if l.strip()])

    # Remotes
    ok, out = _run("remote", cwd=path)
    if ok:
        st.remotes = [r for r in out.splitlines() if r]

    # Nearest tag
    ok, out = _run("describe", "--tags", "--abbrev=0", cwd=path)
    if ok:
        st.nearest_tag = out

    return st


# ── Commit log ────────────────────────────────────────────────────────────────

def commit_log(path: str, limit: int = 30) -> list[CommitInfo]:
    ok, out = _run(
        "log", f"-{limit}",
        "--pretty=format:%H%x00%s%x00%an%x00%ae%x00%ai%x00%D",
        cwd=path,
    )
    if not ok:
        _log_err(f"git log failed in {path}", detail=out)
        return []
    commits = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x00")
        while len(parts) < 6:
            parts.append("")
        commits.append(CommitInfo(
            hash=parts[0], short=parts[0][:7],
            msg=parts[1][:80], author=parts[2], email=parts[3],
            date=parts[4][:16], refs=parts[5],
        ))
    return commits


# ── Branches ──────────────────────────────────────────────────────────────────

def list_branches(path: str) -> list[BranchInfo]:
    ok, out = _run(
        "branch", "-vv",
        "--format=%(refname:short)%00%(HEAD)%00%(upstream:short)"
                  "%00%(upstream:track,nobracket)%00%(objectname:short)"
                  "%00%(subject)",
        cwd=path,
    )
    if not ok:
        _log_err(f"git branch failed in {path}", detail=out)
        return []
    branches = []
    for line in out.splitlines():
        parts = line.split("\x00")
        while len(parts) < 6:
            parts.append("")
        name, head_mark, upstream, track, last_hash, last_msg = parts[:6]
        is_head = (head_mark == "*")
        ahead = behind = 0
        # track looks like "ahead 2, behind 1" or "ahead 2" or "behind 3"
        if "ahead" in track:
            try:
                idx   = track.index("ahead")
                token = track[idx:].split()[1].rstrip(",")
                ahead = int(token)
            except Exception:
                pass
        if "behind" in track:
            try:
                idx   = track.index("behind")
                token = track[idx:].split()[1]
                behind = int(token)
            except Exception:
                pass
        branches.append(BranchInfo(
            name=name, is_head=is_head, upstream=upstream,
            ahead=ahead, behind=behind,
            last_hash=last_hash, last_msg=last_msg[:50],
        ))
    return branches


# ── Diff stat ─────────────────────────────────────────────────────────────────

@dataclass
class DiffEntry:
    status: str      # A M D R C
    path: str
    insertions: int = 0
    deletions: int  = 0


def staged_diff_stat(path: str) -> list[DiffEntry]:
    """Stat of staged changes (index vs HEAD)."""
    # --cached = staged; --stat gives ins/del counts
    ok, out = _run("diff", "--cached", "--numstat", cwd=path)
    if not ok:
        return []
    entries = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            try:
                ins = int(parts[0]) if parts[0] != "-" else 0
                dls = int(parts[1]) if parts[1] != "-" else 0
            except ValueError:
                ins = dls = 0
            entries.append(DiffEntry(status="M", path=parts[2],
                                     insertions=ins, deletions=dls))
    return entries


def unstaged_diff_stat(path: str) -> list[DiffEntry]:
    """Stat of unstaged changes (working tree vs index)."""
    ok, out = _run("diff", "--numstat", cwd=path)
    if not ok:
        return []
    entries = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            try:
                ins = int(parts[0]) if parts[0] != "-" else 0
                dls = int(parts[1]) if parts[1] != "-" else 0
            except ValueError:
                ins = dls = 0
            entries.append(DiffEntry(status="M", path=parts[2],
                                     insertions=ins, deletions=dls))
    return entries


# ── Git operations ────────────────────────────────────────────────────────────

def git_init(path: str, extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["init"]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git init failed in {path}", detail=out)
    return ok, out or f"Initialised git repo in {path}"


def git_stage(path: str, files: list[str] | None = None,
              extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["add"] + (files if files else ["-A"])
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git add failed in {path}", detail=out)
        return False, out
    n = ", ".join(files) if files else "all files"
    return True, f"Staged: {n}"


def git_unstage(path: str, files: list[str] | None = None,
                extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["restore", "--staged"] + (files if files else ["."])
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        # Fallback for older git
        args2 = ["reset", "HEAD"] + (files if files else ["."])
        if extra_args: args2 += extra_args
        ok, out = _run(*args2, cwd=path)
    if not ok:
        _log_err(f"git unstage failed in {path}", detail=out)
        return False, out
    return True, "Unstaged"


def git_commit(path: str, message: str,
               author_name: str = "", author_email: str = "",
               extra_args: list[str] | None = None) -> tuple[bool, str]:
    env_extra = {}
    if author_name:
        env_extra["GIT_AUTHOR_NAME"]     = author_name
        env_extra["GIT_COMMITTER_NAME"]  = author_name
    if author_email:
        env_extra["GIT_AUTHOR_EMAIL"]    = author_email
        env_extra["GIT_COMMITTER_EMAIL"] = author_email

    import os, subprocess
    env = {**os.environ, **env_extra}
    
    cmd_args = [GIT, "commit", "-m", message]
    if extra_args:
        cmd_args += extra_args
        
    try:
        result = subprocess.run(
            cmd_args,
            cwd=path, capture_output=True, text=True,
            timeout=15, env=env,
        )
        if result.returncode == 0:
            short = result.stdout.strip().splitlines()[0] if result.stdout else "committed"
            return True, short
        err = result.stderr.strip() or result.stdout.strip()
        _log_err(f"git commit failed in {path}", detail=err)
        return False, err
    except Exception as e:
        _log_err(f"git commit exception in {path}", detail=str(e))
        return False, str(e)


def git_branch_create(path: str, name: str,
                      from_ref: str = "HEAD",
                      extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["checkout", "-b", name, from_ref]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git checkout -b failed in {path}", detail=out)
    return ok, out or f"Created and switched to '{name}'"


def git_checkout(path: str, branch: str,
                 extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["checkout", branch]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git checkout '{branch}' failed in {path}", detail=out)
    return ok, out or f"Switched to '{branch}'"


def git_merge(path: str, branch: str, no_ff: bool = False,
              extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["merge"]
    if no_ff:
        args.append("--no-ff")
    args.append(branch)
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git merge '{branch}' failed in {path}", detail=out)
    return ok, out


def git_stash(path: str, message: str = "",
              extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["stash", "push"]
    if message:
        args += ["-m", message]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git stash failed in {path}", detail=out)
    return ok, out or "Stashed"


def git_stash_pop(path: str, extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["stash", "pop"]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git stash pop failed in {path}", detail=out)
    return ok, out or "Stash popped"


def git_stash_list(path: str) -> list[str]:
    ok, out = _run("stash", "list", cwd=path)
    return [l for l in out.splitlines() if l] if ok else []


def git_tag_create(path: str, name: str, message: str = "",
                   extra_args: list[str] | None = None) -> tuple[bool, str]:
    if message:
        args = ["tag", "-a", name, "-m", message]
    else:
        args = ["tag", name]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git tag '{name}' failed in {path}", detail=out)
    return ok, out or f"Tag '{name}' created"


def git_tag_list(path: str) -> list[str]:
    ok, out = _run("tag", "--sort=-creatordate", cwd=path)
    return [t for t in out.splitlines() if t] if ok else []


def git_revert(path: str, commit_hash: str,
               extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["revert", "--no-edit", commit_hash]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git revert '{commit_hash}' failed in {path}", detail=out)
    return ok, out or f"Reverted {commit_hash[:7]}"


def git_reset(path: str, ref: str, mode: str = "mixed",
              extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["reset", f"--{mode}", ref]
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        _log_err(f"git reset --{mode} '{ref}' failed in {path}", detail=out)
    return ok, out or f"Reset to {ref} ({mode})"


def git_discard(path: str, files: list[str] | None = None,
                extra_args: list[str] | None = None) -> tuple[bool, str]:
    """Discard working tree changes. Use restore (git >=2.23) then checkout fallback."""
    args = ["restore"] + (files if files else ["."])
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path)
    if not ok:
        args2 = ["checkout", "--"] + (files if files else ["."])
        if extra_args: args2 += extra_args
        ok, out = _run(*args2, cwd=path)
    if not ok:
        _log_err(f"git discard failed in {path}", detail=out)
        return False, out
    return True, "Changes discarded"


def git_remote_add(path: str, name: str, url: str) -> tuple[bool, str]:
    ok, out = _run("remote", "add", name, url, cwd=path)
    if not ok:
        _log_err(f"git remote add failed in {path}", detail=out)
    return ok, out or f"Remote '{name}' added"


def git_fetch(path: str, remote: str = "",
              extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["fetch", "--prune"] + ([remote] if remote else ["--all"])
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path, timeout=30)
    if not ok:
        _log_err(f"git fetch failed in {path}", detail=out)
    return ok, out or "Fetched"


def git_pull(path: str, remote: str = "", branch: str = "",
             extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["pull"]
    if remote:
        args.append(remote)
    if branch:
        args.append(branch)
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path, timeout=60)
    if not ok:
        _log_err(f"git pull failed in {path}", detail=out)
    return ok, out or "Pulled"


def git_push(path: str, remote: str = "origin",
             branch: str = "", set_upstream: bool = False,
             extra_args: list[str] | None = None) -> tuple[bool, str]:
    args = ["push"]
    if set_upstream:
        args += ["-u", remote, branch or "HEAD"]
    elif remote:
        args.append(remote)
        if branch:
            args.append(branch)
    if extra_args: args += extra_args
    ok, out = _run(*args, cwd=path, timeout=60)
    if not ok:
        _log_err(f"git push failed in {path}", detail=out)
    return ok, out or "Pushed"
