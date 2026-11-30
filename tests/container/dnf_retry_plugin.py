"""A dnf plugin for one case of the container test (spec 001), and nothing else.

tests/container/converge.sh copies this file into dnf's plugin directory in
the container, with dnf_retry_plugin.conf, for the case "a package task that
loses its downloads", and turns it off after it. It never reaches a head node.

On 2026-11-27 the account's patch scan ran "dnf clean all" while a head
node's package update was installing what it had just downloaded, and the
update failed on a package file that was no longer there
(FileNotFoundError: [Errno 2] No such file or directory: '/var/cache/dnf/...').
This plugin does the same, on purpose and once. When the case has armed it
(its marker file holds "armed"), it wraps the dnf Base's download_packages:
the packages are downloaded as usual, and then their files are deleted, before
dnf reads them again to check their signatures. It writes what it deleted
into the marker, which disarms it, so the task's next attempt downloads them
again and succeeds, which is what the case checks.

Unarmed, the plugin changes nothing: a removal, or any other dnf run in the
container, passes through it untouched.

Why not dnf's pre_transaction hook: dnf runs it after it has read the
packages' headers, so a deletion there fails in rpm's own callback
("python callback ??? failed") rather than as the node failed. Found while
writing this case, 2026-11-29.
"""

from __future__ import annotations

import logging
from pathlib import Path

import dnf  # pyright: ignore[reportMissingImports] (the container's, not the host's)

MARKER = Path("/var/tmp/csis-take-downloads.done")
CACHE = "/var/cache/dnf/"

logger = logging.getLogger("dnf.plugin")


def armed() -> bool:
    """Whether the case has armed the plugin for the next download."""
    return MARKER.exists() and MARKER.read_text().strip() == "armed"


class TakeDownloads(dnf.Plugin):
    """Delete a transaction's downloaded packages, once each time it is armed."""

    name = "csis_take_downloads"

    def __init__(self, base, cli) -> None:
        """Wrap the Base's download, when armed."""
        super().__init__(base, cli)
        if not armed():
            return
        download = base.download_packages

        def download_then_take(packages, *args, **kwargs):
            result = download(packages, *args, **kwargs)
            taken = [Path(package.localPkg()) for package in packages]
            taken = [path for path in taken if str(path).startswith(CACHE) and path.exists()]
            if taken and armed():
                for path in taken:
                    path.unlink()
                MARKER.write_text("\n".join(str(path) for path in taken) + "\n")
                logger.info("csis_take_downloads: deleted %s", ", ".join(str(path) for path in taken))
            return result

        base.download_packages = download_then_take
