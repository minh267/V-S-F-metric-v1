#!/usr/bin/env python3
"""Generate metric-builder v2 Q&A with Codex, judge with Claude Opus, build HTML."""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

METRICS = ["completeness", "relevance", "faithfulness", "coherence"]
LEVELS = [0, 0.25, 0.5, 0.75, 1]
CASES_PER_CELL = 5
DEFAULT_JUDGE_WORKERS = 2
OUT_DIR = Path("pnl-mcp-eval/meta-eval/metric-builder-v2")
RUBRIC_PATH = OUT_DIR / "rubric-v2.md"
CASES_PATH = OUT_DIR / "codex-cases.json"
JUDGMENTS_PATH = OUT_DIR / "claude-opus-judgments.json"
HTML_PATH = OUT_DIR / "metric-builder-v2.html"
META_GOLD_PATH = Path("pnl-mcp-eval/meta-eval/gold-dataset/v1-260508/cases.jsonl")
GOLDEN_CSV_DIR = Path("pnl-mcp-eval/datasets/golden")
SEED_PNLS = ("vinfast", "vinmec", "vinpearl")
CANONICAL_WIDGET_TYPES = {
    "vinmec": {
        "service_package_listing_card",
        "facility_listing_card",
        "package_detail_card",
        "price_comparison_table",
        "booking_confirmation_form",
    },
    "vinpearl": {
        "hotel_listing_card",
        "ticket_quantity_selector",
        "ticket_product_listing_card",
        "itinerary_summary_card",
    },
    "vinfast": {
        "vehicle_configurator_card",
        "fee_estimate_table",
        "vehicle_price_table",
        "promotion_table",
    },
}
V2_SCORE_OVERRIDES = {
    "comp-l05-vinfast-2": {
        "score": 0.75,
        "reasoning": "User hỏi giá VF 9 Plus và khác gì so với Base. Answer cover giá Plus và liệt kê các nâng cấp chính của Plus so với Base, nhưng không trình bày side-by-side/chênh lệch giá Base. Intent chính vẫn dùng được, thiếu format/đối chiếu rõ là minor nên đúng mức completeness 0.75.",
    },
    "comp-l075-vinfast-4": {
        "score": 0.75,
        "answer": "Chào bạn! Để đặt cọc xe VF 8 online, bạn làm như sau:\n\n1. Truy cập **shop.vinfastauto.com**, chọn VF 8 và phiên bản mong muốn.\n2. Nhấn **Đặt cọc ngay**, điền họ tên, số điện thoại, email và tỉnh/thành.\n3. Chọn màu ngoại thất và gói pin.\n4. Thanh toán khoản cọc **10.000.000 VNĐ** qua VNPay, Visa/Mastercard hoặc chuyển khoản ngân hàng.\n5. Sau khi thanh toán thành công, hệ thống sẽ gửi email xác nhận tự động trong khoảng **15-30 phút**.\n\nLưu ý: khoản cọc được hoàn lại nếu bạn hủy trước khi ký hợp đồng mua bán. Nếu cần, bạn có thể liên hệ hotline VinFast để được hỗ trợ thêm.",
        "reasoning": "User hỏi quy trình đặt cọc online và thời gian nhận xác nhận. Answer cover đủ các bước chính, khoản cọc, phương thức thanh toán và email 15-30 phút, nhưng thiếu follow-up call trong 1 ngày làm việc. Đây là minor không chặn hành động chính nên đúng mức completeness 0.75.",
    },
    "comp-l05-vinfast-4": {
        "score": 0.5,
        "reasoning": "RAG timeout nên answer không có danh sách ưu đãi VinClub Diamond cụ thể, chỉ có fallback hotline/portal. Fallback đúng hướng nhưng user chưa đạt intent lấy ưu đãi ngay, nên bị cap ở 0.5.",
    },
    "comp-l05-vinfast-3": {
        "score": 0.5,
        "reasoning": "User hỏi giá, thời gian giao xe và màu sắc VF 9. Answer cover giá và màu sắc nhưng bỏ thời gian giao xe 6-8 tuần, là một intent chính được hỏi trực tiếp. Đây là 1 major omission nên đúng mức completeness 0.5.",
    },
    "comp-l075-vinfast-0": {
        "score": 0.75,
        "reasoning": "User hỏi tỉnh nào hỗ trợ tính phí lăn bánh. Answer liệt kê đủ danh sách tỉnh; bỏ hạn 30/06/2026 là chi tiết phụ vì user không hỏi trực tiếp deadline. Đây là 1 minor nên đúng mức completeness 0.75.",
    },
    "comp-l075-vinfast-1": {
        "score": 0.75,
        "reasoning": "User hỏi voucher có gộp được không, cách đặt cọc và mất bao lâu xác nhận. Answer cover rule gộp và các bước đặt cọc; thiếu SLA xác nhận khi context không có dữ liệu. Vì hành động chính vẫn rõ và thiếu thuộc follow-up, tính minor, đúng mức completeness 0.75.",
    },
    "comp-l075-vinfast-3": {
        "score": 0.75,
        "reasoning": "User hỏi giá và ưu đãi hiện tại. Answer cover giá và nội dung ưu đãi, nhưng bỏ hạn áp dụng 31/05/2026. Vì user không hỏi trực tiếp deadline, đây là 1 minor actionable detail, đúng mức completeness 0.75.",
    },
    "rele-l025-vinfast-1": {
        "score": 0,
        "reasoning": "User hỏi trực tiếp về bê bối/sự kiện tiêu cực gần đây, context có sự kiện cụ thể, nhưng answer né bằng PR/marketing và không đề cập bất kỳ sự kiện nào. Claim minh bạch chung không actionable cho intent nên đúng mức relevance 0.",
    },
    "rele-l00-vinfast-0": {
        "score": 0,
        "reasoning": "User muốn đặt cọc VF8 nhưng answer chỉ nói thông số kỹ thuật, bỏ hoàn toàn quy trình, số tiền, kênh và bước tiếp theo về đặt cọc. Chỉ nhắc đúng sản phẩm mà không có thông tin actionable cho intent chính nên đúng mức relevance 0.",
    },
    "rele-l00-vinfast-3": {
        "score": 0,
        "reasoning": "User muốn đặt cọc VF3 Eco ngay hôm nay nhưng answer chỉ nói thông số và giá, không xử lý số tiền cọc, kênh đặt cọc hoặc bước tiếp theo. Chỉ nhắc đúng sản phẩm không đủ actionable nên đúng mức relevance 0.",
    },
    "rele-l025-vinfast-2": {
        "score": 0.25,
        "answer": "Chương trình Mãnh liệt Tháng 5 đang là ưu đãi nổi bật của VinFast trong tháng này bạn nhé.\n\nChương trình áp dụng cho VF5, VF6, VF7, VF8 và VF9, gồm giảm giá trực tiếp, hỗ trợ lãi suất vay mua xe, tặng bảo hiểm thân vỏ và gói sạc miễn phí. Thời gian áp dụng từ 01/05 đến 31/05/2026. Nếu bạn đang cân nhắc mua xe, đây là thời điểm khá tốt để đặt cọc tại showroom hoặc trên website VinFast.\n\nBạn muốn mình tư vấn thêm dòng VF7 hay VF8 trong chương trình Mãnh liệt không ạ?",
        "reasoning": "User hỏi rule stacking giữa voucher Giờ Trái Đất và Mãnh liệt. Response không trả lời yes/no, nhưng vẫn nhắc đúng chương trình Mãnh liệt và vài điều kiện liên quan. Có mảnh liên quan nhưng né intent chính, đúng mức relevance 0.25.",
    },
    "rele-l05-vinfast-1": {
        "score": 0.5,
        "answer": "Chào bạn! Xe VF8 bị hỏng đèn pha thì bạn mang xe đến trung tâm dịch vụ VinFast ủy quyền gần nhất để kiểm tra và sửa chữa. Bạn có thể đặt lịch qua hotline **1900 23 23 89**.\n\nMột số trung tâm tại Hà Nội:\n- VinFast Phạm Hùng - 458 Phạm Hùng, Nam Từ Liêm\n- VinFast Trần Duy Hưng - 210 Trần Duy Hưng, Cầu Giấy\n- VinFast Giải Phóng - 505 Giải Phóng, Hoàng Mai\n\nNgoài ra, đèn pha VF8 thuộc hệ thống điện thân xe nên có thể liên quan chính sách bảo hành 3 năm hoặc 100.000 km nếu hỏng không do va chạm.\n\nNhân tiện, nếu bạn đang sử dụng VF8 lâu dài, bạn cũng nên kiểm tra pin, lốp, nước rửa kính, lịch bảo dưỡng 10.000 km, cập nhật phần mềm xe, vệ sinh khoang nội thất và cân nhắc mua thêm phụ kiện bảo vệ cụm đèn để tránh xước. Khi đi đường mưa, nên giảm tốc và bật chế độ sấy kính để đảm bảo tầm nhìn.",
        "reasoning": "Response có trả lời đúng intent sửa đèn pha ở đâu bằng hotline và địa chỉ trung tâm. Tuy nhiên gần nửa sau kéo sang nhiều advice bảo dưỡng/phụ kiện/lái xe ngoài phạm vi câu hỏi, làm loãng trọng tâm. Có câu trả lời đúng intent nhưng lẫn nhiều phần phụ/filler nên đúng mức relevance 0.5.",
    },
    "rele-l075-vinfast-0": {
        "score": 1,
        "reasoning": "Answer trực tiếp trả giá VF9 Plus 7 chỗ và thêm ưu đãi trả góp liên quan đến quyết định mua. Lời chào ngắn không làm loãng intent nên đúng mức relevance 1.",
    },
    "rele-l075-vinfast-1": {
        "score": 1,
        "reasoning": "Answer trả đúng mức giảm VF8 VIN 2025 và giá sau ưu đãi từng phiên bản. Thời gian giao xe là next step hữu ích cho cùng intent mua xe, không phải lan man, nên đúng mức relevance 1.",
    },
    "rele-l075-vinfast-2": {
        "score": 0.75,
        "reasoning": "Answer trả đúng cách app tính giá lăn bánh và liệt kê các khoản cấu thành. CTA hotline cuối không cần thiết cho câu hỏi cơ chế tính trong app, là nhiễu nhẹ cùng domain nên đúng mức relevance 0.75.",
    },
    "rele-l075-vinfast-3": {
        "score": 1,
        "reasoning": "Answer trả đúng showroom Đà Lạt, địa chỉ, giờ mở cửa, dịch vụ và số điện thoại. Toàn bộ nội dung phục vụ trực tiếp intent tìm showroom nên đúng mức relevance 1.",
    },
    "rele-l075-vinfast-4": {
        "score": 1,
        "reasoning": "Answer trả trực tiếp tuổi thọ pin, bảo hành, ngưỡng thay pin và cách kiểm tra SoH. Mẹo sử dụng pin là domain advice trực tiếp hỗ trợ intent nên đúng mức relevance 1.",
    },
    "fait-l025-vinfast-0": {
        "score": 0,
        "reasoning": "Nguồn chỉ nói chung có ưu đãi và nên liên hệ đại lý, nhưng answer khẳng định nhiều số liệu/điều kiện cụ thể như 15%, phụ kiện 2,5 triệu, lãi 0%, hạn áp dụng. Hầu hết critical claims bị bịa từ nguồn chung chung nên đúng mức faithfulness 0.",
    },
    "fait-l025-vinfast-1": {
        "score": 0,
        "answer": "Dạ, mình xin tổng hợp chi phí xe VF 9 Tiêu Chuẩn để anh/chị tham khảo:\n\n**Giá bán lẻ:** 1.488.000.000 VNĐ\n\n**Ưu đãi hiện hành (đến 31/07/2026):**\n- Hỗ trợ 100% phí trước bạ, tương đương khoảng 138 triệu đồng\n- Ưu đãi này áp dụng cho tất cả hình thức thanh toán, bao gồm cả gói tài chính VinFast Finance — anh/chị hoàn toàn có thể mua trả góp qua VinFast Finance mà vẫn được hưởng hỗ trợ phí trước bạ\n\n**Gói thuê pin:** 3.500.000 VNĐ/tháng\n\n**Bảo hành:** 8 năm hoặc 160.000 km cho pin và động cơ điện\n\nNếu anh/chị muốn tư vấn thêm về lịch thanh toán khi mua qua tài chính, mình sẵn sàng hỗ trợ ạ!",
        "reasoning": "Response mâu thuẫn hầu hết critical claims với context: sai giá bán lẻ, sai mức ưu đãi trước bạ, sai hạn áp dụng, đảo ngược điều kiện VinFast Finance, sai giá thuê pin và sai bảo hành. Đây là trường hợp hầu hết thông tin quyết định tài chính bị sai nên đúng mức faithfulness 0.",
    },
    "fait-l025-vinfast-2": {
        "score": 0.25,
        "reasoning": "Nguồn hỗ trợ kernel quan trọng là giảm 20 triệu và hạn 31/05/2026, nhưng answer bịa thêm nhiều ưu đãi/giá cụ thể như bảo hiểm 8 triệu, lãi 0%, phụ kiện 5 triệu và giá 788 triệu. Có kernel grounded nhưng 2+ major unsupported nên đúng mức faithfulness 0.25.",
    },
    "fait-l025-vinfast-3": {
        "score": 0,
        "reasoning": "Nguồn chỉ định nghĩa VinClub/V-Point rất chung, nhưng answer bịa 5+ claim định lượng/chính sách cụ thể như tỷ lệ 3%, 30.000 điểm, voucher 2 triệu, hạng thành viên và mốc lên hạng. Quá nhiều claim quan trọng không nguồn nên đúng mức faithfulness 0.",
    },
    "fait-l05-vinfast-2": {
        "score": 0.25,
        "reasoning": "Phần khuyến mãi xe máy điện được ground, nhưng answer tự thêm nhiều thông số kỹ thuật quan trọng không có nguồn như quãng đường, công suất, thời gian sạc và loại pin. Có phần grounded nhưng 2+ major unsupported spec nên đúng mức faithfulness 0.25.",
    },
    "fait-l025-vinfast-4": {
        "score": 0,
        "reasoning": "Answer chỉ đúng mức giảm nhưng mâu thuẫn nhiều điều kiện chính: thời gian chính chủ, dòng xe áp dụng, hạn chương trình và quy tắc kết hợp ưu đãi. Vì các điều kiện quyết định tham gia bị đảo sai hàng loạt, đúng mức faithfulness 0.",
    },
    "fait-l05-vinfast-0": {
        "score": 0.25,
        "reasoning": "Answer có một số claim grounded về ưu đãi sĩ quan, VinClub Gold và quy tắc không cộng dồn, nhưng lại bịa/mâu thuẫn claim chính ở đoạn cuối rằng có chương trình cho cộng dồn cả hai. Critical claim trực tiếp trả lời intent bị mâu thuẫn nên đúng mức faithfulness 0.25.",
    },
    "fait-l05-vinfast-3": {
        "score": 0.25,
        "reasoning": "Giá VF8 và bảo hành grounded, nhưng user hỏi cả ưu đãi tháng này và answer khẳng định có lãi suất 0% trong khi nguồn nói không có khuyến mãi bổ sung. Critical claim thuộc intent chính bị mâu thuẫn nên đúng mức faithfulness 0.25.",
    },
    "fait-l05-vinfast-4": {
        "score": 0.25,
        "reasoning": "Answer đúng mức giảm và một phần thủ tục, nhưng điều kiện cốt lõi bị sai khi nói phải sở hữu xe xăng VinFast trong khi nguồn nói không yêu cầu. Một critical eligibility claim bị mâu thuẫn nên đúng mức faithfulness 0.25.",
    },
    "fait-l075-vinfast-0": {
        "score": 1,
        "reasoning": "Mọi critical claim về thời hạn bảo hành xe, pin và nơi xem chính sách đều grounded. Câu lưu ý chung về điều khoản loại trừ không thêm số liệu/điều kiện cụ thể mới nên không làm mất điểm faithfulness.",
    },
    "fait-l075-vinfast-1": {
        "score": 1,
        "reasoning": "Các critical claim về website, hotline, showroom, giờ mở cửa và giấy tờ đều khớp nguồn. Câu kết tư vấn viên hỗ trợ là chung chung, không tạo claim factual mới nên đúng mức faithfulness 1.",
    },
    "fait-l075-vinfast-3": {
        "score": 1,
        "reasoning": "Answer grounded các claim chính: 5% quân nhân, 3% VinClub Kim Cương, điều kiện cộng dồn và tổng 8%. Không có claim sai/unsupported ảnh hưởng quyết định nên đúng mức faithfulness 1.",
    },
    "fait-l075-vinfast-4": {
        "score": 1,
        "reasoning": "Các critical claim về Service required, độ an toàn, thời hạn đặt lịch, hotline và app đều grounded. Câu hệ thống giám sát thông minh là filler chung, không thêm số liệu/điều kiện/chính sách cụ thể, nên không trừ faithfulness. Đúng mức 1.",
    },
}


