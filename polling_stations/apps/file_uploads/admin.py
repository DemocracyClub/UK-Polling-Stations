from core.admin_mixins import ReadOnlyModelAdminMixin
import requests
from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.urls import reverse
from file_uploads.models import FcsCredential, File, Upload
from file_uploads.utils import fcs_get


class FileInline(admin.StackedInline):
    model = File
    extra = 0


class UploadAdmin(ReadOnlyModelAdminMixin, admin.ModelAdmin):
    inlines = [FileInline]
    search_fields = [
        "election_date",
        "github_issue",
        "timestamp",
        "gss__name",
    ]


admin.site.register(Upload, UploadAdmin)


@admin.register(FcsCredential)
class FcsCredentialAdmin(admin.ModelAdmin):
    list_display = ["council", "url"]
    search_fields = ["council__name", "url"]
    change_form_template = "admin/file_uploads/fcscredential/change_form.html"

    def _test_credential(self, request, credential):
        try:
            response = fcs_get(
                credential.url,
                "/api/DemocracyClub/Election/",
                credential.token,
                timeout=10,
            )
        except requests.RequestException as e:
            self.message_user(
                request,
                f"{credential}: could not test credentials ({e.__class__.__name__})",
                messages.WARNING,
            )
            return

        if response.status_code == 200:
            self.message_user(
                request, f"{credential}: credentials are VALID", messages.SUCCESS
            )
        elif response.status_code == 401:
            self.message_user(
                request,
                f"{credential}: credentials are INVALID (401 Unauthorized)",
                messages.ERROR,
            )
        else:
            self.message_user(
                request,
                f"{credential}: error testing credentials "
                f"(HTTP {response.status_code})",
                messages.WARNING,
            )

    def _save_and_test_response(self, request, obj):
        # The form has already been saved by this point, so the credentials
        # tested are the ones just submitted.
        self._test_credential(request, obj)
        return HttpResponseRedirect(
            reverse("admin:file_uploads_fcscredential_change", args=[obj.pk])
        )

    def response_add(self, request, obj, post_url_continue=None):
        if "_test_credentials" in request.POST:
            return self._save_and_test_response(request, obj)
        return super().response_add(request, obj, post_url_continue)

    def response_change(self, request, obj):
        if "_test_credentials" in request.POST:
            return self._save_and_test_response(request, obj)
        return super().response_change(request, obj)
