"""Local startup check validates env files without binding ports."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "start_local.sh"


class StartLocalCheckTest(unittest.TestCase):
    def test_check_succeeds_with_local_env_files(self) -> None:
        if not (ROOT / "pipelines" / "ingestion" / ".db_env").is_file():
            self.skipTest("pipelines/ingestion/.db_env is not on this machine")
        if not (ROOT / "frontend" / ".env.local").is_file():
            self.skipTest("frontend/.env.local is not on this machine")
        result = subprocess.run(
            [str(SCRIPT), "--check"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("check=ok", result.stdout)
        self.assertIn("api=http://127.0.0.1:8001", result.stdout)
        self.assertIn("web=http://127.0.0.1:3001", result.stdout)

    def test_script_documents_ports_and_env_files(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("API_PORT=8001", text)
        self.assertIn("WEB_PORT=3001", text)
        self.assertIn("pipelines/ingestion/.db_env", text)
        self.assertIn("frontend/.env.local", text)
        self.assertNotIn("NEXT_PUBLIC_", text)


if __name__ == "__main__":
    unittest.main()
