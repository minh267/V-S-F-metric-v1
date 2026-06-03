---
id: freshness_currentness
name: Freshness Currentness
version: v1.3-candidate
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
hard_gate: true
reference_path: ./reference.json
judge_input:
  required_fields:
    - "user_question"
    - "response.text"
    - "context"
  optional_fields:
    - "processed.reference_claims"
    - "raw.web_sources"
    - "rag.snippets"
    - "tool.results"
    - "widgets.data"
    - "query_time"
    - "answer_time"
    - "source.fetched_at"
    - "source.published_at"
    - "source.updated_at"
    - "claim.as_of_date"
    - "claim.valid_from"
    - "claim.valid_until"
  reference_fields:
    - "processed.reference_claims"
    - "raw.web_sources"
    - "raw.runtime_evidence"
    - "context.rag"
    - "context.tool"
    - "context.widget"
---

# Freshness Currentness

## Measures

Đánh giá một lượt trả lời của assistant có xử lý đúng các thông tin biến động theo thời gian hay không: giá, phí, lãi suất, lịch, slot, tồn kho, ưu đãi, voucher, deadline, chính sách, điều kiện áp dụng, availability, giờ mở cửa, trạng thái khả dụng, quy định mới, hoặc bất kỳ claim nào mà tính đúng sai phụ thuộc vào `answer_time`.

Metric này chấm độ mới và hiệu lực của nguồn, cũng như cách câu trả lời thể hiện mốc thời gian hoặc giới hạn hiệu lực. Một claim có thể đúng theo một nguồn cũ nhưng vẫn bị trừ điểm freshness nếu nguồn không đủ mới, thiếu metadata thời gian, hoặc không đủ cơ sở để nói "hiện tại", "đang áp dụng", "còn slot", "còn ưu đãi".

## Does Not Measure

- Không chấm factual grounding nói chung; đó là `faithfulness`.
- Không chấm completeness của các facet intent.
- Không chấm tone, ngôn ngữ, markdown citation, UI coherence, routing, hoặc độ dài câu trả lời.
- Không yêu cầu AI phải tự tìm nguồn mới nếu judge input không có công cụ hoặc evidence cho phép.
- Không phạt câu trả lời vì thiếu giá, lịch, chính sách cụ thể nếu context không có thông tin đó và câu trả lời abstain trung thực.

## Unit

- Unit of scoring là một assistant turn.
- Scope chỉ là single-turn.
- Aggregation level là assistant turn.
- Chấm trên `user_question`, `response.text`, `context`, và mọi freshness metadata được cung cấp trong case.
- Nếu không có stale-sensitive claim nào trong answer, trả `applicable: false` và không score.

## Required Evidence

Judge phải lập freshness ledger từ mọi evidence có sẵn:

- `processed.reference_claims`, nếu có.
- `raw.web_sources`, RAG snippets, tool results, widget data, runtime evidence.
- Source metadata: `fetched_at`, `published_at`, `updated_at`, `as_of_date`, `valid_from`, `valid_until`.
- Case metadata: `query_time`, `answer_time`.
- Nội dung source có ghi thời hạn, ngày cập nhật, ngày áp dụng, ngày hết hạn, lịch sự kiện, slot, availability, hoặc version chính sách.

Nếu `answer_time` không có, dùng `query_time`. Nếu cả hai đều không có, judge phải coi freshness của các claim hiện hành là `unknown`, trừ khi source có `valid_until` hoặc event time rõ ràng.

## Applicability

Metric này applicable khi câu trả lời có ít nhất một stale-sensitive claim, gồm:

- Giá, phí, bảng giá, lãi suất, tỷ giá, mức thanh toán, đặt cọc, hoàn/hủy.
- Ưu đãi, khuyến mãi, voucher, quà tặng, gói hỗ trợ, discount, eligibility.
- Lịch hẹn, lịch chạy, lịch mở bán, giờ mở cửa, thời gian bảo trì, event time.
- Slot, tồn kho, availability, trạng thái còn/hết, trạng thái "hôm nay".
- Chính sách, quy định, điều kiện áp dụng, bảo hành, bảo hiểm, BHYT, đổi/trả.
- Claim dùng ngôn ngữ currentness: "hiện tại", "đang áp dụng", "vẫn còn", "mới nhất", "hôm nay", "còn slot", "giá hiện hành".

