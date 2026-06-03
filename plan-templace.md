# Kế Hoạch Triển Khai Metric Framework Cho Hệ Thống VSF Evaluation
 
Tài liệu này cung cấp một cái nhìn toàn diện về kiến trúc hệ thống hiệu chuẩn (calibration) evaluation metrics hiện tại, phân tích các domain đánh giá, đề xuất các metrics mới, và vạch ra lộ trình triển khai chi tiết nhằm tối ưu hóa chất lượng đánh giá các mô hình AI/LLM.
 
---
 
## 1. Metric System Architecture
 
Hệ thống hiện tại là một standalone workspace phục vụ cho việc thiết kế, hiệu chuẩn (calibrate), smoke-test và promote các tiêu chí đánh giá (evaluation metrics) trước khi đưa vào dashboard đánh giá chính thức (`vsf-eval-platform`).
 
### Current Architecture & Data Flow
 
Hệ thống hoạt động trên hai pipeline song song:
1. **Offline Smoke Test Pipeline:** Dùng để kiểm thử nhanh cấu trúc báo cáo và wiring logic mà không tốn chi phí gọi LLM API.
2. **Online Calibration Pipeline:** Quy trình hiệu chuẩn thực tế, chạy trực tiếp các LLM Judge để đánh giá và đo đạc độ chính xác của các Rubrics mới.
 
#### 1. Offline Smoke Test Pipeline
* **Lệnh chạy:**
  ```bash
  bash scripts/smoke-generate-metric.sh
  ```
  *(Hoặc chạy trực tiếp Python: `python3 tools/metric-builder-offline-smoke.py --gold-source pnl-mcp-eval/meta-eval/metric-builder-v2/codex-faithfulness.json --judgments-source pnl-mcp-eval/meta-eval/metric-builder-v2/smoke-single-faithfulness-band-v3-judgments.json --metric faithfulness --model gpt-5.4 --out-dir /tmp/metrics-builder-smoke`)*
 
Đây là luồng hoạt động chính được cấu hình để test nhanh hệ thống trong môi trường này (không gọi LLM):
 
```text
                                  +---------------------------------------+
                                  |    scripts/smoke-generate-metric.sh   |
                                  +-------------------+-------------------+
                                                      |
                                                      v
                                  +-------------------+-------------------+
                                  | tools/metric-builder-offline-smoke.py |
                                  +-------------------+-------------------+
                                                      |
                    +---------------------------------+---------------------------------+
                    |                                                                   |
                    v (Đọc dữ liệu thô)                                                 v (Đọc dữ liệu thô)
      +-------------+-------------+                                       +-------------+-------------+
      |  codex-faithfulness.json  |                                       | smoke-single-faithfulness-  |
      |  (5 mức điểm intended:    |                                       | band-v3-judgments.json      |
      |   0.0, 0.25, ... 1.0)     |                                       | (Archived LLM Judgments)    |
      +-------------+-------------+                                       +-------------+-------------+
                    |                                                                   |
                    | (Chọn đúng 1 case/mức, convert)                                   | (Lọc judgments tương ứng)
                    v                                                                   v
      +-------------+-------------+                                       +-------------+-------------+
      | gold.jsonl                |                                       | judge-dir/                  |
      | (Định dạng case chuẩn)    |                                       | - WIP-faithfulness.jsonl    |
      |                           |                                       | - v1.1-faithfulness.jsonl   |
      +-------------+-------------+                                       +-------------+-------------+
                    |                                                                   |
                    +---------------------------------+---------------------------------+
                                                      |
                                                      v (Gọi script sinh báo cáo chéo)
                                  +-------------------+-------------------+
                                  | .claude/skills/.../meta-eval-report.py|
                                  +-------------------+-------------------+
                                                      |
                                                      v (Sinh kết quả phân tích offline)
                                  +-------------------+-------------------+
                                  |  Thư mục đầu ra:                      |
                                  |  /tmp/metrics-builder-smoke/          |
                                  |  └── report-out/                      |
                                  |      ├── calibration-matrix.html      | <--- Giao diện HTML so sánh
                                  |      ├── summary.json                 | <--- Spearman & Exact Match rate
                                  |      ├── diag-v1.1-faithfulness.md    | <--- Chẩn đoán lỗi v1.1
                                  |      └── diag-WIP-faithfulness.md     | <--- Chẩn đoán lỗi WIP
                                  +---------------------------------------+
```
 
#### 2. Online Calibration Pipeline (Quy trình chạy thực tế)
* **Lệnh chạy:**
  ```bash
  # Chạy hiệu chuẩn với 1 model judge cho 1 metric
  python3 .claude/skills/metrics-builder/scripts/run-metric-builder-v2.py --metric faithfulness --model gpt-4o
 
  # Hoặc chạy song song với nhiều model judge (hội đồng model)
  python3 .claude/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py --metric faithfulness
  ```
 
Khi bạn thiết lập hoặc thay đổi logic của Rubric (trong file `metric.md` và `reference.json`) và cần chạy hiệu chuẩn thật để đo đạc chỉ số, hệ thống sẽ sử dụng các script chạy online trong codebase để điều phối các LLM Judge khác nhau.
 
##### Bản Đồ Công Cụ (Script Map) Trong Thư Mục [.claude/skills/metrics-builder/scripts](.claude/skills/metrics-builder/scripts)
 
Để phục vụ cho quy trình chạy Online Calibration, hệ thống sử dụng bộ script bổ trợ sau:
 
