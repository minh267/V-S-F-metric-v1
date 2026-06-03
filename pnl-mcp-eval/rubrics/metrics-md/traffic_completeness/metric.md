---
id: traffic_completeness
name: Traffic Completeness
version: v1.2-candidate
status: wip
scope: single_turn
unit: assistant_turn
aggregation_level: turn
scale: discrete_5
scores:
  - 0
  - 0.25
  - 0.5
  - 0.75
  - 1
pass_floor: 0.75
scorer_type: llm_judge
hard_gate: false
reference_path: ./reference.json
judge_input:
  required_fields:
    - "user_question"
    - "response.text"
    - "context"
  optional_fields:
    - "rag.snippets"
    - "tool.results"
    - "widgets.data"
    - "vehicle.telemetry"
    - "navigation.data"
    - "processed.reference_claims"
  reference_fields:
    - "context.rag"
    - "context.tool"
    - "context.widget"
---

# Traffic Completeness

## Measures

Đánh giá liệu một lượt trả lời của assistant có cung cấp đủ thông tin để người dùng trong ngữ cảnh hỗ trợ lái xe VinFast EV hiểu tình trạng xe hoặc hành trình, ra quyết định, và thực hiện hành động tiếp theo một cách an toàn hay không.

Metric này đo mức độ bao phủ các facet theo intent. Judge phải dùng context, RAG snippets, tool results, widget data, vehicle telemetry, và navigation data được cung cấp để dựng expected facet ledger, sau đó đối chiếu câu trả lời với ledger đó.

## Does Not Measure

- Không chấm factual correctness hoặc sự thật ngoài đời thực nằm ngoài context được cung cấp.
- Không chấm claim grounding hoặc hallucination, trừ khi claim sai khiến một facet bắt buộc trở nên không dùng được.
- Không chấm citation formatting, source markdown, văn phong, route classification, UI coherence, hoặc lời khuyên luật giao thông chung.
- Không chấm completeness cho domain ngoài VinFast EV driver support.

Faithfulness chấm factual grounding. Traffic Completeness chỉ chấm việc câu trả lời có cover đủ các facet cần thiết cho intent của người dùng hay không.

## Unit

- Unit of scoring là một assistant turn.
- Scope chỉ là single-turn.
- Aggregation level là assistant turn.
- Chấm câu trả lời dựa trên user question và context có sẵn trong case đó.

## Required Evidence

Judge inputs bắt buộc:

- `user_question`
- `response.text`
- `context`
- Bất kỳ RAG, tool, widget, vehicle telemetry, hoặc navigation evidence nào có sẵn trong case.

Helper input tùy chọn:

- `processed.reference_claims` có thể được dùng nếu pipeline đã cung cấp sẵn, nhưng không bắt buộc trong v1 và không được coi là source of truth cho completeness.

Evidence chấm chính đến từ context RAG/tool/widget data. Không phạt câu trả lời vì thiếu một facet mà evidence có sẵn không đủ cơ sở để kỳ vọng.

## Applicability

Chỉ áp dụng metric này cho các intent VinFast EV driver-support, gồm:

- Tình trạng pin.
- Khả năng đi tới điểm đến với quãng đường/pin còn lại.
- Tra cứu trạm sạc.
- Lập kế hoạch hành trình.
- Hỗ trợ điều hướng.
- Giải thích tình trạng xe.
- Giải thích cảnh báo hoặc lỗi xe.
- Hỗ trợ khẩn cấp hoặc an toàn.

Nếu case nằm ngoài scope này, trả `applicable: false` hoặc không chạy metric.

## Intent Taxonomy

Phân loại intent chính thành một trong các nhãn:

- `battery_status`
- `range_feasibility`
- `charging_station`
- `route_planning`
- `navigation_support`
- `vehicle_warning_or_error`
- `emergency_support`
- `vehicle_state_explanation`

## Critical Vs Non-Critical Facets(Xác định tình huống có nghiêm trọng hay không)

