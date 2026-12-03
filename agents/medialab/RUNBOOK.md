# 리치업미디어랩 업무지침서 (리치업지점 인스타 @goodrich_richup 운영팀)

지점장 지시(2026-12-02)로 만든 계정 운영팀입니다. 기획·제작·검수·게시·성과를 한 담당 에이전트가 맡고,
지점장에게는 소재 요청과 주간 보고만 올립니다. 운영 계획 문서: https://claude.ai/artifact/T9v72uaMiUgsbpGn3arhmj

| 역할 | 언제 | 무엇을 | 어떻게 |
| --- | --- | --- | --- |
| 기획 | 매주 일요일 저녁 | 다음 주 7개 편성 확인, 필요한 소재 요청 | `accounts/richup.json` 의 series_by_weekday·events·branch_news 를 보고, 모자란 소재를 "무엇을 / 언제까지 / 어느 게시물에" 형식으로 지점장에게 요청 |
| 제작 | 매일 08:17 KST | 오늘 1개 제작 | `agents/content/RUNBOOK.md` (ACCOUNT=richup). 형식은 plan 의 "게시 형식" |
| 검수 | 제작 중 | 자동 검수 | `[수정필요]` 가 남으면 그날은 게시하지 않고 보고 |
| 게시 | 매일 19:00 KST | contentagent-out 오늘 폴더 게시 | `contentagent_publish.yml` GitHub 예약 실행 18:52 KST(예비 19:33). 수동은 publish=true 로 실행 |
| 성과 | 매주 월요일 | 게시 건수, 합류·교육 문의(DM) 수, 팔로워 | 경영실장 브리핑에 포함 |

## 대상 (지점장 지시 2026-12-03)
**현직·예비 보험설계사.** 일반 소비자 대상 주제(실손 청구법, 보험 용어 풀이, 보장점검 권유)는 올리지 않습니다.

## 편성 (요약)
월 GA·보험업계 뉴스(릴스) · 화 법·규정·수수료 변경(카드뉴스) · 수 상품 개정·판매중지(릴스) ·
목 모집질서·불완전판매 제재 동향(카드뉴스) · 금 지점 소식(카드뉴스, 소재 없으면 설계사로 일한다는 것) ·
토 지점 행사·리쿠르팅(카드뉴스, 행사 없으면 영업 노하우 한 장) · 일 영업 노하우·교육(릴스)

## 지점 안내
모든 게시물 끝에 `promo`(안내 장면 + 음성 한 줄 + 캡션 블록)가 자동으로 붙습니다. 대본에 따로 넣지 않습니다.

## 지점이 보낸 사진 쓰기
1. 받은 사진을 `accounts/media/richup/<YYYY-MM-DD>_<내용>.jpg` 로 main 에 올립니다(얼굴이 나오면 본인 동의 확인).
2. 대본에서 해당 장면에 `"photo_file": "accounts/media/richup/…jpg"` (표지 `photo_file`, 마지막 `end_photo_file`).
   렌더가 검색 사진 대신 그 사진을 씁니다.

## 행사·지점 소식 등록
- 행사(설계사 대상: 교육·설명회·리쿠르팅 세미나): `events` 에 `{"name","start","end","summary","link","conditions"}`. 끝나면 `"closed": true`.
- 지점 소식: `branch_news` 에 `{"date","title","facts","photos"}`. 올리면 `"posted": "YYYY-MM-DD"`.
