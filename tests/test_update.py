"""Update check and install, against throwaway git repositories (no network)."""

import subprocess

import pytest

from wordmark_domains import update as U


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main",
                    "-C", str(cwd), *args], check=True, capture_output=True, text=True)


@pytest.fixture
def repos(tmp_path, monkeypatch):
    """origin (bare, plays GitHub), dev (where new versions are made), install (the user's clone)."""
    origin, dev, inst = tmp_path / "origin.git", tmp_path / "dev", tmp_path / "install"
    git(tmp_path, "init", "--bare", str(origin))
    git(tmp_path, "clone", str(origin), str(dev))
    (dev / "README.md").write_text("v1\n")
    git(dev, "add", "README.md")
    git(dev, "commit", "-m", "v1")
    git(dev, "push", "origin", "HEAD:main")
    git(tmp_path, "clone", str(origin), str(inst))
    monkeypatch.setenv("WORDMARK_DOMAINS_REPO", str(inst))
    return dev, inst


def release(dev, text, msg):
    (dev / "README.md").write_text(text)
    git(dev, "commit", "-am", msg)
    git(dev, "push", "origin", "HEAD:main")


def test_up_to_date_then_update_available(repos):
    dev, inst = repos
    assert U.check(force=True)["status"] == "up_to_date"
    release(dev, "v2\n", "v2: better prices")
    info = U.check(force=True)
    assert info["status"] == "update_available" and info["behind"] == 1
    assert info["changes"][0].endswith("v2: better prices")


def test_fetch_happens_at_most_once_per_interval(repos):
    dev, inst = repos
    assert U.check()["fetched"] is True
    release(dev, "v2\n", "v2")
    assert U.check()["fetched"] is False                     # within 24 h: no fetch, old refs
    assert U.check(force=True)["status"] == "update_available"


def test_snooze_hides_this_version_but_not_the_next(repos):
    dev, inst = repos
    release(dev, "v2\n", "v2")
    U.check(force=True)
    assert U.snooze()["status"] == "snoozed"
    release(dev, "v3\n", "v3")
    assert U.check(force=True)["status"] == "update_available"


def test_apply_fast_forwards_and_refuses_local_changes(repos):
    dev, inst = repos
    release(dev, "v2\n", "v2")
    (inst / "README.md").write_text("my local edit\n")
    res = U.apply(reinstall=False)
    assert res["applied"] is False and "local changes" in res["message"]
    git(inst, "checkout", "--", "README.md")
    res = U.apply(reinstall=False)
    assert res["applied"] is True and res["status"] == "up_to_date"
    assert (inst / "README.md").read_text() == "v2\n"


def test_not_a_git_checkout(tmp_path, monkeypatch):
    monkeypatch.setenv("WORDMARK_DOMAINS_REPO", str(tmp_path / "nowhere"))
    assert U.check()["status"] == "not_git"


def test_unreachable_remote_never_raises(repos, tmp_path):
    dev, inst = repos
    git(inst, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    info = U.check(force=True)
    assert info["fetch_error"] and info["status"] in ("error", "up_to_date")
