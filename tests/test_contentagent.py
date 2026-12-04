import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from contentagent import accounts, compliance, draft, presets, render

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "agents/content/examples/richup/script.json"


def sample():
    s = json.loads(SAMPLE.read_text(encoding="utf-8"))
    # 주제 검수 기록(2026-12-04~ richup 필수). 날짜는 오늘로.
    s["topic_review"] = {"type": "뉴스형", "id": "N1", "date": datetime.now(accounts.KST).strftime("%Y-%m-%d"),
                         "reasons": ["최신성 +3", "설계사 영향 +3: 제재·처분"]}
    return s


class AccountsTest(unittest.TestCase):
    def test_every_account_loads(self):
        ids = accounts.list_ids()
        self.assertIn("richup", ids)
        for a in ids:
            cfg = accounts.load(a)
            presets.collect(cfg)  # 없는 프리셋이면 실패
            self.assertTrue(cfg["delivery"].get("drive_folder_id"), a)

    def test_template_has_all_required_keys(self):
        t = json.loads((accounts.ACCOUNTS / "_template.json").read_text(encoding="utf-8"))
        for k in accounts.REQUIRED:
            self.assertIn(k, t)

    def test_plan_weekday_and_weekend(self):
        cfg = accounts.load("richup")
        wed = accounts.plan(cfg, datetime(2026, 11, 25, 9, tzinfo=accounts.KST))
        self.assertEqual(wed["series"]["name"], "상품 개정·판매중지 브리핑")
        self.assertEqual(wed["series"]["format"], "reel")
        # 토요일: 진행 중 행사가 있으면 행사 안내(카드뉴스), 없으면 보험 상식(릴스)
        sat = datetime(2026, 12, 5, 9, tzinfo=accounts.KST)
        ev = {**cfg, "events": [{"name": "신입 설명회", "start": "2026-12-01", "end": "2026-12-31"}]}
        self.assertEqual(accounts.plan(ev, sat)["series"]["name"], "지점 행사·리쿠르팅 안내")
        # 소비자 설문 행사는 닫혀 있어 영업 노하우로 대체
        self.assertEqual(accounts.plan(cfg, sat)["series"]["name"], "영업 노하우 한 장")
        no_event = {**cfg, "events": []}
        self.assertEqual(accounts.plan(no_event, sat)["series"]["format"], "reel")
        # 금요일: 지점 소식이 없으면 설계사의 하루
        fri = datetime(2026, 12, 4, 9, tzinfo=accounts.KST)
        self.assertEqual(accounts.plan({**cfg, "branch_news": []}, fri)["series"]["name"], "설계사로 일한다는 것")
        self.assertEqual(accounts.plan({**cfg, "branch_news": [{"title": "x"}]}, fri)["series"]["name"], "리치업지점 소식")
        # 쉬는 요일이 없는 계정 설정이면 None
        self.assertIsNone(accounts.plan({**cfg, "series_by_weekday": {}}, sat)["series"])


class RichupComplianceTest(unittest.TestCase):
    def setUp(self):
        self.cfg = accounts.load("richup")

    def blocked(self, **patch):
        s = sample(); s.update(patch)
        return compliance.has_block(compliance.check(s, self.cfg))

    def test_sample_passes(self):
        self.assertFalse(compliance.has_block(compliance.check(sample(), self.cfg)))

    def test_company_name_allowed(self):
        # 2026-12-04 지점장 지시: '굿리치 리치업지점' 표기 허용
        self.assertFalse(self.blocked(caption="굿리치 리치업지점이 알려드립니다"))

    def test_insurance_claims_blocked(self):
        for t in ["실손은 무조건 보장됩니다", "최저 보험료 비교", "지금 해지하고 갈아타세요",
                  "댓글로 병력 남겨주세요", "보험금 꼼수 공개"]:
            self.assertTrue(self.blocked(title=t), t)

    def test_recruiting_income_blocked(self):
        self.assertTrue(self.blocked(summary="신입도 월 500만원 보장"))

    def test_insurer_name_only_warns(self):
        res = compliance.check({**sample(), "hook": "삼성화재 약관에서도"}, self.cfg)
        self.assertFalse(compliance.has_block(res))
        self.assertTrue(any(lv == "warn" for lv, _, _ in res))


class EngineTest(unittest.TestCase):
    def test_prompt_contains_account_rules(self):
        cfg = accounts.load("richup")
        p = draft.build_prompt("1200%룰", "사실", cfg, "법·규정·수수료 변경 체크")
        self.assertIn("리치업지점", p)
        self.assertIn("굿리치", p)  # 지점 표기 규칙 문장으로 들어감
        self.assertIn("법·규정·수수료 변경 체크", p)
        self.assertIn("설계사", p)

    def test_caption_has_required_notice(self):
        cfg = accounts.load("richup")
        cap = render.caption_text(sample(), cfg)
        for phrase in cfg["required_caption"] + [cfg["disclaimer"]]:
            self.assertIn(phrase, cap)
        self.assertIn("합류 지원", cap)
        self.assertNotIn("richup-survey", cap)
        self.assertLess(len(cap), 2200)

    def test_render_cards(self):
        cfg = accounts.load("richup")
        with tempfile.TemporaryDirectory() as d:
            made = render.render(sample(), cfg, d, reel=False)
            self.assertEqual(len(list(Path(d, "cards").glob("*.png"))), len(sample()["slides"]) + 2)  # 표지 + 본문 + 지점 안내 (한 줄 정리 생략)
            self.assertTrue(any(str(m).endswith("caption.txt") for m in made))


if __name__ == "__main__":
    unittest.main()


def test_narration_and_remote_request(tmp_path):
    import base64, json as _j
    from contentagent import accounts as _a, voice as _v, remote as _r
    cfg = _a.load("richup")
    src = Path(__file__).resolve().parents[1] / "agents/content/examples/richup/script.json"
    script = _j.loads(src.read_text(encoding="utf-8"))
    lines = _v.narration(script, cfg)
    assert len(lines) == len(script["slides"]) + 2  # 표지 + 본문 + 지점 안내 (한 줄 정리 생략)
    assert "리치업지점" in lines[-1]
    d = tmp_path / "2026-11-25_테스트"; d.mkdir()
    (d / "script.json").write_bytes(src.read_bytes())
    req = _j.loads(_r.request("richup", d / "script.json"))
    assert req["inputs"]["folder"] == "2026-11-25_테스트"
    assert _j.loads(base64.b64decode(req["inputs"]["script_b64"]))["title"] == script["title"]
