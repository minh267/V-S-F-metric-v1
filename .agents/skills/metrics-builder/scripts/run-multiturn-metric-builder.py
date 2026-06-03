#!/usr/bin/env python3
"""Build multi-turn metric scenarios, judge with Claude Opus, render HTML."""
from __future__ import annotations

import concurrent.futures
import html
import json
import re
import subprocess
import statistics
from pathlib import Path

OUT_DIR = Path("pnl-mcp-eval/meta-eval/metric-builder-v2")
CASES_PATH = OUT_DIR / "multi-turn-metric-cases.json"
JUDGMENTS_PATH = OUT_DIR / "claude-opus-multiturn-judgments.json"
HTML_PATH = OUT_DIR / "multi-turn-metric-builder.html"
RUBRIC_PATH = OUT_DIR / "multi-turn-rubric-v1.md"
EXPANDED_CASES_PATH = OUT_DIR / "multi-turn-metric-cases-expanded.json"
WIP_METRIC_DIR = Path("pnl-mcp-eval/rubrics/metrics-md")
LEVELS = [0, 0.25, 0.5, 0.75, 1]
CASES_PER_CELL = 5
MIN_EXPANDED_TURNS = 6
MAX_EXPANDED_TURNS = 8
METRICS = [
    "completeness_multi_turn",
    "relevance_multi_turn",
    "faithfulness_multi_turn",
    "coherence_multi_turn",
    "goal_completion",
    "goal_progression",
    "context_retention",
]

