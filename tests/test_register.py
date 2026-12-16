import importlib.util
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lab", root / "service/app.py")
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)

def fixture():
    result = {f["name"]: f["example"] for f in lab.LAB["fields"]}
    if lab.LAB["kind"] == "expiry":
        now = datetime.now(timezone.utc).date()
        result["received"] = (now-timedelta(days=5)).isoformat()
        result["expires"] = (now+timedelta(days=30)).isoformat()
    return result

def decision():
    return {"reviewer":"reviewer-demo","decision":lab.LAB["decisions"][0],"evidence":"synthetic check"}

class LabTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(lab.record(fixture()),fixture())
        self.assertEqual(lab.review(decision(),{"fields":fixture()}),decision())
    def test_reject_unexpected_fields(self):
        self.assertRaises(lab.Invalid,lab.record,dict(fixture(),extra="unexpected"))
    def test_reject_mismatched_or_unsafe_record(self):
        data=fixture()
        key,value={"expiry":("expires","2000-01-01"),"cold":("observation","missing"),"retail":("observed_status","refunded")}[lab.LAB["kind"]]
        data[key]=value
        self.assertRaises(lab.Invalid,lab.review,decision(),{"fields":data})
