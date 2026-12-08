import unittest
from unittest.mock import patch

import database
from tests.test_validation import valid_intake, valid_survey
from validation import validate_intake, validate_survey


class FakeCursor:
    def __init__(self, rows):
        self.rows = iter(rows)
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, values=()):
        self.calls.append((sql, values))

    def fetchone(self):
        return next(self.rows)

    def fetchall(self):
        return list(self.rows)


class FakeConnection:
    def __init__(self, rows):
        self.test_cursor = FakeCursor(rows)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self.test_cursor


class DatabaseTests(unittest.TestCase):
    def test_catalog_normalizes_subtypes_and_excludes_cohort_descriptions(self):
        connection = FakeConnection([
            ("Diabetes", "Type 1"), ("Diabetes", "Type 2"),
            ("Diabetes", "Type 2 diabetes"), ("Diabetes", "Type 1 and Type 2"),
            ("Diabetes", "Diabetic kidney disease"), ("Diabetes", None),
        ])
        with patch("database.get_connection", return_value=connection):
            self.assertEqual(database.list_medical_conditions(), [
                "Diabetes", "Diabetic kidney disease", "Type 1 diabetes", "Type 2 diabetes",
            ])

    def test_patient_inserts_share_one_connection_and_use_parameters(self):
        connection = FakeConnection([(77,)])
        with patch("database.get_connection", return_value=connection):
            patient_id = database.create_patient(validate_intake(valid_intake()))

        self.assertEqual(patient_id, 77)
        self.assertEqual(len(connection.test_cursor.calls), 2)
        for sql, values in connection.test_cursor.calls:
            self.assertIn("%s", sql)
            self.assertIsInstance(values, tuple)
        self.assertNotIn("Jane", connection.test_cursor.calls[0][0])

    def test_survey_null_nutrition_is_bound_as_null(self):
        payload = valid_survey()
        payload["fruit_frequency"] = None
        payload["fruit_period"] = None
        cleaned = validate_survey(payload)
        connection = FakeConnection([(1,)])
        with patch("database.get_connection", return_value=connection):
            database.save_patient_survey(77, cleaned)

        insert_values = connection.test_cursor.calls[1][1]
        fruit_index = 1 + database.SURVEY_COLUMNS.index("fruit_frequency")
        self.assertIsNone(insert_values[fruit_index])
        self.assertIsNone(insert_values[fruit_index + 1])


if __name__ == "__main__":
    unittest.main()
