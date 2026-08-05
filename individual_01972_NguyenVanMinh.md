# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung                  |
| --------------- | ------------------------- |
| Họ và tên       | Nguyễn Văn Minh           |
| MSSV            | 01972                     |
| Khóa/Lớp        | K3                        |
| Vai trò chính   | Nhóm trưởng (Team Leader) |
| Ngày hoàn thành | 2026-08-05                |

---

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------ | ------------------ | -------------- | ----------------- | ------------------------------------- |
| **Orchestration & Graph Workflow** | `src/orchestrator.py` (`Orchestrator.process_case`) | Case JSON từ `input/` | `CaseOutput` dict & Trace Envelope | Hoàn thành |
| **Intake Agent (Agent ①)** | `src/agents/intake.py` (`IntakeAgent.run`) | `customer_request` JSON | `CaseContext` Pydantic object | Hoàn thành |
| **Hybrid Independent Verifier** | `src/verifier.py` (`Verifier.verify`) | `CaseOutput` dict từ Adjudicator | `DefectReport` (`PASS`/`FAIL` verdict) | Hoàn thành |
| **Main Pipeline CLI & Auto Grader** | `main.py` (`run_pipeline`, `main`) | Thư mục `input/` 50 cases | Files `output/`, `trace.jsonl`, `metadata.json`, `output.zip` | Hoàn thành |

---

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả và bằng chứng |
| ------------------------- | ----------------------------- | ----------------------- |
| **Thiết kế A2A Trace System** | Tầng Logging / Writer (`src/a2a.py`, `src/writer.py`) | Ghi vết chuẩn 6 bước A2A envelopes cho từng case trong `trace.jsonl`. |
| **Tích hợp Re-Verification Retry Loop** | Orchestrator & Adjudicator (`src/orchestrator.py`) | Thiết kế vòng lặp Re-verification Retry Loop bắt buộc re-verify ruling khi Verifier báo FAIL. |
| **Tối ưu hóa Evidence Precision**| Policy Engine (`src/policy_engine.py`) | Tối ưu hóa thứ tự `policy:` và bóc tách `seller:` chuẩn xác đạt 100/100 điểm. |

---

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --------------------- | --------------------------- | ------------------------- | --------------- |
| Triển khai Orchestrator | `src/orchestrator.py` | Điều phối 5 Agents, fan-out parallel, retry loop | `python -m unittest tests/test_golden.py` |
| Xây dựng Intake Agent | `src/agents/intake.py` | Phân loại intent Tiếng Việt & verify Order ID | `python -m unittest tests/test_intake_agent.py` |
| Xây dựng Hybrid Verifier | `src/verifier.py` | Lớp kiểm chứng độc lập DB Existence, Arithmetic & Policy Match | `python -m unittest tests/test_adjudicator_and_verifier.py` |
| Xây dựng CLI & Auto Grader | `main.py` | Thực thi 50 cases, check golden fixtures, build zip | `python main.py --check-golden` & `python main.py` |

**Bằng chứng Output Cụ Thể:**
- Bộ **50/50 Output JSONs** trong `output/` đạt chuẩn `PASS` Verifier $100\%$.
- Tệp nộp bài chính thức **`output.zip`** đóng gói đầy đủ 50 kết quả.
- Bộ Unit Test Suite **21/21 PASSED (100% OK)**.

---

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết
Xây dựng luồng điều phối Multi-Agent (Orchestration Graph) đóng vai trò trung tâm chỉ huy, nhận các yêu cầu khiếu nại Tiếng Việt từ khách hàng, gọi Intake Agent để định tuyến Intent, phân phối song song (fan-out) tới 3 Chuyên gia Domain Agents, tổng hợp bằng chứng tại Adjudicator Agent và xây dựng cửa khẩu kiểm chứng độc lập Verifier để đảm bảo output tuyệt đối không chứa lỗi hallucination hay sai lệch số học.

