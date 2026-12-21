"""CPU-only regression tests for the public fleet coordinator and read-only UI."""
import http.client
import ipaddress
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
run = SimpleNamespace(**{k:v for k,v in runpy.run_path(str(HERE/"run.py")).items() if not k.startswith("_")})
watch = SimpleNamespace(**{k:v for k,v in runpy.run_path(str(HERE.parent/"dashboard/watch.py")).items() if not k.startswith("_")})


class Regression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/"status").mkdir()

    def queue(self):
        return run.Queue(self.root, {"blind2":run.references(True)["blind2"]},
                         {"blind2":None}, run.devices(None), False)

    def test_disconnect_timeout_and_truncation(self):
        q = self.queue()
        responses = [RuntimeError(255), subprocess.TimeoutExpired("ssh", 1), b"short"]
        responses.extend(run.dummy(i)+b"\n1 1\n" for i in range(3))
        with patch.dict(run.Queue.worker.__globals__, {
            "build":lambda *_:("/tmp/mock", "mock"),
            "cmd":lambda *_args,**_kw:None,
            "execute":unittest.mock.Mock(side_effect=responses),
        }), patch.object(run.time, "sleep"):
            q.worker(0)
        self.assertEqual(q.errors["blind2"], 3)
        self.assertEqual(q.done["blind2"], 3)
        self.assertFalse(q.pending["blind2"])

    def test_exhaustion_requeues(self):
        q = self.queue()
        with patch.dict(run.Queue.worker.__globals__, {
            "build":unittest.mock.Mock(side_effect=OSError("offline"))
        }), patch.object(run.time, "sleep"):
            q.worker(0)
        self.assertEqual(q.stats[0]["state"], "offline")
        self.assertEqual(list(q.pending["blind2"]), [0,1,2])

    def test_smoke_resume(self):
        root = self.root / "demo"
        cli = [sys.executable, "-I", str(HERE/"run.py"), "smoke", str(root)]
        subprocess.run(cli, check=True)
        folder = root / "results/flow2"
        keep = (folder/"0.json").stat().st_mtime_ns
        (folder/"1.json").write_bytes(b"truncated")
        (folder/"2.json").unlink()
        (root/"stop").touch()
        self.assertNotEqual(subprocess.run(cli).returncode, 0)
        self.assertFalse((root/"terminal.json").exists())
        (root/"stop").unlink()
        subprocess.run(cli, check=True)
        self.assertEqual(keep, (folder/"0.json").stat().st_mtime_ns)
        self.assertTrue(json.loads((root/"terminal.json").read_bytes())["smoke"])
        self.assertEqual(watch.collect(root)["devices"][0]["done"], 2)

    def test_locks(self):
        run.sources(self.root)
        self.assertEqual(sum(map(len,run.references().values())),30292)
        with run.exclusive(self.root), self.assertRaises(OSError), run.exclusive(self.root):
            pass
        config = self.root/"config"
        for d in [{"host":"-oBad"}, {"arch":"native && echo"}, {"card":-1}, {"secret":"x"}]:
            config.write_text(json.dumps([d]))
            with self.assertRaises(ValueError):
                run.devices(config)

    def test_read_only(self):
        for addr in ["0.0.0.0/0", "127.0.0.1/8", "192.168.0.1/8"]:
            with self.assertRaises(ValueError):
                watch.private_interface(addr)
        self.assertEqual(watch.private_interface("192.168.1.1/24").network.prefixlen,24)
        self.queue().status("running")
        p=self.root/"status/fleet.json"
        data=json.loads(p.read_bytes())
        data["devices"][0]["host"]="must-not-leak"
        run.save(p,data)
        with watch.serve(self.root,ipaddress.IPv4Interface("127.0.0.1/32"),0,"/test/") as srv:
            thread=threading.Thread(target=srv.serve_forever,daemon=True)
            thread.start()
            try:
                for method,path,status in [("GET","/",404),("GET","/test/",200),
                    ("GET","/test/snapshot.json",200),("POST","/test/",501)]:
                    conn=http.client.HTTPConnection("127.0.0.1",srv.server_port,timeout=3)
                    conn.request(method,path)
                    response=conn.getresponse()
                    self.assertEqual(response.status,status)
                    self.assertNotIn(b"must-not-leak",response.read())
                    conn.close()
            finally:
                srv.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