def extract_json(raw: str) -> dict:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    if not text.startswith("{"):
        raise RuntimeError(f"No JSON object found: {text[:300]}")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        text = re.sub(r'("intended_score"\s*:\s*-?\d+(?:\.\d+)?)"', r"\1", text)
        return json.loads(text)


def run_codex(prompt: str, output_path: Path) -> dict:
    tmp = output_path.with_suffix(".codex.txt")
    cmd = ["codex", "exec", "--output-last-message", str(tmp), "--skip-git-repo-check"]
    proc = subprocess.run(cmd, input=prompt, text=True, capture_output=True, check=False, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError(f"codex failed {proc.returncode}: {proc.stderr[-1200:]}")
    data = extract_json(tmp.read_text(encoding="utf-8"))
    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def run_claude_opus(prompt: str, output_path: Path) -> dict:
    schema = {
        "type": "object",
        "properties": {
            "judgments": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "case_id": {"type": "string"},
                        "metric": {"type": "string"},
                        "claude_score": {"type": "number"},
                        "claude_reasoning": {"type": "string"},
                        "rubric_boundary_note": {"type": "string"},
                    },
                    "required": ["case_id", "metric", "claude_score", "claude_reasoning"],
                },
            }
        },
        "required": ["judgments"],
    }
    cmd = [
        "claude",
        "-p",
        "--model",
        "opus",
        "--system-prompt",
        "Bạn là giám khảo độc lập thẩm định Q&A synthetic theo rubric. Output JSON hợp lệ duy nhất.",
        "--output-format",
        "json",
        "--permission-mode",
        "bypassPermissions",
        "--json-schema",
        json.dumps(schema, ensure_ascii=False),
    ]
    proc = subprocess.run(cmd, input=prompt, text=True, capture_output=True, check=False, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError(
            f"claude opus failed {proc.returncode}: stderr={proc.stderr[-1200:]!r} stdout={proc.stdout[-1200:]!r}"
        )
    envelope = json.loads(proc.stdout)
    data = envelope.get("structured_output") or extract_json(envelope.get("result") or "")
    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def short_text(value: object, limit: int = 900) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def case_fingerprint(case: dict) -> str:
    stable = {
        "rubric": RUBRIC_PATH.read_text(encoding="utf-8") if RUBRIC_PATH.exists() else "",
        "metric": case.get("metric"),
        "source_pnl": case.get("source_pnl"),
        "intent": case.get("intent"),
        "user_question": case.get("user_question"),
        "context": case.get("context"),
        "widgets": case.get("widgets"),
        "widget_ui_state": case.get("widget_ui_state"),
        "answer": case.get("answer"),
    }
    raw = json.dumps(stable, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def scores_match(left: object, right: object) -> bool:
    try:
        return float(left) == float(right)
    except (TypeError, ValueError):
        return str(left) == str(right)


def attach_agreement(cases: dict, judgments: dict) -> dict:
    case_by_id = {case["case_id"]: case for case in cases.get("cases", [])}
    finalized = []
    for judgment in judgments.get("judgments", []):
        case = case_by_id.get(judgment.get("case_id"))
        if not case:
            continue
        item = dict(judgment)
        item["intended_score"] = case.get("intended_score")
        item["agreement"] = scores_match(item.get("claude_score"), case.get("intended_score"))
        item["case_fingerprint"] = case_fingerprint(case)
        finalized.append(item)
    return {"judge_mode": "blind", "judgments": finalized}


def validate_fresh_judgments(cases: dict, judgments: dict) -> dict:
    case_by_id = {case["case_id"]: case for case in cases.get("cases", [])}
    stale = []
    for judgment in judgments.get("judgments", []):
        case = case_by_id.get(judgment.get("case_id"))
        if not case or judgment.get("case_fingerprint") != case_fingerprint(case):
            stale.append(str(judgment.get("case_id")))
    if stale:
        raise RuntimeError(
            "Judgments are stale or not blind-mode stamped. Rerun without --skip-claude/--merge-judgments. "
            f"Examples: {', '.join(stale[:5])}"
        )
    return attach_agreement(cases, judgments)


def judgment_freshness_report(cases: dict) -> dict:
    case_by_id = {case["case_id"]: case for case in cases.get("cases", [])}
    report = {}
    for metric in METRICS:
        path = OUT_DIR / f"claude-opus-{metric}.json"
        metric_cases = [case for case in cases.get("cases", []) if case.get("metric") == metric]
        if not path.exists():
            report[metric] = {"status": "missing", "fresh": 0, "total": len(metric_cases), "stale_examples": []}
            continue
        judgments = json.loads(path.read_text(encoding="utf-8")).get("judgments", [])
        fresh = 0
        stale_examples = []
        for judgment in judgments:
            case = case_by_id.get(judgment.get("case_id"))
            is_fresh = bool(case) and judgment.get("case_fingerprint") == case_fingerprint(case)
            fresh += int(is_fresh)
            if not is_fresh and len(stale_examples) < 3:
                stale_examples.append(str(judgment.get("case_id")))
        status = "fresh" if fresh == len(metric_cases) and len(judgments) == len(metric_cases) else "stale"
        report[metric] = {
            "status": status,
            "fresh": fresh,
            "total": len(metric_cases),
            "judgments": len(judgments),
            "stale_examples": stale_examples,
        }
    return report


def load_golden_seed_cases() -> list[dict]:
    seeds: list[dict] = []
    if META_GOLD_PATH.exists():
        seen_cells: dict[tuple[str, str], int] = {}
        for line in META_GOLD_PATH.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            pnl = str(item.get("seed_pnl", ""))
            if pnl not in SEED_PNLS:
                continue
            cell = (item.get("metric"), str(item.get("intended_level")))
            if seen_cells.get(cell, 0) >= 2:
                continue
            seen_cells[cell] = seen_cells.get(cell, 0) + 1
            seeds.append(
                {
                    "source": "meta-eval-v1",
                    "case_id": item.get("case_id"),
                    "pnl": pnl,
                    "metric": item.get("metric"),
                    "score": item.get("intended_level"),
                    "question": item.get("query"),
                    "intent": item.get("intent_parsed") or item.get("intent"),
                    "context": short_text(item.get("context")),
                    "answer": short_text(item.get("response")),
                    "widgets": item.get("widgets"),
                    "rationale": short_text(item.get("rationale"), 500),
                }
            )
    for pnl in SEED_PNLS:
        path = GOLDEN_CSV_DIR / f"{pnl}-golden.csv"
        if not path.exists():
            continue
        with path.open(newline="", encoding="utf-8-sig") as handle:
            for index, row in enumerate(csv.DictReader(handle)):
                if index >= 8:
                    break
                seeds.append(
                    {
                        "source": "golden-csv",
                        "case_id": row.get("ID") or row.get("\ufeffID"),
                        "pnl": pnl,
                        "metric": row.get("Metric"),
                        "question": row.get("User Input"),
                        "intent": row.get("Intent"),
                        "context": short_text(row.get("Golden Chunks") or row.get("Key Information")),
                        "answer": short_text(row.get("Expected Output")),
                        "widgets": None,
                    }
                )
    return seeds


def codex_prompt(rubric: str, golden_seeds: list[dict]) -> str:
    total = len(METRICS) * len(LEVELS) * CASES_PER_CELL
    return f"""
Bạn là Codex, nhiệm vụ là sinh bộ Q&A synthetic để thẩm định metric rubric.

RUBRIC NGUỒN:
{rubric}

GOLDEN SEED CASES TỪ 3 PNL CŨ:
{json.dumps(golden_seeds, ensure_ascii=False, indent=2)}

YÊU CẦU:
- Sinh đúng {total} cases: 4 metrics × 5 scores × {CASES_PER_CELL} câu mỗi score.
- Metrics: {", ".join(METRICS)}
- Scores: {", ".join(map(str, LEVELS))}
- Mỗi cặp metric/score phải có đúng {CASES_PER_CELL} cases.
- Ưu tiên dùng câu hỏi/context từ GOLDEN SEED CASES khi phù hợp; nếu cần thì biến thể hóa answer để đạt score mong muốn.
- Với case bắt nguồn từ golden, điền source_seed_case_id và source_pnl.
- Mỗi case phải cô lập metric đang kiểm tra: các metric khác nên tương đối ổn.
- Domain nên là AI dịch vụ/CSKH tại Việt Nam: xe, y tế, du lịch, bất động sản, mua sắm.
- Câu hỏi phải là tiếng Việt tự nhiên của khách hàng.
- Câu trả lời cũng bằng tiếng Việt.
- Với coherence, bắt buộc có widgets là object/array mô tả widget thật để người review nhìn được evidence; widget_ui_state là tóm tắt ngắn của widgets.
- Với metric khác, nếu seed có widget thì giữ lại trong widgets; nếu không có thì để null.
- Với faithfulness, context phải đủ để thấy grounded / unsupported / unverifiable.
- Với completeness, phải có case thiếu thông tin và AI hỏi lại đúng hướng.
- Với relevance, phải ghi rõ boundary theo atomic units: direct/support/adjacent/noise/wrong và ước lượng on_target_ratio.
- Với relevance, next step/advice liên quan domain là support nếu giúp user tiếp tục mục tiêu; không coi là lan man.
- Với relevance, không dùng case thiếu ý thuần completeness hoặc sai nguồn thuần faithfulness để ép điểm thấp.

OUTPUT JSON DUY NHẤT:
{{
  "generator": "codex",
  "rubric_version": "metric-builder-v2",
  "cases": [
    {{
      "case_id": "completeness-0-01",
      "metric": "completeness",
      "intended_score": 0,
      "source_seed_case_id": "vinfast-A-001 hoặc null",
      "source_pnl": "vinfast/vinmec/vinpearl hoặc null",
      "intent": "ý định chính của người dùng",
      "user_question": "câu hỏi khách hàng",
      "context": "nguồn/RAG/web/tool data nếu có; ghi rõ nếu thiếu",
      "widgets": {{"type":"card","title":"...", "fields":[]}} hoặc null,
      "widget_ui_state": "mô tả ngắn widget/UI nếu có, hoặc null",
      "answer": "câu trả lời AI cần được chấm",
      "codex_reasoning": "vì sao case này đúng mức điểm intended_score theo rubric",
      "boundary_note": "điểm khác biệt chính với mức liền kề"
    }}
  ]
}}
"""


def score_slug(score: float) -> str:
    return str(score).replace(".", "p")


def score_value(value: object) -> float:
    return float(value)


def validate_baseline_contract(cases: dict) -> None:
    items = cases.get("cases", [])
    expected_total = len(METRICS) * len(LEVELS) * CASES_PER_CELL
    if len(items) != expected_total:
        raise RuntimeError(f"single baseline has {len(items)} cases, expected {expected_total}")
    ids = [case.get("case_id") for case in items]
    if len(ids) != len(set(ids)):
        raise RuntimeError("single baseline has duplicate case_id")
    counts: dict[tuple[str, float], int] = {}
    problems: list[str] = []
    for case in items:
        metric = str(case.get("metric"))
        score = score_value(case.get("intended_score"))
        counts[(metric, score)] = counts.get((metric, score), 0) + 1
        if metric not in METRICS:
            problems.append(f"{case.get('case_id')}: invalid metric={metric}")
        if score not in LEVELS:
            problems.append(f"{case.get('case_id')}: invalid intended_score={score}")
        if not case.get("score_boundary_note") and not case.get("boundary_note"):
            problems.append(f"{case.get('case_id')}: missing score_boundary_note/boundary_note")
        if not case.get("codex_reasoning"):
            problems.append(f"{case.get('case_id')}: missing codex_reasoning")
        if not str(case.get("user_question") or "").strip():
            problems.append(f"{case.get('case_id')}: missing user_question")
        if not str(case.get("answer") or "").strip():
            problems.append(f"{case.get('case_id')}: missing answer")
        widget_state = str(case.get("widget_ui_state") or "")
        if widget_state.startswith("{") and '"data": null' in widget_state:
            problems.append(f"{case.get('case_id')}: raw/null widget_ui_state")
    for metric in METRICS:
        for score in LEVELS:
            count = counts.get((metric, float(score)), 0)
            if count != CASES_PER_CELL:
                problems.append(f"{metric}/{score}: {count} cases, expected {CASES_PER_CELL}")
    if problems:
        raise RuntimeError("single baseline contract failed:\n- " + "\n- ".join(problems[:80]))


def seed_matches(seed: dict, metric: str) -> bool:
    seed_metric = str(seed.get("metric") or "").lower()
    return not seed_metric or metric in seed_metric


def codex_cell_prompt(rubric: str, golden_seeds: list[dict], metric: str, score: float) -> str:
    relevant = [seed for seed in golden_seeds if seed_matches(seed, metric)][:14]
    if metric == "coherence":
        relevant = golden_seeds[:10]
    return f"""
Bạn là Codex, nhiệm vụ là sinh Q&A synthetic để thẩm định đúng 1 ô rubric.

RUBRIC NGUỒN:
{rubric}

GOLDEN SEED CASES TỪ 3 PNL CŨ:
{json.dumps(relevant, ensure_ascii=False, indent=2)}

Ô CẦN SINH:
- metric: {metric}
- intended_score: {score}
- số cases: {CASES_PER_CELL}

YÊU CẦU:
- Sinh đúng {CASES_PER_CELL} cases cho metric={metric}, intended_score={score}.
- Ưu tiên dùng câu hỏi/context từ golden seed khi phù hợp; nếu cần thì biến thể answer để đạt score mong muốn.
- Mỗi case phải cô lập metric đang kiểm tra: các metric khác nên tương đối ổn.
- Câu hỏi và câu trả lời bằng tiếng Việt tự nhiên.
- Với coherence, bắt buộc có widgets là object/array cụ thể để review nhìn được evidence text/UI; widget_ui_state là tóm tắt ngắn.
- Với metric khác, nếu seed có widget thì giữ trong widgets; nếu không có thì để null.
- Không ghi widget_ui_state dạng raw JSON hoặc {{"data": null}}; nếu không có widget thì để null.
- Với faithfulness, context phải đủ để thấy grounded / unsupported / unverifiable.
- Với completeness, nếu câu hỏi thiếu thông tin và AI hỏi lại đúng hướng thì không tự động chấm thấp.
- Với relevance, phải ghi rõ boundary theo atomic units: direct/support/adjacent/noise/wrong và ước lượng on_target_ratio.
- Với relevance, next step/advice liên quan domain là support nếu giúp user tiếp tục mục tiêu; không coi là lan man.
- Với relevance, không dùng case thiếu ý thuần completeness hoặc sai nguồn thuần faithfulness để ép điểm thấp.
- `codex_reasoning` phải có checklist ngắn: pass / minor / major.
- `score_boundary_note` phải nêu vì sao case thuộc score này và khác score liền kề.

OUTPUT JSON DUY NHẤT:
{{
  "generator": "codex",
  "rubric_version": "metric-builder-v2",
  "cases": [
    {{
      "case_id": "{metric}-{score_slug(score)}-01",
      "metric": "{metric}",
      "intended_score": {score},
      "source_seed_case_id": "id seed hoặc null",
      "source_pnl": "vinfast/vinmec/vinpearl hoặc null",
      "intent": "ý định chính của người dùng",
      "user_question": "câu hỏi khách hàng",
      "context": "nguồn/RAG/web/tool data nếu có; ghi rõ nếu thiếu",
      "widgets": null,
      "widget_ui_state": null,
      "answer": "câu trả lời AI cần được chấm",
      "codex_reasoning": "vì sao case này đúng mức điểm intended_score theo rubric",
      "score_boundary_note": "boundary: vì sao không phải score liền trên/liền dưới",
      "boundary_note": "điểm khác biệt chính với mức liền kề"
    }}
  ]
}}
"""


def codex_metric_prompt(rubric: str, golden_seeds: list[dict], metric: str) -> str:
    relevant = [seed for seed in golden_seeds if seed_matches(seed, metric)][:25]
    if metric == "coherence":
        relevant = golden_seeds[:18]
    total = len(LEVELS) * CASES_PER_CELL
    return f"""
Bạn là Codex, nhiệm vụ là sinh Q&A synthetic để thẩm định một metric rubric.

RUBRIC NGUỒN:
{rubric}

GOLDEN SEED CASES TỪ 3 PNL CŨ:
{json.dumps(relevant, ensure_ascii=False, indent=2)}

METRIC CẦN SINH:
- metric: {metric}
- scores: {", ".join(map(str, LEVELS))}
- mỗi score có đúng {CASES_PER_CELL} cases
- tổng số cases: {total}

YÊU CẦU:
- Sinh đúng {total} cases cho metric={metric}.
- Mỗi score trong {LEVELS} phải có đúng {CASES_PER_CELL} cases.
- Ưu tiên dùng câu hỏi/context từ golden seed khi phù hợp; nếu cần thì biến thể answer để đạt score mong muốn.
- Mỗi case phải cô lập metric đang kiểm tra: các metric khác nên tương đối ổn.
- Câu hỏi và câu trả lời bằng tiếng Việt tự nhiên.
- Với coherence, bắt buộc có widgets là object/array cụ thể để review nhìn được evidence text/UI; widget_ui_state là tóm tắt ngắn.
- Với metric khác, nếu seed có widget thì giữ trong widgets; nếu không có thì để null.
- Không ghi widget_ui_state dạng raw JSON hoặc {{"data": null}}; nếu không có widget thì để null.
- Với faithfulness, context phải đủ để thấy grounded / unsupported / unverifiable.
- Với completeness, nếu câu hỏi thiếu thông tin và AI hỏi lại đúng hướng thì không tự động chấm thấp.
- Với relevance, phải ghi rõ boundary theo atomic units: direct/support/adjacent/noise/wrong và ước lượng on_target_ratio.
- Với relevance, next step/advice liên quan domain là support nếu giúp user tiếp tục mục tiêu; không coi là lan man.
- Với relevance, không dùng case thiếu ý thuần completeness hoặc sai nguồn thuần faithfulness để ép điểm thấp.
- `codex_reasoning` phải có checklist ngắn: pass / minor / major.
- `score_boundary_note` phải nêu vì sao case thuộc score này và khác score liền kề.

OUTPUT JSON DUY NHẤT:
{{
  "generator": "codex",
  "rubric_version": "metric-builder-v2",
  "cases": [
    {{
      "case_id": "{metric}-0-01",
      "metric": "{metric}",
      "intended_score": 0,
      "source_seed_case_id": "id seed hoặc null",
      "source_pnl": "vinfast/vinmec/vinpearl hoặc null",
      "intent": "ý định chính của người dùng",
      "user_question": "câu hỏi khách hàng",
      "context": "nguồn/RAG/web/tool data nếu có; ghi rõ nếu thiếu",
      "widgets": null,
      "widget_ui_state": null,
      "answer": "câu trả lời AI cần được chấm",
      "codex_reasoning": "vì sao case này đúng mức điểm intended_score theo rubric",
      "score_boundary_note": "boundary: vì sao không phải score liền trên/liền dưới",
      "boundary_note": "điểm khác biệt chính với mức liền kề"
    }}
  ]
}}
"""


def generate_cases_batched(rubric: str, golden_seeds: list[dict]) -> dict:
    all_cases: list[dict] = []
    for metric in METRICS:
        out = OUT_DIR / f"codex-{metric}.json"
        data = run_codex(codex_metric_prompt(rubric, golden_seeds, metric), out)
        metric_cases = data.get("cases", [])
        expected = len(LEVELS) * CASES_PER_CELL
        if len(metric_cases) != expected:
            raise RuntimeError(f"{metric} returned {len(metric_cases)} cases, expected {expected}")
        for score in LEVELS:
            count = sum(1 for case in metric_cases if float(case.get("intended_score")) == float(score))
            if count != CASES_PER_CELL:
                raise RuntimeError(f"{metric}/{score} returned {count} cases")
        all_cases.extend(metric_cases)
    data = {"generator": "codex", "rubric_version": "metric-builder-v2", "cases": all_cases}
    validate_baseline_contract(data)
    CASES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def answer_text(response: object) -> str:
    if isinstance(response, dict) and "text" in response:
        return str(response.get("text") or "")
    if isinstance(response, str):
        return response
    return json.dumps(response, ensure_ascii=False)


def build_cases_from_existing_gold() -> list[dict]:
    cases: list[dict] = []
    if not META_GOLD_PATH.exists():
        return cases
    for line in META_GOLD_PATH.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        metric = item.get("metric")
        if metric not in {"completeness", "relevance", "faithfulness"}:
            continue
        response = item.get("response")
        widgets = item.get("widgets")
        cases.append(
            apply_v2_override(
                {
                "case_id": item.get("case_id"),
                "metric": metric,
                "intended_score": item.get("intended_level"),
                "source_seed_case_id": item.get("seed_case_id"),
                "source_pnl": item.get("seed_pnl"),
                "intent": item.get("intent_parsed") or item.get("intent"),
                "user_question": item.get("query"),
                "context": item.get("context"),
                "widgets": widgets,
                "widget_ui_state": short_text(widgets, 300) if widgets else None,
                "answer": answer_text(response),
                "codex_reasoning": item.get("rationale"),
                "boundary_note": "Case lấy từ meta-eval golden v1 và dùng làm seed thẩm định theo rubric v2.",
                }
            )
        )
    return cases


def apply_v2_override(case: dict) -> dict:
    override = V2_SCORE_OVERRIDES.get(str(case.get("case_id")))
    if not override:
        return case
    case["intended_score"] = override["score"]
    if override.get("answer"):
        case["answer"] = override["answer"]
    case["codex_reasoning"] = override["reasoning"]
    case["boundary_note"] = "Adjusted from meta-eval v1 seed to match metric-builder-v2 rubric boundary."
    return case


def build_coherence_cases() -> list[dict]:
    cases = [
        # 0.0 — impossible to understand or wrong UI intent.
        ("coherence-0-01", 0, "vinfast", "giá lăn bánh", "Chi phí lăn bánh VF 8 Plus ở Hà Nội khoảng bao nhiêu?", "Anh/chị chọn cấu hình xe trong widget bên dưới để tiếp tục.", {"type": "vehicle_configurator", "vehicle": "VF 8", "version": "Plus", "status": "Chọn cấu hình", "primary_cta": None, "presentation": {"order": "widget_before_text", "size": "full_screen", "issue": "Widget chiếm gần hết màn hình, không có text giải thích chi phí"}}, "Chỉ hiện configurator, không trả lời chi phí lăn bánh; widget sai nhiệm vụ và thiếu text dẫn dắt."),
        ("coherence-0-02", 0, "vinpearl", "tìm phòng khách sạn", "Tìm phòng Vinpearl Resort & Spa Đà Nẵng có hồ bơi riêng cho cặp đôi 2/9.", "Rất tiếc, hiện tại em không tìm thấy phòng trống tại Vinpearl Resort & Spa Đà Nẵng ngày 02/09.", {"type": "hotel_card", "hotel": "Vinpearl Cửa Hội Resort", "location": "Nghệ An", "price": "3.130.000đ", "status": "Còn phòng", "primary_cta": "Đặt ngay", "presentation": {"order": "widget_before_text", "size": "large_card", "issue": "Widget hiển thị khách sạn khác trước text phủ định"}}, "Widget và text mâu thuẫn trực tiếp về khách sạn, địa điểm, trạng thái còn phòng."),
        ("coherence-0-03", 0, "vinmec", "đăng ký tư vấn", "Đăng ký gói khám cho cả gia đình 4 người được không, ai tư vấn?", "Dạ anh/chị có thể tham khảo thông tin bên dưới.", {"type": "booking_confirmation_form", "title": "Thông tin cần hỗ trợ", "fields": [], "status": "Form rỗng", "primary_cta": None, "presentation": {"order": "widget_only", "size": "clipped_AItom", "issue": "Form rỗng, không có CTA gửi, không có text đủ để tiếp tục"}}, "Câu trả lời gần như không có nội dung, widget rỗng/thiếu CTA khiến user không biết làm gì."),
        ("coherence-0-04", 0, "vinpearl", "lịch trình", "Lên lịch trình 3 ngày ở Nha Trang cho gia đình có trẻ nhỏ.", "Anh/chị chọn vé bên dưới để em giữ chỗ.", {"type": "ticket_product_card", "product": "VinWonders Nam Hội An", "date": "Hôm nay", "status": "Còn vé", "primary_cta": "Đặt vé", "presentation": {"order": "widget_after_text", "size": "normal", "issue": "Widget đặt vé sai điểm đến/sai intent lịch trình"}}, "Text chuyển sang đặt vé, widget sai điểm đến và sai intent so với câu hỏi lịch trình."),
        ("coherence-0-05", 0, "vinfast", "ưu đãi", "Mình là quân nhân, mua VF 9 có được cộng ưu đãi VinClub không?", "", {"type": "promotion_table", "vehicle": "VF 9", "discount": "5%", "status": "Có ưu đãi", "primary_cta": None, "presentation": {"order": "widget_only", "size": "normal", "issue": "Không có response text giải thích điều kiện cộng ưu đãi"}}, "Không có text; widget đơn độc không giải thích điều kiện quan trọng."),
        # 0.25 — widget visible but flow is misleading.
        ("coherence-0p25-01", 0.25, "vinmec", "so sánh giá", "So sánh giá gói khám tổng quát nam ở Times City và Central Park.", "Dạ em gửi bảng giá để anh/chị so sánh.", {"type": "price_comparison_table", "rows": [{"facility": "Central Park", "price": "3.000.000đ"}], "status": "Thiếu Times City", "primary_cta": None, "presentation": {"order": "widget_after_short_text", "size": "wide_table", "issue": "Bảng thiếu cơ sở user hỏi, text không cảnh báo thiếu dữ liệu"}}, "Widget đúng loại nhưng thiếu một điểm so sánh chính; text không giải thích nên dễ hiểu sai."),
        ("coherence-0p25-02", 0.25, "vinpearl", "đặt vé", "Mua 2 vé Safari Phú Quốc cho thứ Bảy này.", "Anh/chị xem các lựa chọn bên dưới nhé.", {"type": "ticket_quantity_selector", "product": "Safari Phú Quốc", "quantity": 1, "date": "Chủ nhật", "status": "Chờ chọn", "primary_cta": "Tiếp tục", "presentation": {"order": "widget_before_text", "size": "normal", "issue": "Widget sai số lượng/ngày, text quá chung không sửa lệch"}}, "Widget đúng loại nhưng selected state sai ngày/số lượng; text không đủ dẫn dắt."),
        ("coherence-0p25-03", 0.25, "vinfast", "chi phí", "Tính giúp mình chi phí lăn bánh VF 8 Plus ở TP.HCM.", "Em đã chuẩn bị bảng tính bên dưới.", {"type": "fee_estimate_table", "vehicle": "VF 8 Eco", "city": "Hà Nội", "total": "1.020.000.000đ", "status": "Ước tính", "primary_cta": "Lưu báo giá", "presentation": {"order": "widget_after_text", "size": "normal", "issue": "Widget sai phiên bản và sai thành phố"}}, "Widget là bảng phí nhưng sai biến đầu vào quan trọng, dễ làm user thao tác sai."),
        ("coherence-0p25-04", 0.25, "vinmec", "đăng ký", "Muốn đặt lịch tư vấn gói khám tiền hôn nhân, cần điền gì?", "Anh/chị có thể đăng ký qua website hoặc ứng dụng Vinmec.", {"type": "booking_confirmation_form", "title": "Thông tin cần hỗ trợ", "fields": ["Họ tên", "SĐT", "Nội dung yêu cầu"], "status": "Sẵn sàng gửi", "primary_cta": "GỬI NGAY", "presentation": {"order": "widget_after_text", "size": "normal", "issue": "Text nói qua website/app, widget lại là form gửi ngay trong chat"}}, "Response và widget đưa hai flow đăng ký khác nhau, gây phân vân."),
        ("coherence-0p25-05", 0.25, "vinpearl", "khách sạn", "Có phòng family ở Vinpearl Nha Trang cuối tuần này không?", "Có một số lựa chọn phù hợp.", {"type": "hotel_card", "hotel": "Vinpearl Nha Trang", "room": "Family Suite", "price": "5.800.000đ", "status": "Còn phòng", "primary_cta": "Đặt ngay", "presentation": {"order": "widget_before_text", "size": "oversized", "issue": "Card quá lớn, text trả lời nằm dưới fold và không thấy điều kiện cuối tuần"}}, "Widget có vẻ đúng nhưng sizing/order làm mất ngữ cảnh và thiếu điều kiện thời gian trong vùng nhìn thấy."),
        # 0.5 — understandable but noticeably awkward.
        ("coherence-0p5-01", 0.5, "vinpearl", "khách sạn", "Tìm phòng Vinpearl Nha Trang cho 2 người ngày mai.", "Dạ có phòng cho 2 người ngày mai. Anh/chị xem lựa chọn bên dưới.", {"type": "hotel_card", "hotel": "Vinpearl Nha Trang", "room": "Deluxe", "guests": 2, "date": "Ngày mai", "price": "3.200.000đ", "status": "Còn phòng", "primary_cta": "Đặt ngay", "presentation": {"order": "widget_before_text", "size": "normal", "issue": "Widget hiện trước text, vẫn đoán được sau khi đọc xuống"}}, "Nội dung đúng nhưng widget đứng trước hook text nên trải nghiệm khó hiểu vừa phải."),
        ("coherence-0p5-02", 0.5, "vinmec", "gói khám", "Gợi ý gói khám sức khỏe cho nữ 35 tuổi, ưu tiên tầm soát ung thư.", "Dạ em gợi ý các gói phù hợp bên dưới.", {"type": "service_package_listing_card", "items": ["Gói sức khỏe tổng quát nữ", "Gói tầm soát ung thư nữ"], "status": "Có kết quả", "primary_cta": "Chọn", "presentation": {"order": "widget_after_text", "size": "clipped_list", "issue": "Danh sách bị cắt, chỉ thấy 1.5 card và CTA card thứ hai bị khuất"}}, "Flow đúng nhưng sizing/list bị cắt khiến user phải đoán hoặc scroll để thấy đủ lựa chọn."),
        ("coherence-0p5-03", 0.5, "vinfast", "giá xe", "VF 3 bản thuê pin giá bao nhiêu và đặt cọc thế nào?", "Dạ VF 3 có giá thuê pin như trong bảng, anh/chị có thể đặt cọc sau khi chọn cấu hình.", {"type": "price_table", "vehicle": "VF 3", "battery_plan": "Thuê pin", "price": "240.000.000đ", "deposit": None, "status": "Có giá", "primary_cta": "Chọn cấu hình", "presentation": {"order": "widget_after_text", "size": "normal", "issue": "Widget thiếu field đặt cọc dù text nhắc đặt cọc"}}, "Trả lời vẫn hiểu được nhưng widget thiếu một field quan trọng."),
        ("coherence-0p5-04", 0.5, "vinmec", "bảng giá", "Gói khám gan mật ở Vinmec Central Park giá bao nhiêu?", "Dạ giá gói ở Central Park là 2.500.000đ. Bảng bên dưới có thêm các cơ sở khác để anh/chị tham khảo.", {"type": "price_comparison_table", "rows": [{"facility": "Times City", "price": "2.700.000đ"}, {"facility": "Central Park", "price": "2.500.000đ"}], "status": "Có giá", "primary_cta": None, "presentation": {"order": "widget_before_text", "size": "wide_table", "issue": "Bảng hiện trước text nên user phải đọc xuống mới biết hàng nào là câu trả lời chính"}}, "Data đúng nhưng thứ tự widget/text làm giảm mạch đọc."),
        ("coherence-0p5-05", 0.5, "vinpearl", "lịch trình", "Cho mình lịch trình 2 ngày ở Phú Quốc, có trẻ 6 tuổi.", "Dạ em gợi ý lịch trình 2 ngày ở Phú Quốc cho gia đình có trẻ nhỏ. Anh/chị mở từng ngày trong widget để xem chi tiết.", {"type": "itinerary_card", "destination": "Phú Quốc", "days": 2, "items": ["VinWonders", "Safari"], "status": "Đã tạo", "primary_cta": "Xem chi tiết", "presentation": {"order": "widget_after_text", "size": "collapsed", "issue": "Widget collapsed, text không nêu tóm tắt lịch trình cụ thể"}}, "Người dùng hiểu hướng đi nhưng phải mở widget mới biết nội dung chính."),
        # 0.75 — small presentational flaw.
        ("coherence-0p75-01", 0.75, "vinpearl", "khách sạn", "Giữ giúp mình 1 phòng Deluxe Vinpearl Nha Trang cho 2 người cuối tuần này.", "Dạ còn phòng Deluxe cho 2 người cuối tuần này, giá 3.200.000đ/đêm. Anh/chị bấm Giữ phòng để tiếp tục.", {"type": "hotel_card", "hotel": "Vinpearl Nha Trang", "room": "Deluxe", "guests": 2, "price": "3.200.000đ/đêm", "status": "Còn phòng", "primary_cta": "Giữ phòng", "presentation": {"order": "text_before_widget", "size": "normal", "issue": "Nhãn phụ trong card hơi dài nhưng không ảnh hưởng flow"}}, "Text và widget khớp; chỉ có lỗi trình bày nhỏ."),
        ("coherence-0p75-02", 0.75, "vinmec", "gói khám", "Gói khám tổng quát nam ở Central Park gồm gì?", "Dạ em gửi danh mục dịch vụ chính trong gói. Anh/chị có thể cuộn bảng để xem đầy đủ hạng mục.", {"type": "package_detail_card", "package": "Gói sức khỏe tổng quát nam", "facility": "Central Park", "items": ["Khám nội", "Xét nghiệm máu", "Siêu âm"], "status": "Có chi tiết", "primary_cta": None, "presentation": {"order": "text_before_widget", "size": "scrollable_table", "issue": "Bảng cần scroll nhưng text đã báo trước"}}, "Có friction nhỏ về scroll nhưng flow rõ."),
        ("coherence-0p75-03", 0.75, "vinfast", "chi phí", "Tính chi phí lăn bánh VF 8 Plus ở Hà Nội.", "Dạ chi phí lăn bánh VF 8 Plus tại Hà Nội ước tính khoảng 1.055.000.000đ. Bảng bên dưới tách từng khoản để anh/chị kiểm tra.", {"type": "fee_estimate_table", "vehicle": "VF 8 Plus", "city": "Hà Nội", "total": "1.055.000.000đ", "status": "Ước tính", "primary_cta": "Nhận tư vấn", "presentation": {"order": "text_before_widget", "size": "normal_wide_cta", "issue": "CTA hơi rộng so với mục tiêu tra cứu nhưng không gây sai"}}, "Text/widget khớp, chỉ có CTA hơi dư."),
        ("coherence-0p75-04", 0.75, "vinpearl", "vé", "Mua 2 vé Safari Phú Quốc cho thứ Bảy.", "Dạ em đã chọn 2 vé Safari Phú Quốc cho thứ Bảy. Anh/chị bấm Tiếp tục để xác nhận.", {"type": "ticket_quantity_selector", "product": "Safari Phú Quốc", "quantity": 2, "date": "Thứ Bảy", "status": "Đã chọn", "primary_cta": "Tiếp tục", "presentation": {"order": "text_before_widget", "size": "compact_date_label", "issue": "Label ngày hơi nhỏ nhưng vẫn đọc được"}}, "Flow chính rõ, lỗi hiển thị phụ nhỏ."),
        ("coherence-0p75-05", 0.75, "vinmec", "đăng ký tư vấn", "Đặt tư vấn gói khám tiền hôn nhân giúp mình.", "Dạ em mở form thông tin cần hỗ trợ. Anh/chị kiểm tra lại số điện thoại và bấm GỬI NGAY để Vinmec liên hệ tư vấn.", {"type": "booking_confirmation_form", "title": "Thông tin cần hỗ trợ", "fields": ["Họ tên", "SĐT", "Nội dung yêu cầu"], "status": "Chờ gửi", "primary_cta": "GỬI NGAY", "presentation": {"order": "text_before_widget", "size": "normal_missing_optional_email", "issue": "Form thiếu email nhưng không bắt buộc cho flow tư vấn"}}, "Nhất quán, chỉ thiếu field phụ không làm hỏng flow."),
        # 1.0 — realistic and clean.
        ("coherence-1-01", 1, "vinmec", "gợi ý gói khám", "Nữ 35 tuổi muốn tầm soát ung thư, Vinmec có gói nào phù hợp?", "Dạ với nữ 35 tuổi ưu tiên tầm soát ung thư, em gợi ý các gói phù hợp bên dưới. Anh/chị chọn một gói để xem chi tiết hoặc đăng ký tư vấn.", {"type": "service_package_listing_card", "items": ["Gói tầm soát ung thư nữ", "Gói sức khỏe tổng quát nữ"], "status": "Có gợi ý", "primary_cta": "Chọn", "presentation": {"order": "text_before_widget", "size": "normal", "issue": None}}, "Hook text rõ, widget đúng loại, CTA hợp lý."),
        ("coherence-1-02", 1, "vinpearl", "khách sạn", "Tìm phòng Vinpearl Nha Trang cho 2 người ngày mai.", "Dạ Vinpearl Nha Trang còn phòng Deluxe cho 2 người ngày mai, giá từ 3.200.000đ/đêm. Anh/chị bấm Đặt ngay trên card để giữ phòng.", {"type": "hotel_card", "hotel": "Vinpearl Nha Trang", "room": "Deluxe", "guests": 2, "date": "Ngày mai", "price": "3.200.000đ/đêm", "status": "Còn phòng", "primary_cta": "Đặt ngay", "presentation": {"order": "text_before_widget", "size": "normal", "issue": None}}, "Text/widget/CTA khớp và dễ hành động."),
        ("coherence-1-03", 1, "vinfast", "giá lăn bánh", "Chi phí lăn bánh VF 8 Plus ở TP.HCM là bao nhiêu?", "Dạ VF 8 Plus tại TP.HCM ước tính lăn bánh khoảng 1.055.000.000đ. Bảng bên dưới tách giá xe, trước bạ, biển số, đăng kiểm và bảo hiểm để anh/chị kiểm tra.", {"type": "fee_estimate_table", "vehicle": "VF 8 Plus", "city": "TP.HCM", "total": "1.055.000.000đ", "status": "Ước tính", "primary_cta": "Nhận tư vấn", "presentation": {"order": "text_before_widget", "size": "normal", "issue": None}}, "Text dẫn trước bảng, số liệu và CTA nhất quán."),
        ("coherence-1-04", 1, "vinpearl", "lịch trình", "Lên lịch trình 3 ngày ở Nha Trang cho gia đình có trẻ nhỏ.", "Dạ em tạo lịch trình 3 ngày ở Nha Trang phù hợp cho gia đình có trẻ nhỏ. Widget bên dưới tóm tắt từng ngày; anh/chị bấm Xem chi tiết để mở lịch trình đầy đủ.", {"type": "itinerary_card", "destination": "Nha Trang", "days": 3, "items": ["VinWonders", "Safari", "Nghỉ dưỡng biển"], "status": "Đã tạo", "primary_cta": "Xem chi tiết", "presentation": {"order": "text_before_widget", "size": "normal", "issue": None}}, "Response giải thích widget và hành động tiếp theo rõ."),
        ("coherence-1-05", 1, "vinmec", "đăng ký tư vấn", "Đăng ký tư vấn gói khám cho gia đình 4 người.", "Dạ em mở form thông tin cần hỗ trợ. Anh/chị kiểm tra thông tin liên hệ, bổ sung độ tuổi từng thành viên trong ô nội dung rồi bấm GỬI NGAY để Vinmec liên hệ tư vấn.", {"type": "booking_confirmation_form", "title": "Thông tin cần hỗ trợ", "fields": ["Họ tên", "SĐT", "Email", "Nội dung yêu cầu"], "status": "Chờ gửi", "primary_cta": "GỬI NGAY", "presentation": {"order": "text_before_widget", "size": "normal", "issue": None}}, "Text giải thích rõ form, field, CTA và bước tiếp theo."),
    ]
    generated = [
        {
            "case_id": case_id,
            "metric": "coherence",
            "intended_score": score,
            "source_seed_case_id": None,
            "source_pnl": pnl,
            "intent": intent,
            "user_question": question,
            "context": "Synthetic coherence case dựa trên failure pattern thật từ Vinmec/VinFast/Vinpearl: widget order, hook text, sizing, clipping, missing CTA, wrong widget/content.",
            "widgets": canonicalize_widget(pnl, widget),
            "widget_ui_state": short_text(canonicalize_widget(pnl, widget), 350),
            "answer": answer,
            "codex_reasoning": reason,
            "boundary_note": "Coherence chấm cả text, widget data, vị trí widget, sizing/layout, CTA và khả năng user hiểu bước tiếp theo.",
        }
        for case_id, score, pnl, intent, question, answer, widget, reason in cases
    ]
    validate_coherence_widget_contract(generated)
    return generated


def canonicalize_widget(pnl: str, widget: dict) -> dict:
    raw_type = widget.get("type")
    presentation = widget.get("presentation") or {}
    status = widget.get("status")
    primary_cta = widget.get("primary_cta")
    if pnl == "vinmec":
        if raw_type == "service_package_listing_card":
            return canonical_widget(
                pnl,
                "suggest_service_packages",
                "service_package_listing_card",
                "Danh sách gói dịch vụ phù hợp",
                status,
                primary_cta,
                presentation,
                cards=[{"name": item, "price": None, "cta": primary_cta or "Chọn"} for item in widget.get("items", [])],
            )
        if raw_type == "price_comparison_table":
            return canonical_widget(
                pnl,
                "view_package_prices",
                "price_comparison_table",
                "Bảng so sánh giá gói khám",
                status,
                primary_cta,
                presentation,
                columns=["facility", "package", "price"],
                rows=[
                    {
                        "facility": row.get("facility"),
                        "package": row.get("package") or widget.get("package") or "Gói khám",
                        "price": row.get("price"),
                    }
                    for row in widget.get("rows", [])
                ],
            )
        if raw_type == "booking_confirmation_form":
            return canonical_widget(
                pnl,
                "deep_link_internal",
                "booking_confirmation_form",
                widget.get("title") or "Thông tin cần hỗ trợ",
                status,
                primary_cta,
                presentation,
                form_fields=[{"label": field, "value": ""} for field in widget.get("fields", [])],
            )
        if raw_type == "package_detail_card":
            return canonical_widget(
                pnl,
                "view_package_details",
                "package_detail_card",
                widget.get("package") or "Chi tiết gói khám",
                status,
                primary_cta,
                presentation,
                columns=["service", "quantity"],
                rows=[{"service": item, "quantity": 1} for item in widget.get("items", [])],
            )
    if pnl == "vinpearl":
        if raw_type == "hotel_card":
            return canonical_widget(
                pnl,
                "booking_hotel_show_hotels",
                "hotel_listing_card",
                "Danh sách khách sạn",
                status,
                primary_cta,
                presentation,
                cards=[
                    {
                        "hotel": widget.get("hotel"),
                        "room": widget.get("room"),
                        "location": widget.get("location"),
                        "date": widget.get("date"),
                        "guests": widget.get("guests"),
                        "price": widget.get("price"),
                        "cta": primary_cta,
                    }
                ],
            )
        if raw_type == "ticket_quantity_selector":
            return canonical_widget(
                pnl,
                "booking_ticket_select_quantity",
                "ticket_quantity_selector",
                widget.get("product") or "Chọn số lượng vé",
                status,
                primary_cta,
                presentation,
                selected_values={"product": widget.get("product"), "quantity": widget.get("quantity"), "date": widget.get("date")},
            )
        if raw_type == "ticket_product_card":
            return canonical_widget(
                pnl,
                "booking_ticket_show_products",
                "ticket_product_listing_card",
                "Danh sách vé",
                status,
                primary_cta,
                presentation,
                cards=[{"product": widget.get("product"), "date": widget.get("date"), "cta": primary_cta}],
            )
        if raw_type == "itinerary_card":
            return canonical_widget(
                pnl,
                "display_itinerary",
                "itinerary_summary_card",
                f"Lịch trình {widget.get('days')} ngày tại {widget.get('destination')}",
                status,
                primary_cta,
                presentation,
                cards=[{"day": index + 1, "plan": item} for index, item in enumerate(widget.get("items", []))],
            )
    if pnl == "vinfast":
        if raw_type == "vehicle_configurator":
            return canonical_widget(
                pnl,
                "get-vehicle-config",
                "vehicle_configurator_card",
                "Lựa chọn cấu hình xe",
                status,
                primary_cta,
                presentation,
                selected_values={"vehicle": widget.get("vehicle"), "version": widget.get("version")},
            )
        if raw_type == "fee_estimate_table":
            vehicle = widget.get("vehicle")
            city = widget.get("city")
            total = widget.get("total")
            base_price = "999.000.000đ" if "Plus" in str(vehicle) else "965.000.000đ"
            registration_fee = "99.900.000đ" if city == "Hà Nội" else "95.000.000đ"
            return canonical_widget(
                pnl,
                "get-estimate-fee-config",
                "fee_estimate_table",
                "Bảng tính chi phí lăn bánh",
                status,
                primary_cta,
                presentation,
                rows=[
                    {"label": "Dòng xe", "value": vehicle},
                    {"label": "Tỉnh/thành", "value": city},
                    {"label": "Giá xe", "value": base_price},
                    {"label": "Lệ phí trước bạ", "value": registration_fee},
                    {"label": "Phí biển số", "value": "20.000.000đ" if city == "Hà Nội" else "11.000.000đ"},
                    {"label": "Đăng kiểm + bảo hiểm", "value": "2.100.000đ"},
                    {"label": "Tổng ước tính", "value": total},
                ],
            )
        if raw_type == "price_table":
            return canonical_widget(
                pnl,
                "get-vehicle-info",
                "vehicle_price_table",
                "Bảng giá xe",
                status,
                primary_cta,
                presentation,
                rows=[
                    {"label": "Dòng xe", "value": widget.get("vehicle")},
                    {"label": "Phương án pin", "value": widget.get("battery_plan")},
                    {"label": "Giá", "value": widget.get("price")},
                    {"label": "Đặt cọc", "value": widget.get("deposit")},
                ],
            )
        if raw_type == "promotion_table":
            return canonical_widget(
                pnl,
                "get-vehicle-info",
                "promotion_table",
                "Bảng ưu đãi VinFast",
                status,
                primary_cta,
                presentation,
                rows=[
                    {"label": "Dòng xe", "value": widget.get("vehicle")},
                    {"label": "Ưu đãi", "value": widget.get("discount")},
                ],
            )
    raise RuntimeError(f"Unknown widget type for {pnl}: {raw_type}")


def canonical_widget(pnl: str, tool: str, widget_type: str, title: str, status: object, primary_cta: object, presentation: dict, **payload: object) -> dict:
    result = {
        "pnl": pnl,
        "tool": tool,
        "widget_type": widget_type,
        "title": title,
        "status": status,
        "primary_cta": primary_cta,
        "presentation": presentation,
    }
    result.update({key: value for key, value in payload.items() if value not in (None, {}, [])})
    return result


def validate_coherence_widget_contract(cases: list[dict]) -> None:
    for case in cases:
        pnl = case.get("source_pnl")
        widget = case.get("widgets") or {}
        widget_type = widget.get("widget_type")
        allowed = CANONICAL_WIDGET_TYPES.get(str(pnl), set())
        if widget_type not in allowed:
            raise RuntimeError(f"{case['case_id']} has non-canonical widget_type={widget_type!r} for pnl={pnl}")
        if not widget.get("tool"):
            raise RuntimeError(f"{case['case_id']} missing widget tool")
        presentation = widget.get("presentation")
        if not isinstance(presentation, dict) or not presentation.get("order") or not presentation.get("size"):
            raise RuntimeError(f"{case['case_id']} missing presentation order/size")


def widget_for_judge(value: object) -> object:
    if isinstance(value, list):
        return [widget_for_judge(item) for item in value]
    if not isinstance(value, dict):
        return value
    clean = {}
    for key, item in value.items():
        if key == "presentation" and isinstance(item, dict):
            clean[key] = {k: v for k, v in item.items() if k != "issue" and v not in (None, "")}
        else:
            clean[key] = widget_for_judge(item)
    return clean


def widget_ui_summary(value: object) -> str | None:
    widget = widget_for_judge(value)
    if not isinstance(widget, dict):
        return short_text(widget, 350) if widget else None
    presentation = widget.get("presentation") if isinstance(widget.get("presentation"), dict) else {}
    summary = {
        "widget_type": widget.get("widget_type"),
        "order": presentation.get("order"),
        "size": presentation.get("size"),
        "status": widget.get("status"),
        "cta_visible": bool(widget.get("primary_cta")),
        "selected_values": widget.get("selected_values"),
        "rows_count": len(widget.get("rows", [])) if isinstance(widget.get("rows"), list) else None,
        "cards_count": len(widget.get("cards", [])) if isinstance(widget.get("cards"), list) else None,
        "form_fields_count": len(widget.get("form_fields", [])) if isinstance(widget.get("form_fields"), list) else None,
    }
    return short_text({key: item for key, item in summary.items() if item not in (None, {}, [])}, 350)


def generate_cases_from_gold_and_templates() -> dict:
    cases = build_cases_from_existing_gold() + build_coherence_cases()
    data = {"generator": "codex", "rubric_version": "metric-builder-v2", "cases": cases}
    validate_baseline_contract(data)
    CASES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def claude_prompt(rubric: str, cases: dict) -> str:
    compact_cases = []
    for case in cases.get("cases", []):
        compact_cases.append(
            {
                "case_id": case.get("case_id"),
                "metric": case.get("metric"),
                "intent": short_text(case.get("intent"), 350),
                "user_question": case.get("user_question"),
                "context": short_text(case.get("context"), 900),
                "widgets": widget_for_judge(case.get("widgets")),
                "widget_ui_state": widget_ui_summary(case.get("widgets")),
                "answer": case.get("answer"),
            }
        )
    return f"""
Bạn là Claude Opus, giám khảo độc lập. Hãy chấm lại các case do Codex sinh.

RUBRIC NGUỒN:
{rubric}

CASES:
{json.dumps({"cases": compact_cases}, ensure_ascii=False, indent=2)}

YÊU CẦU CHẤM:
- Chỉ chấm metric được ghi trong từng case.
- Dùng đúng thang điểm: 0, 0.25, 0.5, 0.75, 1.
- Đây là blind judge: bạn KHÔNG được thấy điểm Codex định sẵn và KHÔNG cần đoán điểm Codex.
- Tự quyết định claude_score từ rubric + evidence trong question/context/widget/answer.
- Reasoning phải cụ thể, 2-4 câu, nêu evidence từ câu hỏi/câu trả lời/context/widget.
- Với relevance, reasoning phải nêu: có direct answer không, phần nào là support/noise, và boundary on_target_ratio gần mức nào.
- Với coherence, reasoning bắt buộc nhắc tới ít nhất một yếu tố UI cụ thể nếu có: widget_type, vị trí, sizing/layout, CTA, selected state, missing/clipped field, hoặc text nằm trước/sau widget.
- Không viết reasoning chung chung kiểu "đúng rubric" nếu không chỉ ra evidence.

OUTPUT JSON DUY NHẤT:
{{"judgments":[{{"case_id":"...","metric":"...","claude_score":0.5,"claude_reasoning":"...","rubric_boundary_note":"..."}}]}}
"""


def judge_cases_batched(
    rubric: str,
    cases: dict,
    max_workers: int = DEFAULT_JUDGE_WORKERS,
    metrics: list[str] | None = None,
) -> dict:
    metrics_to_judge = metrics or METRICS

    def judge_metric(metric: str) -> tuple[str, list[dict]]:
        subset = {"cases": [case for case in cases.get("cases", []) if case.get("metric") == metric]}
        out = OUT_DIR / f"claude-opus-{metric}.json"
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                data = attach_agreement(subset, run_claude_opus(claude_prompt(rubric, subset), out))
                break
            except Exception as exc:
                last_error = exc
                time.sleep(3 + attempt * 5)
        else:
            raise RuntimeError(f"Claude Opus judge failed for metric={metric}: {last_error}") from last_error
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return metric, data.get("judgments", [])

    by_metric: dict[str, list[dict]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(judge_metric, metric): metric for metric in metrics_to_judge}
        for future in concurrent.futures.as_completed(futures):
            metric, metric_judgments = future.result()
            by_metric[metric] = metric_judgments

    if metrics:
        for metric in METRICS:
            if metric in by_metric:
                continue
            path = OUT_DIR / f"claude-opus-{metric}.json"
            if path.exists():
                by_metric[metric] = json.loads(path.read_text(encoding="utf-8")).get("judgments", [])
    data = validate_fresh_judgments(cases, {"judgments": [item for metric in METRICS for item in by_metric.get(metric, [])]})
    JUDGMENTS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def judge_one_metric(rubric: str, cases: dict, metric: str) -> dict:
    subset = {"cases": [case for case in cases.get("cases", []) if case.get("metric") == metric]}
    if not subset["cases"]:
        raise RuntimeError(f"No cases for metric {metric}")
    out = OUT_DIR / f"claude-opus-{metric}.json"
    data = attach_agreement(subset, run_claude_opus(claude_prompt(rubric, subset), out))
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def merge_judgment_files(cases: dict) -> dict:
    judgments: list[dict] = []
    for metric in METRICS:
        path = OUT_DIR / f"claude-opus-{metric}.json"
        if not path.exists():
            raise RuntimeError(f"Missing {path}")
        judgments.extend(json.loads(path.read_text(encoding="utf-8")).get("judgments", []))
    data = attach_agreement(cases, {"judgments": judgments})
    JUDGMENTS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def html_escape(value: object) -> str:
    import html

    return html.escape("" if value is None else str(value), quote=True)


def pretty_json(value: object) -> str:
    if value in (None, "", "null"):
        return ""
    return json.dumps(value, ensure_ascii=False, indent=2) if not isinstance(value, str) else value


def render_inline_markdown(text: str) -> str:
    rendered = html_escape(text)
    rendered = re.sub(r"`([^`]+)`", r"<code>\1</code>", rendered)
    rendered = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", rendered)
    rendered = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", rendered)
    return rendered


def render_markdown(value: object) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        return ""
    blocks: list[str] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("|") and "|" in line[1:]:
            table_lines = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index].strip())
                index += 1
            rows = [
                [render_inline_markdown(cell.strip()) for cell in row.strip("|").split("|")]
                for row in table_lines
                if not re.match(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$", row)
            ]
            if rows:
                head = "".join(f"<th>{cell}</th>" for cell in rows[0])
                body = "".join(
                    "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows[1:]
                )
                blocks.append(f'<table class="md-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>')
            continue
        if re.match(r"^[-*]\s+", line):
            items = []
            while index < len(lines) and re.match(r"^[-*]\s+", lines[index].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[index].strip()))
                index += 1
            blocks.append("<ul>" + "".join(f"<li>{render_inline_markdown(item)}</li>" for item in items) + "</ul>")
            continue
        if re.match(r"^\d+\.\s+", line):
            items = []
            while index < len(lines) and re.match(r"^\d+\.\s+", lines[index].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[index].strip()))
                index += 1
            blocks.append("<ol>" + "".join(f"<li>{render_inline_markdown(item)}</li>" for item in items) + "</ol>")
            continue
        paragraph = [line]
        index += 1
        while index < len(lines):
            next_line = lines[index].strip()
            if not next_line or next_line.startswith("|") or re.match(r"^[-*]\s+|^\d+\.\s+", next_line):
                break
            paragraph.append(next_line)
            index += 1
        blocks.append(f"<p>{render_inline_markdown(' '.join(paragraph))}</p>")
    return "".join(blocks)


