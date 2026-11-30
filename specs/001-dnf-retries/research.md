# Research: A package install that loses its downloads to another dnf tries again

The questions the plan had to answer before design, each with what was
decided, why, and what else was weighed. The sources are the code as it is
on `develop` (`55a17f1`, release 0.0.11) and ansible-core 2.16.20, the version
the unit's tools install (its `.venv`), read where cited.

## R1. Which tasks install, update or remove packages through dnf

**Decision**: fourteen `ansible.builtin.dnf` tasks and the two steps that run
AWS's EFA installer, sixteen in all:

| Where | Task | Line |
| --- | --- | ---: |
| `roles/base_system/tasks/main.yml` | Update every installed package (the one that failed on 2026-11-27) | 56 |
| | Add the EPEL repository | 65 |
| | Install the Red Hat update client for AWS | 86 |
| | Install the base packages | 93 |
| | Install Python development files, pip and jq | 108 |
| | Install the AWS Systems Manager agent | 133 |
| | Install environment modules | 200 |
| `roles/intel_oneapi/tasks/main.yml` | Install the LLVM packages the script installs first | 15 |
| | Install the Intel compilers, MKL and MPI | 21 |
| `roles/jupyterhub/tasks/main.yml` | Install nginx | 18 |
| `roles/efa_driver/tasks/main.yml` | Install what the driver build needs | 6 |
| | Install the AWS libfabric package | 86 |
| | Install the driver without AWS's libfabric and Open MPI (`efa_installer.sh -y --minimal`) | 70 |
| | Install the driver with AWS's libfabric and Open MPI (`efa_installer.sh -y`) | 93 |
| `roles/fsx_lustre_client/tasks/main.yml` | Install the Lustre client | 37 |
| `ufs-stack.yml` | Install the packages spack-stack's build needs | 339 |

**Rationale**: the spec's list (base_system seven, intel_oneapi two,
jupyterhub one, efa_driver two, fsx_lustre_client one) is confirmed, and two
kinds of task are added to it:

- `ufs-stack.yml`'s package task, written after the spec (Cloud-Sandbox's
  spec 004). It runs by hand, usually long after the account's scan, but it
  is a dnf task of these playbooks (FR-001), and FR-005's test would find it.
- The two EFA installer steps. They are `ansible.builtin.command` tasks, but
  AWS's installer installs its packages with dnf, so they meet the same race
  (FR-001 says "through dnf", not "through the dnf module").

**Not included, and why**:

- `base_system`'s `dnf -q repolist --enabled` and `dnf config-manager
  --set-enabled`: they read or change the repositories' settings and install
  nothing.
- `node-image.yml`'s `dnf clean all`: it removes the cache before the image
  is made, as the script does; it installs nothing.
- The first boot's `dnf install git ansible-core`, which is
  `csis-sandbox-terraform`'s (its `init_template.ansible.tpl`): out of this
  spec's scope (the spec's edge case). It is recorded as a finding for that
  unit in Cloud-Sandbox's `exportit/REMINDERS.md` (a task of this spec).

**Alternatives considered**: covering only `base_system`, where the failure
happened. Rejected by User Story 3: the race is decided by timing, and the
first boot runs `efa_driver`, `intel_oneapi` and the rest within the minutes
the account's associations take.

## R2. How Ansible retries a task, and what ends it

**Decision**: each task gets `register`, `retries`, `delay` and `until`, the
last in the form

```yaml
until: <result> is succeeded or not (<result> | to_json is search(sandbox_dnf_retry_on))
```

**Rationale**, from ansible-core 2.16.20's `executor/task_executor.py`
(L627 to L796):

- `retries: N` gives up to N + 1 attempts: the first, then N retries
  (`retries = 1 + max(0, task.retries)`).
- After each attempt, `until` is evaluated. When it is true the loop stops
  and the attempt's result is the task's result as it is: a failed attempt
  that ends the loop fails the task with its own message. When it is false,
  Ansible prints `FAILED - RETRYING: [host]: <task> (N retries left).`,
  sleeps `delay` seconds and runs the task again.
- When every attempt is used, the task fails with the last attempt's result.
- The result carries `attempts`, the number of attempts made, which the
  tests read.

So the `until` above stops at once on a success, stops at once on a failure
that is not of a kind another dnf causes (that failure is the task's, with
dnf's message: FR-002), and retries only the kinds R3 names.

**Alternatives considered**:

- `retries` without `until`, which in 2.16 retries until the attempt
  succeeds (`until` defaults to `not result.failed`). Rejected: it retries
  every failure, a missing package included, which FR-002 allows only if
  the kinds cannot be told apart. R3 shows they can.
- `module_defaults` for the dnf module: it sets a module's arguments, not a
  task's keywords; `retries` and `until` cannot be set that way.
- One included task file that every role calls with its package list
  (`include_tasks: dnf.yml`): one place for the keywords, but each role's
  task would lose its own name, its `when`, its `# Replaces` comment and its
  parity test's handle on it, and loops over includes are slower. Rejected
  for the traceability principle (I) and FR-007.
