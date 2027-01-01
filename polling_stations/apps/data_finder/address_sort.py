"""Sort address-picker rows so 32A sits between 32 and 33.

uk-geo-utils AddressSorter (pinned at 0.19.1) only groups a leading
house number with its street when a space or comma follows the number
immediately. "32A HIGH STREET" therefore sorts with the unmatched
rows at the bottom of the list.
"""

import re


def _house_suffix(rest):
    """Split 'A HIGH STREET' into ('A', ' HIGH STREET').

    Returns None unless letters are glued to the house number and a
    space or comma starts the rest of the address.
    """
    letters = []
    index = 0
    while index < len(rest) and rest[index].isalpha():
        letters.append(rest[index])
        index += 1
    if not letters or index >= len(rest):
        return None
    if rest[index].isspace() or rest[index] == ",":
        return ("".join(letters).upper(), rest[index:])
    return None


class AddressSorter:
    def __init__(self, addresses):
        self.addresses = addresses

    def convert(self, text):
        return int(text) if text.isdigit() else text

    def alphanum_key(self, tup):
        return [
            self.convert(part)
            for part in filter(None, re.split("([0-9]+)", tup[1]))
        ]

    def swap_fields(self, item):
        parts = self.alphanum_key(item)
        if (
            len(parts) > 1
            and isinstance(parts[0], int)
            and isinstance(parts[1], str)
        ):
            split = _house_suffix(parts[1])
            if split:
                suffix, street = split
                return [street, parts[0], suffix]
        if (
            len(parts) > 1
            and isinstance(parts[0], int)
            and isinstance(parts[1], str)
            and (parts[1][0].isspace() or parts[1][0] == ",")
        ):
            parts[0], parts[1] = parts[1], parts[0]
        if len(parts) > 1 and isinstance(parts[0], int) and isinstance(parts[1], int):
            parts[0], parts[1] = parts[1], parts[0]
        if isinstance(parts[0], int):
            parts[0] = str(parts[0])
        return parts

    def natural_sort(self):
        sorted_rows = sorted(
            [(address, address.address) for address in self.addresses],
            key=self.swap_fields,
        )
        return [row[0] for row in sorted_rows]