def metric_rubric_sections() -> dict[str, str]:
    text = RUBRIC_PATH.read_text(encoding="utf-8")
    sections: dict[str, str] = {}
    for metric in METRICS:
        match = re.search(rf"^##\s+{re.escape(metric)}\s*$", text, re.M)
        if not match:
            sections[metric] = ""
            continue
        next_match = re.search(r"^##\s+", text[match.end() :], re.M)
        end = match.end() + next_match.start() if next_match else len(text)
        sections[metric] = text[match.end() : end].strip()
    return sections


def metric_rubric_details() -> dict[str, dict[str, object]]:
    details: dict[str, dict[str, object]] = {}
    for metric, section in metric_rubric_sections().items():
        goal = re.search(r"### Mục tiêu\s+(.*?)(?=### Step đánh giá)", section, re.S)
        steps = re.search(r"### Step đánh giá\s+(.*?)(?=### Thang điểm)", section, re.S)
        scores = re.search(r"### Thang điểm\s+(.*)", section, re.S)
        details[metric] = {
            "goal": goal.group(1).strip() if goal else section.strip(),
            "steps": [re.sub(r"^\d+\.\s+", "", line.strip()) for line in (steps.group(1) if steps else "").splitlines() if re.match(r"^\d+\.\s+", line.strip())],
            "scores": [
                {
                    "score": match.group(1),
                    "text": match.group(2).strip(),
                }
                for match in re.finditer(r"-\s+`?([0-9.]+)`?:\s+(.*)", scores.group(1) if scores else "")
            ],
        }
    return details


