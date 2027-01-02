import unittest
from unittest.mock import patch


class RosterRefreshTests(unittest.TestCase):
    def test_force_coalesces_and_invalidates_ordinary_snapshot(self):
        import bestbets_custom_screen as ui
        normal = ui._cached_centre_player_catalog
        refresh = ui._refresh_centre_player_catalog
        for load in (normal, refresh):
            load.clear()
            self.addCleanup(load.clear)
        with patch.object(ui, "_load_centre_player_catalog", side_effect=[1, 2, 2]) as source:
            self.assertEqual([normal(), normal(), refresh(), refresh(), normal()], [1, 1, 2, 2, 2])
            self.assertEqual([c.args for c in source.call_args_list], [(False,), (True,), (False,)])
