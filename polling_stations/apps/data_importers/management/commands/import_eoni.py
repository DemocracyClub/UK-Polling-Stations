import csv
import datetime
from pathlib import Path
from typing import Dict, Any

import sentry_sdk
from addressbase.models import Address, UprnToCouncil
from core.slack_client import SlackClient
from councils.models import Council
from data_importers.base_importers import BaseStationsImporter, CsvMixin
from data_importers.data_types import StationSet
from data_importers.event_helpers import record_teardown_event
from data_importers.event_types import DataEventType
from data_importers.models import DataEvent
from django.contrib.gis.geos import Point
from django.db import transaction
from django.db.models import Q
from pollingstations.models import PollingStation, LocationSourceChoices

from polling_stations.db_routers import (
    get_principal_db_name,
    get_principal_db_connection,
)
from polling_stations.settings.constants.councils import NIR_IDS

ADDRESSES_FIELDS = ["uprn", "address", "postcode", "location", "addressbase_postal"]
UPRN_FIELDS = ["uprn", "lad", "polling_station_id"]
STATION_FIELDS = [
    "internal_council_id",
    "address",
    "postcode",
    "location",
    "council_id",
    "sample_uprn",
]

UPRN_TO_COUNCIL_CACHE = {}

DB_NAME = get_principal_db_name()