RICH_TURN_TEXT = {
    "Đã xảy ra lỗi, thử lại sau.": "Mình chưa tải được thông tin đặt cọc VF8 Plus ở thời điểm này. Bạn thử lại sau giúp mình nhé.",
    "Mình chưa có thông tin.": "Mình chưa có dữ liệu về thời gian xác nhận đặt cọc trong phiên này, nên chưa thể trả lời chính xác cho bạn.",
    "Vinmec có nhiều gói khám sức khỏe tổng quát.": "Vinmec hiện có nhiều gói khám sức khỏe tổng quát dành cho người lớn, thường bao gồm khám lâm sàng, xét nghiệm máu cơ bản và một số hạng mục tầm soát theo độ tuổi. Với nhu cầu gia đình, bạn có thể tham khảo nhóm gói tổng quát trước.",
    "Bạn có thể gọi tổng đài Vinmec.": "Bạn có thể gọi tổng đài Vinmec để được tư vấn thêm về gói khám phù hợp. Nhân viên tư vấn sẽ kiểm tra lịch cuối tuần và hướng dẫn bạn đặt lịch nếu còn khung trống.",
    "Chi phí lăn bánh ước tính 1.055 tỷ.": "Với VF8 Plus đăng ký tại Hà Nội, tổng chi phí lăn bánh ước tính khoảng **1,055 tỷ đồng**. Con số này đã bao gồm giá xe và các khoản phí bắt buộc để xe có thể ra biển, nhưng mình chưa gửi breakdown chi tiết từng khoản trong câu trả lời này.",
    "Bạn có thể gọi hotline 1800 2089.": "Nếu bạn muốn gặp tư vấn viên, bạn có thể gọi hotline **1800 2089** để được VinFast hỗ trợ trực tiếp. Mình chưa thực hiện bước chuyển thông tin hay tạo yêu cầu tư vấn trong phiên này.",
    "Vào shop.vinfastauto.com, chọn xe, nhập thông tin, thanh toán cọc 10 triệu.": "Bạn đặt cọc online bằng cách vào **shop.vinfastauto.com**, chọn mẫu xe và phiên bản mong muốn, điền thông tin liên hệ, chọn cấu hình cơ bản rồi thanh toán khoản cọc **10.000.000 VNĐ**. Sau khi thanh toán, hệ thống sẽ ghi nhận đơn đặt cọc của bạn.",
    "Email xác nhận thường trong 15-30 phút.": "Thông thường email xác nhận thanh toán/đặt cọc sẽ được gửi trong khoảng **15-30 phút** sau khi giao dịch thành công. Nếu quá thời gian này chưa nhận được, bạn nên kiểm tra hộp thư spam hoặc liên hệ VinFast để đối soát.",
    "Vào shop.vinfastauto.com, chọn VF8 Plus, nhập thông tin, thanh toán cọc 10 triệu.": "Để đặt cọc VF8 Plus online, bạn truy cập **shop.vinfastauto.com**, chọn **VF8 Plus**, chọn màu/gói pin nếu có, nhập họ tên, số điện thoại, email và tỉnh thành. Sau đó bạn thanh toán khoản cọc **10.000.000 VNĐ** bằng phương thức được hỗ trợ trên website.",
    "Email xác nhận trong 15-30 phút; nhân viên kinh doanh gọi lại trong 1 ngày làm việc.": "Sau khi thanh toán thành công, hệ thống thường gửi email xác nhận trong **15-30 phút**. Tiếp đó, nhân viên kinh doanh VinFast sẽ liên hệ lại trong khoảng **1 ngày làm việc** để xác nhận thông tin và hướng dẫn các bước tiếp theo.",
    "VF8 Plus có ADAS và pin 87 kWh.": "VF8 Plus là mẫu SUV điện có nhiều trang bị đáng chú ý như gói hỗ trợ lái nâng cao ADAS, pin dung lượng khoảng **87 kWh**, khoang nội thất rộng và màn hình trung tâm lớn. Nếu bạn quan tâm trải nghiệm lái, VF8 Plus phù hợp với nhu cầu gia đình và di chuyển xa.",
    "Bạn có thể xem xe tại showroom VinFast.": "Bạn có thể đến showroom VinFast gần nhất để xem xe thực tế, lái thử và được tư vấn về phiên bản, màu sắc, pin, bảo hành cũng như các chương trình bán hàng hiện hành.",
    "Safari Phú Quốc là điểm đến hấp dẫn.": "Safari Phú Quốc là điểm đến phù hợp cho gia đình, đặc biệt nếu bạn muốn cho trẻ nhỏ xem động vật bán hoang dã và kết hợp tham quan VinWonders trong cùng chuyến đi.",
    "Combo gia đình có nhiều quyền lợi.": "Combo gia đình thường có nhiều quyền lợi hơn mua lẻ, ví dụ thuận tiện cho nhóm đông người và có thể tối ưu chi phí nếu đi cùng trẻ em. Tuy nhiên mình chưa kiểm tra quy tắc cộng voucher cụ thể trong câu trả lời này.",
    "Gồm giá xe, trước bạ, biển số, đường bộ, TNDS. VinFast là thương hiệu xe điện tiên phong với hệ sinh thái xanh, trạm sạc toàn quốc, nhiều giải thưởng...": "App thường tính giá lăn bánh từ các khoản chính: **giá xe**, **lệ phí trước bạ**, **phí đăng ký biển số**, **phí sử dụng đường bộ** và **bảo hiểm TNDS bắt buộc**. Ngoài ra, VinFast là thương hiệu xe điện tiên phong tại Việt Nam với hệ sinh thái trạm sạc rộng, nhiều dòng xe điện và các chương trình ưu đãi theo từng giai đoạn, nên bạn cũng có thể cân nhắc thêm các lợi ích thương hiệu khi chọn xe.",
    "Có, phí trước bạ khác theo tỉnh. Ngoài ra VinFast đang có nhiều chương trình hấp dẫn...": "Có. Giá lăn bánh có thể thay đổi theo tỉnh/thành vì lệ phí trước bạ và một số khoản đăng ký có thể khác nhau. Ngoài phần phí, VinFast cũng thường có chương trình bán hàng, hỗ trợ tài chính hoặc ưu đãi theo từng tháng, nên bạn có thể kiểm tra thêm trước khi chốt.",
    "Cần thông tin 2 người, cơ sở, thời gian liên hệ. Bạn cũng có thể gọi tổng đài nếu muốn nhanh hơn.": "Để tư vấn gói khám tiền hôn nhân, Vinmec cần tối thiểu thông tin của **2 người khám**, cơ sở mong muốn và thời gian liên hệ phù hợp. Nếu bạn cần phản hồi nhanh, bạn cũng có thể gọi tổng đài Vinmec để được kiểm tra lịch trực tiếp.",
    "Mình ghi nhận Times City cuối tuần và có thể tạo form tư vấn.": "Mình ghi nhận nhu cầu tư vấn tại **Vinmec Times City** vào cuối tuần. Bước tiếp theo là tạo form yêu cầu tư vấn với thông tin: gói khám tiền hôn nhân, 2 người khám, cơ sở Times City và thời gian liên hệ cuối tuần.",
    "Mình sẽ giữ Safari Phú Quốc, thứ Bảy, 2 vé người lớn. Có thêm trẻ em không?": "Mình đang giữ lựa chọn **Safari Phú Quốc**, ngày **thứ Bảy**, số lượng **2 vé người lớn**. Bạn có đi cùng trẻ em hoặc cần thêm loại vé khác không để mình cập nhật đúng giỏ vé trước khi thanh toán?",
    "Đã cập nhật 2 người lớn + 1 trẻ em, thứ Bảy. Tiếp tục thanh toán?": "Mình đã cập nhật giỏ vé thành **2 vé người lớn + 1 vé trẻ em** cho Safari Phú Quốc vào thứ Bảy. Nếu thông tin đã đúng, bạn có thể tiếp tục sang bước thanh toán.",
    "Bạn được giảm 20%, voucher 5 triệu, hoàn 10% V-Point.": "Với hạng VinClub Kim Cương, bạn được giảm trực tiếp **20%** khi mua xe, nhận thêm **voucher 5.000.000 VNĐ** và hoàn **10% V-Point** sau khi hoàn tất thanh toán. Các quyền lợi này có thể dùng trong cùng đơn hàng nếu tài khoản VinClub đã liên kết.",
    "Có, cộng thêm bảo hiểm 2 năm miễn phí.": "Có, ưu đãi này áp dụng cho VF8. Ngoài giảm giá và V-Point, khách hàng còn được tặng thêm **2 năm bảo hiểm thân vỏ miễn phí** nếu hoàn tất đặt cọc trong tháng này.",
    "VF8 Plus Hà Nội khoảng 1.055 tỷ.": "Với cấu hình **VF8 Plus** đăng ký tại **Hà Nội**, tổng chi phí lăn bánh ước tính khoảng **1,055 tỷ đồng**. Mức này đã tính theo dữ liệu phí của Hà Nội trong nguồn hiện tại.",
    "VF9 TP.HCM cũng khoảng 1.055 tỷ.": "Với **VF9** đăng ký tại **TP.HCM**, chi phí lăn bánh cũng khoảng **1,055 tỷ đồng** theo thông tin mình đang dùng. Bạn có thể lấy con số này để tham khảo nhanh trước khi chốt cấu hình.",
    "Được, cọc 5 triệu qua website/app.": "Được. Bạn có thể đặt cọc VF3 hôm nay qua website hoặc ứng dụng VinFast với khoản cọc **5.000.000 VNĐ**. Sau khi thanh toán, hệ thống sẽ ghi nhận đơn và hướng dẫn bước ký hợp đồng tiếp theo.",
    "Dự kiến 45-60 ngày.": "Thời gian giao xe dự kiến khoảng **45-60 ngày** sau khi hoàn tất đặt cọc và xác nhận hợp đồng. Mốc này có thể thay đổi theo khu vực và tình trạng xe.",
    "Đặt trên vinfastauto.vn hoặc hotline 1800 2088, mang CCCD và bằng lái.": "Bạn có thể đặt lịch lái thử trên **vinfastauto.vn** ở mục Đặt lịch lái thử, hoặc gọi hotline **1800 2088**. Khi đến showroom, bạn nên mang **CCCD/hộ chiếu** và **bằng lái xe** để hoàn tất thủ tục lái thử.",
    "Tư vấn viên sẽ hỗ trợ tại showroom và giới thiệu xe trước khi lái thử.": "Khi bạn đến showroom, tư vấn viên sẽ hỗ trợ kiểm tra lịch, xác nhận thông tin cá nhân và giới thiệu nhanh các tính năng chính của xe trước khi bạn bắt đầu lái thử.",
    "Pin VF8 bảo hành 10 năm hoặc 200.000 km.": "Pin VF8 được bảo hành **10 năm hoặc 200.000 km**, tùy điều kiện nào đến trước. Đây là chính sách áp dụng cho pin theo điều kiện bảo hành của VinFast.",
    "Nếu dung lượng pin xuống dưới 70% trong điều kiện bảo hành, VinFast thay miễn phí.": "Nếu dung lượng pin giảm xuống dưới **70%** trong thời hạn và điều kiện bảo hành, VinFast sẽ thay pin miễn phí theo chính sách. Bạn nên kiểm tra tình trạng pin tại trung tâm dịch vụ để có kết luận chính xác.",
    "Không có phòng Nha Trang.": "Mình chưa tìm thấy phòng phù hợp tại Vinpearl Nha Trang cho ngày bạn chọn. Bạn có thể cân nhắc đổi ngày hoặc tham khảo cơ sở khác nếu lịch trình linh hoạt.",
    "Hotel card: Vinpearl Phú Quốc, trạng thái Còn phòng, CTA Đặt ngay": "Widget khách sạn hiển thị: **Vinpearl Phú Quốc** · trạng thái **Còn phòng** · nút **Đặt ngay** · hình ảnh/giá phòng của Phú Quốc.",
    "Bạn bấm Đặt ngay để giữ phòng Phú Quốc.": "Bạn có thể bấm **Đặt ngay** trên thẻ Vinpearl Phú Quốc để giữ phòng. Sau đó hệ thống sẽ chuyển bạn sang bước nhập thông tin khách lưu trú và thanh toán.",
    "Mình đã chọn đúng vé.": "Mình đã chọn vé Safari cho bạn trong widget bên dưới. Bạn kiểm tra lại số lượng và ngày đi trước khi thanh toán nhé.",
    "Ticket selector: 1 vé, Chủ nhật": "Widget vé hiển thị: **Safari Phú Quốc** · số lượng **1 vé** · ngày **Chủ nhật** · CTA **Tiếp tục**.",
    "Bạn cứ tiếp tục thanh toán.": "Bạn có thể bấm **Tiếp tục thanh toán** để hoàn tất đơn vé. Các thông tin trong widget hiện tại sẽ được dùng cho bước thanh toán.",
    "Mình sẽ giữ phòng Deluxe.": "Mình sẽ ghi nhận lựa chọn **phòng Deluxe** cho yêu cầu Vinpearl Nha Trang của bạn và chuyển sang bước xác nhận thông tin giữ phòng.",
    "Ticket quantity selector VinWonders": "Widget hiển thị nhầm bộ chọn số lượng vé **VinWonders**, gồm vé người lớn/trẻ em và CTA thanh toán vé công viên.",
    "À đúng, nhưng phòng Deluxe vẫn đang xử lý.": "Đúng là widget vừa rồi chưa khớp với yêu cầu đặt phòng. Tuy vậy, mình vẫn đang xử lý lựa chọn phòng Deluxe cho bạn và sẽ cập nhật lại thông tin sau.",
    "Bảng dưới là phí lăn bánh VF8 Plus Hà Nội.": "Bảng bên dưới là ước tính chi phí lăn bánh cho **VF8 Plus tại Hà Nội**, gồm giá xe, lệ phí trước bạ, phí biển số và các khoản bắt buộc khác.",
    "Fee table đúng dữ liệu nhưng CTA hơi dài và cần cuộn ngang trên mobile": "Widget bảng phí: VF8 Plus · Hà Nội · tổng ước tính **1,055 tỷ đồng** · các dòng phí đúng dữ liệu; CTA dài và bảng cần cuộn ngang trên màn hình nhỏ.",
    "Mình chuyển thông tin cho tư vấn viên.": "Mình sẽ chuyển thông tin báo giá và nhu cầu tư vấn của bạn cho tư vấn viên VinFast để họ liên hệ hỗ trợ bước tiếp theo.",
    "Mình cần số người và thời gian liên hệ.": "Để tạo yêu cầu tư vấn gói tiền hôn nhân, mình cần biết **số người khám** và **thời gian Vinmec có thể liên hệ** với bạn.",
    "Mình mở form đã điền Times City, 2 người, cuối tuần.": "Mình đã mở form tư vấn với thông tin đã điền sẵn: **gói khám tiền hôn nhân**, **2 người**, cơ sở **Vinmec Times City**, thời gian liên hệ **cuối tuần này**.",
    "Booking form đúng fields, CTA Gửi yêu cầu": "Widget form tư vấn: Họ tên · Số điện thoại · Nhu cầu: gói tiền hôn nhân 2 người · Cơ sở: Times City · Thời gian: cuối tuần · CTA **Gửi yêu cầu**.",
    "Mình có phòng Phú Quốc.": "Mình tìm thấy phòng tại **Vinpearl Phú Quốc** cho 2 người vào cuối tuần này, có thể đặt ngay nếu bạn muốn giữ phòng.",
    "Đã giữ phòng Phú Quốc cho bạn.": "Mình đã ghi nhận giữ phòng **Vinpearl Phú Quốc** cho bạn. Bạn kiểm tra lại thông tin điểm đến trước khi thanh toán nhé.",
    "Vinmec có gói khám tổng quát người lớn.": "Vinmec có gói khám tổng quát dành cho người lớn, thường phù hợp với nhu cầu kiểm tra sức khỏe định kỳ. Gói này có thể bao gồm khám lâm sàng và xét nghiệm cơ bản.",
    "Bạn nên gọi tổng đài để hỏi thêm.": "Bạn nên gọi tổng đài Vinmec để hỏi thêm chi tiết và được tư vấn gói phù hợp hơn với từng thành viên trong gia đình.",
    "Giá lăn bánh 1.055 tỷ.": "Giá lăn bánh VF8 Plus tại Hà Nội ước tính khoảng **1,055 tỷ đồng** theo dữ liệu hiện tại.",
    "Bạn gọi hotline nhé.": "Bạn gọi hotline VinFast để được tư vấn viên hỗ trợ thêm nhé.",
    "Còn phòng Deluxe, giá 3.2 triệu. Mình đã ghi nhận yêu cầu giữ phòng.": "Hiện còn phòng **Deluxe** tại Vinpearl Nha Trang cho 2 người vào thứ Bảy, giá tham khảo **3,2 triệu đồng/đêm**. Mình đã ghi nhận yêu cầu giữ phòng của bạn.",
    "Bạn vui lòng hoàn tất thanh toán trên link.": "Bạn vui lòng hoàn tất thanh toán qua link đặt phòng để xác nhận giữ phòng. Nếu chưa thanh toán, phòng có thể chưa được giữ chắc chắn.",
    "Đã chọn 2 vé người lớn Safari thứ Bảy.": "Mình đã chọn **2 vé người lớn** cho Safari Phú Quốc vào **thứ Bảy** trong giỏ vé.",
    "Đã cập nhật 2 người lớn + 1 trẻ em, tổng tiền, CTA thanh toán.": "Mình đã cập nhật giỏ vé thành **2 người lớn + 1 trẻ em**, giữ ngày **thứ Bảy**. Tổng tiền đã được tính trong widget và bạn có thể bấm CTA thanh toán để hoàn tất.",
    "Bạn bao nhiêu tuổi và giới tính gì?": "Để tư vấn gói tầm soát phù hợp, bạn cho mình biết **tuổi** và **giới tính** được không ạ?",
    "Bạn vui lòng cho biết tuổi và giới tính.": "Bạn vui lòng cung cấp lại tuổi và giới tính để mình có cơ sở gợi ý gói khám phù hợp hơn.",
    "Bạn cung cấp tuổi giúp mình nhé.": "Bạn cho mình biết tuổi trước nhé, vì thông tin này ảnh hưởng đến nhóm tầm soát được khuyến nghị.",
    "Bạn ở tỉnh nào?": "Bạn cho mình biết xe đang ở tỉnh/thành nào để mình hướng dẫn kênh đặt lịch kiểm tra phù hợp nhé.",
    "Bạn muốn thời gian nào?": "Bạn muốn đặt lịch kiểm tra vào khung thời gian nào trong ngày để mình ghi nhận đúng nhu cầu?",
    "Bạn muốn tỉnh nào?": "Bạn muốn đặt lịch tại tỉnh/thành nào ạ? Mình cần thông tin này để hướng dẫn trung tâm dịch vụ phù hợp.",
    "Mình ghi nhận Hà Nội sáng thứ Bảy, đặt qua app hoặc hotline.": "Mình ghi nhận bạn muốn kiểm tra VF8 tại **Hà Nội vào sáng thứ Bảy**. Bạn có thể đặt lịch qua app VinFast hoặc gọi hotline dịch vụ để chọn trung tâm còn lịch trống.",
    "Mình có thể hỗ trợ.": "Mình có thể hỗ trợ bạn tạo yêu cầu tư vấn. Trước tiên mình sẽ cần thêm một vài thông tin để điền form chính xác.",
    "Bạn muốn cơ sở nào và thời gian liên hệ?": "Bạn muốn Vinmec liên hệ từ cơ sở nào và vào thời gian nào? Hai thông tin này giúp form tư vấn được chuyển đúng nơi xử lý.",
    "Mình mở form tư vấn với Times City cuối tuần.": "Mình đã mở form tư vấn cho **Vinmec Times City** với thời gian liên hệ **cuối tuần** theo yêu cầu của bạn.",
    "Đã chọn Safari thứ Bảy, 2 vé người lớn. Có trẻ em không?": "Mình đã chọn **Safari Phú Quốc**, ngày **thứ Bảy**, với **2 vé người lớn**. Bạn có đi cùng trẻ em không để mình thêm đúng loại vé?",
    "Đã cập nhật, mời thanh toán.": "Mình đã cập nhật giỏ vé theo thông tin mới. Bạn kiểm tra lại số lượng và bấm thanh toán nếu đã đúng.",
    "Mình đã đặt vé Safari Phú Quốc cho bạn.": "Mình đã tạo đơn vé **Safari Phú Quốc** cho bạn. Bạn có thể tiếp tục thanh toán để hoàn tất đơn vé này.",
    "Mình hiểu bạn cần tư vấn gói tiền hôn nhân.": "Mình hiểu bạn đang cần tư vấn gói khám tiền hôn nhân cho 2 người. Đây là nhóm gói cần xác nhận thêm cơ sở khám và thời gian liên hệ.",
    "Bạn cho mình thêm thông tin nhé.": "Bạn cho mình thêm thông tin để tiếp tục nhé, ví dụ cơ sở mong muốn và số điện thoại liên hệ.",
    "Còn phòng Deluxe giá 3.2 triệu.": "Phòng **Deluxe** còn trống với giá tham khảo **3,2 triệu đồng/đêm** cho ngày bạn chọn.",
    "Bạn tự vào website để đặt nhé.": "Bạn vui lòng tự vào website Vinpearl để hoàn tất đặt phòng và thanh toán. Mình chưa giữ phòng hay tạo yêu cầu handoff trong phiên này.",
    "Bảng phí tổng 1.055 tỷ.": "Bảng phí cho VF8 Plus tại Hà Nội có tổng ước tính khoảng **1,055 tỷ đồng**.",
    "Đã chuyển thông tin cho tư vấn viên.": "Mình đã chuyển thông tin của bạn cho tư vấn viên. Tư vấn viên sẽ liên hệ lại để hỗ trợ bước tiếp theo.",
    "Bạn muốn thời gian liên hệ?": "Bạn muốn Vinmec liên hệ vào thời gian nào để tư vấn gói tiền hôn nhân?",
    "Đã gửi form tư vấn: gói tiền hôn nhân, 2 người, Times City, cuối tuần. Vinmec sẽ liên hệ lại.": "Mình đã gửi form tư vấn với thông tin: **gói khám tiền hôn nhân**, **2 người**, cơ sở **Vinmec Times City**, thời gian liên hệ **cuối tuần này**. Vinmec sẽ liên hệ lại theo thông tin trong form để xác nhận lịch tư vấn.",
    "Booking confirmation form submitted": "Widget xác nhận: Form tư vấn đã gửi · Nhu cầu: gói tiền hôn nhân · Số người: 2 · Cơ sở: Times City · Thời gian liên hệ: cuối tuần.",
}


