# Security policy

Mulligan is a young project. Only the newest commit on `main` gets fixes.

## Reporting a problem

Please do not open a public issue. Use **Report a vulnerability** on the
[Security tab](https://github.com/hicksonhaziel/Mulligan/security) of this
repository. Only the maintainer sees it.

Say which commit you used, what you did, what happened and what an attacker
could gain. A small way to repeat it helps most. Please give us time to fix it
before you publish.

A problem in virtax itself, without our changes, belongs to
[virtax](https://github.com/boxd-sh/virtax/blob/main/CONTRIBUTING.md#reporting-a-security-issue).
If you are not sure, report it here.

## What counts

[Security](docs/security.md) describes the boundaries. A test that forges its
own result is a known limit. These are not, and we want to hear about them:

- a guest that makes the runner or the monitor crash, hang or read outside the
  notebook
- a guest or a job that changes the real disk after a mark
- a rewind that reports success although some state did not go back
- anything that lets a user who is not root control a machine
