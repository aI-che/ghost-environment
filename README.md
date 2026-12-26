# Ghost Environment

**0.5.0-beta.4** · Linux · Python 3.12 · [MIT](LICENSE) · [Türkçe kullanım kılavuzu](README.tr.md)

Ghost is a command-line tool for inspecting unfamiliar Python and Node.js projects before installing dependencies. It reports what the project declares, what the machine provides and which requirements still need attention.

After cloning on Linux, enable the launcher and the two integration test helpers once.

```bash
chmod +x ghost tests/integration/devbox/bin/nix tests/integration/devbox/offline
```

## Try it on the included examples

Run these commands from the repository root. Inspection uses the Python standard library and does not run the example applications.

```bash
./ghost explain --project examples/mixed --only service:PostgreSQL
./ghost risk --project examples/npm
./ghost fix --project examples/mixed --dry-run
```

An exit code of `4` indicates something needs review. The mixed example intentionally lacks some pinned dependencies. Inspect the report before changing the environment.

## Plan an offline setup

```bash
./ghost setup --project examples/mixed --offline --dry-run
```

Python restoration requires a local uv installation, venv support and verified packages. Node.js restoration requires a supported npm v3 lockfile and local NVM. Offline setup cannot fetch missing packages. Dependency installation and application verification require separate approval.

| Task | Guide in Turkish |
| --- | --- |
| Install or remove the CLI | [Installation](docs/BETA.md) |
| Interpret the dependency report | [Explain](docs/EXPLAIN.md) |
| Restore Node.js and mixed projects | [Restore](docs/F3.md) |
| Configure PostgreSQL and Docker Compose | [Services](docs/F4.md) |
| Move an offline bundle between machines | [Transfer](docs/F5.md) |

## Run the tests

```bash
PYTHONPATH=src /usr/bin/python3 -BS -m unittest discover -s tests -v
```

See [beta 4 acceptance results](docs/BETA4.md) for the tested configurations and limitations.
