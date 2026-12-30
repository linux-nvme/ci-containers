# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>

# Sphinx configuration of the guide.

import sys
from pathlib import Path

top = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(top / "src"))

from ci_containers.config import load_config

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


# images.md gets the list of images from the config.
def image_list():
    config = load_config(top / "config/projects")
    out = []
    for name in config.projects:
        images = [i for i in config.images if i.project.name == name and not i.staging]
        if not images:
            continue
        out += [f"## {name}", "", "| Image | Kind | Description |", "|---|---|---|"]
        out += [f"| `{i.url}` | {i.kind} | {i.description} |" for i in images]
        out.append("")
        for i in images:
            out += [f"### {i.name}", ""]
            if i.vm_image:
                out += [f"The released VM image, unchanged: <{i.vm_image_url}>", ""]
                continue
            packages = ", ".join(f"`{p}`" for p in i.packages)
            out += [
                f"Based on `{i.base_image}`, with these packages:",
                "",
                packages,
                "",
            ]
            if i.tools:
                binaries = ", ".join(f"`{b}`" for b in i.binaries)
                out += [f"Also contains {binaries}, built from source.", ""]
    return "\n".join(out)


def fill_images(app, docname, source):
    if docname == "images":
        source[0] = source[0].replace("@images@", image_list())


def setup(app):
    app.connect("source-read", fill_images)
