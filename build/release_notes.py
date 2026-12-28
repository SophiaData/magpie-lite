#!/usr/bin/env python3
"""Build a fork release's notes.

The fork publishes in jumps. A release therefore carries every upstream
release between the last published fork release and the upstream tag this
build took, not just the newest tag's one-line note. The notes are folded
into sections by kind, with each upstream version kept beside its change,
and the upstream installation boilerplate left out.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request

ZH_MARKER = "<!-- lang:zh -->"
UPSTREAM_MARKER = re.compile(r"<!--\s*magpie-upstream:\s*(v?\d+(?:\.\d+)+)\s*-->")

# Display order. New capabilities and measured performance come before the
# many small improvements and fixes in the middle of a jump this long.
CATEGORIES = ("功能", "性能", "改进", "修复", "安全", "文档", "其他")

_CATEGORY_NAMES = {
    "features": "功能", "feature": "功能", "新功能": "功能", "功能": "功能",
    "performance": "性能", "performance improvements": "性能", "性能": "性能",
    "性能改进": "性能", "性能优化": "性能",
    "improvements": "改进", "improvement": "改进", "改进": "改进",
    "bug fixes": "修复", "bug fix": "修复", "错误修复": "修复",
    "缺陷修复": "修复", "bug 修复": "修复", "修复": "修复",
    "security fixes": "安全", "security": "安全", "安全": "安全",
    "安全修复": "安全",
    "documentation": "文档", "docs": "文档", "文档": "文档",
    "changes": "其他", "changelog": "其他", "变更": "其他",
    "other": "其他", "其他": "其他",
}

_NOISE = {
    "各种改进和错误修复",
    "various improvements and bug fixes",
}


def trim_version(value: str) -> str:
    return value.strip().lstrip("vV")


def version_tuple(value: str):
    """Return (major, minor, patch) for a tag, or None when it is not one."""
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", trim_version(value))
    return tuple(int(part) for part in match.groups()) if match else None


def in_lang(markdown: str, lang: str = "zh") -> str:
    """The same choice update.InLang makes: Chinese after the marker, else English."""
    if ZH_MARKER not in markdown:
        return markdown.strip()
    before, zh = markdown.split(ZH_MARKER, 1)
    if lang == "zh" and zh.strip():
        return zh.strip()
    return before.strip()


def category_of(heading: str):
    key = " ".join(heading.strip().lower().split())
    return _CATEGORY_NAMES.get(key)


def _is_noise(text: str) -> bool:
    line = text.strip()
    lower = line.lower()
    if not line or lower in _NOISE:
        return True
    if line.startswith(("感谢", "Thanks", "Thanks to")):
        return True
    if "贡献墙" in line or ("usemagpie.ai/docs" in line and "contributors" in line):
        return True
    if "usemagpie.ai" in line and ("install.sh" in line or "下载" in line):
        return True
    return False


def clean_notes(markdown: str) -> str:
    """Pick one language, remove the Install section and leave the changes."""
    lines = []
    skip_level = 0
    for raw in in_lang(markdown).splitlines():
        stripped = raw.strip()
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*$", stripped)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            if not skip_level and title.lower() in ("install", "安装"):
                skip_level = level
                continue
            if skip_level and level <= skip_level:
                skip_level = 0
        if skip_level or _is_noise(stripped):
            continue
        lines.append(raw.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def digest(releases):
    """Fold the chosen language's notes into per-kind bullets and prose.

    Bullets are deduplicated across releases. Prose (benchmark paragraphs and
    tables) is kept in its own block because it often carries the numbers
    behind a performance change; exact repeats are dropped as well.
    """
    bullets = {cat: [] for cat in CATEGORIES}
    prose = {cat: [] for cat in CATEGORIES}
    seen_bullets = set()
    seen_prose = set()
    for release in releases:
        version = trim_version(str(release.get("version", "")))
        text = clean_notes(str(release.get("notes", "")))
        if not text:
            continue
        cat, area = "其他", ""
        block = []

        def flush():
            if not block:
                return
            paragraph = "\n".join(block).strip()
            block.clear()
            if not paragraph or _is_noise(paragraph):
                return
            key = (cat, paragraph)
            if key in seen_prose:
                return
            seen_prose.add(key)
            prose[cat].append((version, paragraph))

        for raw in text.splitlines():
            stripped = raw.strip()
            if not stripped:
                flush()
                continue
            if stripped.startswith("#"):
                flush()
                heading = re.match(r"^#{1,6}\s+(.*?)\s*$", stripped)
                name = heading.group(1).strip() if heading else stripped.lstrip("#").strip()
                kind = category_of(name)
                if kind:
                    cat, area = kind, ""
                else:
                    area = name
                continue
            if stripped.startswith(("- ", "* ")):
                flush()
                item = stripped[2:].strip()
                if _is_noise(item):
                    continue
                key = (cat, item)
                if key in seen_bullets:
                    continue
                seen_bullets.add(key)
                bullets[cat].append((version, area, item))
                continue
            block.append(raw.rstrip())
        flush()
    return bullets, prose


# GitHub refuses a release body longer than 125000 characters, so a long
# jump's notes stay under this budget instead.
BODY_LIMIT = 120000


def render_digest(releases, previous: str, current: str, limit: int | None = None) -> str:
    """Render the cumulative upstream changes as one markdown section.

    A long jump folds hundreds of upstream releases and can outgrow the
    release body limit. When limit is given, the oldest prose blocks and then
    the oldest bullets are dropped until the section fits, and a line at the
    end says how many were left out.
    """
    bullets, prose = digest(releases)
    chosen = [cat for cat in CATEGORIES if bullets[cat] or prose[cat]]
    if not chosen:
        raise RuntimeError("the upstream notes contained no changes")
    span = f"{previous} → {current}" if previous else current
    count = sum(len(bullets[cat]) for cat in CATEGORIES)
    counts = "、".join(f"{cat} {len(bullets[cat])} 条" for cat in CATEGORIES if bullets[cat])
    kept_bullets = {cat: list(bullets[cat]) for cat in CATEGORIES}
    kept_prose = {cat: list(prose[cat]) for cat in CATEGORIES}
    dropped = {"prose": 0, "bullets": 0}

    def render() -> str:
        out = [
            f"## 上游变更（{span}）",
            "",
            f"汇总 {len(releases)} 个上游版本的 {count} 条变更（{counts}）。按类型归并并去掉安装说明；括号内是对应的上游版本。",
            "",
        ]
        for cat in chosen:
            items, paragraphs = kept_bullets[cat], kept_prose[cat]
            if not items and not paragraphs:
                continue
            out += [f"### {cat}", ""]
            for version, area, item in items:
                prefix = f"【{area}】" if area else ""
                out.append(f"- {prefix}{item}（v{version}）")
            if paragraphs:
                out += ["", "#### 详细说明", ""]
                for version, paragraph in paragraphs:
                    out += [f"**v{version}**", "", paragraph, ""]
            out.append("")
        if dropped["prose"] or dropped["bullets"]:
            parts = []
            if dropped["prose"]:
                parts.append(f"{dropped['prose']} 条较早的详细说明")
            if dropped["bullets"]:
                parts.append(f"{dropped['bullets']} 条较早的变更记录")
            out += [
                f"> 为适应 GitHub Release 说明的长度上限，省略了 {'和'.join(parts)}；"
                "完整的上游说明见上游的 releases。",
                "",
            ]
        while out and not out[-1].strip():
            out.pop()
        return "\n".join(out)

    text = render()
    if limit is not None:
        while len(text) > limit:
            # The categories are ordered by importance and the entries within
            # each newest first, so the tail is the least worth keeping.
            for cat in reversed(chosen):
                if kept_prose[cat]:
                    kept_prose[cat].pop()
                    dropped["prose"] += 1
                    break
            else:
                for cat in reversed(chosen):
                    if kept_bullets[cat]:
                        kept_bullets[cat].pop()
                        dropped["bullets"] += 1
                        break
                else:
                    break
            text = render()
    return text


def _gh(*args: str) -> str:
    result = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed: {result.stderr.strip()[:500]}")
    return result.stdout.strip()


def previous_release(repo: str, version: str):
    releases = json.loads(_gh("api", f"repos/{repo}/releases?per_page=50"))
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        if release.get("tag_name") == f"v{trim_version(version)}":
            continue
        return release
    return None


def upstream_from_body(body: str):
    match = UPSTREAM_MARKER.search(body or "")
    if match:
        return "v" + trim_version(match.group(1))
    for pattern in (r"包含上游\s*(v\d+(?:\.\d+)+)", r"上游变更（\s*(v\d+(?:\.\d+)+)"):
        match = re.search(pattern, body or "")
        if match:
            return "v" + trim_version(match.group(1))
    return ""


def previous_upstream(release):
    if not release:
        return ""
    found = upstream_from_body(release.get("body") or "")
    if found:
        return found
    tag = release.get("tag_name") or ""
    if tag:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%s", "--grep=^upstream: ", tag],
            capture_output=True, text=True, encoding="utf-8")
        subject = result.stdout.strip()
        if result.returncode == 0 and subject.startswith("upstream: "):
            return "v" + trim_version(subject[len("upstream: "):])
    return ""


def current_upstream() -> str:
    result = subprocess.run(
        ["git", "log", "-1", "--format=%s", "--grep=^upstream: "],
        capture_output=True, text=True, encoding="utf-8")
    subject = result.stdout.strip()
    if result.returncode != 0 or not subject.startswith("upstream: "):
        raise RuntimeError("no upstream: commit in the history")
    return "v" + trim_version(subject[len("upstream: "):])


def releases_from_site(site: str, after: str, upto: str):
    query = urllib.parse.urlencode({
        "upto": trim_version(upto), "after": trim_version(after),
        "lang": "zh", "tables": "1", "areas": "1",
    })
    request = urllib.request.Request(
        f"{site}?{query}", headers={"User-Agent": "magpie-lite-release-notes"})
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = json.load(response)
    low, high = version_tuple(after), version_tuple(upto)
    out = []
    for release in payload.get("releases", []):
        version = trim_version(str(release.get("version", "")))
        number = version_tuple(version)
        notes = str(release.get("notes") or "")
        if notes and number and low < number <= high:
            out.append({"version": version, "notes": notes})
    return out


def releases_from_github(upstream_repo: str, after: str, upto: str):
    """Fallback used when the site's notes endpoint is unavailable."""
    low, high = version_tuple(after), version_tuple(upto)
    out = []
    for page in range(1, 20):
        page_releases = json.loads(_gh("api", f"repos/{upstream_repo}/releases?per_page=100&page={page}"))
        if not page_releases:
            break
        for release in page_releases:
            if release.get("draft"):
                continue
            version = trim_version(str(release.get("tag_name", "")))
            number = version_tuple(version)
            if not number:
                continue
            if number <= low:
                return out
            if number <= high:
                out.append({"version": version, "notes": str(release.get("body") or "")})
    if not out:
        raise RuntimeError(f"no upstream notes between {after} and {upto}")
    return out


