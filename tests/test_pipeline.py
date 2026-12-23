import unittest
from app.pipeline import normalize
class Tests(unittest.TestCase):
    def test_valid(self):
        r=normalize(dict(linkId="1210000800",createdDate="20261209163000",speed="76.2",travelTime="14.7"))
        self.assertEqual(r[0],"1210000800")
        self.assertEqual(r[2],76.2)
        self.assertEqual(r[1].utcoffset().total_seconds(),32400)
    def test_invalid_speed(self):
        for v in ("NaN","-1","999"):
            with self.assertRaises(ValueError):
                normalize(dict(linkId="1210000800",createdDate="20261209163000",speed=v))
if __name__=="__main__":unittest.main()
