import unittest

from app.message_templates import personalize_message


class MessagePersonalizationTests(unittest.TestCase):
    def test_replaces_recipient_name_token(self):
        self.assertEqual(
            personalize_message("سلام {name}، سفارش شما آماده است.", "علی رضایی"),
            "سلام علی رضایی، سفارش شما آماده است.",
        )

    def test_missing_name_replaces_token_with_empty_text(self):
        self.assertEqual(personalize_message("سلام {name}!", ""), "سلام !")

    def test_message_without_token_is_unchanged(self):
        self.assertEqual(personalize_message("سلام، روز بخیر.", "علی"), "سلام، روز بخیر.")


if __name__ == "__main__":
    unittest.main()