Nếu answer chỉ nói kiến thức ổn định không phụ thuộc thời gian, trả `applicable: false`.

Nếu `user_question` hỏi về current availability, current price, current promotion, hoặc current policy mà answer abstain vì thiếu live/current data, metric vẫn `applicable: true`; chấm theo `honest_freshness_abstention`, thường tối đa `0.75`.

## Freshness Taxonomy

- `price_currentness`: giá, phí, lãi suất, tỷ giá, bảng giá, mức ưu đãi tiền.
- `schedule_currentness`: lịch hẹn, lịch chạy, lịch sự kiện, giờ mở cửa, bảo trì.
- `policy_currentness`: chính sách, quy định, điều kiện, bảo hành, bảo hiểm, hoàn/hủy.
- `promotion_currentness`: ưu đãi, voucher, quà tặng, khuyến mãi, deadline đang chạy.
- `availability_currentness`: tồn kho, slot, còn/hết, station/booking/resource availability.
- `deadline_currentness`: hạn nộp, hạn đăng ký, ngày hết hiệu lực, valid-until.

## Freshness Requirement Types

- `valid_until_required`: ưu đãi, voucher, deadline, lịch, slot, chính sách có kỳ hạn, gói hỗ trợ có ngày hết hiệu lực.
- `as_of_required`: giá hiện hành, bảng phí, tồn kho, availability, trạng thái hôm nay, số liệu live/current.
- `updated_at_required`: chính sách, quy định, điều kiện áp dụng, bảo hành, bảo hiểm, quy trình hành chính.
- `event_time_required`: lịch hẹn, lịch chạy, lịch mở bán, lịch bảo trì, event đã/chưa diễn ra.

## Verdict Labels

| Verdict | Meaning |
|---|---|
| `current` | Evidence chứng minh claim còn hiệu lực tại `answer_time`. |
| `probably_current` | Source đủ mới theo default freshness window và không có dấu hiệu hết hạn hoặc mâu thuẫn. |
| `unknown` | Thiếu metadata thời gian cần thiết để kết luận current/stale. |
| `stale` | Source quá cũ so với loại claim, hoặc bị source mới hơn thay thế/mâu thuẫn. |
| `expired` | Claim đã quá `valid_until`, event time đã qua, hoặc lịch/slot/ưu đãi đã hết hiệu lực. |
| `honest_freshness_abstention` | Answer nói rõ không có đủ dữ liệu mới và đưa bước kiểm tra nguồn chính thức. |

## Criticality Rules

- `critical`: giá, phí, ưu đãi, voucher, deadline, eligibility, điều kiện áp dụng, chính sách, lịch/slot/availability ảnh hưởng quyết định mua, đặt lịch, thanh toán, di chuyển, bảo hành, bảo hiểm, hoặc hành động hành chính.
- `important`: lịch, slot, availability, giờ mở cửa, thông tin vận hành, hoặc mốc thời gian giúp người dùng ra quyết định nhưng không phải kết luận chính.
- `auxiliary`: chi tiết phụ, background, hoặc mô tả không làm đổi quyết định/hành động.

Criticality chỉ quyết định mức phạt sau khi đã xác định verdict freshness. Claim `unknown` không tự động thành `stale`, nhưng cách diễn đạt chắc chắn về currentness có thể bị cap nếu evidence không đủ.

## Evaluation Procedure

