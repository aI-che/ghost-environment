import unittest
from ghost_env.model import Catalog
from ghost_env.requirements import analyze


class ModelTests(unittest.TestCase):
    def catalog(self, text, **other):
        return Catalog.from_python(analyze({"requirements.txt": text, **other}, set()))

    def test_pin_and_scope(self):
        sha = "a"*64
        model = self.catalog("Demo_Pkg==2 --hash=sha256:" + sha,
                             **{"pyproject.toml": '[project]\ndependencies=["demo.pkg>=1"]'})
        item = model.records["package:demo-pkg"]
        self.assertEqual(item.pin.version, "2")
        self.assertEqual(item.pin.sha256, sha)
        self.assertEqual(item.export()["constraints"], ["==2", ">=1"])
        model.inspect_python("3.12.3", {"demo-pkg": "1", "other": "2"}, True, False)
        self.assertEqual(item.status, "mismatch")
        self.assertEqual(item.pin.version, "2")
        self.assertEqual(len(model.manifest()["dependencies"]), 1)
        self.assertEqual(model.records["package:other"].export()["confidence"], "observed_only")

    def test_same_version_different_hashes(self):
        model = self.catalog("x==1 --hash=sha256:"+"a"*64,
                             **{"requirements-dev.txt": "x==1 --hash=sha256:"+"b"*64})
        item = model.packages[0]
        self.assertEqual(item.conflicts, ["hash_conflict"])
        self.assertIsNone(item.pin.version)
        self.assertEqual(item.export()["scopes"], ["dev","runtime"])

    def test_conflicting_evidence(self):
        model = self.catalog("X>=3\nx<2")
        self.assertEqual(model.packages[0].conflicts, ["incompatible_constraints"])
        self.assertEqual(len(model.packages[0].evidence), 2)

    def test_unavailable(self):
        model = self.catalog("x==1")
        model.inspect_python("unknown", {}, True, True)
        self.assertEqual(model.packages[0].status, "unresolved")
