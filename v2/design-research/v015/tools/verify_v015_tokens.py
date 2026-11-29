"""Check V0.15 candidate text and semantic color pairs against WCAG contrast math."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TOKENS = ROOT / "v2/design-research/v015/design-system/tokens.json"
OUTPUT = ROOT / "v2/design-research/v015/evidence/token-contrast-visual-fix01.json"


def luminance(color: str) -> float:
    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground: str, background: str) -> float:
    high, low = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def main() -> int:
    tokens = json.loads(TOKENS.read_text(encoding="utf-8"))
    checks: list[dict[str, object]] = []
    for theme_name, theme in tokens["theme"].items():
        pairs = [
            ("ink on canvas", theme["ink"], theme["canvas"]),
            ("ink on surface", theme["ink"], theme["surface"]),
            ("muted on canvas", theme["mutedInk"], theme["canvas"]),
            ("muted on surface", theme["mutedInk"], theme["surface"]),
            ("muted on rail", theme["mutedInk"], theme["railSurface"]),
            ("muted on raised surface", theme["mutedInk"], theme["surfaceRaised"]),
            ("primary on surface", theme["primary"], theme["surface"]),
            ("on-primary on primary", theme["onPrimary"], theme["primary"]),
            ("on-danger on danger", theme["onDanger"], theme["danger"]),
            ("danger on danger surface", theme["danger"], theme["dangerSurface"]),
            ("warning on warning surface", theme["warning"], theme["warningSurface"]),
            ("success on success surface", theme["success"], theme["successSurface"]),
            ("info on info surface", theme["info"], theme["infoSurface"]),
        ]
        for name, foreground, background in pairs:
            value = contrast(foreground, background)
            target = 7.0 if name.startswith("muted on") else 4.5
            checks.append({"theme": theme_name, "pair": name, "foreground": foreground, "background": background, "ratio": round(value, 3), "target": target, "pass": value >= target})
    summary = {"status": "candidate token check, not a formal WCAG conformance claim; muted body/support text target is 7:1", "pair_count": len(checks), "pass_count": sum(bool(item["pass"]) for item in checks), "failures": [item for item in checks if not item["pass"]], "checks": checks}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['pass_count']}/{summary['pair_count']} text pairs meet their contrast target")
    return 0 if summary["pass_count"] == summary["pair_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
