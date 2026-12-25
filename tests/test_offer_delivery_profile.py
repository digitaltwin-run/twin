"""The offer profile is the generic Twin with another pinned blueprint, and the pins match the standard."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import twin_standard  # noqa: E402

GENERIC, OFFER = (ROOT / "profiles" / name for name in ("generic-twin.json", "offer-delivery-twin.json"))
BLUEPRINTS = {GENERIC: "blueprint.examples.json", OFFER: "blueprint.offer-delivery.json"}
# A local clone of wellmanifest/twin-lifecycle. It needs the pinned commit, not a particular checkout.
STANDARD = os.environ.get("TWIN_LIFECYCLE_REPO")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class OfferDeliveryProfileTests(unittest.TestCase):
    def test_profile_is_valid_and_generates_a_bundle(self):
        self.assertEqual([], twin_standard.validate_profile(OFFER))
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(twin_standard.generate_bundle(OFFER, Path(folder) / "bundle", "rust"))

    def test_only_identity_and_blueprint_differ_from_the_generic_twin(self):
        generic, offer = load(GENERIC), load(OFFER)
        self.assertEqual("offer-delivery", offer["lifecycle"]["blueprintRef"]["blueprintId"])
        for document in (generic, offer):
            for field in ("id", "version", "description"):
                del document[field]
            del document["lifecycle"]["blueprintRef"]
        self.assertEqual(generic, offer)


@unittest.skipUnless(STANDARD, "set TWIN_LIFECYCLE_REPO to a clone of wellmanifest/twin-lifecycle")
class PinnedStandardTests(unittest.TestCase):
    def setUp(self):
        sources = {source["id"]: source for source in load(OFFER)["contractSources"]}
        self.source = sources["twin-lifecycle-standard"]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        archive = subprocess.run(["git", "-C", STANDARD, "archive", self.source["revision"]], check=True, capture_output=True)
        subprocess.run(["tar", "-x", "-C", str(self.root)], input=archive.stdout, check=True)

    def test_pins_match_the_standard(self):
        artifact = (self.root / self.source["artifact"]).read_bytes()
        self.assertEqual(self.source["digest"], "sha256:" + hashlib.sha256(artifact).hexdigest())
        for profile, name in BLUEPRINTS.items():
            blueprint = load(self.root / "standard" / name)
            canonical = json.dumps(blueprint, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            self.assertEqual(load(profile)["lifecycle"]["blueprintRef"], {
                "blueprintId": blueprint["blueprintId"],
                "version": blueprint["version"],
                "definitionUri": blueprint["definitionUri"],
                "definitionDigest": "sha256:" + hashlib.sha256(canonical).hexdigest(),
                "immutable": True,
            })

    def test_the_standard_checks_stages_evidence_roles_and_scope_changes(self):
        for command in (["standard/conformance.py", "--all"], ["standard/test_offer_delivery.py"]):
            result = subprocess.run([sys.executable, "-B", *command], cwd=self.root, capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
