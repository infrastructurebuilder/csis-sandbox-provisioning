# Installing the software on a head node

This is the software part of `DEPLOYMENT.md` in the Cloud-Sandbox
repository (its lines 184–238 and 262–279), written for this project. The
AWS resources come first; they are in `sandbox-terraform`'s
`DEPLOYMENT.md`. The original describes `scripts/setup-instance.sh`; this
describes the playbooks that replace it, and notes where they differ.

## What happens at first boot

When Terraform creates a head node, the node runs its first-boot script
once. That script is `csis-sandbox-terraform`'s `init_template.ansible.tpl`,
which its `main.tf` renders since its spec 006 (2026-11-22); the original
used `init_template.tpl`, which runs `setup-instance.sh`. The script:

1. mounts the EFS volume at `/mnt/efs/fs1` and links `/save` to it;
2. clones cloudflow from its own repository, at the tag Terraform names,
   into `/save/ec2-user/cloudflow`, and links the old checkout's path,
   `/save/ec2-user/Cloud-Sandbox/cloudflow`, to it;
   then, when the deployment names one (`configs_repo`, Cloud-Sandbox's
   spec 008), clones **the site's own descriptions**, a private repository
   such as `csis-sandbox-configs`, at its tag into
   `/save/ec2-user/sandbox-configs`, with a **read-only deploy key** the
   operator keeps only in a Secrets Manager secret of its own
   (`configs_secret_arn`; `csis-sandbox-terraform`'s `DEPLOYMENT.md`, step
   11), and links its `job.configs` and `cluster.configs` where the run
   guides' paths land; without the key, they are not on the node;
3. installs Ansible and runs `ansible-pull`, which fetches this project at
   the tag Terraform names and applies [site.yml](site.yml) to the node
   itself;
4. installs cloudflow for `ec2-user`, editable and without dependencies:
   `site.yml`'s `python_user_env` role has installed them;
5. if all that succeeded, applies [node-image.yml](node-image.yml), which
   turns the node's root volume into the machine image the compute nodes
   boot from.

This project's repository and cloudflow's are public and are cloned with no
credential. **A site that applies a private copy of the playbooks needs a
credential for it**: a read-only deploy key or a fine-grained token, which the
operator makes and keeps only in a Secrets Manager secret of its own, named to
Terraform (`provisioning_access` and `provisioning_secret_arn`;
`csis-sandbox-terraform`'s `DEPLOYMENT.md`, step 10, Cloud-Sandbox's spec
007). The script then reads it into memory, uses it for the playbooks' clone
and `ansible-pull`, and removes it before cloudflow is installed and the image
is made; without it, the script stops before it applies anything. Any step
that fails stops the script, with a line saying which in `~/setup.log`,
before an image is made.

`site.yml` installs, among other things:

- the GNU and Intel oneAPI compilers for Fortran, C and C++;
- Intel MPI;
- NetCDF, HDF5 and the other libraries the models need, through Spack;
- the Prefect server that cloudflow reports to.

[README.md](README.md) lists the roles in order, and what each replaces.

Since 0.0.4 the Spack environment installs from the sandbox's RHEL 10 build
cache (`spack_cache_only: 0`, `spack_site_mirror: true`, `spack_mirror` the
cache's bucket), and only what the cache lacks is compiled. On a
`c6i.8xlarge` (32 processors) the whole first boot took 24 minutes from the
cache (Cloud-Sandbox's spec 002, 2026-11-25), and 34 minutes compiling the
environment's 24 packages (spec 001, 2026-11-23); on a smaller node,
compiling takes hours. The cache's bucket is made by `csis-sandbox-terraform`'s
`build-cache/`; a head node reads it through its role. How a build gets into
the cache is [docs/BUILD-CACHE.md](docs/BUILD-CACHE.md).

## Following the installation

The installation goes on after Terraform has finished. Wait a minute or
two for the node to boot, log in with the command Terraform printed, and
watch the log:

```sh
ssh -i my-sandbox.pem ec2-user@<the head node's address>
sudo -i
tail -f /root/setup.log
```

The first-boot script runs as root and writes `~/setup.log` in root's
home, as the original's did. What the operating system and the first-boot
script print is also in:

```text
/var/log/cloud-init-output.log
```

A failure in `site.yml` stops the script before it makes an image, and
`setup.log` says so: Ansible prints `fatal: [localhost]: FAILED!` and the
step's message, and the recap shows `failed=1`.

A line `FAILED - RETRYING: [localhost]: <task> (N retries left).` is not a
failure. Every task that installs packages with dnf tries again when another
dnf on the node interfered with it, for example an AWS account's own patch
scan, which runs `dnf clean all` as soon as the node's Session Manager agent
registers and can take away packages a task has just downloaded. Such a task
is tried up to four more times, thirty seconds apart, and any other failure
(a package no repository has, a repository that is down) stops it at once.
The recap's `failed=0` is what says the installation succeeded. The settings
are `sandbox_dnf_retries`, `sandbox_dnf_delay` and `sandbox_dnf_retry_on`, in
`group_vars/all.yml`.

## The image for the compute nodes

`node-image.yml` makes the image at the end of the installation, as the
original's `create_image.sh` did. Its id is at the end of `setup.log`, in
the AWS console, or from the AWS CLI. A cluster description needs it as
`image_id`.

To make a new image later, after changing the head node:

```sh
ansible-playbook node-image.yml -e ami_name=<a name not used before>
```

Like the original's `create_image.sh`, it also writes the id to a file in
the login user's home, for example:

```sh
cat ~/image-id-20260619_16-48
```

## One step, on a node already built

Each role has a tag of its own, so one step can be applied again:

```sh
ansible-playbook site.yml --tags efa_driver
```

## After the installation

Two playbooks are applied by hand when a site wants them:

- [users.yml](users.yml) adds and removes the people who use the
  sandbox, with their groups, SSH keys and directories in `/save`, `/com`
  and `/ptmp`. The list of users is the site's, kept with its own
  settings.
- [jupyterhub.yml](jupyterhub.yml) installs JupyterHub behind nginx.
  [docs/JUPYTERHUB.md](docs/JUPYTERHUB.md) is about configuring it.
- [ufs-stack.yml](ufs-stack.yml) builds spack-stack for UFS Coastal, with
  its own Spack, in `/save/environments/spack-stack-<commit>`. The first
  apply compiles the whole environment, which takes hours: run it in
  `tmux`. UFS Coastal's `setup.sh` (`csis-model-ufscoastal`) then builds
  the model against it. [docs/SPACK-STACK.md](docs/SPACK-STACK.md) says
  when to run it, how long it takes and which release it needs (0.0.10 or
  later).

Run `node-image.yml` again afterwards if the compute nodes should have
these changes too.

## What has been proved

All of this was applied to a real head node on 2026-11-23, by
[docs/LIVE-PROOF.md](docs/LIVE-PROOF.md) (Cloud-Sandbox's spec 001); the
[README](README.md#what-has-been-proved-on-aws-and-what-has-not) says what
that showed, and what is still not proved.
