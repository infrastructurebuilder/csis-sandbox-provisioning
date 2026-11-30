---

description: "Task list for the package tasks' retries when another dnf takes their downloads"
---

# Tasks: A package install that loses its downloads to another dnf tries again

**Input**: Design documents from `specs/001-dnf-retries/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/package-tasks.md](contracts/package-tasks.md), [quickstart.md](quickstart.md)

**Done**: by the six conditions of the constitution's Development Workflow:
T027 to T042 are those conditions' tasks. Each task, when checked, gets a
record under it: what was done, and the evidence (a commit, a run, a count).

**Tests**: included, written first and seen to fail before the code they test
(FR-005 and FR-006 name them; constitution S1).

**AWS**: tasks marked **(AWS, asked)** wait for the operator's word and for a
fresh session: stop before each and say so (the operator's standing
instruction). They are SC-002's head node only, booted once, at 0.0.12.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 (a first boot survives the scan), US2 (a real failure still
  fails, and soon), US3 (every package task is covered)

## Path Conventions

From the repository root (`csis-sandbox-provisioning`, in Cloud-Sandbox at
`exportit/sandbox-provisioning/`). Tasks in Cloud-Sandbox name its paths from
its root.

---

## Phase 1: Setup

- [X] T001 On `feature/dnf-retries` (started from `develop` `55a17f1`, release 0.0.11), run `just init` and `just test`; record the test count (551 expected) and the installed `infrastructurebuilder.csis_spack` (0.0.5)
  - Done 2026-11-29: on `feature/dnf-retries` from `develop` `55a17f1` (0.0.11); `just init` ("Nothing to do"), the collection `infrastructurebuilder.csis_spack` 0.0.5 (`MANIFEST.json`); `just test` 551 passed (at `ae4167c`).
- [X] T002 [P] Write the recorded results the pattern test reads, one JSON file each, in `tests/dnf_results/`: `node-2026-11-27.json` (a `MODULE FAILURE` result whose `module_stderr` ends with the node's `FileNotFoundError: [Errno 2] No such file or directory: '/var/cache/dnf/rhel-10-appstream-rhui-rpms-a3d654160ef63c8a/packages/python3-policycoreutils-3.11-1.el10.noarch.rpm'`, the shape ansible-core 2.16 gives an uncaught exception: `failed`, `msg: "MODULE FAILURE\nSee stdout/stderr for the exact error"`, `module_stdout`, `module_stderr`, `rc: 1`), `lock.json` (`msg: "dnf lockfile is held by another process"`, the text of `module_utils/yumdnf.py` L153), `missing-package.json` (`msg: "Failed to install some of the specified packages"`, `failures: ["No package csis-no-such-package available."]`, `results: []`, `rc: 1`), `repository-down.json` (`msg` beginning `Failed to download metadata for repo 'epel'`), `bad-signature.json` (`msg` beginning `Failed to validate GPG signature for`), `depsolve.json` (`msg` beginning `Depsolve Error occurred:`); a `README.md` there saying each file's source (the node's log line, ansible-core's source, or dnf's message) and that the node's own result was not kept, so `node-2026-11-27.json` is rebuilt around its recorded line
  - Done 2026-11-29: `tests/dnf_results/`: `node-2026-11-27.json` (rebuilt: a `MODULE FAILURE` with the node's `FileNotFoundError` line in `module_stderr`), `lock.json`, `missing-package.json`, `repository-down.json`, `bad-signature.json`, `depsolve.json`, and a `README.md` saying each one's source and which are retried.

---

## Phase 2: Foundational (the settings every package task reads)

**Purpose**: the three variables of [data-model.md](data-model.md), in one place. Every story's tasks read them.

### Tests first

- [X] T003 Write `tests/test_dnf_retries.py`'s variables test: `group_vars/all.yml` defines `sandbox_dnf_retries` (an integer, "0 or more", default `4`), `sandbox_dnf_delay` (an integer, "0 or more", default `30`) and `sandbox_dnf_retry_on` (a string that compiles as a Python regular expression, default `No such file or directory: '/var/cache/dnf/|lockfile is held by another process`); and no file under `roles/`, nor any playbook (`site.yml`, `node-image.yml`, `users.yml`, `jupyterhub.yml`, `push-build-cache.yml`, `ufs-stack.yml`), sets any of them; run `just test` and record that it fails for the right reason (the variables are not defined)
  - Done 2026-11-29: `tests/test_dnf_retries.py`, three tests: the defaults (`4`, `30`, the pattern, which compiles), integers of 0 or more, and no role or playbook setting them. Failed for the right reason: `assert None == 4` (not defined).

### Implementation

