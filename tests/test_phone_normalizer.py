import unittest
from app.phone_normalizer import normalize_phone

class PhoneTests(unittest.TestCase):
    def test_local(self):
        self.assertEqual(normalize_phone("۰۹۱۲۳۴۵۶۷۸۹"), "989123456789")
    def test_country(self):
        self.assertEqual(normalize_phone("+98 912-345-6789"), "989123456789")
        self.assertEqual(normalize_phone("00989123456789"), "989123456789")
    def test_invalid(self):
        self.assertEqual(normalize_phone("12345"), "")

if __name__ == "__main__":
    unittest.main()