- A test plugin in the repository (`test_plugins/`) deciding the kind in
  Python. It would work, but it brings a new kind of code to a repository of
  YAML and tests, and a regular expression in `group_vars/all.yml` does the
  same with Ansible's own `search` test.

## R3. Telling a failure another dnf caused from a real one

**Decision**: a failure is retried when its result, as JSON, matches
`sandbox_dnf_retry_on`, by default:

```text
No such file or directory: '/var/cache/dnf/|lockfile is held by another process
```

**Rationale**:

- **The downloads taken away.** On 2026-11-27 the task failed with
  `FileNotFoundError: [Errno 2] No such file or directory:
  '/var/cache/dnf/rhel-10-appstream-rhui-rpms-…/packages/python3-policycoreutils-3.11-1.el10.noarch.rpm'`.
  The dnf module catches `dnf.exceptions.Error` and its subclasses
  (`modules/dnf.py`, from L1251), not `OSError`, so this error leaves the
  module as a traceback: Ansible reports `MODULE FAILURE`, with the traceback
  in the result's `module_stderr`. Matching the whole result as JSON, rather
  than its `msg`, finds it wherever dnf or the module puts it (`msg`,
  `module_stderr`, `failures`, `results`). A path in dnf's own cache, not
  found, is something only another process can cause: dnf put it there
  moments before.
- **The lock.** In 2.16 the dnf module defines `lock_timeout` but never
  waits on it (`wait_for_lock`, in `module_utils/yumdnf.py`, is not called
  from `modules/dnf.py`): dnf's own library takes the lock. dnf 4's lock
  (`dnf/lock.py`) waits for a live process that holds it ("Waiting for
  process with pid … to finish") and takes a lock whose process is gone. So
  a held lock makes a task wait, not fail, which is the spec's edge case
  ("dnf may wait for the lock on its own"). The module's own message,
  `dnf lockfile is held by another process`, is in the pattern for the day a
  later ansible-core calls `wait_for_lock`; until then it matches nothing.
- **The real failures do not match.** A package no repository has fails the
  module with `msg: Failed to install some of the specified packages` and
  `failures: ["No package … available."]`; a repository that is down with
  `Failed to download metadata for repo '…'`; a bad signature with
  `Failed to validate GPG signature for …`. None names a missing file under
  `/var/cache/dnf/`, so none is retried, and each fails on its first attempt
  (SC-003: well within 3 minutes).
- **The EFA installer** prints dnf's output as it runs; a failure of its
  dnf has the same text in the step's `stdout` or `stderr`. If it does not,
  the step is not retried and fails as it does today: the change cannot make
  that step worse.

The pattern is a variable, so a site that meets another kind can widen it
(principle III), and the unit tests hold the default against each recorded
message.

**Alternatives considered**:

- Matching only `msg`: misses the traceback, which is the failure seen.
- Retrying every failure (FR-002's fallback): not needed, since the kinds can
  be told apart; and it would make a missing package take the whole retry
  budget (about two and a half minutes) to fail.
- Including `Failed to download packages`: a download that fails is as often
  a repository that is down as a cache that was cleaned, and the spec says a
  repository that is down must fail. Left out; a site may add it.

**dnf 4, not dnf 5**: RHEL 10 and AlmaLinux 10 ship dnf 4 (`python3-dnf`), and
ansible-core's `dnf` module drives it; the `dnf5` module is not used. The
messages above are dnf 4's.

## R4. The bounds

**Decision**: `sandbox_dnf_retries: 4` and `sandbox_dnf_delay: 30` (seconds),
in `group_vars/all.yml`: up to five attempts, the last starting about two
minutes after the first failed.

**Rationale**: the patch scan seen on 2026-11-27 ran from about 11:39:43
(the agent registered) to its `dnf clean all` at 11:40:17, under a minute;
the inventory association runs once beside it. A first retry 30 seconds
after the failure lands after a scan of that length, and four retries give
two minutes of margin for a slower one. A failure that is not retried (R3)
ends on its first attempt, so the bound on a real failure (SC-003, 3
minutes) is met by the classification, not by the retry budget. A site may
change both (FR-003, principle III).

**Alternatives considered**: three retries of ten seconds (40 seconds in all:
too close to the one scan seen); ten retries of a minute (a cache that keeps
vanishing for ten minutes is not a race, and the operator would wait that
long to learn it).

## R5. How a test shows a retry happening

**Decision**: in the container test (`just full-test`), a dnf plugin of the
test's own makes a package task's first attempt lose its downloads exactly
as the node's did, and the task's second attempt succeeds:

- A plugin file in dnf 4's plugin directory, with its `.conf` enabled,
  copied into the container by `tests/container/converge.sh` for this case
  and turned off after it. When the case has armed it (its marker file holds
  `armed`), it wraps the dnf Base's `download_packages` as dnf constructs it:
  the packages are downloaded as usual, and then their files under
  `/var/cache/dnf/` are deleted, before dnf opens them again for the
  signature check. That is where the node's `FileNotFoundError` came from
  (`_sig_check_pkg`, `dnf/rpm/miscutils.py`'s `checkSig`), and where the
  plugin's comes from. It writes what it deleted into the marker, which
  disarms it; unarmed, it changes nothing.
- *As planned, and changed at implementation (T005):* a `pre_transaction`
  hook. dnf runs it after it has read the packages' headers, so a deletion
  there fails in rpm's own callback (`TypeError: 'NoneType' object cannot be
  interpreted as an integer`, `python callback ??? failed`), which names no
  file and is not the node's failure. That later window is not retried; it is
  a reminder in Cloud-Sandbox's `REMINDERS.md`.
- The dnf module loads plugins (`base.init_plugins`, `modules/dnf.py` L648)
  and calls `download_packages` and then `do_transaction`
  (L1217, L1249), so the wrapped download runs inside the module, as the account's
  `dnf clean all` did on the node.
- A play of the test's own installs one small package that is not yet
  installed, with the retry keywords as the roles have them (the structure
  test of FR-005 holds that every role's task has them in exactly that
  form), and the case checks: the task succeeded; `attempts` is 2; the
  output shows `FAILED - RETRYING`; the package is installed. Run ten times,
  for SC-001's 10 out of 10, by a loop in the case (the package removed
  between runs), or once in `just full-test` and ten times by a target of
  its own if ten runs make the full test too slow (decided in the tasks).
- The same play then asks for a package that does not exist: the task fails
  on its first attempt (`attempts` 1), with dnf's message naming it, in
  under 3 minutes (SC-003).
- A third run holds dnf's metadata lock with a live process for twenty
  seconds (a `*_lock.pid` file naming a `sleep`): the task waits, then
  succeeds on its first attempt (User Story 1, scenario 2; R3's finding that
  dnf waits).

The error text the plugin produces is recorded at implementation, and the
unit test of R6 gains it if it differs from the node's.

**Alternatives considered**:

- Running `dnf clean packages` in a loop beside the install: a race, which
  cannot give 10 out of 10.
- Only a unit test of the pattern: it shows the classification, not a retry;
  FR-006 asks for a retry happening.
- Doing it on a head node: the account's scan cannot be timed, and the
  container is where principle II's proofs already run.

## R6. The tests that need no container

**Decision**, in `just test`:

- **The structure test** (FR-005): every task of the playbooks and roles
  whose module is `ansible.builtin.dnf` (or `dnf`), and every task that runs
  `efa_installer.sh`, registers its result and has `retries: "{{
  sandbox_dnf_retries }}"`, `delay: "{{ sandbox_dnf_delay }}"` and the
  `until` of R2 naming its own result. A dnf task added later without them
  fails `just test` (SC-004). It also holds that the list it finds is R1's
  sixteen, so that a task it misses is noticed.
- **The pattern test** (R3): the default `sandbox_dnf_retry_on`, applied with
  Python's `re.search` (which Ansible's `search` test uses) to each recorded
  result as JSON, matches the node's `MODULE FAILURE` with its
  `FileNotFoundError` and the module's lock message, and matches none of: a
  missing package, a repository that is down, a bad signature, a depsolve
  error.
