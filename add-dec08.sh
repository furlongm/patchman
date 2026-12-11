#!/bin/bash
# bring beads up to date as of 2026-12-08 (run once, after add-new.sh)
set -euo pipefail
cd "$(dirname "$0")/.."

mk() { bd create "$1" --type task --priority "$2" -d "$3" --json \
  | jq -r '.id'; }

COMMON='Rules: Marcus pushes and opens PRs himself; agents never push or open PRs.
Commits: lower-case message, no Co-authored-by trailer, one logical change each.
Fixes go to main (-> stable-4.0) and need a manual port to develop (5.0).
Repos: server ~/src/patchman, client ~/src/patchman/patchman-client.
Missing branches: restore from bundles/ on the beads branch.'

# add-new.sh closed this, but the 2026-11-19 policy still needs develop ports
bd update patchman-qkg --status open

bd close patchman-yuh \
  --reason '#881 closed by reporter 2026-11-25, per-version repo name workaround worked; PR #882 still open'

xss=$(mk 'push fix-filterbar-xss, reply to #895' 1 \
"Branch fix-filterbar-xss @ 709dcdf0 off origin/main 02c43299. Stored XSS
via tag names: get_query_string now escapes urlencode(qs) and FilterBar
uses request.GET instead of splitting the raw query string. Backport of
cd830870 from review-fixes with paths rewritten to util/, plus a
stored-payload test (fails without the fix). Push, PR, reply to #895,
4.0 point release. develop already has the fix via review-fixes.
$COMMON")
echo "ok $xss"

upl=$(mk 'decide auth for legacy report upload endpoint (#895)' 1 \
"#895 second half: the legacy report upload endpoint accepts
unauthenticated uploads, so anyone who can reach it can inject reports
(and tags). Not fixed on any branch. Options: require a shared token or
client cert, allowlist source nets, or document as must-be-firewalled.
$COMMON")
echo "ok $upl"

rev=$(mk 'decide 5.0 review items, land review-fixes' 2 \
"Branch review-fixes @ e3680f37 = develop 7c056b74 + 53 review commits
(739 tests OK). Pending decisions:
1 compliance: ship a client or hide the feature; scan retention; score maths
2 auth on legacy upload endpoint (#895)
3 cert revocation checks on connect, and renewal
4 trusted-proxy list for cert headers
5 GET -> POST for data-changing views (CSRF)
6 staff check on bulk delete
7 anonymous API reads
8 duplicate packages after migration 0009
9 VERSION/changelog, debian/control still building the client
10 sbin/patchman as a thin wrapper
Per-area branches kept: review-fixes-{develop,compliance,auth,ui}.
$COMMON")
echo "ok $rev"

prs=$(mk 'land own open PRs #879 #882 #883 #884' 2 \
"Pushed, local == GitHub, awaiting merge: #879 fix-moving-mirrorlists
5b482277, #882 fix-repo-merge-by-name 3dbcc65d, #883
keep-client-reboot-required 3cae9fa9, #884 fix-force-reprocess 3553bd9e.
Each needs a develop port after merge.
$COMMON")
echo "ok $prs"

new=$(mk 'triage #896 #897 #898' 2 \
"New since 2026-11-20: PR #896 (tigattack) reporting of root-level flat
APT repos; issue #897 + PR #898 (mdhowle) no API way to list a host's
installed packages, PR adds a host filter to the package API.
$COMMON")
echo "ok $new"

dep=$(mk 'review dependabot PRs #869 #870 #894' 3 \
"#869 djangorestframework 3.15.2 -> 3.18.2, #870 gitpython 3.1.58 ->
3.2.1, #894 django 4.2.30 -> 5.2.17 (major; check supported django range
for 4.0 vs 5.0).
$COMMON")
echo "ok $dep"

bd dep add "$rev" "$upl"
