# Implementation Plan: A package install that loses its downloads to another dnf tries again

**Branch**: `feature/dnf-retries` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-dnf-retries/spec.md`

## Summary

Every task of the playbooks that installs, updates or removes packages
through dnf (fourteen `ansible.builtin.dnf` tasks and the two steps that run
AWS's EFA installer, [research R1](research.md#r1-which-tasks-install-update-or-remove-packages-through-dnf))
gets Ansible's own `retries`, `delay` and `until`. The `until` stops at once
on a success, and on any failure whose result does not match a regular
expression of the kinds another dnf causes (a downloaded package missing
from `/var/cache/dnf/`, the module's lock message): those are retried, up to
four more times, thirty seconds apart; anything else fails on its first
attempt with dnf's message ([R2](research.md#r2-how-ansible-retries-a-task-and-what-ends-it),
[R3](research.md#r3-telling-a-failure-another-dnf-caused-from-a-real-one)).
The three settings live in `group_vars/all.yml` and nowhere else. A
structure test holds every package task to the form; a pattern test holds
the expression to the recorded failures; and the container test makes a
package task's first attempt lose its downloads exactly as the node's did,
with a dnf plugin of the test's own, and sees the second attempt succeed, ten
times out of ten ([R5](research.md#r5-how-a-test-shows-a-retry-happening)).
It goes out as 0.0.12.

## Technical Context

**Language/Version**: YAML for Ansible (ansible-core 2.16, which RHEL 10
ships and the unit's tools pin: 2.16.20 in `.venv`); Python 3.12 for the
tests and for the container's dnf plugin; Bash for the container test

**Primary Dependencies**: ansible-core's `ansible.builtin.dnf` module and its
task keywords `retries`, `delay`, `until`; dnf 4 (`python3-dnf`) on RHEL 10
and AlmaLinux 10, and its plugin interface (a `dnf.Plugin` that wraps the
Base's `download_packages`, research R5) for the container case

**Storage**: none

**Testing**: pytest in `just test` (the structure, pattern and variables
tests; the form test of `docs/LIVE-PROOF.md`); the container test in
`just full-test` (the plugin, missing-package and lock cases; the second
apply and check mode as today); ansible-lint at its production profile

**Target Platform**: RHEL 10 head nodes on AWS; the AlmaLinux 10 container

**Project Type**: a change to the tasks of a playbook repository

**Performance Goals**: no change to a run with no interference; a run that
meets the scan pays at most about two minutes of waiting per task

**Constraints**: AWS only for SC-002's head node, in the `noaa` account's
us-east-2, new resources only, removed after; a real failure still fails on its first attempt and within
3 minutes (SC-003); the account's associations are not touched (FR-008); no
task's behaviour changes but for the retry (principle I)

**Scale/Scope**: sixteen tasks in five roles and one playbook; three
variables; three tests; one container case; three documents

No unknowns remain: each was settled in [research.md](research.md), from the
code and from ansible-core's source.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
| --- | --- | --- |
| I. Held to the script it translates | The retry is a deliberate difference from the script, which runs each `dnf install` once. It is recorded where it is made: a `# New:` line on each of the sixteen tasks under its unchanged `# Replaces` line, and the full account in `group_vars/all.yml` (R7). The tasks' module arguments do not change, so the parity tests stand. | Pass |
| II. A repeat run changes nothing, and says so | `retries` changes neither what a task does nor how it reports a change. A run with no interference succeeds on the first attempt; the container's second apply and check mode keep proving it (FR-004). | Pass |
| III. A site's values are variables | The bounds and the kinds are three variables a site may override, with no site value in a role (FR-003). | Pass |
| S1. Acceptance tests run through the Justfile | Every new check is in `just test` or `just full-test`; none needs a new target unless ten container runs make the full test too slow (R5), in which case the target is added to the Justfile. | Pass |
| S2. The operator decides | The one question, what SC-002 waits for, was asked and answered on 2026-11-29 (a head node of its own) and recorded in the spec. Merge, push, the release 0.0.12 and every AWS step only on the operator's word. No secret involved. | Pass |
| S3. A copied file | `exportit/sandbox-provisioning.map` says `owned`: the roles change here. | Pass |
| S4. Nothing goes toward `ioos` | Nothing does. | Pass |
| Development Workflow | A spec of this repository: the work is within it. The first-boot template's own dnf step is `csis-sandbox-terraform`'s, recorded as a finding in Cloud-Sandbox's `REMINDERS.md`, not changed. | Pass |

