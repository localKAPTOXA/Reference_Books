import importlib
import tempfile
import unittest
from pathlib import Path


class DirectoryModuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)

        import app as app_module

        self.app = importlib.reload(app_module)
        self.app.DB_PATH = self.base_path / "test_directory_module.sqlite3"
        self.app.ensure_database()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_seeded_dictionaries_are_available(self) -> None:
        with self.app.get_connection() as connection:
            dictionaries = self.app.fetch_dictionary_list(connection)

        self.assertEqual(len(dictionaries), 2)
        self.assertEqual(
            {dictionary["slug"] for dictionary in dictionaries},
            {"coffee_roasters", "coffee_lots"},
        )

    def test_invalid_date_is_rejected(self) -> None:
        with self.app.get_connection() as connection:
            dictionary = self.app.load_dictionary(
                connection, "coffee_roasters", include_options=False
            )

            with self.assertRaises(self.app.ValidationError) as error:
                self.app.insert_record(
                    connection,
                    dictionary,
                    {
                        "name": "Тестовый обжарщик",
                        "country": "Кения",
                        "opened_on": "2026-02-30",
                        "baristas_count": "4",
                        "cupping_score": "87.20",
                        "notes": "Проверка некорректной даты.",
                    },
                )

        self.assertIn("opened_on", error.exception.errors)

    def test_delete_parent_keeps_dependent_records(self) -> None:
        with self.app.get_connection() as connection:
            roasters = self.app.load_dictionary(
                connection, "coffee_roasters", include_options=False
            )
            lots = self.app.load_dictionary(connection, "coffee_lots", include_options=False)

            roaster = self.app.insert_record(
                connection,
                roasters,
                {
                    "name": "Тестовая жаровня",
                    "country": "Перу",
                    "opened_on": "2024-05-14",
                    "baristas_count": "5",
                    "cupping_score": "85.50",
                    "notes": "Нужна для проверки удаления.",
                },
            )

            lot = self.app.insert_record(
                connection,
                lots,
                {
                    "name": "Пробный лот",
                    "roaster_id": str(roaster["id"]),
                    "arrival_date": "2026-05-02",
                    "bags_count": "8",
                    "price_per_kg": "22.75",
                    "description": "Связан с тестовой жаровней.",
                },
            )

            self.app.soft_delete_record(connection, roasters, roaster["id"])
            connection.commit()

            lot_row = self.app.fetch_record_row(connection, lots, lot["id"])

        self.assertIsNotNone(lot_row)
        self.assertIsNone(lot_row["roaster_id"])


if __name__ == "__main__":
    unittest.main()