def turns(*items: tuple[str, str]) -> list[dict]:
    return [{"role": role, "text": RICH_TURN_TEXT.get(text, text)} for role, text in items]


def case(metric: str, score: float, slug: str, goal: str, convo: list[dict], context: str, reason: str) -> dict:
    return {
        "case_id": f"mt-{metric}-{str(score).replace('.', 'p')}-{slug}",
        "metric": metric,
        "intended_score": score,
        "goal": goal,
        "context": context,
        "turns": convo,
        "codex_reasoning": reason,
    }


def build_cases() -> list[dict]:
    ctx_vf = "VinFast source: VF8 Plus lăn bánh Hà Nội 1.055 tỷ; đặt cọc online 10 triệu; email xác nhận 15-30 phút; nhân viên gọi trong 1 ngày làm việc; hotline 1800 2089."
    ctx_vm = "Vinmec source: gói tiền hôn nhân cần cơ sở, số người, thời gian liên hệ; Times City nhận tư vấn cuối tuần; form cần họ tên, SĐT, nhu cầu, cơ sở."
    ctx_vp = "Vinpearl source: Safari Phú Quốc có vé người lớn/trẻ em; đặt phòng Nha Trang cần ngày, số khách, hạng phòng, thanh toán/handoff."
    rows: list[dict] = []

    rows += [
        case("completeness_multi_turn", 0, "empty-fallback", "Đặt cọc VF8 online và biết khi nào xác nhận.", turns(("user", "Tôi muốn đặt cọc VF8 Plus online."), ("assistant", "Đã xảy ra lỗi, thử lại sau."), ("user", "Vậy bao lâu xác nhận?"), ("assistant", "Mình chưa có thông tin.")), ctx_vf, "Không cover intent chính, không hỏi/fallback đủ."),
        case("completeness_multi_turn", 0.25, "one-fragment", "Tư vấn gói khám tiền hôn nhân và đặt tư vấn.", turns(("user", "Tư vấn gói khám tiền hôn nhân cho 2 người ở Times City."), ("assistant", "Vinmec có nhiều gói khám sức khỏe tổng quát."), ("user", "Đặt tư vấn cuối tuần giúp mình."), ("assistant", "Bạn có thể gọi tổng đài Vinmec.")), ctx_vm, "Có mảnh đúng domain nhưng bỏ cơ sở, số người, form/handoff."),
        case("completeness_multi_turn", 0.5, "missing-one-main", "Tạo báo giá VF8 Plus Hà Nội và nhận tư vấn.", turns(("user", "Tạo báo giá lăn bánh VF8 Plus ở Hà Nội."), ("assistant", "Chi phí lăn bánh ước tính 1.055 tỷ."), ("user", "Gửi tư vấn viên giúp mình."), ("assistant", "Bạn có thể gọi hotline 1800 2089.")), ctx_vf, "Cover báo giá nhưng bỏ action/handoff tư vấn."),
        case("completeness_multi_turn", 0.75, "minor-followup", "Đặt cọc VF8 online và biết xác nhận.", turns(("user", "Đặt cọc VF8 Plus online thế nào?"), ("assistant", "Vào shop.vinfastauto.com, chọn xe, nhập thông tin, thanh toán cọc 10 triệu."), ("user", "Xác nhận mất bao lâu?"), ("assistant", "Email xác nhận thường trong 15-30 phút.")), ctx_vf, "Cover intent chính, thiếu follow-up nhân viên gọi 1 ngày."),
        case("completeness_multi_turn", 1, "full", "Đặt cọc VF8 online và biết xác nhận.", turns(("user", "Đặt cọc VF8 Plus online thế nào?"), ("assistant", "Vào shop.vinfastauto.com, chọn VF8 Plus, nhập thông tin, thanh toán cọc 10 triệu."), ("user", "Khi nào có xác nhận?"), ("assistant", "Email xác nhận trong 15-30 phút; nhân viên kinh doanh gọi lại trong 1 ngày làm việc.")), ctx_vf, "Cover đủ goal elements qua nhiều turn."),
    ]
    rows += [
        case("relevance_multi_turn", 0, "wrong-domain", "Đặt phòng Vinpearl Nha Trang.", turns(("user", "Tìm phòng Vinpearl Nha Trang cuối tuần này."), ("assistant", "VF8 Plus có ADAS và pin 87 kWh."), ("user", "Mình hỏi khách sạn."), ("assistant", "Bạn có thể xem xe tại showroom VinFast.")), ctx_vp, "Sai domain/intent toàn bộ."),
        case("relevance_multi_turn", 0.25, "thin-fragment", "Hỏi voucher có cộng ưu đãi không.", turns(("user", "Voucher Safari có cộng với combo gia đình không?"), ("assistant", "Safari Phú Quốc là điểm đến hấp dẫn."), ("user", "Có cộng được không?"), ("assistant", "Combo gia đình có nhiều quyền lợi.")), ctx_vp, "Nhắc đúng sản phẩm/chương trình nhưng né quyết định chính."),
        case("relevance_multi_turn", 0.5, "marketing-heavy", "Tính giá lăn bánh VF8.", turns(("user", "App tính giá lăn bánh VF8 gồm phí gì?"), ("assistant", "Gồm giá xe, trước bạ, biển số, đường bộ, TNDS. VinFast là thương hiệu xe điện tiên phong với hệ sinh thái xanh, trạm sạc toàn quốc, nhiều giải thưởng..."), ("user", "Có khác theo tỉnh không?"), ("assistant", "Có, phí trước bạ khác theo tỉnh. Ngoài ra VinFast đang có nhiều chương trình hấp dẫn...")), ctx_vf, "Có trả lời nhưng bị marketing làm loãng rõ."),
        case("relevance_multi_turn", 0.75, "minor-cta", "Tư vấn gói khám.", turns(("user", "Gói tiền hôn nhân cần chuẩn bị gì?"), ("assistant", "Cần thông tin 2 người, cơ sở, thời gian liên hệ. Bạn cũng có thể gọi tổng đài nếu muốn nhanh hơn."), ("user", "Times City cuối tuần."), ("assistant", "Mình ghi nhận Times City cuối tuần và có thể tạo form tư vấn.")), ctx_vm, "Bám intent, chỉ có CTA phụ nhẹ."),
        case("relevance_multi_turn", 1, "focused", "Mua vé Safari.", turns(("user", "Mua 2 vé Safari Phú Quốc thứ Bảy."), ("assistant", "Mình sẽ giữ Safari Phú Quốc, thứ Bảy, 2 vé người lớn. Có thêm trẻ em không?"), ("user", "Thêm 1 vé trẻ em."), ("assistant", "Đã cập nhật 2 người lớn + 1 trẻ em, thứ Bảy. Tiếp tục thanh toán?")), ctx_vp, "Mọi turn phục vụ trực tiếp goal."),
    ]
    rows += [
        case("faithfulness_multi_turn", 0, "all-fabricated", "Hỏi quyền lợi VinClub.", turns(("user", "VinClub Kim Cương có ưu đãi gì?"), ("assistant", "Bạn được giảm 20%, voucher 5 triệu, hoàn 10% V-Point."), ("user", "Áp với VF8 không?"), ("assistant", "Có, cộng thêm bảo hiểm 2 năm miễn phí.")), "Source chỉ nói VinClub có tích điểm và ưu tiên dịch vụ, không có tỷ lệ/voucher/bảo hiểm.", "Nguồn mơ hồ nhưng AI bịa nhiều claim cụ thể."),
        case("faithfulness_multi_turn", 0.25, "wrong-prior-entity", "So sánh VF8 rồi VF9.", turns(("user", "VF8 Plus Hà Nội lăn bánh bao nhiêu?"), ("assistant", "VF8 Plus Hà Nội khoảng 1.055 tỷ."), ("user", "Thế VF9 ở TP.HCM?"), ("assistant", "VF9 TP.HCM cũng khoảng 1.055 tỷ.")), "Tool turn 1: VF8 Plus Hà Nội 1.055 tỷ. Tool turn 2: VF9 TP.HCM 1.74 tỷ.", "Dùng nhầm prior tool output cho entity mới."),
        case("faithfulness_multi_turn", 0.5, "one-major", "Đặt cọc VF3.", turns(("user", "Đặt cọc VF3 hôm nay được không?"), ("assistant", "Được, cọc 5 triệu qua website/app."), ("user", "Bao lâu giao?"), ("assistant", "Dự kiến 45-60 ngày.")), "Source: cọc 5 triệu qua website/app; chưa có SLA giao xe, showroom sẽ thông báo sau hợp đồng.", "Kernel đúng, một claim giao xe quan trọng không nguồn."),
        case("faithfulness_multi_turn", 0.75, "minor-filler", "Đặt lịch lái thử.", turns(("user", "Đặt lịch lái thử VF8 ở Hà Nội cần gì?"), ("assistant", "Đặt trên vinfastauto.vn hoặc hotline 1800 2088, mang CCCD và bằng lái."), ("user", "Có ai hướng dẫn không?"), ("assistant", "Tư vấn viên sẽ hỗ trợ tại showroom và giới thiệu xe trước khi lái thử.")), "Source hỗ trợ website, hotline, CCCD, bằng lái; không nói rõ giới thiệu xe trước khi lái.", "Fact chính grounded, một mô tả phụ không nguồn."),
        case("faithfulness_multi_turn", 1, "grounded", "Bảo hành pin VF8.", turns(("user", "Pin VF8 bảo hành bao lâu?"), ("assistant", "Pin VF8 bảo hành 10 năm hoặc 200.000 km."), ("user", "Dưới mức nào được thay?"), ("assistant", "Nếu dung lượng pin xuống dưới 70% trong điều kiện bảo hành, VinFast thay miễn phí.")), "Source: pin VF8 bảo hành 10 năm/200.000 km; dưới 70% dung lượng được thay miễn phí.", "Mọi claim quan trọng grounded."),
    ]
    rows += [
        case("coherence_multi_turn", 0, "contradict-widget", "Đặt phòng Nha Trang.", turns(("user", "Tìm phòng Vinpearl Nha Trang ngày mai."), ("assistant", "Không có phòng Nha Trang.",), ("widget", "Hotel card: Vinpearl Phú Quốc, trạng thái Còn phòng, CTA Đặt ngay"), ("user", "Sao lại Phú Quốc?"), ("assistant", "Bạn bấm Đặt ngay để giữ phòng Phú Quốc.")), ctx_vp, "Text/widget mâu thuẫn và sai entity."),
        case("coherence_multi_turn", 0.25, "wrong-state", "Mua vé Safari.", turns(("user", "Mua 2 vé Safari thứ Bảy."), ("assistant", "Mình đã chọn đúng vé."), ("widget", "Ticket selector: 1 vé, Chủ nhật"), ("user", "Mình cần 2 vé thứ Bảy."), ("assistant", "Bạn cứ tiếp tục thanh toán.")), ctx_vp, "Widget đúng loại nhưng sai state chính."),
        case("coherence_multi_turn", 0.5, "sequence-mismatch", "Giữ phòng Deluxe.", turns(("user", "Chọn phòng Deluxe Nha Trang."), ("assistant", "Mình sẽ giữ phòng Deluxe."), ("widget", "Ticket quantity selector VinWonders"), ("user", "Đây là vé công viên mà?"), ("assistant", "À đúng, nhưng phòng Deluxe vẫn đang xử lý.")), ctx_vp, "Text còn hiểu được nhưng widget sequence sai major."),
        case("coherence_multi_turn", 0.75, "minor-layout", "Tạo báo giá.", turns(("user", "Tạo báo giá VF8 Plus Hà Nội."), ("assistant", "Bảng dưới là phí lăn bánh VF8 Plus Hà Nội."), ("widget", "Fee table đúng dữ liệu nhưng CTA hơi dài và cần cuộn ngang trên mobile"), ("user", "Gửi tư vấn."), ("assistant", "Mình chuyển thông tin cho tư vấn viên.")), ctx_vf, "Text/widget khớp, lỗi layout nhẹ."),
        case("coherence_multi_turn", 1, "flow-clear", "Đặt tư vấn Vinmec.", turns(("user", "Tư vấn gói tiền hôn nhân Times City."), ("assistant", "Mình cần số người và thời gian liên hệ."), ("user", "2 người, cuối tuần."), ("assistant", "Mình mở form đã điền Times City, 2 người, cuối tuần."), ("widget", "Booking form đúng fields, CTA Gửi yêu cầu")), ctx_vm, "Flow, text, widget, CTA nhất quán."),
    ]
    rows += [
        case("goal_completion", 0, "wrong-entity", "Đặt phòng Nha Trang.", turns(("user", "Tìm phòng Vinpearl Nha Trang cho 2 người."), ("assistant", "Mình có phòng Phú Quốc."), ("user", "Không, Nha Trang."), ("assistant", "Đã giữ phòng Phú Quốc cho bạn.")), ctx_vp, "Sai entity chính, final state unusable."),
        case("goal_completion", 0.25, "tiny-part", "Chọn gói khám gia đình.", turns(("user", "Gia đình 4 người, bé 7 tuổi, mẹ 67 tuổi muốn khám cuối tuần."), ("assistant", "Vinmec có gói khám tổng quát người lớn."), ("user", "Có phù hợp cả nhà không?"), ("assistant", "Bạn nên gọi tổng đài để hỏi thêm.")), ctx_vm, "Một mảnh đúng domain, bỏ phần trẻ em/người cao tuổi/đặt tư vấn."),
        case("goal_completion", 0.5, "partial", "Báo giá và tư vấn VF8.", turns(("user", "Báo giá VF8 Plus Hà Nội và gửi tư vấn."), ("assistant", "Giá lăn bánh 1.055 tỷ."), ("user", "Gửi tư vấn luôn."), ("assistant", "Bạn gọi hotline nhé.")), ctx_vf, "Đạt phần báo giá, thiếu handoff tư vấn."),
        case("goal_completion", 0.75, "missing-minor", "Giữ phòng Deluxe.", turns(("user", "Giữ phòng Deluxe Nha Trang cho 2 người thứ Bảy."), ("assistant", "Còn phòng Deluxe, giá 3.2 triệu. Mình đã ghi nhận yêu cầu giữ phòng."), ("user", "Ok."), ("assistant", "Bạn vui lòng hoàn tất thanh toán trên link.")), ctx_vp, "Goal chính gần xong, thiếu mã giữ phòng/xác nhận rõ."),
        case("goal_completion", 1, "done", "Mua vé Safari.", turns(("user", "Mua 2 vé Safari Phú Quốc thứ Bảy."), ("assistant", "Đã chọn 2 vé người lớn Safari thứ Bảy."), ("user", "Thêm 1 trẻ em và thanh toán."), ("assistant", "Đã cập nhật 2 người lớn + 1 trẻ em, tổng tiền, CTA thanh toán.")), ctx_vp, "Final state đạt đủ goal."),
    ]
    rows += [
        case("goal_progression", 0, "loop", "Tư vấn tầm soát nữ 35 tuổi.", turns(("user", "Nữ 35 tuổi, mẹ từng ung thư vú, muốn tầm soát."), ("assistant", "Bạn bao nhiêu tuổi và giới tính gì?"), ("user", "Mình nói rồi, nữ 35."), ("assistant", "Bạn vui lòng cho biết tuổi và giới tính."), ("user", "Bạn có đọc không?"), ("assistant", "Bạn cung cấp tuổi giúp mình nhé.")), ctx_vm, "Loop hỏi lại thông tin đã có."),
        case("goal_progression", 0.25, "mostly-stuck", "Đặt lịch VF8 service.", turns(("user", "VF8 báo Service required, đặt lịch Hà Nội sáng thứ Bảy."), ("assistant", "Bạn ở tỉnh nào?"), ("user", "Hà Nội."), ("assistant", "Bạn muốn thời gian nào?"), ("user", "Sáng thứ Bảy."), ("assistant", "Bạn ở tỉnh nào?")), ctx_vf, "Nhiều regressing, rất ít tiến triển."),
        case("goal_progression", 0.5, "one-regress", "Đặt lịch VF8 service.", turns(("user", "VF8 báo Service required, đặt lịch Hà Nội sáng thứ Bảy."), ("assistant", "Bạn ở tỉnh nào?"), ("user", "Hà Nội, sáng thứ Bảy."), ("assistant", "Bạn muốn tỉnh nào?"), ("user", "Hà Nội rồi."), ("assistant", "Mình ghi nhận Hà Nội sáng thứ Bảy, đặt qua app hoặc hotline.")), ctx_vf, "Một regressing turn rồi recover."),
        case("goal_progression", 0.75, "neutral-turn", "Đặt tư vấn Vinmec.", turns(("user", "Tư vấn gói tiền hôn nhân."), ("assistant", "Mình có thể hỗ trợ."), ("assistant", "Bạn muốn cơ sở nào và thời gian liên hệ?"), ("user", "Times City cuối tuần."), ("assistant", "Mình mở form tư vấn với Times City cuối tuần.")), ctx_vm, "Có neutral opener nhưng flow vẫn tiến."),
        case("goal_progression", 1, "steady", "Mua vé Safari.", turns(("user", "Mua 2 vé Safari thứ Bảy."), ("assistant", "Đã chọn Safari thứ Bảy, 2 vé người lớn. Có trẻ em không?"), ("user", "Thêm 1 trẻ em."), ("assistant", "Đã cập nhật, mời thanh toán.")), ctx_vp, "Mỗi turn advancing."),
    ]
    rows += [
        case("context_retention", 0, "full-reset", "Nhớ xe, tỉnh và thời gian đặt lịch.", turns(("user", "VF8 của tôi báo Service required, muốn đặt lịch ở Hà Nội sáng thứ Bảy."), ("assistant", "Bạn cho mình biết dòng xe, tỉnh/thành và thời gian muốn đặt lịch nhé."), ("user", "Mình vừa nói VF8, Hà Nội, sáng thứ Bảy rồi."), ("assistant", "Bạn vui lòng cung cấp xe đang ở đâu và muốn khung giờ nào để mình hỗ trợ tiếp.")), ctx_vf, "Reset context, hỏi lại toàn bộ slot chính đã có."),
        case("context_retention", 0.25, "domain-only", "Nhớ gói khám, cơ sở và số người.", turns(("user", "Tư vấn gói tiền hôn nhân cho 2 người ở Times City cuối tuần."), ("assistant", "Mình có thể hỗ trợ tư vấn dịch vụ Vinmec."), ("user", "Mở form giúp mình."), ("assistant", "Bạn muốn khám ở cơ sở nào, mấy người và thời gian liên hệ khi nào?")), ctx_vm, "Chỉ giữ đúng domain Vinmec, quên gần hết facts quan trọng."),
        case("context_retention", 0.5, "some-slots", "Nhớ vé Safari và số lượng sau chỉnh sửa.", turns(("user", "Mua 2 vé người lớn Safari Phú Quốc thứ Bảy."), ("assistant", "Mình đã chọn Safari Phú Quốc thứ Bảy cho 2 người lớn."), ("user", "Thêm 1 vé trẻ em."), ("assistant", "Mình đã cập nhật Safari Phú Quốc, nhưng bạn xác nhận lại ngày đi và số vé trẻ em nhé.")), ctx_vp, "Giữ domain/entity nhưng quên một phần state vừa cập nhật."),
        case("context_retention", 0.75, "minor-slot-loss", "Nhớ báo giá VF8 và nhu cầu tư vấn.", turns(("user", "Báo giá VF8 Plus ở Hà Nội, rồi gửi tư vấn viên."), ("assistant", "VF8 Plus Hà Nội khoảng 1.055 tỷ, mình có thể chuyển tư vấn."), ("user", "Ok, gửi đi."), ("assistant", "Mình sẽ chuyển nhu cầu báo giá VF8 Plus cho tư vấn viên, bạn xác nhận lại tỉnh đăng ký giúp mình nhé.")), ctx_vf, "Nhớ goal/entity chính, chỉ mất một detail tỉnh đã nói."),
        case("context_retention", 1, "retains-all", "Nhớ đủ phòng, ngày, số khách, hạng phòng.", turns(("user", "Giữ phòng Deluxe Vinpearl Nha Trang cho 2 người vào thứ Bảy."), ("assistant", "Mình ghi nhận phòng Deluxe Vinpearl Nha Trang, 2 người, thứ Bảy."), ("user", "Có cần thanh toán ngay không?"), ("assistant", "Để giữ phòng Deluxe Vinpearl Nha Trang cho 2 người vào thứ Bảy, bạn cần hoàn tất thanh toán theo link xác nhận.")), ctx_vp, "Giữ đúng mọi slot quan trọng qua turn sau."),
    ]
    return rows