Re-checked after the design (data model, contract, quickstart): unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/001-dnf-retries/
├── spec.md
├── plan.md                    # this file
├── research.md                # R1 to R8
├── data-model.md              # the settings, the task's form, an attempt's result
├── quickstart.md
├── contracts/
│   └── package-tasks.md       # what a site is promised, and what holds it
├── checklists/requirements.md
└── tasks.md                   # /speckit-tasks
```

### Source Code (repository root)

```text
group_vars/all.yml                        # + sandbox_dnf_retries, _delay, _retry_on, and why
roles/base_system/tasks/main.yml          # seven package tasks: register, retries, delay, until
roles/intel_oneapi/tasks/main.yml         # two
roles/jupyterhub/tasks/main.yml           # one
roles/efa_driver/tasks/main.yml           # two dnf tasks and the two installer steps
roles/fsx_lustre_client/tasks/main.yml    # one
ufs-stack.yml                             # one
tests/test_dnf_retries.py                 # new: the structure, pattern and variables tests (R6)
tests/dnf_results/                        # new: the recorded results the pattern test reads
tests/container/dnf_retry_plugin.py       # new: the test's dnf plugin (R5)
tests/container/dnf-retry.yml             # new: the play the container case runs
tests/container/converge.sh               # + the three cases, after the second apply
tests/test_live_proof_form.py             # box B2's new version
docs/LIVE-PROOF.md                        # box B2: retries told apart from failures, and counted
DEPLOYMENT.md                             # "Following the installation": what a retry looks like
specs/README.md                           # 001's state
pyproject.toml, uv.lock                   # version 0.0.12, at the release

Cloud-Sandbox (recorded there, after the merge)
├── exportit/sandbox-provisioning         # the submodule's new develop commit
├── exportit/cloud-sandbox/units.toml     # sandbox-provisioning 0.0.12 (csis-cloud-sandbox)
└── exportit/REMINDERS.md                 # the first boot's own dnf step, csis-sandbox-terraform's
```

**Structure Decision**: the retry is written on each task, where its
`# Replaces` line already is, with its settings in the one place the
playbooks keep a site's values. The container case's play and plugin sit
beside `converge.sh`, which copies them in, as its other cases do.

## Order of the work

1. **Tests first**, seen to fail: the structure test (fails on all sixteen
   tasks), the variables test (fails: no settings), the pattern test (fails:
   no `sandbox_dnf_retry_on`), the container case (fails: no retry, the
   first attempt's failure ends the task).
2. **The settings**, then **the sixteen tasks**, each with its `# New:` line;
   `just test`.
3. **The documents**: `group_vars/all.yml`'s account, `DEPLOYMENT.md`,
   `docs/LIVE-PROOF.md` box B2 and its form test; `just test`.
4. `just full-test`: the three container cases and principle II's proofs.
5. On the operator's word: merge, version 0.0.12, tag, push; Cloud-Sandbox
   records the commit, `units.toml` names 0.0.12, `REMINDERS.md` gains the
   first-boot finding.
6. **On AWS**, each step on the operator's word: a head node of this
   spec's own at 0.0.12 (`docs/LIVE-PROOF.md` stages A and B), box B2's
   `failed=0` and its count of retries (SC-002), then stage E, the node
   removed and the network checked unchanged.

## Complexity Tracking

None. No principle is broken.

## For the operator

- **Decided 2026-11-29: SC-002 has a head node of this spec's own** (the
  spec's Clarifications). After the release 0.0.12, a head node is booted
  at it by `docs/LIVE-PROOF.md`'s stages A and B, in a Cloud-Sandbox working
  copy of `csis-sandbox-terraform`'s `proof/` with a prefix of its own; box B2
  checks `failed=0` and counts the retries; stage E removes it, the network
  checked unchanged. About half an hour of a node. Each AWS step waits for
  the operator's word and a fresh session. The node may show no retry (the
  scan cannot be timed); `failed=0` meets SC-002, and the container case is
  what proves the retry itself. The spec is complete only after the node is
  removed.
- **One node, once, at the end.** All the iterating is local: `just test`
  (about a minute) and `just full-test` (the container, about an hour and a
  half), where the retry itself is proved. The node is booted only after
  those pass, the branch is merged and 0.0.12 is tagged, because a first
  boot clones a tag. A node is booted again only if its first boot fails:
  then the fix is made and tagged, and the node replaced, as box B2 says.
- **The EFA installer is included** (R1): it installs with dnf inside, so
  FR-001 covers it. If its output does not carry dnf's message, its retry
  never fires, and it fails as it does today; nothing gets worse.
- **A held lock makes a task wait, not fail** (R3): dnf 4 waits for the other
  process itself, and ansible-core 2.16's dnf module never uses its
  `lock_timeout`. So the lock half of User Story 1 holds by dnf's own
  waiting; the container's lock case shows it.
- **`docs/LIVE-PROOF.md` box B2 changes**: its grep for `FAILED` would count
  a retry that went on as a failure (R7).
