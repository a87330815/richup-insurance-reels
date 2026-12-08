import unittest
from datetime import datetime, timedelta

from contentagent import accounts, compliance, topics

NOW = datetime(2026, 12, 4, 9, tzinfo=accounts.KST)


def art(title, days_ago=1, desc=""):
    d = NOW - timedelta(days=days_ago)
    return {"date": d.strftime("%Y-%m-%d %H:%M"), "title": title, "desc": desc, "url": "https://example.com/" + title[:5]}


class TopicReviewTest(unittest.TestCase):
    def setUp(self):
        self.cfg = accounts.load("richup")

    def one(self, *arts):
        return topics.score_cluster(list(arts), self.cfg, NOW)

    def test_sanction_news_passes(self):
        r = self.one(art("금감원, 대형 GA 부당 승환계약 적발…과태료 부과", 2, "설계사 수십 명 제재"))
        self.assertTrue(r["passed"], r)
        self.assertIn("제재·처분", r["categories"])

    def test_old_news_rejected(self):
        r = self.one(art("금감원, GA 설계사 부당 승환계약 제재", 40))
        self.assertFalse(r["passed"])
        self.assertTrue(any("오래된" in x for x in r["rejects"]))

    def test_consumer_topic_rejected(self):
        r = self.one(art("실손보험 청구 방법 총정리, 보험금 제대로 받는 꿀팁", 1))
        self.assertFalse(r["passed"])
        self.assertTrue(any("소비자용" in x for x in r["rejects"]))

    def test_csr_rejected(self):
        r = self.one(art("○○생명 설계사 연말 김장 나눔 봉사", 1))
        self.assertFalse(r["passed"])

    def test_irrelevant_consumer_news_low_impact(self):
        r = self.one(art("보험사 3분기 순이익 증가", 1))
        self.assertFalse(r["passed"])

    def test_ai_concrete_passes_vague_fails(self):
        ok = self.one(art("GA 설계사들, 챗GPT로 보장분석 리포트 만든다", 5))
        self.assertTrue(ok["passed"], ok)
        self.assertEqual(ok["type"], "AI 활용형")
        bad = self.one(art("AI 시대, 보험설계사 일자리 사라질까", 5))
        self.assertFalse(bad["passed"])

    def test_buzz_cluster(self):
        arts = [art(f"보험 판매수수료 1200%룰 GA 확대 적용 {i}", 2) for i in range(6)]
        groups = topics.cluster(arts)
        self.assertEqual(len(groups), 1)
        r = topics.score_cluster(groups[0], self.cfg, NOW)
        self.assertTrue(any("화제성" in x for x in r["reasons"]))

    def test_pool_needs_recent_issue(self):
        rv = topics.review({"items": [art("1200%룰 GA 확대…설계사 수수료 분급 본격화", 1)]}, self.cfg, NOW)
        linked = [p for p in rv["pool"] if p["passed"]]
        self.assertTrue(any("1200%룰" in p["topic"] for p in linked))
        self.assertTrue(any(not p["passed"] for p in rv["pool"]))  # 연결 없는 정보 주제는 탈락

    def test_no_pass_reports(self):
        rv = topics.review({"items": [art("보험 용어 정리: 해지환급금이란?", 1)]}, self.cfg, NOW)
        self.assertEqual(rv["passed_news"], 0)
        self.assertIn("억지로 만들지", topics.to_markdown(rv))


class TopicGateTest(unittest.TestCase):
    def setUp(self):
        self.cfg = accounts.load("richup")

    def lv(self, tr):
        s = {"topic_review": tr} if tr else {}
        return [x[0] for x in topics.gate(s, self.cfg, NOW)]

    def test_missing_blocks(self):
        self.assertIn("block", self.lv(None))

    def test_news_date(self):
        self.assertNotIn("block", self.lv({"type": "뉴스형", "date": "2026-12-01", "reasons": ["x"]}))
        self.assertIn("block", self.lv({"type": "뉴스형", "date": "2026-10-01", "reasons": ["x"]}))

    def test_info_needs_link(self):
        self.assertIn("block", self.lv({"type": "이슈성 정보형", "date": "2026-12-01", "reasons": ["x"]}))

    def test_knowhow_60_days(self):
        ok = {"type": "영업 노하우형", "reasons": ["x"], "references": [{"name": "a", "date": "2026-10-20", "url": "u"}]}
        old = {"type": "영업 노하우형", "reasons": ["x"], "references": [{"name": "a", "date": "2026-09-01", "url": "u"}]}
        self.assertNotIn("block", self.lv(ok))
        self.assertIn("block", self.lv(old))

    def test_branch_ai_practice_must_be_real(self):
        name = self.cfg["branch_ai_practices"][0]["name"]
        self.assertNotIn("block", self.lv({"type": "지점 AI 사례형", "practice": name, "reasons": ["x"]}))
        self.assertIn("block", self.lv({"type": "지점 AI 사례형", "practice": "없는 업무", "reasons": ["x"]}))


if __name__ == "__main__":
    unittest.main()


