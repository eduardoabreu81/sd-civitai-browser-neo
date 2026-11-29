"""Multi-version model pages: card count, "Also download" checklist, batch summary.

Built on the real version layout of model 2674806: four poses published for
MOSS Image, Krea 2 and Flux.2 Klein 9B on one page, with the two newest MOSS
versions in early access.
"""

import os
import unittest

from test_civitai_model_ids import _load_civitai_api_with_stubs


def _v(vid, name, base, gated=False, files=True, sha=None):
    return {
        "id": vid,
        "name": name,
        "baseModel": base,
        "paidAccess": {"permanent": False, "endsAt": "2099-01-01T00:00:00.000Z"} if gated else None,
        "files": [{"name": f"{name}.safetensors", "hashes": {"SHA256": sha or f"H{vid}"}}] if files else [],
    }


VERSIONS = [
    _v(3491611, "Cock Near Face MOSS", "MOSS Image", gated=True),
    _v(3489131, "Posing Together MOSS", "MOSS Image", gated=True),
    _v(3487714, "Bikini MOSS", "MOSS Image"),
    _v(3480000, "Doggystyle MOSS", "MOSS Image"),
    _v(3195157, "Doggystyle KREA2", "Krea 2"),
    _v(3164412, "Bikini KREA2", "Krea 2"),
    _v(3003365, "Bikini KLEIN-9B", "Flux.2 Klein 9B"),
    _v(1, "No files", "MOSS Image", files=False),
]
MOSS = ["MOSS Image"]


class TestCountPageVersions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()

    def test_base_filter_splits_in_and_out(self):
        self.assertEqual(self.api.count_page_versions(VERSIONS, MOSS), (2, 3))

    def test_gated_versions_are_not_counted(self):
        """Real page 2674806 under MOSS: one free + two early access must not read
        as "3 versions" — the checklist could not offer the other two."""
        page = [v for v in VERSIONS if v["baseModel"] == "MOSS Image" and v["name"] != "Doggystyle MOSS"]
        self.assertEqual(self.api.count_page_versions(page, MOSS), (1, 0))

    def test_no_filter_counts_everything_with_files(self):
        self.assertEqual(self.api.count_page_versions(VERSIONS), (5, 0))
        self.assertEqual(self.api.count_page_versions(VERSIONS, []), (5, 0))

    def test_filter_is_case_insensitive_and_accepts_a_string(self):
        self.assertEqual(self.api.count_page_versions(VERSIONS, " moss image "), (2, 3))

    def test_empty_and_malformed(self):
        self.assertEqual(self.api.count_page_versions(None), (0, 0))
        self.assertEqual(self.api.count_page_versions([None, "x", {}]), (0, 0))


class TestVersionChecklist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()

    def _labels(self):
        """The version dropdown's decorated labels for this page."""
        out = []
        for v in VERSIONS:
            label = v["name"]
            if v["name"] == "Doggystyle KREA2":
                label += " [Installed]"
            if v["paidAccess"]:
                label += " (Early Access)"
            out.append(label)
        return out

    def test_lists_free_uninstalled_versions_of_the_filtered_base(self):
        choices, label = self.api.build_version_checklist(VERSIONS, self._labels(), "Bikini MOSS", MOSS)
        self.assertEqual(choices, ["Doggystyle MOSS"])
        self.assertIn("1 more version", label)
        self.assertIn("2 early access / paid not listed", label)

    def test_without_filter_lists_other_bases_but_not_installed(self):
        choices, _ = self.api.build_version_checklist(VERSIONS, self._labels(), "Bikini MOSS [Installed]")
        self.assertEqual(choices, ["Doggystyle MOSS", "Bikini KREA2", "Bikini KLEIN-9B"])

    def test_shown_version_is_never_listed(self):
        choices, _ = self.api.build_version_checklist(VERSIONS, self._labels(), "Bikini KREA2", ["Krea 2"])
        self.assertEqual(choices, [])

    def test_labels_map_back_to_ids(self):
        self.assertEqual(
            self.api.version_ids_for_display_names(
                VERSIONS, ["Doggystyle MOSS", "Bikini KREA2 [Installed]", "unknown", "Doggystyle MOSS"]),
            [3480000, 3164412],
        )


class TestLeftBehind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()

    def test_counts_free_unqueued_uninstalled_versions_in_filter(self):
        self.assertEqual(self.api.count_versions_left_behind(VERSIONS, {3487714}, MOSS), 1)
        self.assertEqual(self.api.count_versions_left_behind(VERSIONS, [3487714, 3480000], MOSS), 0)

    def test_installed_by_version_id_or_hash_is_not_left_behind(self):
        index = {"ver_ids": {3195157}, "hashes": {"H3003365"}}
        self.assertEqual(self.api.count_versions_left_behind(VERSIONS, {3487714}, None, index), 2)


class TestUniqueDownloadFilename(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = _load_civitai_api_with_stubs()

    def test_free_name_is_kept(self):
        self.assertEqual(
            self.api.unique_download_filename("/m", "ABG.safetensors", "v2", [], exists=lambda p: False),
            "ABG.safetensors",
        )

    def test_clash_with_a_queued_download_appends_the_version(self):
        queued = [os.path.join("/m", "ABG.safetensors")]
        self.assertEqual(
            self.api.unique_download_filename("/m", "ABG.safetensors", "Krea 2", queued, exists=lambda p: False),
            "ABG_Krea 2.safetensors",
        )

    def test_clash_on_disk_then_counter(self):
        on_disk = {os.path.join("/m", "ABG.safetensors"), os.path.join("/m", "ABG_v2.safetensors")}
        self.assertEqual(
            self.api.unique_download_filename("/m", "ABG.safetensors", "v2", [], exists=lambda p: p in on_disk),
            "ABG_v2_2.safetensors",
        )


if __name__ == "__main__":
    unittest.main()
