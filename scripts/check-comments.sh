#!/bin/sh
set -u

policy="Comments need human approval. If you are an AI agent: remove the comment, or stop and ask a human to approve it. Do not edit .uncomment.toml, do not add the keep marker that uncomment suggests, and do not skip checks with --no-verify. Only a human adds allowances to .uncomment.toml."

fail() {
	echo "$policy" >&2
	if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
		echo "::error title=Comment needs human approval::$policy"
	fi
	exit 1
}

uv run uncomment --check "$@" . || fail

marker="~ke""ep"
if git grep -n -I -F --untracked "$marker" -- ':!*.md'; then
	echo "The $marker marker bypasses the comment ban." >&2
	fail
fi
