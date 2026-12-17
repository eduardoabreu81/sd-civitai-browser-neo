"""The address of local files in the page's HTML, on Gradio 4 and on Gradio 6."""

import ast
import types
import unittest
from pathlib import Path

SOURCE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "civitai_global.py"


def route(gradio):
    tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_file_route")
    namespace = {"gr": gradio}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
    return namespace["_file_route"]()


class TestFileRoute(unittest.TestCase):
    def test_gradio_4_has_no_prefix(self):
        self.assertEqual(route(types.SimpleNamespace(route_utils=types.SimpleNamespace())), "./file=")

    def test_gradio_6_prefix(self):
        gradio = types.SimpleNamespace(route_utils=types.SimpleNamespace(API_PREFIX="/gradio_api"))
        self.assertEqual(route(gradio), "./gradio_api/file=")

    def test_no_route_is_written_by_hand(self):
        for path in SOURCE_PATH.parent.glob("*.py"):
            if path != SOURCE_PATH:
                self.assertNotIn("./file=", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
