# Contributing

Bug reports, questions and small fixes are welcome. For a larger change, open
an issue first and describe the problem before the solution.

## Set up

You need x86-64 Linux, Rust 1.87 or later, [uv](https://docs.astral.sh/uv/) and
Node 22.18 or later.

```sh
rustup target add x86_64-unknown-linux-musl
./check
```

`./check` runs everything that needs no virtual machine, in about half a
minute. `./check rust python` runs only those parts. GitHub runs the same
command.

| Part | What it does |
|---|---|
| `rust` | Format, lints and tests of the runner, agent and notebook |
| `offline` | The real runner and agent on 1,010 jobs and their faults, with a process fork in place of the machine |
| `python` | Format, lints, strict types and tests, also against the real runner |
| `typescript` | The same for the TypeScript client |
| `page` | The live page’s session and recording tests, with a simulated server |
| `evidence` | Every published result again, from its raw log |
| `docs` | Links, headings, figures and the numbers on the front page |
| `shell` | The scripts that a user runs |

A change to `mark` or `rewind` lives in
[our virtax fork](https://github.com/hicksonhaziel/virtax/tree/mulligan) and
needs [the lab](docs/lab.md). Never load a test kernel module on a machine you
care about.

## Rules

- **Never make a check weaker to get a run through.** If a check is wrong, show
  why first.
- **A test must fail without the thing it tests.** Take the fix out and look.
- **A number needs its raw log**, its conditions and a command that computes it
  again. Failed runs stay in the record.
- **An error after a mark is final.** No retry, no tolerance, no sleep.
- Pages change in the same commit as the code they describe.
- Raw logs are never edited. If something private has to come out, the page
  says what.

## Commits

One idea each. The subject is a command of at most 72 characters with the area
in front, such as `client: refuse a second reply`. The body says why, and how
it was checked.

By contributing you agree that your work is under the
[Apache License 2.0](LICENSE).
