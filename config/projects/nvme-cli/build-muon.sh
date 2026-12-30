#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner, SUSE LLC
#
# Author: Daniel Wagner <dwagner@suse.de>

set -euo pipefail

BUILDDIR="$(pwd)/.build"
CC=${CC:-"gcc"}

# Don't DOS upstream repo
#muon_repo=https://git.sr.ht/~lattis/muon
#muon_branch=master
muon_repo=https://github.com/igaw/muon.git
muon_branch=master

tools_build_samurai() {
    mkdir -p "${BUILDDIR}"/build-tools
    git clone --depth 1 https://github.com/michaelforney/samurai.git \
        "${BUILDDIR}/build-tools/samurai"
    pushd "${BUILDDIR}/build-tools/samurai"

    CC="${CC}" make
    SAMU="${BUILDDIR}/build-tools/samurai/samu"

    popd

    cp "${SAMU}" .
}

tools_build_muon() {
    mkdir -p "${BUILDDIR}"/build-tools
    git clone --depth 1 --branch "${muon_branch}" "${muon_repo}" \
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