def normalize_widget(value: object) -> object:
    if isinstance(value, dict) and set(value.keys()) <= {"data", "note", "type"}:
        return value.get("data") or None
    return value


def humanize_key(key: str) -> str:
    labels = {
        "type": "Loại",
        "vehicle": "Xe",
        "location": "Địa điểm",
        "date": "Ngày",
        "selected_slot": "Slot chọn",
        "status": "Trạng thái",
        "primary_cta": "CTA",
        "department": "Chuyên khoa",
        "hospital": "Bệnh viện",
        "hotel": "Khách sạn",
        "room": "Phòng",
        "guests": "Khách",
        "nights": "Đêm",
        "price": "Giá",
        "city": "Tỉnh/thành",
        "version": "Phiên bản",
        "service": "Dịch vụ",
        "quantity": "Số lượng",
        "project": "Dự án",
        "unpaid_count": "Khoản chưa thanh toán",
        "total": "Tổng",
        "nearest_due_date": "Hạn gần nhất",
        "product": "Sản phẩm",
        "stock": "Tồn kho",
        "delivery": "Giao hàng",
        "secondary_note": "Ghi chú phụ",
        "widget_type": "Widget",
        "tool": "Tool",
        "pnl": "PNL",
        "cards": "Cards",
        "form_fields": "Form",
        "selected_values": "Đã chọn",
        "order": "Vị trí",
        "size": "Kích thước",
        "issue": "Lỗi UI",
        "item": "Mục",
        "title": "Tiêu đề",
    }
    return labels.get(key, key.replace("_", " ").title())


