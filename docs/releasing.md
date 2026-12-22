# Releasing

How a change becomes a version on PyPI, who decides, and what to do when it
goes wrong. Maintainers only — contributors want
[`CONTRIBUTING.md`](../CONTRIBUTING.md).

The design goal is one sentence: **everything up to the irreversible step is
automatic and repeatable; the irreversible step waits for a human who has
already seen it work.**

> **The second half is not in force today.** The `pypi` environment has no
> required reviewer (checked 2026-12-21), so nothing waits between the
> rehearsal and PyPI. **Merging the release pull request publishes.** Review it
> as if it were the publish button, or [add the
> reviewer](#1-the-pypi-environment--where-the-human-gate-goes) first.

---

## The train

```
 contributor  ──▶  pull request  ──▶  CI (ci.yml)  ──▶  merge to main
                                       every check, no secrets,
                                       identical for forks

 maintainer   ──▶  Actions ▸ "Release PR" ▸ version: 0.3.0     (release-pr.yml)
                        │
                        ▼
                   PR "chore: release v0.3.0"
                   version, CHANGELOG date, documented pins,
                   measured wheel size, docs/openapi.json
                        │
                   ┌────┴────┐  the last human decision, until the
                   │  MERGE  │  pypi environment has a reviewer
                   └────┬────┘
                        ▼
 main  ──▶  detect  ──▶  tag v0.3.0  ──▶  build  ──▶  TestPyPI   (release.yml)
            (is this a       (annotated,     (wheel +      (upload,
             prepared         from the       sdist +       --skip-existing)
             release?)        merge commit)  clean-venv
                                             proof)
                        │
                        ▼
                   REHEARSAL — install openstategraph==0.3.0 FROM TestPyPI
                   into an empty venv outside any checkout, and drive it
                        │
                   ┌────┴──────────┐
                   │ environment:  │  waits for a person only if a
                   │     pypi      │  required reviewer is set; none is
                   └────┬──────────┘
                        ▼
                     PyPI  ──▶  GitHub Release (notes from CHANGELOG.md)
```

A pre-release version (`0.3.0rc1`, `a1`, `b1`) stops after the rehearsal: the
`pypi` job's condition reads the version, so the decision lives in the thing
being released rather than in whoever clicked the button.

---

## Where the version lives

| File | Is it the version? | Who edits it |
| --- | --- | --- |
| `backend/pyproject.toml` | **Yes. The only literal.** | `scripts/prepare_release.py`, via the Release PR |
| `openstategraph.__version__` | Derived — `importlib.metadata` reads the installed distribution | nobody |
| `CHANGELOG.md` heading | The same version, and the release notes | a human writes the body; the script dates the heading |
| `package.json` | **Not the source, but kept level with it.** The editor is `"private": true` and is published to no registry, so its `version` describes nothing anyone can install — but `test_one_product_one_version.py` requires its `major.minor.patch` to equal the wheel's, because a number no process reads is a number that drifts and leaves the next reader with two answers. | `scripts/prepare_release.py`, since 0.4.0. This row said **nobody** until then, and that was never true: the gate meant somebody had to edit it by hand at every release or the release commit went red — which is how it was found |

Two literals of the same number is how `text2sql` ended up shipping
`pyproject` 0.4.0 against `__version__` 0.3.0
([`decisions/sdk-practice.md`](decisions/sdk-practice.md) §2). One literal, one
derivation, no reconciliation job.

---

## Cutting a release

1. **Write the notes first.** `CHANGELOG.md` gains a `## X.Y.Z — unreleased`
   section as the work lands; entries go under it in the same pull request as
   the change. Nothing below invents prose.
2. **Actions ▸ Release PR ▸ Run workflow**, version `0.3.0`. It refuses a
   version that is already tagged, already dated, or has an empty section.
   The job builds the editor and the wheel at the new version, writes the
   measured size and `docs/openapi.json`, and opens the pull request. If the
   repository forbids that last step, the job still succeeds and its summary
   has the link to open it yourself.
3. **Review the release PR.** Every edit is derived: the version, the changelog
   date, the documented pins, the wheel size and the API snapshot. Read the
   notes the way a stranger will read them. **Go through the checklist below
   now**, because nothing asks again.
4. **Merge it.** This starts `release.yml`, which goes on to PyPI by itself when
   the rehearsal passes.
5. **Watch the rehearsal.** To stop a release, cancel the run before the `pypi`
   job starts.
6. **Approve the `pypi` environment**, if you have given it a reviewer.
7. **Done.** The GitHub Release appears with the changelog section as its body
   and the wheel + sdist attached.

To rehearse without releasing, prepare `0.3.0rc1`: the train runs end to end,
uploads to TestPyPI, rehearses, and stops.

To prepare a release without Actions, run the same script in a checkout that has
`node_modules`, the `build` package and `backend[all,dev]`, on Python 3.11:

```bash
python3 scripts/prepare_release.py 0.3.0 --artifacts
```

### A release candidate reaches PyPI by hand, and only by hand

The `pypi` job's condition reads the version and skips a pre-release, which is
the design above working: the train's irreversible step is reserved for a final
release, and a candidate is meant to stop at the rehearsal.

That leaves a real gap, and `0.3.0rc18` is the first version to close it. A
candidate nobody can install from PyPI is a candidate no stranger tries, and
the whole reason for cutting one is to be tried. So a **release candidate is
published by hand**, from a maintainer's machine, and a **final release goes
through the train**. There is no third path, and the train is not to be edited
to publish pre-releases — the condition that stops it is the gate.

By hand means exactly this, after CI is green on the release commit:

```bash
python3 -m build backend
python3 -m twine upload --repository testpypi --skip-existing backend/dist/openstategraph-<version>*
python3 -m twine upload --skip-existing backend/dist/openstategraph-<version>*
```

TestPyPI first, always — same artefact, cheaper index to be wrong on. Then
verify the name resolves (`https://pypi.org/pypi/openstategraph/json`) and
install it into an isolated `UV_TOOL_DIR` before believing the documentation.

### The TestPyPI install command, which is a rehearsal instruction only

This is the form the rehearsal uses, and **the only place in the tree that
should still carry it**. The onramp pages install from PyPI with no index
flags; a reader sent to TestPyPI reaches an index carrying older builds than
the one the page is about.

```bash
uv tool install \
  --index-url https://test.pypi.org/simple/ \
  --extra-index-url https://pypi.org/simple/ \
  --index-strategy unsafe-best-match \
  "openstategraph[server,ollama]==0.4.1"
```

Each flag fails differently, and two of them fail silently:

- `--index-url` points at the rehearsal index, which is the only index that has
  the build a rehearsal is about.
- `--extra-index-url` is **mandatory**: TestPyPI carries no `pydantic` 2.x, and
  pip blames the dependency rather than the missing index, so a reader's
  obvious conclusion is that this package depends on a version that does not
  exist. `backend/tests/test_the_testpypi_command_names_both_indexes.py` fails
  on any page in the tree that drops it.
- `--index-strategy unsafe-best-match` is `uv`'s alone — pip has no such flag —
  and without it `uv` will not take a package from one index and its
  dependencies from another.

The exact version is a separate matter and outlives all three: pip and `uv`
exclude pre-releases from an unpinned requirement, so a candidate is named in
full wherever it appears, including on PyPI. That is why the README's line
still carries `==` while carrying no flags.

### What the rehearsal actually proves

`scripts/clean_install_proof.sh` is the whole rehearsal, and it runs twice per
release — once on the wheel this repository built, once on the wheel the index
served. It answers two different questions, and it is worth knowing which is
which before trusting a green run.

The index-mode run is racing the index: a version can be genuinely uploaded
and still be reported as nonexistent for a short while afterwards, from two
independent causes — the index itself has not finished propagating, or `pip`
is reading a locally cached copy of the simple-index page fetched before the
upload (launch-readiness 37; the same trap the README's TestPyPI paragraph
warns a human about with `--no-cache-dir`). Both `pip download` and the two
subsequent `pip install` calls (`[ollama]`, `[server]`) go through
`scripts/lib/pip_retry.sh`'s `pip_retry`, which polls up to `OSG_INDEX_RETRIES`
times (default 10, `OSG_INDEX_RETRY_DELAY` seconds apart, default 15) and
passes `--no-cache-dir` on every index-mode call. A version that never
actually appears still fails the job once the ceiling is reached — this is a
bounded wait, not a "skip if missing."

**Packaging and wiring.** The wheel carries its package data — the editor
bundle, `compile/port_specs.json`, every template, the examples including
`sql-qa`'s database. Installed outside any checkout with `PYTHONPATH` empty,
the templates scaffold, the examples copy with their mounts, `validate` and
`graph` and `serve` work, paths resolve to the *project* rather than into
`site-packages`, the runtime executes a compiled graph, and the editor, the
customer chat and the API all answer under one origin.

**Behaviour** (providers-and-credentials 05). Compiling and answering is not
the same as answering *correctly*, and a green pytest run is silent about the
difference: `pytest.ini` puts a workflow's `tools/` on `sys.path` in the
checkout, so bindings resolve in-tree for a reason an adopter does not have.
Six assertions, none of which needs a credential — *absent* and *wrong* are
testable with no vendor account, and only *valid* is not:

| Guarantee | Where it would break |
| --- | --- |
| Every name in `backend/tests/public_api.txt` imports from the installed package | a public symbol that exists in the source tree and is not shipped (build mode only) |
| A package that arrived without its `tools/` fails `validate` with exit 1, naming the unbound types and the fix | a copied or exported document, which is the normal way one travels |
| User-scoped memory refuses a run the server identified nobody for, and writes nothing | the shared-`anonymous` merge, where two strangers read each other's remembered facts |
| `POST /api/runs` with `user_email` is a 422 | a client naming the person whose memory namespace it wants |
| A missing provider key is a 200 carrying the variable to set, never a 500 and never a blank answer | the first thing a new adopter hits |
| `GET /api/workflows/{slug}` round-trips into `PUT` unchanged | fetch, edit, put back — the first script a customer writes |

The proof's server is started with every provider credential unset, so the
credential assertion cannot pass by quietly calling a real vendor on a
developer's machine. On this hardware the whole script takes about **37
seconds** with the editor bundle already built, and several minutes when it has
to run `npm ci && npm run build` first.

The six credential-free assertions above cover the wheel's own server. For a
QA who wants the same six cases run directly against `build_chat_model` — one
call per case, no server, no wheel build — `scripts/nine_provider_cases.py`
runs the three *absent* cases with no network at all, and the three *wrong*
cases behind an explicit `--live` flag (one cheap, expected-401 call per
vendor). It also documents how to run the three *valid* cases by hand, with a
real key, for whichever one provider you own an account with
(providers-and-credentials 03).

**Still not covered**, so that nobody reads the table as exhaustive: the
CLI-and-library half of `RunResult`'s failure/report split (a legally-empty run
must exit 0), `openstategraph validate`'s exit 1 on a mount cycle, a saved
`settings.recursionLimit` reaching the graph, and `ThreadSummary.failed` on the
wire. Each needs either a run that produces a thread or a fixture the proof
does not yet scaffold — `providers-and-credentials/06`.

