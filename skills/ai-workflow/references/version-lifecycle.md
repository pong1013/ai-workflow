# Complete Workflow installation and activation

The first version-managed installation can be performed from the reviewed
product checkout with `scripts/install_workflow.py`. This bootstrap is
independent of previously installed Workflow Skills. Use the explicit Codex
USER home and a local Git checkout of the exact approved source revision.

The default operation is read-only preview. It validates the tracked Skill
set, product version, state-machine dependencies and referenced resources
against the source commit, inventories the occupied Workflow destinations and
reports any conflict. The displayed `planHash` binds source identity, the
installation destination, prior provenance and occupied Workflow bytes.
Approval is an external user decision; the token is evidence of the exact
preview. Pass `--apply --plan-hash <approved-plan-hash>` only after approval.
The bootstrap recomputes the plan and rejects drift.

An existing installation with no version manifest needs independently
reviewed legacy provenance. Use `--legacy-source <prior-checkout>` on both
commands. All pre-existing Workflow Skill directories must match their
reviewed prior source. An unrecognized or customized Workflow Skill prevents
activation until its contents have been preserved and the conflict resolved.
Other Skill names remain untouched.

## Retained package and active state

Within the specified USER home:

- `workflow-versions/versions/<packageId>/` retains the complete product
  package, including the source version and commit, a file-hash manifest,
  all Skills and plugin metadata. The package ID binds source identity and
  complete package contents. Existing packages are verified before reuse.
- `workflow-versions/current.json` records the activated package. The live
  `skills/` Workflow directories must match its manifest. A current manifest
  with different live bytes is reported as drifted.
- `workflow-versions/backups/<id>/` preserves the previously occupied
  Workflow Skill directories and prior installation evidence. The apply
  result reports the backup path.
- `workflow-versions/install.lock/` prevents concurrent activation operations.
  An interruption or incomplete restoration leaves the lock and recovery
  artifacts for inspection; do not remove it while another activation runs.

The installer prepares the complete package, verifies all staged bytes,
moves the previously occupied Workflow directories to a recoverable backup,
verifies the backup, promotes the staged set, and compares the complete live
Skill set with the incoming manifest. The current manifest changes only
after successful verification. A caught backup or activation failure restores
the previous occupied directories and leaves the prior active manifest
unchanged. If restoration itself fails, preserve the reported recovery
paths and lock and resolve the failure before further Workflow use. The
installer does not attempt to recover arbitrary interruptions automatically.

Use `--status --codex-home <home>` to report the active version and commit or
an absent, unmanaged, drifted or interrupted installation. A successful
changed activation requires restarting Codex so future Sessions load the
newly installed files. A running Session is not proven to have reloaded
them. The package store retains complete resources for version binding by
later Workflow lifecycle operations.

Installing the Workflow package does not authorize or perform Repository
Setup or Migration. Project compatibility and Run version binding are
separate lifecycle procedures.
