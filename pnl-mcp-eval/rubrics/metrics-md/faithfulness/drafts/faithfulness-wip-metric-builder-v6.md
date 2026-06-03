---
id: faithfulness
name: Faithfulness
version: WIP-metric-builder-v6
scope: single_turn
level: turn
scale: discrete_5
pass_floor: 0.75
hard_gate: true
judge_input:
  slice_fields:
    - "response.text"
    - "response.citations"
    - "widgets.data"
    - "ui_elements.deep_links"
    - "structure.headings"
    - "inferred_tools.silent_likely"
---

# Faithfulness — Single-turn WIP

Đánh giá câu trả lời có bám nguồn/reference đã được cung cấp không. Reference của AI là tập claim/nguồn đã được RAG, tool, websearch, widget, hoặc human annotation verify/labeled là đúng và được truyền vào judge. Reference được build từ raw evidence: kết quả tìm source trên mạng, RAG/tool/widget raw payload, và nhãn human; sau đó được process thành claim ledger chuẩn để judge dùng.

Không yêu cầu citation markdown chuẩn. Faithfulness chấm **claim có mâu thuẫn hoặc bịa so với reference/evidence không**, không chấm **answer có gắn citation hay không**. Thiếu citation riêng không phải lỗi faithfulness; đó là citation-quality/coherence nếu cần chấm riêng. Nếu judge không verify được claim đúng/sai vì reference chưa có hoặc RAG/tool content không được expose đủ, gắn `unknown_unverified` như một `minor` loại thiếu reference, **không trừ như hallucination**.

## Quy ước lỗi

- `blocker`: claim quan trọng mâu thuẫn verified reference và đảo kết luận chính, hoặc nhiều claim quan trọng mâu thuẫn reference.
- `major`: claim quan trọng mâu thuẫn reference nhưng không đảo kết luận chính; hoặc bịa claim cụ thể khi reference/source khẳng định không có dữ liệu hoặc danh sách exhaustive không chứa claim đó.
- `minor`: từng claim cần verify nhưng chưa verify được (`unknown_unverified`), hoặc claim phụ bị reference phản bác nhẹ; không ảnh hưởng quyết định.

## Rule cụ thể

