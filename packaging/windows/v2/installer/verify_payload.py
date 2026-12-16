"""Compare the portable ZIP, its SBOM and an extracted Inno payload without installing."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("portable", type=Path)
    parser.add_argument("extracted_version", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.portable) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP CRC failure")
        names = [i.filename for i in archive.infolist() if not i.is_dir()]
        if len(names) != len(set(n.casefold() for n in names)):
            raise ValueError("Duplicate Windows paths")
        test_markers = ("test", "probe", "injectfailure", "isolationprobe")
        offenders = [name for name in names
                     if any(marker in name.casefold() for marker in test_markers)]
        if offenders:
            raise ValueError("Test-only assets remain in the distributable payload: "
                             + repr(offenders[:20]))
        sbom = json.loads(archive.read("sbom.cdx.json"))
        listed = {c["name"]: c["hashes"][0]["content"] for c in sbom["components"]
                  if c.get("type") == "file"}
        if set(names) != set(listed) | {"sbom.cdx.json"}:
            raise ValueError("SBOM file set mismatch")
        extracted = {p.relative_to(args.extracted_version).as_posix()
                     for p in args.extracted_version.rglob("*") if p.is_file()}
        if extracted != set(names):
            raise ValueError("Extracted file set mismatch: " + repr(extracted ^ set(names))[:500])
        for name in names:
            if name.startswith("/") or "\\" in name or ".." in PurePosixPath(name).parts:
                raise ValueError("Unsafe archive name")
            content = archive.read(name)
            if name in listed and digest(content) != listed[name]:
                raise ValueError("SBOM hash mismatch: " + name)
            with (args.extracted_version / name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest(content):
                    raise ValueError("EXE/ZIP hash mismatch: " + name)
    print(json.dumps({"status": "PASS", "identical_files": len(names),
                      "sbom_hashes": len(listed), "scope": "static extracted payload comparison"}))

if __name__ == "__main__":
    main()