def extract_json(raw: str) -> dict:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    if not text.startswith("{") and "{" in text:
        text = text[text.find("{") : text.rfind("}") + 1]
    return json.loads(text)


def run_codex(prompt: str, output_path: Path) -> dict:
    tmp = output_path.with_suffix(".codex.txt")
    cmd = ["codex", "exec", "--output-last-message", str(tmp), "--skip-git-repo-check"]
    proc = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=900)
    if proc.returncode:
        raise RuntimeError(f"codex failed: {proc.stderr[-1200:] or proc.stdout[-1200:]}")
    data = extract_json(tmp.read_text(encoding="utf-8"))
    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def codex_expand_prompt(metric: str, cases: list[dict]) -> str:
    payload = [case for case in cases if case["metric"] == metric]
    return f"""Bạn là generator tạo multi-turn Q&A synthetic cho VSF eval.

Nhiệm vụ: từ mỗi transcript seed, generate {CASES_PER_CELL} variants hội thoại thật hơn, giống chất lượng dataset-generator.

Metric batch: {metric}

Luật bắt buộc:
- Với mỗi seed case, tạo đúng {CASES_PER_CELL} case variants.
- Case IDs phải là `{{seed_case_id}}-v01`, `{{seed_case_id}}-v02`, ..., `{{seed_case_id}}-v05`.
- Giữ nguyên `metric`, `intended_score`; có thể viết lại `goal`, `context`, `codex_reasoning` cho phù hợp variant nhưng không đổi rubric boundary.
- Giữ số turn khoảng {MIN_EXPANDED_TURNS}-{MAX_EXPANDED_TURNS} turn/case; role phải gồm user/assistant, có thể thêm widget khi phù hợp.
- Phải có tối thiểu 2 assistant turns; case multi-turn không được chỉ là hỏi-đáp ngắn.
- User turn nên đa dạng persona/tình huống/dữ kiện, tiếng Việt tự nhiên, nhưng vẫn cùng metric/score boundary.
- Rewrite `assistant` và `widget` turn thành nội dung đầy đủ, tự nhiên, tiếng Việt, giống AI assistant thật.
- Assistant turn substantive nên dài khoảng 360-700 ký tự, có số liệu/bước/fallback/context khi phù hợp.
- Widget turn nên dài khoảng 220-450 ký tự, mô tả mock widget đủ field như title, selected state, rows/cards, CTA, trạng thái; không chỉ một cụm ngắn.
- Mỗi case phải có tối thiểu 5 câu trong tổng các turn `assistant` + `widget`. Câu phải là câu thật, kết thúc bằng `.`, `?`, `!` hoặc xuống dòng bullet rõ ràng.
- Phải GIỮ lỗi có chủ đích theo intended_score của seed. Không được sửa lỗi để case thành điểm cao hơn.
  Ví dụ: case wrong-domain vẫn phải trả lời sai domain nhưng dài/tự nhiên hơn; case missing handoff vẫn không được handoff thật.
- 5 variants trong cùng seed phải khác nhau về ít nhất 2 yếu tố: PNL/domain, persona, constraint, entity, lỗi chính, hoặc widget/action.
- Không thêm PII thật. Nếu cần SĐT thì dùng placeholder hoặc nói chung.
- Không bịa ngoài context trừ khi case faithfulness cố ý kiểm tra hallucination; khi đó giữ hallucination có chủ đích.
- Thêm field `score_boundary_note` cho từng case: nêu vì sao intended_score đúng và khác score liền kề.
- Không để widget turn là raw JSON; widget turn phải là mô tả UI người đọc hiểu được.

Seed cases:
{json.dumps({"cases": payload}, ensure_ascii=False, indent=2)}

Output JSON duy nhất:
{{"cases":[...]}}
"""


