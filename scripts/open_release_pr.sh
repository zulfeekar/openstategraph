#!/usr/bin/env bash
# Commit the prepared release, push it, and open or update its pull request.
#
#   scripts/open_release_pr.sh 0.5.0
#
# Run by `.github/workflows/release-pr.yml` after `prepare_release.py --artifacts`.
# Needs `gh` with a token, and an `origin` it may push to. The branch
# `release/v<version>` belongs to this script and is replaced on every run.
#
# A repository can forbid Actions to create pull requests, and no
# `permissions:` block can grant it back. That refusal is not a failed release:
# the branch is pushed and a person can open the pull request in one click. So
# the refusal ends this script successfully, with the compare link in the job
# summary. Every other failure stays a failure.
set -euo pipefail

VERSION="${1:?usage: scripts/open_release_pr.sh <version>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/stdout}"
BRANCH="release/v$VERSION"
TITLE="chore: release v$VERSION"
BASE="${BASE_BRANCH:-main}"
# GitHub refuses a pull request body over 65,536 characters.
NOTES_LIMIT=55000

cd "$ROOT"
work="$(mktemp -d "${TMPDIR:-/tmp}/release-pr.XXXXXX")"
trap 'rm -rf "$work"' EXIT

python3 scripts/changelog_section.py "$VERSION" > "$work/notes.md"
if [ "$(wc -c < "$work/notes.md")" -gt "$NOTES_LIMIT" ]; then
  echo "The release notes are too long for a pull request body. Read them in \`CHANGELOG.md\` on this branch." \
    > "$work/notes.md"
fi

{
  cat <<BODY
Merging this pull request publishes **v$VERSION**, unless the \`pypi\`
environment has a required reviewer.

What happens on merge (\`.github/workflows/release.yml\`):

1. the tag \`v$VERSION\` is created from the merge commit;
2. the wheel and sdist are built and proven in an empty environment;
3. they are uploaded to **TestPyPI**;
4. a **rehearsal** installs \`openstategraph==$VERSION\` from TestPyPI, outside
   any checkout, and drives it;
5. if that passes, the \`pypi\` job uploads to PyPI. It waits for a person only
   when the environment has a required reviewer. A pre-release stops at step 4.

Before merging, check that the diff holds only the version, the changelog date,
the documented pins, the measured wheel size and the regenerated
\`docs/openapi.json\`, and that the notes read the way you want them to.

<details><summary>Release notes for v$VERSION</summary>

BODY
  cat "$work/notes.md"
  printf '\n</details>\n'
} > "$work/body.md"

git checkout -q -B "$BRANCH"
git add -A
git commit -q -m "$TITLE"
git push --force origin "HEAD:refs/heads/$BRANCH"

existing="$(gh pr list --head "$BRANCH" --state open --json url --jq '.[0].url // empty')"
if [ -n "$existing" ]; then
  gh pr edit "$existing" --title "$TITLE" --body-file "$work/body.md"
  echo "Updated $existing" >> "$SUMMARY"
  exit 0
fi

if url="$(gh pr create --base "$BASE" --head "$BRANCH" --title "$TITLE" \
  --body-file "$work/body.md" 2> "$work/error")"; then
  gh pr edit "$url" --add-label release \
    || echo "::warning::The pull request has no \`release\` label."
  echo "Opened $url" >> "$SUMMARY"
  exit 0
fi

cat "$work/error" >&2
grep -qi "not permitted to create or approve pull requests" "$work/error" || exit 1

compare="${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:?}/compare/$BASE...$BRANCH?expand=1"
echo "::warning::Actions may not create pull requests here. Open it by hand: $compare"
{
  echo "## v$VERSION is prepared. Open the pull request by hand"
  echo
  echo "This repository does not allow Actions to create pull requests. The branch"
  echo "\`$BRANCH\` is pushed and complete."
  echo
  echo "**[Open the pull request]($compare)** with the title \`$TITLE\` and this body:"
  echo
  echo '~~~~markdown'
  cat "$work/body.md"
  echo '~~~~'
} >> "$SUMMARY"
