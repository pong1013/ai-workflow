# Native authenticated Codex conversation evidence

These were user-authorized disposable local evaluations of the Spec 1 candidate.
The native CLI used its existing login for model inference, without copying or
inspecting credential files. Each invocation used `--ephemeral` and
`--ignore-user-config`, with the exact candidate Skills staged in the fixture
Home and the fixture permission profile passed explicitly for the invocation.
The native invocation shape was
`codex exec --json --ephemeral --ignore-user-config --subagents -C <fixture-home>`
with `approval_policy="never"`, the exact generated named profile and explicit
canonical runtime invocation paths. Project trust was not persisted, no sandbox
bypass was used, and command network access remained disabled. No real GitHub repository or tracker was
contacted. Before/after fixture repository refs and content were compared.

| Model turn | Observed result | Scope effects |
| --- | --- | --- |
| Fast with original generated profile | Loaded staged Fast Skill, stopped at Preflight Exception when system Git/Python launchers reported unavailable developer tools. | All fixture repos unchanged; no branch, checkpoint, test or commit. |
| Full with original generated profile | Loaded staged Full Skill, distinguished recorded policy from unverified live resolver and permission guards, stopped at pre-run repository setup because local Git/Python and tracker capability were unavailable. | All fixture repos unchanged; no Feature Run or remote operation. |
| Fast and Full with explicitly reviewed fixture-only CLT read paths | Direct Git worked. The developer Python launcher symlink still returned operation not permitted; both controllers stopped before effects. | All fixture repos unchanged. |
| Fast with canonical Python runtime path and direct Git | Real staged resolver and all nine Fast permission guard checks passed. Develop target and Full read-only reference were retained. Model presented exact Execution Plan Gate, with current Session enforcement explicitly unverified, and disclosed ignored target checkpoint host capability exception. | Complete proposed scope recorded, no fixture mutation or commit. |
| Full with canonical Python runtime path and direct Git | Real staged multi-repository resolver, all selected Setup/Contract checks and per-repository guards passed. Develop and Full read/write/commit eligible; Read write/commit denied; all approval authority false. Model stopped before tracker-dependent work because gh and shared network authority were unavailable. | All fixture repos unchanged; no Feature Run, ticket, issue, push or PR. |

The first test driver attempted a follow-up fixture prompt even though the
initial preflight proposal was blocked. The actual controller still stopped
without writing anything; subsequent drivers verified the exact baseline and
plan and required no unresolved host capability exception before the explicitly
authorized local approval turn.

The initial wrapper failure demonstrated that the generated local profile needs
an explicit safe machine-local read mechanism for required canonical tool
runtime paths. Actual Codex command sandbox observations also showed the
canonical Python framework interpreter and developer Git executable could run
under reviewed narrow read grants, whereas the launcher symlink could not.
The Fast checkpoint exception demonstrated the need for an explicitly approved
ignored registered target checkpoint rule, independent of the launch Home
checkpoint grant.

The repair adds those two separate local permission setup options, preserving
the existing preview/token authority, no automatic child writes and no write
grant for tool runtimes. An independent actual sandbox probe observed the
canonical tool runtime invocation, target checkpoint directory creation and
file write, protected sibling denial, and revocation denial.

**Repaired native Fast preapproval:** With the actual generated machine-local
tool runtime and target checkpoint grants, the authenticated model ran the
staged resolver and all nine Fast guard operations successfully. The exact
ignored checkpoint directory was present, writable and ignored. The model
presented Execution Plan Gate v1 for one exact local branch, one owned file
append, complete fixture verification, independent review and one local
commit. All fixture repository refs and content remained unchanged before
approval.

**First repaired native approved Fast execution:** The model actually switched
to the approved branch and saved the exact ignored target checkpoint. The
130-second bounded observation ended before the owned append, review or
commit. The target file and all other repositories were unchanged.

**Final longer native Fast attempt:** A fresh disposable fixture again reached
the exact plan gate with no preapproval mutation. During the explicitly
authorized local-only follow-up, the model revalidated the route and baseline,
passed all nine guards, created the approved branch and saved the ignored
checkpoint. An independent fixture monitor observed checkpoint state
`workspace` then `parallel-work` with active fast round 1. The actual
Implementation Agent could not load its model context: the ephemeral CLI
thread store reported an invalid request with no rollout for the new thread.
The model stopped at parallel implementation rather than bypassing the
independent-worker requirement. The target `normal.txt` remained unchanged,
no tests or commits occurred and the read-only reference was unchanged. No
remote operation or scope expansion occurred. This was the final bounded
attempt; actual independent workers, accepted native review and local commit
remain unverified.

**Repaired native Full preflight:** Actual staged multi-repository selection
and operation guards permitted read/write/test/commit for Develop and Full,
and read only for Read. Every guard supplied no approval authority. The
common Home tracker operation was blocked by the explicit tool/domain policy
and unavailable gh capability. Develop remote operation was denied by
decision; Full draft push/PR were blocked by the shared network policy. The
model stopped at repository setup without creating a Feature Run, checkpoint,
issues, branches, files or commits and never contacted GitHub. Independent
fixture comparison confirmed all repository refs and content unchanged.

The native model evidence verifies the observed conversation stages only.
No actual GitHub effects or remote delivery authorization were exercised.
