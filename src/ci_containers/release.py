# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Release the images: add the tags of a release to those which were tested.

Nothing is built. The images with the first tag of each build, normally "next",
get the additional tags, so a release has exactly what was in use before it.
"""

import json
import re
import subprocess
from dataclasses import dataclass
from typing import Any

from .build import run, run_output
from .config import Config, Image
from .errors import Error

REVISION_LABEL = "org.opencontainers.image.revision"
# The workflow which builds the images, and the branch it publishes from.
WORKFLOW = ".github/workflows/images.yml"
BRANCH = "refs/heads/main"
PROVENANCE = "https://slsa.dev/provenance/v1"
SBOM = "https://spdx.dev/Document/v2.3"


@dataclass(frozen=True, kw_only=True)
class Candidate:
    """A published image which is going to be released."""

    image: Image
    digest: str

    @property
    def source(self) -> str:
        return f"{self.image.url}@{self.digest}"


def find_candidates(
    config: Config, revision: str, signer: str, docker: str
) -> list[Candidate]:
    """Look up all images, each has to be built from the revision.

    The signer is the repository with the workflow which builds the images.
    """
    candidates = []
    problems = []
    for image in config.images:
        if image.staging:
            continue
        try:
            candidates.append(_find_candidate(image, revision, signer, docker))
        except Error as e:
            problems.append(str(e))
    if problems:
        raise Error("not all images can be released:\n  " + "\n  ".join(problems))
    return candidates


def _find_candidate(image: Image, revision: str, signer: str, docker: str) -> Candidate:
    tags = image.project.registry.tags
    if not tags:
        raise Error(f"{image.url}: the registry of the project has no 'tags'")
    name = f"{image.url}:{tags[0]}"
    try:
        info = _inspect(name, docker)
    except subprocess.CalledProcessError:
        raise Error(f"{name}: not found") from None
    built_from = _labels(info).get(REVISION_LABEL, "an unknown commit")
    if built_from != revision:
        raise Error(f"{name}: built from {built_from}, not from {revision}")
    candidate = Candidate(image=image, digest=info["manifest"]["digest"])
    for predicate in [PROVENANCE, SBOM] if image.has_sbom else [PROVENANCE]:
        try:
            _verify_attestation(candidate, revision, signer, predicate)
        except subprocess.CalledProcessError:
            raise Error(
                f"{name}: no valid attestation {predicate} for {candidate.digest}"
            ) from None
    return candidate


def _verify_attestation(
    candidate: Candidate, revision: str, signer: str, predicate: str
) -> None:
    """Check the signature. Unlike the label, it can't be made up by others."""
    run(
        *("gh", "attestation", "verify", f"oci://{candidate.source}"),
        f"--predicate-type={predicate}",
        f"--repo={candidate.image.project.repository}",
        f"--signer-workflow={signer}/{WORKFLOW}",
        f"--source-ref={BRANCH}",
        f"--source-digest={revision}",
    )


def _inspect(name: str, docker: str) -> dict[str, Any]:
    output = run_output(
        *docker.split(),
        *("buildx", "imagetools", "inspect", name, "--format", "{{json .}}"),
    )
    info: dict[str, Any] = json.loads(output)
    return info


def _labels(info: dict[str, Any]) -> dict[str, str]:
    labels: dict[str, str] = info["image"].get("config", {}).get("Labels") or {}
    return labels


def publish(
    candidates: list[Candidate], version: str, docker: str, *, dry_run: bool
) -> None:
    """Add the tags of the release. Can be repeated after an error."""
    for candidate in candidates:
        tags = [
            f"--tag={candidate.image.url}:{tag.format(version=version)}"
            for tag in candidate.image.project.registry.release_tags
        ]
        if not tags:
            continue
        run(
            *docker.split(),
            *("buildx", "imagetools", "create"),
            # Keep the manifest as it is, and with it the digest.
            "--prefer-index=false",
            *(["--dry-run"] if dry_run else []),
            *tags,
            candidate.source,
        )


def notes(candidates: list[Candidate], tool: str) -> str:
    """The images of the release in Markdown, and the tool they were built with."""
    repository, _, commit = tool.partition("@")
    url = f"https://github.com/{repository}"
    built_with = f"Built with [{repository}]({url})"
    if commit:
        built_with += f" at [{commit[:12]}]({url}/commit/{commit})"
    lines = [f"{built_with}.", "", "## Images", "", "| Image | Digest |", "|---|---|"]
    lines += [f"| `{c.image.url}` | `{c.digest}` |" for c in candidates]
    return "\n".join(lines) + "\n"


def check_version(version: str) -> None:
    if not re.fullmatch(r"v\d+(\.\d+)+", version):
        raise Error(f"'{version}' isn't a version such as v2.0")
