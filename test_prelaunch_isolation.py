"""Offline contract for the independent, own-content-only entrypoint."""
import ast
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import patch


ENTRYPOINT = Path(__file__).with_name("prelaunch_app.py")


class PrelaunchIsolationTests(unittest.TestCase):
    def test_only_streamlit_dependency_and_safe_ui_calls(self):
        tree = ast.parse(ENTRYPOINT.read_text(encoding="utf-8"))
        imports = []
        calls = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module)
            elif isinstance(node, ast.Call):
                calls.append(ast.unparse(node.func))
        self.assertEqual(imports, ["streamlit"])
        self.assertEqual(set(calls), {
            "main", "st.set_page_config", "st.radio", "st.title",
            "st.subheader", "st.info", "st.write",
        })

    def test_both_languages_render_without_live_data_auth_or_checkout(self):
        for language, unavailable in (
            ("English", "Analytics, accounts and purchases are not available"),
            ("Polski", "Analizy, konta i zakupy nie są dostępne"),
        ):
            with self.subTest(language=language):
                events = []
                stub = types.ModuleType("streamlit")

                def recorder(name):
                    def record(*args, **kwargs):
                        events.append((name, args, kwargs))
                        if name == "radio":
                            return language
                    return record

                for name in ("set_page_config", "radio", "title", "subheader", "info", "write"):
                    setattr(stub, name, recorder(name))

                with patch.dict(sys.modules, {"streamlit": stub}):
                    runpy.run_path(str(ENTRYPOINT), run_name="__main__")

                self.assertEqual([event[0] for event in events],
                                 ["set_page_config", "radio", "title", "subheader", "info", "write"])
                self.assertEqual(events[2][1], ("HOOPZARO",))
                self.assertIn(unavailable, events[4][1][0])
                self.assertNotIn("https://", repr(events))
                self.assertNotIn("http://", repr(events))


if __name__ == "__main__":
    unittest.main()