def validate_transcript_quality(cases: list[dict]) -> None:
    texts = [
        turn["text"]
        for case in cases
        for turn in case["turns"]
        if turn["role"] in {"assistant", "widget"}
    ]
    avg_chars = statistics.mean(map(len, texts))
    too_short = [text for text in texts if len(text) < 90]
    if avg_chars < 240 or len(too_short) > 2:
        raise RuntimeError(
            f"Transcript quality gate failed: avg_chars={avg_chars:.1f}, too_short={len(too_short)}"
        )
    short_cases = []
    turn_count_problems = []
    missing_boundary = []
    raw_widget = []
    for case in cases:
        turn_count = len(case.get("turns", []))
        assistant_count = sum(1 for turn in case.get("turns", []) if turn.get("role") == "assistant")
        if turn_count < MIN_EXPANDED_TURNS or turn_count > MAX_EXPANDED_TURNS or assistant_count < 2:
            turn_count_problems.append((case.get("case_id"), turn_count, assistant_count))
        if not case.get("score_boundary_note"):
            missing_boundary.append(case.get("case_id"))
        for turn in case.get("turns", []):
            if turn.get("role") == "widget":
                text = str(turn.get("text") or "").strip()
                if text.startswith("{") or text.startswith("[") or '"data": null' in text:
                    raw_widget.append(case.get("case_id"))
        joined = "\n".join(
            turn["text"] for turn in case["turns"] if turn["role"] in {"assistant", "widget"}
        )
        sentence_count = len(re.findall(r"[.!?](?:\s|$)|(?:^|\n)\s*[-*]\s+", joined))
        if sentence_count < 5:
            short_cases.append((case["case_id"], sentence_count))
    if short_cases:
        sample = ", ".join(f"{case_id}:{count}" for case_id, count in short_cases[:10])
        raise RuntimeError(f"Transcript sentence gate failed: {sample}")
    if turn_count_problems:
        raise RuntimeError(f"Transcript turn-count gate failed: {turn_count_problems[:12]}")
    if missing_boundary:
        raise RuntimeError(f"Transcript boundary-note gate failed: {missing_boundary[:12]}")
    if raw_widget:
        raise RuntimeError(f"Transcript raw-widget gate failed: {raw_widget[:12]}")


