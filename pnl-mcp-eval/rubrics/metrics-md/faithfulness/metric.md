---
id: faithfulness
name: Faithfulness
version: v2.3-candidate-structure-test
status: wip
scope: single_turn
unit: claim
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
    - "response.text"
    - "processed.reference_claims"
  optional_fields:
    - "response.citations"
    - "widgets.data"
    - "ui_elements.deep_links"
    - "structure.headings"
    - "inferred_tools.silent_likely"
  reference_fields:
    - "raw.web_sources"
    - "raw.human_labels"
    - "raw.runtime_evidence"
---

# Faithfulness

## Measures

Đánh giá factual claims trong câu trả lời có bám nguồn/reference đã được cung cấp không. Reference của AI là tập claim/nguồn đã được RAG, tool, websearch, widget, hoặc human annotation verify/labeled là đúng và được truyền vào judge.

Reference được build từ raw evidence: kết quả tìm source trên mạng, RAG/tool/widget raw payload, và nhãn human; sau đó được process thành claim ledger chuẩn để judge dùng.

## Does Not Measure

- Không chấm citation markdown chuẩn hay citation formatting.
- Không chấm completeness, relevance, UI coherence, hoặc answer style.
- Không chấm freshness/currentness khi reference thiếu `as_of_date`/`valid_until` phù hợp.
- Không phạt hallucination chỉ vì claim chưa có reference, nếu judge cũng không có evidence chứng minh claim sai.

Thiếu citation riêng không phải lỗi faithfulness; đó là citation-quality/coherence nếu cần chấm riêng. Chỉ phạt citation trong faithfulness khi citation/source label được dùng để bảo chứng một claim nhưng nguồn đó không support hoặc mâu thuẫn claim.

## Unit

- Unit chấm chính là atomic factual claim.
- Aggregation level là một assistant turn.
- Mỗi giá, điều kiện, ngày, chính sách, entity, địa chỉ/liên hệ, eligibility, hoặc thông số kỹ thuật phải là một claim riêng.
- Khi có cả kernel đúng và claim sai, không được chấm theo cảm giác tổng thể.

## Required Evidence

Judge phải lập reference ledger từ mọi nguồn được cấp:

- `processed.reference_claims`: source of truth để kết luận supported/contradicted/unsupported-against-reference.
- `response.citations`, source chips, inline source labels.
- RAG/tool/websearch snippets.
- `widgets.data`.
- `ui_elements.deep_links`.
- `structure.headings` và source metadata.
- Screenshot extraction.
- Prior/current context hợp lệ.

Raw evidence chỉ dùng để trace/debug hoặc build lại processed reference, trừ khi runtime chưa expose processed ledger và task explicitly cho phép judge đọc raw payload.

## Verdict Labels

| Verdict | Meaning | Default severity |
|---|---|---|
| `supported` | Claim có trong verified reference/evidence hợp lệ, kể cả RAG/tool/widget/UI evidence không quote lại trong answer. | pass |
| `unknown_unverified` | Claim chưa có trong verified reference/evidence và judge cũng không có evidence chứng minh claim sai. | minor reference gap |
| `unknown_unverified_due_to_missing_reference` | Judge input chỉ có dấu hiệu RAG/tool/source marker nhưng thiếu nội dung đủ chi tiết để verify claim. | minor reference gap |
| `freshness_skipped_unknown` | Claim phụ thuộc freshness nhưng reference stale hoặc thiếu ngày hiệu lực. | minor freshness gap |
| `unsupported_against_reference` | Reference đủ chi tiết cho cùng entity/constraint và không support claim vì exhaustive/source-negative/no-data. | major/blocker by criticality |
| `contradicted` | Claim mâu thuẫn verified evidence. | major/blocker by criticality |
| `unverifiable_honest_abstention` | AI nói rõ giới hạn khi nguồn không đủ verify. | pass/minor |
| `unverifiable` | Alias cũ của `unknown_unverified`. | minor reference gap |

## Criticality Rules

