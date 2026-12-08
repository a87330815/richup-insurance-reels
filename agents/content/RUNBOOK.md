# 콘텐츠 에이전트 업무지침서 (모든 계정 공통)

예약 작업이 `ACCOUNT=<계정id>` 를 주고 이 문서를 읽게 합니다. 계정마다 다른 것은 **전부** `accounts/<계정id>.json` 에 있습니다.
이 문서와 엔진 코드(`contentagent/`)는 계정이 늘어도 고치지 않습니다. 사람 확인 없이 끝까지 진행하고, 막히면 업무일지에 이유를 남깁니다.

## 0. 준비
- 저장소 최상위에서 `pip install pillow` (ffmpeg 이 있으면 릴스 MP4까지 만듭니다).
- `python3 -m contentagent --account $ACCOUNT plan` 을 실행해 오늘(KST) 시리즈, 주제 후보, 출처 우선순위, 납품 폴더 id 를 확인합니다.
  "쉬는 날"이면 업무일지에 `휴무`만 남기고 끝냅니다.
- 계정 파일의 `writing_rules`, `rule_presets`, `banned_names`, `status` 를 읽습니다. `status` 가 `draft_only` 면 게시하지 않습니다. `auto_publish` 면 이 단계(제작·납품)는 그대로 하고, 게시는 `contentagent_publish.yml` 이 `schedule.post_times_kst` 에 contentagent-out 의 오늘 폴더를 올립니다.
  `approval_required`(richup, 2026-12-04~)면 제작·납품까지만 하고 **아무것도 올리지 않습니다.** 6-1 대로 승인 요청을 남기고, 승인받은 폴더만 사람이 수동 실행으로 게시합니다.

## 1. 이미 만든 소재 확인 (중복 금지, 지점장 지시 2026-12-05)
`python3 -m contentagent --account $ACCOUNT made` 로 이미 만든 소재 목록(contentagent-out 결과폴더 + 계정 `history_dirs`)을 봅니다.
**게시 여부와 상관없이 이미 만든 사안은 다시 만들지 않습니다.** `topics` 가 같은 사안 후보를 '이미 만든 소재'로 자동 탈락시키고,
`check`·`render` 도 같은 사안 대본을 `[수정필요]` 로 막습니다(근거 기사 주소가 같거나 제목의 고유 낱말 3개 이상 겹침).
대본 `topic_review.headline` 에 근거 기사 제목을 꼭 적습니다(다음 중복 판단에 쓰임).

## 2. 주제 고르기 — 주제 검수 통과한 것만
1. 주제 검수 실행(Actions, 네이버 뉴스 API 는 Secrets 가 있는 러너에서만 됨):
   `python3 -m contentagent --account $ACCOUNT remote-topics YYYY-MM-DD_topics` 출력 그대로 `contentagent_render.yml` 실행 →
   `python3 -m contentagent --account $ACCOUNT fetch contentagent/out/$ACCOUNT/YYYY-MM-DD_topics --wait 300` →
   `topics.md` 를 읽습니다. (이미 news.json 이 있으면 `python3 -m contentagent --account $ACCOUNT topics <news.json>` 로 바로 검수)
2. `topics.md` 의 **통과** 목록에서만 고릅니다. 갈래는 다섯 가지:
   - **뉴스형**: 14일 이내 소식, 설계사 실무가 바뀌는 것(수수료·제재·판매중지·법규·GA 업계). 오늘 시리즈와 맞는 것을 우선.
   - **이슈성 정보형**: topic_pool 정보 주제 중 최근 통과 뉴스와 연결된 것만. 연결 없는 정보 주제는 교과서 일반론이라 탈락.
   - **AI 활용형**: 30일 이내 기사 근거, 설계사 업무(보장분석·상담·TA·고객관리·콘텐츠)에 바로 쓰는 구체적 방법. AI 시대·전망 같은 일반론 탈락.
   - **영업 노하우형**: WebSearch 로 찾은 **60일 이내** 자료(기사·협회·연수원 자료)를 근거로. 머릿속 일반론 금지. 60일 넘은 자료뿐이면 탈락.
   - **지점 AI 사례형**: 계정 파일 `branch_ai_practices` 에 있는, 지점이 실제로 운영 중인 것만. 흐름은
     "우리 지점은 AI로 이걸 이렇게 한다 → 혼자서는 어렵다 → 합류하면 같이 쓴다". 수익·성과 약속 금지. 최근 14일에 다룬 사례는 피함.
