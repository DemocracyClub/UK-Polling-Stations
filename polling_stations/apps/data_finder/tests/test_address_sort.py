from collections import namedtuple

from data_finder.address_sort import AddressSorter

Address = namedtuple("Address", ["id", "address"])


def _ids(addresses):
    return [address.id for address in AddressSorter(addresses).natural_sort()]


def test_numeric_order():
    addresses = [
        Address(id=1, address="10, THE SQUARE, BOGNOR REGIS"),
        Address(id=2, address="1, THE SQUARE, BOGNOR REGIS"),
        Address(id=3, address="2, THE SQUARE, BOGNOR REGIS"),
    ]
    assert _ids(addresses) == [2, 3, 1]


def test_group_by_street():
    addresses = [
        Address(id=1, address="1  Haynes House Mount Pleasant"),
        Address(id=2, address="1  Partridge House Mount Pleasant"),
        Address(id=3, address="3  Haynes House Mount Pleasant"),
        Address(id=4, address="2  Partridge House Mount Pleasant"),
        Address(id=5, address="2  Haynes House Mount Pleasant"),
    ]
    assert _ids(addresses) == [1, 5, 3, 2, 4]


def test_group_in_numbered_buildings():
    addresses = [
        Address(id=1, address="1  Southlands Court Birchfield Road"),
        Address(id=2, address="1 233 The Beeches Birchfield Road"),
        Address(id=3, address="207 Birchfield Road"),
        Address(id=4, address="203 Birchfield Road"),
        Address(id=5, address="2 233 The Beeches Birchfield Road"),
        Address(id=6, address="2  Southlands Court Birchfield Road"),
    ]
    assert _ids(addresses) == [2, 5, 1, 6, 4, 3]


def test_number_suffix():
    addresses = [
        Address(id=1, address="200A Evesham Road"),
        Address(id=2, address="190A Evesham Road"),
        Address(id=3, address="The Forge Mill Evesham Road"),
        Address(id=4, address="202A Evesham Road"),
        Address(id=5, address="190C Evesham Road"),
        Address(id=6, address="190B Evesham Road"),
    ]
    assert _ids(addresses) == [2, 6, 5, 1, 4, 3]


def test_prefixed_numbers():
    addresses = [
        Address(id=1, address="Flat 10  Knapton House North Walsham Road"),
        Address(id=2, address="Gardeners Cottage   Knapton House North Walsham Road"),
        Address(id=3, address="Old Coach House North Walsham Road"),
        Address(id=4, address="Flat 1  Knapton House North Walsham Road"),
        Address(id=5, address="Flat 2  Knapton House North Walsham Road"),
    ]
    assert _ids(addresses) == [4, 5, 1, 2, 3]


def test_letter_suffix_sits_between_neighbours():
    addresses = [
        Address(id=1, address="33 HIGH STREET"),
        Address(id=2, address="32A HIGH STREET"),
        Address(id=3, address="32 HIGH STREET"),
        Address(id=4, address="10 HIGH STREET"),
        Address(id=5, address="32B HIGH STREET"),
    ]
    assert _ids(addresses) == [4, 3, 2, 5, 1]


def test_letter_suffix_with_comma():
    addresses = [
        Address(id=1, address="33, HIGH STREET"),
        Address(id=2, address="32A, HIGH STREET"),
        Address(id=3, address="32, HIGH STREET"),
    ]
    assert _ids(addresses) == [3, 2, 1]