- [X] T004 In `group_vars/all.yml`, add the three settings with T003's defaults under a comment that says, in full (research R7): what is retried (a package task whose attempt failed because its downloads vanished from `/var/cache/dnf/` or the dnf module found the lock held), why (the account's patch scan's `dnf clean all` on 2026-11-27, spec 001), how many attempts (`sandbox_dnf_retries + 1`) and how far apart, that any other failure ends the task at once with dnf's message, that a site may change all three and `sandbox_dnf_retries: 0` turns retrying off, and that the script runs each install once (the deliberate difference, principle I). The pattern is written double-quoted, `sandbox_dnf_retry_on: "No such file or directory: '/var/cache/dnf/|lockfile is held by another process"`, since it holds `'`, `:` and `|`; T003 compares the loaded string, not the line. Run `just test`: T003 passes
  - Done 2026-11-29: `group_vars/all.yml`'s new section, the three settings (the pattern double-quoted) under a comment saying what is retried, why (2026-11-27), the attempts, that other failures end at once, that a site may change them, and that the script runs each install once. `just test` 554 passed.

**Checkpoint**: the settings exist; no task reads them yet.

---

## Phase 3: User Story 1 - A first boot survives the account's patch scan (Priority: P1) 🎯 MVP

**Goal**: `base_system`'s seven package tasks, the ones the first boot runs in its first minutes, retry when their downloads are taken away, and the container shows a package task's first attempt losing its downloads and its second succeeding.

**Independent Test**: the container case of [research R5](research.md#r5-how-a-test-shows-a-retry-happening): ten runs, each `attempts: 2`, `FAILED - RETRYING` in the output, the package installed (SC-001); and a held lock waited out on the first attempt.

### Tests first

- [X] T005 [P] [US1] Write `tests/container/dnf_retry_plugin.py`, a dnf 4 plugin (`dnf.Plugin`, `name = "csis_take_downloads"`) whose `pre_transaction` hook acts only when the marker file `/var/tmp/csis-take-downloads.done` is absent **and** the transaction's install set (`self.base.transaction.install_set`) has at least one package whose `localPkg()` is under `/var/cache/dnf/`; it then deletes those files, creates the marker, and logs what it deleted. Otherwise it does nothing, so a removal, or a transaction with nothing downloaded, leaves the marker absent. Beside it, `tests/container/dnf_retry_plugin.conf` (`[main]` `enabled=1`). A header comment says it is a test's, copied into the container for one case and removed after, and why (`pre_transaction` runs after `download_packages` and before the transaction reads the files: research R5)
  - Done 2026-11-29: `tests/container/dnf_retry_plugin.py` and `.conf`. Changed from the task as written, on what a probe in a throwaway AlmaLinux 10 container showed: deleting the files in `pre_transaction` makes rpm's own callback fail (`TypeError: 'NoneType' object cannot be interpreted as an integer`, `python callback ??? failed`), which names no file and is not the node's failure, because dnf has read the headers by then. The plugin instead wraps the Base's `download_packages` (at its construction, in `init_plugins`) and deletes the downloaded files right after the download, before dnf opens them for the signature check: that gives the node's `FileNotFoundError` exactly. It acts only when armed (its marker holds `armed`), which also settles the analysis's C1: a removal, or any other dnf run, passes through it. The later window (a package deleted during rpm's transaction) is recorded as a reminder in Cloud-Sandbox's `REMINDERS.md`. In the probe: retries on, `attempts: 2`, `FAILED - RETRYING` shown, installed.
