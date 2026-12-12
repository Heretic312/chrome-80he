# CHROME-80HE CI proposal

Status: local proposal only. No repository changes, pushes, or workflow runs performed.

## Additions

- `.github/workflows/ci.yml`: manual-only CI on GitHub-hosted Ubuntu 24.04, read-only contents permission, immutable action SHAs, 15-minute job timeout, no persisted checkout credentials.
- `ci/requirements-ci.txt`: exact direct Python package versions. Transitive dependencies, Ubuntu packages, runner image and bootstrap pip are not locked or hashed; the workflow logs the resolved versions and audits the actual environment. Native SDK source remains pinned by the repository. ShellCheck comes from the runner image.
- `ci/validate_profiles.py`: strict JSON syntax, duplicate keys and nonstandard constants, required built-in profiles, real runtime parsing and deterministic RGB frame checks.
- `ci/mock_install.sh`: disposable prefix, non-root, install/update/conflict/uninstall checks and mock preview outside checkout. No service commands, no optional unit installation in this added test.

## Safety and limitations

The existing `tests/test_install.py` includes an offline foreground mock process invoked with the CLI `service` subcommand and unit-file creation under a temporary prefix. It does not start a systemd service or contact HID according to the inspected test. The existing suite is run as documented. No actual user service is started or enabled. The workflow refuses runners with HID raw nodes or a USB device directory and shadows systemctl with a failing stub; these are safeguards, not a sandbox for arbitrary malicious repository code. Only run trusted reviewed refs. No sudo or apt installation: hidapi packages are downloaded and extracted to a disposable directory. Package downloads and the vulnerability audit require networking; the pytest suite itself is intended to be offline. No live entry points are called by the added scripts.

The native SDK build, full pytest suite, dependency resolution, audit, ShellCheck and GitHub Actions execution have not been executed here. GitHub was accessible through the read-only connector, but container DNS could not resolve github.com. Local checks performed: YAML parse, manual trigger and permission assertions, Python compilation, Bash syntax, dry-run. Dependency versions are proposed exact direct pins, not a verified compatibility lock or proof of vulnerability-free dependencies. Audit failures should be reviewed, not bypassed. No full tree enumeration was available; the proposed CI workflow path returned 404, but check for all path collisions before copying.

## Review / proposed launch

Inspect the ZIP contents and compare with the target branch before applying. Proposed first change: add the four files listed above plus this review document (optional). No existing runtime code modifications. First launch: manually dispatch `CHROME-80HE offline CI` on the reviewed ref after it exists on the default branch; no automatic push/PR triggers. Separately approve any future push/PR trigger change. No launch until explicit approval.

Safe local check: `bash ci/mock_install.sh --dry-run`. Do not run the full suite on a desktop with attached hardware under this approval policy.