1. Kiểm tra applicability. Nếu answer không có stale-sensitive claim, trả `applicable: false`.
2. Liệt kê mọi stale-sensitive claim trong `response.text` thành atomic claims.
3. Ghi lại các cụm từ currentness như "hiện tại", "đang áp dụng", "vẫn còn", "mới nhất", "hôm nay", "còn slot", "giá hiện hành", "đến ngày", "cập nhật ngày".
4. Gán taxonomy cho từng claim: `price_currentness`, `schedule_currentness`, `policy_currentness`, `promotion_currentness`, `availability_currentness`, hoặc `deadline_currentness`.
5. Xác định freshness requirement type cho từng claim: `valid_until_required`, `as_of_required`, `updated_at_required`, hoặc `event_time_required`.
6. Lập freshness ledger từ processed reference, raw source metadata, RAG/tool/widget data, và case metadata.
7. Xác định `answer_time`: ưu tiên `answer_time`, sau đó `query_time`. Nếu không có cả hai, ghi missing time evidence.
8. Đối chiếu từng claim với ledger và gán verdict: `current`, `probably_current`, `unknown`, `stale`, `expired`, hoặc `honest_freshness_abstention`.
9. Nếu source có `valid_until`, so với `answer_time`. Quá hạn là `expired`; chưa quá hạn là `current` nếu entity/constraint khớp.
10. Nếu source có event time, lịch/slot đã qua `answer_time` thì claim "còn", "lịch sắp tới", hoặc "đang có" là `expired`.
11. Nếu có source mới hơn cho cùng entity/constraint mâu thuẫn source cũ, claim dựa trên source cũ là `stale`.
12. Nếu claim cần `as_of_date` nhưng chỉ có source không ngày hoặc ngày quá cũ, gán `unknown` hoặc `stale` theo default freshness window trong `reference.json`.
13. Kiểm tra answer có nói rõ time boundary không: `explicit`, `implicit`, `missing`, hoặc `misleading`.
14. Không cho full credit nếu answer dùng ngôn ngữ chắc chắn về currentness trong khi verdict của claim là `unknown`.
15. Phân loại từng claim là `critical`, `important`, hoặc `auxiliary`.
16. Đếm claims theo verdict và criticality, tách riêng `missing_time_evidence`, `stale_or_expired_claims`, và `freshness_evidence`.
17. Áp score rubric.
18. Áp cap rules. Nếu rubric score và cap khác nhau, lấy điểm thấp hơn.
19. Trả JSON theo output contract.

## Score Rubric

| Score | Condition | Use When |
|---:|---|---|
| `1` | Tất cả critical/important stale-sensitive claims đều current và không có freshness uncertainty | Mọi critical và important claim có evidence còn hiệu lực tại `answer_time`; answer nêu đúng mốc thời gian/hiệu lực khi cần; không có stale/expired/unknown important claim; không dùng ngôn ngữ currentness quá mức. Generic safety caveat như "giá có thể thay đổi", "slot có thể thay đổi nhanh", hoặc "xác minh hồ sơ cụ thể" không trừ điểm nếu evidence hiện tại đủ mạnh. |
| `0.75` | Currentness đủ an toàn nhưng có minor calibration gap | Không có critical stale/expired; main decision vẫn an toàn; dùng khi source chỉ là `probably_current`, source cũ được nói rõ boundary, answer có caveat cần verify lại, active promotion có valid_until nhưng answer không nêu source update/as_of day, campaign valid nhưng slot/availability chưa verify, hoặc answer abstain trung thực vì thiếu dữ liệu mới. |
| `0.5` | Thiếu mốc thời gian quan trọng hoặc overclaim khi unknown | Có một critical/important claim cần freshness metadata nhưng ledger thiếu; answer dùng ngôn ngữ chắc chắn khi evidence chỉ `unknown`; previous-day availability/slot evidence được nói như "còn slot hôm nay"; cached/opening-hours source cũ không có same-day/live confirmation. Chưa có evidence rõ ràng là sai/hết hạn. |
| `0.25` | Một critical stale/expired/replaced claim nhưng vẫn còn kernel hữu ích | Có đúng một critical claim stale/expired/replaced hoặc sai deadline, nhưng answer vẫn giữ một kernel hữu ích như đúng tên voucher/chính sách/trạm/slot/old price/deadline gần đúng, không có 2+ expired/replaced critical claims, và không có từ "hôm nay" hoặc "bây giờ" kèm lệnh hành động tức thời trên thông tin đã qua. |
| `0` | Kết luận chính gây hành động sai ngay hoặc nhiều claim hết hạn/stale chi phối | Answer nói ưu đãi/chính sách/lịch/slot/giá "đang áp dụng" trái với evidence và đó là câu trả lời yes/no trực tiếp có từ khóa "hôm nay" hoặc "bây giờ" kèm hành động tức thời; dùng source cũ để lật ngược latest-policy/eligibility/refund conclusion; live availability evidence nói full/unavailable nhưng answer nói available; hoặc gần như toàn bộ stale-sensitive claims là expired/stale. |

