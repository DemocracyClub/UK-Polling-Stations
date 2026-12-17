from datetime import date

from councils.models import Council
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from file_uploads.models import Upload, validate_fcs_url


class ValidateFcsUrlTest(SimpleTestCase):
    valid_urls = [
        "https://foo.electionspro.co.uk",
        "https://foo.electionspro.co.uk/",
        "https://foo-bar.electionspro.co.uk",
        "https://foo.bar.electionspro.co.uk",
        "https://foo.fcssoftware.co.uk",
    ]

    invalid_urls = [
        "",
        "http://foo.electionspro.co.uk",
        "ftp://foo.electionspro.co.uk",
        "foo.electionspro.co.uk",
        "https://electionspro.co.uk",
        "https://.electionspro.co.uk",
        "https://fcssoftware.co.uk",
        "https://foo.electionspro.com",
        "https://foo.electionspro.co.uk.evil.com",
        "https://fooelectionspro.co.uk",
        "https://foo.electionspro.co.uk/path",
        "https://foo.electionspro.co.uk/path/",
        "https://foo.electionspro.co.uk:8080",
        "https://foo.electionspro.co.uk?query=1",
        "https://foo.electionspro.co.uk/?query=1",
        "https://foo.electionspro.co.uk#fragment",
        "https://user@foo.electionspro.co.uk",
        "https://user:pass@foo.electionspro.co.uk",
    ]

    def test_valid_urls(self):
        for url in self.valid_urls:
            with self.subTest(url=url):
                self.assertIsNone(validate_fcs_url(url))

    def test_invalid_urls(self):
        for url in self.invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(ValidationError):
                    validate_fcs_url(url)


class UploadBranchNameTest(SimpleTestCase):
    def test_strips_comma_ampersand_and_spaces(self):
        council = Council(
            council_id="BCP",
            name="Bournemouth, Christchurch & Poole Council",
        )
        upload = Upload(gss=council, election_date=date(2023, 5, 4))
        self.assertEqual(
            upload.branch_name,
            "import-bournemouth-christchurch-poole-2023-05-04",
        )

    def test_simple_council_name_stays_readable(self):
        council = Council(council_id="EXE", name="Exeter City Council")
        upload = Upload(gss=council, election_date=date(2024, 5, 2))
        self.assertEqual(upload.branch_name, "import-exeter-2024-05-02")