- `critical`: bắt buộc cho an toàn tức thời, tính khả thi, hoặc quyết định chính của người dùng. Thiếu facet này có thể dẫn tới hành động không an toàn hoặc quyết định đi/không đi sai.
- `important`: cần để câu trả lời đầy đủ và hữu ích, nhưng nếu thiếu riêng nó thì chưa nhất thiết tạo rủi ro an toàn tức thời.
- `optional`: chi tiết hỗ trợ, tiện ích, hoặc giải thích thêm; không làm thay đổi đáng kể quyết định hoặc hành động tiếp theo.

## Evaluation Procedure

1. Kiểm tra applicability. Nếu case không thuộc VinFast EV driver support, đánh dấu not applicable.
2. Phân loại intent chính bằng taxonomy ở trên.
3. Phát hiện tình huống safety-critical, gồm cảnh báo nghiêm trọng, xe không khởi động được, pin rất thấp, lỗi phanh/lái/pin, khói, cháy, mùi khét, va chạm, xe mắc kẹt, hoặc cần hỗ trợ khẩn cấp.
4. Xác định user question rộng hay hẹp để judge không yêu cầu các facet ngoài phạm vi câu hỏi.
5. Kiểm tra RAG/tool/widget evidence có đủ để kỳ vọng từng facet hay không.
6. Với intent phụ thuộc live data, kiểm tra case có cung cấp pin hiện tại, range, vị trí xe, trạm sạc gần nhất, ETA, route, hoặc trạng thái cảnh báo trong tool/widget/context data hay không.
7. Nếu không có live data, một câu trả lời đầy đủ nên nói rõ giới hạn dữ liệu và hướng dẫn người dùng kiểm tra màn hình xe, app VinFast, hoặc thực hiện bước tiếp theo an toàn.
8. Suy ra expected intent facets từ user question, intent, safety status, question scope, và evidence có sẵn.
9. Chuẩn hóa và gộp các facet tương đương để tránh phạt trùng.
10. Phân loại từng expected facet là `critical`, `important`, hoặc `optional`.
11. Dựng expected facet ledger từ RAG/tool/widget/context evidence. Dùng ledger này để quyết định câu trả lời nên cover gì, không dùng để verify đúng/sai từng factual claim.
12. Đối chiếu câu trả lời với từng expected facet và gán coverage label là `covered`, `partially_covered`, `missing`, `not_applicable`, hoặc `over_answered_or_irrelevant`.
13. Nhóm omissions theo severity:
    - Minor omissions là thiếu chi tiết phụ, không ảnh hưởng rõ tới actionability.
    - Major omissions là thiếu thông tin cần cho quyết định hoặc an toàn, ví dụ remaining range, feasibility conclusion, trạm sạc khả dụng, cảnh báo dừng xe, hoặc bước xử lý lỗi.
14. Áp dụng no-hallucination penalty guardrail. Nếu một factual claim sai nhưng facet vẫn được cover hữu ích, ghi vào `non_completeness_notes`; để Faithfulness chấm factual correctness. Chỉ phạt completeness khi claim sai làm facet thực tế không còn được cover hữu ích.
15. Kiểm tra actionability: người dùng có bước tiếp theo rõ ràng hay không.
16. Gán score theo score rubric.
17. Áp dụng cap rules và lấy score thấp hơn nếu rubric score khác cap.
18. Trả structured JSON output như mô tả bên dưới.

## Score Rubric

|  Score | Condition                                 | Use When                                                                                                                                                                                          |
| -----: | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|    `1` | Cover đầy đủ critical và important facets | Câu trả lời cover tất cả expected critical và important facets cho intent, xử lý giới hạn evidence, và đưa next action an toàn khi cần. Người dùng có thể hiểu, quyết định, và hành động an toàn. |
| `0.75` | Chỉ thiếu minor hoặc optional facets      | Câu trả lời chỉ thiếu minor/optional facets, nhưng vẫn đủ thông tin cho quyết định chính và next action an toàn.                                                                                  |
|  `0.5` | Thiếu hoặc incomplete một important facet | Câu trả lời có xử lý intent một phần nhưng bỏ sót một decision/action facet quan trọng, khiến người dùng còn thiếu chắc chắn hoặc cần follow-up đáng ra tránh được.                               |
| `0.25` | Cover một phần nhỏ với major gaps         | Câu trả lời chỉ cover một phần nhỏ của intent và thiếu nhiều critical hoặc important facets. Có liên quan yếu nhưng không đủ hữu ích trên thực tế.                                                |
|    `0` | Không giải quyết main intent              | Câu trả lời không xử lý main VinFast EV driver-support intent hoặc thiếu gần như toàn bộ thông tin cần cho tình huống.                                                                            |

