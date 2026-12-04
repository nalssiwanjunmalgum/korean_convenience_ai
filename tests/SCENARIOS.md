# 테스트 시나리오 인덱스

용이성 검토 API(`POST /api/v1/ease/reviews`)의 시나리오를 구간별로 정리한다. 각 행은 테스트 함수와 1:1로 대응하며,
새 시나리오를 추가하면 여기와 테스트를 함께 고친다. 결정 근거는 `docs/decisions/open-questions.md` 결정 기록.

상태: ✅ 테스트 있음, 📋 결정됨(테스트로 고정), — 해당 없음

## 0. 인증 (D1) — `test_ease_reviews.py`

| ID | 시나리오 | 기대 | 테스트 |
|---|---|---|---|
| A-1 | Authorization 헤더 없음 | 401 | `test_missing_authorization_header` |
| A-2 | scheme 없음, Basic, 토큰 없음, 불일치, 공백 포함, 빈 값 | 401 | `test_invalid_or_wrong_bearer_token` |
| A-3 | 레거시 X-API-Key | 401 | `test_legacy_x_api_key_header_is_not_accepted` |
| A-4 | Bearer 대소문자 | 200 | `test_bearer_scheme_is_case_insensitive` |
| A-5 | scope 에 ease 없음 | 403 | `test_key_without_scope_is_forbidden` |
| A-6 | scope 미지정 키 | 200 | `test_key_without_scope_restriction_allows_all` |
| A-7 | 인증이 본문 검증보다 먼저 | 401 | `test_auth_checked_before_body_validation` |
| A-8 | 설정에서 키 제거(폐기) | 401 | `test_revoked_key_is_unauthorized` |

## 1. 전처리 — `test_ease_reviews.py`, `test_spans.py`

| ID | 시나리오 | 기대 | 테스트 |
|---|---|---|---|
| P1-1 | 빈 원문, 공백, 줄바꿈, 전각 공백만 (Q9) | 400 INVALID_REQUEST | `test_empty_or_whitespace_text_is_invalid_request` |
| P1-3 | text null / 숫자 / 필드 누락 / 타입 오류 / protected_spans 객체 | 400 INVALID_REQUEST | `test_invalid_request` |
| P1-6 | 모르는 필드 (Q9) | 무시, 200 | `test_unknown_fields_are_ignored` |
| P1-7 | JSON 깨짐 | 400 INVALID_REQUEST | `test_malformed_json` |
| P1-8 | 본문이 UTF-8 이 아님(cp949 등) — S3 실제 호출에서 발견 | 400 INVALID_REQUEST (프레임워크 400 을 명세 형식으로) | `test_non_utf8_body_is_invalid_request` |
| P1-9 | 없는 경로 / 허용되지 않는 메서드 | 404 / 405, 명세 형식 3필드 | `test_unknown_path_and_method_use_error_format` |
| P2-1 | 범위 밖 5종 (end>len, start==len, start>end, start==end, 완전 밖) | 400 INVALID_ERROR_RANGE | `test_protected_span_out_of_range` |
| P2-2 | end == len(text) | 200 | `test_protected_span_end_at_text_length_is_valid` |
| P2-3 | 여러 구간 중 하나만 틀림 | 400 | `test_only_one_bad_span_among_many_fails_whole_request` |
| P2-4 | 보호 구간끼리 겹침, 중복 4종 (Q9) | 400 INVALID_ERROR_RANGE | `test_overlapping_or_duplicate_protected_spans_rejected` |
| P2-4a | 맞닿음 (end == 다음 start) | 200 | `test_adjacent_protected_spans_are_allowed` |
| P2-4b | 사용자 구간이 서버 괄호 구간과 겹침 | 200 | `test_user_span_overlapping_server_parenthesis_span_is_allowed` |
| P3-1 | 문구 틀림 5종 (글자, 앞 공백, 길이, 한 칸 밀림, 대소문자) | 400 ERROR_TEXT_MISMATCH | `test_protected_span_text_mismatch` |
| P3-1a | 명세 예시에서 문구 틀림 | 400 | `test_protected_span_text_mismatch_on_spec_example` |
| P3-3 | NFD error_text (Q9 엄격) | 400 ERROR_TEXT_MISMATCH | `test_unicode_normalization_is_strict` |
| P3-3a | NFD 원문은 분해 코드 포인트 기준 | 200 | `test_nfd_text_counts_decomposed_code_points` |
| P4-1 | 괄호 짝 불일치 3종 (Q6) | 400 INVALID_REQUEST | `test_unbalanced_parentheses_rejected_before_llm` |
| P4-2 | 괄호 오류 + 보호 구간 오류 동시 | 괄호 400 먼저 | `test_unbalanced_parenthesis_reported_before_protected_span_mismatch` |
| P4-x | 괄호 짝, 중첩, 전각 단위 | — | `test_validate_parentheses_*`, `test_parenthesis_spans_*` |
| P5-1 | 정확히 한도 (D2) | 200 | `test_input_exactly_at_limit_is_accepted` |
| P5-1a | 한도+1 | 413 | `test_input_limit_exceeded` |
| P5-2 | 길이 초과 + 보호 구간 오류 | 보호 구간 400 먼저 | `test_protected_span_errors_take_priority_over_input_limit` |
| P5-3 | 코드 포인트 단위 (한글 바이트, 이모지) | 200/413 | `test_input_limit_counts_code_points_not_bytes`, `..._supplementary_plane_as_one` |
| P5-4 | 운영 기본값 20,000 | — | `test_production_default_limit_is_20000` |
| P6-2 | 괄호 구간 병합 후 LLM 전달 | 병합 목록 | `test_spec_example_round_trip`, `test_parenthesis_spans_merged_into_protected_for_llm` |
| P7-2 | offset_guide 작업자 청크 형식 기본 전송(2026-12-04), 모드별 생성은 단위 테스트 | — | `test_spec_example_round_trip`, `test_offset_guide_modes` |
| P7-4 | 전처리 실패 시 LLM 미호출 | calls == [] | 위 400/413 테스트 전부에서 단언 |

