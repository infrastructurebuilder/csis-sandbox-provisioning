# Data model: A package install that loses its downloads to another dnf tries again

There is no stored data. What the change adds is three settings, a form every
package task takes, and the result Ansible keeps of each attempt.

## The retry settings

Defined once, in `group_vars/all.yml`, read by every package task; a site may
override any of them (principle III). No role or playbook sets them (R6's
variables test).

| Variable | Default | Meaning | Rules |
| --- | --- | --- | --- |
| `sandbox_dnf_retries` | `4` | How many times a package task is tried again after its first attempt: up to `sandbox_dnf_retries + 1` attempts | an integer, 0 or more; 0 turns retrying off |
| `sandbox_dnf_delay` | `30` | Seconds between one attempt and the next | an integer, 0 or more |
| `sandbox_dnf_retry_on` | `No such file or directory: '/var/cache/dnf/\|lockfile is held by another process` | A regular expression (Python's, as Ansible's `search` test uses). A failed attempt whose result, as JSON, matches it is tried again; any other failure ends the task at once | must match the two recorded kinds and none of the recorded real failures (R3, R6) |

The bounds this gives, by default: five attempts at most, the last starting
about two minutes (4 × 30 seconds, plus the attempts' own time) after the
first failed. A failure that does not match is not retried.

## A package task

Every task R1 lists, before and after.

**Before** (an example, `base_system`):

```yaml
# Replaces funcs-setup-instance.sh L40
- name: Update every installed package
  ansible.builtin.dnf:
    name: "*"
    state: latest  # noqa: package-latest
    update_cache: true
```

**After**:

```yaml
# Replaces funcs-setup-instance.sh L40
# New: retried when another dnf takes its downloads (sandbox_dnf_*, spec 001)
- name: Update every installed package
  ansible.builtin.dnf:
    name: "*"
    state: latest  # noqa: package-latest
    update_cache: true
  register: base_system_update
  retries: "{{ sandbox_dnf_retries }}"
  delay: "{{ sandbox_dnf_delay }}"
  until: base_system_update is succeeded or not (base_system_update | to_json is search(sandbox_dnf_retry_on))
```

Rules, each held by the structure test (R6):

- `register` names a variable with the role's prefix (`ansible-lint`'s
  `var-naming`), or the playbook's for `ufs-stack.yml`, and is not used by
  another task. A task that already registers (none of R1's do today) keeps
  its name.
- `retries` and `delay` are exactly the two variables, as strings
  `"{{ … }}"`.
- `until` is exactly the expression above with the task's own registered
  name in both places.
- The task's module arguments, `when`, `become` and loop, if any, are
  unchanged.
- The comment block above the task keeps its `# Replaces` line and gains the
  `# New:` line (`tests/test_traceability.py`, FR-007).

## An attempt's result

What Ansible registers, and what the tests read:

| Field | On a success | On a retried failure | On a failure that ends the task |
| --- | --- | --- | --- |
| `failed` | false | true (that attempt) | true |
| `attempts` | the attempt that succeeded (1 on a run with no interference) | — (Ansible prints `FAILED - RETRYING: [host]: <task> (N retries left).`) | the attempt that failed (1 for a failure that does not match) |
| `msg`, `module_stderr`, `failures`, `results` | dnf's output | where the matched text is | dnf's message, as the operator sees it |

## States of a package task

```text
attempt 1 ──succeeded──────────────────────────────▶ done (ok or changed)
    │
    └─failed─▶ matches sandbox_dnf_retry_on? ──no──▶ failed, dnf's message (attempts = n)
                    │
                   yes
                    │
              attempts left? ──no──▶ failed, the last attempt's message
                    │
                   yes
                    │
              wait sandbox_dnf_delay ──▶ attempt n + 1
```
