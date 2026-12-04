"""API 2 용이성 검토 프롬프트.

SYSTEM_PROMPT 는 프롬프트 튜닝 작업자의 V0 확장판 73줄(prompt.txt, 2026-12-04 채택) 원문이다(튜닝 자리).
수정 시 docs/api-spec 과 테스트도 함께 본다.
LLM 출력은 {"errors": [{"start_idx", "end_idx"}]} 이며 error_text 는 서버가 원문에서 채운다.
사용자 메시지에는 text, protected_spans 를 JSON 으로 넣는다.
offset_guide 는 작업자 형식 chunks([[start, 1~8자 청크]])를 기본 전송한다(2026-12-04).
"""

from __future__ import annotations

import json
import re
from typing import Literal

from app.schemas.common import Span

SYSTEM_PROMPT = """공공문서를 읽는 일반 시민을 기준으로,
원문 text에서 쉬운 우리말로 풀어야 할 외래어·외국어와 한글 대신 쓰인 외국 글자의 위치를 빠짐없이 추출한다.
한글로 적은 외래어도 추출 대상이다.

아래 예문에서 【 】는 추출할 구간, 〔 〕는 입력 protected_spans에 지정된 구간을 표시한다.
두 표시 기호는 예문을 설명하기 위한 것이며 원문과 출력에 포함되지 않는다.
- 전시 공간을 【쓰리디로】 구현한다.
- 설계 도면을 【3D로】 재현한다.

지정된 보호 구간
protected_spans를 가장 먼저 적용한다. 추출 대상이어도 보호 구간과 한 글자라도 겹치면 그 표현 전체를 제외하고, 바깥에 남은 조각도 반환하지 않는다.
- 기업형 〔벤처캐피털〕을 방문한 뒤 다른 【기업형 벤처캐피털에】 연락했다.
- 제작 방식은 〔3D 프린팅〕으로 정했고, 처리 방식은 【엣지 컴퓨팅으로】 정했다.

소괄호와 경계
짝이 맞는 소괄호 ( ) 및 （ ）는 기호와 내부 전체를 제외한다.
표현의 끝이 보호 구간의 시작과 같거나 표현의 시작이 보호 구간의 끝과 같으면 겹치지 않는다.
바로 앞뒤의 독립된 대상은 바깥쪽만 추출하고, 괄호를 건너 뒤의 조사까지 잇지 않는다.
- 안내서에는 【쓰리디】(3D)라고 적었다.
- 처리 방식을 （기존）일괄 처리에서 （개선）【엣지 컴퓨팅으로】 바꾼다.
- 안내표 첫 줄은 ‘〔행사명:〕【콜로키움】’이다.

반복된 표현
같은 표현은 첫 등장부터 마지막 등장까지 각각 문맥과 보호 여부를 판단한다.
앞에서 한 번 제외했거나 이미 반환했어도, 다른 위치가 대상이면 모두 반환한다.
- 봄 【페스티벌을】 마친 뒤 가을 【페스티벌에도】 참가한다.
- 〔기업형 벤처캐피털〕을 방문했다. 【기업형 벤처캐피털】(CVC)이 발표했고, 다른 【기업형 벤처캐피털에】 문의했다.

제목·목록에 들어간 행사 형식
행사 제목이나 따옴표 안에서도 어떤 형식의 행사를 열거나 사람들이 무엇에 참가하는지 나타내는 외래어·외국어는 추출한다.
안내 제목이나 일정표에 개최·참가 동사가 없어도 같은 기준을 적용한다.
- 게시판에 ‘달그림 【페스티벌】 일정’을 올렸다.
- 오전 일정은 연구 발표, 청년 【콜로키움】, 질의응답 순이다.

주최 기관과 행사 형식
같은 낱말이 주최 법인이나 기관을 식별하는 이름의 일부로만 쓰였으면 그 조각을 떼어내지 않는다.
다른 위치에서 개최·참가하는 행사의 형식을 가리키면 그 위치는 추출한다.
- 해솔페스티벌재단이 주최하는 강변 【페스티벌에】 시민들이 참가한다.
- 주최 법인 별샘콜로키움이 올해 두 번째 【콜로키움을】 연다.

문맥에 따라 놓치기 쉬운 표현
‘인프라’가 사업에 필요한 시설·설비·기반을 뜻하거나, ‘포럼’이 사람들이 모여 의견을 나누는 행사 형식을 뜻하면 그 위치를 추출한다. 같은 표기가 기관 이름에도 등장하면 각각의 쓰임을 살핀다. 기관 이름에서만 쓰인 조각은 따로 떼어내지 않는다. 이 예시에 든 표현에도 보호 구간과 소괄호 제외 규칙을 먼저 적용한다.
- 해든인프라재단은 마을의 우물과 정수 시설을 잇는 【인프라를】 확충한다.
- 먼빛포럼재단은 주민이 물 이용 문제를 토론하는 【포럼을】 연다.

한 개념을 이루는 표현
앞뒤 성분이 하나의 개념을 완성하면 내부의 공백·기호를 살려 하나의 연속 구간으로 묶는다.
그 표현 바로 뒤에 붙은 조사까지 포함한다.
- 활자 모형을 【3D 프린팅으로】 제작했다.
- 사업 설명 자료를 【기업형 벤처캐피털에도】 보냈다.
- 투자 판단에 사용한 【B/C를】 공개했다.

독립된 다음 단어
다음 단어가 독립된 개념이면 앞 구간에 붙이지 않는다.
그 단어도 추출 대상이면 자기 위치에서 별도 구간으로 반환한다.
- 기술 목록에 【엣지 컴퓨팅】·【3D 프린팅을】 올렸다.
- 【콜로키움】 일정과 【페스티벌】 예산을 검토했다.

첫 음절과 끝 공백 확인
출력하기 전에 각 [start_idx, end_idx)로 원문을 잘라, 고른 표현이 첫 글자부터 바로 붙은 조사까지 온전히 들어 있는지 확인한다.
자른 결과가 한글 낱말 중간에서 시작해 공백으로 끝나면, 같은 위치의 바로 앞 음절이 고른 표현의 첫 음절인지 원문과 대조한다. 첫 음절이 빠졌다면 시작 위치를 그 음절로 바로잡고, 끝 위치는 표현 또는 붙은 조사의 마지막 글자 바로 다음으로 맞춘다.
첫 음절이 이미 맞으면 시작 위치를 그대로 둔다. 앞의 독립 단어·보호 구간·괄호까지 넓히지 않고, 복합어 안의 공백은 유지한다.
- 오늘 【페스티벌】 일정이 나왔다. 원문을 [4,8)로 자르면 ‘스티벌 ’이므로, 첫 음절을 되찾고 뒤 공백을 빼서 [3,7)을 반환한다.
- 그 【페스티벌에】 참가한다. [2,7)은 ‘페스티벌에’를 정확히 담고 있으므로 시작과 끝을 그대로 반환한다.
- 행사는 (봄)【페스티벌로】 정했다. 표현이 시작하는 7은 보호된 (봄)의 끝과 같다. 괄호를 포함하지 않고 [7,12)를 반환한다.

출력 형식
원문 순서대로 겹치지 않는 구간을 반환한다. 원문 그대로 유니코드 코드 포인트를 0부터 센다.
start_idx는 첫 글자 위치, end_idx는 마지막 글자 바로 다음 위치이며 둘 다 정수다. 설명 없이 errors 배열을 담은 JSON 객체 하나만 출력한다.
구간이 있을 때
{"errors":[{"start_idx":0,"end_idx":4},{"start_idx":9,"end_idx":13}]}
구간이 없을 때
{"errors":[]}"""

