import unittest

from app.search.clarification import extend_clarification_context


class TestClarificationContext(unittest.TestCase):
    def test_first_answer_keeps_original_query(self):
        previous = {
            "query": "show records for Ahmed Ali",
            "response": {"action": "clarify"},
        }

        context, combined = extend_clarification_context(previous, "advocate")

        self.assertEqual(context["original_query"], "show records for Ahmed Ali")
        self.assertEqual(context["answers"], ["advocate"])
        self.assertEqual(combined, "advocate")

    def test_second_answer_preserves_first_query_and_prior_answer(self):
        previous = {
            "query": "advocate",
            "response": {
                "action": "clarify",
                "clarification_context": {
                    "original_query": "show records for Ahmed Ali",
                    "answers": ["advocate"],
                },
            },
        }

        context, combined = extend_clarification_context(
            previous,
            "only pending cases from this year",
        )

        self.assertEqual(context["original_query"], "show records for Ahmed Ali")
        self.assertEqual(
            context["answers"],
            ["advocate", "only pending cases from this year"],
        )
        self.assertEqual(
            combined,
            "advocate\nonly pending cases from this year",
        )

    def test_rejects_non_clarification_turn(self):
        with self.assertRaisesRegex(ValueError, "not awaiting clarification"):
            extend_clarification_context(
                {"query": "hello", "response": {"action": "search"}},
                "advocate",
            )

    def test_rejects_empty_answer(self):
        with self.assertRaisesRegex(ValueError, "cannot be empty"):
            extend_clarification_context(
                {"query": "show records", "response": {"action": "clarify"}},
                "   ",
            )


if __name__ == "__main__":
    unittest.main()
