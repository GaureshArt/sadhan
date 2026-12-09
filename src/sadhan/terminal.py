CONTROLS = {i: "�" for i in (*range(32), *range(127, 160)) if i not in (9, 10)}


def plain(value: str) -> str:
    return value.translate(CONTROLS)