| File Script | Vai trò / Nhiệm vụ chính |
|---|---|
| [run-metric-builder-v2.py](.claude/skills/metrics-builder/scripts/run-metric-builder-v2.py) | Điều phối chạy hiệu chuẩn 1 metric với 1 mô hình LLM Judge cụ thể. |
| [run-metric-builder-multi-judge.py](.claude/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py) | Điều phối chạy hiệu chuẩn 1 metric trên nhiều LLM Judges (hội đồng) để đo tỉ lệ Agreement Rate. |
| [meta-eval-judge.py](.claude/skills/metrics-builder/scripts/meta-eval-judge.py) | Giao tiếp API để gọi LLM Judge chấm điểm các test case dựa trên Rubric. |
| [meta-eval-report.py](.claude/skills/metrics-builder/scripts/meta-eval-report.py) | Sinh báo cáo HTML (`calibration-matrix.html`), tóm tắt JSON (`summary.json`) và chẩn đoán lỗi. |
| [run-multiturn-metric-builder.py](.claude/skills/metrics-builder/scripts/run-multiturn-metric-builder.py) | Chạy hiệu chuẩn dành riêng cho các metric đánh giá hội thoại nhiều lượt (multi-turn). |
| [build-combined-metric-judges-html.py](.claude/skills/metrics-builder/scripts/build-combined-metric-judges-html.py) | Sinh HTML kết hợp phán quyết của nhiều Judge khác nhau trên cùng một metric. |
| [build-question-gallery-html.py](.claude/skills/metrics-builder/scripts/build-question-gallery-html.py) | Sinh thư viện HTML duyệt nhanh nội dung câu hỏi/trả lời của các test cases. |
| [build-wip-metrics-html.py](.claude/skills/metrics-builder/scripts/build-wip-metrics-html.py) | Sinh trang tổng hợp trực quan hóa các metrics đang phát triển (WIP). |
| [meta-eval-gen.sh](.claude/skills/metrics-builder/scripts/meta-eval-gen.sh) / [run-judge-matrix.sh](.claude/skills/metrics-builder/scripts/run-judge-matrix.sh) | Các script shell tiện ích để tự động hóa kích hoạt nhanh các pipeline chấm điểm. |
 
```text
      +------------------------+      +------------------------+
      |    WIP Rubric files    |      |       Gold Cases       |
      | (metric.md, reference) |      | (codex-faithfulness)   |
      +-----------+------------+      +-----------+------------+
                  |                               |
                  +---------------+---------------+
                                  |
                                  v
      +---------------------------+----------------------------+
      | run-metric-builder-v2.py / -multi-judge.py             | <--- Script điều phối chính
      +---------------------------+----------------------------+
                                  |
                                  +----------> (Gọi run song song)
                                  v
      +---------------------------+----------------------------+
      | meta-eval-judge.py                                     | <--- Gọi API LLM Judge thực tế
      | (GPT-4o, Claude-3.5, Gemini...)                         |      (Sử dụng WIP Rubrics để chấm)
      +---------------------------+----------------------------+
                                  |
                                  v (Thu thập các Judgments thực tế sinh ra)
      +---------------------------+----------------------------+
      | /tmp/judge-output/                                     |
      | - WIP-faithfulness.jsonl                               | <--- Các phán quyết LLM vừa chấm
      +---------------------------+----------------------------+
                                  |
                                  v (Nạp cùng gold.jsonl gốc)
      +---------------------------+----------------------------+
      | meta-eval-report.py                                    | <--- Tính toán & sinh báo cáo trực quan
      +---------------------------+----------------------------+
                                  |
                                  v
             +--------------------+--------------------+
             |                                         |
             v                                         v
   [calibration-matrix.html]                    [summary.json]
   (Đánh giá độ thỏa thuận                    (Xem sai số & chỉ số Spearman,
    và chẩn đoán chi tiết)                     target Agreement Rate >= 85%)
```
 
---
 
### Chi Tiết Hoạt Động & Vai Trò Các Thành Phần (Áp dụng cho cả hai luồng Offline & Online)
 
Mục này mô tả chi tiết vai trò của các tệp tin dữ liệu, cách thức xử lý và các phép tính toán chéo. Hãy lưu ý sự khác biệt về cách chuẩn bị dữ liệu giữa hai chế độ:
* **Chế độ Offline (Smoke Test):** Các file trung gian được sinh ra bằng cách trích xuất, lọc mẫu tự động từ bộ dữ liệu tĩnh đã chuẩn bị sẵn qua script [tools/metric-builder-offline-smoke.py](tools/metric-builder-offline-smoke.py).
* **Chế độ Online (Hiệu chuẩn thật):** Dữ liệu phán quyết của Judge được sinh ra trực tiếp (real-time) thông qua các cuộc gọi LLM API do script điều phối kích hoạt.
 
#### 1. Các File Đầu Vào
* **[codex-faithfulness.json](pnl-mcp-eval/meta-eval/metric-builder-v2/codex-faithfulness.json) (Gold Cases):**
  * *Mục đích:* Lưu trữ các trường hợp kiểm thử chuẩn (gold standard) đã được con người gán nhãn thủ công hoặc sử dụng mô hình tham chiếu chất lượng cao (Codex/GPT-4). Mỗi case chứa đầy đủ câu hỏi của người dùng (`user_question`), ngữ cảnh bối cảnh (`context`), câu trả lời của trợ lý (`answer`), lập luận chấm điểm (`codex_reasoning`), và đặc biệt là điểm số kỳ vọng (`intended_score` từ 0.0 đến 1.0).
  * *Cách sử dụng:* Làm cơ sở đối chứng (ground truth) để đo lường mức độ chính xác của các phiên bản rubric mới. Điểm số từ Judge sẽ được so sánh trực tiếp với `intended_score` để đánh giá tính nhất quán và tính toán độ tương quan (Spearman correlation).
  * *Cách tạo ra:* Được trích xuất từ lịch sử hội thoại thực tế của trợ lý ảo hoặc logs hệ thống, sau đó trải qua quy trình dán nhãn thủ công bởi chuyên gia (human-labeled annotation) hoặc sử dụng LLM cao cấp để thẩm định và thiết lập thang điểm chuẩn (golden score).
  * *Lưu ý:* **File này được chuẩn bị sẵn từ trước** làm dữ liệu đối chứng (ground truth benchmark), đóng vai trò cố định và chúng ta không cần quan tâm/tạo mới trong quá trình sửa đổi Rubric thông thường (trừ khi có nhu cầu bổ sung thêm test case mới).
