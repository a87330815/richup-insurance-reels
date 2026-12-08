import unittest
from contentagent.numbers import comma, speech, display_script


class NumberRuleTest(unittest.TestCase):
    def test_comma(self):
        self.assertEqual(comma("1억7660만원, 6억6040만원"), "1억 7,660만원, 6억 6,040만원")
        self.assertEqual(comma("설계사 6000명"), "설계사 6,000명")
        self.assertEqual(comma("2000명, 1500건"), "2,000명, 1,500건")
        for keep in ("2026년 12월", "[2026 GA 경영전략]", "1200%룰", "2026.12.02", "010-1234-5678", "#설계사2026",
                     "https://n.news.naver.com/article/0012345678"):
            self.assertEqual(comma(keep), keep)

    def test_display_script_keeps_urls(self):
        s = display_script({"title": "과태료 6억6040만원", "sources": [{"url": "https://x.kr/12345"}]})
        self.assertEqual(s["title"], "과태료 6억 6,040만원")
        self.assertEqual(s["sources"][0]["url"], "https://x.kr/12345")

    def test_speech(self):
        cases = {"1억 7,660만원": "일억 칠천육백육십만 원", "6억6040만원": "육억 육천사십만 원",
                 "과태료 5천만원": "과태료 오천만 원", "83건": "팔십삼 건", "14명": "열네 명",
                 "6,000명": "육천 명", "1200%룰": "천이백 퍼센트 룰", "6월": "유월", "1만원": "만 원"}
        for src, want in cases.items():
            self.assertEqual(speech(src), want, src)


if __name__ == "__main__":
    unittest.main()