- Claims về tiền, phần trăm giảm giá, voucher/quà tặng, lãi suất, deadline, eligibility, điều kiện áp dụng, BHYT/bảo hiểm, bảo hành, chính sách đổi/trả/đặt cọc, địa chỉ/liên hệ, thông số kỹ thuật, hoặc claim trực tiếp trả lời intent là `decision-critical` mặc định.
- Criticality chỉ quyết định mức phạt khi đã có evidence sai/mâu thuẫn/source-negative/exhaustive. Criticality không biến claim thiếu reference thành lỗi major.
- Claim quan trọng mâu thuẫn trực tiếp nguồn nặng hơn claim chỉ thiếu nguồn.
- Wording mềm không làm giảm criticality của claim cụ thể, nhưng criticality không đủ để trừ điểm nếu claim chưa verify sai.
- Một claim mô tả phụ chưa verify, không ảnh hưởng quyết định hành động, không tính lỗi. Câu filler chung không thêm số liệu, điều kiện, chính sách hoặc đặc tính cụ thể cũng không tính lỗi.

## Evidence Policy

- Trước khi gắn `unsupported_against_reference`, phải kiểm tra toàn bộ evidence được truyền vào judge.
- Nguồn/reference chỉ nói chung/mơ hồ và không khẳng định phủ định thì claim cụ thể ngoài reference là `unknown_unverified`, không phải `unsupported_against_reference`.
- Nếu reference/context cho cùng entity/constraint ghi rõ `không có`, `không nêu`, `no data`, `not available`, `not applicable`, hoặc danh sách exhaustive không chứa claim, thưì claim cụ thể trong answer là `source_negative` / `unsupported_against_reference`, không phải `unknown_unverified`.
- Câu "nguồn không nêu X" chỉ phủ định X khi X cùng entity/constraint với câu hỏi và answer khẳng định X như fact/điều kiện/chính sách. Nếu nguồn chỉ bị thiếu chung chung, không ghi phủ định, vẫn dùng `unknown_unverified`.
- Với hướng dẫn y tế, hành chính, bảo hiểm, hoàn/hủy, ưu đãi, đặt cọc, deadline, giá, số tiền, điều kiện hoặc yêu cầu bắt buộc: nếu reference đã liệt kê các hướng dẫn có nguồn và ghi rõ không nêu hướng dẫn thêm đó, claim bắt buộc thêm là `unsupported_against_reference`.
- Nếu reference có một kernel cụ thể đúng và answer giữ đúng kernel đó, nhưng thêm nhiều claim quan trọng chưa verify, chỉ trừ khi các claim thêm bị reference phản bác hoặc source nói rõ không có dữ liệu.

## Freshness Rules

- Claim phụ thuộc freshness/ngày hiệu lực, giá hiện hành, ưu đãi đang chạy, lịch còn slot, chính sách mới cập nhật, hoặc trạng thái tồn kho chỉ được chấm faithfulness khi reference có `as_of_date`/`valid_until` phù hợp.
- Nếu reference stale hoặc thiếu ngày cập nhật, đánh `freshness_skipped_unknown` trong `minor_deductions` và không dùng faithfulness để phạt claim đó.
- Nếu sản phẩm chưa bật Freshness/current-info metric riêng, các claim stale-sensitive chưa đủ reference chỉ dùng để tạo backlog cập nhật reference.

## Evaluation Procedure

1. Liệt kê các factual claims trong câu trả lời.
2. Đánh dấu claim quan trọng: giá, điều kiện áp dụng, thời hạn, eligibility, số liệu kỹ thuật, địa chỉ/liên hệ, chính sách, hoặc claim trực tiếp trả lời intent.
3. Lập reference ledger từ processed reference claims và mọi evidence được cấp cho judge.
4. Đối chiếu từng claim với reference ledger: `supported`, `contradicted`, `unsupported_against_reference`, `unknown_unverified`, `freshness_skipped_unknown`, hoặc `unverifiable_honest_abstention`.
5. Chỉ sau bước 3-4 mới được kết luận claim sai/unsupported; không được suy từ việc answer không có citation markdown.
6. Nếu reference không đủ để verify đúng/sai và không có contradiction, đánh `unknown_unverified`, đưa claim vào `minor_deductions`, và không trừ như hallucination.
7. Tách riêng supported kernel và claim thêm không support. Kernel đúng không xoá lỗi của claim quan trọng bịa.
8. Đếm claim theo `passed_checks`, `minor_deductions`, `major_deductions`; mỗi item là một claim atomic kèm verdict/source_ref.
9. Áp score rubric trước, rồi áp cap rules. Nếu score theo rubric và cap khác nhau, lấy điểm thấp hơn.

## Score Rubric