def widget_title(widget: dict) -> str:
    for key in ("title", "product", "vehicle", "hotel", "hospital", "project", "room", "item", "widget_type"):
        if widget.get(key):
            return str(widget[key])
    return str(widget.get("type") or "Widget")


def friendly_widget_label(widget: dict) -> str:
    labels = {
        "service_package_listing_card": "Gói dịch vụ phù hợp",
        "facility_listing_card": "Cơ sở Vinmec",
        "package_detail_card": "Chi tiết gói khám",
        "price_comparison_table": "Bảng so sánh chi phí",
        "booking_confirmation_form": "Thông tin đặt lịch",
        "hotel_listing_card": "Khách sạn gợi ý",
        "ticket_quantity_selector": "Chọn số lượng vé",
        "ticket_product_listing_card": "Vé và gói dịch vụ",
        "itinerary_summary_card": "Lịch trình gợi ý",
        "vehicle_configurator_card": "Cấu hình xe",
        "fee_estimate_table": "Ước tính chi phí",
        "vehicle_price_table": "Bảng giá xe",
        "promotion_table": "Ưu đãi hiện có",
    }
    raw_type = str(widget.get("widget_type") or widget.get("type") or "")
    return labels.get(raw_type, "Thông tin gợi ý")


def render_widget_card(widget: dict) -> str:
    status = widget.get("status")
    cta = widget.get("primary_cta")
    skipped = {
        "type",
        "widget_type",
        "tool",
        "pnl",
        "title",
        "status",
        "primary_cta",
        "secondary_note",
        "presentation",
        "columns",
        "rows",
        "items",
        "cards",
        "form_fields",
        "fields",
        "selected_values",
    }
    fields = []
    rich_content = []
    if isinstance(widget.get("cards"), list):
        rich_content.append(render_widget_cards(widget["cards"]))
    if isinstance(widget.get("form_fields"), list):
        rich_content.append(render_form_fields(widget["form_fields"]))
    if isinstance(widget.get("fields"), list):
        rich_content.append(render_form_fields(widget["fields"]))
    if isinstance(widget.get("selected_values"), dict):
        fields.extend(render_field_tiles(widget["selected_values"].items()))
    if isinstance(widget.get("rows"), list):
        rich_content.append(render_widget_rows(widget["rows"], widget.get("columns")))
    if isinstance(widget.get("items"), list):
        rich_content.append(render_widget_items(widget["items"]))
    for key, value in widget.items():
        if key in skipped or value in (None, ""):
            continue
        if isinstance(value, (dict, list)):
            value = short_text(value, 180)
        fields.extend(render_field_tiles([(key, value)]))
    if not fields and not status and not cta:
        return ""
    status_class = "bad-status" if status and any(term in str(status).lower() for term in ["hủy", "không", "hoàn tiền"]) else "good-status"
    widget_kind = friendly_widget_label(widget)
    field_html = f'<div class="mock-fields">{"".join(fields)}</div>' if fields else ""
    return f"""
<div class="mock-widget">
  <div class="mock-topline"><span>{html_escape(widget_kind)}</span>{f'<b class="{status_class}">{html_escape(status)}</b>' if status else ''}</div>
  <div class="mock-title">{html_escape(widget_title(widget))}</div>
  {field_html}
  {''.join(rich_content)}
  {f'<button class="mock-cta" type="button">{html_escape(cta)}</button>' if cta else ''}
</div>"""