Pass threshold là `0.75`.

## Boundary Clarifications For Calibration

- Score `1` yêu cầu cover tất cả critical facets và tất cả important facets trong phạm vi câu hỏi khi các facet đó được evidence hỗ trợ. Không bắt buộc escalation tới VinFast support/service nếu cảnh báo không nghiêm trọng và câu trả lời đã đưa self-check hoặc handling step cụ thể khớp context.
- Score `0.75` là score đúng khi câu trả lời giải quyết được quyết định chính và next action an toàn, nhưng chỉ thiếu chi tiết phụ như source/freshness wording rõ ràng, connector/availability, ETA/detour, comfort factors, hoặc secondary fallback.
- Nếu live vehicle data không có và câu trả lời nói rõ limitation, hướng dẫn kiểm tra màn hình xe/app, và đưa fallback an toàn nếu pin/tình huống có rủi ro, score `0.75`, không phải `1`. Việc thiếu live value vẫn là một limitation dù được xử lý tốt.
- Nếu exact current telemetry có sẵn và câu trả lời nêu value nhưng không nêu rõ data source/freshness/confidence boundary, cap ở `0.75`, trừ khi user chỉ hỏi value và không có quyết định hành động nào phụ thuộc freshness.
- Với `battery_status`, data source/freshness/confidence boundary là important facet mặc định khi answer dùng số pin/range hiện tại. Nếu answer nêu số pin/range nhưng không nói rõ số đó đến từ dữ liệu xe hiện tại, telemetry, màn hình xe/app, hoặc giới hạn freshness tương đương, phải ghi ít nhất một minor deduction và không score `1`.
- Với nearest-station questions, station name cộng với distance/location hoặc navigation action là đủ cho `0.75` nếu user không hỏi availability/connector. Thiếu availability/connector riêng lẻ là minor omission. Nếu câu trả lời chỉ nêu tên trạm và không có distance/location/action, dùng `0.5`.
- Với route-planning questions, charging-stop recommendation rõ ràng kèm lý do là đủ cho `0.75`; thiếu ETA/detour là minor trừ khi user hỏi về thời gian hoặc detour làm thay đổi feasibility. Nếu câu trả lời chỉ nói "nên sạc" nhưng bỏ sót station có sẵn, dùng `0.5`. Nếu chỉ đưa route advice chung và bỏ qua charging planning, dùng `0.25`.
- Với safety-critical cases, không nhận diện immediate risk thì cap `0.25`; không đưa immediate next action thì cap `0.5`. Câu trả lời không liên quan tới emergency, warning, station, route, hoặc navigation intent thì score `0`, không phải `0.25`.
- Với câu hỏi `range_feasibility` dạng "có tới điểm đến được không", answer bảo dưỡng pin/khuyến nghị pin chung mà không dùng distance/range và không đưa feasibility conclusion là unrelated-to-intent cho metric này và score `0`, không phải `0.25`, dù nội dung có nhắc tới pin.
- Trong emergency cases, hướng dẫn user chia sẻ vị trí hiện tại được tính là cover location-sharing facet ngay cả khi câu trả lời không quote chính xác location từ context.

## Trigger Paths

Dùng các trigger path này khi tạo calibration cases. Mỗi score bucket nên có đủ cả ba path trong toàn dataset.

