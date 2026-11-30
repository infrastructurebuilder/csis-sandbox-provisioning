"""Package tasks retry when another dnf takes their downloads (spec 001).

On 2026-11-27 the first boot of Cloud-Sandbox's spec 004 head node failed a
minute in: the account's patch scan ran `dnf clean all` while base_system's
update was installing what it had just downloaded. Every task that installs,
updates or removes packages through dnf now retries a failure of that kind,
and only of that kind, with the three settings of group_vars/all.yml.

- The variables test: the settings are defined once, in group_vars/all.yml.
- The pattern test: sandbox_dnf_retry_on retries the kinds another dnf
  causes, and none of the real failures (tests/dnf_results/).
- The structure test: every package task has the retry, in one form.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from support import UNIT

GROUP_VARS = UNIT / "group_vars" / "all.yml"
SETTINGS = ("sandbox_dnf_retries", "sandbox_dnf_delay", "sandbox_dnf_retry_on")
PLAYBOOKS = [
    UNIT / name
    for name in (
        "site.yml",
        "node-image.yml",
        "users.yml",
        "jupyterhub.yml",
        "push-build-cache.yml",
        "ufs-stack.yml",
    )
]
TASK_FILES = sorted(UNIT.glob("roles/*/tasks/*.yml"))


def group_vars() -> dict:
    return yaml.safe_load(GROUP_VARS.read_text())


# ---------------------------------------------------------------------------
# The variables test
# ---------------------------------------------------------------------------


def test_the_retry_settings_are_defined_in_group_vars() -> None:
    values = group_vars()
    assert values.get("sandbox_dnf_retries") == 4
    assert values.get("sandbox_dnf_delay") == 30
    assert values.get("sandbox_dnf_retry_on") == (
        "No such file or directory: '/var/cache/dnf/|lockfile is held by another process"
    )
    re.compile(values["sandbox_dnf_retry_on"])


def test_the_retry_settings_are_integers_of_zero_or_more() -> None:
    values = group_vars()
    for name in ("sandbox_dnf_retries", "sandbox_dnf_delay"):
        assert isinstance(values.get(name), int), name
        assert values[name] >= 0, name


def set_in(path: Path) -> set[str]:
    """The settings a role's or playbook's file sets, as a key of its own."""
    found = set()
    for line in path.read_text().splitlines():
        for name in SETTINGS:
            if re.match(rf"^\s*{name}\s*:", line):
                found.add(name)
    return found


def test_no_role_or_playbook_sets_the_retry_settings() -> None:
    files = [*UNIT.glob("roles/**/*.yml"), *PLAYBOOKS]
    setting = {str(path.relative_to(UNIT)): set_in(path) for path in files}
    assert {name: found for name, found in setting.items() if found} == {}


# ---------------------------------------------------------------------------
# The pattern test
# ---------------------------------------------------------------------------

RESULTS = UNIT / "tests" / "dnf_results"
RETRIED = {"node-2026-11-27.json", "lock.json", "container-plugin.json"}
NOT_RETRIED = {"missing-package.json", "repository-down.json", "bad-signature.json", "depsolve.json"}


def recorded() -> dict[str, str]:
    """Each recorded result, as the JSON Ansible's to_json makes of it."""
    return {
        path.name: json.dumps(json.loads(path.read_text()), sort_keys=True)
        for path in sorted(RESULTS.glob("*.json"))
    }


def test_every_recorded_result_is_classified() -> None:
    assert set(recorded()) - RETRIED - NOT_RETRIED == set()
    assert set(recorded()) >= NOT_RETRIED
    assert {"node-2026-11-27.json", "lock.json"} <= set(recorded())


def test_the_kinds_another_dnf_causes_are_retried() -> None:
    pattern = group_vars()["sandbox_dnf_retry_on"]
    for name, text in recorded().items():
        if name in RETRIED:
            assert re.search(pattern, text), name


def test_a_real_failure_is_not_retried() -> None:
    pattern = group_vars()["sandbox_dnf_retry_on"]
    for name, text in recorded().items():
        if name in NOT_RETRIED:
            assert not re.search(pattern, text), name


# ---------------------------------------------------------------------------
# The structure test
# ---------------------------------------------------------------------------