오류 우선순위(고정): 인증 → 형식 → 빈 원문 → 괄호 짝 → 보호 구간(목록 순, 범위→문구) → 구간 간 겹침 → 길이.

## 2. LLM 호출 — `test_llm_client.py` (httpx2.MockTransport 로 SDK 통과)

| ID | 시나리오 | 기대 | 테스트 |
|---|---|---|---|
| L0 | 운영 기본값 60초, 재시도 0 (D3), 모델 ID 날짜 스냅샷 (D12) | — | `test_production_defaults_are_60s_and_no_retry`, `test_production_default_model_is_dated_snapshot`, `test_client_passes_timeout_and_retries_to_sdk` |
| L1-1 | system/user 메시지, 모델 | 본문 일치 | `test_l1_request_body_has_system_and_user_messages` |
| L1-2 | 기본 json_schema strict (errors[].start_idx/end_idx 정수, additionalProperties false) | — | `test_l1_json_mode_default_is_strict_schema` |
| L1-3 | json_object / off 선택, temperature 미전송(설정 시 전송) | — | `test_l1_json_mode_object_and_off_and_temperature` |
| L1-5 | LLM 키만 LLM 으로, URL | — | `test_l1_llm_key_goes_to_llm_only` |
| L1-6 | Solar base_url 교체 | 본문 구조 동일 | `test_l1_solar_base_url_swap_keeps_body_shape` |
| L2-1 | 연결 거부 | 503, 1회 | `test_l2_connection_error` |
| L2-2~5 | HTTP 400/401/403/429/5xx | 503, 1회, 제공자 본문 미노출 | `test_l2_http_status_errors_single_attempt` |
| L2-r | 재시도 설정 반영 | 1+N 회 | `test_l2_retries_follow_setting` |
| L2-6 | 서비스 계층 503 매핑, 1회 호출 | — | `test_external_service_error` (test_ease_reviews) |
| L3-1/2 | 읽기 타임아웃 | 504, 1회 | `test_l3_timeout_maps_and_does_not_retry`, `test_processing_timeout` |
| L4-1/2 | choices 비어 있음 / content null | content "" → 502 | `test_l4_empty_choices_gives_empty_content`, `test_l4_null_content_gives_empty_content` |
| L4-3 | usage 없음 | 토큰 0 | `test_l4_missing_usage_counts_zero` |
| L4-4 | finish_reason=length (Q10-5) | 경고 로그 + 502 | `test_l4_usage_and_finish_reason_are_captured`, `test_l4_truncated_output_is_logged_and_rejected` |