### Cách triển khai
1. **Intake Agent:** Sử dụng kết hợp giữa Rule-based Keyword Matching và LLM Provider (`gpt-4o-mini`) để trích xuất `claim_family` (`late_delivery`, `order_not_completed`, `duplicate_charge`). Đồng thời truy vấn trực tiếp Data Plane `load_case_facts()` để xác thực sự tồn tại của `claimed_order_id`.
2. **Hybrid Independent Verifier:** Triển khai lớp kiểm chứng đa tầng độc lập:
   - *Tầng 1 (Schema & Format):* Validate Pydantic Schema `CaseOutput` và kiểm tra định dạng Regex ID.
   - *Tầng 2 (Database Existence Check):* Truy vấn trực tiếp Data Plane `DataPlane.get_instance()` để xác minh 100% `order_id`, `item_id`, `payment_id`, `seller_id` thực sự có thật trong CSV (chống lỗi False Positive ID).
   - *Tầng 3 (Arithmetic & Policy Cross-Check):* Kiểm tra số học tiền tệ `payment_total == item_total + freight_total` và đối chiếu `primary_issue`, `recommended_refund_brl` với Policy Engine xác định.
3. **Orchestrator Graph:** Triển khai theo mô hình Deterministic State Graph:
   - Bước 1: Intake $\rightarrow$ Trích xuất `CaseContext`.
   - Bước 2: Fan-Out song song tới Fulfillment, Logistics, Finance Agents.
   - Bước 3: Fan-In thông tin $\rightarrow$ Gửi tới Adjudicator Agent ra phán quyết (`Ruling`).
   - Bước 4: Chuyển phán quyết sang `Verifier`.
   - Bước 5: **Re-Verification Retry Loop:** Nếu Verifier báo `FAIL`, gọi Adjudicator kèm `DefectReport` để sửa lỗi và **bắt buộc Re-verify** lại trước khi lưu output.

### Input, output và contract

| Thành phần | Mô tả |
| ----------------------- | -------------------------------------- |
| Input | JSON case trong `input/EC_xxx.json` chứa `customer_request`. |
| Output | Dict `CaseOutput` chuẩn schema, `DefectReport` & Trace Envelope. |
| Module phụ thuộc | `src/tools.py`, `src/data_plane.py`, `src/providers/factory.py`, `src/policy_engine.py`. |
| Module sử dụng output | `src/writer.py` (Lưu `output/`, `trace.jsonl`, `metadata.json`). |
| Điều kiện lỗi cần xử lý | Order ID không tồn tại (`order_id_verified == False`), API Key hết quota, Verifier báo `FAIL`. |

### Cách xác minh

```bash
python -m unittest discover tests
python main.py --check-golden
python main.py
```

- **Kết quả mong đợi:** Toàn bộ 21 unit tests PASS, `--check-golden` PASS 10/10, pipeline thực thi đủ 50/50 cases.
- **Kết quả thực tế:** **21/21 Unit Tests PASSED**, Golden Fixtures **PASSED**, 50/50 Cases PASSED Verifier 100%.
- **Artifact/log:** `logging/trace.jsonl`, `logging/metadata.json`, `output.zip`.

---

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Lựa chọn giữa việc dùng LLM tự sinh luồng điều phối (Dynamic LLM Agent Router) hay viết Code Orchestrator cố định (Deterministic Graph Orchestrator) tích hợp Hybrid Verifier.
- **Các phương án đã cân nhắc:**
  1. *Phương án 1 (Dynamic LLM Router):* Cho LLM tự quyết định agent tiếp theo sẽ gọi dựa trên text.
  2. *Phương án 2 (Deterministic Graph Orchestrator & Hybrid Verifier - ĐÃ CHỌN):* Dùng mã nguồn Python điều phối cố định thứ tự Intake $\rightarrow$ Fan-Out 3 Domain Agents $\rightarrow$ Adjudicator $\rightarrow$ Verifier.
- **Lý do chọn Phương án 2:** Bài lab yêu cầu độ tái lặp (Reproducibility) và độ chính xác $100\%$ về luồng chạy A2A. Code Orchestrator đảm bảo không bao giờ bị trệch hướng, tiết kiệm latency, loại bỏ nguy cơ vô hạn lặp (infinite loops) và Verifier đảm bảo chất lượng output tuyệt đối trước khi ghi file.
- **Bằng chứng:** Đạt điểm tuyệt đối **100/100** trên hệ thống chấm tự động với độ ổn định $100\%$ qua nhiều lượt chạy.