class HistoryTest(unittest.TestCase):
    def setUp(self):
        from contentagent import history
        self.h = history
        self.made = [history._entry("2026-12-05_GA등록취소", {
            "title": "설계사 6천 명, 영업이 멈출 수 있습니다", "hook": "초대형 GA 등록취소 사전통지",
            "sources": [{"name": "a", "date": "2026-12-02", "url": "https://example.com/news/1"}],
            "topic_review": {"headline": "한국보험금융, 설계사 6000명 '등록취소' 위기"}})]

    def test_same_story_other_title(self):
        self.assertIsNotNone(self.h.match("6000명급 한국보험금융 등록취소 위기…판도 바뀌나", [], self.made, min_common=3))

    def test_same_url(self):
        self.assertIsNotNone(self.h.match("전혀 다른 제목", ["https://example.com/news/1"], self.made))

    def test_different_story(self):
        self.assertIsNone(self.h.match("1월 보험료 인상 앞두고 절판 영업", [], self.made, min_common=3))

    def test_review_rejects_made(self):
        rv = topics.review({"items": [art("한국보험금융 설계사 6000명 등록취소 위기, GA 재편", 1)]},
                           accounts.load("richup"), NOW, made=self.made)
        self.assertEqual(rv["passed_news"], 0)
        self.assertTrue(any("이미 만든" in x for x in rv["news"][0]["rejects"]))


class RemakeTest(unittest.TestCase):
    def test_remake_of_skips_only_named_folder(self):
        from contentagent import history
        made = [{"folder": "old", "title": "상담 DB 자동 배정", "tokens": history._tok("상담 DB 자동 배정 응답 실제"), "urls": [], "published": ""}]
        sc = {"title": "상담 DB 자동 배정", "hook": "응답 실제", "sources": [], "topic_review": {"headline": "상담 DB 자동 배정 응답 실제"}}
        self.assertTrue(history.check_script(sc, made))
        sc["topic_review"]["remake_of"] = "old"
        self.assertTrue(history.check_script(sc, made))  # 사유 없으면 막음
        sc["topic_review"]["remake_reason"] = "지점장 다시 만들기 지시"
        self.assertEqual(history.check_script(sc, made), [])


class RecruitGateTest(unittest.TestCase):
    def test_recruit_support_must_be_confirmed(self):
        from contentagent import topics
        cfg = {"promo": {"support": ["선배 현장 동행", "멘토 배정"]}}
        ok = {"topic_review": {"type": "지점 리쿠르팅형", "reasons": ["지점장 지시"], "support": ["멘토 배정"],
                               "references": [{"name": "기사", "date": "2026-04-20", "url": "https://x.kr/1"}]}}
        self.assertEqual(topics.gate(ok, cfg), [])
        bad = {"topic_review": {"type": "지점 리쿠르팅형", "reasons": ["x"], "support": ["정착지원금 지급"]}}
        self.assertTrue(any(l == "block" for l, _, _ in topics.gate(bad, cfg)))


class FollowUpDupTest(unittest.TestCase):
    """12/8 지점장 지적: 12/4 '보험광고 첫 제재'와 12/8 '유튜브 보험광고 제재'가 같은 금융위 11/30 발표인데 통과됐음."""

    def setUp(self):
        from contentagent import history
        self.h = history
        self.made = [history._entry("2026-12-04_보험광고첫제재", {
            "title": "이거 모르고 유튜브 올리면 과태료", "hook": "설계사도 과태료 대상",
            "slides": [{"head": "금소법 첫 보험광고 제재", "body": "금융위원회·금융감독원이 11월 30일 유튜브 업무광고 위반 대리점·설계사·유튜버를 제재했습니다."}],
            "caption": "금융소비자보호법 시행 이후 처음으로 보험 업무광고 제재가 나왔습니다 (금융위·금감원 11월 30일 발표).",
            "sources": [{"name": "토요경제", "date": "2026-11-30", "url": "https://example.com/a/1"}]})]
        self.cfg = accounts.load("richup")

    def test_follow_up_report_same_event(self):
        m = self.h.match("유튜브 보험 영업광고도 금소법 적용… 소비자보호 책임 확인", ["https://other.example/x"], self.made,
                         min_common=3, dates={"2026-11-30", "2026-12-07"})
        self.assertIsNotNone(m)

    def test_script_follow_up_blocked(self):
        sc = {"title": "보험 유튜브, 첫 제재 나왔습니다", "hook": "정보 영상이라도 상담 연락처를 걸면 광고입니다",
              "slides": [{"head": "금소법 첫 보험광고 제재", "body": "금융위원회가 11월 30일 유튜브 보험 광고를 한 GA를 제재했습니다."}],
              "sources": [{"name": "한국보험신문", "date": "2026-12-07", "url": "https://other.example/y"}],
              "topic_review": {"headline": "유튜브 보험 영업광고도 금소법 적용"}}
        self.assertTrue(self.h.check_script(sc, self.made, cfg=self.cfg))

    def test_issue_family(self):
        fams = self.h.families(self.cfg)
        from datetime import date
        self.assertIsNotNone(self.h.match("온라인 보험 영업 경고등···GA 내부통제 시험대", [], self.made, min_common=3,
                                          fams=fams, fam_text="온라인 보험 영업 경고등 유튜브 보험 업무광고 규정 위반",
                                          today=date(2026, 12, 8)))
        # 묶음 기간(cooldown_days)이 지나면 다시 다룰 수 있음
        self.assertIsNone(self.h.match("온라인 보험 영업 경고등···GA 내부통제 시험대", [], self.made, min_common=3,
                                       fams=fams, fam_text="온라인 보험 영업 경고등 유튜브 보험 업무광고 규정 위반",
                                       today=date(2027, 2, 1)))

    def test_unrelated_passes(self):
        self.assertIsNone(self.h.match("보험GA협회·손해사정사회, 소비자보호인증설계사 1기 70명 확정", [], self.made,
                                       min_common=3, dates={"2026-12-02"}, fams=self.h.families(self.cfg)))

    def test_dates_parse(self):
        from datetime import date
        self.assertEqual(self.h._dates("금융위 11월 30일 발표, 보도 12-07, 2026.12.01", date(2026, 12, 8)),
                         {"2026-11-30", "2026-12-07", "2026-12-01"})
