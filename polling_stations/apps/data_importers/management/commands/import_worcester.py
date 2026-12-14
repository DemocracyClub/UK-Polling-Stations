from data_importers.management.commands import BaseXpressDemocracyClubCsvImporter


class Command(BaseXpressDemocracyClubCsvImporter):
    council_id = "WOC"
    addresses_name = (
        "2027-01-21/2026-12-14T15:43:13.070069/Democracy_Club__21January2027.CSV"
    )
    stations_name = (
        "2027-01-21/2026-12-14T15:43:13.070069/Democracy_Club__21January2027.CSV"
    )
    elections = ["2027-01-21"]

    def address_record_to_dict(self, record):
        uprn = record.property_urn.strip().lstrip("0")

        if uprn in [
            "10090440987",  # FLAT AT THE BEDWARDINE 128 BROMYARD ROAD, WORCESTER
        ]:
            return None

        return super().address_record_to_dict(record)