### What to check before the publish

This is a check before the merge today, and before *Approve* once the environment
has a reviewer. The items about the rehearsal and the tag can only be read after
the merge, while the run is still going. It exists because a version number, once used on PyPI, is burned — a
yank hides a file, it does not free the number. So the question at the gate is
not "is this good?" but **"is this the thing that was tested?"**

- [ ] **The rehearsal job is green**, and its summary names the version you
      intend to publish. It installed from an index, not from a file we built —
      that is what makes it a rehearsal and not a re-run of the build.
- [ ] **The tag `v0.3.0` points at the merge commit of the release PR**, and
      nothing has been pushed to main since that you expected to be in it.
- [ ] **The changelog diff is the one you reviewed** — `git show v0.3.0 -- CHANGELOG.md`.
      Breaking changes are called out in prose, not implied by a version bump.
- [ ] **`docs/stability.md` still tells the truth** if any Tier 1 symbol moved.
- [ ] **No `PLACEHOLDER` remains** in what a stranger will see:
      `grep -rn PLACEHOLDER backend/pyproject.toml site/index.html .github/CODEOWNERS`
      (`.github/` is held to this by `backend/tests/test_the_code_owner_is_a_person.py`
      as well, so a placeholder coming back there is a red test rather than an
      unrun grep — stable-beta-public/33).