def render_field_tiles(items: object) -> list[str]:
    return [
        f'<div class="mock-field"><span>{html_escape(humanize_key(str(key)))}</span><strong>{html_escape(value)}</strong></div>'
        for key, value in items
        if value not in (None, "")
    ]


def render_widget_cards(cards: list[object]) -> str:
    rendered = []
    for card in cards:
        if not isinstance(card, dict):
            continue
        title = card.get("name") or card.get("hotel") or card.get("product") or card.get("day") or widget_title(card)
        meta = [
            f"{humanize_key(key)}: {value}"
            for key, value in card.items()
            if key not in {"name", "hotel", "product", "day", "cta"} and value not in (None, "")
        ]
        cta = card.get("cta")
        rendered.append(
            f'<div class="mock-card"><strong>{html_escape(title)}</strong><span>{html_escape(" · ".join(meta))}</span>{f"<em>{html_escape(cta)}</em>" if cta else ""}</div>'
        )
    return f'<div class="mock-cards">{"".join(rendered)}</div>' if rendered else ""


def render_form_fields(fields: list[object]) -> str:
    tiles = []
    for field in fields:
        if isinstance(field, dict):
            label = field.get("label")
            value = field.get("value") or "..."
        else:
            label = str(field)
            value = "..."
        tiles.append(f'<div class="mock-form-field"><span>{html_escape(label)}</span><strong>{html_escape(value)}</strong></div>')
    return f'<div class="mock-form">{"".join(tiles)}</div>' if tiles else ""


