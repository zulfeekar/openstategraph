"""The Release PR carries every file that states the version, and survives a
repository that forbids Actions to open pull requests.

0.4.1's release needed three things done by hand: the wheel re-measured, the
pages that quote it rewritten, and the pull request opened. `docs/openapi.json`
states the version too since 0.5.0.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / ".github" / "workflows"
REFUSED = "pull request create failed: GraphQL: GitHub Actions is not permitted to create or approve pull requests (createPullRequest)"


def script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def steps(workflow: str) -> list[dict[str, Any]]:
    document = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))
    (job,) = document["jobs"].values()
    return list(job["steps"])


class TestTheMeasurementReachesEveryPageThatQuotesIt:
    @pytest.fixture
    def measured(self) -> dict[str, Any]:
        data = json.loads((REPO / "docs" / "wheel-footprint.json").read_text())
        data["wheel"] = "openstategraph-9.9.9-py3-none-any.whl"
        data["total_bytes"] = 7_654_321
        data["browser_share_percent"] = 42
        data["groups"]["editor"].update(files=321, bytes=2_340_000)
        return data

    def test_the_page_block_is_replaced(self, measured: dict[str, Any]) -> None:
        module = script("measure_wheel_footprint")
        page = module.restate_block(module.PAGE.read_text(), measured)
        assert module.render(measured) in page
        assert page.count("wheel-footprint:begin") == 1
        assert module.restate_block(page, measured) == page

    def test_the_readme_sentence_is_replaced(self, measured: dict[str, Any]) -> None:
        module = script("measure_wheel_footprint")
        text = " ".join(module.restate_readme(module.README.read_text(), measured).split())
        assert "321 files, 2.3 MB of a 7.65 MB wheel" in text
        assert "42% of the download" in text

    def test_a_page_that_lost_its_block_is_refused(self, measured: dict[str, Any]) -> None:
        with pytest.raises(SystemExit):
            script("measure_wheel_footprint").restate_block("no block", measured)


def test_the_wheel_is_measured_after_everything_that_ships_in_it() -> None:
    commands = [" ".join(c) for c in script("prepare_release").artifact_commands("9.9.9")]
    order = [
        next(i for i, command in enumerate(commands) if part in command)
        for part in ("build_site.py", "npm run build", "-m build", "measure_wheel", "generate_openapi")
    ]
    assert order == sorted(order)
    assert "openstategraph-9.9.9-py3" in commands[order[3]]


def test_the_release_workflow_asks_for_the_artifacts() -> None:
    runs = " ".join(step.get("run", "") for step in steps("release-pr.yml"))
    assert "prepare_release.py \"$VERSION\" --artifacts" in runs
    assert "scripts/open_release_pr.sh" in runs


def test_the_wiki_job_does_nothing_without_its_key() -> None:
    guard, *rest = steps("openwiki-update.yml")
    assert "secrets.OPENWIKI_API_KEY" in guard["env"]["KEY"]
    assert rest and all(step.get("if") == "steps.key.outputs.ready == 'true'" for step in rest)


@pytest.mark.parametrize(("key", "ready"), [("", "false"), ("x", "true")])
def test_the_wiki_guard_reads_the_key(key: str, ready: str, tmp_path: Path) -> None:
    output = tmp_path / "out"
    env = {**os.environ, "KEY": key, "GITHUB_OUTPUT": str(output)}
    subprocess.run(["bash", "-e", "-c", steps("openwiki-update.yml")[0]["run"]], env=env, check=True)
    assert output.read_text() == f"ready={ready}\n"


class TestOpeningThePullRequest:
    @pytest.fixture
    def checkout(self, tmp_path: Path) -> Path:
        root = tmp_path / "checkout"
        (root / "scripts").mkdir(parents=True)
        for name in ("open_release_pr.sh", "changelog_section.py"):
            shutil.copy(REPO / "scripts" / name, root / "scripts" / name)
        (root / "CHANGELOG.md").write_text("# Changelog\n\n## 9.9.9 — 2026-01-01\n- **A change.**\n")
        git = ["git", "-C", str(root)]
        subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "origin")], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
        for setting in ("user.name=t", "user.email=t@example.com", "commit.gpgsign=false"):
            subprocess.run([*git, "config", *setting.split("=")], check=True)
        subprocess.run([*git, "remote", "add", "origin", str(tmp_path / "origin")], check=True)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "base"], check=True)
        (root / "prepared").write_text("9.9.9")
        return root

    def run(self, checkout: Path, *, create: str, existing: str = "") -> tuple[int, str, str]:
        """The script against a real git remote and a `gh` that answers as told."""
        tools = checkout.parent / "tools"
        tools.mkdir()
        gh = tools / "gh"
        gh.write_text(
            '#!/bin/sh\necho "$@" >> "$GH_LOG"\ncase "$2" in\n'
            f"  list) echo '{existing}' ;;\n  create) {create} ;;\nesac\n"
        )
        gh.chmod(0o755)
        log, summary = checkout.parent / "log", checkout.parent / "summary"
        summary.touch()
        done = subprocess.run(
            ["bash", str(checkout / "scripts" / "open_release_pr.sh"), "9.9.9"],
            env={
                **os.environ,
                "PATH": f"{tools}:{os.environ['PATH']}",
                "GH_LOG": str(log),
                "GITHUB_STEP_SUMMARY": str(summary),
                "GITHUB_REPOSITORY": "someone/project",
                "GITHUB_SERVER_URL": "https://github.com",
            },
            capture_output=True,
            text=True,
        )
        assert log.exists(), done.stderr
        return done.returncode, summary.read_text(), log.read_text()

    def test_a_refusal_ends_well_and_leaves_the_link(self, checkout: Path) -> None:
        code, summary, _ = self.run(checkout, create=f"echo '{REFUSED}' >&2; exit 1")
        assert code == 0
        assert "https://github.com/someone/project/compare/main...release/v9.9.9?expand=1" in summary
        assert "A change." in summary
        pushed = subprocess.run(
            ["git", "-C", str(checkout.parent / "origin"), "show", "release/v9.9.9:prepared"],
            capture_output=True, text=True, check=True,
        )
        assert pushed.stdout == "9.9.9"

    def test_any_other_failure_still_fails(self, checkout: Path) -> None:
        code, summary, _ = self.run(checkout, create="echo 'HTTP 502' >&2; exit 1")
        assert code != 0
        assert summary == ""

    def test_it_opens_one_when_it_may(self, checkout: Path) -> None:
        code, summary, log = self.run(checkout, create="echo https://example.com/pull/1")
        assert code == 0
        assert "Opened https://example.com/pull/1" in summary
        assert "--add-label release" in log

    def test_a_second_run_updates_the_open_one(self, checkout: Path) -> None:
        code, _, log = self.run(checkout, create="exit 1", existing="https://example.com/pull/1")
        assert code == 0
        assert "pr edit https://example.com/pull/1" in log
        assert "pr create" not in log