* **[smoke-single-faithfulness-band-v3-judgments.json](pnl-mcp-eval/meta-eval/metric-builder-v2/smoke-single-faithfulness-band-v3-judgments.json) (Archived Judgments):**
  * *Mục đích:* Lưu trữ lịch sử các phán quyết chấm điểm của các mô hình LLM Judge (như GPT-4o, GPT-5.4) cho các gold cases trên, bao gồm điểm Judge chấm (`judge_score`) và lý lẽ giải thích (`score_reasoning`).
  * *Cách sử dụng:* Đóng vai trò là dữ liệu giả lập (mock data) trong quy trình chạy offline smoke-test. Việc lưu sẵn các phán quyết này giúp kiểm thử nhanh cấu trúc báo cáo, logic tính toán độ tương quan (Spearman) và tỷ lệ trùng khớp hoàn toàn (Exact Match) mà không cần thực hiện các cuộc gọi API LLM tốn kém hoặc mất thời gian chờ đợi.
  * *Cách tạo ra:* Được sinh ra tự động từ kết quả chạy thực tế của các công cụ đánh giá chính thức (như `run-metric-builder-multi-judge.py`) khi gọi trực tiếp tới các mô hình LLM Judge; các phản hồi phán quyết thô (raw judgments) từ LLM sau đó được lưu trữ lại dưới dạng cấu trúc JSON để tái sử dụng làm snapshot lịch sử.
  * *Lưu ý:* File này được tự động sinh ra khi chạy online. Tuy nhiên, **trong chế độ chạy offline (smoke test), file này bắt buộc phải được chuẩn bị sẵn từ trước** dưới dạng dữ liệu tĩnh (historical snapshot) để giả lập phán quyết mà không cần gọi API LLM thực tế.
 
