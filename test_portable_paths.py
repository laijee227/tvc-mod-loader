import unittest,tempfile
from pathlib import Path
from manager import application_root
class PortablePathTests(unittest.TestCase):
    def test_executable_and_source_resolve_same_root(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            self.assertEqual(application_root(executable=p/"TvC Mod Loader.exe",frozen=True),p.resolve())
            self.assertEqual(application_root(source=p/"Source"/"manager.py",frozen=False),p.resolve())
            self.assertEqual(application_root(source=p/"manager.py",frozen=False),p.resolve())
    def test_separate_development_tree(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            self.assertEqual(application_root(source=p/"TvC Mod Loader Development"/"Source"/"manager.py",frozen=False),p/"TvC Mod Loader")
    def test_consolidated_project_tree(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"TvC Mod Loader"
            self.assertEqual(application_root(source=p/"development"/"Source"/"manager.py",frozen=False),p/"builds"/"TvC Mod Loader")
