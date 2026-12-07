from data_importers.management.commands import BaseFcsDemocracyClubImporter


class Command(BaseFcsDemocracyClubImporter):
    council_id = "SWK"
    addresses_name = "2027-01-21/2026-12-07T13:42:18.110589/snapshot.json"
    stations_name = "2027-01-21/2026-12-07T13:42:18.110589/snapshot.json"
    elections = ["2027-01-21"]
