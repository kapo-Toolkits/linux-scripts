"""Updating Linux Toolkit itself, against real git repositories in a temporary folder (no network, nothing installed)."""
import os
import shutil
import subprocess

import pytest

from linux_toolkit.core import runner
from linux_toolkit.core.errors import ToolkitError
from linux_toolkit.integrations import selfupdate

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")


def git(folder, *args):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def commit(folder, name, text, title):
    (folder / name).write_text(text)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", title)
    return git(folder, "rev-parse", "HEAD")


@pytest.fixture
def repos(tmp_path):
    """-> (the folder standing for GitHub, the user's clone of it)"""
    origin = tmp_path / "origin"
    (origin / "linux_toolkit").mkdir(parents=True)
    git(origin, "init", "-q", "-b", "main")
    (origin / "linux_toolkit" / "__init__.py").write_text("")
    commit(origin, "install.sh", '#!/usr/bin/env bash\necho "$@" > "$2/installed"\n', "first")
    git(tmp_path, "clone", "-q", str(origin), "clone")
    return origin, tmp_path / "clone"


def installed(tmp_path, source, commit_id=None, branch="main"):
    root = tmp_path / "prefix" / "lib" / "linux-toolkit" / "app"
    root.mkdir(parents=True, exist_ok=True)
    commit_id = git(source, "rev-parse", "HEAD") if commit_id is None else commit_id
    (root / "install-source").write_text(f"{source}\n{tmp_path / 'prefix'}\n{commit_id}\n{branch}\n")
    return selfupdate.running_copy(root)


def check(copy):
    return selfupdate.check(copy, trusted=lambda url: True)


def code(function):
    with pytest.raises(ToolkitError) as caught:
        function()
    return caught.value.code


def test_only_the_projects_own_repository_is_trusted():
    assert selfupdate.official("https://github.com/kapo-Toolkits/linux-scripts.git")
    assert selfupdate.official("git@github.com:kapo-Toolkits/linux-scripts")
    for url in ("https://github.com/someone/linux-scripts.git", "https://github.com.evil.example/kapo-Toolkits/linux-scripts",
                "https://github.com/kapo-Toolkits/linux-scripts-fork", "/tmp/x", ""):
        assert not selfupdate.official(url)


def test_another_repository_is_refused_before_anything_is_fetched(repos, tmp_path):
    assert code(lambda: selfupdate.check(installed(tmp_path, repos[1]))) == "update_foreign_remote"


def test_nothing_new(repos, tmp_path):
    status = check(installed(tmp_path, repos[1]))
    assert (status.state, status.pull, status.count) == ("current", False, 0)
    assert code(lambda: selfupdate.plan(status)) == "update_nothing"


def test_new_version_is_shown_without_changing_files_then_installed(repos, tmp_path):
    origin, clone = repos
    copy = installed(tmp_path, clone)
    before = git(clone, "rev-parse", "HEAD")
    new = commit(origin, "news.txt", "x", "second: something new")
    status = check(copy)
    assert (status.state, status.pull, status.count, status.target) == ("available", True, 1, new)
    assert status.commits[0][1] == "second: something new"
    assert git(clone, "rev-parse", "HEAD") == before and not (clone / "news.txt").exists()
    commit(origin, "later.txt", "y", "third, published after the look")
    plan = selfupdate.plan(status)
    assert not plan.privileged and [s.argv[0] for s in plan.steps] == ["git", "bash"]
    assert "second: something new" in plan.details["changes"]
    result = runner.execute(plan)
    assert result.ok, result.tail
    assert git(clone, "rev-parse", "HEAD") == new                      # exactly what was shown, not what came later
    assert (tmp_path / "prefix" / "installed").read_text().split() == ["--prefix", str(tmp_path / "prefix"), "linux-toolkit"]


def test_folder_already_ahead_of_the_running_copy_only_installs(repos, tmp_path):
    origin, clone = repos
    copy = installed(tmp_path, clone)
    commit(origin, "news.txt", "x", "second")
    git(clone, "pull", "-q", "--ff-only")
    status = check(copy)
    assert (status.state, status.pull, status.count) == ("reinstall", False, 1)
    assert [s.argv[0] for s in selfupdate.plan(status).steps] == ["bash"]


def test_unknown_running_version(repos, tmp_path):
    assert check(installed(tmp_path, repos[1], commit_id="")).state == "unknown"


def test_users_own_changes_and_commits_are_left_alone(repos, tmp_path):
    origin, clone = repos
    copy = installed(tmp_path, clone)
    (clone / "install.sh").write_text("# mine\n")
    assert check(copy).changed == ("install.sh",)                      # nothing to download: only mentioned
    commit(origin, "news.txt", "x", "second")
    assert code(lambda: check(copy)) == "update_dirty"
    commit(clone, "mine.txt", "m", "my own commit")
    assert code(lambda: check(copy)) == "update_diverged"
    assert (clone / "install.sh").read_text() == "# mine\n"


def test_switched_branch_detached_head_and_missing_folder(repos, tmp_path):
    clone = repos[1]
    copy = installed(tmp_path, clone)
    git(clone, "switch", "-q", "-c", "other")
    assert code(lambda: check(copy)) == "update_other_branch"
    git(clone, "switch", "-q", "--detach")
    assert code(lambda: check(copy)) == "update_no_branch"
    shutil.rmtree(clone)
    assert code(lambda: check(copy)) == "update_source_gone"


def test_unreachable_repository(repos, tmp_path):
    origin, clone = repos
    copy = installed(tmp_path, clone)
    shutil.rmtree(origin)
    assert code(lambda: check(copy)) == "update_fetch"


def test_where_only_an_administrator_may_write_the_command_is_given(repos, tmp_path):
    origin, clone = repos
    copy = installed(tmp_path, clone)
    new = commit(origin, "news.txt", "x", "second")
    status = check(copy)
    with pytest.raises(ToolkitError) as caught:
        selfupdate.plan(status, writable=lambda path: False)
    assert caught.value.code == "update_not_writable"
    assert f"merge --ff-only {new}" in caught.value.params["command"] and "install.sh --prefix" in caught.value.params["command"]


def test_copies_that_cannot_say_where_they_came_from(tmp_path):
    assert code(lambda: selfupdate.running_copy(tmp_path)) == "update_no_source"
    (tmp_path / "install-source").write_text("relative\nalso\n\n\n")
    assert code(lambda: selfupdate.running_copy(tmp_path)) == "update_no_source"


def test_running_straight_from_a_checkout(repos):
    origin, clone = repos
    copy = selfupdate.running_copy(clone)
    assert copy.kind == "checkout" and check(copy).state == "current"
    commit(origin, "news.txt", "x", "second")
    assert [s.argv[0] for s in selfupdate.plan(check(copy)).steps] == ["git"]
    assert selfupdate.restart_command(copy)[1].endswith("scripts/run-v2.py")