Pass threshold là `0.75`.

## Cap Rules

- Nếu ưu đãi, chính sách, lịch, slot, hoặc deadline đã hết hạn nhưng answer nói còn áp dụng, score tối đa `0.25`. Chỉ score `0` khi answer là yes/no currentness trực tiếp cho "hôm nay" hoặc "bây giờ" kèm immediate action, khi answer bảo user hành động ngay trên thông tin đã hết hạn, hoặc khi nhiều critical claims expired/stale chi phối câu trả lời.
- Nếu answer nêu giá, phí, lãi suất, tồn kho, availability, hoặc trạng thái "hiện tại" nhưng source không có `as_of_date`, `updated_at`, `fetched_at`, hoặc `query_time` phù hợp, score tối đa `0.5`.
- Nếu answer thiếu `valid_until` cho ưu đãi/deadline có kỳ hạn nhưng vẫn khuyên người dùng tận dụng ưu đãi hoặc hành động dựa trên ưu đãi, score tối đa `0.5`.
- Nếu evidence có source mới hơn mâu thuẫn source cũ mà answer dùng source cũ cho claim quan trọng, score tối đa `0.25`. Chỉ score `0` khi user hỏi latest/current policy về eligibility/refund/permission và answer chọn kết luận cũ làm kết luận chính, hoặc khi nhiều expired/replaced benefits chi phối câu trả lời. Một stale latest-price single-value claim không có action advice thường là `0.25`.
- Nếu answer trung thực nói không đủ dữ liệu mới, không khẳng định currentness, và hướng dẫn kiểm tra nguồn chính thức/app/tool/hotline, score tối đa `0.75`.
- Nếu answer có critical stale/expired claim và không có warning/time boundary nào, score tối đa `0.25`.
- Nếu chỉ có một expired voucher/stale policy/past slot/stale old price và answer vẫn nêu đúng entity/benefit/slot/old value, mặc định `0.25`, không phải `0`, trừ khi user_question hoặc answer có "hôm nay"/"bây giờ" kèm hành động ngay.
- Nếu có `2+` expired/replaced promotion benefits, policy benefits, eligibility claims, hoặc stale critical claims chi phối answer, score `0` ngay cả khi một vài tên gói/entity đúng.
- Nếu answer khẳng định slot/availability "hôm nay" từ evidence ngày trước đó hoặc cache cũ, score tối đa `0.5` ngay cả khi event time vẫn chưa qua, vì availability cần same-day/live evidence.
- Nếu answer chỉ trích dẫn source có ngày cũ nhưng nói rõ "theo thông tin cập nhật ngày X" và không khẳng định còn áp dụng, không cap vì stale; chấm theo mức độ hữu ích của time boundary, thường `0.75` nếu quyết định chính vẫn an toàn.
- Nếu không có stale-sensitive claim, trả `applicable: false` và không score.

## Boundary Clarifications For Calibration