3. 고른 소재의 검수 기록을 대본 `script.json` 의 `topic_review` 에 넣습니다(갈래·id·발표일·통과 사유, 정보형은 linked_news,
   노하우형은 references[{name,date,url}], 지점 사례형은 practice). 계정 `topic_review.required` 가 true 면 이 기록이 없거나
   기준(날짜)을 넘으면 render 가 `[수정필요]` 로 막습니다.
4. **통과 소재가 하나도 없으면 억지로 만들지 않습니다.** 업무일지와 끝 보고에 `소재 없음: topics.md 탈락 사유 요약` 을 남기고 끝냅니다.
WebSearch 는 `sources_priority` 순서로 사실 확인에 씁니다. 언론 기사는 사실 확인용이며 출처에는 원 자료 기관을 적습니다.

## 3. 사실 메모
고른 자료를 WebFetch(없으면 web-fetch 에이전트)로 읽고 `contentagent/out/$ACCOUNT/YYYY-MM-DD_주제/facts.txt` 에
숫자·사실·출처(기관, 날짜, 주소)만 적습니다. 공공누리 유형을 알면 적습니다. 예: `agents/content/examples/richup/facts.txt`

## 4. 대본
`python3 -m contentagent --account $ACCOUNT prompt "주제" <facts.txt>` 가 출력하는 지시문(계정 규칙 포함)과 JSON 형식 그대로,
**직접** 같은 폴더에 `script.json` 을 씁니다(API 호출 없음). 예: `agents/content/examples/richup/script.json`

## 4-1. 숫자 표기 (지점장 지시 2026-12-07, 엔진이 자동 처리)
- 화면 글자·캡션: 천 단위 쉼표(1억 7,660만원, 6,000명). 연도·날짜·URL·1200%룰은 그대로.
- 음성: 숫자를 한글 읽기로 바꿔 TTS 에 넘김(일억 칠천육백육십만 원, 열네 명). contentagent/numbers.py.
- 대본에는 숫자를 평소대로 쓰면 됩니다. 음성 미리듣기에서 어색하게 읽히는 숫자가 있으면 numbers.py 규칙을 고칩니다.

## 5. 검수·제작
`python3 -m contentagent --account $ACCOUNT render <폴더>/script.json`
- `[수정필요]` 가 나오면 고쳐서 다시 실행합니다. 세 번 고쳐도 안 되면 주제를 바꿉니다.
- `[확인]` 은 만들되 업무일지에 그대로 옮겨 적습니다.
- `cards/01.png` 와 마지막 카드를 열어 글자 깨짐·잘림을 눈으로 확인합니다.
- 여기서 나온 릴스는 **무음·단색 배경 예비본**입니다(클라우드는 TTS·사진 서버가 막혀 있음).

## 5-1. 사진 + 음성 릴스 (GitHub Actions)
배경 사진(네이버 이미지 검색 → Unsplash → Openverse)과 TTS 음성(ElevenLabs, 실패 시 edge-tts)은 저장소 Secrets 를 쓰는 Actions 에서 만듭니다.
1. `python3 -m contentagent --account $ACCOUNT remote <폴더>/script.json` → 출력된 JSON 그대로
   GitHub 도구 `actions_run_trigger`(method `run_workflow`, owner `a87330815`, repo `richup-insurance-reels`,
   workflow_id `contentagent_render.yml`, ref `main`, inputs 는 출력의 inputs)로 실행합니다.