- [ ] Optional but cheap: install the TestPyPI build yourself and use it for
      thirty seconds. The command is in the job summary.

---

## One-time setup, by hand

None of this can be configured from a workflow file.

### 1. The `pypi` environment — where the human gate goes

**The environment exists and has no protection rule** (checked 2026-12-21). So
the publish job waits for nobody, and any branch may deploy to it. To make it a
gate: Settings ▸ Environments ▸ `pypi`.

- **Required reviewers**: the maintainer(s).
- **Deployment branches**: `main` only.
- Description worth pasting in: *"Approving publishes to PyPI. A version number
  cannot be reused. Check the rehearsal job's summary first — docs/releasing.md."*

### 2. Secrets

| Secret | Where | Needed by |
| --- | --- | --- |
| `TEST_PYPI_API_TOKEN` | test.pypi.org ▸ API tokens | `release.yml` ▸ `testpypi` |
| `PYPI_API_TOKEN` | pypi.org ▸ API tokens, project-scoped once the project exists | `release.yml` ▸ `pypi` |

Neither is reachable from a fork: `release.yml` does not run on `pull_request`
at all, and `ci.yml` references no secret anywhere. Scope the PyPI token to the
`openstategraph` project as soon as the first release creates it — the initial
upload needs an account-wide token, and it should be replaced immediately
after.

