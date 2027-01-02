"""Polish count agreement for generated page titles and text."""


def plural_pl(n: int, one: str, few: str, many: str) -> str:
    """Return the Polish form for n: 1 one; 2-4 few, except 12-14; otherwise many."""
    n = abs(int(n))
    if n == 1:
        return one
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return few
    return many


def count_pl(n: int, one: str, few: str, many: str) -> str:
    return f"{n} {plural_pl(n, one, few, many)}"


def punkty(n: int) -> str:
    return count_pl(n, "punkt", "punkty", "punktów")


def punkty_schronienia(n: int) -> str:
    return f"{punkty(n)} schronienia"


def komunikaty(n: int) -> str:
    return count_pl(n, "komunikat", "komunikaty", "komunikatów")


def miejsca(n: int) -> str:
    return count_pl(n, "miejsce", "miejsca", "miejsc")


def ulice(n: int) -> str:
    return count_pl(n, "ulica", "ulice", "ulic")
