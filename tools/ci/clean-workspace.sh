#!/usr/bin/env bash
# Clean a self-hosted runner's workspace like actions/checkout does, but keep the
# Zephyr modules that `west update` cloned. Fetching them again costs about three
# minutes a run; with them in place `west update` only checks their revisions.
# Use after actions/checkout with `clean: false`.
set -euo pipefail
cd "$(dirname "$0")/../.."

KEEP=(lib/zephyr-workspace/modules lib/zephyr-workspace/bootloader)

git clean -ffdx "${KEEP[@]/#/--exclude=/}"
git reset --hard HEAD

# A kept module must not carry an earlier run's edits or build outputs into this one.
# One -f, not two: tf-psa-crypto is a module checked out inside mbedtls.
for dir in "${KEEP[@]}"; do
    [ -d "$dir" ] || continue
    while IFS= read -r gitdir; do
        module=$(dirname "$gitdir")
        git -C "$module" reset --quiet --hard HEAD
        git -C "$module" clean --quiet -fdx
    done < <(find "$dir" -maxdepth 4 -name .git)
done
