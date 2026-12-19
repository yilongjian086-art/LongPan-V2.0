import unittest

from source_license_gate_v21 import (
    FOOTBALL_DATA_CO_UK_PUBLIC,
    SourcePermission,
    SourcePermissionError,
    validate_source_permission,
    validate_source_for_longpan,
)


class SourceLicenseGateTests(unittest.TestCase):
    def test_football_data_co_uk_is_blocked_for_model_training(self):
        with self.assertRaises(SourcePermissionError):
            validate_source_for_longpan(FOOTBALL_DATA_CO_UK_PUBLIC)

    def test_unknown_license_is_blocked(self):
        permission = SourcePermission(
            source_id="unknown-source", license_status="unknown",
            permits_automated_access=True, permits_model_training=True,
            permits_commercial_use=True, permits_redistribution=True,
        )
        with self.assertRaises(SourcePermissionError):
            validate_source_for_longpan(permission)

    def test_unknown_training_permission_is_blocked(self):
        permission = SourcePermission(
            source_id="candidate", license_status="verified",
            permits_automated_access=True, permits_model_training=None,
            permits_commercial_use=True, permits_redistribution=True,
        )
        with self.assertRaises(SourcePermissionError):
            validate_source_for_longpan(permission)

    def test_explicitly_permitted_source_passes(self):
        permission = SourcePermission(
            source_id="permitted", license_status="verified",
            permits_automated_access=True, permits_model_training=True,
            permits_commercial_use=True, permits_redistribution=True,
        )
        validate_source_for_longpan(permission)

    def test_automated_analysis_does_not_imply_training_permission(self):
        permission = SourcePermission(
            source_id="analysis-only", license_status="verified",
            permits_automated_access=True, permits_model_training=False,
            permits_commercial_use=True, permits_redistribution=False,
        )
        validate_source_permission(permission, intended_use="automated_analysis")
        with self.assertRaises(SourcePermissionError):
            validate_source_permission(permission, intended_use="automated_model_training")

    def test_unsupported_use_rejected(self):
        permission = SourcePermission(
            source_id="x", license_status="verified",
            permits_automated_access=True, permits_model_training=True,
            permits_commercial_use=True, permits_redistribution=True,
        )
        with self.assertRaises(ValueError):
            validate_source_permission(permission, intended_use="scraping_everything")


if __name__ == "__main__":
    unittest.main()
