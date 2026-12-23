import unittest

from part_b import recommendation_letters as letters
from audit_plan import make_plan


class RecommendationTests(unittest.TestCase):
    def test_quantities_and_policy(self):
        cases = [
            ("Three letters of recommendation are required; at least two academic letters preferred.", 3, "required", "exact"),
            ("Two (2) letters of recommendation are required.", 2, "required", "exact"),
            ("Letters of Recommendation: 3 Required", 3, "required", "exact"),
            ("Two to three letters of recommendation are required.", 2, "required", "range"),
            ("Up to three letters of recommendation may be submitted.", None, None, "maximum"),
            ("Letter of Recommendation (Optional)", None, "optional", None),
        ]
        for quote, count, policy, kind in cases:
            with self.subTest(quote=quote):
                parsed = letters.inspect_clause(quote, "推荐信")
                self.assertEqual((parsed["count"],parsed["policy"],parsed["count_kind"]),(count,policy,kind))
        self.assertIsNone(letters.inspect_clause("GRE scores are not required.", "推荐信"))

    def test_conflicting_counts_and_optional_materials(self):
        base = dict(name="推荐信",policy="required",applicable=True,url="https://example.edu/apply",quote="Three letters of recommendation",count=3)
        self.assertTrue(letters.resolve([base,dict(base,count=2)])["conflict"])
        target = dict(program_id="test",term="2027 Fall",name="Test")
        optional = dict(base,policy="optional",count=None)
        self.assertFalse(make_plan({"target":target,"requirements":{"materials":[optional],"deadlines":[]}})["tasks"])

    def test_catalogue_uses_exact_degree_portal_and_ignores_subset_counts(self):
        from part_a.retrieval import get_program
        program=get_program("gatech_ece_ms_fall_2027")
        result=letters.resolve(letters.catalogue_rules(program,"2027 Fall"))
        self.assertEqual(result["count"],3)
        self.assertFalse(result["conflict"])
        self.assertFalse(letters.scope_allows(program,"https://ece.gatech.edu/academics/joint-bs-ms"))


if __name__ == '__main__':
    unittest.main()