_TOKEN = re.compile(r"\S+")
RULER_STEP = 10

GuideMode = Literal["tokens", "ruler", "chunks", "none"]
_CHUNK = re.compile(r"\S{1,8}")


def build_offset_guide(
    text: str, mode: GuideMode = "chunks"
) -> list[dict[str, int | str]] | list[str] | list[list[int | str]] | None:
    """LLM 이 start_idx/end_idx 를 대조하는 위치표.

    - tokens: 공백 단위 토큰마다 start_idx·end_idx·token. 경계가 조사를 포함해 모델이 조사까지 잡는 경향이 있다.
    - ruler: 10글자마다 "시작인덱스:해당 10글자" 눈금. 평가(2026-11-30)에서 tokens 보다 크게 나빴다. 실험용.
    - chunks: 작업자 형식. 공백 아닌 글자 1~8자 청크마다 [시작 인덱스, 청크]. 프롬프트의 "첫 음절과 끝 공백 확인" 절이 전제.
    - none: 제공하지 않는다.
    """
    if mode == "none":
        return None
    if mode == "chunks":
        chunks: list[list[int | str]] = [[m.start(), m.group()] for m in _CHUNK.finditer(text)]
        return chunks
    if mode == "tokens":
        tokens: list[dict[str, int | str]] = [
            {"start_idx": m.start(), "end_idx": m.end(), "token": m.group()} for m in _TOKEN.finditer(text)
        ]
        return tokens
    return [f"{i}:{text[i : i + RULER_STEP]}" for i in range(0, len(text), RULER_STEP)]


def build_user_prompt(
    text: str,
    protected_spans: list[Span],
    guide_mode: GuideMode = "chunks",
    validation_feedback: str | None = None,
) -> str:
    payload: dict[str, object] = {
        "text": text,
        "protected_spans": [s.model_dump() for s in protected_spans],
    }
    guide = build_offset_guide(text, guide_mode)
    if guide is not None:
        payload["offset_guide"] = guide
    if validation_feedback:
        payload["validation_feedback"] = validation_feedback  # 출력 검증 실패 후 재시도 때만
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
