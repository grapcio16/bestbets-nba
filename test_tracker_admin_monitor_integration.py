"""No Streamlit runtime or database: exercise the exact production admin event block."""
import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


def _admin_event_handler():
    tree=ast.parse(Path(__file__).with_name("bestbets_custom_screen.py").read_text(encoding="utf-8"))
    matches=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.If) and ast.unparse(node.test)=="event.get('type') == 'admin_report'":
            matches.append(node)
    assert len(matches)==1
    # Compile the actual event block as a small function, preserving its role
    # check, throttle and report assembly while substituting external services.
    function=ast.parse("def handle_event(event):\n    pass\n").body[0]
    function.body=[matches[0]]
    return compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),
                   "admin_event_fixture", "exec")


class AdminMonitorIntegrationTests(unittest.TestCase):
    def exercise(self,role="admin",remote=True,monitor_failure=False):
        monitor={"players":{"saved":125,"settled":41,"dnp_verified":30,"unresolved":54}}
        status=Mock(return_value=monitor)
        if monitor_failure:
            status.side_effect=RuntimeError("fixture private error detail")
        backend={"remote":remote,"url":"fixture-only"}
        storage=types.ModuleType("tracker_storage")
        storage.tracker_backend=Mock(return_value=backend)
        storage.read=Mock(return_value=[])
        storage.read_players=Mock(return_value=[])
        storage.read_quarters=Mock(return_value=[])
        storage.tracker_status=status
        models=types.ModuleType("admin_model_performance")
        models.build_model_report=Mock(return_value={"models":[{"id":"fixture"}]})
        models.build_quarter_report=Mock(return_value={"models":[]})
        players=types.ModuleType("player_simulation_tracker")
        players.player_model_report=Mock(return_value={"models":[]})
        st=types.SimpleNamespace(session_state={},rerun=Mock())
        env={"current_role":lambda:role,"time":types.SimpleNamespace(monotonic=lambda:100.0),
             "st":st,"SEASON":"fixture"}
        with patch.dict(sys.modules,{"tracker_storage":storage,"admin_model_performance":models,
                                     "player_simulation_tracker":players}):
            exec(_admin_event_handler(),env)
            env["handle_event"]({"type":"admin_report","role":"admin"})
        return st,storage,monitor,backend

    def test_only_server_verified_admin_receives_monitor(self):
        st,storage,monitor,backend=self.exercise()
        storage.tracker_status.assert_called_once_with(season="fixture",config=backend)
        self.assertEqual(st.session_state["bb10_admin_report"]["tracker_monitor"],monitor)
        self.assertEqual(st.session_state["bb10_admin_report"]["models"],[{"id":"fixture"}])
        st.rerun.assert_called_once()

    def test_free_identity_cannot_get_monitor_even_with_admin_event(self):
        st,storage,_,_=self.exercise(role="free")
        storage.tracker_backend.assert_not_called()
        storage.tracker_status.assert_not_called()
        self.assertNotIn("bb10_admin_report",st.session_state)

    def test_monitor_failure_does_not_hide_existing_model_report_or_leak_details(self):
        st,storage,_,_=self.exercise(monitor_failure=True)
        result=st.session_state["bb10_admin_report"]
        self.assertEqual(result["models"],[{"id":"fixture"}])
        self.assertIn("error",result["tracker_monitor"])
        self.assertNotIn("private error detail",str(result))

    def test_unconfigured_storage_does_not_query_monitor(self):
        st,storage,_,_=self.exercise(remote=False)
        storage.tracker_status.assert_not_called()
        self.assertEqual(st.session_state["bb10_admin_report"]["status"],"setup_required")


if __name__=="__main__":
    unittest.main()