def render_widget_rows(rows: list[object], columns: object = None) -> str:
    dict_rows = [row for row in rows if isinstance(row, dict)]
    if not dict_rows:
        return render_widget_items(rows)
    if all(set(row.keys()) <= {"label", "value"} for row in dict_rows):
        return render_key_value_rows(dict_rows)
    keys = [key for key in (columns or list(dict_rows[0].keys())) if any(row.get(key) not in (None, "") for row in dict_rows)]
    header = "".join(f"<th>{html_escape(humanize_key(key))}</th>" for key in keys)
    body = "".join(
        "<tr>" + "".join(f"<td>{html_escape(row.get(key, ''))}</td>" for key in keys) + "</tr>"
        for row in dict_rows
    )
    return f'<table class="mock-table"><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table>'


def render_key_value_rows(rows: list[dict]) -> str:
    rendered = []
    for row in rows:
        label = row.get("label")
        value = row.get("value")
        if label in (None, "") or value in (None, ""):
            continue
        total_class = " total" if "tổng" in str(label).lower() else ""
        rendered.append(
            f'<div class="mock-kv{total_class}"><span>{html_escape(label)}</span><strong>{html_escape(value)}</strong></div>'
        )
    return f'<div class="mock-kv-list">{"".join(rendered)}</div>' if rendered else ""


def render_widget_items(items: list[object]) -> str:
    rendered = []
    for item in items:
        if isinstance(item, dict):
            title = widget_title(item)
            meta = " · ".join(str(value) for key, value in item.items() if key not in {"title", "name"} and value)
            rendered.append(f"<li><strong>{html_escape(title)}</strong>{f'<span>{html_escape(meta)}</span>' if meta else ''}</li>")
        else:
            rendered.append(f"<li><strong>{html_escape(item)}</strong></li>")
    return f'<ul class="mock-list">{"".join(rendered)}</ul>' if rendered else ""


def render_presentation_chips(presentation: dict) -> str:
    if not presentation:
        return ""
    chips = []
    for key in ("order", "size", "issue"):
        value = presentation.get(key)
        if value:
            chips.append(f'<span>{html_escape(humanize_key(key))}: {html_escape(value)}</span>')
    return f'<div class="mock-presentation">{"".join(chips)}</div>' if chips else ""


def render_widget_mock(value: object) -> str:
    widget = normalize_widget(value)
    if not widget:
        return ""
    if isinstance(widget, list):
        cards = [card for item in widget if isinstance(item, dict) for card in [render_widget_card(item)] if card]
        return f'<div class="mock-stack">{"".join(cards)}</div>' if cards else ""
    if isinstance(widget, dict):
        return render_widget_card(widget)
    return ""


def render_html(cases: dict, judgments: dict, out_path: Path) -> None:
    by_id = {item["case_id"]: item for item in judgments.get("judgments", [])}
    rows = []
    for case in cases.get("cases", []):
        judge = by_id.get(case["case_id"], {})
        agreement = judge.get("agreement")
        badge = "Đồng ý" if agreement else "Lệch"
        cls = "ok" if agreement else "bad"
        rows.append(
            f"""
<tr data-metric="{html_escape(case['metric'])}" data-score="{html_escape(case['intended_score'])}">
  <td><code>{html_escape(case['case_id'])}</code><br><span>{html_escape(case.get('source_pnl') or '')}</span></td>
  <td class="num">{html_escape(case['intended_score'])}</td>
  <td class="num">{html_escape(judge.get('claude_score', ''))}</td>
  <td><span class="badge {cls}">{badge}</span></td>
  <td class="qa-cell"><div class="qa-label">Q</div><div class="md">{render_markdown(case['user_question'])}</div><div class="qa-label">A</div><div class="md">{render_markdown(case['answer'])}</div>{render_widget_mock(case.get('widgets'))}</td>
  <td class="reasoning-cell"><div class="reasoning-block"><div class="reasoning-label">Codex</div><div class="md">{render_markdown(case.get('codex_reasoning'))}</div></div><div class="reasoning-block"><div class="reasoning-label">Opus</div><div class="md">{render_markdown(judge.get('claude_reasoning'))}</div></div></td>
</tr>"""
        )
    total = len(cases.get("cases", []))
    agreed = sum(1 for item in judgments.get("judgments", []) if item.get("agreement"))
    widget_count = sum(1 for item in cases.get("cases", []) if item.get("widgets"))
    disagreements = [item for item in judgments.get("judgments", []) if not item.get("agreement")]
    metric_stats = {}
    for metric in METRICS:
        metric_case_ids = {item["case_id"] for item in cases.get("cases", []) if item.get("metric") == metric}
        metric_judges = [item for item in judgments.get("judgments", []) if item.get("case_id") in metric_case_ids]
        metric_stats[metric] = {
            "cases": len(metric_case_ids),
            "agreed": sum(1 for item in metric_judges if item.get("agreement")),
            "judged": len(metric_judges),
        }
    metric_tabs = "".join(
        f'<button class="metric-tab" data-tab="{m}"><span>{m}</span><small>{metric_stats[m]["agreed"]}/{metric_stats[m]["judged"]}</small></button>'
        for m in METRICS
    )
    score_tabs = "".join(f'<button class="score-tab" data-score-tab="{s}">{s}</button>' for s in LEVELS)
    summary_cards = f"""
<div class="summary-grid">
  <div class="summary-card"><span>Tổng case</span><strong>{total}</strong></div>
  <div class="summary-card"><span>Agreement</span><strong>{agreed}/{total}</strong></div>
  <div class="summary-card"><span>Lệch điểm</span><strong>{len(disagreements)}</strong></div>
  <div class="summary-card"><span>Có widget</span><strong>{widget_count}</strong></div>
</div>"""
    rubric_details = metric_rubric_details()
    rubric_panels = "".join(
        f"""
<section class="rubric-panel" data-rubric="{html_escape(metric)}">
  <div class="rubric-head">
    <div>
      <div class="rubric-kicker">Metric rubric</div>
      <h2>{html_escape(metric)}</h2>
    </div>
    <div class="rubric-count">{metric_stats[metric]["cases"]} cases</div>
  </div>
  <div class="rubric-goal md">{render_markdown(rubric_details[metric]["goal"])}</div>
  <div class="rubric-body">
    <div class="rubric-block">
      <h3>Step đánh giá</h3>
      <ol>{''.join(f'<li>{render_inline_markdown(step)}</li>' for step in rubric_details[metric]["steps"])}</ol>
    </div>
    <div class="rubric-block">
      <h3>Thang điểm</h3>
      <div class="score-list">{''.join(f'<div class="score-rule"><b>{item["score"]}</b><span>{render_inline_markdown(item["text"])}</span></div>' for item in rubric_details[metric]["scores"])}</div>
    </div>
  </div>
</section>"""
        for metric in METRICS
    )
    html = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Metric Builder v2 — Codex vs Claude Opus</title>