class Command(BaseStationsImporter, CsvMixin):
    council_id = "ANN"  # This is a hack to make the command initialise
    stations_name = "eoni_stations.csv"
    stations_filetype = "csv"
    csv_encoding = "utf-8"
    eoni_csv_encoding = "latin-1"
    additional_report_councils = NIR_IDS
    elections = ["2027-05-06"]
    address_counts = {council_id: 0 for council_id in NIR_IDS}
    deduced_addresses = {}
    removed_addresses = 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.slack_client = None
        self.should_post_to_slack = False

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument("eoni_csv", help="The path to the EONI export csv")
        parser.add_argument(
            "--stations-only",
            help="Don't process address, only update stations",
            action="store_true",
        )
        parser.add_argument(
            "--cleanup", help="Delete intermediate CSVs", action="store_true"
        )
        parser.add_argument(
            "--reprojected",
            help="Coordinates available in 4326. Fieldnames: PRO_{X,Y}_4326 & PREM_{X,Y}_4326",
            action="store_true",
        )
        parser.add_argument(
            "--s3-source",
            help="Original s3 source file for reporting to slack",
            action="store",
        )
        parser.add_argument(
            "--slack",
            help="Post a report to slack in the channel specified",
            action="store",
        )

    def handle(self, *args, **options):
        if slack_channel := options.get("slack"):
            self.slack_client = SlackClient(channel=slack_channel)
            self.should_post_to_slack = True

        self.s3_source = options.get("s3_source", "unset")

        try:
            self.eoni_export_path = Path(options["eoni_csv"])
            self.eoni_data_root = self.eoni_export_path.absolute().parent

            self.paths = {
                "addresses": self.eoni_data_root / "eoni_address.csv",
                "uprn_to_council": self.eoni_data_root / "eoni_uprn_to_council.csv",
                "stations": self.eoni_data_root / "eoni_stations.csv",
            }
            self.stations_only = options.get("stations_only")
            self.pre_process_data(reprojected=options["reprojected"])
            with transaction.atomic(using=DB_NAME):
                self.clear_old_data()
                self.copy_data()
                self.assign_uprn_to_councils()
            super().handle(*args, **options)
            if options.get("cleanup"):
                [path.unlink() for path in self.paths.values() if path.exists()]

        except Exception as e:
            if self.should_post_to_slack:
                self.post_failure_to_slack(e)
            raise e

        else:
            if self.should_post_to_slack:
                self.post_to_slack()

    def record_import_event(self):
        election_dates = []
        if hasattr(self, "elections"):
            election_dates = [
                datetime.datetime.strptime(date_string, "%Y-%m-%d")
                for date_string in self.elections
            ]
        for council_id in NIR_IDS:
            DataEvent.objects.create(
                council=self.get_council(council_id),
                upload=self.get_upload(),
                event_type=DataEventType.IMPORT,
                election_dates=election_dates,
            )

    def get_upload(self):
        return None

    def teardown(self, council):
        # Only remove old polling stations, as the UPRN to Council table
        # is populated by this command previously, so deleting data form it
        # isn't useful.
        with transaction.atomic(using=DB_NAME):
            PollingStation.objects.filter(council_id__in=NIR_IDS).delete()
            for council_id in NIR_IDS:
                record_teardown_event(council_id)

    def get_base_folder_path(self):
        return str(self.eoni_data_root)

    def address_from_row(self, row, reprojected):
        if reprojected:
            address_location_ewkt = (
                f"SRID=4326;POINT({row['PRO_X_4326']} {row['PRO_Y_4326']})"
            )
        else:
            address_location = Point(
                int(row["PRO_X_COR"]), int(row["PRO_Y_COR"]), srid=29902
            )
            address_location.transform(4326)
            address_location_ewkt = address_location.ewkt

        postcode = row["PRO_POSTCODE"].strip()
        address = row["PRO_FULLADDRESS"].strip()
        if address.endswith(f", {postcode}"):
            address = address.replace(f", {postcode}", "")
        return {
            "uprn": row["PRO_UPRN"].strip(),
            "address": address,
            "postcode": postcode,
            "location": address_location_ewkt,
            "addressbase_postal": "D",
        }

    def station_from_row(self, row, reprojected):
        if reprojected:
            station_location_ewkt = (
                f"SRID=4326;POINT({row['PREM_X_4326']} {row['PREM_Y_4326']})"
            )
        else:
            location = Point(
                int(row["PREM_X_COR"]),
                int(row["PREM_Y_COR"]),
                srid=29902,
            )
            location.transform(4326)
            station_location_ewkt = location.ewkt

        return {
            "internal_council_id": row["PREM_ID"],
            "postcode": row["PREM_POSTCODE"].strip(),
            "address": f"{row['PREM_NAME'].strip()}, {row['PREM_FULLADDRESS'].strip()}",
            "location": station_location_ewkt,
            "council_id": "EONI",
            "sample_uprn": row["PRO_UPRN"].strip(),
        }

    def uprn_from_row(self, row):
        return {
            "uprn": row["PRO_UPRN"],
            "lad": "EONI",
            "polling_station_id": row["PREM_ID"],
        }

    def pre_process_data(self, reprojected=False):
        station_data = {}
        address_data = []
        uprn_data = []

        with self.eoni_export_path.open(
            "r", encoding=self.eoni_csv_encoding
        ) as eoni_csv:
            # Do a single loop over the whole data file
            reader = csv.DictReader(eoni_csv)
            for row in reader:
                if not self.stations_only:
                    address_data.append(self.address_from_row(row, reprojected))
                    uprn_data.append(self.uprn_from_row(row))

                if row["PREM_ID"] not in station_data:
                    station_data[row["PREM_ID"]] = self.station_from_row(
                        row, reprojected
                    )
        self.write_csv(self.paths["stations"], STATION_FIELDS, station_data.values())
        if not self.stations_only:
            self.write_csv(self.paths["addresses"], ADDRESSES_FIELDS, address_data)
            self.write_csv(self.paths["uprn_to_council"], UPRN_FIELDS, uprn_data)

    def write_csv(self, path, fieldnames, data):
        with open(path, "w", encoding=self.csv_encoding) as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)

    def clear_old_data(self):
        # Polling stations use reg codes
        PollingStation.objects.filter(council_id__in=NIR_IDS).delete()

        if not self.stations_only:
            # UprnToCouncil uses GSS codes
            nir_and_eoni = [
                c.geography.gss
                for c in Council.objects.filter(council_id__in=NIR_IDS).select_related(
                    "geography"
                )
            ]
            nir_and_eoni.append("EONI")  # Include fake 'EONI' gss just in case
            Address.objects.filter(uprntocouncil__lad__in=nir_and_eoni).delete()
            UprnToCouncil.objects.filter(lad__in=nir_and_eoni).delete()

    def copy_data(self):
        if not self.stations_only:
            cursor = get_principal_db_connection().cursor()
            with open(self.paths["addresses"]) as file:
                cursor.copy_expert(
                    "COPY addressbase_address FROM STDIN CSV HEADER",
                    file,
                )
            with open(self.paths["uprn_to_council"]) as file:
                cursor.copy_expert(
                    "COPY addressbase_uprntocouncil FROM STDIN WITH NULL AS 'NULL' CSV HEADER",
                    file,
                )

    def assign_uprn_to_councils(self):
        ni_councils = Council.objects.filter(council_id__in=NIR_IDS).select_related(
            "geography"
        )
        for council in ni_councils:
            uprns_in_council = UprnToCouncil.objects.filter(lad="EONI").filter(
                uprn__location__within=council.geography.geography
            )
            address_count = uprns_in_council.update(lad=council.geography.gss)
            self.address_counts[council.council_id] = address_count

        self.assign_or_remove_left_over_addresses()

    def assign_or_remove_left_over_addresses(self):
        for address in Address.objects.filter(uprntocouncil__lad="EONI"):
            others_in_postcode = (
                Address.objects.filter(postcode=address.postcode)
                .exclude(Q(Q(uprntocouncil__lad="EONI") | Q(uprn=address.uprn)))
                .distinct("uprntocouncil__lad")
            )
            if len(others_in_postcode) == 1:
                other_address = others_in_postcode[0]
                other_uprn = UprnToCouncil.objects.get(uprn=other_address.uprn)
                self.stdout.write(
                    f"Updating UprnToCouncil record for {address.uprn} with gss {other_uprn.lad}"
                )
                address_uprn = UprnToCouncil.objects.get(uprn=address.uprn)
                address_uprn.lad = other_uprn.lad
                address_uprn.save()
                self.deduced_addresses[address.uprn] = other_uprn.lad

            else:
                self.stdout.write(f"Council ambiguous for {address.uprn}, deleting")
                address.uprntocouncil.delete()
                address.delete()
                self.removed_addresses += 1

    def station_record_to_dict(self, record):
        if record.sample_uprn not in UPRN_TO_COUNCIL_CACHE:
            UPRN_TO_COUNCIL_CACHE[record.sample_uprn] = Council.objects.get(
                identifiers__contains=[
                    UprnToCouncil.objects.get(uprn=record.sample_uprn).lad
                ]
            )
        station_council = UPRN_TO_COUNCIL_CACHE[record.sample_uprn]
        if station_council == self.council:
            return {
                "internal_council_id": getattr(record, "internal_council_id").strip(),
                "postcode": record.postcode,
                "address": record.address,
                "location": Point().from_ewkt(record.location),
                "location_source": LocationSourceChoices.COORDINATES,
            }
        return None

    def import_data(self):
        # We only need to import stations as addresses and UPRN to Council
        # is added using COPY
        ni_councils = Council.objects.filter(council_id__in=NIR_IDS)
        for council in ni_councils:
            self.council = council
            self.council_id = council.council_id
            self.stations = StationSet()
            self.import_polling_stations()
            self.stations.save()

    def check_in_council_bounds(self, station_record):
        if not station_record["postcode"].startswith("BT"):
            return False
        return True

    def post_failure_to_slack(self, exception: Exception) -> None:
        try:
            response = self.slack_client.send_message(
                message=":warning: *EONI Data Import Failed*",
            )
            self.slack_client.send_message(
                message=f"Tried to import {self.s3_source}.",
                thread_ts=response.get("ts"),
            )
            self.slack_client.send_message(
                message=f"Error: {str(exception)}", thread_ts=response.get("ts")
            )
        except Exception as slack_e:
            self.stderr.write(f"Error posting to Slack: {str(slack_e)}")
            sentry_sdk.capture_exception(slack_e)

    def post_to_slack(self) -> None:
        try:
            response = self.post_header()
            thread_ts = response.get("ts")
            self.post_details(thread_ts)
        except Exception as e:
            self.stderr.write(f"Error posting to Slack: {str(e)}")

    def post_header(self) -> Dict[str, Any]:
        return self.slack_client.send_message(
            message=":house_buildings: *EONI Data Imported*",
        )

    def post_details(self, thread_ts: str) -> None:
        self.slack_client.send_message(
            message=f"Imported data from {self.s3_source}.",
            thread_ts=thread_ts,
        )
        # Post address counts
        address_counts_text = ["*Address Counts by Council:*"]
        for council_id, count in self.address_counts.items():
            address_counts_text.append(f"- {council_id}: {count:,} addresses")

        self.slack_client.send_message(
            message="\n".join(address_counts_text),
            thread_ts=thread_ts,
        )

        # Post deduced addresses info if any
        if self.deduced_addresses:
            self.slack_client.send_message(
                message=f"Council inferred from other addresses in the same postcode for  {len(self.deduced_addresses):,} addresses.",
                thread_ts=thread_ts,
            )

        # Post removed addresses info if any
        if self.removed_addresses:
            self.slack_client.send_message(
                message=f"Council ambiguous for  {len(self.deduced_addresses):,} addresses, so they've been discarded.",
                thread_ts=thread_ts,
            )

    def get_station_id(self, record):
        """
        This was added as an abstract method to BaseStationsImporter.
        It's never called by this importer. So can be a no op.
        """
        ...
