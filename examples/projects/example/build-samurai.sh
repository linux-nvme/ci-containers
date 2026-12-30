#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>

# Build samurai, a small replacement of ninja. This runs in the staging image, the
# binaries have to be in bin/ at the end.

set -euo pipefail

# Pinned to a commit, so it is known what is in the image.
repo=https://github.com/michaelforney/samurai.git
commit=b37524dbb762adfd140e5c306fc4b1aa258971bf

git init -q samurai
git -C samurai fetch -q --depth 1 "$repo" "$commit"
git -C samurai checkout -q --detach FETCH_HEAD
make -C samurai

mkdir -p bin
cp samurai/samu bin/
