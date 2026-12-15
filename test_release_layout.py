import tempfile,unittest,zipfile
from pathlib import Path
from release_layout import ROOT,EXECUTABLES,write_release,verify_release

class ReleaseLayoutTests(unittest.TestCase):
    def test_clean_single_root_distribution(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            exes=[p/n for n in EXECUTABLES]
            for i,e in enumerate(exes):e.write_bytes(bytes([i]))
            output=p/"release.zip"
            write_release(output,exes,"Instructions",{"Python-LICENSE.txt":b"Notice"})
            verify_release(output,exes)
            with zipfile.ZipFile(output) as z:
                z.extractall(p/"extracted")
            app=p/"extracted"/ROOT
            self.assertEqual({x.name for x in app.iterdir()},{"data","third-party notices","README.txt","SHA256SUMS.txt",*EXECUTABLES})
            self.assertEqual({x.name for x in (app/"data").iterdir()},{"mod library","downloads","diagnostics","fonts"})
