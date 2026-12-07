import json, subprocess, tempfile, unittest
from pathlib import Path
from breakmap.core import analyze, graph
from breakmap.report import render
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
    def put(self,name,text):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
    def git(self,*a):
        subprocess.run(["git","-C",str(self.root),*a],check=True,capture_output=True)
    def test_transitive(self):
        self.put("a.py","x=1");self.put("b.py","import a");self.put("tests/test_b.py","import b")
        r=analyze(self.root,changed=["a.py"]);self.assertEqual(r["tests"],["tests/test_b.py"]);self.assertEqual(r["nodes"][-1]["chain"],["a.py","b.py","tests/test_b.py"])
    def test_cycle(self):
        self.put("a.py","import b");self.put("b.py","import a");self.assertEqual(len(analyze(self.root,changed=["a.py"])["nodes"]),2)
    def test_relative(self):
        g,_=graph({"src/pkg/__init__.py":b"","src/pkg/a.py":b"x=1","src/pkg/b.py":b"from . import a"});self.assertIn("src/pkg/a.py",g["src/pkg/b.py"])
    def test_base_removed_edge(self):
        self.git("init");self.put("a.py","x=1");self.put("b.py","import a");self.git("add",".");self.git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","baseline")
        (self.root/"a.py").unlink(); self.put("b.py","x=2");r=analyze(self.root,base="HEAD")
        self.assertIn({"from":"b.py","to":"a.py","state":"base"},r["edges"]);self.assertEqual(r["nodes"][0]["state"],"deleted")
    def test_invalid_syntax(self):
        self.put("a.py","(");self.assertEqual(analyze(self.root,changed=["a.py"])["warnings"][0]["reason"],"parse-error")
    def test_unknown(self):
        self.assertEqual(analyze(self.root,changed=["missing.py"])["unknown"],["missing.py"])
    def test_depth(self):
        self.put("a.py","x=1"); self.put("b.py","import a");self.assertTrue(analyze(self.root,changed=["a.py"],max_depth=0)["truncated"])
    def test_invalid_path(self):
        with self.assertRaises(ValueError):analyze(self.root,changed=["../x"])
    def test_report_escaping(self):
        self.assertNotIn("</script><script>alert",render({"nodes":[{"file":"</script><script>alert(1)"}]}))
