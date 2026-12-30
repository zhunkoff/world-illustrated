"""Localized ordering and counts shared by site and benchmark catalogs."""


def title_key(language: str, title: str, slug: str) -> tuple[str, str]:
    title = title.casefold()
    if language == "ru":
        title = title.replace("ё", "е")
    return title, slug


def material_count(language: str, count: int) -> str:
    if language == "en":
        return f"{count} " + ("guide" if count == 1 else "guides")
    last, last_two = count % 10, count % 100
    if last == 1 and last_two != 11:
        noun = "справочник"
    elif 2 <= last <= 4 and not 12 <= last_two <= 14:
        noun = "справочника"
    else:
        noun = "справочников"
    return f"{count} {noun}"