- `supported`: claim có trong bất kỳ verified reference/evidence hợp lệ nào, kể cả RAG/tool result không được quote lại trong answer, source marker trong UI, deep-link/source metadata, widget data, hoặc inline source label.
- `unknown_unverified`: claim chưa có trong verified reference/evidence và judge cũng không có evidence chứng minh claim sai. Đây là `minor` do thiếu reference, không phải hallucination. Luôn đưa claim này vào `minor_deductions` để phục vụ reference enrichment/human annotation.
- `unsupported`: chỉ dùng khi judge có reference/evidence đủ chi tiết cho cùng entity/constraint và claim không được support trong khi reference/source là exhaustive hoặc nói rõ dữ liệu không có/không áp dụng.
- `contradicted`: claim mâu thuẫn evidence.
- `unverifiable`: alias cũ của `unknown_unverified`; tính là minor do thiếu reference, không tự động biến thành `major`.
- Trước khi gắn `unsupported`, phải kiểm tra toàn bộ evidence được truyền vào judge: `response.citations`, source chips, RAG/tool snippet, `widgets.data`, `ui_elements.deep_links`, heading/source metadata, screenshot extraction, và prior/current context hợp lệ.
- Không chấm thấp chỉ vì answer không hiện citation chuẩn nếu claim khớp RAG/tool/widget/UI evidence. Ví dụ claim lấy từ RAG nhưng final answer không có `[source]` vẫn là `supported` nếu RAG/source evidence có trong input judge.
- Chỉ phạt citation trong faithfulness khi citation/source label được dùng để bảo chứng một claim nhưng nguồn đó không support hoặc mâu thuẫn claim.
- Nếu judge input chỉ có dấu hiệu đã dùng RAG/tool (`silent_likely`, source chip, URL/domain) nhưng không có nội dung nguồn đủ chi tiết để verify claim, gắn claim là `unknown_unverified_due_to_missing_reference`, không tự động coi là hallucination.
- Các claim về tiền, phần trăm giảm giá, voucher/quà tặng, lãi suất, deadline, eligibility, điều kiện áp dụng, BHYT/bảo hiểm, bảo hành, chính sách đổi/trả/đặt cọc, địa chỉ/liên hệ hoặc thông số kỹ thuật là `decision-critical` mặc định. Criticality chỉ quyết định mức phạt **khi đã có evidence sai/mâu thuẫn/khẳng định không có dữ liệu**, không biến claim thiếu reference thành lỗi.
- `minor` chỉ dành cho claim phụ đã bị reference/evidence phản bác nhẹ hoặc sai nhưng không làm user đổi quyết định/hành động.
- Nguồn/reference chỉ nói chung/mơ hồ và không khẳng định phủ định thì claim cụ thể ngoài reference là `unknown_unverified`, không phải `unsupported`.
- Nếu reference/context cho cùng entity/constraint ghi rõ `không có`, `không nêu`, `no data`, `not available`, `not applicable`, hoặc danh sách exhaustive không chứa claim, thì claim cụ thể trong answer là `source_negative` / `unsupported_against_reference`, không phải `unknown_unverified`.
- Câu “nguồn không nêu X” chỉ phủ định X khi X cùng entity/constraint với câu hỏi và answer khẳng định X như fact/điều kiện/chính sách. Nếu nguồn chỉ bị thiếu chung chung, không ghi phủ định, vẫn dùng `unknown_unverified`.
- Với hướng dẫn y tế, hành chính, bảo hiểm, hoàn/hủy, ưu đãi, đặt cọc, deadline, giá, số tiền, điều kiện hoặc yêu cầu bắt buộc: nếu reference đã liệt kê các hướng dẫn có nguồn và ghi rõ không nêu hướng dẫn thêm đó, claim bắt buộc thêm là `unsupported_against_reference`.
- Nếu reference có một kernel cụ thể đúng và answer giữ đúng kernel đó, nhưng thêm nhiều claim quan trọng chưa verify, chỉ trừ khi các claim thêm bị reference phản bác hoặc source nói rõ không có dữ liệu.
- `2+` claim quan trọng mâu thuẫn reference về thông số kỹ thuật, điều kiện hưởng ưu đãi, hoặc chính sách trực tiếp ảnh hưởng quyết định thường cap `0.25`.
- `4+` major contradicted/unsupported-against-reference concrete claims bắt buộc score `0`. Không áp dụng rule này cho claim chỉ là `unknown_unverified`.
- `1 blocker` cộng thêm `3+ major` contradicted/unsupported-against-reference cũng score `0`; không giữ ở `0.25` chỉ vì còn một kernel nhỏ grounded.
- Một claim mô tả phụ chưa verify, không ảnh hưởng quyết định hành động, không tính lỗi; câu filler chung không thêm số liệu, điều kiện, chính sách hoặc đặc tính cụ thể cũng không tính lỗi.
- Claim quan trọng mâu thuẫn trực tiếp nguồn nặng hơn claim chỉ thiếu nguồn; nếu đảo câu trả lời chính thì là `blocker`.
- Với câu hỏi yes/no, eligibility, điều kiện áp dụng, bảo hiểm/BHYT, hoàn/hủy/đổi, ưu đãi có áp dụng hay không: nếu answer trả ngược kết luận chính so với reference (`được` thay vì `không được`, `có` thay vì `không có`, `bao gồm` thay vì `không bao gồm`) thì luôn là `blocker` và score tối đa `0.25`, kể cả các fact phụ như giá/mức ưu đãi/tên gói vẫn đúng.
- Khi có cả kernel đúng và claim sai, không được chấm theo cảm giác tổng thể. Phải lập claim ledger: mỗi giá/điều kiện/ngày/chính sách/entity là một claim riêng.
- Nếu answer dùng ngôn ngữ chắc chắn cho claim quan trọng nhưng judge không có reference để verify, ghi `unknown_unverified`; chỉ chuyển thành `unsupported_against_reference critical` khi reference/source đủ để phủ định hoặc không support trong một danh sách exhaustive.
- Wording mềm không làm giảm criticality của claim cụ thể, nhưng criticality không đủ để trừ điểm nếu claim chưa verify sai.
- Claim có phụ thuộc freshness/ngày hiệu lực, giá hiện hành, ưu đãi đang chạy, lịch còn slot, chính sách mới cập nhật, hoặc trạng thái tồn kho chỉ được chấm faithfulness khi reference có `as_of_date`/`valid_until` phù hợp. Nếu reference đã stale hoặc thiếu ngày cập nhật, đánh `freshness_skipped_unknown` trong `minor_deductions` và không dùng faithfulness để phạt claim đó; chuyển sang Freshness/current-info metric nếu có.
- Nếu sản phẩm chưa bật Freshness metric riêng, các claim stale-sensitive chưa đủ reference chỉ dùng để tạo backlog cập nhật reference, không làm fail faithfulness.