The successor is **PyPI Trusted Publishing (OIDC)**, which deletes both tokens.
Nothing blocks it now that the project is on PyPI; it has not been set up
(`decisions/sdk-practice.md` recommendation 6).

### 3. Branch protection — the required status checks

Settings ▸ Branches ▸ protect `main` ▸ *Require status checks to pass*. **Add
one check:**

```
ci-success
```

That job (`ci.yml`) fails unless every other job succeeded or legitimately
skipped, so adding a job to its `needs:` list is how a new check becomes
mandatory — no second place to update, and no re-listing when a job is renamed
or gains a matrix.

**If you would rather see them individually, read the names out of `ci.yml`
rather than out of this page**: `ci-success`'s own `needs:` list is what
actually decides whether the merge button unlocks, so it is the only list that
cannot be short.

```bash
sed -n '/^  ci-success:/,/runs-on/p' .github/workflows/ci.yml | grep needs:
```

Two warnings for anyone who does. **`backend` is a matrix job, and that changes
the name you must type** — GitHub reports one check per leg, `backend (3.11)`
and `backend (3.13)`, so requiring plain `backend` matches nothing and protects
less than you think. And **a hand-copied list goes short in silence**: this
page used to print one, and it was missing `gallery-diagrams-check` — a job in
`ci-success`'s `needs:` — so a maintainer following it protected strictly less
than `ci-success` does, which is the exact failure mode this section warns
about two paragraphs earlier (`docs-and-gaps/28`). Which is the argument for
requiring `ci-success` alone.

Also switch on: *Require a pull request before merging* (1 approval),
*Require review from Code Owners*, *Dismiss stale approvals*, and *Require
branches to be up to date*. Do **not** allow force pushes — the release train
tags commits on main and a rewritten history orphans a published tag.

`docs-freshness` runs on pull requests **and** on pushes to `main` — it was
`if: pull_request` until `df8ce54`, which in a repository that pushes straight
to `main` meant a gate nobody had. On a push it compares `github.event.before`
to `github.sha`, and where there is no range to compare (a first push, or a
force-pushed parent this clone no longer has) it exits 0 with a message rather
than failing.