def fork_commits(repo: str, previous_tag: str, sha: str):
    if not previous_tag:
        return []
    # The checkout has the previous release tag; a branch not yet pushed has
    # no GitHub compare to ask (and a rerun has the same local history).
    result = subprocess.run(["git", "log", f"{previous_tag}..{sha}", "--no-merges", "--format=%s"],
                            capture_output=True, text=True, encoding="utf-8")
    if result.returncode == 0:
        raw = result.stdout.strip()
    else:
        raw = _gh("api", f"repos/{repo}/compare/{previous_tag}...{sha}", "--jq",
                  '.commits[].commit.message | split("\n")[0]')
    out = []
    for subject in raw.splitlines():
        if not subject:
            continue
        if subject.startswith("upstream: "):
            continue
        if subject.startswith("fork: carry the patches to upstream "):
            continue
        if subject.startswith("fork: revert reference.md/app.js edits "):
            continue
        out.append(subject)
    return out


def build_notes(repo: str, version: str, sha: str, upstream_repo: str = "yetone/magpie",
                site: str = "https://usemagpie.ai/api/notes") -> str:
    version = trim_version(version)
    upstream = current_upstream()
    previous = previous_release(repo, version)
    prev_tag = (previous or {}).get("tag_name") or ""
    baseline = previous_upstream(previous)
    if previous and not baseline:
        print(f"::warning::cannot read the previous upstream tag from {prev_tag}; using {upstream} alone", file=sys.stderr)
    if not previous:
        print(f"::warning::no earlier release found; using {upstream} alone", file=sys.stderr)
    after = baseline or upstream

    lines = [f"magpie {version}", ""]
    built = f"基于本仓库提交 {sha[:12]} 构建。"
    if baseline and baseline != upstream:
        built = f"基于本仓库提交 {sha[:12]} 构建，包含上游 {baseline} → {upstream} 的改动。"
    elif upstream:
        built = f"基于本仓库提交 {sha[:12]} 构建，包含上游 {upstream} 的改动。"
    lines += [built, "", f"<!-- magpie-upstream: {upstream} -->", ""]

    if after == upstream:
        try:
            releases = releases_from_site(site, after, upstream)
        except Exception as exc:
            print(f"::warning::upstream notes site failed ({exc}); trying GitHub", file=sys.stderr)
            releases = []
        if not releases and previous is None:
            # No prior release to bound a range: keep the tag's own notes only.
            releases = releases_from_github(upstream_repo, after, upstream)
    else:
        try:
            releases = releases_from_site(site, after, upstream)
        except Exception as exc:
            print(f"::warning::upstream notes site failed ({exc}); trying GitHub", file=sys.stderr)
            releases = releases_from_github(upstream_repo, after, upstream)
        if not releases:
            releases = releases_from_github(upstream_repo, after, upstream)
    if not releases and after != upstream:
        raise RuntimeError(f"no upstream releases found after {after} up to {upstream}")
    tail = []
    commits = fork_commits(repo, prev_tag, sha)
    if commits:
        tail += ["## 本仓库改动", ""]
        tail += [f"- {commit}" for commit in commits[:40]]
        tail.append("")

    tail += [
        "本版自动更新是关闭的：不会自己检查、下载或重启。要检查更新，",
        "在设置里点「检查」，或运行 `magpie update`。",
        "",
        "## 安装",
        "",
        "Windows：下载 `magpie-windows-amd64.exe`（ARM 机器用 `magpie-windows-arm64.exe`）。",
        "macOS：`magpie-darwin-arm64.dmg`（Apple 芯片）或 `magpie-darwin-amd64.dmg`",
        "（Intel），打开后把 magpie 拖进「应用程序」；`magpie update` 用的是对应的 `.zip`。",
        "终端版：`magpie-cli-<系统>-<架构>`。",
        "macOS 包为 ad-hoc 签名、未公证，首次打开可能被系统拦下，",
        "在「系统设置 › 隐私与安全性」里点「仍要打开」（或右键图标选「打开」）即可。",
    ]
    if releases:
        # The digest takes what the rest of the notes leave of GitHub's limit.
        head = "\n".join(lines) + "\n\n"
        rest = "\n".join(tail) + "\n"
        budget = BODY_LIMIT - len(head) - len(rest) - 2
        lines += [render_digest(releases, baseline, upstream, limit=budget), ""]
    lines += tail
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="fork repository (owner/name)")
    parser.add_argument("--version", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--upstream-repo", default="yetone/magpie")
    parser.add_argument("--site", default="https://usemagpie.ai/api/notes")
    parser.add_argument("--out", default="notes.md")
    args = parser.parse_args()
    text = build_notes(args.repo, args.version, args.sha, args.upstream_repo, args.site)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"wrote {args.out}: {len(text)} chars")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())