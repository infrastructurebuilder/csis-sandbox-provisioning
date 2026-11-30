# Recorded results of dnf tasks

What a failed `ansible.builtin.dnf` task registers, one JSON file each, for
`tests/test_dnf_retries.py`'s pattern test (spec 001). The test matches
`group_vars/all.yml`'s `sandbox_dnf_retry_on` against each file as JSON, the
way the tasks' `until` does with `to_json` and `search`, and holds which are
retried and which are not.

| File | Retried | Source |
| --- | --- | --- |
| `node-2026-11-27.json` | yes | The failure of 2026-11-27 on Cloud-Sandbox's spec 004 head node. Only its last line was kept, in that spec's tasks: the `FileNotFoundError` naming the package dnf had downloaded into `/var/cache/dnf/`. The result is rebuilt around that line in the shape ansible-core 2.16 gives an exception the module does not catch (`MODULE FAILURE`, the traceback in `module_stderr`); the traceback's other lines are illustrative. |
| `lock.json` | yes | ansible-core 2.16's own message, `module_utils/yumdnf.py` L153 (`wait_for_lock`). |
| `container-plugin.json` | yes, if present | The failure the container test's dnf plugin produces (spec 001's T008), recorded only if its text differs from the node's. |
| `missing-package.json` | no | The dnf module's result for a package no repository has (`modules/dnf.py`: "Failed to install some of the specified packages", with dnf's "No package … available."). |
| `repository-down.json` | no | The shape of dnf's message for a repository whose metadata cannot be fetched ("Failed to download metadata for repo …"). |
| `bad-signature.json` | no | The dnf module's message for a package whose signature does not verify (`modules/dnf.py`: "Failed to validate GPG signature for …"). |
| `depsolve.json` | no | The dnf module's message for a dependency that cannot be solved (`modules/dnf.py`: "Depsolve Error occurred: …"). |
