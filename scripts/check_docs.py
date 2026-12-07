from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"(?<!!)\[[^]]+\]\(([^)]+)\)")
REQUIRED = (
    "README.md",
    "PRODUCT.md",
    "AGENTS.md",
    "docs/UA_ONBOARDING.md",
    "docs/architecture.md",
    "docs/repository-map.md",
    "docs/roles-and-security.md",
    "docs/visualizations/README.md",
    ".ua/knowledge-graph.json",
    ".ua/analysis-report.json",
)

FILE_NODE_TYPES = {
    "file",
    "config",
    "document",
    "service",
    "pipeline",
    "table",
    "schema",
    "resource",
    "endpoint",
}
GIT = shutil.which("git") or "/usr/bin/git"

GENERATED_PATHS = (
    ".archify/",
    ".ua/",
    "docs/visualizations/",
    "docs/UA_ONBOARDING.md",
)


def local_target(source: Path, raw: str) -> Path | None:
    target = raw.strip().split(maxsplit=1)[0].strip("<>")
    if not target or target.startswith(("#", "http://", "https://", "mailto:")):
        return None
    path_text = unquote(target.split("#", 1)[0])
    if not path_text:
        return None
    if path_text.startswith("/"):
        return ROOT / path_text.removeprefix("/")
    return source.parent / path_text


def git_lines(*args: str) -> list[str]:
    result = subprocess.run(  # noqa: S603 - fixed executable; arguments are internal constants
        [GIT, *args], cwd=ROOT, check=True, capture_output=True, text=True
    )
    return [line for line in result.stdout.splitlines() if line]


def is_generated(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix) for prefix in GENERATED_PATHS)


def architecture_artifact_errors() -> list[str]:
    errors: list[str] = []
    graph = json.loads((ROOT / ".ua/knowledge-graph.json").read_text())
    report = json.loads((ROOT / ".ua/analysis-report.json").read_text())
    analyzed_commit = report["analyzedCommit"]
    try:
        resolved_commit = git_lines("rev-parse", "--verify", f"{analyzed_commit}^{{commit}}")[0]
    except (subprocess.CalledProcessError, IndexError):
        return [f"Understand Anything analyzedCommit does not resolve: {analyzed_commit}"]

    if resolved_commit != analyzed_commit:
        errors.append("Understand Anything analyzedCommit is not a full commit identity")
    if graph.get("project", {}).get("gitCommitHash") != analyzed_commit:
        errors.append("knowledge graph and analysis report commit identities differ")

    inventory = set(report["coverage"]["fileInventory"])
    graph_paths = {
        node["filePath"]
        for node in graph.get("nodes", [])
        if node.get("type") in FILE_NODE_TYPES and node.get("filePath")
    }
    for path in sorted(inventory - graph_paths):
        errors.append(f"knowledge graph missing analyzed file: {path}")
    for path in sorted(graph_paths - inventory):
        errors.append(f"knowledge graph file absent from analyzed inventory: {path}")

    drift = {
        *git_lines("diff", "--name-only", analyzed_commit, "HEAD", "--", "."),
        *git_lines("diff", "--cached", "--name-only", "--", "."),
        *git_lines("diff", "--name-only", "--", "."),
        *git_lines("ls-files", "--others", "--exclude-standard", "--", "."),
    }
    for path in sorted(path for path in drift if not is_generated(path)):
        errors.append(f"architecture artifacts stale for non-generated path: {path}")

    for candidate_path in sorted(ROOT.glob(".archify/*/candidate.json")):
        candidate = json.loads(candidate_path.read_text())
        revision = candidate.get("meta", {}).get("repository", {}).get("revision")
        output = candidate.get("meta", {}).get("output")
        if revision != analyzed_commit:
            errors.append(
                f"Archify candidate revision mismatch: {candidate_path.relative_to(ROOT)}"
            )
        if not output or not (ROOT / output).is_file():
            errors.append(f"Archify output missing for {candidate_path.relative_to(ROOT)}")
    return errors


def main() -> None:
    missing = [path for path in REQUIRED if not (ROOT / path).exists()]
    broken: list[str] = []
    for source in sorted([ROOT / "README.md", *ROOT.glob("docs/**/*.md")]):
        for raw in LINK.findall(source.read_text()):
            target = local_target(source, raw)
            if target is not None and not target.resolve().exists():
                broken.append(f"{source.relative_to(ROOT)} -> {raw}")

    artifact_errors = [] if missing else architecture_artifact_errors()
    if missing or broken or artifact_errors:
        details = [*(f"missing required file: {path}" for path in missing)]
        details.extend(f"broken local link: {link}" for link in broken)
        details.extend(artifact_errors)
        raise SystemExit("Documentation check failed:\n- " + "\n- ".join(details))

    print("Documentation check passed")


if __name__ == "__main__":
    main()
