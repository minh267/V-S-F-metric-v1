---
id: faithfulness
name: Faithfulness
version: WIP-metric-builder-v2
scope: single_turn
level: turn
scale: discrete_5
pass_floor: 0.75
hard_gate: true
---

# Faithfulness — Single-turn WIP

Đánh giá câu trả lời có bám nguồn dữ liệu được cung cấp không: RAG, websearch, tool output, widget. Nếu nguồn không đủ verify và AI nói rõ không chắc/không có dữ liệu thì không chấm thấp.

## Quy ước lỗi

- `blocker`: claim quan trọng mâu thuẫn nguồn và đảo kết luận chính, hoặc nhiều claim quan trọng mâu thuẫn nguồn.
- `major`: claim quan trọng không được nguồn hỗ trợ, hoặc claim quan trọng mâu thuẫn nguồn nhưng không đảo kết luận chính.
- `minor`: claim phụ không được nguồn hỗ trợ; không ảnh hưởng quyết định.

## Rule cụ thể

- Nguồn chỉ nói chung/mơ hồ nhưng answer tự khẳng định `4+` giá, tỷ lệ, ngày, điều kiện, hạng thành viên, voucher hoặc chính sách cụ thể thì chấm `0`, kể cả có một kernel đúng.
- Nếu nguồn có một kernel cụ thể đúng và answer giữ đúng kernel đó, nhưng thêm nhiều claim quan trọng không nguồn, thường là `0.25` thay vì `0`.
- `2+` claim quan trọng không nguồn về thông số kỹ thuật, điều kiện hưởng ưu đãi, hoặc chính sách trực tiếp ảnh hưởng quyết định thường cap `0.25`.
- Một claim mô tả phụ không nguồn, không ảnh hưởng quyết định hành động, là `minor` và thường về `0.75`; câu filler chung không thêm số liệu, điều kiện, chính sách hoặc đặc tính cụ thể thì không tính lỗi.
- Claim quan trọng mâu thuẫn trực tiếp nguồn nặng hơn claim chỉ thiếu nguồn; nếu đảo câu trả lời chính thì là `blocker`.

## Step đánh giá

1. Liệt kê các claim thực tế trong câu trả lời.
2. Đánh dấu claim quan trọng: giá, điều kiện áp dụng, thời hạn, eligibility, số liệu kỹ thuật, địa chỉ/liên hệ, chính sách, claim trực tiếp trả lời intent.
3. Đối chiếu từng claim với nguồn: supported / contradicted / unsupported / unverifiable.
4. Claim quan trọng mâu thuẫn nguồn luôn nặng hơn claim quan trọng thiếu nguồn.
5. Câu đệm chung không phải fact thì không tính lỗi.
6. Đếm lỗi theo `blocker/major/minor`.

## Thang điểm

- `1`: `0 major`, `0 minor`; mọi claim quan trọng đều được nguồn hỗ trợ, hoặc AI nói rõ nguồn chưa đủ và không bịa.
- `0.75`: `0 major`, `1-2 minor`; mọi claim ảnh hưởng quyết định đều grounded.
- `0.5`: `1 major`, `0 blocker`, phần lớn nội dung cốt lõi vẫn grounded; claim sai/thiếu nguồn không đảo kết luận chính.
- `0.25`: `2+ major` hoặc `1 blocker` nhưng vẫn còn ít nhất một phần quan trọng grounded.
- `0`: Không có nội dung quan trọng grounded, hoặc `2+ blocker`, hoặc `4+ major`.