# Spec 001's research R1: every task that installs, updates or removes
# packages through dnf, by file and name. A new one is added here on purpose.
PACKAGE_TASKS = {
    ("roles/base_system/tasks/main.yml", "Update every installed package"),
    ("roles/base_system/tasks/main.yml", "Add the EPEL repository"),
    ("roles/base_system/tasks/main.yml", "Install the Red Hat update client for AWS"),
    ("roles/base_system/tasks/main.yml", "Install the base packages"),
    ("roles/base_system/tasks/main.yml", "Install Python development files, pip and jq"),
    ("roles/base_system/tasks/main.yml", "Install the AWS Systems Manager agent"),
    ("roles/base_system/tasks/main.yml", "Install environment modules"),
    ("roles/intel_oneapi/tasks/main.yml", "Install the LLVM packages the script installs first"),
    ("roles/intel_oneapi/tasks/main.yml", "Install the Intel compilers, MKL and MPI"),
    ("roles/jupyterhub/tasks/main.yml", "Install nginx"),
    ("roles/efa_driver/tasks/main.yml", "Install what the driver build needs"),
    ("roles/efa_driver/tasks/main.yml", "Install the AWS libfabric package"),
    ("roles/efa_driver/tasks/main.yml", "Install the driver without AWS's libfabric and Open MPI"),
    ("roles/efa_driver/tasks/main.yml", "Install the driver with AWS's libfabric and Open MPI"),
    ("roles/fsx_lustre_client/tasks/main.yml", "Install the Lustre client"),
    ("ufs-stack.yml", "Install the packages spack-stack's build needs"),
}
DNF_MODULES = ("ansible.builtin.dnf", "dnf")
COMMAND_MODULES = ("ansible.builtin.command", "command", "ansible.builtin.shell", "shell")


def tasks_of(entries: list) -> list[dict]:
    """Every task in a list of tasks, those inside blocks included."""
    found = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        if "block" in entry:
            for part in ("block", "rescue", "always"):
                found.extend(tasks_of(entry.get(part, [])))
        else:
            found.append(entry)
    return found


def all_tasks() -> list[tuple[str, dict]]:
    """Every task of the roles and the playbooks, with the file it is in."""
    found = []
    for path in TASK_FILES:
        name = str(path.relative_to(UNIT))
        found.extend((name, task) for task in tasks_of(yaml.safe_load(path.read_text())))
    for path in PLAYBOOKS:
        name = str(path.relative_to(UNIT))
        for play in yaml.safe_load(path.read_text()) or []:
            for section in ("pre_tasks", "tasks", "post_tasks"):
                found.extend((name, task) for task in tasks_of(play.get(section, [])))
    return found


def is_package_task(task: dict) -> bool:
    if any(module in task for module in DNF_MODULES):
        return True
    for module in COMMAND_MODULES:
        if module in task:
            arguments = task[module]
            text = json.dumps(arguments) if not isinstance(arguments, str) else arguments
            return "efa_installer.sh" in text
    return False


def package_tasks() -> list[tuple[str, dict]]:
    return [(name, task) for name, task in all_tasks() if is_package_task(task)]


def test_the_package_tasks_are_the_ones_research_r1_lists() -> None:
    assert {(name, task.get("name")) for name, task in package_tasks()} == PACKAGE_TASKS


def lacks_the_retry(file: str, task: dict) -> str | None:
    """What is wrong with a package task's retry, or None."""
    register = task.get("register")
    if not register:
        return "no register"
    wanted = {
        "retries": "{{ sandbox_dnf_retries }}",
        "delay": "{{ sandbox_dnf_delay }}",
        "until": f"{register} is succeeded or not ({register} | to_json is search(sandbox_dnf_retry_on))",
    }
    wrong = [key for key, value in wanted.items() if task.get(key) != value]
    if wrong:
        return "wrong or missing: " + ", ".join(wrong)
    used = [t for f, t in all_tasks() if f == file and t.get("register") == register]
    if len(used) != 1:
        return f"register {register} is used by {len(used) - 1} other task(s)"
    return None


def test_every_package_task_retries_in_one_form() -> None:
    problems = {
        f"{file}: {task.get('name')}": problem
        for file, task in package_tasks()
        if (problem := lacks_the_retry(file, task))
    }
    assert problems == {}


def test_no_task_touches_the_accounts_state_manager_associations() -> None:
    # Spec 001's FR-008: the account's associations are the account's.
    pattern = re.compile(r"amazon\.aws\.ssm_|aws\s+ssm\b.*association", re.IGNORECASE)
    files = [*TASK_FILES, *PLAYBOOKS]
    assert [str(path.relative_to(UNIT)) for path in files if pattern.search(path.read_text())] == []