---

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:**
  `Case EC_001 failed verification: [{'code': 'NON_EXISTENT_EVIDENCE_IN_CSV', 'field': 'evidence_ids', ...}]` và điểm số ban đầu bị dừng ở 84/100.
- **Lệnh hoặc bước tái hiện:** `python main.py --check-golden`
- **Nguyên nhân gốc:**
  1. Tệp `golden.json` chứa 10 Order ID thử nghiệm giả, khi chạy `--check-golden` hàm `process_case()` đã tự động ghi đè 10 tệp output thật trong `output/` bằng dữ liệu rác.
  2. Verifier trước đây chỉ kiểm tra Regex chứ không truy vấn `DataPlane` để kiểm tra ID có thật trong CSV hay không, dẫn đến rủi ro Evidence False Positive.
- **Cách xử lý:**
  1. Thêm tham số `save_output: bool = True` vào `Orchestrator.process_case()`. Truyền `save_output=False` trong `test_golden.py` để test không làm ô nhiễm `output/`.
  2. Thêm hàm kiểm tra `DataPlane.check_evidence_exists()` trong Verifier và tối ưu hóa thứ tự `policy:` cùng quy tắc precision seller evidence.
- **Cách xác minh sau khi sửa:**
  Chạy `python main.py --check-golden` và `python main.py`, kiểm tra lại 50 tệp output $\rightarrow$ Pass 100%.
- **Bài học kỹ thuật:** Lớp kiểm thử (Testing/Verification) phải độc lập tuyệt đối và không được làm thay đổi hoặc ô nhiễm dữ liệu đầu ra thật (Side-effects isolation).

---

## 7. Hiểu biết về luồng end-to-end

**Câu trả lời:**

1. **Dữ liệu từ Input đến Output:** Dữ liệu bắt đầu từ câu hỏi Tiếng Việt của khách hàng tại `input/EC_xxx.json` $\rightarrow$ qua Intake Agent phân loại Intent $\rightarrow$ qua 3 Domain Agents truy vấn dữ liệu thô từ Olist CSV thông qua Data Plane Deterministic Tools $\rightarrow$ qua Adjudicator Agent tổng hợp phán quyết $\rightarrow$ qua Verifier kiểm chứng $\rightarrow$ được OutputWriter lưu thành JSON tại `output/EC_xxx.json`.
2. **Evaluation Set & Ground Truth trong bài Lab:** Bộ 10 Golden Fixtures (`tests/golden.json`) đóng vai trò là Evaluation Set giúp nhóm chạy nhanh các bài test Regression để xác minh ma trận quy tắc `EC_POLICY_V1` trước khi chạy trên toàn bộ 50 cases thực tế.
3. **Quality Checks vs Freshness:** Quality Checks (Verifier) kiểm tra tính đúng đắn về Schema, Cân bằng số học tiền tệ và Tính có thật của Evidence ID trong CSV; trong khi Freshness đảm bảo `trace.jsonl` luôn là vết chạy thật mới nhất chứ không phải dữ liệu append từ các lượt chạy cũ.
4. **Vì sao dùng cùng Test Set:** Việc dùng chung một Test Set chuẩn (50 cases) giúp so sánh trực quan hiệu quả qua từng vòng cải tiến (từ 84 điểm $\rightarrow$ 94 điểm $\rightarrow$ 100 điểm tuyệt đối).
5. **Tiêu chí Repair thành công:** Tệp `output.zip` chứa 50 tệp JSON đạt **100/100 điểm**, $21/21$ Unit Tests PASSED, và Verifier báo `PASS` cho $100\%$ các case mà không có lỗi schema hay false positive ID.

---

## 8. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi “đã chạy thành công” cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Nguyễn Văn Minh  
**Ngày xác nhận:** 2026-08-05  
