#!/usr/bin/env python3
"""A15 教学版全书 → Quarto Book 源稿生成器（一次性构建，不修改源稿）。

流水线：clean_structure → trim_femweak → convert_refs → 按 H1/H2 拆章 → 生成
_quarto.yml。只读取只读源稿，全部输出写入本仓（nml-book/）。

用法：
    python scripts/build_book.py
    python scripts/build_book.py --source /path/to/A15.md --root /path/to/nml-book
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES_DIR = HERE / "rules"
if str(RULES_DIR) not in sys.path:
    sys.path.insert(0, str(RULES_DIR))

from clean_structure import clean_structure  # noqa: E402
from trim_femweak import trim_femweak  # noqa: E402
from refs import convert_refs  # noqa: E402

FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
HEADING_NUMBER = re.compile(
    r"^(?:第[零〇一二三四五六七八九十百]+章|附录[A-F]\b|\d+(?:\.\d+)+|[A-F]\.\d+(?:\.\d+)?)[ \t]+"
)
CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
ROMAN = {"A": "a", "B": "b", "C": "c", "D": "d", "E": "e", "F": "f"}

FORBIDDEN = (
    "第四篇 编译", "第六篇 精通", "fem-weak", "离散化专用规范",
    "profile_extension", "E-ELEMENT-", "E-QUADRATURE-", "变体裁决",
    "第25章", "第26章", "专用规范扩展点", "扩展资源", "FVM profile",
)

# 旧规范文件名 → 站点绝对 URL（site-plan.md §5「跨仓引用用绝对 URL」/ §121–129）
SITE_LINKS = {
    "nml-ebnf-v0.5-draft.md": "https://spec.nml-lang.org/v0.5/ebnf/",
    "nml-language-spec-v0.5-draft.md": "https://spec.nml-lang.org/v0.5/language-spec/",
    "nml-standard-library-reference-v0.5-draft.md": "https://spec.nml-lang.org/v0.5/reference/standard-library/",
    "nml-change-log-v0.5-draft.md": "https://spec.nml-lang.org/v0.5/changes/change-log/",
    "nml-terminology-v0.5-draft.md": "https://spec.nml-lang.org/v0.5/terminology/",
    "nml-implementation-profile-v0.5-draft.md": "https://spec.nml-lang.org/v0.5/implementation-profile/",
    "nml-programming-guide-v0.5-draft.md": "https://book.nml-lang.org/guide/",
    "nml-migration-guide-v0.5-draft.md": "https://book.nml-lang.org/migration/",
}


def cn_number(text: str) -> int | None:
    match = re.search(r"第([零〇一二三四五六七八九十百]+)章", text)
    if not match:
        return None
    body = match.group(1)
    if "百" in body:
        left, _, right = body.partition("百")
        hundreds = CN_DIGITS.get(left, 1)
        rest = 0
        if right:
            if "十" in right:
                a, _, b = right.partition("十")
                rest = (CN_DIGITS.get(a, 1) if a else 1) * 10 + (CN_DIGITS.get(b, 0) if b else 0)
            else:
                rest = CN_DIGITS.get(right, 0)
        return hundreds * 100 + rest
    if "十" in body:
        a, _, b = body.partition("十")
        return (CN_DIGITS.get(a, 1) if a else 1) * 10 + (CN_DIGITS.get(b, 0) if b else 0)
    return CN_DIGITS.get(body)


def headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """围栏感知的标题扫描（与 refs.py 的扫描口径一致）。"""
    found: list[tuple[int, int, str]] = []
    fence: str | None = None
    for i, line in enumerate(lines):
        marker = FENCE.match(line)
        if fence:
            if (
                marker
                and marker[1][0] == fence[0]
                and len(marker[1]) >= len(fence)
                and not line[marker.end():].strip()
            ):
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        match = HEADING.match(line)
        if match:
            found.append((i, len(match[1]), match[2].strip()))
    return found


def add_attr(line: str, *tokens_to_add: str) -> str:
    """在标题行末追加属性（锚点/类），保留并合并已有属性。"""
    match = re.search(r"\{([^}]*)\}\s*$", line)
    tokens = match[1].split() if match else []
    for token in tokens_to_add:
        if token not in tokens:
            tokens.append(token)
    prefix = line[: match.start()].rstrip() if match else line.rstrip()
    return prefix + " {" + " ".join(tokens) + "}"


def add_label(line: str, label: str) -> str:
    """在标题行末追加显式锚点，保留已有属性。"""
    return add_attr(line, "#" + label)


def promote(block: list[str], offset: int = 1) -> list[str]:
    """块内所有标题降一级数字（H2→H1），围栏内不动。

    ``offset`` 为级别减小的量；章文件把 H2 提升为 H1，故 offset=1。
    源稿标题自带章/节/附录编号，而 ctexbook 会自动编号；此处统一去掉
    手工编号，避免目录中出现“第一章 第一章”“1.2 1.1”等双层编号。
    """
    lines = list(block)
    for line_no, level, title in headings(lines):
        # 块内源稿误写的 H1（如附录 A 的 A.7）不能当成新章/新附录，降级为 H2。
        new_level = 2 if level == 1 else max(1, level - offset)
        clean = HEADING_NUMBER.sub("", title, count=1)
        new_line = "#" * new_level + " " + clean
        if clean.startswith("本章学习目标（Learning Objectives）"):
            new_line = add_attr(new_line, ".unnumbered")
        lines[line_no] = new_line
    return lines


def trim_blank(block: list[str]) -> list[str]:
    while block and not block[0].strip():
        block.pop(0)
    while block and not block[-1].strip():
        block.pop()
    return block


def write(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(trim_blank(list(lines))) + "\n")


def build(text: str, root: Path, source_rel: Path) -> dict:
    """返回供 _quarto.yml 使用的结构描述。"""
    converted = convert_refs(trim_femweak(clean_structure(text)), root)
    for name in ("refs-map.csv", "link-debt.md", "references.bib"):
        audit = root / name
        audit.write_bytes(audit.read_bytes().replace(b"\r\n", b"\n"))
    for old, url in SITE_LINKS.items():
        token = f"]({old})"
        converted = converted.replace(token, f"]({url})")
        assert token not in converted, f"跨仓链接未改写：{token}"
    for forbidden in FORBIDDEN:
        assert forbidden not in converted, f"成品书残留禁用痕迹：{forbidden}"

    lines = converted.split("\n")
    heads = headings(lines)
    h1 = [(i, title) for i, level, title in heads if level == 1]
    h2 = [(i, title) for i, level, title in heads if level == 2]
    assert len(h1) == 5, f"H1 应为 5 个（4 篇 + 附录），实际 {len(h1)}"
    assert h1[-1][1].startswith("附录 "), "最后一个 H1 必须是附录"

    # 首页必须在项目根（Quarto 要求 index.qmd 位于根，作为书/站点主页）。
    # 首页与导读页用 unnumbered H1，避免占用正文的连续章号；
    # 前置内容为第一个 H1 之前的全部 H2（前言/提要/Abstract/导读/全书结构）。
    home = ["# 前言与全书导读 {.unnumbered}", "", *lines[: h1[0][0]]]
    write(root / "index.qmd", home)

    part_dirs: list[dict] = []
    chapter_no = 0
    for part_index, (start, part_title) in enumerate(h1[:4], 1):
        rel = Path("source") / f"part-{part_index}"
        part_h2 = [item for item in h2 if start < item[0] < (h1[part_index][0] if part_index < 4 else h1[4][0])]
        guide = [item for item in part_h2 if "篇章导读" in item[1]]
        chapters = [item for item in part_h2 if cn_number(item[1]) is not None]
        assert len(guide) == 1, f"{part_title} 的篇章导读数量异常：{len(guide)}"
        assert chapters, f"{part_title} 未找到章标题"

        guide_start = guide[0][0]
        first_chapter = chapters[0][0]
        part_block = promote(lines[guide_start:first_chapter])
        part_block[0] = add_attr(part_block[0], f"#part-{part_index}", ".unnumbered")
        write(root / rel / "index.qmd", part_block)

        chapter_files: list[str] = []
        for order, (chapter_start, chapter_title) in enumerate(chapters, 1):
            chapter_no += 1
            end = chapters[order][0] if order < len(chapters) else h1[part_index][0] if part_index < 4 else h1[4][0]
            block = promote(lines[chapter_start:end])
            number = cn_number(chapter_title)
            assert number is not None
            block[0] = add_label(block[0], f"sec-ch{number}")
            filename = f"chapter-{chapter_no:02d}.qmd"
            write(root / rel / filename, block)
            chapter_files.append(f"{rel.as_posix()}/{filename}")

        part_dirs.append({
            "part": part_title,
            "chapters": [f"{rel.as_posix()}/index.qmd", *chapter_files],
        })

    assert chapter_no == 21, f"章数应为 21，实际 {chapter_no}"

    # 附录：导读 + A–F + 参考文献
    appendix_start, appendix_title = h1[4]
    appendix_h2 = [item for item in h2 if item[0] > appendix_start]
    guide = [item for item in appendix_h2 if "附录导读" in item[1]]
    letters = [item for item in appendix_h2 if re.match(r"^附录[A-F]\b", item[1])]
    refs_item = [item for item in appendix_h2 if "参考文献与延伸阅读" in item[1]]
    assert len(guide) == 1 and len(letters) == 6 and len(refs_item) == 1, (
        f"附录结构异常：导读 {len(guide)} / 字母 {len(letters)} / 文献 {len(refs_item)}"
    )

    app_rel = Path("source") / "appendix"
    app_files: list[str] = []
    app_guide_start = guide[0][0]
    first_letter = letters[0][0]
    app_block = promote(lines[app_guide_start:first_letter])
    app_block[0] = add_attr(app_block[0], "#app-guide", ".unnumbered")
    write(root / app_rel / "index.qmd", app_block)
    app_files.append(f"{app_rel.as_posix()}/index.qmd")

    boundaries = [item[0] for item in letters] + [refs_item[0][0]]
    for order, (start, title) in enumerate(letters):
        letter = re.match(r"^附录([A-F])\b", title)[1]
        end = boundaries[order + 1]
        block = promote(lines[start:end])
        block[0] = add_label(block[0], f"app-{ROMAN[letter]}")
        filename = f"appendix-{letter.lower()}.qmd"
        write(root / app_rel / filename, block)
        app_files.append(f"{app_rel.as_posix()}/{filename}")

    refs_block = promote(lines[refs_item[0][0]:])
    refs_block[0] = add_attr(refs_block[0], ".unnumbered")
    write(root / app_rel / "references.qmd", refs_block)
    app_files.append(f"{app_rel.as_posix()}/references.qmd")

    return {"parts": part_dirs, "appendices": app_files}


def quarto_yml(structure: dict) -> str:
    out = [
        "project:",
        "  type: book",
        "  output-dir: _book",
        "",
        # bibliography/citeproc 是顶层渲染选项，不能放在 book: 下
        "bibliography: references.bib",
        "citeproc: true",
        "",
        "book:",
        '  title: "NML 理论与实践（教学版）"',
        '  subtitle: "从偏微分方程到多物理场求解器"',
        '  author: "NML 教学组"',
        '  date: ""',
        "  search: true",
        '  repo-url: "https://github.com/nmllang/nml-book"',
        '  repo-branch: "main"',
        "  repo-actions: [edit, issue]",
        # parts 必须作为 book.chapters 数组内的对象，没有独立的 book.parts 键
        "  chapters:",
        "    - index.qmd",
    ]
    for part in structure["parts"]:
        # ctexbook 会自动生成“第一部分/第二部分”，篇名本身不再重复“第一篇”。
        part_title = re.sub(r"^第[一二三四五六七八九十百]+篇[ \t]+", "", part["part"])
        out.append(f'    - part: "{part_title}"')
        out.append("      chapters:")
        for item in part["chapters"]:
            out.append(f"        - {item}")
    out += ["  appendices:"]
    for item in structure["appendices"]:
        out.append(f"    - {item}")
    out += [
        "  downloads:",
        "    - pdf",
        "",
        "format:",
        "  html:",
        "    theme: cosmo",
        "    toc: true",
        "    toc-depth: 3",
        "    code-copy: true",
        "    code-fold: false",
        "    highlight-style: github",
        "    link-external-newwindow: true",
        "  pdf:",
        "    documentclass: ctexbook",
        "    pdf-engine: xelatex",
        "    keep-tex: true",
        "    mainfont: Noto Serif CJK SC",
        "    sansfont: Noto Sans CJK SC",
        "    monofont: DejaVu Sans Mono",
        "    fontsize: 11pt",
        "    geometry: [margin=2.4cm]",
        "    toc: true",
        "    number-sections: true",
        "    colorlinks: true",
        "    include-in-header:",
        "      - text: |",
        "          \\usepackage{stmaryrd}",
        "          \\AtBeginDocument{\\date{教学版 A15}}",
    ]
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("d:/Users/robin/source/mfel/nml-cli/docs/nml-spec/NML_理论与实践_A15_教学版全书.md"),
    )
    parser.add_argument("--root", type=Path, default=HERE.parent)
    args = parser.parse_args()

    root = args.root.resolve()
    source = args.source.resolve()
    dev_rules = root.parent / "scripts" / "book" / "rules"
    if dev_rules.is_dir():
        for rule in ("clean_structure.py", "trim_femweak.py", "refs.py"):
            destination = RULES_DIR / rule
            if not destination.exists() or destination.read_bytes() != (dev_rules / rule).read_bytes():
                shutil.copyfile(dev_rules / rule, destination)

    raw = source.read_text(encoding="utf-8")
    structure = build(raw, root, source)
    with (root / "_quarto.yml").open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(quarto_yml(structure))
    print(f"已生成 {len(structure['parts'])} 篇 / 21 章 / {len(structure['appendices'])} 个附录文件 → {root}")


if __name__ == "__main__":
    main()