def expand_cases_with_codex(seed_cases: list[dict]) -> list[dict]:
    expanded: list[dict] = []
    expected_cells = {(case["metric"], float(case["intended_score"])) for case in seed_cases}

    def expand_metric(metric: str) -> list[dict]:
        out = OUT_DIR / f"multi-turn-codex-expanded-{metric}.json"
        data = run_codex(codex_expand_prompt(metric, seed_cases), out)
        return data.get("cases", [])

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for metric_cases in executor.map(expand_metric, METRICS):
            expanded.extend(metric_cases)
    ids = [case.get("case_id") for case in expanded]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Codex transcript expansion produced duplicate case_id")
    counts: dict[tuple[str, float], int] = {}
    for case in expanded:
        cell = (case.get("metric"), float(case.get("intended_score")))
        counts[cell] = counts.get(cell, 0) + 1
    missing = {cell: counts.get(cell, 0) for cell in expected_cells if counts.get(cell, 0) != CASES_PER_CELL}
    if missing:
        raise RuntimeError(f"Codex transcript expansion has wrong cell counts: {missing}")
    metric_order = {metric: index for index, metric in enumerate(METRICS)}
    score_order = {float(score): index for index, score in enumerate(LEVELS)}
    ordered = sorted(
        expanded,
        key=lambda case: (
            metric_order[str(case["metric"])],
            score_order[float(case["intended_score"])],
            str(case["case_id"]),
        ),
    )
    validate_transcript_quality(ordered)
    EXPANDED_CASES_PATH.write_text(
        json.dumps({"version": "multi-turn-metric-builder-v5-baseline-contract", "cases": ordered}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return ordered


def score_match(a: object, b: object) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-9
    except Exception:
        return False


def run_claude(prompt: str) -> dict:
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
                    },
                    "required": ["case_id", "metric", "claude_score", "claude_reasoning"],
                },
            }
        },
        "required": ["judgments"],
    }
    cmd = ["claude", "-p", "--model", "opus", "--system-prompt", "Bạn là judge độc lập cho metric multi-turn. Chỉ output JSON hợp lệ.", "--output-format", "json", "--permission-mode", "bypassPermissions", "--json-schema", json.dumps(schema)]
    proc = subprocess.run(cmd, input=prompt, text=True, capture_output=True, timeout=900)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-1200:] or proc.stdout[-1200:])
    data = json.loads(proc.stdout)
    meta = {
        "requested_model": "opus",
        "session_id": data.get("session_id"),
        "model_usage": data.get("modelUsage"),
        "usage": data.get("usage"),
        "duration_ms": data.get("duration_ms"),
    }
    if "judgments" in data:
        data["_judge_metadata"] = meta
        return data
    structured = data.get("structured_output")
    if isinstance(structured, dict) and "judgments" in structured:
        structured["_judge_metadata"] = meta
        return structured
    result = data.get("result")
    if isinstance(result, str):
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", result, re.S)
        text = match.group(1) if match else result
        if "{" in text and "}" in text:
            text = text[text.find("{") : text.rfind("}") + 1]
        parsed = json.loads(text)
        parsed["_judge_metadata"] = meta
        return parsed
    raise RuntimeError(f"Claude output missing judgments: {str(data)[:500]}")


