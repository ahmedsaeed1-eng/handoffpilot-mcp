import unittest
from copy import deepcopy
from handoffpilot_mcp.core import *
BASE={"goal":"Receipt discount","scope":"Export only","status":"in_progress","tests":[{"id":"check","check":"Export discount","result":"failed","evidence":"Missing column"}],"attempts":[{"id":"a","attempt":"Reorder columns","symptom":"Import fails","avoid":"Keep legacy order"}]}
class Core(unittest.TestCase):
    def test_determinism(self):
        self.assertEqual(create(BASE),create(dict(reversed(list(BASE.items())))))
        self.assertEqual(create(BASE),validate(create(BASE)))
    def test_revision_and_diff(self):
        original=create(BASE); copy=deepcopy(original)
        updated=update(original,original["head"],{"status":"complete","tests":[{"id":"check","check":"Export discount","result":"passed","evidence":"Fixture matches"}]},"Verified")
        self.assertEqual(original,copy)
        self.assertEqual(validate(updated),updated)
        self.assertEqual(len(updated["history"]),2)
        self.assertEqual(diff(original,updated)["records"]["tests"]["changed"][0]["after"]["result"],"passed")
        self.assertEqual(merge(updated,original),updated)
        self.assertEqual(update(updated,updated["head"],{"status":"complete"},"No change"),updated)
    def test_conflicts(self):
        a=create(BASE)
        b=update(a,a["head"],{"status":"blocked"},"Blocked")
        c=update(a,a["head"],{"status":"complete"},"Complete")
        with self.assertRaises(ValueError): merge(b,c)
        with self.assertRaises(ValueError): update(b,a["head"],{},"Stale")
    def test_tampering(self):
        a=create(BASE); a["snapshot"]["goal"]="Different"
        with self.assertRaises(ValueError): validate(a)
        a=create(BASE); a["history"][0]["note"]="tampered"
        with self.assertRaises(ValueError): validate(a)
    def test_records_and_limits(self):
        for item in [{"id":"x","path":"../a","change":"x"},{"id":"x","path":"a","change":"x","digest":"wrong"}]:
            with self.assertRaises(ValueError): create({**BASE,"files":[item]})
        with self.assertRaises(ValueError): create({**BASE,"tests":[{"id":"x","check":"x","result":"passed"}]})
        with self.assertRaises(ValueError): create({**BASE,"attempts":BASE["attempts"]*81})
        with self.assertRaises(ValueError): create({**BASE,"other":"unknown"})
    def test_render(self):
        a=create({**BASE,"goal":"<b> | [hello]"})
        for mode in ("compact","full"):
            output=render(a,mode)
            self.assertIn("Import fails",output)
            self.assertNotIn("<b>",output)
        self.assertIn("Revision history",render(a))
        self.assertNotIn("Revision history",render(a,"compact"))
        long=create({**BASE,"goal":"x"*1500})
        with self.assertRaises(ValueError): render(long,max_chars=1000)
