# Quickstart: proving the package tasks' retries

How to see that the change does what the spec says, from your local machine
and, for SC-002, on the next head node. Each step says what to look for.

## Before you start

- A checkout of `csis-sandbox-provisioning` on the spec's branch,
  `feature/dnf-retries`, with `just init` run.
- Docker running on your local machine, for `just full-test` (the container
  test takes about an hour and a half: it installs the real oneAPI and
  builds the Spack environment's concretization).
- No AWS session is needed for steps 1 to 3; step 4 needs one.

## 1. The fast checks

```sh
just test
```

Look for: every test passing, among them the structure test (every package
task has the retry; [contract](contracts/package-tasks.md), promise 1), the
pattern test (the node's failure retried, a missing package not; promises 2
and 3), the variables test, and the form test of `docs/LIVE-PROOF.md`.

To see the structure test do its job, remove the `until:` line from one
package task and run `just test` again: it must fail, naming the task. Put
the line back.

## 2. The retries in the container

```sh
just full-test
```

Look for, in the container test's output, the spec's own case after the
playbooks' second apply:

- **downloads taken away**: ten runs, each `attempts: 2`, the output showing
  `FAILED - RETRYING`, the package installed (SC-001);
- **a missing package**: failed on its first attempt, dnf's message naming
  it, in well under 3 minutes (SC-003);
- **a held lock**: the task waited for the other process and succeeded on its
  first attempt;

and, as before, the second apply of `site.yml` and its check mode changing
nothing (SC-004, principle II).

## 3. The records

Read `group_vars/all.yml`'s three `sandbox_dnf_*` settings and their comment,
one changed task in each role (its `# New:` line), `DEPLOYMENT.md`'s
"Following the installation" and `docs/LIVE-PROOF.md`'s box B2: each says
what is retried, why, and how a retry looks in the log.

## 4. On a head node of this spec's own (SC-002)

After the release, boot a head node at 0.0.12 by `docs/LIVE-PROOF.md`'s
stages A and B (an AWS session first; each step on the operator's word),
and check its first boot with box B2:

- the recap shows `failed=0`;
- the box's count of `FAILED - RETRYING` lines says whether the account's
  scan overlapped a package task this time; if it did, the lines name the
  task and the attempts it took.

A node with no retry still meets SC-002 (`failed=0`): the race is decided by
timing, and steps 1 and 2 are what prove the retry itself. Then remove the
node by stage E, and check the network is as it was.
