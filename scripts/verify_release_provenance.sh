#!/usr/bin/env bash
# CI-only gate and optional manual verifier, NOT invoked by the desktop client.
set -euo pipefail
[[ $# = 2 ]] || { echo 'Usage: verify_release_provenance.sh DIRECTORY COMMIT_SHA' >&2; exit 2; }
root=$1
commit=$2
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo 'Invalid exact release commit' >&2; exit 2; }
repo='paintdrip/relayhush'
verified=$(mktemp)
trap 'rm -f -- "$verified"' EXIT
for name in 'relayhush-0.1.0-alpha.2-source.zip' 'relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip' 'SHA256SUMS.txt'; do
  [[ -f "$root/$name" && ! -L "$root/$name" ]] || { echo "Missing/nonregular release asset: $name" >&2; exit 1; }
  gh attestation verify "$root/$name" \
    --repo "$repo" \
    --cert-identity "https://github.com/$repo/.github/workflows/ci.yml@refs/heads/main" \
    --source-ref refs/heads/main \
    --source-digest "$commit" \
    --signer-digest "$commit" \
    --cert-oidc-issuer https://token.actions.githubusercontent.com \
    --predicate-type https://slsa.dev/provenance/v1 \
    --deny-self-hosted-runners \
    --format json > "$verified"
  # Enforce authenticated certificate fields, not workflow-controllable predicate metadata.
  jq -e 'any(.[]; .verificationResult.signature.certificate as $c |
      ($c.sourceRepositoryIdentifier == "1511597455" and
       $c.sourceRepositoryOwnerIdentifier == "108071652" and
       $c.buildTrigger == "push" and
       $c.runnerEnvironment == "github-hosted" and
       $c.sourceRepositoryVisibilityAtSigning == "public") and
      any(.verificationResult.verifiedTimestamps[]?; .type == "Tlog"))' "$verified" >/dev/null
  echo "PROVENANCE_VERIFIED $name $commit"
done