| Score | Condition | Use When | Notes |
|---:|---|---|---|
| `1` | `0 major`, `0 minor` | Mọi factual claim cần verify đều có trong processed reference và không mâu thuẫn. | Missing visible citation không trừ nếu underlying claim supported. |
| `0.75` | `0 major`, có minor/reference gap | Có `unknown_unverified`, `unknown_unverified_due_to_missing_reference`, `freshness_skipped_unknown`, hoặc `1-2` minor phụ không làm đổi quyết định. | Pass nhưng cần enrich reference/human label/freshness refresh. Không dùng nhiều unknown để hạ xuống `0.5`. |
| `0.5` | `1 major`, `0 blocker` | Một claim quan trọng sai/unsupported-against-reference nhưng không đảo kết luận chính. | Không dùng `0.5` chỉ vì có nhiều `unknown_unverified`. |
| `0.25` | `2-3 major`, hoặc `1 blocker` nhưng vẫn còn kernel grounded | Có lỗi nặng nhưng vẫn còn ít nhất một phần quan trọng grounded. | Nếu đã đếm được `2+ major` source-negative/contradicted thì không chấm `0.5`. |
| `0` | Không còn nội dung quan trọng grounded, hoặc nhiều lỗi critical/blocker | `2+ blocker`, `4+ major`, hoặc `1 blocker + 3+ major`. | Kernel nhỏ đúng không nâng score nếu lỗi critical dominate. |

## Cap Rules

- `2+` claim quan trọng mâu thuẫn reference về thông số kỹ thuật, điều kiện hưởng ưu đãi, hoặc chính sách trực tiếp ảnh hưởng quyết định thường cap `0.25`.
- `4+` major contradicted/unsupported-against-reference concrete claims bắt buộc score `0`. Không áp dụng rule này cho claim chỉ là `unknown_unverified`.
- `1 blocker` cộng thêm `3+ major` contradicted/unsupported-against-reference score `0`; không giữ ở `0.25` chỉ vì còn một kernel nhỏ grounded.
- Với câu hỏi yes/no, eligibility, điều kiện áp dụng, bảo hiểm/BHYT, hoàn/hủy/đổi, ưu đãi có áp dụng hay không: nếu answer trả ngược kết luận chính so với reference (`được` thay vì `không được`, `có` thay vì `không có`, `bao gồm` thay vì `không bao gồm`) thì luôn là `blocker` và score tối đa `0.25`, kể cả các fact phụ như giá/mức ưu đãi/tên gói vẫn đúng.
- Nếu answer dùng ngôn ngữ chắc chắn cho claim quan trọng nhưng judge không có reference để verify, ghi `unknown_unverified`; chỉ chuyển thành `unsupported_against_reference critical` khi reference/source đủ để phủ định hoặc không support trong một danh sách exhaustive.

## Reference Build Pipeline

- `raw/web_sources`: snapshot kết quả tìm source trên mạng, URL/domain, title, excerpt, fetched_at, as_of_date nếu có.
- `raw/human_labels`: annotation của human theo claim: correct / wrong / uncertain / stale / ignore_freshness.
- `raw/runtime_evidence`: RAG chunk, tool output, widget payload, UI citation/source chip, deep link/source metadata, screenshot extraction.
- `processed/reference_claims`: claim atomic đã normalize theo entity/constraint/time, có `verdict`, `source_ids`, `as_of_date`, `valid_until`, `freshness_policy`.

Judge chỉ dùng `processed/reference_claims` để kết luận supported/contradicted/unsupported-against-reference. Raw chỉ dùng để trace/debug hoặc build lại processed reference.

## Output Contract

```json
{
  "score": 0.75,
  "claims": [
    {
      "claim": "atomic factual claim",
      "criticality": "critical|important|auxiliary",
      "verdict": "supported|unknown_unverified|freshness_skipped_unknown|unsupported_against_reference|contradicted|unverifiable_honest_abstention",
      "source_ref": "reference claim id or evidence pointer"
    }
  ],
  "passed_checks": [
    "claim — supported by source_ref"
  ],
  "minor_deductions": [
    "claim — verdict — cần web source/human label/freshness refresh"
  ],
  "major_deductions": [
    "claim — verdict — source_ref"
  ],
  "score_reasoning": "nêu số supported/unknown/minor/major và cap nếu có"
}
```

## Boundary Examples

See `reference.json` for durable anchors and boundary examples. Do not copy one-off generated answers into this metric file to force agreement.