- [X] T006 [P] [US1] Write `tests/container/dnf-retry.yml`, one play on `localhost` as root that reads `group_vars/all.yml` (`vars_files: ../../group_vars/all.yml`: the playbook-adjacent `group_vars/` does not load for a play two directories down) and has one task, "Install the test's package", `ansible.builtin.dnf` with `name: "{{ dnf_retry_package }}"`, `state: present`, and the retry exactly as [data-model.md](data-model.md)'s "After" gives it (`register: dnf_retry_result`, `retries: "{{ sandbox_dnf_retries }}"`, `delay: "{{ sandbox_dnf_delay }}"`, `until: dnf_retry_result is succeeded or not (dnf_retry_result | to_json is search(sandbox_dnf_retry_on))`), then a `debug` of `dnf_retry_result.attempts | default(1)` as `attempts=<n>` so the container test can read it; add it to the Justfile's `lint` syntax check, and not to `tests/test_traceability.py`'s `PLAYBOOKS`, which lists only the top-level playbooks; its task still carries `# New: the test of spec 001`
  - Done 2026-11-29: `tests/container/dnf-retry.yml` (`vars_files: ../../group_vars/all.yml`, the retry in the roles' form, `attempts=<n>` printed); in the Justfile's syntax check; not in `PLAYBOOKS`; ansible-lint takes it in (production profile, passed).
- [X] T007 [US1] In `tests/container/converge.sh`, after the spec 009 case, add "== a package task that loses its downloads (spec 001)", run whenever the `site` play ran (not only with `spack_environment`, so that a narrowed run, T008, reaches it): choose a small package from the container's enabled repositories that the image does not have installed (check with `rpm -q`; record which in the case's comment), copy T005's plugin to dnf's plugin directory (`python3 -c 'import dnf, os; print(os.path.dirname(dnf.__file__))'`'s sibling `dnf-plugins/`) and its `.conf` to `/etc/dnf/plugins/`; run `dnf-retry.yml` with `-e sandbox_dnf_delay=5` ten times, each time first removing the package with the plugin off (`dnf -y --disableplugin=csis_take_downloads remove <package>`), then deleting the marker, so that the run's first attempt is the one the plugin acts on; and require each run to end `failed=0`, print `attempts=2` and show `FAILED - RETRYING` (SC-001: 10 of 10); then remove the plugin, its `.conf` and the marker. Then the lock case: write `/var/cache/dnf/metadata_lock.pid` with the pid of a `sleep 20` started in the container, run `dnf-retry.yml` once (the package removed first), and require `failed=0`, `attempts=1`, and a run time of at least 15 seconds (dnf waited for the process: research R3); remove the lock file. Use `delay=5` only to keep the case short, and say so in a comment
  - Done 2026-11-29: in `tests/container/converge.sh`, "== a package task that loses its downloads (spec 001)", run whenever the `site` play ran, before spec 004's case: `dos2unix` (AlmaLinux BaseOS; installed by neither the image nor the roles), removed with the plugin off before each run; ten armed runs, each `failed=0`, `attempts=2`, `FAILED - RETRYING`, installed, and the plugin's marker naming the file it took (Ansible does not print a retried attempt's error, so the marker is the evidence the first attempt lost its downloads; T008 shows the error); the plugin then turned off (`enabled=0`; the container is thrown away, nothing is removed); the lock case and, from T012, the missing package. `shellcheck` clean.
- [X] T008 [US1] Run the container with only what the case needs, `PLAYS=site ROLES=sandbox_paths,base_system just full-test` (`converge.sh` reads both), with `-e sandbox_dnf_retries=0` added to the case's first run for this run only, and record that it fails for the right reason (attempt 1 ends the task with the deleted file's `No such file or directory: '/var/cache/dnf/…'`); record that error text, and if it differs from the node's, add it as `tests/dnf_results/container-plugin.json` for the pattern test (T013); remove the override
  - Done 2026-11-30: the container with `PLAYS=site ROLES=sandbox_paths,user_shell,base_system,prefect_server,mpi_ssh,python_user_env just full-test` (the task's narrower `sandbox_paths,base_system` failed in `verify.yml`, which checks the shell, Prefect, MPI and Python roles unconditionally) and `sandbox_dnf_retries: 0` on the case's first run: it failed for the right reason, `FAILED: run 1 of the package task did not succeed`, the task's `MODULE FAILURE` with `FileNotFoundError: [Errno 2] No such file or directory: '/var/cache/dnf/baseos-…/packages/dos2unix-7.5.2-3.el10.x86_64.rpm'`, raised in dnf's `_sig_check_pkg` (`dnf/rpm/miscutils.py`'s `checkSig`). The same form as the node's, so no `container-plugin.json`. The override removed.

### Implementation

- [X] T009 [US1] In `roles/base_system/tasks/main.yml`, give each of the seven package tasks (L56 "Update every installed package", L65 "Add the EPEL repository", L86 "Install the Red Hat update client for AWS", L93 "Install the base packages", L108 "Install Python development files, pip and jq", L133 "Install the AWS Systems Manager agent", L200 "Install environment modules") the retry in [data-model.md](data-model.md)'s form, each with a `register` named `base_system_<what>` used by no other task, and a line `# New: retried when another dnf takes its downloads (sandbox_dnf_*, spec 001)` under its `# Replaces` line; change nothing else about them
  - Done 2026-11-29: `base_system`'s seven package tasks, `register` `base_system_update_all`, `_epel_install`, `_rhui_install`, `_base_install`, `_python_install`, `_ssm_install`, `_modules_install` (each name used nowhere else; the names the defaults already use, such as `base_system_rhui_client`, avoided), the retry and the `# New:` line under each `# Replaces`; nothing else changed. `csis-sandbox-provisioning` `e3517d0`.
- [X] T010 [US1] Run `just test` (the structure of `base_system`'s seven, traceability, lint) and record it; commit (`csis-sandbox-provisioning`, on `feature/dnf-retries`). The full test for US1 and US2 together is T013
  - Done 2026-11-30: `just test` 561 passed (structure, traceability, lint at production profile); committed with T009 (`e3517d0`) and after. US1's full test is T013's.

**Checkpoint**: the task that failed on 2026-11-27, and the rest of `base_system`, survive the scan; the container proves the retry.

---

## Phase 4: User Story 2 - A real failure still fails, and soon (Priority: P1)

**Goal**: a failure that is not another dnf's ends the task on its first attempt, with dnf's message, well inside 3 minutes.

**Independent Test**: the pattern test against the recorded results, and the container's missing-package case (SC-003).

### Tests first

- [X] T011 [P] [US2] In `tests/test_dnf_retries.py`, the pattern test: read `sandbox_dnf_retry_on` from `group_vars/all.yml`; for each file in `tests/dnf_results/`, `re.search(pattern, json.dumps(result))` (Ansible's `to_json` and `search` do the same: research R6) must match `node-2026-11-27.json`, `lock.json` and, if T008 added it, `container-plugin.json`, and must match none of `missing-package.json`, `repository-down.json`, `bad-signature.json`, `depsolve.json`; a test that every file in the directory is named in one of the two lists, so a new recording is classified on purpose
  - Done 2026-11-29: the pattern test, three tests in `tests/test_dnf_retries.py` (every file classified; the node's and the lock's matched; the four real failures unmatched). It passed when first run: the pattern was already set at T004 (T003 saw it absent).
- [X] T012 [P] [US2] In `tests/container/converge.sh`, in T007's case, after the lock run: run `dnf-retry.yml` with `-e dnf_retry_package=csis-no-such-package` (default delay, not 5) and require that it fails (`failed=1`), prints no `FAILED - RETRYING`, that its output names `csis-no-such-package`, and that it ends within 180 seconds of starting (SC-003), recording the seconds
  - Done 2026-11-29: in T007's case, `csis-no-such-package` at the default delay: must fail, print no `FAILED - RETRYING`, name the package, within 180 seconds. In the probe: 2 seconds, `attempts: 1`, "No package csis-no-such-package available."

### Implementation

- [X] T013 [US2] If the pattern needs widening for T008's recorded text, widen `sandbox_dnf_retry_on` in `group_vars/all.yml` only as far as that text, keeping every real failure unmatched; then run `just test` and `just full-test` once for US1 and US2: T007's case passes (10 of 10 at `attempts=2`; the lock waited out at `attempts=1`), T012's missing package fails at once, and the container's second apply of `site.yml` and its check mode report `changed=0` (FR-004, principle II); record the counts, the case's output and the missing package's seconds; commit
  - Done 2026-11-30: no widening needed (T008's text is the node's form). The unit's `just full-test` passed once for US1 and US2: "the downloads taken away: 10 runs of 10 succeeded on attempt 2" (SC-001); "the lock held by another process: waited 23s, then succeeded on attempt 1"; "a package that does not exist: failed on its first attempt, naming it, in 2s" (SC-003); the second apply `changed=0` (site, users, jupyterhub) and check mode `changed=0` (FR-004); every other case as before (spec 002's pushes, spec 009's keys, spec 004's stack). `PASSED`.

**Checkpoint**: retries are for another dnf's interference only.

---

## Phase 5: User Story 3 - Every package task of the first boot is covered (Priority: P2)

**Goal**: all sixteen package tasks of [research R1](research.md#r1-which-tasks-install-update-or-remove-packages-through-dnf) retry, and a package task added later without the retry fails `just test`.

**Independent Test**: the structure test (FR-005, SC-004).

### Tests first

- [X] T014 [US3] In `tests/test_dnf_retries.py`, the structure test: load every task (blocks and their `block`/`rescue`/`always` lists included) of `roles/*/tasks/*.yml` and of the playbooks named in T003 (their `tasks`, `pre_tasks`, `post_tasks`); a package task is one whose module is `ansible.builtin.dnf` or `dnf`, or an `ansible.builtin.command` whose `cmd` or `argv` runs `efa_installer.sh`; each must have `register: <name>`, `retries: "{{ sandbox_dnf_retries }}"`, `delay: "{{ sandbox_dnf_delay }}"` and `until: <name> is succeeded or not (<name> | to_json is search(sandbox_dnf_retry_on))` with its own `<name>` in both places, and its `register` name must be used by no other task in its file; and the set of package tasks found, by file and name, must be exactly research R1's sixteen (so a task the loader misses, or a new one, is noticed and the list updated on purpose); the test's failure names each task that lacks the form; and no task of the playbooks or roles uses a module or command that touches State Manager associations (`amazon.aws.ssm_*`, or `aws ssm` with `association`), which holds FR-008. Run `just test` and record that it fails on the nine tasks outside `base_system`, and passes on `base_system`'s seven
  - Done 2026-11-29: the structure test (`test_the_package_tasks_are_the_ones_research_r1_lists`, `test_every_package_task_retries_in_one_form`) and FR-008's (`test_no_task_touches_the_accounts_state_manager_associations`). Written before any task had the retry: it failed on all sixteen (`no register`), not on nine as the task foresaw, because it was written before T009 was done.

### Implementation

- [X] T015 [P] [US3] In `roles/intel_oneapi/tasks/main.yml`, the retry on L15 "Install the LLVM packages the script installs first" and L21 "Install the Intel compilers, MKL and MPI" (`register` `intel_oneapi_llvm_install`, `intel_oneapi_install`), each with the `# New:` line of T009
  - Done 2026-11-29: `intel_oneapi`'s two (`intel_oneapi_llvm_install`, `intel_oneapi_install`). `e3517d0`.
- [X] T016 [P] [US3] In `roles/jupyterhub/tasks/main.yml`, the retry on L18 "Install nginx" (`register: jupyterhub_nginx_install`), with the `# New:` line
  - Done 2026-11-29: `jupyterhub`'s one (`jupyterhub_nginx_install`). `e3517d0`.
- [X] T017 [P] [US3] In `roles/efa_driver/tasks/main.yml`, the retry on L6 "Install what the driver build needs" and L86 "Install the AWS libfabric package", and on the two installer steps, L71 `./efa_installer.sh -y --minimal` and L95 `./efa_installer.sh -y` (each keeps its `when` and `changed_when: true`); `register` names `efa_driver_<what>`; each with the `# New:` line, and the installer steps' line adding that AWS's installer installs with dnf (research R1)
  - Done 2026-11-29: `efa_driver`'s four: `efa_driver_build_deps_install`, `efa_driver_libfabric_rpm_install` (not `efa_driver_libfabric`, which a `find` registers), `efa_driver_minimal_install`, `efa_driver_full_install`; the installer steps keep `when` and `changed_when: true`, and their `# New:` line adds that AWS's installer installs with dnf. `e3517d0`.
- [X] T018 [P] [US3] In `roles/fsx_lustre_client/tasks/main.yml`, the retry on L37 "Install the Lustre client" (`register: fsx_lustre_client_install`), with the `# New:` line
  - Done 2026-11-29: `fsx_lustre_client`'s one (`fsx_lustre_client_install`). `e3517d0`.
- [X] T019 [P] [US3] In `ufs-stack.yml`, the retry on L339 "Install the packages spack-stack's build needs" (`register: ufs_stack_system_packages_install`; it keeps `become: true` and `become_user: root`), with the `# New:` line; check that `ufs-stack.yml` reads `group_vars/all.yml` as `site.yml` does (it sits beside it), and if `tests/test_ufs_stack.py` renders the play with vars of its own, give it the three settings
  - Done 2026-11-29: `ufs-stack.yml`'s one (`ufs_stack_system_packages_install`, `become` kept); it sits beside `group_vars/`, which loads for it as for `site.yml`; `tests/test_ufs_stack.py` passed unchanged. `e3517d0`.
- [X] T020 [US3] Run `just test`: T014 passes on all sixteen, `tests/test_traceability.py` and the parity tests pass, `ansible-lint` passes at its production profile; then, to see T014 do its job, remove one `until:` line, run `just test`, record that it fails naming that task, and put the line back; commit
  - Done 2026-11-29: `just test` 560 passed (all sixteen, traceability, parity, ansible-lint production). With `fsx_lustre_client_install`'s `until:` line removed, it failed naming the task (`roles/fsx_lustre_client/tasks/main.yml: Install the Lustre client: wrong or missing: until`); the line restored from the commit.

**Checkpoint**: every package task retries, and the tests keep it so.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T021 [P] In `DEPLOYMENT.md`'s "Following the installation", after "A failure in `site.yml` stops the script…": a retry prints `FAILED - RETRYING: [localhost]: <task> (N retries left).` and goes on; it is not a failure; Ansible's failures print `fatal: [localhost]: FAILED!`, and the recap's `failed=0` says the run succeeded; why the retries are there (the account's patch scan) and where they are set (`group_vars/all.yml`, `sandbox_dnf_*`)
  - Done 2026-11-30: `DEPLOYMENT.md`'s "Following the installation": a failure's `fatal: [localhost]: FAILED!` and `failed=1`; a `FAILED - RETRYING` line, what it means and why, the bounds, and the three settings.
- [X] T022 [P] In `docs/LIVE-PROOF.md` box B2: the second grep becomes `sudo grep -E 'FAILED!|left for LIVE-PROOF' /root/setup.log` (a failure, not a retry), and a third line counts the retries, `sudo grep -c 'FAILED - RETRYING' /root/setup.log`; the text below says a `FAILED!` line names the step that stopped, that the count is how many retries the first boot made (0 is the common case: the account's scan does not always overlap a package task), and that a retry that went on is not a failure; the box becomes `v4`, the page's version line at its head says the new version and what changed (box B2, for spec 001), and `tests/test_live_proof_form.py` holds that box B2 greps `FAILED!` and counts `FAILED - RETRYING`; `just test`
  - Done 2026-11-30: box B2's first box greps `FAILED!|left for LIVE-PROOF` and counts `FAILED - RETRYING`, with the text on telling them apart. It is `v5`, not `v4` as the task said: the page was already at version 4 (spec 009's B3). The page's version line says version 5 and why; `test_live_proof_form.py` allows `v5` and holds the new box (it failed first, then passed). `just test` 561 passed.
- [X] T023 [P] In `specs/README.md`, 001's row: State `in progress (N of 42 tasks)`, with the date, and Tasks `42`
  - Done 2026-11-30: 001's row: State `in progress (24 of 42 tasks)`, dated, Tasks `42`; set again as the work goes on.
- [X] T024 [P] In Cloud-Sandbox, `exportit/REMINDERS.md`: a reminder for `csis-sandbox-terraform`: its first boot's `dnf install git ansible-core` (in `init_template.ansible.tpl`, before the playbooks run) meets the same race as `base_system` did and is not retried (this spec's edge case; research R1); committed in Cloud-Sandbox on a branch `feature/dnf-retries`
  - Done 2026-11-29: Cloud-Sandbox `exportit/REMINDERS.md`, on its `feature/dnf-retries` (`261ec8f`): the first boot's own dnf install (`csis-sandbox-terraform`'s), and a second finding of this spec, the rpm-transaction window T005 found.
- [X] T025 Grep the repository (outside `specs/`, `.venv/`, `.collections/`, `legacy/`) for `ansible.builtin.dnf`, `dnf:` as a module, and `efa_installer.sh`, and record that every match is one of research R1's sixteen tasks, a test's (`tests/container/dnf-retry.yml`), or a comment
  - Done 2026-11-30: outside `specs/`, `.venv/`, `.collections/`, `legacy/`, the matches are exactly research R1's sixteen (fourteen `ansible.builtin.dnf`, two `efa_installer.sh`) and the test's play `tests/container/dnf-retry.yml`.
- [X] T026 Run `just test` and record it; the full test of the finished branch is T029's root `just full-test`, which runs this unit's
  - Done 2026-11-30: `just test` 561 passed. The full test of the finished branch is T029's.
- [X] T027 Walk [quickstart.md](quickstart.md) steps 1 to 3, each step's evidence recorded (step 1: T020's deliberate failure; step 2: T013, the full test again at T029; step 3: the records of T004, T009, T015 to T019, T021, T022); step 4 is T036 to T038
  - Done 2026-11-30, `quickstart.md` walked: step 1, `just test` passed, and the structure test failed naming the task whose `until:` was removed (T020); step 2, `just full-test` with the case's three results (T013), again at T029; step 3, the records read: `group_vars/all.yml`'s section (T004), the `# New:` lines (T009, T015 to T019), `DEPLOYMENT.md` (T021) and box B2 (T022), each saying what is retried, why and how a retry looks. Step 4 is T036 to T038.
- [X] T028 Run `/speckit-converge` on `specs/001-dnf-retries/`; record that it appended nothing, or carry out what it appended (done condition 2)
  - Done 2026-11-30: `/speckit-converge` found FR-001 to FR-008, SC-001, SC-003, SC-004, the three stories and the plan's files met (SC-002 waits for T033 to T037), and appended Phase 8, T043: research R5 and the plan still described the `pre_transaction` plugin that T005 replaced. Carried out.

---

## Phase 7: The merge, the release and the head node (done conditions 3 to 6)

- [X] T029 Commit the unit's last changes on `feature/dnf-retries`; in Cloud-Sandbox, record the submodule on `feature/dnf-retries` and run the root `just test` and `just full-test` (the root's full test runs this unit's), recording that they pass and, from the unit's part of it, the container case's ten runs, the lock run, the missing package's seconds, and the second apply's and check mode's `changed=0` (as T026 had)
  - Done 2026-11-30: the unit's last change, the version 0.0.12 (`2004629`); Cloud-Sandbox's `feature/dnf-retries` records it with `csis-cloud-sandbox`'s `units.toml` at 0.0.12 (`02413e6`). The root `just full-test` passed (its root `just test` with it): this unit's part "10 runs of 10 succeeded on attempt 2", "waited 22s, then succeeded on attempt 1", "failed on its first attempt, naming it, in 2s", the second apply `changed=0` (site, users, jupyterhub), check mode `changed=0`, `PASSED`; `units.toml` 15 units consistent.
- [X] T030 **On the operator's word only**: finish `feature/dnf-retries` into `develop` by squash (keep the branch), with the version raised to `0.0.12` in `pyproject.toml` and `uv.lock` (as 0.0.11 was), `git diff develop feature/dnf-retries` empty; tag `0.0.12`, annotated, naming the spec; push `develop`, the branch and the tag; record the commits
  - Done 2026-11-30, on the operator's word ("merge and tag 0.0.12 when the full test passes"): the version 0.0.12 on the branch (`2004629`); squashed into `develop` as `cc2a66a`, `git diff develop feature/dnf-retries` empty; tagged `0.0.12` (annotated, naming spec 001); `develop`, the branch and the tag pushed. The branch kept.
- [X] T031 In Cloud-Sandbox, `exportit/cloud-sandbox/units.toml` names sandbox-provisioning `0.0.12` (`csis-cloud-sandbox`, on a branch, its `just test`); Cloud-Sandbox records both submodules' new commits and `REMINDERS.md` (T024); its `just test` and `just submodules-pushed`; **on the operator's word only**, each squashed into its `develop` and pushed, branches kept (done conditions 4 and 5)
  - Done 2026-11-30, on the operator's word ("Yes, all three"): `csis-cloud-sandbox`'s `units.toml` names sandbox-provisioning 0.0.12 (`feature/provisioning-0.0.12`, its `just test`), squashed into its `develop` as `546a648` and pushed; Cloud-Sandbox recorded both submodules and `REMINDERS.md` on its `feature/dnf-retries`, `just submodules-pushed` and the root `just test` passed, squashed into `develop` as `ebf7886` and pushed. Every branch kept.
- [X] T032 Record the release: `csis-sandbox-provisioning` 0.0.12, cut on the operator's word with T030; no other release applies (done condition 5)
  - Done 2026-11-30: `csis-sandbox-provisioning` 0.0.12, cut with T030 on the operator's word; `units.toml` takes it (T031). No other release applies.
- [X] T033 **(AWS, asked)** Stop and ask for a fresh session. Then `docs/LIVE-PROOF.md` stage A, boxes A1 to A4, in a Cloud-Sandbox working copy of `csis-sandbox-terraform` at its `develop` with `proof/` (as spec 004's node: `git archive develop`, the proof's files copied in, in `$HOME/csis-dnf-retries-node`), prefix `csis_dnf_retries_node` and tag `CSIS-Dnf-Retries-Node`, its own key pair, workspace `dnf-retries-node`, `provisioning_version = "0.0.12"`, the IOOS VPC's private subnet in us-east-2, the network's descriptions saved for E5; the plan must be additions only (23, as spec 004's), recorded
  - Done 2026-11-30, on the operator's word ("start the head node when the merges are done"; the session fresh for hours): A1 `session: valid`, plugin 1.2.835.0; A2 a working copy of `csis-sandbox-terraform` `develop` (`76c814c`) with `proof/`'s files in `$HOME/csis-dnf-retries-node`, its own key pair `csis-dnf-retries-node`; A3 settings as spec 004's node's but the prefix `csis_dnf_retries_node`, tag `CSIS-Dnf-Retries-Node` and `provisioning_version = "0.0.12"` (`cloudflow_version` 1.6.0b1, `c6i.8xlarge`, the IOOS VPC's private subnet in us-east-2b, the build cache's bucket), the network's descriptions saved; A4 workspace `dnf-retries-node`, plan `23 to add, 0 to change, 0 to destroy`, every resource new and prefixed.
- [X] T034 **(AWS, asked)** Box A5: apply, after the operator's word on the plan; record the instance and the time it booted
  - Done 2026-11-30: A5 `Apply complete! Resources: 23 added`; `i-0170cb7edc137efaf`, launched 13:40:00 UTC, `Online` in Session Manager at 13:40:54.
- [X] T035 **(AWS, asked)** Box B1: follow the first boot to its end (about 25 minutes), checking early as box B1 says (a boot that fails stops within seconds)
  - Done 2026-11-30: B1 followed every minute from 13:41: no failure at any poll; `cloud-init status: done` at 14:03 UTC, a first boot of 23 minutes.
- [X] T036 **(AWS, asked)** Box B2 (`v4`, T022): the recap `failed=0` and the image left for stage C (SC-002); the count of `FAILED - RETRYING` lines, and for each the task and its attempts; whether the account's associations ran on the node during the first boot (the SSM agent's registration time and the patch scan's `dnf` commands in the node's logs, as on 2026-11-27), so the record says whether the scan overlapped a package task. If the boot failed: the fix in this repository, merged and tagged on the operator's word, and the node replaced with its EFS volume as box B2 says, the failure recorded
  - Done 2026-11-30: B2 (`v5`): the recap `ok=165 changed=68 unreachable=0 failed=0`, no `FAILED!` line, "The node image is left for LIVE-PROOF.md's stage C." (SC-002); `FAILED - RETRYING` lines: 0. The account's patch scan ran again as on 2026-11-27, as the node's `/var/log/dnf.log` shows: `dnf makecache` 13:41:09, `list installed` and `repoquery` 13:41:12, `module list` 13:41:16, `dnf clean all` 13:41:20 (and an earlier `dnf clean all` at 13:40:51, after the agent's own install and `yum update cloud-init`). The playbooks began at 13:41:09 (`ansible-pull`), so the scan's `clean all` fell 11 seconds into them, before `base_system`'s update had downloaded anything to lose: this time it overlapped no package task's downloads, and no retry was needed. The first boot's own `dnf -y -q install git ansible-core` ran at 13:40:37, 14 seconds before the first `clean all` (REMINDERS.md's finding).
- [X] T037 **(AWS, asked)** Stage E, boxes E1 to E5: the workspace, the destroy planned and its list read (exactly the node's resources), applied; no image was made, so E3 has nothing unless stage C ran; E4 nothing left with the tag; E5 the network as it was, order and free-address counts aside; recorded. The local state is removed with the working copy only on the operator's word
  - Done 2026-11-30, on the operator's word ("remove the node"): E1 workspace `dnf-retries-node`; E2 the destroy planned, `0 to add, 0 to change, 23 to destroy`, its list exactly the 23 the apply created (compared line by line), applied, `23 destroyed`, the state empty; E3 nothing (stage C did not run, no image); E4 no instance, volume, image, snapshot or file system with the tag, the role and key pair not found, the tagging index still listing the instance (terminated) and the volume (not found), as it lags; E5 the VPC, subnets and routes as they were, order and free-address counts aside, and the node's subnet one free address fewer than before (384, 385), the others unchanged. The working copy and its local state stay in `$HOME/csis-dnf-retries-node` until the operator says otherwise.
- [X] T038 Walk [quickstart.md](quickstart.md) step 4 with T036's and T037's records (done condition 3, with T026 and T027)
  - Done 2026-11-30: `quickstart.md` step 4: the head node at 0.0.12 (T033, T034), box B2's recap `failed=0` and its count of retries, 0 (T036), the scan's `dnf clean all` seen in the node's `dnf.log` 11 seconds into the plays, and the node removed with the network as it was (T037).
- [X] T039 In `specs/001-dnf-retries/spec.md`, an **Outcome** section: the container's ten runs, the lock, the missing package's seconds, the sixteen tasks, the head node's first boot (`failed=0`, its time, its retries and whether the scan overlapped), the removal, and any finding; no account number or other identifier but the release
  - Done 2026-11-30: `spec.md`'s **Outcome**: the sixteen tasks, the container's ten runs, the lock, the missing package's seconds, the second apply, the head node (`failed=0`, 23 minutes, no retry, the scan 11 seconds into the plays), the removal, and four findings; no identifier but the release.
- [X] T040 Run `/speckit-converge` again if anything changed after T028, and record its result (done condition 2)
  - Done 2026-11-30: `/speckit-converge` run again after T028's T043 and the head node: FR-001 to FR-008, SC-001 to SC-004, the three stories, the plan's files and the documents met; it appended nothing: **converged**.
- [X] T041 In `specs/README.md`, 001's row: Converged and Last converge check from the last converge run, State `complete` with the date, Released in `0.0.12`; in Cloud-Sandbox, record the commit (on the operator's word, merged and pushed as T031)
  - Done 2026-11-30: `specs/README.md`'s 001 row: Converged ✅, Last converge check 2026-11-30, State `complete`, Released in `0.0.12`. These records reach `develop`, and Cloud-Sandbox records the commit, on the operator's word.
- [X] T042 Mark the spec **complete** in its Status line, with the date, only when T001 to T041 are checked, each with its record (done conditions 1 and 6)
  - Done 2026-11-30: T001 to T041 and T043 checked, each with its record; `spec.md`'s Status says **complete**, with the date.

---

## Dependencies & Execution Order

- **Setup (T001, T002)**: first.
- **Foundational (T003, T004)**: after Setup; every story reads the settings.
- **US1 (T005 to T010)**: after Foundational. T005 and T006 before T007; T007 and T008 before T009; T010 last. US1's full test is T013's.
- **US2 (T011 to T013)**: after Foundational; T012 extends T007's case, so after T007. T011 and T012 before T013's full run, which serves US1 too; T013 after T008 (it may take T008's recorded text).
- **US3 (T014 to T020)**: after US1 (its structure test is written to pass on `base_system`, which US1 changes). T015 to T019 after T014.
- **Polish (T021 to T028)**: after the stories; T026 to T028 in order, after T021 to T025.
- **Phase 7 (T029 to T042)**: in order. T030 and T031 wait for the operator's word; T033 to T037 for the operator's word and a fresh session each; T033 needs the tag of T030.

### Parallel Opportunities

- T002 beside T001.
- T005 and T006 (different files).
- T011 and T012 (different files).
- T015, T016, T017, T018 and T019 (different files).
- T021, T022, T023 and T024 (different files; T024 in Cloud-Sandbox).

### Parallel example: User Story 3

```text
T015 roles/intel_oneapi/tasks/main.yml
T016 roles/jupyterhub/tasks/main.yml
T017 roles/efa_driver/tasks/main.yml
T018 roles/fsx_lustre_client/tasks/main.yml
T019 ufs-stack.yml
```

---

## Implementation Strategy

1. **MVP: US1** (T001 to T010). The task that failed on 2026-11-27 and the rest
   of `base_system` retry, and the container proves a retry with the node's own
   kind of failure. This alone would have saved the node of 2026-11-27.
2. **US2** (T011 to T013): the retries cannot hide a real failure.
3. **US3** (T014 to T020): every package task, held by a test.
4. **Records, the full test, converge** (T021 to T028).
5. **The release and one head node** (T029 to T042), each step on the
   operator's word; the node booted once, at 0.0.12, and removed.

## Notes

- The container's plugin and lock are a test's, inside the container; nothing
  of them reaches a head node.
- No task touches the account's State Manager associations (FR-008).
- No secret, account number or user list goes in a file of this spec.

## Phase 8: Convergence

- [X] T043 In `specs/001-dnf-retries/research.md` R5 and `specs/001-dnf-retries/plan.md`'s Technical Context, describe the container's plugin as built: it wraps the dnf Base's `download_packages` when armed (its marker holds `armed`) and deletes the downloads right after they are fetched, before the signature check reads them, giving the node's `FileNotFoundError`; not a `pre_transaction` hook, which fails in rpm's callback instead (T005's finding) per plan: Technical Context and research R5 (contradicts)
  - Done 2026-11-30: research R5 describes the plugin as built (the wrapped `download_packages`, armed by its marker, the node's `FileNotFoundError` from the signature check) and keeps the `pre_transaction` attempt as what was planned and why it changed; the plan's Technical Context names the wrapper. `just test` passed.
