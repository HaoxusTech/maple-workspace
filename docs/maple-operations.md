# Maple operations

Use these deployment-specific procedures when the corresponding InkBox route
is configured. External effects are governed and audited, except public web
reads, which are audited without a CheckBox decision. Do not supply credentials
to the Sandbox or bypass the relay.

## Local Git repositories

When `MAPLE_LOCAL_GIT_SOCKET` is configured, `maple-local-git` uses the
deployment's local repository names and permissions. GitHub is not required.
Fetch the authorized current main into a new bundle file and use the returned
`snapshot.revision` as the base:

```sh
maple-local-git --repository maple-workspace --fetch --output /tmp/workspace-main.bundle
```

For workspace publication, select appropriate text, create a local commit based
on that confirmed revision, and create a unique `refs/heads/proposals/...`
branch and Git bundle. Submit the bundle and retain the confirmed revision for
later sessions without moving your checkout:

```sh
git bundle create /tmp/workspace-change.bundle refs/heads/proposals/NAME ^BASE
maple-local-git --repository maple-workspace --base BASE --ref refs/heads/proposals/NAME \
  --bundle /tmp/workspace-change.bundle --publish --retain-worktree "$PWD"
```

Only a repository configured as a workspace with an explicit publication grant
can use `--publish`. CheckBox reviews the selected material. If publication is
confirmed but retention is pending, report both outcomes and reconcile the
audit and refs before retrying. Keep binary artifacts on the PVC.

For governance and shared-skill changes, use the GitHub protected proposal
route below and give the human the direct pull request URL. Maple must not
present or submit the approval. A local-only protected proposal cannot be
approved through Maple; preserve it and report it pending until migrated or
reconciled. A development allow-all CheckBox decision does not establish
requirements-aware or sensitive-data review.

## Public submodules

The target design supports multiple shareable and private skill repositories as
workspace submodules, with symlinks from `.agents/skills/` to their contents.
This deployment currently configures one public shared-skills route; additional
repository routes are not yet implemented.

When the GitHub submodule routes are configured, initialize the committed
gitlink through InkBox from the workspace root:

```sh
maple-submodule rules governance-requirements
maple-submodule skills .agents/shared-skills
```

These operations preserve existing work and do not activate governance rules.
If a route is unavailable, find the pinned gitlink with
`git rev-parse <workspace-revision>:<submodule-path>`, using `HEAD` or the
retained workspace ref. Read a pinned file with
`maple-web read https://raw.githubusercontent.com/HaoxusTech/<repository>/<gitlink>/<file>`.
To discover files, use
`maple-web fetch https://api.github.com/repos/HaoxusTech/<repository>/git/trees/<gitlink>?recursive=1`
and check for a truncated listing. Find the repository in `.gitmodules`. This
fallback does not initialize Git or enable proposals; report unavailable files.

## Approved native skills and writable proposals

Use the active native catalog's paths when invoking an installed approved skill.
With the deployment's protected snapshot enabled, the active tree is separate
from `.agents/shared-skills/` and other writable proposal checkouts. The native
loader selects that tree; do not add another loader or redirect its root to a
draft. The deployment may expose read-only provenance at
`/approved-skills/.maple-approved-skills.json`; read it when you need to identify
the installed repository revision. A working gitlink, local edit or symlink alone
does not establish approval or activation.

Keep writable drafts for the protected GitHub proposal route. Do not discard or
automatically publish them to refresh a skill. An authorized human merge and
workspace pin update do not themselves prove that the running approved view
has refreshed; inspect the actual catalog and provenance. Report refresh pending
until confirmed. A missing catalog entry cannot be replaced by calling a draft
"installed" or "approved".

The design supports multiple shareable/private sources. This deployment has one
shared-skills proposal route; do not infer other routes or silently resolve name
collisions. Older deployments may still expose initialized workspace submodules
through `.agents/skills/` symlinks. That discovery is not evidence of the protected
snapshot boundary or approval, and remains unqualified for approved-skill claims.
Keep nonpublic source details out of this public workspace.

## Workspace pull requests

When workspace-object refresh is enabled, InkBox periodically checks remote
`main` and imports new Git objects into `refs/maple/workspace-main`; it does not
change your checkout. The default interval after a successful check is five
minutes, and failures can take longer. Compare the retained ref with a fresh
governed GitHub observation:

```sh
gh api repos/HaoxusTech/maple-workspace/git/ref/heads/main --jq .object.sha
git rev-parse --verify refs/maple/workspace-main
```

Where supported, the successful `gh api` read also requests an immediate
governed refresh. It does not wait for that refresh to finish: recheck the ref
and report a pending, denied or unavailable refresh rather than assuming success.

The local ref may be stale or modified. If it does not match the verified
remote revision, wait and recheck or report the refresh pending. At a safe
point, follow [session handoff](session-handoff.md) to integrate the verified
revision without overwriting tracked, untracked or ignored work. If refresh is
disabled or unavailable, preserve the worktree and report the limitation.

Run the branch publisher from a committed Git worktree, not an empty temporary
repository. Select changed files or directories with `--path`; it is not a branch
name, and may be repeated:

```sh
maple-github-publish --branch-only --socket /relay/github.sock \
  --owner HaoxusTech --repository maple-workspace --title TITLE --path PATH
MAPLE_GH_PUBLICATION_ID=ID gh pr create --head BRANCH --base main --title TITLE --body TEXT
```

The publisher creates the remote branch; no local commit or push is needed.
Keep its publication ID and verified branch for the `gh` command. If the remote
base is unavailable, check the workspace object refresh. Reconcile overlapping
changes against the verified remote base without discarding session work.

To resume an interrupted branch publication, use `maple-github-publish --socket
/relay/github.sock --resume --run-id ID`. If the `gh` outcome is unconfirmed,
preserve its input and publication ID and use `MAPLE_GH_REQUEST_ID=ID` to
reconcile the same request. A retry may repeat an external effect. Supported
`gh pr review` and repository REST operations also use the relay; interactive
PR commands and native Git network operations are unavailable.

## GitHub workspace issues (optional)

Create an issue in the configured workspace repository through InkBox:

```sh
gh api --method POST repos/HaoxusTech/maple-workspace/issues \
  -f 'title=TITLE' -f 'body=BODY'
```

Read `html_url` from the returned JSON, or add `--jq .html_url` to filter the
response locally. If the command fails after GitHub returns HTTP success, the
issue may already exist. Check the retained outcome and the repository before
retrying. Preserve the printed request ID and original input; a retry can repeat
an external effect when its outcome is unconfirmed.

## GitHub protected proposals

From the workspace root, select a changed path relative to the submodule:

```sh
maple-github-publish --branch-only --socket "$MAPLE_RULES_SOCKET" \
  --workspace "$PWD/governance-requirements" --owner HaoxusTech \
  --repository maple-governance --title TITLE --path PATH
maple-github-publish --branch-only --socket "$MAPLE_SKILLS_SOCKET" \
  --workspace "$PWD/.agents/shared-skills" --owner HaoxusTech \
  --repository maple-shared-skills --title TITLE --path PATH
MAPLE_GH_PUBLICATION_ID=ID gh pr create --repo HaoxusTech/REPOSITORY \
  --head BRANCH --base main --title TITLE --body TEXT
```

Use the appropriate publication ID and branch. Governance proposals are only
for a clear need or request; useful public skill proposals are encouraged.
Both repositories are public. All skill-repository proposals require CheckBox
review against the governance requirements, including checks against disclosure
of sensitive or nonpublic information before publication. The stage-one
allow-all reviewer does not provide that assessment. Leave protected-branch
review and merge to a human on the GitHub pull request page. Give the user
the direct pull request URL. If a route is unavailable or review is not
requirements-aware, record the pending proposal and report it.


## Scheduled checks in this deployment

The mapped-root worker provides OS cron and `crontab`, `flock`, `python3`,
`maple-web` and `maple-event`. Confirm the installed commands before use and
read `/opt/maple/docs/agent/SCHEDULED_ALERTS.md`. No separate Maple scheduler or
Slack credential is needed: cron submits observed context/output to the same
native session; the agent decides whether to notify through its normal reply
path. Cron runs only while the worker is running.

Follow the scheduled-check guidance in AGENTS.md, preserve unrelated jobs and
publish the requested definition and dependencies before activation. An accepted
event or a quoted cron line does not prove execution or Slack delivery. Report
unavailable data and uncertain outcomes accurately.
