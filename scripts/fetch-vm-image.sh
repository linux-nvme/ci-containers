#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (c) 2026 Western Digital Corporation or its affiliates.
#
# Author: Dennis Maisenbacher <dennis.maisenbacher@wdc.com>
#
# Fetch a released, xz compressed VM image and verify its checksum.

set -euo pipefail

usage="usage: fetch-vm-image.sh <url> <sha512> <output.qcow2>"
url="${1:?$usage}"
sha512="${2:?$usage}"
qcow="${3:?$usage}"

builddir="$(dirname "$qcow")"
workdir="${builddir}/.fetch"

rm -rf "$workdir"
mkdir -p "$workdir"
trap 'rm -rf "$workdir"' EXIT

echo "Fetching ${url} ..."
curl -fL --proto '=https' --retry 5 --retry-delay 10 -o "${workdir}/image.xz" "$url"

echo "Verifying sha512 ..."
echo "${sha512}  ${workdir}/image.xz" | sha512sum -c -

echo "Decompressing ..."
xz -dc "${workdir}/image.xz" > "$qcow"

echo "Created ${qcow}"
