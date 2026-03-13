"""
plugins_builtin/git_manager/git_core.py

GitPython-based git operations layer.
All functions return plain dataclasses — no git objects leak out.
Falls back gracefully if gitpython is not installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


# ── GitPython availability guard ──────────────────────────────────────────────

def _has_gitpython() -> bool:
    try:
        import git  # noqa: F401
        return True
    except ImportError:
        return False


GIT_AVAILABLE = _has_gitpython()
# Keep old name as alias so plugin.py / tui reference both work
PYGIT2_AVAILABLE = GIT_AVAILABLE


# ── Data shapes (unchanged interface) ────────────────────────────────────────

@dataclass
class RepoStatus:
    path: str
    is_repo: bool
    branch: str = "—"
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    staged: list[str]    = field(default_factory=list)
    unstaged: list[str]  = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)
    last_commit_hash: str   = ""
    last_commit_msg: str    = ""
    last_commit_author: str = ""
    last_commit_time: str   = ""
    stash_count: int = 0
    tag: str = ""
    remotes: list[str] = field(default_factory=list)
    error: str = ""

    @property
    def is_clean(self) -> bool:
        return not (self.staged or self.unstaged or self.untracked)

    @property
    def change_count(self) -> int:
        return len(self.staged) + len(self.unstaged) + len(self.untracked)

    @property
    def status_label(self) -> str:
        if not self.is_repo:
            return "not a repo"
        if self.is_clean:
            return "clean"
        parts = []
        if self.staged:    parts.append(f"{len(self.staged)}S")
        if self.unstaged:  parts.append(f"{len(self.unstaged)}M")
        if self.untracked: parts.append(f"{len(self.untracked)}?")
        return " ".join(parts)


@dataclass
class CommitInfo:
    hash: str
    short_hash: str
    message: str
    author: str
    author_email: str
    time: str
    parents: list[str] = field(default_factory=list)


@dataclass
class BranchInfo:
    name: str
    is_head: bool
    upstream: str
    ahead: int
    behind: int
    last_commit: str


@dataclass
class DiffStat:
    path: str
    status: str       # A, M, D, R, U
    insertions: int
    deletions: int


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_time(ts) -> str:
    """Format a git commit datetime object or unix timestamp."""
    try:
        if isinstance(ts, datetime):
            return ts.strftime("%Y-%m-%d %H:%M")
        return datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(ts)


def _open_repo(path: str):
    """Open a GitPython Repo, searching upwards. Returns None if not a repo."""
    import git
    try:
        return git.Repo(path, search_parent_directories=True)
    except (git.InvalidGitRepositoryError, git.NoSuchPathError):
        return None


def _need_git(fn_name: str) -> tuple[bool, str]:
    if not GIT_AVAILABLE:
        return False, "gitpython not installed — run: pip install gitpython"
    return True, ""


# ── Public API ────────────────────────────────────────────────────────────────

def repo_status(path: str) -> RepoStatus:
    """Return full status of a repository."""
    ok, err = _need_git("repo_status")
    if not ok:
        return RepoStatus(path=path, is_repo=False, error=err)

    import git

    repo = _open_repo(path)
    if repo is None:
        return RepoStatus(path=path, is_repo=False)

    st = RepoStatus(path=path, is_repo=True)

    # ── Branch ──────────────────────────────────────────────────────────
    try:
        if repo.head.is_detached:
            st.branch = f"DETACHED@{repo.head.commit.hexsha[:7]}"
        else:
            st.branch = repo.active_branch.name
    except Exception:
        st.branch = "unknown"

    # ── Upstream / ahead-behind ──────────────────────────────────────────
    try:
        tracking = repo.active_branch.tracking_branch()
        if tracking:
            st.upstream = tracking.name
            commits_ahead  = list(repo.iter_commits(f"{tracking}..HEAD"))
            commits_behind = list(repo.iter_commits(f"HEAD..{tracking}"))
            st.ahead  = len(commits_ahead)
            st.behind = len(commits_behind)
    except Exception:
        pass

    # ── Working tree status ──────────────────────────────────────────────
    try:
        # Staged (index vs HEAD)
        if repo.head.is_valid():
            for diff in repo.index.diff("HEAD"):
                label = {
                    "A": "added", "D": "deleted",
                    "M": "modified", "R": "renamed",
                }.get(diff.change_type, diff.change_type)
                st.staged.append(f"{diff.b_path or diff.a_path}  [{label}]")
        else:
            # New repo with staged files (no HEAD yet)
            for entry in repo.index.entries:
                st.staged.append(f"{entry[0]}  [added]")

        # Unstaged (worktree vs index)
        for diff in repo.index.diff(None):
            label = {
                "A": "added", "D": "deleted",
                "M": "modified", "R": "renamed",
            }.get(diff.change_type, diff.change_type)
            st.unstaged.append(f"{diff.b_path or diff.a_path}  [{label}]")

        # Untracked
        st.untracked = [f"{f}  [untracked]" for f in repo.untracked_files]

    except Exception as e:
        st.error = str(e)

    # ── Last commit ──────────────────────────────────────────────────────
    try:
        if repo.head.is_valid():
            c = repo.head.commit
            st.last_commit_hash   = c.hexsha[:7]
            st.last_commit_msg    = c.message.split("\n")[0][:72]
            st.last_commit_author = c.author.name
            st.last_commit_time   = _fmt_time(c.authored_datetime)
    except Exception:
        pass

    # ── Stash count ──────────────────────────────────────────────────────
    try:
        stash_ref = repo.git.stash("list")
        st.stash_count = len([l for l in stash_ref.splitlines() if l.strip()])
    except Exception:
        pass

    # ── Remotes ──────────────────────────────────────────────────────────
    try:
        st.remotes = [r.name for r in repo.remotes]
    except Exception:
        pass

    # ── Nearest tag ──────────────────────────────────────────────────────
    try:
        tag = repo.git.describe("--tags", "--abbrev=0")
        st.tag = tag.strip()
    except Exception:
        pass

    return st


def commit_log(path: str, limit: int = 20) -> list[CommitInfo]:
    """Return recent commits."""
    ok, _ = _need_git("commit_log")
    if not ok:
        return []

    repo = _open_repo(path)
    if repo is None:
        return []

    commits = []
    try:
        for c in repo.iter_commits(max_count=limit):
            commits.append(CommitInfo(
                hash=c.hexsha,
                short_hash=c.hexsha[:7],
                message=c.message.split("\n")[0][:80],
                author=c.author.name,
                author_email=c.author.email,
                time=_fmt_time(c.authored_datetime),
                parents=[p.hexsha[:7] for p in c.parents],
            ))
    except Exception:
        pass
    return commits


def list_branches(path: str) -> list[BranchInfo]:
    """Return all local branches."""
    ok, _ = _need_git("list_branches")
    if not ok:
        return []

    repo = _open_repo(path)
    if repo is None:
        return []

    branches = []
    try:
        head_name = "" if repo.head.is_detached else repo.active_branch.name
    except Exception:
        head_name = ""

    try:
        for b in repo.branches:
            is_head  = (b.name == head_name)
            upstream = ""
            ahead = behind = 0
            try:
                tracking = b.tracking_branch()
                if tracking:
                    upstream = tracking.name
                    ahead  = len(list(repo.iter_commits(f"{tracking}..{b.name}")))
                    behind = len(list(repo.iter_commits(f"{b.name}..{tracking}")))
            except Exception:
                pass
            last_msg = ""
            try:
                last_msg = b.commit.message.split("\n")[0][:50]
            except Exception:
                pass
            branches.append(BranchInfo(
                name=b.name, is_head=is_head,
                upstream=upstream, ahead=ahead, behind=behind,
                last_commit=last_msg,
            ))
    except Exception:
        pass
    return branches


def diff_stat(path: str) -> list[DiffStat]:
    """Return diff stats for staged changes vs HEAD."""
    ok, _ = _need_git("diff_stat")
    if not ok:
        return []

    repo = _open_repo(path)
    if repo is None:
        return []

    stats = []
    try:
        base = "HEAD" if repo.head.is_valid() else repo.tree()
        diffs = repo.index.diff(base if isinstance(base, str) else None,
                                stat=True) if isinstance(base, str) \
            else repo.index.diff(None, stat=True)

        # Use GitPython's diff with HEAD
        if repo.head.is_valid():
            for d in repo.index.diff("HEAD"):
                try:
                    ins = getattr(d, "diff", b"").count(b"\n+") if hasattr(d, "diff") else 0
                    dls = getattr(d, "diff", b"").count(b"\n-") if hasattr(d, "diff") else 0
                except Exception:
                    ins = dls = 0
                stats.append(DiffStat(
                    path=d.b_path or d.a_path,
                    status=d.change_type or "M",
                    insertions=ins,
                    deletions=dls,
                ))
    except Exception:
        pass
    return stats


# ── Git operations ────────────────────────────────────────────────────────────

def git_init(path: str) -> tuple[bool, str]:
    ok, err = _need_git("git_init")
    if not ok:
        return False, err
    import git
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        git.Repo.init(path)
        return True, f"Initialised git repository in {path}"
    except Exception as e:
        return False, str(e)


def git_stage(path: str, files: list[str] | None = None) -> tuple[bool, str]:
    ok, err = _need_git("git_stage")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        if files:
            repo.index.add(files)
            return True, f"Staged {len(files)} file(s)"
        else:
            # Stage all tracked modifications + deletions
            repo.git.add("-A")
            return True, "Staged all changes"
    except Exception as e:
        return False, str(e)


def git_unstage(path: str, files: list[str] | None = None) -> tuple[bool, str]:
    ok, err = _need_git("git_unstage")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        if files:
            repo.index.reset(paths=files)
            return True, f"Unstaged {len(files)} file(s)"
        else:
            if repo.head.is_valid():
                repo.index.reset()
            return True, "Unstaged all files"
    except Exception as e:
        return False, str(e)


def git_commit(path: str, message: str, author_name: str = "",
               author_email: str = "") -> tuple[bool, str]:
    ok, err = _need_git("git_commit")
    if not ok:
        return False, err

    import git

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        kwargs: dict = {}
        if author_name or author_email:
            name  = author_name  or "Shevam"
            email = author_email or "shevam@local"
            kwargs["author"]    = git.Actor(name, email)
            kwargs["committer"] = git.Actor(name, email)
        commit = repo.index.commit(message, **kwargs)
        return True, f"Committed {commit.hexsha[:7]}  {message[:60]}"
    except Exception as e:
        return False, str(e)


def git_branch_create(path: str, name: str, from_ref: str = "HEAD") -> tuple[bool, str]:
    ok, err = _need_git("git_branch_create")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        base = repo.commit(from_ref) if from_ref != "HEAD" else repo.head.commit
        repo.create_head(name, base)
        return True, f"Branch '{name}' created"
    except Exception as e:
        return False, str(e)


def git_checkout(path: str, branch: str) -> tuple[bool, str]:
    ok, err = _need_git("git_checkout")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        repo.git.checkout(branch)
        return True, f"Switched to branch '{branch}'"
    except Exception as e:
        return False, str(e)


def git_stash(path: str, message: str = "") -> tuple[bool, str]:
    ok, err = _need_git("git_stash")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        if message:
            repo.git.stash("push", "-m", message)
        else:
            repo.git.stash("push")
        return True, "Stashed changes"
    except Exception as e:
        return False, str(e)


def git_stash_pop(path: str) -> tuple[bool, str]:
    ok, err = _need_git("git_stash_pop")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        repo.git.stash("pop")
        return True, "Stash popped"
    except Exception as e:
        return False, str(e)


def git_tag(path: str, name: str, message: str = "") -> tuple[bool, str]:
    ok, err = _need_git("git_tag")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        if message:
            repo.create_tag(name, message=message)
        else:
            repo.create_tag(name)
        return True, f"Tag '{name}' created"
    except Exception as e:
        return False, str(e)


def git_revert(path: str, commit_hash: str) -> tuple[bool, str]:
    ok, err = _need_git("git_revert")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        repo.git.revert(commit_hash, "--no-edit")
        return True, f"Reverted commit {commit_hash[:7]}"
    except Exception as e:
        return False, str(e)


def git_reset(path: str, commit_hash: str, mode: str = "mixed") -> tuple[bool, str]:
    ok, err = _need_git("git_reset")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        if mode == "soft":
            repo.git.reset("--soft", commit_hash)
        elif mode == "hard":
            repo.git.reset("--hard", commit_hash)
        else:
            repo.git.reset("--mixed", commit_hash)
        return True, f"Reset to {commit_hash[:7]} ({mode})"
    except Exception as e:
        return False, str(e)


def git_discard(path: str, files: list[str] | None = None) -> tuple[bool, str]:
    ok, err = _need_git("git_discard")
    if not ok:
        return False, err

    repo = _open_repo(path)
    if repo is None:
        return False, "not a git repository"
    try:
        if files:
            repo.git.checkout("--", *files)
            return True, f"Discarded changes in {len(files)} file(s)"
        else:
            repo.git.checkout("--", ".")
            return True, "Discarded all working tree changes"
    except Exception as e:
        return False, str(e)
