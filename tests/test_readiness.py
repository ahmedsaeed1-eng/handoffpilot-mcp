import unittest
from handoffpilot_mcp import core
from handoffpilot_mcp import readiness as r

G="a"*64; H="b"*64
S={"goal":"Discount column","scope":"Export only","status":"in_progress",
   "files":[{"id":"f","path":"src/export.py","change":"Add column","digest":G,"evidence":"Reviewed adapter"}],
   "tests":[{"id":"t","check":"Fixture","result":"passed","evidence":"Expected totals"},{"id":"fail","check":"Old layout","result":"failed","evidence":"Bad position"}],
   "attempts":[{"id":"a","attempt":"Insert first","symptom":"Old importer fails","avoid":"Keep old order"}],
   "blockers":[{"id":"b","blocker":"Preview pending"}],
   "next_steps":[{"id":"s","step":"Preview receipt","acceptance":"Readable totals"},{"id":"s2","step":"Review docs","acceptance":"Matching layout"}]}
class Readiness(unittest.TestCase):
    def setUp(self): self.state=core.create(S)
    def review(self,**over):
        return {"head":self.state["head"],"file_tests":{"f":["t"]},"resolved":{"tests":{"fail":["tests:t"]},"attempts":{"a":["tests:t"]},"blockers":{"b":["tests:t"]}},"steps":{"s":{"priority":1,"evidence":["files:f","tests:t"],"completed":False},"s2":{"priority":3,"evidence":["tests:t"],"completed":True}},**over}
    def test_legacy(self):
        a=core.validate(self.state)
        self.assertEqual(a,self.state)
        self.assertEqual(core.create(S)["head"],a["head"])
        self.assertEqual(r.assess(a)["status"],"blocked")
        self.assertEqual(r.assess(a,self.review())["status"],"ready_for_review")
    def test_packet(self):
        packet=r.resume_packet(self.state,self.review())
        self.assertEqual([s["id"] for s in packet["pending_steps"]],["s"])
        self.assertIn("scope",packet["boundary"])
        self.assertEqual(packet["head"],self.state["head"])
        self.assertEqual(packet["changed_files"],self.state["snapshot"]["files"])
    def test_missing_and_stale(self):
        result=r.fingerprints(self.state,{"snapshot_hash":self.state["history"][-1]["snapshot_hash"],"files":[{"path":"src/export.py","digest":H}]})
        self.assertEqual(result["status"],"stale")
        self.assertEqual(result["files"][0]["status"],"changed")
        self.assertEqual(r.fingerprints(self.state,{"files":[]})["status"],"unknown")
        self.assertEqual(r.fingerprints(self.state,{"snapshot_hash":self.state["history"][-1]["snapshot_hash"],"files":[{"path":"src/export.py","digest":G}]})["status"],"matched")
    def test_reject_bad_references(self):
        with self.assertRaises(ValueError): r.assess(self.state,self.review(head="x"))
        with self.assertRaises(ValueError): r.assess(self.state,self.review(file_tests={"f":["missing"]}))
        with self.assertRaises(ValueError): r.assess(self.state,self.review(steps={"s":{"priority":True,"completed":False,"evidence":[]}}))
        with self.assertRaises(ValueError): r.fingerprints(self.state,{"files":[{"path":"../x","digest":H}]})
    def test_blocked_and_empty(self):
        a=core.create({"goal":"Goal","scope":"Scope","status":"blocked"})
        self.assertEqual(r.assess(a)["status"],"blocked")
        self.assertIn("next_steps_missing",[i["code"] for i in r.assess(a)["findings"]])
        self.assertEqual(r.assess({})["status"],"invalid")

    def test_unknown_and_untracked(self):
        unknown=r.fingerprints(self.state,{"snapshot_hash":self.state["history"][-1]["snapshot_hash"],"files":[{"path":"other.txt","digest":G}]})
        self.assertEqual(unknown["status"],"unknown")
        self.assertEqual([row["status"] for row in unknown["files"]],["untracked","unknown"])
        self.assertEqual(r.fingerprints(self.state,{"snapshot_hash":H,"files":[{"path":"src/export.py","digest":G}]})["status"],"stale")
    def test_cannot_claim_completion_without_evidence(self):
        with self.assertRaises(ValueError): r.assess(self.state,self.review(steps={"s":{"completed":True,"evidence":["tests:fail"]}}))
        with self.assertRaises(ValueError): r.assess(self.state,self.review(resolved={"attempts":{"a":["attempts:a"]}}))
    def test_determinism_and_purity(self):
        from copy import deepcopy
        before=deepcopy(self.state)
        review=self.review()
        original=deepcopy(review)
        self.assertEqual(r.resume_packet(self.state,review),r.resume_packet(self.state,review))
        self.assertEqual(self.state,before)
        self.assertEqual(review,original)