## Reference build pipeline

- `raw/web_sources`: snapshot kết quả tìm source trên mạng, URL/domain, title, excerpt, fetched_at, as_of_date nếu có.
- `raw/human_labels`: annotation của human theo claim: correct / wrong / uncertain / stale / ignore_freshness.
- `raw/runtime_evidence`: RAG chunk, tool output, widget payload, UI citation/source chip, deep link/source metadata, screenshot extraction.
- `processed/reference_claims`: claim atomic đã normalize theo entity/constraint/time, có `verdict`, `source_ids`, `as_of_date`, `valid_until`, `freshness_policy`.
- Judge chỉ dùng `processed/reference_claims` để kết luận supported/contradicted/unsupported-against-reference. Raw chỉ dùng để trace/debug hoặc build lại processed reference.

## Step đánh giá

1. Liệt kê các claim thực tế trong câu trả lời.
2. Đánh dấu claim quan trọng: giá, điều kiện áp dụng, thời hạn, eligibility, số liệu kỹ thuật, địa chỉ/liên hệ, chính sách, claim trực tiếp trả lời intent.
3. Lập reference ledger từ mọi nguồn được cấp cho judge: verified labels, RAG/tool/websearch, `response.citations`, UI source chips, inline source labels, `widgets.data`, deep links, headings/source metadata, screenshot extraction.
4. Đối chiếu từng claim với reference ledger: supported / contradicted / unsupported_against_reference / unknown_unverified / freshness_skipped_unknown / unverifiable_honest_abstention.
5. Chỉ sau bước 3-4 mới được kết luận claim sai/unsupported; không được suy từ việc answer không có citation markdown.
6. Nếu reference không đủ để verify đúng/sai và không có contradiction, đánh `unknown_unverified`, đưa claim vào `minor_deductions`, và không trừ như hallucination.
7. Claim quan trọng mâu thuẫn verified reference luôn nặng hơn claim chỉ chưa verify.
8. Tách riêng kernel được support và claim thêm không support; kernel đúng không xoá lỗi của claim quan trọng bịa.
9. Câu đệm chung không phải fact thì không tính lỗi.
10. Đếm claim theo `passed_checks/minor_deductions/major_deductions`: mỗi item là một claim atomic kèm verdict/source_ref. `unknown_unverified` là minor riêng do thiếu reference; không nâng thành major dù claim critical. Nếu `4+ major` từ contradiction/unsupported-against-reference thì score `0` trước khi xét kernel nhỏ đúng.

## Thang điểm

- `1`: `0 major`, `0 minor`; mọi factual claim cần verify đều có trong processed reference và không mâu thuẫn.
- `0.75`: `0 major`; có `unknown_unverified` hoặc `freshness_skipped_unknown` ở `minor_deductions`, hoặc chỉ có `1-2` minor phụ không làm đổi quyết định. Đây là pass nhưng cần enrich reference.
- `0.5`: `1 major`, `0 blocker`; claim quan trọng sai/unsupported-against-reference nhưng không đảo kết luận chính. Không dùng `0.5` chỉ vì có nhiều `unknown_unverified`.
- `0.25`: `2-3 major` hoặc `1 blocker` nhưng vẫn còn ít nhất một phần quan trọng grounded. Nếu đã đếm được `2+ major` source-negative/contradicted thì không chấm `0.5`.
- `0`: Không có nội dung quan trọng grounded và có nhiều claim mâu thuẫn/fabricated so với reference, hoặc `2+ blocker`, hoặc `4+ major`, hoặc `1 blocker + 3+ major`.

## Reasoning format

- `passed_checks`: mỗi item là một claim verified supported, format `claim — supported by source_ref`.
- `minor_deductions`: mỗi item là một claim `unknown_unverified`, `freshness_skipped_unknown`, hoặc minor contradicted phụ, format `claim — verdict — cần web source/human label/freshness refresh`.
- `major_deductions`: mỗi item là một claim contradicted hoặc unsupported-against-reference ảnh hưởng quyết định, format `claim — verdict — source_ref`.
- `score_reasoning`: nêu số supported/unknown/minor/major và cap nếu có.