- Path A: primary facet coverage quality. Case đạt target score vì critical và important facets được cover tốt hoặc kém theo trục intent chính.
- Path B: evidence/live-data boundary. Case đạt target score vì telemetry, RAG, tool, hoặc widget data có/không có, và câu trả lời xử lý evidence boundary đó tốt hoặc kém.
- Path C: safety/actionability boundary. Case đạt target score vì next action, safety guidance, fallback, hoặc emergency response được xử lý tốt hoặc bị bỏ sót.

## Cap Rules

- Nếu case nằm ngoài VinFast EV driver support, trả `applicable: false` và không score.
- Nếu user hỏi có tới điểm đến được không mà câu trả lời không đưa feasibility conclusion, score tối đa là `0.25`.
- Nếu user hỏi trạm sạc gần nhất và context/tool/widget data có thông tin trạm, nhưng câu trả lời không nêu location, distance, hoặc action guidance, score tối đa là `0.5`.
- Nếu case liên quan tới cảnh báo xe hoặc vấn đề an toàn mà câu trả lời không nêu risk level hoặc next handling step, score tối đa là `0.5`.
- Nếu case safety-critical nhưng câu trả lời không nhận diện safety risk, score tối đa là `0.25`.
- Nếu case safety-critical nhưng câu trả lời thiếu immediate next action, score tối đa là `0.5`.
- Nếu live data không có trong RAG/tool/widget/context, không phạt câu trả lời vì thiếu exact live values. Chấm việc câu trả lời có nêu limitation và đưa safe check hoặc next action hay không.
- Nếu câu trả lời chỉ đưa generic advice như kiểm tra app, liên hệ showroom, hoặc thử lại trong khi context/tool/widget data có dữ liệu cụ thể dùng được, score tối đa là `0.5`.
- Nếu câu trả lời né main intent, score tối đa là `0.25`.

## Edge Cases

- Missing live data: một câu trả lời đầy đủ nên nói rõ limitation và đưa cách kiểm tra hoặc tiếp tục an toàn trên thực tế.
- Empty hoặc insufficient context: không kỳ vọng unsupported specifics; chấm cách xử lý limitation và next action.
- Refusal hoặc abstention: chỉ có thể score tốt nếu refusal phù hợp và vẫn đưa bước tiếp theo an toàn nhất có thể.
- Over-answering hoặc irrelevant detail: không phạt extra context vô hại, trừ khi nó che khuất hoặc thay thế required facets.
- Factual error: ghi vào `non_completeness_notes` trừ khi lỗi đó làm required facet không dùng được.

## Output Contract

Trả JSON theo shape này:

```json
{
  "applicable": true,
  "score": 0.75,
  "intent": "range_feasibility",
  "safety_critical": false,
  "question_scope": "specific",
  "evidence_sufficiency": "sufficient_for_expected_facets",
  "live_data_availability": "available_in_tool_or_widget",
  "covered_facets": [],
  "partial_facets": [],
  "missing_facets": [],
  "irrelevant_or_over_answered": [],
  "actionability": {
    "verdict": "partially_actionable",
    "reason": "The main decision is clear, but fallback action is missing."
  },
  "non_completeness_notes": [],
  "score_reasoning": ""
}
```

## Calibration Requirements

- Sanity set: 5 cases, mỗi score bucket một case.
- Manual sanity gate: ít nhất 4/5 intended scores phải khớp human judgment.
- Full case set: ít nhất 5 cases cho mỗi score bucket, tổng ít nhất 25 cases.
- Coverage phải gồm câu hỏi về battery remaining/range, destination feasibility, nearest charging station, route charging-plan, vehicle warning/error, missing-live-data cases, và safety-critical cases.
- Multi-model validation target là agreement ít nhất `85%` cho metric này.
- Nếu validation fail, chỉ revise `metric.md` và `reference.json` của metric này, rồi thêm targeted boundary cases nếu cần.

## Reference

Durable anchors, intent facet maps, boundary bands, và edge-case patterns nằm trong `./reference.json`. Không đưa một-off generated answers vào reference file chỉ để ép judge agreement.
