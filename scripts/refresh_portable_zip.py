"""Incremental ZIP refresh: copy unchanged compressed member spans verbatim.

No model/data entry is recompressed and no new extracted project is created.
The only temporary artifact is the atomic update file beside the existing ZIP.
"""

import copy
import json
import os
import zipfile

from scripts import build_portable_release as build


def allowed(path):
    rel = path.relative_to(build.STAGE)
    return path.is_file() and not (
        (path.name.startswith(".env") and path.name != ".env.example")
        or rel.as_posix() in build.PRIVATE_MODELS
        or any(part in {"diagnostics", "__pycache__"} for part in rel.parts)
        or path.suffix in {".pyc", ".pyo", ".pem", ".p8", ".key"}
    )


def refresh():
    archive = build.ARCHIVE
    metadata_path = build.ROOT / "dist/RELEASE_ARCHIVE_METADATA.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    original_sha = build.digest(archive)
    assert metadata["archive"] == archive.name and metadata["sha256"] == original_sha, (
        "Candidate identity changed; refusing update"
    )
    pending = archive.with_suffix(".zip.updating")
    assert not pending.exists(), "Review previous pending update first"
    files = {
        p.relative_to(build.STAGE).as_posix(): p
        for p in build.STAGE.rglob("*")
        if allowed(p) and p.name != "SHA256SUMS.txt"
    }
    sums = {rel: build.digest(path) for rel, path in files.items()}
    checksum = build.STAGE / "SHA256SUMS.txt"
    checksum.write_text(
        "".join(sums[rel] + "  " + rel + "\n" for rel in sorted(sums)), encoding="utf-8"
    )
    files["SHA256SUMS.txt"] = checksum
    preserved = 0
    compressed_bytes = 0
    changed = []
    with zipfile.ZipFile(archive) as source:
        previous = dict(
            (line.split("  ", 1)[1], line.split("  ", 1)[0])
            for line in source.read(build.STAGE.name + "/SHA256SUMS.txt").decode().splitlines()
        )
        assert set(previous) <= set(sums), "Unexpected deletion from reviewed candidate"
        changed_set = {rel for rel in sums if previous.get(rel) != sums[rel]} | {"SHA256SUMS.txt"}
        approved = build.internal_model_approvals()
        for rel in changed_set:
            if files[rel].stat().st_size < 32 * 1024 * 1024:
                continue
            assert (
                rel in approved
                and sums[rel] == approved[rel]["sha256"]
                and files[rel].stat().st_size == approved[rel]["bytes"]
            ), "Unapproved large artifact change; refusing recompression"
        infos = sorted(source.infolist(), key=lambda info: info.header_offset)
        assert len({info.filename for info in infos}) == len(infos)
        with (
            archive.open("rb") as original,
            zipfile.ZipFile(
                pending, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True
            ) as target,
        ):
            for index, info in enumerate(infos):
                rel = info.filename.removeprefix(build.STAGE.name + "/")
                assert rel in files
                if rel in changed_set:
                    target.write(files[rel], info.filename)
                    changed.append(rel)
                    continue
                # ZipFile's central-directory writer serializes the copied
                # ZipInfo with the new offset. Local header/compressed data/
                # optional descriptor bytes are copied unchanged, in chunks.
                end = infos[index + 1].header_offset if index + 1 < len(infos) else source.start_dir
                remaining = end - info.header_offset
                assert remaining > 0
                original.seek(info.header_offset)
                target.fp.seek(target.start_dir)
                cloned = copy.copy(info)
                cloned.header_offset = target.fp.tell()
                while remaining:
                    block = original.read(min(8 * 1024 * 1024, remaining))
                    assert block
                    target.fp.write(block)
                    remaining -= len(block)
                target.filelist.append(cloned)
                target.NameToInfo[cloned.filename] = cloned
                target.start_dir = target.fp.tell()
                target._didModify = True
                preserved += 1
                compressed_bytes += info.compress_size
            old_names = {info.filename.removeprefix(build.STAGE.name + "/") for info in infos}
            for rel in sorted(set(files) - old_names):
                target.write(files[rel], build.STAGE.name + "/" + rel)
                changed.append(rel)
    with zipfile.ZipFile(pending) as checked:
        assert checked.testzip() is None, "Updated archive CRC failure; original is preserved"
        assert len(checked.namelist()) == len(files) == len(set(checked.namelist()))
    assert build.digest(archive) == original_sha, "Original ZIP changed during refresh"
    os.replace(pending, archive)
    scan = build.scan_zip()
    new_sha = build.digest(archive)
    build.write(
        metadata_path,
        {
            "archive": archive.name,
            "bytes": archive.stat().st_size,
            "sha256": new_sha,
            "security": scan["status"],
            "incremental_update_from_sha256": original_sha,
        },
    )
    (archive.parent / (archive.name + ".sha256")).write_text(
        new_sha + "  " + archive.name + "\n", encoding="ascii"
    )
    result = {
        "status": "PASS",
        "method": "Existing compressed members reused verbatim; exact team-authorized models added with small documentation/script updates",
        "previous_sha256": original_sha,
        "archive_sha256": new_sha,
        "archive_bytes": archive.stat().st_size,
        "unchanged_members_reused": preserved,
        "unchanged_compressed_bytes_reused": compressed_bytes,
        "changed_or_added_members": changed,
        "existing_model_or_dataset_members_recompressed": 0,
        "authorized_models_added": [p for p in changed if p in approved],
        "crc": "PASS",
        "basic_security_scan": scan["status"],
        "deep_final_archive_audit": "REQUIRED_AFTER_REFRESH",
    }
    build.write(build.ROOT / "reports/portable_release/incremental_archive_refresh.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    refresh()
