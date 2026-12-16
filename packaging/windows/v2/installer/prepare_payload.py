"""Prepare one verified offline payload for both Inno Setup and portable ZIP."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile

SOURCE_SHA256 = "0d37126c876c2a8a28c2dcda09e2e4d2d78ad86873c31ea51684d2f61e10623d"
SOURCE_COMMIT = "b6e131387619f8760a77d4a4a8a4751c0bf2aad1"
EXCLUDED_TEST_RESOURCES = {
    "payload/migration/_internal/tcl8/8.5/tcltest-2.5.7.tm":
        "df623d89cef0fa5d2c53cb9ace1ee8ff4afd5a735ab6d86e68757da89122f26b",
}

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source_zip", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if sha(args.source_zip) != SOURCE_SHA256:
        raise SystemExit("Source archive identity mismatch")
    if args.output.exists():
        raise SystemExit("Output must be a new directory")
    args.output.mkdir(parents=True)
    stage = args.output / "unified-payload"
    stage.mkdir()
    with zipfile.ZipFile(args.source_zip) as source:
        if source.testzip() is not None:
            raise ValueError("Source archive CRC failed")
        sbom = json.loads(source.read("sbom.cdx.json"))
        expected = {c["name"]: c["hashes"][0]["content"] for c in sbom["components"]
                    if c.get("type") == "file"}
        seen = set()
        excluded = {}
        for item in source.infolist():
            if item.is_dir():
                continue
            name = item.filename
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith("/") or "\\" in name or ":" in name
                    or any(p in (".", "..") for p in parts)
                    or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("Unsafe archive entry: " + name)
            if name == "sbom.cdx.json":
                continue
            if name not in expected:
                raise ValueError("Unlisted source entry: " + name)
            data = source.read(item)
            actual_hash = hashlib.sha256(data).hexdigest()
            if actual_hash != expected[name]:
                raise ValueError("Source file hash mismatch: " + name)
            if name in EXCLUDED_TEST_RESOURCES:
                if actual_hash != EXCLUDED_TEST_RESOURCES[name]:
                    raise ValueError("Known test resource identity changed: " + name)
                excluded[name] = actual_hash
                continue
            if not (name.startswith(("payload/", "licenses/")) or name == "THIRD_PARTY_NOTICES.txt"):
                continue
            if name.casefold() in seen:
                raise ValueError("Duplicate Windows filename: " + name)
            seen.add(name.casefold())
            target = stage.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if len(expected) != sum(not x.is_dir() and x.filename != "sbom.cdx.json"
                                for x in source.infolist()):
            raise ValueError("Source inventory count mismatch")
    (stage / "licenses" / "Inno-Setup-License.txt").write_bytes(
        (Path(__file__).parent / "Inno-Setup-License.txt").read_bytes())
    with (stage / "THIRD_PARTY_NOTICES.txt").open("ab") as notice:
        notice.write(b"\nInno Setup 6.7.4: outer graphical installer runtime only. "
                     b"See licenses/Inno-Setup-License.txt. https://jrsoftware.org/\n")
    for required in ("payload/app/ZhangdengV2.exe", "payload/migration/MigrationWizard.exe",
                     "payload/src/super_brain/storage.py", "licenses/LGPL-3.0.txt"):
        if not (stage / required).is_file():
            raise ValueError("Missing required payload: " + required)
    (stage / "DIAGNOSTIC.txt").write_text(
        "掌灯 V2 工程诊断候选\n来源产品提交 " + SOURCE_COMMIT +
        "\n仅供隔离验证。程序文件与个人资料分开，迁移及授权需用户另行确认。"
        "\n文件整理执行能力默认关闭。\n", encoding="utf-8")
    files = sorted(p for p in stage.rglob("*") if p.is_file())
    test_markers = ("test", "probe", "injectfailure", "isolationprobe")
    remaining_test_assets = [p.relative_to(stage).as_posix() for p in files
                             if any(marker in p.relative_to(stage).as_posix().casefold()
                                    for marker in test_markers)]
    if remaining_test_assets:
        raise ValueError("Test-only assets remain in formal payload: " + repr(remaining_test_assets[:20]))
    components = [c for c in sbom["components"] if c.get("type") != "file"]
    for path in files:
        name = path.relative_to(stage).as_posix()
        components.append({"type": "file", "name": name,
                           "hashes": [{"alg": "SHA-256", "content": sha(path)}]})
    sbom["components"] = components
    sbom["metadata"]["component"]["properties"] = [
        {"name": "zhangdeng:source-commit", "value": SOURCE_COMMIT},
        {"name": "zhangdeng:release-status", "value": "diagnostic-not-approved"}]
    (stage / "sbom.cdx.json").write_text(json.dumps(sbom, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    files = sorted(p for p in stage.rglob("*") if p.is_file())
    with zipfile.ZipFile(args.output / "Zhangdeng-V2-Diagnostic-Portable.zip", "x",
                         zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(stage).as_posix(), (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compresslevel=3)
    manifest = {p.relative_to(stage).as_posix(): sha(p) for p in files}
    (args.output / "payload-manifest.json").write_text(json.dumps({
        "source_commit": SOURCE_COMMIT, "source_zip_sha256": SOURCE_SHA256,
        "max_relative_length": max(map(len, manifest)), "files": manifest,
        "excluded_test_resources": excluded},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(files), "max_relative_length": max(map(len, manifest)),
                      "excluded_test_resources": excluded,
                      "zip_sha256": sha(args.output / "Zhangdeng-V2-Diagnostic-Portable.zip")}))

if __name__ == "__main__":
    main()