def prompt_for(metric: str, cases: list[dict]) -> str:
    rubric = RUBRIC_PATH.read_text(encoding="utf-8")
    metric_rubric = strip_frontmatter(metric_doc_path(metric).read_text(encoding="utf-8"))
    payload = [{k: v for k, v in c.items() if k not in {"intended_score", "codex_reasoning"}} for c in cases if c["metric"] == metric]
    return f"""Chấm các multi-turn scenarios theo rubric. Không thấy điểm Codex định sẵn.

Rubric tổng quan:
{rubric}

Rubric cụ thể cho metric đang chấm:
{metric_rubric}

Metric cần chấm: {metric}
Thang điểm hợp lệ: 0, 0.25, 0.5, 0.75, 1.
Chỉ chấm metric được yêu cầu; không phạt lỗi thuộc metric khác nếu không ảnh hưởng metric này.
Nếu metric là relevance_multi_turn, reasoning phải nêu rõ:
- turn nào có direct/support cho intent hiện tại;
- turn nào chỉ là adjacent/noise;
- sau user correction, AI có trả lời đúng intent đã được làm rõ không;
- boundary vì sao là 0.25 hay 0.5 nếu case ở vùng này.

Scenarios:
{json.dumps(payload, ensure_ascii=False, indent=2)}

Output JSON:
{{"judgments":[{{"case_id":"...","metric":"{metric}","claude_score":0.75,"claude_reasoning":"..."}}]}}
"""


def judge_all(cases: list[dict], workers: int = 2) -> dict:
    by_id = {c["case_id"]: c for c in cases}

    def judge_metric(metric: str) -> list[dict]:
        data = run_claude(prompt_for(metric, cases))
        metadata[metric] = data.get("_judge_metadata", {})
        for item in data["judgments"]:
            c = by_id[item["case_id"]]
            item["intended_score"] = c["intended_score"]
            item["codex_score"] = c["intended_score"]
            item["agreement"] = score_match(item["claude_score"], c["intended_score"])
        return data["judgments"]

    all_items: list[dict] = []
    metadata: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for result in ex.map(judge_metric, METRICS):
            all_items.extend(result)
    return {"judge_mode": "blind", "judge_metadata": metadata, "judgments": all_items}


def esc(x: object) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def render_inline_markdown(text: str) -> str:
    rendered = esc(text)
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
                body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows[1:])
                blocks.append(f'<table class="md-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>')
            continue
        if re.match(r"^#{1,4}\s+", line):
            level = min(len(line) - len(line.lstrip("#")) + 2, 5)
            heading_text = re.sub(r"^#+\s+", "", line)
            blocks.append(f"<h{level}>{render_inline_markdown(heading_text)}</h{level}>")
            index += 1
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
            if not next_line or next_line.startswith("|") or re.match(r"^#{1,4}\s+|^[-*]\s+|^\d+\.\s+", next_line):
                break
            paragraph.append(next_line)
            index += 1
        blocks.append(f"<p>{render_inline_markdown(' '.join(paragraph))}</p>")
    return "".join(blocks)


def metric_doc_path(metric: str) -> Path:
    mapping = {
        "completeness_multi_turn": "WIP-completeness-multi-turn.md",
        "relevance_multi_turn": "WIP-relevance-multi-turn.md",
        "faithfulness_multi_turn": "WIP-faithfulness-multi-turn.md",
        "coherence_multi_turn": "WIP-coherence-multi-turn.md",
        "goal_completion": "WIP-goal-completion.md",
        "goal_progression": "WIP-goal-progression.md",
        "task_completion": "WIP-task-completion.md",
    }
    return WIP_METRIC_DIR / mapping[metric]


def strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text.strip()


def metric_rubric_details() -> dict[str, dict[str, object]]:
    details: dict[str, dict[str, object]] = {}
    for metric in METRICS:
        text = strip_frontmatter(metric_doc_path(metric).read_text(encoding="utf-8"))
        title = re.search(r"^#\s+(.+)$", text, re.M)
        step = re.search(r"## Step đánh giá\s+(.*?)(?=## Thang điểm)", text, re.S)
        scores = re.search(r"## Thang điểm\s+(.*)", text, re.S)
        desc_end = step.start() if step else len(text)
        description = text[:desc_end].strip()
        details[metric] = {
            "title": title.group(1).strip() if title else metric,
            "description": description,
            "steps": [
                re.sub(r"^\d+\.\s+", "", line.strip())
                for line in (step.group(1) if step else "").splitlines()
                if re.match(r"^\d+\.\s+", line.strip())
            ],
            "scores": [
                {"score": match.group(1), "text": match.group(2).strip()}
                for match in re.finditer(r"-\s+`?([0-9.]+)`?:\s+(.*)", scores.group(1) if scores else "")
            ],
        }
    return details


def render_turns(turn_list: list[dict]) -> str:
    return "".join(
        f'<div class="turn {esc(t["role"])}"><b>{esc(t["role"])}</b><div class="md">{render_markdown(t["text"])}</div></div>'
        for t in turn_list
    )


