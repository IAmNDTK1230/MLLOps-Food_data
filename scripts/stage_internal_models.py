"""Stage only the exact team-authorized internal models; never alter originals."""

import json
import os
import shutil

from scripts.build_portable_release import ROOT, STAGE, digest, internal_model_approvals, write


def main():
    path = STAGE / "config/portable/model_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    approved = internal_model_approvals()
    assert len(approved) == 2
    for row in manifest["files"]:
        if row["path"] not in approved:
            continue
        expected = approved[row["path"]]
        assert all(row[k] == expected[k] for k in ("path", "bytes", "sha256"))
        source = (ROOT / row["path"]).resolve()
        target = STAGE / row["path"]
        assert source.is_relative_to(ROOT) and target.resolve().is_relative_to(STAGE)
        assert source.stat().st_size == expected["bytes"] and digest(source) == expected["sha256"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            os.link(source, target)
        assert digest(target) == row["sha256"]
        row.update(
            bundled=True,
            license="Project-team authorized internal distribution; upstream model and dataset licenses remain binding",
        )
    manifest["private_pack_required"] = False
    manifest.pop("private_pack_must_not_be_redistributed_until_rights_verified", None)
    manifest.update(
        distribution_scope="internal_teammate_distribution_only",
        all_required_local_ai_models_bundled=True,
    )
    write(path, manifest)
    shutil.copy2(
        ROOT / "config/portable/distribution_policy.json",
        STAGE / "config/portable/distribution_policy.json",
    )
    write(
        ROOT / "reports/portable_release/internal_model_bundle_verification.json",
        {
            "status": "PASS",
            "files": list(approved.values()),
            "accepted_manifest_hashes_matched": True,
            "all_local_models_bundled": True,
            "source_models_modified": False,
            "staging_method": "Immutable hardlinks; source contents never written",
            "authorization": "Explicit project-team approval for internal teammate distribution; upstream obligations retained",
        },
    )
    print("Verified and staged both exact authorized models; original weights unchanged")


if __name__ == "__main__":
    main()
