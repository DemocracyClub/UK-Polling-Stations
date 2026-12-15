from data_importers.management.commands import BaseXpressDemocracyClubCsvImporter


class Command(BaseXpressDemocracyClubCsvImporter):
    council_id = "HCK"
    addresses_name = (
        "2027-01-21/2026-12-15T10:14:24.976088/Democracy_Club__21January2027.tsv"
    )
    stations_name = (
        "2027-01-21/2026-12-15T10:14:24.976088/Democracy_Club__21January2027.tsv"
    )
    elections = ["2027-01-21"]
    csv_encoding = "windows-1252"
    csv_delimiter = "\t"

    def address_record_to_dict(self, record):
        uprn = record.property_urn.strip().lstrip("0")

        if (
            uprn
            in [
                "10008342758",  # 20 MILLFIELDS PARADE, MILLFIELDS ROAD, LONDON
                "10008354539",  # 22 MILLFIELDS PARADE, MILLFIELDS ROAD, LONDON
                "200001073528",  # POTTERY HOUSE, ELRINGTON ROAD, LONDON
                "10008353260",  # 1A SHEPHERDESS WALK, LONDON
                "10008353261",  # 1C SHEPHERDESS WALK, LONDON
                "100023136742",  # 5 SHEPHERDESS WALK, LONDON
                "10008300094",  # CARETAKERS PREMISES JUBILEE PRIMARY SCHOOL FILEY AVENUE, HACKNEY, LONDON
                "10008224605",  # TURKISH CYPRIOT COMMUNITY ASSOCIATION, 117 GREEN LANES, LONDON
            ]
        ):
            return None

        if record.addressline6 in [
            # split
            "E5 8AF",
            "E8 4PB",
            "N16 7UY",
            "N16 8NT",
            # suspect
            "N16 5TU",
        ]:
            return None
        return super().address_record_to_dict(record)