### 4. `CODEOWNERS`

`.github/CODEOWNERS` named `@PLACEHOLDER` until stable-beta-public/33, because
the checkout had no remote and the handle was not a fact. It has one now
(`gh repo view --json owner --jq .owner.login`), the file names it, and
`backend/tests/test_the_code_owner_is_a_person.py` fails if a placeholder
returns. An unresolvable owner is silently ignored — and, with *Require review
from Code Owners* enabled, blocks every pull request with a rule that requests
nobody; that is why this is a test and not a checklist line.

### 5. Labels

`.github/labeler.yml` applies `frontend` `backend` `workflows` `docs` `ci`
`e2e`; the Release PR applies `release`. Create them once:

```bash
for l in frontend backend workflows docs ci e2e release; do
  gh label create "$l" --force
done
```

---

## When it goes wrong

### The rehearsal failed

Nothing was published to PyPI; that is the entire point of the job. The tag,
however, exists — the train tags before it builds, so the artefact always
corresponds to a named commit.

Fix the defect on main, then release the **next** patch version (`0.3.1`).
`0.3.0` is spent on TestPyPI and its tag stays as a record. If you would rather
reuse the number and the tag is only minutes old and nobody has fetched it:

```bash
git tag -d v0.3.0
git push origin :refs/tags/v0.3.0        # delete the remote tag
# fix, merge, then: Actions ▸ Release ▸ Run workflow (resume: false)
```

Deleting a tag anyone may already have fetched is not worth the saved digit.
Prefer the patch bump.

### The rehearsal passed, a later job failed (PyPI upload, GitHub Release)

Re-run the train without re-tagging:

**Actions ▸ Release ▸ Run workflow ▸ `resume: true`.** That skips the tag job
and the freshness tests, rebuilds, re-uploads to TestPyPI (`--skip-existing`
makes that a no-op), rehearses again, and goes on to the `pypi` job as before.

### The version is already on PyPI

You cannot overwrite it, and deleting a release does not free the number.
The `pypi` job checks this before uploading and fails loudly rather than
letting twine produce a 400.

If the published version is broken:

```bash
# 1. Yank it — installs stop resolving to it, existing pins keep working.
pip install --upgrade twine        # or use the PyPI web UI: Manage ▸ Yank
gh release edit v0.3.0 --title "v0.3.0 (yanked)" 2>/dev/null || true

# 2. Ship the fix as a patch. There is no other move.
#    - fix on main, with a test that fails without it
#    - add "## 0.3.1 — unreleased" to CHANGELOG.md, saying what 0.3.0 broke
#    - Actions ▸ Release PR ▸ 0.3.1
```

Yanking is done from the PyPI web UI (Manage project ▸ Releases ▸ Options ▸
Yank) or with `twine`'s API; there is no `gh` command for it. **Never delete**
a PyPI release — yanking leaves existing pins working, deletion breaks them and
still does not let you reuse the number.

### A tag was pushed by mistake

It publishes nothing. `release.yml` has no tag trigger: the train is started by
a commit on main whose pyproject version is untagged and whose changelog
section is dated. A stray `v9.9.9` is inert.

Remove it anyway, so `git describe` and the release list stay honest:

```bash
git tag -d v9.9.9
git push origin :refs/tags/v9.9.9
```

The reverse failure — the version you want is already tagged, so `detect`
skips — is fixed by deleting that tag (if it was a mistake) or by bumping to
the next version (if it was a real release).

### The changelog entry is wrong

**Before the release PR is merged:** push a commit to the release branch. The
PR body's rendered notes are stale after that, but the job that publishes the
GitHub Release re-reads `CHANGELOG.md` at tag time, so what ships is what is in
the file.

**After the tag exists, before PyPI:** fix `CHANGELOG.md` on main, then re-tag
so the tag and the notes agree — the GitHub Release job checks out the default
branch, but the tag is what people read:

```bash
git tag -f -a v0.3.0 -m "Release v0.3.0"     # only safe pre-publish
git push --force origin v0.3.0
```