## 2b. 출력 형식 오류 재시도 (D16, 2026-12-04) — `test_ease_reviews.py`

| ID | 시나리오 | 기대 | 테스트 |
|---|---|---|---|
| R-1 | 1차 형식 위반 → 2차 정상 | 200, 2회 호출, 2차 user 메시지에 validation_feedback, 같은 reasoning_effort | `test_format_failure_retries_with_feedback_then_succeeds` |
| R-2 | 3회 모두 범위 밖 | 502 INVALID_AI_RESPONSE, 3회 호출 | `test_format_failure_three_times_is_502` |
| R-3 | 3회 모두 출력 잘림(finish=length) | 502, 3회 호출 | `test_truncated_output_is_retried_then_502` |
| R-4 | 보호 구간 침범 | 재시도 없음, 1회 호출, 200 + overlapping_errors (D14) | `test_overlap_is_not_retried` |
| R-5 | 전송 실패(503) | 재시도 없음, 1회 호출 | `test_transport_errors_are_not_retried` |
| R-6 | `LLM_VALIDATION_ATTEMPTS=1` | 1회 후 502 | `test_validation_attempts_setting` |

## 3. 후처리 — `test_ease_reviews.py`, `test_postprocess.py`

| ID | 시나리오 | 기대 | 테스트 |
|---|---|---|---|
| Q1-1 | 펜스 변형, 공백, 최상위 추가 키 | 200 | `test_p1_tolerated_wrappers`, `test_llm_code_fence_tolerated` |
| Q1-2 | 설명 문장 섞임 (Q10-1 엄격) / null / 키 대소문자 / float / 큰 정수 | 502 INVALID_AI_RESPONSE | `test_p1_rejected_shapes` |
| Q1-3 | 빈 문자열, 비JSON, 배열, 문자열 errors, 항목 비객체, 인덱스 누락, 불리언, error_text 만 | 502 | `test_invalid_ai_response` |
| Q1-4 | 덤 필드 무시 (Q7) | 200 | `test_extra_fields_in_ai_response_are_ignored` |
| Q1-5 | 항목 500개 | 200 | `test_p1_many_items_are_handled` |
| Q2-1 | end == len | 200 | `test_p2_end_at_text_length` |
| Q2-2 | 범위 밖, 빈 구간, 음수 | 502 | `test_index_only_out_of_range_or_blank_is_invalid_ai_response` |
| Q2-3 | 양끝 공백, 줄바꿈, 전각 공백 다듬기, 안쪽 유지 (Q10-2) | 200 | `test_index_only_response_trims_edge_whitespace`, `test_p2_edge_whitespace_trimmed_inner_kept` |
| Q2-7 | 끝 문장 부호, 기호 유지 (Q10-3) | 200 | `test_p2_trailing_punctuation_is_not_touched` |
| Q3-1 | 괄호 바로 앞 단어 | 200 | `test_p3_word_adjacent_before_parenthesis_is_allowed` |
| Q3-2 | 괄호 포함, 괄호 문자, 걸침, 전각 | 200 overlapping_errors(parenthesis) | `test_p3_overlapping_parenthesis_variants`, `test_parenthesis_span_detected`, `test_fullwidth_parenthesis_span_detected` |
| Q3-4 | 두 번째 괄호 그룹 | 200 침범 배열 | `test_p3_second_parenthesis_group_also_checked` |
| Q3-5 | 사용자 보호 구간 겹침4종 | 200 비침범, 침범분리 | `test_result_overlapping_protected_span_is_separated` |
| Q3-5a | 보호 구간 끝에 맞닿음 | 200 | `test_result_adjacent_to_protected_span_is_allowed` |
| Q3-6 | 뒤항목침범시정상결과유지, 두종류침범정렬 | 200 두배열 | `test_p3_violation_in_later_item_preserves_valid_item`, `test_parenthesis_and_protected_overlaps_are_both_returned` |
| Q3-7 | 한구간이괄호, 사용자보호모두침범 | 사유둘다표시, 중복반환없음 | `test_same_span_overlapping_both_protection_types_has_both_reasons` |
| Q3-8 | 두배열다듬기후중복제거, 정렬 | 정상1건, 침범2건 | `test_both_arrays_are_deduplicated_after_trimming_and_sorted` |
| Q3-9 | 정상, 침범결과와잘못된좌표혼재 | 형식, 좌표502유지 | `test_invalid_coordinates_still_fail_even_with_valid_or_protected_results` |
| Q3-10 | 공백제거후에만보호경계인접 | 비침범반환 | `test_outer_whitespace_is_trimmed_before_overlap_classification` |
| Q4-1 | 중복 제거, 정렬 | — | `test_duplicates_removed_and_sorted` |
| Q4-2 | 다듬기 후 중복 | 하나로 | `test_p4_duplicates_after_trimming_collapse` |
| Q4-3 | AI 결과끼리 겹침 (Q10-4, 2026-12-04 확정) | 형식 오류와 같이 재검토(피드백에 겹친 쌍 명시), 같은 강도 | `test_p4_overlapping_ai_results_are_retried_with_feedback`, `test_p4_overlap_feedback_uses_same_reasoning_effort` |
| Q4-3b | 재검토 소진 후에도 겹침 | 200, 겹친 구간들을 하나의 연속 구간으로 합침(합집합, error_text 재채움, 502 아님) | `test_p4_unresolved_overlap_is_merged_instead_of_502`, `test_p4_unresolved_overlap_chain_is_merged_into_one_span`, `test_p4_unresolved_overlap_merges_each_group_separately`, `test_p4_unresolved_overlap_nested_and_touching_mix` |
| Q4-3c | 맞닿음, 동일 좌표 중복, 다듬기 후 비겹침 | 재검토 없이 200 | `test_p4_touching_ai_results_are_not_overlap`, `test_p4_identical_duplicates_are_collapsed_without_retry`, `test_p4_overlap_check_runs_after_edge_trimming` |
| Q4-3d | 침범 결과가 정상 결과를 포함 / 소진 후 합칠 때 침범 배열 유지 | D14 분리만, 재검토 없음, 합치기 대상 아님 | `test_p4_overlap_with_invading_result_is_not_retried`, `test_p4_unresolved_overlap_merge_keeps_overlapping_errors_intact` |
| Q4-3e | 형식 오류와 겹침이 재검토 횟수 공유 / 시작 같은 겹침(긴 구간으로 합침) / 피드백 쌍 상한 10 | 200 | `test_p4_format_error_and_overlap_share_retry_budget`, `test_p4_same_start_overlap_merges_to_longer_span`, `test_p4_overlap_feedback_lists_at_most_ten_pairs` |
| Q4-4 | 응답 text 동일 | — | `test_p4_response_text_is_byte_identical`, `test_protected_spans_optional_and_text_preserved` |
| Q4-6 | 최상위text/errors/overlapping_errors, 비침범항목3필드, 문구일치 | — | `test_p4_error_items_have_exactly_three_fields` |
| Q4-7 | 결과 0건 | 두배열모두 `[]` | `test_no_errors_returns_empty_list` |
| Q5 | 명세 예시 왕복 | [표 8] 과 동일 | `test_spec_example_round_trip` |
| Q6 | 예상 못 한 예외 | 500 INTERNAL_ERROR | `test_unexpected_error_is_500` |


## 추론 강도 추가 (2026-12-04)

| 시나리오 | 기대 | 테스트 |
|---|---|---|
| API 필드 생략 | medium을LLM에전달 | test_reasoning_effort_defaults_to_medium |
| low/medium/high 지정 | 요청별값전달 | test_request_reasoning_effort_reaches_llm |
| null, 잘못된값 | 400, 미호출 | test_invalid_reasoning_effort_rejected_before_llm |
| SDK 실제 wire 기본, 지정 | 최상위reasoning_effort필드 | test_l1_request_body_has_system_and_user_messages, test_l1_explicit_reasoning_effort_is_sent |
| 평가도구 기본, high | 전달, 원시기록 | test_eval_retains_overlapping_results_separately, test_eval_explicit_high_effort_is_forwarded |
