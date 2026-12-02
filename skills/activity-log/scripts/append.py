#!/usr/bin/env python3
"""Append one JSON event to an owner-controlled activity log."""

import json
import os
from pathlib import Path
import stat
import sys


def main() -> None:
    if (
        not hasattr(os, "O_NOFOLLOW")
        or not hasattr(os, "O_DIRECTORY")
        or os.open not in os.supports_dir_fd
    ):
        raise RuntimeError("Safe appends require POSIX no-follow and directory FD support")

    event = json.load(sys.stdin)
    if not isinstance(event, dict):
        raise ValueError("Expected one JSON event object")
    path = Path(
        os.environ.get("ACTIVITY_LOG_PATH") or "~/.copilot/activity-log.jsonl"
    ).expanduser()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError("Log directory must be owned by you and not writable by others")
        fd = os.open(
            path.name,
            os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600,
            dir_fd=directory,
        )
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_nlink != 1
            ):
                raise ValueError("Log must be an owned, regular file with one link")
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8", closefd=False) as log:
                log.write(json.dumps(event, separators=(",", ":")) + "\n")
        finally:
            os.close(fd)
    finally:
        os.close(directory)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"activity-log: {error}")
