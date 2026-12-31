# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""The job matrices of the GitHub workflows."""

from typing import Any

from .config import Config, Image, Kind

type Job = dict[str, Any]


def build_matrix(config: Config) -> dict[str, dict[str, list[Job]]]:
    """The jobs of the build workflows. The tools are built before the images."""
    stages: dict[str, list[Job]] = {
        "staging": [],
        "tools": [],
        "images": [],
        "images_with_tools": [],
        "containerdisks": [],
    }
    tools: dict[str, Job] = {}
    for image in config.images:
        for tool, staging in config.staging_images(image):
            tools[staging.name] = {
                "project": image.project.name,
                "tool": tool.name,
                "distro": image.distro,
                "staging": staging.name,
            }
        job = {
            "name": image.name,
            "distro": image.distro,
            "local_tag": image.local_tag,
        }
        if not image.staging:
            job |= _publish_settings(image)
        if image.tools:
            # A glob for the artifacts with the tools of this image. Those of other
            # projects can have a binary with the same name.
            names = [
                f"tool-{staging.name}" for _, staging in config.staging_images(image)
            ]
            job["tools"] = f"@({'|'.join(names)})"
        stages[_stage(image)].append(job)
    stages["tools"] = list(tools.values())
    return {stage: {"include": jobs} for stage, jobs in stages.items()}


def _stage(image: Image) -> str:
    if image.staging:
        return "staging"
    if image.kind is Kind.CONTAINERDISK:
        return "containerdisks"
    return "images_with_tools" if image.tools else "images"


def _publish_settings(image: Image) -> Job:
    tags = image.project.registry.tags
    return {
        "url": image.url,
        "context": str(image.context),
        "dockerfile": str(image.dockerfile),
        # The disk is built by installing packages into another one.
        "guestfs": image.kind is Kind.CONTAINERDISK and not image.vm_image,
        "sbom": image.has_sbom,
        "tags": "\n".join(f"{image.url}:{tag}" for tag in tags),
    }


def cleanup_matrix(config: Config) -> dict[str, list[Job]]:
    """The jobs of the cleanup workflow, one for each project."""
    jobs = []
    for project in config.projects.values():
        registry = project.registry
        # Keep all releases, and what the tags which move point to. Only the
        # builds which were not released are deleted. A version starts with a "v".
        keep = [
            tag.replace("{version}", "v*")
            for tag in registry.tags + registry.release_tags
        ]
        # The first part of the path is the account, the rest belongs to the name.
        account = registry.url.split("/")[1]
        names = [
            image.url.split("/", 2)[2]
            for image in config.images
            if image.project.name == project.name and not image.staging
        ]
        jobs.append(
            {
                "project": project.name,
                "account": account,
                "image_names": " ".join(names),
                "image_tags": " ".join(f"!{tag}" for tag in keep),
                "cut_off": registry.cleanup_after,
            }
        )
    return {"include": jobs}