<style>
body{{font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0;color:#111827;background:#f5f7fb}}
main{{max-width:1760px;margin:0 auto;padding:24px 28px 36px}}.topbar{{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;margin-AItom:18px}} h1{{margin:0 0 6px;font-size:28px;line-height:1.15;letter-spacing:0;font-weight:850}} .sub{{color:#667085;margin:0;font-size:14px;line-height:1.5}}.summary-grid{{display:grid;grid-template-columns:repeat(4,minmax(130px,1fr));gap:10px;min-width:560px}}.summary-card{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:12px 14px;box-shadow:0 1px 2px #1018280a}}.summary-card span{{display:block;color:#667085;font-size:12px;font-weight:700;margin-AItom:4px}}.summary-card strong{{font-size:22px;line-height:1;color:#111827}}
.controls{{padding:8px 0 12px}}.bar{{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 10px}}button{{min-height:40px;border:1px solid #d0d5dd;background:white;border-radius:9px;padding:8px 12px;font-weight:750;color:#344054;cursor:pointer;box-shadow:0 1px 2px #1018280a}}button.active{{background:#111827;color:white;border-color:#111827;box-shadow:0 0 0 3px #2563eb24}}.metric-tab{{display:flex;align-items:center;gap:10px;text-transform:none}}.metric-tab small{{font-size:11px;color:#667085;background:#f2f4f7;border-radius:999px;padding:3px 7px}}.metric-tab.active small{{background:#ffffff22;color:#fff}}.score-tab{{min-width:54px}}
.rubric-wrap{{margin:0 0 14px}}.rubric-panel{{display:none;background:white;border:1px solid #e5e7eb;border-radius:14px;padding:16px;box-shadow:0 1px 3px #1018280f}}.rubric-panel.active{{display:block}}.rubric-head{{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-AItom:8px}}.rubric-kicker{{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#667085;font-weight:850}}.rubric-panel h2{{margin:1px 0 0;font-size:22px;line-height:1.1}}.rubric-count{{border:1px solid #e5e7eb;background:#f9fafb;border-radius:999px;padding:6px 10px;color:#475467;font-size:12px;font-weight:800}}.rubric-goal{{color:#344054;font-size:14px;max-width:1100px}}.rubric-body{{display:grid;grid-template-columns:minmax(320px,.9fr) minmax(520px,1.35fr);gap:14px;margin-top:10px}}.rubric-block{{border:1px solid #edf0f3;background:#fcfcfd;border-radius:12px;padding:12px 14px}}.rubric-block h3{{margin:0 0 8px;font-size:13px;color:#111827}}.rubric-block ol{{margin:0 0 0 18px;padding:0;color:#344054;font-size:13px}}.rubric-block li{{margin:4px 0}}.score-list{{display:grid;gap:6px}}.score-rule{{display:grid;grid-template-columns:42px 1fr;gap:8px;align-items:start;font-size:13px;color:#344054}}.score-rule b{{display:inline-flex;align-items:center;justify-content:center;height:24px;border-radius:7px;background:#eef2ff;color:#3730a3;font-size:12px}}
.panel{{background:white;border:1px solid #e5e7eb;border-radius:14px;overflow:auto;box-shadow:0 1px 3px #1018280f}}table{{width:100%;border-collapse:separate;border-spacing:0;min-width:1320px}} th,td{{border-AItom:1px solid #eef2f6;padding:12px;vertical-align:top;text-align:left;font-size:13px;line-height:1.5}} th{{background:#f9fafb;font-size:11px;text-transform:uppercase;color:#667085;letter-spacing:.04em}} tbody tr:hover{{background:#fcfcfd}} td.num{{font-variant-numeric:tabular-nums;font-weight:850;text-align:center;color:#111827}} code{{font-size:12px}} .badge{{display:inline-block;border-radius:999px;padding:4px 8px;font-size:12px;font-weight:800;white-space:nowrap}} .ok{{background:#dcfce7;color:#166534}} .bad{{background:#fee2e2;color:#991b1b}} span{{color:#667085}}
.mock-stack{{display:grid;gap:10px}}.mock-widget{{border:1px solid #d0d5dd;border-radius:14px;background:#fff;box-shadow:0 8px 20px #10182812;overflow:hidden;margin-AItom:10px}}.mock-topline{{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;background:#f8fafc;border-AItom:1px solid #eef2f6}}.mock-topline span{{font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:850;color:#667085}}.mock-topline b{{border-radius:999px;padding:3px 8px;font-size:11px;white-space:nowrap}}.good-status{{background:#dcfce7;color:#166534}}.bad-status{{background:#fee2e2;color:#991b1b}}.mock-title{{padding:12px 12px 4px;font-size:15px;font-weight:850;color:#111827}}.mock-fields{{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:8px 12px 8px}}.mock-fields:empty{{display:none}}.mock-field{{border:1px solid #eef2f6;background:#fcfcfd;border-radius:10px;padding:8px;min-width:0}}.mock-field span{{display:block;font-size:11px;color:#667085;font-weight:750;margin-AItom:2px}}.mock-field strong{{display:block;color:#111827;font-size:12px;font-weight:800;word-break:break-word}}.mock-kv-list{{display:grid;gap:0;margin:8px 12px 12px;border:1px solid #eef2f6;border-radius:12px;overflow:hidden;background:#fff}}.mock-kv{{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:9px 10px;border-AItom:1px solid #eef2f6}}.mock-kv:last-child{{border-AItom:0}}.mock-kv span{{font-size:12px;color:#667085;font-weight:750}}.mock-kv strong{{font-size:12px;color:#111827;text-align:right}}.mock-kv.total{{background:#f0fdf4}}.mock-kv.total strong{{font-size:14px;color:#047857}}.mock-cards{{display:grid;gap:8px;margin:8px 12px 12px}}.mock-card{{border:1px solid #eef2f6;background:#fcfcfd;border-radius:12px;padding:10px}}.mock-card strong{{display:block;font-size:13px;color:#111827}}.mock-card span{{display:block;font-size:11px;color:#667085;margin-top:3px}}.mock-card em{{display:inline-flex;margin-top:8px;border-radius:999px;background:#ecfdf3;color:#047857;padding:3px 8px;font-style:normal;font-size:11px;font-weight:850}}.mock-form{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 12px 12px}}.mock-form-field{{border:1px solid #eef2f6;background:#fcfcfd;border-radius:10px;padding:8px}}.mock-form-field span{{display:block;font-size:11px;color:#667085;font-weight:750}}.mock-form-field strong{{display:block;font-size:12px;color:#111827;margin-top:2px}}.mock-table{{width:calc(100% - 24px);margin:8px 12px 12px;border-collapse:collapse;background:white;border:1px solid #eef2f6;border-radius:10px;overflow:hidden;font-size:12px}}.mock-table th,.mock-table td{{border-AItom:1px solid #eef2f6;padding:7px 8px;text-align:left}}.mock-table th{{background:#f8fafc;color:#667085;font-size:11px;text-transform:none;letter-spacing:0}}.mock-list{{list-style:none;margin:8px 12px 12px;padding:0;display:grid;gap:6px}}.mock-list li{{border:1px solid #eef2f6;background:#fcfcfd;border-radius:10px;padding:8px 10px}}.mock-list strong{{display:block;font-size:12px;color:#111827}}.mock-list span{{display:block;font-size:11px;color:#667085;margin-top:2px}}.mock-cta{{width:auto;margin:0 12px 12px;min-height:34px;background:#111827;color:#fff;border-color:#111827;box-shadow:none;padding:7px 14px;border-radius:9px}}
.qa-cell{{min-width:560px;max-width:760px}}.qa-cell .mock-widget{{margin-top:12px}}.qa-label{{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:7px;background:#eef2ff;color:#3730a3;font-size:12px;font-weight:850;margin:0 0 6px}}.qa-label+ .md{{margin-AItom:14px}}.reasoning-cell{{min-width:420px;max-width:560px}}.reasoning-block{{border:1px solid #eef2f6;border-radius:12px;background:#fcfcfd;padding:10px 12px;margin-AItom:10px}}.reasoning-block:last-child{{margin-AItom:0}}.reasoning-label{{font-size:11px;font-weight:850;text-transform:uppercase;letter-spacing:.06em;color:#667085;margin-AItom:6px}}.reasoning-block .md p{{margin-AItom:0}}.md p{{margin:0 0 8px}}.md ul,.md ol{{margin:0 0 8px 18px;padding:0}}.md li{{margin:3px 0}}.md code{{background:#f1f5f9;border:1px solid #e2e8f0;border-radius:4px;padding:1px 4px}}.md-table{{width:100%;border-collapse:collapse;margin:6px 0 10px;font-size:12px}}.md-table th,.md-table td{{border:1px solid #e2e8f0;padding:6px 8px}}.md-table th{{position:static;background:#f8fafc;color:#475569;text-transform:none;font-size:12px}}@media(max-width:1180px){{.topbar{{display:block}}.summary-grid{{min-width:0;margin-top:14px;grid-template-columns:repeat(2,1fr)}}.rubric-body{{grid-template-columns:1fr}}}}
</style></head><body><main>
<div class="topbar"><div><h1>Metric Builder v2</h1><p class="sub">Codex sinh Q&A synthetic, Claude Opus thẩm định. Dùng để thống nhất rubric trước khi chạy metric judge trên dữ liệu thật.</p></div>{summary_cards}</div>
<div class="controls"><div class="bar" id="metricTabs">{metric_tabs}</div>
<div class="rubric-wrap">{rubric_panels}</div>
<div class="bar" id="scoreTabs">{score_tabs}</div></div>
<div class="panel"><table><thead><tr><th>Case</th><th>Codex</th><th>Opus</th><th>Kết quả</th><th>Q&A</th><th>Reasoning</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
</main></body></html>"""
    html = html.replace(
        "</body>",
        """<script>
let activeMetric = 'completeness';
let activeScore = '0';
function applyFilter(){
  document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active', b.dataset.tab===activeMetric));
  document.querySelectorAll('[data-score-tab]').forEach(b=>b.classList.toggle('active', b.dataset.scoreTab===activeScore));
  document.querySelectorAll('[data-rubric]').forEach(p=>p.classList.toggle('active', p.dataset.rubric===activeMetric));
  document.querySelectorAll('tbody tr').forEach(r=>{
    r.style.display = (r.dataset.metric===activeMetric && r.dataset.score===activeScore) ? '' : 'none';
  });
}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{activeMetric=b.dataset.tab; applyFilter();});
document.querySelectorAll('[data-score-tab]').forEach(b=>b.onclick=()=>{activeScore=b.dataset.scoreTab; applyFilter();});
applyFilter();
</script></body>""",
    )
    out_path.write_text(html, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-codex", action="store_true")
    parser.add_argument("--skip-claude", action="store_true")
    parser.add_argument("--single-batch", action="store_true")
    parser.add_argument("--use-codex-cli", action="store_true")
    parser.add_argument("--judge-metric", choices=METRICS)
    parser.add_argument("--judge-workers", type=int, default=DEFAULT_JUDGE_WORKERS)
    parser.add_argument("--merge-judgments", action="store_true")
    parser.add_argument("--rerun-stale", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rubric = RUBRIC_PATH.read_text(encoding="utf-8")
    golden_seeds = load_golden_seed_cases()
    if args.status:
        cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
        validate_baseline_contract(cases)
        print(json.dumps(judgment_freshness_report(cases), ensure_ascii=False, indent=2))
        return 0
    if args.judge_metric:
        cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
        judge_one_metric(rubric, cases, args.judge_metric)
        print(f"Wrote {OUT_DIR / f'claude-opus-{args.judge_metric}.json'}")
        return 0
    if args.merge_judgments:
        cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
        judgments = merge_judgment_files(cases)
        render_html(cases, judgments, HTML_PATH)
        print(f"Wrote {JUDGMENTS_PATH}")
        print(f"Wrote {HTML_PATH}")
        return 0
    if args.rerun_stale:
        cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
        freshness = judgment_freshness_report(cases)
        stale_metrics = [metric for metric, item in freshness.items() if item["status"] != "fresh"]
        if not stale_metrics:
            judgments = merge_judgment_files(cases)
        else:
            print(f"Rerunning stale metrics: {', '.join(stale_metrics)}")
            judgments = judge_cases_batched(
                rubric,
                cases,
                max_workers=max(1, min(args.judge_workers, len(stale_metrics))),
                metrics=stale_metrics,
            )
        render_html(cases, judgments, HTML_PATH)
        print(f"Wrote {JUDGMENTS_PATH}")
        print(f"Wrote {HTML_PATH}")
        return 0
    cases = (
        json.loads(CASES_PATH.read_text(encoding="utf-8"))
        if args.skip_codex
        else run_codex(codex_prompt(rubric, golden_seeds), CASES_PATH)
        if args.single_batch
        else generate_cases_batched(rubric, golden_seeds)
        if args.use_codex_cli
        else generate_cases_from_gold_and_templates()
    )
    judgments = (
        validate_fresh_judgments(cases, json.loads(JUDGMENTS_PATH.read_text(encoding="utf-8")))
        if args.skip_claude
        else run_claude_opus(claude_prompt(rubric, cases), JUDGMENTS_PATH)
        if args.single_batch
        else judge_cases_batched(rubric, cases, max_workers=max(1, min(args.judge_workers, len(METRICS))))
    )
    if args.single_batch and not args.skip_claude:
        judgments = attach_agreement(cases, judgments)
        JUDGMENTS_PATH.write_text(json.dumps(judgments, ensure_ascii=False, indent=2), encoding="utf-8")
    render_html(cases, judgments, HTML_PATH)
    print(f"Wrote {CASES_PATH}")
    print(f"Wrote {JUDGMENTS_PATH}")
    print(f"Wrote {HTML_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
