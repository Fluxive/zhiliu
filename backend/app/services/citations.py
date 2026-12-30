import re


_CITATION_PATTERN = re.compile(r"\[(\d+)]")


def citation_numbers(content: str) -> list[int]:
    return [int(value) for value in _CITATION_PATTERN.findall(content)]


def validate_citations(content: str, source_count: int) -> tuple[str, list[str]]:
    citations = citation_numbers(content)
    invalid = sorted({value for value in citations if value < 1 or value > source_count})
    if invalid:
        raise ValueError(f"报告包含不存在的来源编号：{', '.join(map(str, invalid))}")
    missing = [value for value in range(1, source_count + 1) if value not in citations]
    warnings = [f"来源[{value}]未在正文中引用" for value in missing]
    return ("warning" if warnings else "valid"), warnings