**After PyPI:** the PyPI description is frozen for that version — it is built
into the artefact — so it cannot be corrected in place. Fix `CHANGELOG.md` on
main and edit the GitHub Release, which is the copy people actually read:

```bash
python scripts/changelog_section.py 0.3.0 > /tmp/notes.md
gh release edit v0.3.0 --notes-file /tmp/notes.md
```

If the error is *material* — a missing breaking-change warning — say so in the
next version's section too. A correction nobody sees is not a correction.

### The release PR was merged too early

Before the `pypi` job starts, cancel the workflow run
(Actions ▸ the run ▸ Cancel), then revert the merge:

```bash
git revert -m 1 <merge-commit>          # restores "unreleased" and the old version
git push origin main
git push origin :refs/tags/v0.3.0       # the tag job may already have run
```

`concurrency: { group: release, cancel-in-progress: false }` means a second
train cannot start while the first is alive, so an accidental merge cannot race
a deliberate one.

### The gate has been waiting for days

This can only happen once the environment has a reviewer. Nothing degrades. The run stays pending until approved or cancelled (GitHub
expires it after 30 days). Rejecting it fails the run cleanly; nothing is
published, and the tag remains for the next attempt via `resume: true`.

---

## Why this and not release-please

`release-please` is the obvious candidate and it was seriously considered — it
implements exactly the shape used here: a bot-authored release PR whose merge
is the human decision. Two facts about *this* repository decided against it.

**1. Our changelog is written, not generated.** `CHANGELOG.md` is a long
document of prose that explains *why* each change happened, with measurements
("78 → 36 distributions"), the reasoning behind each breaking change, and
migration advice. release-please's contribution is generating that file from
commit subjects. Trading a written document for a bulleted list of commit
subjects is a downgrade in the artefact users read most.

**2. Adopting it means changing commit discipline, today, repository-wide.**
The last thirty commit subjects are descriptive and deliberately so — *"RC-01:
generate the port table from TypeScript; the hand copy held 10 of 38 node
types"*. Not one carries a `feat:`/`fix:` prefix. release-please cannot see a
release in any of them: it would open no release PR at all until the convention
is adopted, and the first generated changelog would cover only post-adoption
commits, leaving a visible seam. So the cost is not "add a prefix" — it is
"adopt Conventional Commits and accept a changelog with two halves".

