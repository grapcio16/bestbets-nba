"""Public score draws must be identical when private Flow is omitted."""
from time import perf_counter
import unittest
from unittest.mock import patch

import pandas as pd
import bestbets_simulations_canvas as canvas


class PublicSimulationEfficiency(unittest.TestCase):
    def test_public_keeps_exact_final_draws_and_admin_retains_flow(self):
        day = "2026-11-23"
        fixture = {"id": "401999531", "home": "BOS", "away": "NYK",
                   "state": "final", "start": "2026-11-23T01:00:00Z"}
        history = pd.DataFrame([{"game_id": "401999001"}])
        context = {
            "means": {"home": 116.0, "away": 111.0, "source": "synthetic fixture"},
            "score_noise": {"shared_sd": 6, "home_sd": 11, "away_sd": 11},
            "context": {"source": "synthetic fixture"},
        }

        with (
            patch.object(canvas, "premium_entitled", return_value=True),
            patch.object(canvas, "_day_for_simulations", return_value={"games": [fixture]}),
            patch.object(canvas, "_history_for_simulations", return_value=(history, "")),
            patch("espn_player_data.prefetch_matchup_boxscores"),
            patch("simulation_context_v75.simulation_inputs_v75", return_value=context),
            patch("simulation_quarter_model.pregame_quarter_evidence", return_value={}) as quarters,
            patch.object(canvas, "current_role", return_value="premium") as role,
        ):
            canvas._game_simulation.clear()
            try:
                start = perf_counter()
                public = canvas.simulation_for_entitled_user(day, fixture["id"])
                public_ms = (perf_counter()-start)*1000
                self.assertNotIn("error", public)
                self.assertIsNone(public["flow"])
                quarters.assert_not_called()

                role.return_value = "admin"
                start = perf_counter()
                private = canvas.simulation_for_entitled_user(day, fixture["id"])
                admin_ms = (perf_counter()-start)*1000
                self.assertNotIn("error", private)
                quarters.assert_called_once()
                self.assertTrue(private["flow"]["available"])
                self.assertEqual(private["flow"]["n_sims"], 5000)
                self.assertEqual({k:v for k,v in private.items() if k != "flow"},
                                 {k:v for k,v in public.items() if k != "flow"})
                self.assertEqual(public["n_sims"], 5000)
                for distribution in public["distributions"].values():
                    self.assertEqual(sum(row[1] for row in distribution["score_counts"]), 5000)

                role.return_value = "premium"
                cached_public = canvas.simulation_for_entitled_user(day, fixture["id"])
                self.assertIsNone(cached_public["flow"])
                self.assertEqual(cached_public, public)
                print(f"Offline single fixture (diagnostic, not SLO): public={public_ms:.2f}ms admin={admin_ms:.2f}ms")
            finally:
                canvas._game_simulation.clear()


if __name__ == "__main__":
    unittest.main()
