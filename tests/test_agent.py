import importlib.util
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("mewtwo_agent", ROOT / "agent.py")
agent = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(agent)


class AgentSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = pathlib.Path(self.tmp.name).resolve()
        agent.HOME = self.home
        agent.STATE_DIR = self.home / ".local" / "state" / "mewtwo"

    def tearDown(self):
        self.tmp.cleanup()

    def test_paths_stay_inside_home(self):
        self.assertEqual(agent.safe_path("project/app.py"), self.home / "project" / "app.py")
        with self.assertRaises(ValueError):
            agent.safe_path("../outside.txt")

    def test_sensitive_paths_are_denied(self):
        for path in (".ssh/id_ed25519", ".env", ".config/mewtwo/agent.json", "private/cert.pem"):
            with self.subTest(path=path):
                with self.assertRaises(PermissionError):
                    agent.safe_path(path)

    def test_write_read_and_backup(self):
        first = agent.do_write_file({"path": "project/app.py", "content": "print('one')"})
        self.assertIsNone(first["backup"])
        second = agent.do_write_file({"path": "project/app.py", "content": "print('two')"})
        self.assertTrue(pathlib.Path(second["backup"]).is_file())
        self.assertEqual(pathlib.Path(second["backup"]).read_text(), "print('one')")
        self.assertEqual(agent.do_read_file({"path": "project/app.py"})["content"], "print('two')")

    def test_list_dir_hides_sensitive_entries(self):
        (self.home / ".ssh").mkdir()
        (self.home / "visible.txt").write_text("ok")
        result = agent.do_list_dir({"path": "."})
        names = {item["name"] for item in result["items"]}
        self.assertIn("visible.txt", names)
        self.assertNotIn(".ssh", names)

    def test_health_report(self):
        result = agent.do_health({})
        self.assertTrue(result["ok"])
        self.assertEqual(result["agent"], "mewtwo-bridge")

    def test_command_exec_runs_in_home(self):
        (self.home / "project").mkdir()
        result = agent.do_exec({"cwd": "project", "command": "printf mewtwo"})
        self.assertEqual(result["returncode"], 0)
        self.assertEqual(result["stdout"], "mewtwo")


if __name__ == "__main__":
    unittest.main()
