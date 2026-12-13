import re
from collections.abc import Sequence


class SequenceError(ValueError):
    pass


def parse_sequence(text: str) -> list[int]:
    if not isinstance(text, str) or not text.strip():
        raise SequenceError("交换序列不能为空")

    parts = [part.strip() for part in text.split(",")]
    if any(not part for part in parts):
        raise SequenceError("交换序列中不能有空项")

    sequence: list[int] = []
    for part in parts:
        if not re.fullmatch(r"[+-]?\d+", part):
            raise SequenceError(f"“{part}”不是整数")
        sequence.append(int(part))

    if any(value < 1 for value in sequence):
        raise SequenceError("交换序列必须从 1 开始")
    if sorted(sequence) != list(range(1, len(sequence) + 1)):
        raise SequenceError("交换序列必须是 1 到 N 的完整排列，不能重复或漏项")
    return sequence


def validate_sequence(sequence: Sequence[int]) -> list[int]:
    values = list(sequence)
    if not values:
        raise SequenceError("交换序列不能为空")
    if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
        raise SequenceError("交换序列必须全部是整数")
    if any(value < 1 for value in values):
        raise SequenceError("交换序列必须从 1 开始")
    if sorted(values) != list(range(1, len(values) + 1)):
        raise SequenceError("交换序列必须是 1 到 N 的完整排列，不能重复或漏项")
    return values


def reorder_group(group: Sequence, sequence: Sequence[int]) -> list:
    items = list(group)
    values = validate_sequence(sequence)
    if len(items) != len(values):
        raise SequenceError("分组长度与交换序列长度不一致")
    return [items[index - 1] for index in values]


def reorder_groups(items: Sequence, sequence: Sequence[int]) -> list:
    values = validate_sequence(sequence)
    source = list(items)
    result: list = []
    group_size = len(values)

    for offset in range(0, len(source), group_size):
        group = source[offset : offset + group_size]
        if len(group) == group_size:
            result.extend(reorder_group(group, values))
        else:
            result.extend(group)
    return result