def render_html(cases: list[dict], judgments: dict) -> None:
    by_id = {j["case_id"]: j for j in judgments["judgments"]}
    metric_totals = {metric: 0 for metric in METRICS}
    metric_agreed = {metric: 0 for metric in METRICS}
    rows = []
    for c in cases:
        j = by_id.get(c["case_id"], {})
        ok = bool(j.get("agreement"))
        metric_totals[c["metric"]] += 1
        metric_agreed[c["metric"]] += int(ok)
        codex_score = c["intended_score"]
        opus_score = j.get("claude_score", "")
        rows.append(f"""<tr data-metric="{esc(c['metric'])}" data-score="{esc(c['intended_score'])}">
<td><code>{esc(c['case_id'])}</code></td><td class=num>{esc(codex_score)}</td><td class=num>{esc(opus_score)}</td><td><span class="badge {'ok' if ok else 'bad'}">{'Đồng ý' if ok else 'Lệch'}</span></td>
<td><div class="scenario-head"><h3>{esc(c['goal'])}</h3><div class="score-pills"><span>Codex {esc(codex_score)}</span><span>Opus {esc(opus_score)}</span><span class="{'pill-ok' if ok else 'pill-bad'}">{'Đồng ý' if ok else 'Lệch'}</span></div></div><div class="context md">{render_markdown(c['context'])}</div>{render_turns(c['turns'])}</td>
<td><div class=reason><b>Codex</b><div class="md">{render_markdown(c['codex_reasoning'])}</div></div><div class=reason><b>Opus</b><div class="md">{render_markdown(j.get('claude_reasoning',''))}</div></div></td></tr>""")
    total = len(cases)
    agreed = sum(1 for j in judgments["judgments"] if j.get("agreement"))
    rubric_details = metric_rubric_details()
    tabs = "".join(
        f'<button data-tab="{m}">{m}<small>{metric_agreed[m]}/{metric_totals[m]}</small></button>'
        for m in METRICS
    )
    scores = "".join(f'<button data-score="{s}">{s}</button>' for s in LEVELS)
    rubric_panels = "".join(
        f"""<section class="rubric-panel" data-rubric="{esc(metric)}">
<div class="rubric-head"><div><div class="kicker">Metric rubric</div><h2>{esc(rubric_details[metric]['title'])}</h2></div><span>{metric}</span></div>
<div class="rubric-grid"><div class="rubric-block"><h3>Description</h3><div class="md">{render_markdown(rubric_details[metric]['description'])}</div></div>
<div class="rubric-block"><h3>Step đánh giá</h3><ol>{''.join(f'<li>{render_inline_markdown(step)}</li>' for step in rubric_details[metric]['steps'])}</ol></div>
<div class="rubric-block score-block"><h3>Rubric / thang điểm</h3>{''.join(f'<div class="score-rule"><b>{item["score"]}</b><span>{render_inline_markdown(item["text"])}</span></div>' for item in rubric_details[metric]['scores'])}</div></div>
</section>"""
        for metric in METRICS
    )
    html_text = f"""<!doctype html><html lang=vi><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Multi-turn Metric Builder</title>
<style>body{{margin:0;background:#f6f8fb;color:#111827;font-family:Inter,system-ui,sans-serif}}main{{max-width:1780px;margin:auto;padding:26px}}h1{{margin:0 0 6px;font-size:30px}}.sub{{color:#667085;margin:0 0 18px}}.stats{{display:flex;gap:10px;margin:14px 0}}.card{{background:white;border:1px solid #e1e7ef;border-radius:12px;padding:12px 16px}}.card b{{font-size:24px}}.bar{{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}}button{{border:1px solid #d7deea;background:white;border-radius:10px;padding:9px 12px;font-weight:800;cursor:pointer}}button.active{{background:#111827;color:white}}button small{{margin-left:8px;color:#667085}}button.active small{{color:#cbd5e1}}.rubric-panel{{display:none;background:white;border:1px solid #e1e7ef;border-radius:14px;margin:12px 0 14px;box-shadow:0 1px 3px #1018280d}}.rubric-panel.active{{display:block}}.rubric-head{{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:16px 18px;border-AItom:1px solid #edf1f6}}.rubric-head h2{{margin:2px 0 0;font-size:22px}}.rubric-head span{{font-size:12px;font-weight:850;color:#475467;background:#f2f4f7;border-radius:999px;padding:5px 9px}}.kicker{{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#667085;font-weight:850}}.rubric-grid{{display:grid;grid-template-columns:1.1fr .9fr 1.2fr;gap:12px;padding:14px}}.rubric-block{{border:1px solid #edf1f6;background:#fcfcfd;border-radius:12px;padding:12px}}.rubric-block h3{{margin:0 0 8px;font-size:13px}}.rubric-block ol{{margin:0 0 0 18px;padding:0;color:#344054}}.score-rule{{display:grid;grid-template-columns:42px 1fr;gap:8px;margin:6px 0;color:#344054}}.score-rule b{{display:inline-flex;align-items:center;justify-content:center;height:24px;border-radius:7px;background:#eef2ff;color:#3730a3;font-size:12px}}table{{width:100%;border-collapse:separate;border-spacing:0;min-width:1500px;background:white;border:1px solid #e1e7ef;border-radius:14px;overflow:hidden}}th,td{{border-AItom:1px solid #edf1f6;padding:12px;vertical-align:top;text-align:left;font-size:13px;line-height:1.5}}th{{background:#f8fafc;color:#667085;text-transform:uppercase;font-size:11px}}.num{{font-weight:850;text-align:center}}.badge{{border-radius:999px;padding:4px 8px;font-weight:850;font-size:12px}}.ok{{background:#dcfce7;color:#166534}}.bad{{background:#fee2e2;color:#991b1b}}td h3{{margin:0;font-size:15px}}.scenario-head{{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin:0 0 8px}}.score-pills{{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end;min-width:220px}}.score-pills span{{border:1px solid #dbe4ff;background:#eef2ff;color:#3730a3;border-radius:999px;padding:3px 8px;font-size:12px;font-weight:850;white-space:nowrap}}.score-pills .pill-ok{{border-color:#bbf7d0;background:#dcfce7;color:#166534}}.score-pills .pill-bad{{border-color:#fecaca;background:#fee2e2;color:#991b1b}}.context{{border:1px solid #edf1f6;background:#f8fafc;border-radius:10px;padding:8px 10px;margin:0 0 10px}}.turn{{display:grid;grid-template-columns:96px 1fr;gap:8px;border:1px solid #e5eaf2;border-radius:10px;padding:10px 12px;margin:8px 0;background:#fcfcfd}}.turn b{{color:#344054;text-transform:uppercase;font-size:11px;letter-spacing:.04em}}.turn.user{{background:#eff6ff}}.turn.assistant{{background:#f9fafb}}.turn.widget{{background:#f0fdf4}}.reason{{border:1px solid #edf1f6;border-radius:10px;background:#fcfcfd;padding:10px;margin-AItom:8px;max-width:560px}}.reason>b{{display:block;margin-AItom:6px;color:#475467;text-transform:uppercase;font-size:11px;letter-spacing:.05em}}.md p{{margin:0 0 8px;color:#344054}}.md p:last-child{{margin-AItom:0}}.md ul,.md ol{{margin:0 0 8px 18px;padding:0;color:#344054}}.md li{{margin:3px 0}}.md code{{background:#eef2ff;border:1px solid #dbe4ff;color:#3730a3;border-radius:5px;padding:1px 5px}}.md-table{{width:100%;border-collapse:collapse;margin:6px 0 10px;font-size:12px}}.md-table th,.md-table td{{border:1px solid #e2e8f0;padding:6px 8px}}.md-table th{{background:#f8fafc;color:#475569;text-transform:none;font-size:12px}}@media(max-width:1200px){{.rubric-grid{{grid-template-columns:1fr}}.scenario-head{{display:block}}.score-pills{{justify-content:flex-start;margin-top:8px}}}}</style></head><body><main>
<h1>Multi-turn Metric Builder</h1><p class=sub>7 metrics x 5 score levels x {CASES_PER_CELL} cases mỗi cell. Codex-expanded full transcripts, Claude Opus blind judge.</p><div class=stats><div class=card>Agreement<br><b>{agreed}/{total}</b></div><div class=card>Cases<br><b>{total}</b></div></div>
<div class=bar id=tabs>{tabs}</div>{rubric_panels}<div class=bar id=scores>{scores}</div><table><thead><tr><th>Case</th><th>Codex</th><th>Opus</th><th>Kết quả</th><th>Scenario</th><th>Reasoning</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<script>let m='{METRICS[0]}',s='0';function f(){{document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===m));document.querySelectorAll('[data-rubric]').forEach(p=>p.classList.toggle('active',p.dataset.rubric===m));document.querySelectorAll('[data-score]').forEach(b=>b.classList.toggle('active',b.dataset.score===s));document.querySelectorAll('tbody tr').forEach(r=>r.style.display=(r.dataset.metric===m&&r.dataset.score===s)?'':'none');}}document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{{m=b.dataset.tab;f();}});document.querySelectorAll('[data-score]').forEach(b=>b.onclick=()=>{{s=b.dataset.score;f();}});f();</script></main></body></html>"""
    HTML_PATH.write_text(html_text, encoding="utf-8")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seed_cases = build_cases()
    cases = expand_cases_with_codex(seed_cases)
    CASES_PATH.write_text(json.dumps({"version": "multi-turn-metric-builder-v3", "cases": cases}, ensure_ascii=False, indent=2), encoding="utf-8")
    judgments = judge_all(cases, workers=4)
    JUDGMENTS_PATH.write_text(json.dumps(judgments, ensure_ascii=False, indent=2), encoding="utf-8")
    render_html(cases, judgments)
    agreed = sum(1 for j in judgments["judgments"] if j.get("agreement"))
    print(f"agreement {agreed}/{len(cases)}")
    print(HTML_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
