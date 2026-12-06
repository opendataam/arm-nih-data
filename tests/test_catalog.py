import unittest

from arm_nih_data.catalog import catalogue_changes


def records(*source_ids: str) -> list[dict]:
    return [{"source_id": source_id} for source_id in source_ids]


class CatalogueChangesTest(unittest.TestCase):
    def test_unchanged_catalogue(self):
        self.assertEqual(catalogue_changes(records("a", "b"), records("b", "a")), ([], []))

    def test_added_and_removed_pages_are_reported_in_page_order(self):
        self.assertEqual(catalogue_changes(records("a", "b", "c"), records("d", "b", "e")), (["d", "e"], ["a", "c"]))

    def test_first_catalogue_adds_every_page(self):
        self.assertEqual(catalogue_changes([], records("a")), (["a"], []))


if __name__ == "__main__":
    unittest.main()