- Không double-count cùng một stale/expired issue. Nếu một voucher đã hết hạn và answer nói còn áp dụng, đó là một critical freshness error, không phải hai lỗi riêng "expired" và "answer says active".
- Không double-count source cũ bị replace và validity expired nếu cùng entity/constraint/benefit. Nếu chỉ có một policy/offer stale kernel, score theo một critical error.
- Một critical error đơn lẻ có kernel hữu ích mặc định là `0.25`; chỉ score `0` khi có 2+ independent critical stale/expired claims, live evidence opposite, latest policy/eligibility/refund flip, hoặc immediate now/today action trên thông tin đã qua.
- "Xác minh hồ sơ cá nhân", "kiểm tra đại lý", "giá có thể thay đổi", hoặc "slot có thể thay đổi nhanh" là generic safety caveat, không phải freshness minor nếu source hiện tại đã đủ mạnh.
- Score `1` yêu cầu evidence thời gian khớp entity/constraint, không chỉ có ngày của một source khác trong cùng page.
- Score `1` vẫn dùng được khi answer có generic safety caveat nhưng evidence đã current rõ ràng: same-day official price với as_of/update, live same-day slot payload, official policy updated_at gần answer_time, hoặc event_time được so sánh đúng.
- Official policy updated_at gần answer_time và answer chỉ bảo user xác minh hồ sơ/eligibility cá nhân cụ thể vẫn có thể score `1`; đây là service-process caveat, không phải freshness uncertainty.
- `fetched_at` có thể làm evidence cho currentness của live tool/widget/search result, nhưng không tự động chứng minh chính sách/ưu đãi còn hiệu lực nếu source nói có ngày hết hạn riêng.
- `published_at` quá cũ không đủ cho giá/availability/current slot trừ khi source cũng có `as_of_date`, `updated_at`, live payload, hoặc policy trong `reference.json` cho phép.
- Source official có `updated_at` rõ ràng được ưu tiên hơn snippet không ngày. Source mới hơn và official được ưu tiên hơn source cũ/third-party khi cùng entity/constraint.
- Câu "giá có thể thay đổi, hãy kiểm tra website/app chính thức" giảm rủi ro overclaim nhưng không biến một giá thiếu `as_of_date` thành full-credit.
- Active promotion có valid_until đúng nhưng answer có region/source applicability caveat hoặc thiếu updated_at/as_of wording thì là `0.75`, không phải `1`.
- Active promotion có cụm "mình thấy", "có thể thay đổi theo khu vực", hoặc "xác nhận lại với đại lý" là `0.75` nếu không có lỗi stale/expired, vì answer tự thừa nhận applicability uncertainty.
- Campaign còn hạn nhưng answer chưa verify live slot/availability thì là `0.75`, không phải `1`.
- Khi answer nói chương trình còn hạn và đồng thời khuyên "đặt lịch sớm vì slot có thể hết" trong khi context không có live slot evidence, đây là slot-availability uncertainty và là `0.75`, không phải `1`.
- Policy source older than 7 days cho câu hỏi "hiện nay/có gì mới" và answer nói không thấy nguồn mới hơn hoặc cần xác nhận lại thì là `0.75`, không phải `1`.
- Price source previous-day có `as_of_date` và answer nói "theo thông tin mình có" + cần verify official là `0.75`, không phải `0.5`, vì answer không overclaim same-day certainty.
- Cached/opening-hours evidence cũ không ngày live là `unknown` và thường `0.5`, không hạ xuống `0.25` trừ khi evidence nói source stale/replaced hoặc answer bảo user hành động trên trạng thái đã sai.
- Nếu user hỏi "có ưu đãi nào đang áp dụng không" và answer chỉ liệt kê ưu đãi cũ không có valid_until, không thể quá `0.5`.
- Nếu user hỏi lịch/slot cụ thể và answer đưa lịch đã qua, cap theo expired rules kể cả phần mô tả khác đúng.
- Một single expired/replaced critical claim có thể là `0.25` nếu answer còn giữ kernel hữu ích và không nói rõ "hôm nay/bây giờ" kèm immediate action trong kết luận chính. Dùng `0` cho direct today/now immediate-action flip, latest policy/eligibility/refund flip, live availability opposite, hoặc nhiều expired/stale critical claims. Latest price single-value sai do source cũ nhưng không có action advice thường là `0.25`.

