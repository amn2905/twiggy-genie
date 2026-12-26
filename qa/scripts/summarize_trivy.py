"""Summarize Trivy JSON scan files under qa/results/trivy/ (zero secret output)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

IMAGES = (
    "twiggy-genie-qa-qa-commerce-api",
    "twiggy-genie-qa-qa-mcp-server",
    "twiggy-genie-qa-qa-genie-agent",
    "twiggy-genie-qa-qa-web",
)


def main() -> int:
    in_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("qa/results/trivy")
    for img in IMAGES:
        fp = in_dir / f"{img}.json"
        if not fp.exists():
            print(f"{img}: MISSING ({fp})")
            continue
        data = json.loads(fp.read_text(encoding="utf-8"))
        os_info = data.get("Metadata", {}).get("OS", {})
        high = crit = fixable = secrets = 0
        py_rows: list[tuple[str, str, str, str, str]] = []
        os_rows: list[tuple[str, str, str, str]] = []
        for res in data.get("Results", []):
            rtype = res.get("Type", "")
            for v in res.get("Vulnerabilities") or []:
                sev = v.get("Severity", "")
                if sev == "HIGH":
                    high += 1
                elif sev == "CRITICAL":
                    crit += 1
                if v.get("FixedVersion"):
                    fixable += 1
                if rtype == "python-pkg":
                    py_rows.append(
                        (
                            v.get("PkgName", ""),
                            v.get("InstalledVersion", ""),
                            v.get("FixedVersion", "") or "NONE",
                            sev,
                            v.get("VulnerabilityID", ""),
                        )
                    )
                else:
                    os_rows.append(
                        (
                            v.get("PkgName", ""),
                            v.get("InstalledVersion", ""),
                            v.get("VulnerabilityID", ""),
                            v.get("FixedVersion", "") or "NONE",
                        )
                    )
            secrets += len(res.get("Secrets") or [])
        print(
            f"=== {img} ({os_info.get('Family', '')} {os_info.get('Name', '')}) ==="
        )
        print(f"  HIGH={high} CRITICAL={crit} FIXABLE={fixable} SECRETS={secrets}")
        if py_rows:
            print(f"  PYTHON_SBOM_OR_PKG: {py_rows}")
        if os_rows:
            print(f"  OS_COUNT={len(os_rows)} SAMPLE={os_rows[:8]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
