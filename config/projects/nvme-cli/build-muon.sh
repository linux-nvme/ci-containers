#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner, SUSE LLC
#
# Author: Daniel Wagner <dwagner@suse.de>

set -euo pipefail

BUILDDIR="$(pwd)/.build"
CC=${CC:-"gcc"}

# The sources are pinned to a commit, so it is known what is in the images. Change
# the commit for an update.

# Don't DOS upstream repo
#muon_repo=https://git.sr.ht/~lattis/muon
muon_repo=https://github.com/igaw/muon.git
muon_commit=be891e13d6ca9866fc28c77c1e3650f45896ab15
samurai_repo=https://github.com/michaelforney/samurai.git
samurai_commit=b37524dbb762adfd140e5c306fc4b1aa258971bf

# fetch_source <repo> <commit> <directory>
fetch_source() {
    git init -q "$3"
    git -C "$3" fetch -q --depth 1 "$1" "$2"
    git -C "$3" checkout -q --detach FETCH_HEAD
    echo "Fetched $1 $(git -C "$3" rev-parse HEAD)"
}

tools_build_samurai() {
    mkdir -p "${BUILDDIR}"/build-tools
    fetch_source "${samurai_repo}" "${samurai_commit}" \
        "${BUILDDIR}/build-tools/samurai"
    pushd "${BUILDDIR}/build-tools/samurai"

    CC="${CC}" make
    SAMU="${BUILDDIR}/build-tools/samurai/samu"

    popd

    cp "${SAMU}" .
}

tools_build_muon() {
    mkdir -p "${BUILDDIR}"/build-tools
    fetch_source "${muon_repo}" "${muon_commit}" \
        "${BUILDDIR}/build-tools/muon"
    pushd "${BUILDDIR}/build-tools/muon"

    CC="${CC}" ninja="${SAMU}" meson setup              \
        -Dprefix="${BUILDDIR}/build-tools"              \
        -Dlibcurl=enabled                               \
        -Dlibarchive=enabled                            \
        -Dlibpkgconf=auto                               \
        -Dsamurai=disabled                              \
        -Dmeson-docs=disabled                           \
        -Dmeson-tests=disabled                          \
        "${BUILDDIR}/build-tools/.build-muon"
    meson compile -C "${BUILDDIR}/build-tools/.build-muon"
    meson test -C "${BUILDDIR}/build-tools/.build-muon"

    popd

    cp "${BUILDDIR}/build-tools/.build-muon/muon" .
}

PATH="$PATH:$(pwd)"
export PATH

tools_build_samurai
tools_build_muon

mkdir -p bin
mv samu bin
mv muon bin