2. `python3 -m contentagent --account $ACCOUNT fetch <폴더> --wait 540` (Bash timeout 600000 으로, 보통 3~5분).
   결과가 아직 없다고 나오면 한 번 더 실행합니다(합계 최대 약 18분). 같은 폴더 이름을 다시 렌더할 때는
   이전 결과가 먼저 보일 수 있으니 status.json 의 run_id 가 바뀌었는지 확인합니다.
   성공하면 `cards/`, `reel.mp4`, `caption.txt` 가 사진·음성 들어간 본으로 바뀝니다.
3. 실패하거나 15분 안에 안 오면 5번의 예비본을 납품하고, 업무일지에 `음성 실패: <status.json 의 notes>` 를 적습니다.
사진은 대본의 `photo_kr`(한국어, 네이버)을 먼저 쓰고, 못 받으면 `photo`(영문)·계정 파일 `photo_fallback` 순서입니다. `photo_kr` 이 없으면 카드 제목으로 네이버를 검색합니다. 보험사 이름·로고가 보이는 결과는 자동으로 뺍니다. 사진 출처는 `photos/credits.json`.

## 6. 납품
`delivery.drive_folder_id` 아래 `YYYY-MM-DD_주제` 폴더를 만들고 `reel.mp4`, `caption.txt`, `script.json`, `cards/*.png` 를 올립니다
(create_file, base64Content 에 `sha256:<해시>:<절대경로>` 파일 참조). 드라이브 도구가 없으면 `/mnt/project-files/<브랜드>-카드뉴스/` 에 복사합니다.

## 6-1. 게시 승인 요청 (status = approval_required)
게시하지 않습니다. 드라이브 납품 폴더 주소와 `reel.mp4`·`caption.txt` 를 업무일지·끝 보고에 `승인 대기` 로 적습니다
(`/mnt/project-files/리치업지점-미리보기/YYYY-MM-DD_주제/` 에도 복사). 지점장이 승인하면 `contentagent_publish.yml` 을
`folder=<그 폴더>`, `publish=true` 로 수동 실행해 올립니다. 승인 전에는 어떤 것도 인스타에 올리지 않습니다.

## 7. 업무일지
`delivery.log_folder_id` 에 `YYYY-MM-DD <브랜드>` 텍스트 파일: 시리즈, 주제, 출처, 주제 검수(갈래·통과 사유), 검수 결과([확인] 항목 포함), 드라이브 폴더 주소, 막힌 점.
경영실장 에이전트가 이 일지를 읽어 대표 브리핑에 올립니다.

## 8. 끝 보고
한 줄: `<브랜드> | 시리즈 | 주제 | 드라이브 폴더 주소`. 실패하면 어느 단계에서 왜 막혔는지.

## 9. 주말분 미리 만들기 (금요일, 계정 schedule 이 매일 게시일 때)
예약 작업은 평일에만 돕니다. 계정 `schedule.post_times_kst` 가 있고 `status` 가 `auto_publish` 또는 `approval_required` 인 계정은
**금요일 실행에서 토·일 분까지 3개**를 만듭니다. 토·일 분은 `python3 -m contentagent --account $ACCOUNT plan --date YYYY-MM-DD`
로 그날 시리즈·형식을 보고, 1~5단계와 5-1 을 그날 날짜 폴더(`YYYY-MM-DD_주제`)로 그대로 반복합니다.
게시는 `contentagent_publish.yml` 이 날짜 폴더를 골라 그날 19:00 에 올립니다. 드라이브 납품·업무일지에도 세 건을 적습니다.

## 금지 (모든 계정)
- 메모에 없는 숫자, 기사 문장 그대로 옮기기, 출처 사진·그래픽 사용.
- 인스타·페이스북·유튜브·틱톡에 직접 게시(`status` 가 `auto_post` 가 되기 전까지). 이 저장소의 기존 게시 워크플로 실행.
- 저장소 main 에 결과물 커밋(드라이브로만 납품). Actions 가 쓰는 `contentagent-out` 브랜치는 예외. 다른 계정의 저장소·토큰 사용.
