from unittest import mock

import requests
from councils.tests.factories import CouncilFactory
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from file_uploads.models import FcsCredential


class TestFcsCredentialAdminTestCredentials(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username="admin", password="password"
        )
        self.client.force_login(self.admin_user)
        self.credential = FcsCredential.objects.create(
            council=CouncilFactory(council_id="ABC"),
            url="https://old.electionspro.co.uk",
            token="secret",
        )
        self.change_url = reverse(
            "admin:file_uploads_fcscredential_change", args=[self.credential.pk]
        )

    def click_test_button(self, **fcs_get_kwargs):
        with mock.patch("file_uploads.admin.fcs_get", **fcs_get_kwargs) as mock_fcs_get:
            response = self.client.post(
                self.change_url,
                {
                    "council": self.credential.council.pk,
                    "url": "https://new.electionspro.co.uk",
                    "token": "new-token",
                    "_test_credentials": "Save and test credentials",
                },
                follow=True,
            )
        self.assertRedirects(response, self.change_url)
        return mock_fcs_get, [str(m) for m in get_messages(response.wsgi_request)]

    def test_button_shown_on_change_form(self):
        self.assertContains(self.client.get(self.change_url), "_test_credentials")

    def test_button_shown_on_add_form(self):
        response = self.client.get(reverse("admin:file_uploads_fcscredential_add"))
        self.assertContains(response, "_test_credentials")

    def test_add_and_test(self):
        council = CouncilFactory(council_id="DEF")
        with mock.patch(
            "file_uploads.admin.fcs_get", return_value=mock.Mock(status_code=200)
        ) as mock_fcs_get:
            response = self.client.post(
                reverse("admin:file_uploads_fcscredential_add"),
                {
                    "council": council.pk,
                    "url": "https://def.electionspro.co.uk",
                    "token": "def-token",
                    "_test_credentials": "Save and test credentials",
                },
                follow=True,
            )
        mock_fcs_get.assert_called_once_with(
            "https://def.electionspro.co.uk",
            "/api/DemocracyClub/Election/",
            "def-token",
            timeout=10,
        )
        created = FcsCredential.objects.get(council=council)
        self.assertRedirects(
            response,
            reverse("admin:file_uploads_fcscredential_change", args=[created.pk]),
        )
        self.assertIn(
            "VALID", [str(m) for m in get_messages(response.wsgi_request)][-1]
        )

    def test_valid(self):
        mock_fcs_get, messages = self.click_test_button(
            return_value=mock.Mock(status_code=200)
        )
        mock_fcs_get.assert_called_once_with(
            "https://new.electionspro.co.uk",
            "/api/DemocracyClub/Election/",
            "new-token",
            timeout=10,
        )
        self.credential.refresh_from_db()
        self.assertEqual(self.credential.token, "new-token")
        self.assertEqual(len(messages), 1)
        self.assertIn("VALID", messages[0])
        self.assertNotIn("INVALID", messages[0])

    def test_invalid(self):
        _, messages = self.click_test_button(return_value=mock.Mock(status_code=401))
        self.assertEqual(len(messages), 1)
        self.assertIn("INVALID", messages[0])

    def test_ambiguous(self):
        _, messages = self.click_test_button(return_value=mock.Mock(status_code=500))
        self.assertEqual(len(messages), 1)
        self.assertIn("error testing credentials", messages[0])
        self.assertIn("500", messages[0])

    def test_connection_error(self):
        _, messages = self.click_test_button(side_effect=requests.ConnectionError())
        self.assertEqual(len(messages), 1)
        self.assertIn("could not test", messages[0])
