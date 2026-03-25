"""
Docker-based runner for executing the pocketpy host in isolated per-session containers.

This module avoids shelling out to docker CLI and uses the official Python Docker SDK.
"""

from __future__ import annotations

import io
import json
import logging
import tarfile
from pathlib import Path
from typing import Any

import docker
from docker.errors import APIError, BuildError, DockerException, ImageNotFound

from runner import DEFAULT_GAME_SCRIPT
from session import update_events, update_status

LOGGER = logging.getLogger(__name__)

BACKEND_DIR: Path = Path(__file__).resolve().parent
PROJECT_ROOT: Path = BACKEND_DIR.parent
DOCKERFILE_PATH: str = "container/Dockerfile"
IMAGE_TAG: str = "vibe-agent:latest"
EVENTS_IN_CONTAINER: str = "/app/poc/build/events.json"
RUN_TIMEOUT_SECONDS: int = 60


def _docker_client() -> docker.DockerClient:
    """Create a Docker SDK client using environment configuration."""
    return docker.from_env()


def ensure_image() -> None:
    """
    Build the runner image once if it does not exist.

    The image is tagged ``vibe-agent:latest`` and built from the repository root
    with ``container/Dockerfile`` so both ``poc/`` and ``pocketpy/`` can be copied.
    """
    client = _docker_client()
    try:
        client.images.get(IMAGE_TAG)
        LOGGER.info("Docker image %s already exists; skipping build.", IMAGE_TAG)
        return
    except ImageNotFound:
        LOGGER.info("Building Docker image %s ...", IMAGE_TAG)
    try:
        _, logs = client.images.build(
            path=str(PROJECT_ROOT),
            dockerfile=DOCKERFILE_PATH,
            tag=IMAGE_TAG,
            rm=True,
            pull=False,
        )
        for line in logs:
            msg = line.get("stream")
            if msg:
                LOGGER.debug(msg.rstrip())
    except (BuildError, APIError, DockerException):
        LOGGER.exception("Failed to build Docker image %s.", IMAGE_TAG)
        raise


def _extract_file_from_archive(bits: bytes, filename: str) -> bytes:
    """Extract one file payload from a tar archive returned by ``get_archive``."""
    with tarfile.open(fileobj=io.BytesIO(bits), mode="r:*") as tar:
        for member in tar.getmembers():
            if Path(member.name).name != filename:
                continue
            fileobj = tar.extractfile(member)
            if fileobj is None:
                break
            return fileobj.read()
    raise FileNotFoundError(f"{filename} not found in container archive")


def run_poc_and_store_events(session_id: str) -> list[dict[str, Any]]:
    """
    Run one container for the session, read ``events.json`` via ``get_archive``,
    persist events JSON into SQLite, and return parsed events.

    On failure (timeout, missing file, Docker error, parse error), logs the error,
    updates session status to ``failed``, and returns an empty list.
    """
    container_name = f"vibe-agent-{session_id}".replace("_", "-")
    container = None
    try:
        client = _docker_client()
    except Exception:
        LOGGER.exception("Docker client initialization failed for session %s.", session_id)
        update_status(session_id, "failed")
        return []
    try:
        container = client.containers.run(
            image=IMAGE_TAG,
            name=container_name,
            detach=True,
            working_dir="/app/poc/build",
        )
        try:
            container.wait(timeout=RUN_TIMEOUT_SECONDS)
        except Exception:
            LOGGER.exception("Container %s timed out; killing it.", container_name)
            try:
                container.kill()
            except Exception:
                LOGGER.exception("Failed to kill timed out container %s.", container_name)
            update_status(session_id, "failed")
            return []

        try:
            stream, _ = container.get_archive(EVENTS_IN_CONTAINER)
            archive_bytes = b"".join(stream)
            data_bytes = _extract_file_from_archive(archive_bytes, "events.json")
        except Exception:
            LOGGER.exception("Could not read %s from container %s.", EVENTS_IN_CONTAINER, container_name)
            update_status(session_id, "failed")
            return []

        try:
            parsed = json.loads(data_bytes.decode("utf-8"))
            if not isinstance(parsed, list):
                raise ValueError("events.json must contain a JSON array")
        except Exception:
            LOGGER.exception("Invalid events.json payload from container %s.", container_name)
            update_status(session_id, "failed")
            return []

        update_events(session_id, json.dumps(parsed, ensure_ascii=False))
        update_status(session_id, "completed")
        return parsed
    except Exception:
        LOGGER.exception("Docker runner failed for session %s.", session_id)
        update_status(session_id, "failed")
        return []
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except Exception:
                LOGGER.exception("Failed to remove container %s.", container_name)
