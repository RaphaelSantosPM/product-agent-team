import unittest

from product_team import queues


class Queues(unittest.TestCase):
    def test_a_question_waits_with_its_assumption_and_is_not_asked_twice(self):
        q = queues.empty()
        first = queues.add_question(q, "Which language?", "English.", "the designer in S1")
        again = queues.add_question(q, "which language? ", "English.", "the builder in S2")
        self.assertIs(first, again)
        self.assertEqual(queues.count_waiting(q), 1)

    def test_the_pm_agent_is_told_of_a_reply_once(self):
        q = queues.empty()
        queues.add_question(q, "Which language?", "English.", "the designer in S1")
        queues.add_outbox(q, "Push the branch.", "To share it.", "the builder in S2")
        queues.add_comment(q, "Keep it small.")
        self.assertTrue(queues.has_news(q))
        self.assertEqual(queues.news_for_pm(q), ["The user said: Keep it small."])
        queues.reply(q, "q1", "answered", "Portuguese.")
        queues.reply(q, "O1", "denied", "Not yet.")
        news = queues.news_for_pm(q)
        self.assertEqual(len(news), 2)
        self.assertIn("Portuguese.", news[0])
        self.assertIn("denied O1", news[1])
        self.assertEqual(queues.news_for_pm(q), [])
        self.assertFalse(queues.has_news(q))
        self.assertEqual(queues.count_waiting(q), 0)

    def test_a_waiver_is_in_effect_until_the_user_objects(self):
        q = queues.empty()
        queues.add_waiver(q, "B1", "check-command", "Outside the brief.")
        self.assertEqual(queues.waiting(q)["waivers"][0]["state"], "in effect")
        queues.reply(q, "W1", "denied", "It is in the brief.")
        self.assertIn("the waiver of check-command on B1", queues.news_for_pm(q)[0])

    def test_what_the_user_said_from_a_command_is_applied_in_order(self):
        q = queues.empty()
        queues.add_question(q, "Which language?", "English.", "the designer in S1")
        queues.add_outbox(q, "Push the branch.", "To share it.", "the builder in S2", "git push origin main", "Delete the branch.")
        queues.apply_replies(q, [{"id": "Q1", "state": "answered", "text": "Portuguese."}, {"comment": "Keep it short."},
                                 {"id": "O1", "state": "failed", "text": "The command `git push origin main` ended with code 128."},
                                 {"id": "Z9", "state": "approved"}])
        self.assertEqual(queues.news_for_pm(q), [
            "The user answered Q1 (Which language?): Portuguese.",
            "The user approved O1 (Push the branch.), but carrying it out failed. The command `git push origin main` ended with code 128.",
            "The user said: Keep it short."])
        self.assertEqual(queues.count_waiting(q), 0, "an item that was tried no longer waits; the PM agent decides what follows")
        self.assertEqual(queues.news_for_pm(q), [], "told once")

    def test_an_unknown_id_is_refused(self):
        self.assertIsNone(queues.reply(queues.empty(), "Q9", "answered", "x"))


if __name__ == "__main__":
    unittest.main()