- **The variables test**: `sandbox_dnf_retries`, `sandbox_dnf_delay` and
  `sandbox_dnf_retry_on` are defined once, in `group_vars/all.yml`, and no
  role or playbook sets them.

## R7. The difference from the script, and where it is recorded

**Decision**: the script runs each `dnf install` once, and fails or carries
on as `set -e` decides. The retry is a deliberate difference (principle I),
recorded:

- once, fully, in `group_vars/all.yml` above the three variables: what is
  retried, why, the bounds, and the spec;
- on each changed task, a line `# New: retried when another dnf takes its
  downloads (sandbox_dnf_*, spec 001)` under its `# Replaces` line, which
  `tests/test_traceability.py` accepts beside it;
- in `DEPLOYMENT.md`'s "Following the installation", which says what a
  failure in `site.yml` looks like: a retry prints `FAILED - RETRYING` and
  goes on, and is not a failure;
- in `docs/LIVE-PROOF.md`'s box B2, which today greps `setup.log` for
  `FAILED` and says "A `FAILED` line names the step that stopped". A retry's
  `FAILED - RETRYING` line would match it on a boot that ended `failed=0`.
  The box's grep leaves retries out (or the text says how to tell them
  apart), the box's version is raised, and `tests/test_live_proof_form.py`
  holds it. A retry on a proof node is SC-002's evidence, so the box also
  says to count them.

## R8. Release

**Decision**: the change goes out as `csis-sandbox-provisioning` 0.0.12, on
the operator's word, named in Cloud-Sandbox's `units.toml` (as 0.0.3 to
0.0.11 were). SC-002 is checked on a head node of this spec's own, booted
at 0.0.12 after the release and removed after its first boot (the operator,
2026-11-29; the spec's Clarifications).