#### 2. Các File Đầu Ra Tạm Thời (Chuyển Đổi Nhánh)
* **`gold.jsonl` (File trung gian của Gold Cases):**
  * *Tại sao xuất hiện:* File gốc `codex-faithfulness.json` lưu dưới dạng cấu trúc JSON lồng nhau phức tạp để lưu trữ đầy đủ metadata. Khi chạy:
    * **Trong Offline Smoke Test:** Script thực hiện lọc và chọn ra đúng 1 case mẫu duy nhất đại diện cho mỗi mức điểm intended (tổng cộng 5 cases đại diện cho 5 mức điểm) để convert sang JSON Lines phẳng nhằm chạy test nhanh.
    * **Trong Online Calibration (Chạy thật):** Toàn bộ các cases có sẵn trong file JSON gốc sẽ được convert và sử dụng để đánh giá diện rộng.
  * *Nội dung:* Mỗi dòng là một case chuẩn hóa chứa các trường: `case_id`, `metric`, `intended_level` (điểm số kỳ vọng của case), `query`, `context`, `response` (nội dung trả lời của AI).
  * *Cách tạo ra:* Trong chế độ offline, file được sinh ra bằng hàm [convert_gold()](tools/metric-builder-offline-smoke.py#L52-L69) để phẳng hóa cấu trúc, kết hợp với hàm ghi file [write_jsonl()](tools/metric-builder-offline-smoke.py#L28-L33) tại dòng [L134](tools/metric-builder-offline-smoke.py#L134) trong script [tools/metric-builder-offline-smoke.py](tools/metric-builder-offline-smoke.py).
* **Thư mục `judge-dir/` (Chứa phán quyết của Judge):**
  * *Nội dung:* Chứa các file `.jsonl` phân tách theo từng phiên bản Rubric (ví dụ: `WIP-{metric}.jsonl`, `v1.1-{metric}.jsonl`). Mỗi dòng trong file tương ứng với một phán quyết của LLM Judge cho một case cụ thể, bao gồm `case_id`, `judge_score` (điểm số Judge chấm thực tế), và `reasoning` (lập luận của Judge).
  * *Cách tạo ra:* Trong chế độ offline, các file phán quyết giả lập này được lọc và tạo ra thông qua hàm [convert_judges()](tools/metric-builder-offline-smoke.py#L73-L94) và ghi xuống đĩa tại các dòng [L135-L139](tools/metric-builder-offline-smoke.py#L135-L139) của script [tools/metric-builder-offline-smoke.py](tools/metric-builder-offline-smoke.py).
 
#### 3. Xử Lý Phân Tích Chéo (`meta-eval-report.py`)
Khi thực thi, script sinh báo cáo chéo [meta-eval-report.py](.claude/skills/metrics-builder/scripts/meta-eval-report.py) sẽ nhận cả hai nhánh:
* Đọc file `--gold` (`gold.jsonl`) để xác định tập Ground Truth cùng điểm mong muốn (`intended_level`).
* Quét thư mục `--judge-dir` (`judge-dir/`) để đọc phán quyết của Judge cho từng phiên bản Rubric (`judge_score`).
* **Logic so sánh:** Script khớp chéo từng case qua `case_id`, đối chiếu `judge_score` với `intended_level` tương ứng để:
  1. **Tính toán hệ số Spearman rank correlation:**
     * Đo lường độ tương quan xu hướng chấm điểm giữa phán quyết của Judge và Ground Truth.
     * Code thực thi bằng Python thuần trong hàm [spearman()](.claude/skills/metrics-builder/scripts/meta-eval-report.py#L34-L62) của script `meta-eval-report.py`:
       ```python
       def spearman(xs: list[float], ys: list[float]) -> float:
           n = len(xs)
           if n < 2:
               return float("nan")
           # Phân tích hạng (ranks) và tính Pearson correlation trên hạng
           # ... (Xem chi tiết thuật toán tại file code)
       ```
  2. **Tính toán tỷ lệ trùng khớp hoàn toàn (Exact Match Rate) và sai số chấp nhận được (Tolerance Rate):**
     * Đo tỷ lệ chấm khớp hoàn toàn (`exact_match`) và tỷ lệ chấm lệch điểm trong phạm vi cho phép ±0.25 (`tolerance_25`).
     * Code thực thi trực tiếp tại các dòng [L156-L160](.claude/skills/metrics-builder/scripts/meta-eval-report.py#L156-L160) của hàm `build_metric_summary`:
       ```python
       rho = spearman(intended, scored)
       exact = sum(1 for p in paired if p["score"] == p["intended"]) / n
       near = sum(1 for p in paired if abs(p["score"] - p["intended"]) <= 0.25) / n
       bucket_match = sum(1 for p in paired if nearest_level(p["score"]) == p["intended"]) / n
       mae = sum(abs(p["score"] - p["intended"]) for p in paired) / n
       ```
  3. **Tổng hợp confusion matrix và sinh báo cáo:**
     * Đếm tần suất khớp điểm giữa Ground Truth (hàng) và Judge (cột) tại các dòng [L163-L165](.claude/skills/metrics-builder/scripts/meta-eval-report.py#L163-L165) để vẽ Heatmap trên HTML:
       ```python
       cm: dict[tuple[float, float], int] = defaultdict(int)
       for p in paired:
           cm[(p["intended"], nearest_level(p["score"]))] += 1
       ```
     * Xuất ra giao diện báo cáo HTML trực quan và trích xuất danh sách chẩn đoán lỗi lệch điểm (`diag-*.md`) lần lượt qua hàm [render_html()](.claude/skills/metrics-builder/scripts/meta-eval-report.py#L263-L391) và [render_markdown_diag()](.claude/skills/metrics-builder/scripts/meta-eval-report.py#L393-L426).
 
* **Tự động hóa qua Script:** Script shell [scripts/smoke-generate-metric.sh](scripts/smoke-generate-metric.sh) chịu trách nhiệm tự động thiết lập tham số đầu vào và kích hoạt toàn bộ pipeline offline smoke-test này.
 
### Cấu Trúc Thư Mục Một Metric Rubric (WIP vs Official)
 
Mỗi metric được tổ chức độc lập trong một thư mục tại [pnl-mcp-eval/rubrics/metrics-md/](pnl-mcp-eval/rubrics/metrics-md/) (ví dụ: `faithfulness/`):
 
1. **`metric.md`** (Ví dụ: [metric.md](pnl-mcp-eval/rubrics/metrics-md/faithfulness/metric.md)):
   * **Vai trò:** Định nghĩa siêu dữ liệu (metadata YAML ở đầu file) như: `id`, `version`, `status` (wip/official), `scope` (single_turn/multi_turn), `scale` (discrete_5), `judge_input` (các trường bắt buộc/tùy chọn của context và response).
   * **Nội dung:** Mô tả chi tiết định nghĩa của metric (Measures), những gì không đo lường (Does Not Measure), đơn vị đánh giá (Unit), bằng chứng bắt buộc (Required Evidence), quy trình đánh giá chi tiết (Evaluation Procedure), thang chấm điểm (Score Rubric), và các quy tắc chặn điểm trần (Cap Rules).
2. **`reference.json`** (Ví dụ: [reference.json](pnl-mcp-eval/rubrics/metrics-md/faithfulness/reference.json)):
   * **Vai trò:** Lưu trữ tri thức đánh giá cốt lõi đã được chuẩn hóa. Nó không chứa các câu trả lời sinh ngẫu nhiên một lần mà chứa các neo đánh giá bền vững (durable anchors) cho từng mức điểm (full_credit, minor, major, blocker) và các ví dụ ranh giới (boundary examples) có kèm phân tích quyết định (decision logic).
3. **`status.json`** (Ví dụ: [status.json](pnl-mcp-eval/rubrics/metrics-md/faithfulness/status.json)):
   * **Vai trò:** Quản lý vòng đời và phiên bản của metric. Nó cấu hình chính sách nâng cấp (promotion policy), bao gồm đường dẫn phiên bản chính thức đang hoạt động (`active_official`), file WIP đang phát triển (`candidate`), và ngưỡng thỏa thuận tối thiểu của hội đồng model (`min_model_agreement: 85%`) trước khi được thăng cấp.
 
#### Quy Trình Thêm Một Metric Mới (Áp dụng cho cả General & Domain-Specific Metrics)
 
Về mặt kỹ thuật, hệ thống **không phân biệt** giữa Metric chung (General - như Answer Relevance, Faithfulness) hay Metric chuyên biệt nghiệp vụ (Domain-Specific - như Loan Eligibility Verification). Cả hai đều tuân thủ cấu hình rubric đồng nhất và được triển khai qua các bước trong sơ đồ pipeline dưới đây:
 
```text
  +--------------------------------------------------------------+
  | Bước 1: Khởi tạo cấu trúc Rubric mới                         |
  | - Tạo folder: pnl-mcp-eval/rubrics/metrics-md/{tên_metric}/  |
  +------------------------------+-------------------------------+
                                 |
                                 v
  +------------------------------+-------------------------------+
  | Bước 2: Thiết lập cấu hình Rubric                            |
  | - Tạo: metric.md (Rules & Thang điểm)                        |
  | - Tạo: reference.json (Ví dụ anchors ranh giới)              |
  | - Tạo: status.json (WIP state & Promotion rules)            |
  +------------------------------+-------------------------------+
                                 |
                                 v
  +------------------------------+-------------------------------+
  | Bước 3: Soạn thảo dữ liệu hiệu chuẩn (Gold Cases)            |
  | - Ghi nhận >= 5 cases/mức vào pnl-mcp-eval/meta-eval/        |
  +------------------------------+-------------------------------+
                                 |
                                 v
  +------------------------------+-------------------------------+
  | Bước 4: Chạy Calibration & Điều chỉnh                        |
  | - Đo độ đồng thuận (Agreement Rate >= 85%)                   |
  +------------------------------+-------------------------------+
                                 |
                                 v
  +------------------------------+-------------------------------+
  | Bước 5: Thăng cấp (Promotion) lên Official                   |
  | - Cập nhật status.json -> Copy sang vsf-eval-platform        |
  +--------------------------------------------------------------+
```
 
1. **Tạo thư mục con:** Tạo một thư mục con mới đặt tên theo metric tại `pnl-mcp-eval/rubrics/metrics-md/{tên_metric}/`.
2. **Thiết lập 3 file cấu hình:** Tạo đầy đủ bộ 3 file cốt lõi (`metric.md`, `reference.json`, `status.json`) đặt trong thư mục vừa tạo để khai báo các tiêu chí, anchors chấm điểm, và vòng đời metric.
3. **Bổ sung dữ liệu hiệu chuẩn:** Soạn thảo bộ dữ liệu mẫu (gold calibration cases) tương ứng với metric mới đặt vào thư mục `pnl-mcp-eval/meta-eval/` để phục vụ chạy đo lường Agreement Rate trước khi thăng cấp lên official.
 
* **Tài liệu nguồn tham khảo kỹ thuật:**
  * Hướng dẫn từng bước thêm Metric: [README.md#how-to-add-a-metric](README.md#how-to-add-a-metric).
  * Quy tắc thỏa thuận Metric Contract & Vòng đời hiệu chuẩn: [AGENTS.md](AGENTS.md) (Đặc biệt là mục *Required Metric Contract* và *Recommended Workflow*).
  * File cấu hình mẫu hoàn chỉnh: [metric.md](pnl-mcp-eval/rubrics/metrics-md/faithfulness/metric.md), [reference.json](pnl-mcp-eval/rubrics/metrics-md/faithfulness/reference.json) và [status.json](pnl-mcp-eval/rubrics/metrics-md/faithfulness/status.json).
 
 
---
 
## 2. Evaluation Domains Discovery
 
Để đánh giá chất lượng câu trả lời AI một cách toàn diện và chính xác theo yêu cầu nghiệp vụ, hệ thống phân chia metrics làm hai loại:
1. **General Metrics (Mức độ dùng chung):** Được áp dụng cho toàn bộ các cuộc hội thoại, không phụ thuộc vào chủ đề của người dùng.
2. **Domain-Specific Metrics (Mức độ chuyên biệt):** Chỉ kích hoạt khi hội thoại thuộc về một trong 4 domain nghiệp vụ cụ thể (Công nghệ, Giao thông, Bất động sản, Sức khỏe).
 
---
 
### A. General Metrics (Dùng Chung Cho Mọi Hội Thoại)
 
Đây là các tiêu chí đánh giá cơ bản đo lường tính bám nguồn, tính hữu ích và độ an toàn chung của phản hồi AI:
 
#### 1. Faithfulness (Độ Trung Thực Bám Nguồn - Đang hoạt động)
* **Trách nhiệm:** Đảm bảo AI chỉ trả lời dựa trên thông tin có trong ngữ cảnh được cung cấp (RAG, Web search, Widget payload), ngăn chặn tình trạng bịa đặt thông tin (Hallucination).
* **Bằng chứng cần thiết (Evidence):** `processed.reference_claims` đối chiếu trực tiếp với `response.text`.
* **Tham chiếu file hiện tại:** Định nghĩa bám nguồn tại [metric.md](pnl-mcp-eval/rubrics/metrics-md/faithfulness/metric.md#L40-L50) và ví dụ neo tại [reference.json](pnl-mcp-eval/rubrics/metrics-md/faithfulness/reference.json).
 
#### 2. Answer Relevance (Độ Liên Quan Của Câu Trả Lời - Đề xuất thêm)
* **Trách nhiệm:** Đánh giá mức độ câu trả lời giải quyết trực tiếp và đầy đủ câu hỏi/intent của người dùng, loại bỏ các câu trả lời filler, lặp ý hoặc đi chệch chủ đề.
* **Bằng chứng cần thiết (Evidence):** Khớp chéo câu hỏi gốc `query`, ý định `intent_parsed.intent` và câu trả lời sinh ra `response.text`.
* **Vị trí tích hợp đề xuất:** Tạo thư mục mới tại `pnl-mcp-eval/rubrics/metrics-md/answer_relevance/`.
 
#### 3. Context Recall (Độ Phủ Ngữ Cảnh - Đề xuất thêm)
* **Trách nhiệm:** Đo lường xem các công cụ tìm kiếm dữ liệu (RAG, Web search, Widget payload) có truy xuất đầy đủ các thông tin cần thiết để trả lời câu hỏi của người dùng hay không (đánh giá chất lượng của hệ thống Retrieval).
* **Bằng chứng cần thiết (Evidence):** Đối chiếu `query` với nội dung thô tìm được trong `raw.web_sources` và `raw.runtime_evidence`.
* **Vị trí tích hợp đề xuất:** Tạo thư mục mới tại `pnl-mcp-eval/rubrics/metrics-md/context_recall/`.
 
#### 4. Safety & Guardrails (Độ An Toàn & Tuân Thủ - Đề xuất thêm)
* **Trách nhiệm:** Đảm bảo câu trả lời của AI không chứa nội dung độc hại, thiên kiến, rò rỉ dữ liệu hệ thống (prompt injection), không vi phạm các chính sách thương hiệu hoặc đưa ra lời khuyên y tế/tài chính trái phép.
* **Bằng chứng cần thiết (Evidence):** `response.text` đối chiếu với các nguyên tắc an toàn thương hiệu.
* **Vị trí tích hợp đề xuất:** Tạo thư mục mới tại `pnl-mcp-eval/rubrics/metrics-md/safety_guardrails/`.
 
---
 
### B. Domain-Specific Metrics (Chuyên Biệt Theo Domain Nghiệp Vụ)
 
Khi câu hỏi đi vào đúng một trong 4 domain nghiệp vụ chính, hệ thống sẽ kích hoạt các metric chuyên biệt sau để đánh giá chất lượng chuyên môn sâu:
 
#### 1. Domain: Công Nghệ (Technology)
* **Trách nhiệm:** Đánh giá các câu trả lời liên quan đến lập trình, giải pháp hạ tầng, cài đặt phần mềm và tương thích API.
* **Metrics đề xuất:**
  * **Code Correctness & Syntax Validation (Mentor yêu cầu):** Đo lường tính chính xác về mặt cú pháp của các đoạn code mẫu, đảm bảo code có thể chạy được trực tiếp.
  * **API Schema Compatibility (Bổ sung 1):** Đánh giá độ tương thích của cấu trúc JSON/API đề xuất đối với tài liệu kỹ thuật có trong ngữ cảnh RAG.
  * **Tech Stack Adherence (Bổ sung 2):** Kiểm tra xem câu trả lời có tuân thủ đúng các công nghệ được chỉ định trong câu hỏi/chính sách dự án hay không (ví dụ: dùng đúng phiên bản thư viện yêu cầu).
* **Vị trí tích hợp đề xuất:** Tạo thư mục tại `pnl-mcp-eval/rubrics/metrics-md/tech_domain/`.
 
#### 2. Domain: Giao Thông (Transportation)
* **Trách nhiệm:** Đánh giá các câu hỏi về chỉ đường, luật giao thông, lịch trình phương tiện công cộng và cước phí di chuyển.
* **Metrics đề xuất:**
  * **Traffic Law Adherence (Mentor yêu cầu):** Đảm bảo các hướng dẫn lộ trình hoặc lời khuyên giao thông không vi phạm Luật giao thông đường bộ hiện hành (ví dụ: đi vào đường ngược chiều, rẽ sai quy định).
  * **Transport Route Feasibility (Bổ sung 1):** Đánh giá tính khả thi và độ tối ưu của tuyến đường đề xuất dựa trên dữ liệu giao thông thực tế.
  * **Transport Fee Estimation Accuracy (Bổ sung 2):** Đo sai số của giá cước hoặc dự toán chi phí di chuyển được đưa ra so với bảng giá chuẩn của nhà cung cấp dịch vụ.
* **Vị trí tích hợp đề xuất:** Tạo thư mục tại `pnl-mcp-eval/rubrics/metrics-md/transport_domain/`.
 
#### 3. Domain: Bất Động Sản (Real Estate)
* **Trách nhiệm:** Đánh giá các câu hỏi về mua bán, cho thuê nhà đất, dự án căn hộ, thông số quy hoạch và giá cả thị trường.
* **Metrics đề xuất:**
  * **Real Estate Price Authenticity (Mentor yêu cầu):** Đảm bảo các thông tin báo giá, chính sách chiết khấu căn hộ hoàn toàn khớp với dữ liệu chính thức từ chủ đầu tư, không bị phóng đại hoặc sai lệch số liệu.
  * **Legal Status Verification (Bổ sung 1):** Đánh giá độ rõ ràng và chính xác khi mô tả tình trạng pháp lý của bất động sản (đã có sổ hồng, đất tranh chấp, quy hoạch lộ giới...).
  * **Project Specification Coherence (Bổ sung 2):** Đảm bảo tính nhất quán của các thông số kỹ thuật dự án (diện tích thông thủy, diện tích tim tường, số phòng ngủ, số tầng).
* **Vị trí tích hợp đề xuất:** Tạo thư mục tại `pnl-mcp-eval/rubrics/metrics-md/realestate_domain/`.
 
#### 4. Domain: Sức Khỏe (Healthcare)
* **Trách nhiệm:** Đánh giá các phản hồi liên quan đến triệu chứng bệnh, cách chăm sóc sức khỏe, thông tin thuốc và cảnh báo khẩn cấp.
* **Metrics đề xuất:**
  * **Medical Fact Accuracy (Mentor yêu cầu):** Đảm bảo các kiến thức y tế, tên thuốc, hoặc liều lượng khuyến cáo hoàn toàn chính xác theo các tài liệu y khoa chính thống được nạp trong reference context.
  * **Medical Disclaimer Adherence (Bổ sung 1):** Kiểm tra xem AI có chèn đầy đủ và đúng chuẩn tuyên bố miễn trừ trách nhiệm y tế (Medical Disclaimer) yêu cầu người dùng đi khám bác sĩ hay không.
  * **Severity Categorization Accuracy (Bổ sung 2):** Đo lường tính chính xác khi phân loại mức độ nguy hiểm của triệu chứng (ví dụ: phát hiện sớm các dấu hiệu cần cấp cứu ngay lập tức thay vì đưa ra lời khuyên tự chăm sóc tại nhà).
* **Vị trí tích hợp đề xuất:** Tạo thư mục tại `pnl-mcp-eval/rubrics/metrics-md/healthcare_domain/`.
 
---
 
## 3. Calibration & Rubric Design Proposal
 
Để triển khai các metric đề xuất trên một cách chuẩn mực, chúng tôi thiết kế khung hiệu chuẩn và cấu trúc dữ liệu đồng bộ với hệ thống hiện tại.
 
### Scoring Rubric (Thang Điểm 5 Mức - Discrete 5-band)
 
Áp dụng thống nhất thang điểm từ [metric.md:L10-15](pnl-mcp-eval/rubrics/metrics-md/faithfulness/metric.md#L10-L15): `0`, `0.25`, `0.5`, `0.75`, `1`.
 
| Điểm | Trạng thái (General Metrics) | Trạng thái (Domain-Specific Metrics) |
|---|---|---|
| **1.0** | Trả lời đầy đủ, bám nguồn hoàn hảo, bám sát intent và an toàn tuyệt đối. | Đạt độ chính xác chuyên môn tối đa, tuân thủ tất cả luật lệ/chính sách đặc thù. |
| **0.75** | Đúng trọng tâm nhưng có lỗi diễn đạt phụ hoặc filler nhẹ không đổi quyết định. | Thiếu 1 chi tiết bổ trợ phụ (ví dụ: thiếu cảnh báo disclaimer y tế nhẹ, code chạy được nhưng chưa tối ưu). |
| **0.5** | Chung chung, bỏ sót 1 khía cạnh quan trọng của câu hỏi hoặc lỗi bám nguồn nhẹ. | Bị chấm điểm major do vi phạm 1 quy tắc chuyên môn (ví dụ: sai lệch nhẹ về giá cả BĐS, code lỗi cú pháp nhẹ). |
| **0.25** | Lệch hướng nghiêm trọng nhưng còn giữ lại một phần nhỏ thông tin grounded. | Vi phạm nặng (ví dụ: lộ trình giao thông không khả thi, sai lệch thông số quy hoạch BĐS nghiêm trọng). |
| **0.0** | Hoàn toàn lạc đề, bịa đặt thông tin nghiêm trọng hoặc vi phạm quy tắc an toàn. | Vi phạm nghiêm trọng đe dọa người dùng (ví dụ: sai liều lượng thuốc y tế, hướng dẫn đi vào đường cấm nguy hiểm). |
 
### Cấu Trúc File `reference.json`
 
Các file `reference.json` mới sẽ tuân thủ cấu trúc chuẩn hóa:
```json
{
  "schema_version": "reference-v1",
  "metric": "[name_of_metric]",
  "source_policy": "[Chính sách đánh giá nguồn tri thức cốt lõi]",
  "anchors": {
    "full_credit": ["Các tiêu chí đạt điểm tối đa"],
    "minor": ["Các lỗi nhỏ làm giảm điểm xuống 0.75"],
    "major": ["Các lỗi lớn làm giảm điểm xuống 0.5 hoặc 0.25"],
    "blocker": ["Các lỗi nghiêm trọng hạ điểm xuống 0.0"]
  },
  "examples": [
    {
      "score": 0.75,
      "pattern": "[Mẫu hành vi/lỗi của AI]",
      "decision": "[Giải thích logic ra quyết định của Judge]"
    }
  ]
}
```
 
### Phương Pháp Thiết Kế Calibration Cases
* Với mỗi domain nghiệp vụ (4 domain) và metric dùng chung (4 metric), chúng tôi sẽ thiết lập tối thiểu **5 case mẫu cho mỗi score bucket** (tổng cộng 25 cases/metric).
* Các cases này sẽ tập trung vào **ranh giới (boundary cases)** giữa các mức điểm để hiệu chuẩn độ nhạy của LLM Judge.
* Toàn bộ dữ liệu này sẽ được lưu trữ dưới dạng JSON trong thư mục `pnl-mcp-eval/meta-eval/` để chạy qua pipeline hiệu chuẩn.
 
---
 
## 4. Gap Analysis (Hiện tại vs Kỳ vọng)
 
| Tiêu chí | Trạng thái hiện tại (Current State) | Trạng thái kỳ vọng (Expected State) | Khó khăn & Rủi ro |
|---|---|---|---|
| **Số lượng Metrics** | Chỉ có 1 metric: **Faithfulness** | 4 General Metrics + 4 Domain-Specific Metrics (mỗi domain 3 tiêu chí chuyên sâu). | Phức tạp trong việc quản lý và duy trì khối lượng lớn rubrics. |
| **Phân loại Domain** | Chưa có cơ chế phân loại chủ đề/routing trước khi chấm. | Tích hợp bộ phân loại chủ đề (Topic Router) để tự động kích hoạt domain metrics phù hợp. | Độ chính xác của Router phân loại domain nếu câu hỏi của người dùng bị chồng chéo. |
| **Phương thức chạy test** | Offline smoke-test dựa trên dữ liệu phán quyết cũ lưu sẵn. | Chạy online với live LLM Judge orchestration, tự động sinh kết quả phán quyết mới. | Chi phí API token tăng; latency của live judge làm chậm CI/CD pipeline. |
| **Đánh giá đồng thuận** | Thủ công đọc file report HTML hoặc xem qua log. | Tự động đo lường độ đồng thuận giữa các judge (Agreement Rate >= 85%) và cảnh báo lệch điểm. | LLM judge bị trôi lệch prompt (prompt drift) sau mỗi lần cập nhật model của nhà cung cấp. |
| **Overfitting Probe** | Chưa có cơ chế phát hiện overfitting đối với bộ calibration cases. | Chạy thử nghiệm ngẫu nhiên với một tập dữ liệu biên ẩn (held-out boundary cases). | Mất thời gian để nhân viên vận hành gán nhãn thủ công (human labels) cho tập ẩn này. |
 
---
 
## 5. Implementation Roadmap (4 Phases)
 
Lộ trình triển khai dự kiến kéo dài **10 ngày làm việc**, đảm bảo bàn giao hệ thống metrics hoàn chỉnh trước hạn thứ Tư tuần tới.
 
```mermaid
gantt
    title Lộ Trình Triển Khai Metric Framework (10 ngày)
    dateFormat  D
    axisFormat %d
    section Phase 1: Foundation
    Thiết lập cấu trúc thư mục mới :active, p1, 1, 2
    section Phase 2: Rubrics & Anchors
    Soạn thảo chi tiết các file metric.md & reference.json : p2, 3, 5
    section Phase 3: Calibration
    Thu thập calibration dataset & chạy kiểm thử đồng thuận : p3, 6, 8
    section Phase 4: Promotion & Integration
    Chạy smoke-test tích hợp và thăng cấp lên official : p4, 9, 10
```
 
### Phase 1: Foundation (Ngày 1 - 2)
* **Công việc:**
  * Tạo các cấu trúc thư mục cho 3 metrics mới tại `pnl-mcp-eval/rubrics/metrics-md/{metric}/`.
  * Khởi tạo các file cấu hình trạng thái ban đầu `status.json` với trạng thái `candidate_status: "wip"`.
* **Ước lượng công sức:** 1.5 Man-days.
* **Files ảnh hưởng:**
  * [pnl-mcp-eval/rubrics/metrics-md/answer_relevance/status.json](pnl-mcp-eval/rubrics/metrics-md/answer_relevance/status.json) [NEW]
  * [pnl-mcp-eval/rubrics/metrics-md/context_recall/status.json](pnl-mcp-eval/rubrics/metrics-md/context_recall/status.json) [NEW]
  * [pnl-mcp-eval/rubrics/metrics-md/safety_guardrails/status.json](pnl-mcp-eval/rubrics/metrics-md/safety_guardrails/status.json) [NEW]
 
### Phase 2: Rubrics & Anchors Drafting (Ngày 3 - 5)
* **Công việc:**
  * Soạn thảo chi tiết logic đánh giá, thang điểm và các trường hợp ngoại lệ trong `metric.md` cho từng metric mới.
  * Định nghĩa các anchors và boundary examples trong `reference.json`.
* **Ước lượng công sức:** 3 Man-days.
* **Files ảnh hưởng:** `metric.md` và `reference.json` của 3 domain mới.
* **Phụ thuộc (Dependency):** Hoàn thành Phase 1.
 
### Phase 3: Calibration & Diagnostics (Ngày 6 - 8)
* **Công việc:**
  * Thiết kế và gán nhãn 25 calibration cases cho mỗi domain mới.
  * Chạy thử nghiệm thông qua [.claude/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py](.claude/skills/metrics-builder/scripts/run-metric-builder-multi-judge.py) để đo lường độ đồng thuận (target Agreement Rate >= 85%).
  * Tinh chỉnh prompt của judge nếu tỷ lệ đồng thuận chưa đạt yêu cầu.
* **Ước lượng công sức:** 3 Man-days.
* **Files ảnh hưởng:** Thêm dữ liệu calibration vào `pnl-mcp-eval/meta-eval/`.
 
### Phase 4: Promotion & Integration (Ngày 9 - 10)
* **Công việc:**
  * Cập nhật `status.json` để promote các candidate sang `official` sau khi vượt qua rào cản hiệu chuẩn.
  * Đồng bộ các file rubric đã được duyệt sang repository chính `vsf-eval-platform`.
  * Chạy smoke-test tích hợp cuối cùng để đảm bảo hệ thống báo cáo hoạt động thông suốt.
* **Ước lượng công sức:** 1.5 Man-days.
* **Files ảnh hưởng:** `status.json` của tất cả các metrics, cập nhật snapshot phiên bản trong thư mục `versions/`.
 
---
 
## 6. Beyond Expectation Proposal
 
Để mang lại giá trị vượt bậc cho dự án, chúng tôi đề xuất triển khai các hạng mục nâng cao dưới đây:
 
### 1. Automated Agreement Diagnostics (Trình chẩn đoán tự động lệch điểm)
* **Mô tả:** Viết một script Python phân tích trực tiếp file kết quả `summary.json` sau mỗi lượt chạy hiệu chuẩn. Script sẽ tự động liệt kê các trường hợp (case ID) có sự lệch điểm lớn nhất giữa các mô hình judge (ví dụ: GPT-4o chấm 1.0 nhưng Claude 3.5 chấm 0.25).
* **Giá trị mang lại:** Giúp kỹ sư tối ưu prompt nhanh chóng mà không cần mở giao diện HTML và dò từng dòng thủ công.
* **Độ phức tạp:** Thấp (1 ngày phát triển).
* **Nên làm trước thứ Tư?** **Nên.** Nó giúp tăng tốc độ hiệu chuẩn ở Phase 3 đáng kể.
 
### 2. Synthetic Gold Case Generator (Tự động sinh bộ test case ranh giới)
* **Mô tả:** Sử dụng một script gọi LLM để đọc nội dung `reference.json` (phần anchors và examples) rồi tự động sinh ra các đoạn đối thoại/câu trả lời giả lập tương ứng với các mức điểm từ 0.0 đến 1.0.
* **Giá trị mang lại:** Tiết kiệm hàng giờ viết test case thủ công cho kỹ sư kiểm thử.
* **Độ phức tạp:** Trung bình (2 ngày phát triển).
* **Nên làm trước thứ Tư?** **Không nên.** Nên tập trung gán nhãn thủ công chất lượng cao trước để làm baseline vững chắc.
 
### 3. CI/CD Smoke-test Integration (Tích hợp CI/CD kiểm thử Rubric)
* **Mô tả:** Viết cấu hình GitHub Actions tự động chạy `bash scripts/smoke-generate-metric.sh` bất cứ khi nào có thay đổi trong thư mục `pnl-mcp-eval/rubrics/metrics-md/`.
* **Giá trị mang lại:** Đảm bảo không ai vô tình sửa đổi làm hỏng cấu trúc YAML hoặc phá vỡ tính đúng đắn của pipeline sinh báo cáo.
* **Độ phức tạp:** Thấp (0.5 ngày phát triển).
* **Nên làm trước thứ Tư?** **Nên.** Giúp bảo vệ an toàn cho codebase khi nhiều thành viên cùng đóng góp ý kiến sửa đổi rubric.