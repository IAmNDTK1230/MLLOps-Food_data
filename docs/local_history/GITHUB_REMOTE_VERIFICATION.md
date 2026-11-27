# GitHub remote verification

Date: 2026-11-26 (Asia/Saigon). **PASS — owner-confirmed remote identity and read access verified. Integration is proposed only.**

Authoritative URL: https://github.com/IAmNDTK1230/MLLOps-Food_data

This supersedes the inaccessible earlier `IAmNDK1230/MLOps-Food_data` candidate and the access blocker in `<MAIN_ROOT>/docs/local_history/FINAL_GITHUB_READINESS.md`. That older report is historical evidence, not current remote-access status.

Independent `git ls-remote --symref` returned default branch `main`, HEAD `65eadd438885bf0ca0732431c2f661e49a116d2d`, and one branch `refs/heads/main`. A genuine filtered clone independently confirmed its origin URL, `origin/HEAD -> origin/main`, the same HEAD, and a non-shallow history of 10 commits. The latest five commit dates are Oct 25–27, 2026. No README lookup was treated as proof.

The isolated clone is `<LOCAL_PATH>`. It is inside the ignored local audit directory, separate from the extracted source. No worktree checkout or LFS smudging was performed. Existing user checkouts/uncommitted work were not overwritten. Its branch refs are main, origin/main and origin/HEAD; no feature branch or integration was applied in this presentation/monitoring task.

## Secret and file audit

**PASS within stated coverage:** 480 reachable historical blobs, 3,033,000 bytes, zero missing reachable objects after a bounded source fetch. Zero credential-signature or configured-local-secret equality findings. The HEAD tree contains 398 files; its blobs are included in that history scan. Secret values were never printed. Scanning checks AWS access keys/assignments, Snowflake/database credential assignments and URLs, W&B/Hugging Face tokens/assignments, GitHub tokens and private keys, plus exact configured local credential values. This is pattern-based evidence, not a guarantee against every possible secret encoding or format.

Coverage is the fetched main branch's reachable blobs, including removed historical files; tags were not fetched and unreachable/deleted remote refs are not audited. No intended commit or staged integration exists, so a future staged-content scan remains **NOT TESTED**. Seven paths rejected by the local private-path policy are empty `.gitkeep` markers under data/logs/models/state, not credential findings. No models, datasets, dumps, indexes, Docker volumes, credentials or release archives were copied from the working project.

A fresh source comparison found 154 byte-identical files, 128 different files requiring review (including newline-only differences), and 606 local-only candidates. 116 remote-only paths are preserved. This is an inventory, not authorization to copy all candidates. `src/sales/cross_hybrid.py` and `src/ui/cross_chat_view.py` are absent from remote HEAD, so copying these files alone would not establish their full dependencies.

## Safe integration proposal

Use `feature/foody-cicd-integration` from verified `origin/main`. First perform a source-only worktree checkout with an explicit reviewed path list; inspect status and preserve any existing changes. Review the validated source dependency set and existing remote files, compare patches, and integrate changes in small units. Preserve remote-only files; never blanket-copy the extraction or overwrite `.git`. Keep real environments, source data, checkpoints, indexes, SQLite ledgers, cache, binary artifacts and ZIPs excluded. Recheck actual tracked/index content and reachable history, then run CI from that genuine checkout with its own root-bound tools. This task's source comparison and scan are not a genuine-checkout CI run.

Only after preparing that source worktree and confirming its state, the branch command is:

```powershell
git -C '<verified-source-checkout>' switch -c feature/foody-cicd-integration origin/main
```

No commit/push/merge/deploy command was executed or authorized by this report. No write permission to GitHub was tested. Current source tests and earlier CI reports remain separate evidence. Detailed remote and comparison manifests are local ignored audit evidence under `logs/monitoring_audit_20261126/`.
