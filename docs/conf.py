# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>

# Sphinx configuration of the guide.

project = "ci-containers"
copyright = "the ci-containers contributors"
author = "the ci-containers contributors"

extensions = ["myst_parser"]
source_suffix = {".md": "markdown"}
exclude_patterns = ["_build"]
root_doc = "index"

# GitHub style anchors for headings, e.g. [x](using.md#tags)
myst_heading_anchors = 3

html_theme = "sphinx_rtd_theme"
html_title = "ci-containers"
html_theme_options = {
    "collapse_navigation": False,
    "navigation_depth": 2,
    "style_external_links": True,
}
# The "Edit on GitHub" link of each page.
html_context = {
    "display_github": True,
    "github_user": "linux-nvme",
    "github_repo": "ci-containers",
    "github_version": "main",
    "conf_py_path": "/docs/",
}
html_copy_source = False
html_show_sourcelink = False
