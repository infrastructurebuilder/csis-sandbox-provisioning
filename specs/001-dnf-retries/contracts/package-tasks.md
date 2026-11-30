# Contract: package tasks retry when another dnf takes their downloads

What this repository promises a site, and what its tests hold. The settings
and the form of a task are in [data-model.md](../data-model.md); the reasons
in [research.md](../research.md).

## To a site

1. **Every task of these playbooks that installs, updates or removes
   packages through dnf** (R1's sixteen, and any added later) is retried
   when an attempt fails because its downloads vanished from dnf's cache, or
   because the dnf module found the lock held: up to `sandbox_dnf_retries`
   more times, `sandbox_dnf_delay` seconds apart. It succeeds as soon as an
   attempt does.
2. **Any other failure ends the task on its first attempt**, with dnf's own
   message: a package no repository has, a repository that is down or
   refuses the node, a signature that does not verify, a dependency that
   cannot be solved.
3. **The kinds retried are `sandbox_dnf_retry_on`**, a regular expression
   matched against the attempt's whole result. A site may widen or narrow it,
   and may set `sandbox_dnf_retries: 0` to turn retrying off. The settings are
   in `group_vars/all.yml` and nowhere else in the repository.
4. **A run with no interference is unchanged**: every task succeeds on its
   first attempt, a second apply changes nothing, and check mode after it
   changes nothing (principle II).
5. **A retry is visible**: the play's output, and the first boot's
   `setup.log`, show `FAILED - RETRYING: [host]: <task> (N retries left).`
   for each retry, and the task's registered result has `attempts`. A retry
   that went on to succeed is not a failure; the recap's `failed=0` is what
   says the run succeeded.
6. **Nothing here touches the account**: no task stops, delays or changes the
   account's State Manager associations (FR-008).

## Held by

| Promise | Test | Target |
| --- | --- | --- |
| 1, the form of every package task | the structure test (R6) | `just test` |
| 2, 3, the kinds | the pattern test, against the recorded results (R6) | `just test` |
| 3, one place | the variables test (R6) | `just test` |
| 1, a retry that succeeds | the container's plugin case, 10 runs (R5, SC-001) | `just full-test` |
| 2, a missing package fails at once | the container's missing-package case (R5, SC-003) | `just full-test` |
| 1, a held lock | the container's lock case (R5) | `just full-test` |
| 4 | the container's second apply and check mode, as today | `just full-test` |
| 5 | `DEPLOYMENT.md` and `docs/LIVE-PROOF.md` box B2 (R7); the form test of the latter | `just test` |
| 6 | the structure test finds no task naming `ssm` associations; the change adds none | `just test` |
