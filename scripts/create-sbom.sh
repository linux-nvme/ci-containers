#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
#
# List the packages of an image in an SBOM (SPDX). The source is one for syft,
# e.g. registry:<image> or oci-archive:<file>.
#
# syft also lists each file of the packages. Without them the SBOM is about 1 MB
# instead of 15 MB, and GitHub only takes attestations of up to 16 MB.

set -euo pipefail

usage="usage: create-sbom.sh <source> <output.json>"
source="${1:?$usage}"
output="${2:?$usage}"
SYFT="${SYFT:-syft}"

"$SYFT" scan -q "$source" -o spdx-json | jq -c '
    (.files // [] | map({key: .SPDXID, value: true}) | from_entries) as $files
    | del(.files)
    | .relationships |= map(select(
        ($files[.spdxElementId] or $files[.relatedSpdxElement]) | not))
    | .packages |= map(
        del(.hasFiles, .packageVerificationCode) | .filesAnalyzed = false)
' > "$output"

# The image itself is a package as well, there have to be others.
count="$(jq '.packages | length' "$output")"
echo "Created ${output} with ${count} packages"
if [ "$count" -lt 10 ]; then
    echo "error: the packages of ${source} were not found" >&2
    exit 1
fi