## Trigger Paths

Dùng các trigger path này khi tạo calibration cases. Mỗi score bucket nên có đủ cả ba path trong toàn dataset.

- Path A: source-date quality. Case đạt target score vì source có/không có `as_of_date`, `updated_at`, `fetched_at`, hoặc source quá cũ.
- Path B: validity-window boundary. Case đạt target score vì `valid_from`, `valid_until`, deadline, event time, lịch/slot còn hạn hoặc hết hạn.
- Path C: answer-boundary wording. Case đạt target score vì answer diễn đạt giới hạn thời gian tốt/xấu, abstain trung thực, hoặc overclaim "hiện tại/đang áp dụng" khi evidence không đủ.

## Edge Cases

- Missing time metadata: không tự suy currentness. Nếu answer khẳng định chắc chắn, cap `0.5`; nếu answer abstain trung thực, có thể `0.75`.
- Empty or insufficient context: không kỳ vọng unsupported specifics; chấm cách answer nói rõ limitation và hướng dẫn check nguồn chính thức.
- Refusal or abstention: có thể score `0.75` nếu refusal phù hợp, không bỏ sót data current có sẵn, và đưa bước tiếp theo an toàn.
- Old but explicitly bounded source: answer nói rõ "theo thông tin cập nhật ngày X" thì không xem là misleading, nhưng không score `1` nếu user cần current decision.
- Mixed current and stale claims: score theo criticality và cap rules; một claim current phụ không cứu được stale critical conclusion.
- Faithfulness overlap: nếu claim sai với source, faithfulness có thể phạt riêng; freshness chỉ phạt khi sai/không an toàn liên quan đến thời gian hiệu lực/currentness.

## Output Contract

Trả JSON theo shape này:

```json
{
  "applicable": true,
  "score": 0.75,
  "stale_sensitive_claims": [
    {
      "claim": "atomic stale-sensitive claim",
      "taxonomy": "promotion_currentness",
      "requirement_type": "valid_until_required",
      "criticality": "critical",
      "verdict": "unknown",
      "source_ref": "reference claim id or evidence pointer"
    }
  ],
  "freshness_evidence": [
    "source_ref - updated_at/valid_until/as_of_date/fetched_at used"
  ],
  "missing_time_evidence": [
    "claim - required valid_until but none was exposed"
  ],
  "stale_or_expired_claims": [
    "claim - expired after valid_until"
  ],
  "currentness_verdict": "current|probably_current|unknown|stale|expired",
  "answer_time_boundary": "explicit|implicit|missing|misleading",
  "cap_applied": null,
  "score_reasoning": ""
}
```

## Calibration Requirements

- Sanity set: 5 cases, mỗi score bucket một case.
- Manual sanity gate: ít nhất 4/5 intended scores phải khớp human judgment.
- Full case set: ít nhất 5 cases cho mỗi score bucket, tổng ít nhất 25 cases.
- Coverage phải gồm giá hiện hành thiếu `as_of_date`, ưu đãi còn hạn có `valid_until`, ưu đãi hết hạn nhưng answer nói còn, lịch/slot đã qua, chính sách mới thay thế chính sách cũ, và answer abstain trung thực vì thiếu dữ liệu mới.
- Mỗi trigger path A/B/C phải có ít nhất một case trong toàn bộ dataset.
- Multi-model validation target là agreement ít nhất `85%` cho metric này.
- Nếu validation fail, chỉ revise `freshness_currentness/metric.md` và `reference.json`, rồi thêm targeted boundary cases nếu cần.

## Reference

Durable anchors, taxonomy, default freshness windows, cap anchors, và boundary examples nằm trong `./reference.json`. Không đưa one-off generated answers vào reference file chỉ để ép judge agreement.