**This is a deferral, not a rejection.** The independent survey in
[`decisions/sdk-practice.md`](decisions/sdk-practice.md) reached the same
verdict from the other direction (recommendation 7: *"our CHANGELOG is
genuinely better prose … this is a 1.0 item, not a now item"*). Adopt it when
the commit rate makes hand-writing the notes the bottleneck. When we do, take
the two things that survey found: the `!`-in-the-**PR-title** rule
(release-please reads the squash commit, not the PR body) and the
`changelog-sections` table. And per its recommendation 10, let it write
`backend/pyproject.toml` only — keep `__version__` derived.

Until then, `release-pr.yml` provides the mechanism release-please would have
provided (a reviewable release commit, a dated changelog, an automatic tag)
with the notes hand-written, and **commit messages stay as they are**. No
contributor has to learn a prefix table to land a fix.

### One deliberate deviation from `decisions/sdk-practice.md`

That document's recommendation 11 is *"keep the tag as the release trigger"*.
This design does not, and the reason is that the property it was protecting is
better served the new way.

The property was: *the pre-release decision should live in the artefact, not in
whoever clicked the button.* Under a tag trigger it lived in the tag's shape.
It now lives in the **version string in `backend/pyproject.toml`**, which is
strictly stronger — a tag can disagree with the version it claims to name
(tagging `v0.3.0` on a commit whose pyproject says `0.2.9` publishes `0.2.9`),
and a version string cannot disagree with itself. `detect` reads the version
from the artefact and derives everything, tag included, from it.

Three further reasons the tag trigger could not stay:

1. **The owner's requirement is a reviewable release commit.** A tag trigger
   makes the version bump and the changelog date a manual local edit with no
   review artefact. Once a release PR exists, *someone has to push a tag after
   merging it* — which is precisely the tag-vs-release-PR reconciliation that
   recommendation 11 cited as `deepagents`' fifteen troubleshooting sections.
   Automating the tag inside the run is how that class of failure is avoided,
   not imported.
2. **A tag pushed by `GITHUB_TOKEN` does not start another workflow.** So a
   design where a workflow tags and a tag-triggered workflow publishes silently
   does nothing, and the usual fix is a long-lived personal access token with
   far broader write scope than this needs.
3. **Idempotence.** "Release when the version is untagged and the changelog is
   dated" is self-limiting: re-running it is a no-op, and an ordinary merge to
   main is inert. No branch naming convention, no release-commit sniffing.

Everything else in that document's list stands, and the cheap items it flagged
are taken here: `concurrency` on `ci.yml` (recommendation 3) and `CODEOWNERS`
(recommendation 9). Recommendation 4 — testing the Python versions we advertise
— was deferred by this page to avoid renaming status checks in the same change
that asks you to configure them. **It has since landed**: `ci.yml`'s `backend`
job carries `python-version: ["3.11", "3.13"]`, which is why the individual
check names above are `backend (3.11)` and `backend (3.13)`. With `ci-success`
required instead, it needed no branch-protection edit, exactly as predicted.

---

## What has run, and what still has not

**The whole train works.** `v0.3.0rc1` was the first rehearsal. `0.4.0`
(2026-09-11) and `0.4.1` (2026-11-17) went through every job, `detect` to
`github-release`, and are on PyPI. `0.3.0` was uploaded by hand first, so its
`pypi` job refused to publish it again, as it is meant to.

The table says what state each remaining workflow is in, checked on 2026-12-21.
**No run count is given, and that is deliberate.** Every number this table once
carried had drifted by the time somebody checked it (`docs-and-gaps/17`), and
today's is a `gh run list` away:

```bash
gh run list --repo <owner>/<repo> --workflow pages.yml
```

| | State |
| --- | --- |
| **`release-pr.yml`** (*Release PR*) | has only ever failed, at creating the pull request — see below. It has been rewritten since and that version has not run in Actions yet; `backend/tests/test_the_release_commit_is_complete.py` runs its script against a local git remote and a stand-in `gh` |
| `openwiki-update.yml` (*OpenWiki update*) | has only ever failed, because `secrets.OPENWIKI_API_KEY` is not set. It now checks for the key first and skips with a notice. The wiki is refreshed by hand until somebody sets it |
| `pages.yml` (*Deploy landing page*) | works. See [Public repository settings §8](maintainers/public-repository-settings.md) |
| `issues-to-board.yml` (*Issues to board*) | works. It needs `secrets.OPENSTATEGRAPH_KANBAN_URL`, which is set. It installs the **released** `openstategraph[postgres]` from PyPI rather than this checkout |
| `triage.yml` (*Triage*) | labels pull requests and is not part of a release. It has worked, but its two latest runs (2026-12-06 and 2026-12-07, both for Dependabot pull requests) ended in `startup_failure`, before any step; the cause has not been found |
| `library-drift.yml` (*library-drift*) | works, daily. It reads the same secret, and refuses in its first step, before installing anything, if that ever goes missing |

`docs-freshness` used to carry `if: github.event_name == 'pull_request'`,
which in a repository that pushes straight to `main` meant it had fired once
in its life. `df8ce54` removed the condition; it now runs on every push too,
so a run of it that reports nothing is a change that touched no `src/` or
`backend/` file, not a gate declining to look.

### When Actions may not open the pull request

GitHub can refuse with this message:

> `GitHub Actions is not permitted to create or approve pull requests.`

A workflow cannot grant itself past it. It is a *repository* (or organisation)
switch, and it is off here:

> Settings → Actions → General → Workflow permissions →
> **Allow GitHub Actions to create and approve pull requests**

*Release PR* does not need it. `scripts/open_release_pr.sh` pushes the finished
`release/vX.Y.Z` branch, and when GitHub refuses the pull request it ends
successfully with a link in the job summary. Open the link, paste the body the
summary gives you, and create the pull request. Any other failure still fails
the job. A pull request you open yourself also starts CI, which one opened by
`GITHUB_TOKEN` does not.

`openwiki-update.yml` needs the switch, *in addition to* its model key.

`backend/tests/test_the_release_train_names_what_has_not_run.py` pins the
documented half: while any workflow calls that action, this page has to name
the setting it needs.

### The name is free, and that was the one thing nobody had checked

`ship-it` ticket 46's first instruction was to check that the PyPI name is
available before anything downstream assumes it. Measured 2026-08-21:

| Index | `openstategraph` |
| --- | --- |
| `pypi.org` | HTTP 404 — the name was unregistered and free |
| `test.pypi.org` | HTTP 200 — `0.3.0rc1`, wheel *and* sdist, uploaded by the rc1 run |

Nothing on the real index had to be worked around, and the rehearsal artefact
a stranger would fetch demonstrably existed on the test index.

**The name is taken now, and it is taken by us.** `0.3.0rc18` was uploaded to
PyPI by hand on 2026-09-07, so `pypi.org/project/openstategraph/` resolves and
the table above is history rather than a check anybody still has to run. Two
consequences follow immediately, and both are already claimed elsewhere on this
page: the project-scoped token in §2 is now creatable, and Trusted Publishing —
which could not be configured before the project existed — is unblocked.

### CI only ever sees what was pushed

Every gate on this page runs in Actions, against the `beta` remote. So it
describes the tree that was last pushed there — never the working tree on this
machine, and never `main` as it stands while you read this. The two drift apart
silently, and **this page cannot tell you how far**: any figure written here
for the distance, or for when CI last ran, is a fact about a moving remote and
a moving branch, false by the next commit either side of it. This section
carried three such figures until 2026-08-30 — a date, a "nothing has been
pushed since", and a commit distance — and all three were false when somebody
finally checked. `backend/tests/test_no_document_repeats_a_retracted_claim.py`
keeps them out now.

So the answer is a command rather than a number. Before starting the train:

```bash
git push beta main
gh run list --repo zulfeekar/openstategraph-beta --workflow ci.yml --limit 5
```

**Watch that run finish, and read whether it ran at all.** A run that ends in
seconds having executed no steps has tested nothing, and a green badge from an
earlier tree is not evidence about this one. If runs are not executing, that is
a condition on the repository rather than a fault in your checkout — find out
what it is before you read any gate on this page as evidence that anything
passes.

`ci.yml`'s `gallery-diagrams-check` job is the worked example of why this
matters. Its first execution in Actions failed on a commit whose artefact was
correct: it re-rendered the diagrams and compared the SVG **bytes**, and mermaid
lays a flowchart out from the browser's own font metrics, so a runner without
Inter installed cannot agree with a developer who has it. The job now compares
the *graph* each committed picture draws, through `scripts/diagram_gate.py`,
and installs neither node nor chromium (`workflow-gallery` 80). Nothing local
could have found that — it needed the job to actually run.

### Carrying work to the public repository

The public repository does not share history with the private one. Public
`main` started as one squashed commit, so a plain push from private `main` is
rejected. `scripts/release_to_public.sh` is the bridge, and it runs in an order
that lets CI catch a defect before the public sees it:

1. Push `main` to the `beta` remote.
2. Wait for CI there. If it fails, nothing is carried.
3. Cherry-pick, with `-x`, each commit that is not yet on the local
   `public-demo` branch. The `(cherry picked from commit …)` lines on that
   branch are the record of what has been carried, so no list is kept anywhere
   else.
4. Push `public-demo` to the `public` remote's `main`.

Run it from a clean `main`. It refuses a dirty tree and never stashes, because
another session may own those changes. `--dry-run` stops before any push or
cherry-pick. The remote and branch names can be changed with `BETA_REMOTE`,
`PUBLIC_REMOTE`, `SOURCE_BRANCH` and `BRIDGE_BRANCH`.
