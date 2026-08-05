# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung                          |
| --------------- | ---------------------------------- |
| Họ và tên       | Hồ Phạm Đức Linh                   |
| MSSV            | 01533                              |
| Khóa/Lớp        | K3                                 |
| Vai trò chính   | Thành viên — Sub-agent ④ Finance Agent LLM (payment reconciliation) |
| Ngày hoàn thành | 2026-08-05                         |

---

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------- | ------------------- | --------------- | ------------------ | ------------------------------------- |
| **Finance Agent (Agent ④)** | `src/agents/finance.py` (`FinanceAgent.run`) | `CaseContext` từ Intake Agent | `AgentFinding` (signals tài chính + evidence_ids) | Hoàn thành |
| **Payment Reconciliation Tool** | `src/tools.py` (`get_payment_reconciliation`) | `order_id` | `{n_rows, n_items, item_total, freight_total, payment_total, reconciled}` | Hoàn thành |
| **Unit Test cho Finance Agent** | `tests/test_finance_agent.py` | `CaseContext` mẫu (EC_004, EC_005) | 2 test case kiểm chứng split payment & 0-item | Hoàn thành |

---

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả và bằng chứng |
| ------------------------- | ----------------------------- | ----------------------- |
| **Kiểm tra số học tiền tệ ở Verifier** | Verifier Layer (`src/verifier.py`, mục 4 & 6 — `ARITHMETIC`/`POLICY_REFUND_MISMATCH`) | Đối chiếu logic `recommended_refund_brl` do Finance Agent tính so với `apply_policy_v1` để đảm bảo Verifier bắt đúng sai số > 0.10 BRL. |
| **Chuẩn hóa kiểu số tiền khi ghi output** | Writer Layer (`src/writer.py`) | Xác nhận `item_total_brl`, `freight_total_brl`, `payment_total_brl`, `recommended_refund_brl` luôn là `float` làm tròn 2 chữ số trước khi `json.dump`, tránh bẫy "0 thay vì 0.0" (Bẫy 7, `architecture.md` §6). |
| **Rà soát evidence `payment:` trong Policy Engine** | Policy Engine (`src/policy_engine.py`) | Đối chiếu `build_evidence_id("payment", ...)` sinh từ `payment_sequential` thật trong CSV, tránh false positive `NON_EXISTENT_EVIDENCE_IN_CSV`. |

---

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| ---------------------- | ----------------------------- | -------------------------- | ---------------- |
| Triển khai Finance Agent | `src/agents/finance.py` | Reconcile `item_total + freight_total` với `payment_total` (sai số 0.10 BRL), phân biệt split payment hợp lệ và đơn 0-item | `python -m unittest tests.test_finance_agent -v` |
| Xây dựng nhánh 0-item | `src/tools.py::get_payment_reconciliation` | Trả `n_items=0`, `item_total=0.0`, `freight_total=0.0` khi đơn `unavailable` không có dòng item nào, không coi lệch payment là bất thường | `tests/test_finance_agent.py::test_zero_item_order_case` (EC_005) |
| Xây dựng nhánh split payment | `src/agents/finance.py` (biến `note`) | Gắn `note="Split payments reconciled"` khi `n_rows >= 2` và `reconciled=True` | `tests/test_finance_agent.py::test_valid_split_payment_case` (EC_004) |

**Bằng chứng Output Cụ Thể:**
- `FinanceAgent.run()` sinh đúng `AgentFinding` với `agent="finance_agent"`, `evidence_ids` chỉ gồm ID dạng `payment:<order_id>:<seq>` dựng qua `build_evidence_id`, không tự gõ tay.
- Bộ test `tests/test_finance_agent.py` — **2/2 PASSED**.
- Toàn bộ suite `python -m unittest discover tests` — **21/21 PASSED**, trong đó case tài chính EC_004 (split payment) và EC_005 (0-item) chạy qua Finance Agent không phát sinh lỗi.

---

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết
Xây dựng Finance Agent — một trong ba agent domain chạy song song (fan-out) sau Intake — chịu trách nhiệm đối soát thanh toán (payment reconciliation) của mỗi đơn hàng: cộng `item_total` + `freight_total` từ `olist_order_items_dataset.csv`, so với tổng các dòng thanh toán trong `olist_order_payments_dataset.csv`, và phân biệt hai trường hợp dễ gây false positive: (1) split payment hợp lệ — nhiều dòng thanh toán vẫn khớp tổng; (2) đơn `unavailable`/`canceled` không có dòng item nào nhưng vẫn có `payment_total > 0` (Bẫy 2, `architecture.md` §6).

### Cách triển khai
1. **Không tự cộng tiền bằng LLM:** `FinanceAgent.run()` gọi tool xác định `get_payment_reconciliation(order_id)` ở Data Plane — mọi phép cộng, làm tròn 2 chữ số và so sánh sai số 0.10 BRL nằm trong `src/tools.py`, không nằm trong prompt.
2. **Không tự gõ evidence ID:** với mỗi dòng thanh toán, agent gọi `build_evidence_id("payment", order_id=..., payment_sequential=...)` để dựng ID dạng `payment:<order_id>:<n>`, loại bỏ rủi ro chép sai chuỗi hex 32 ký tự (Bẫy 5).
3. **LLM Provider có fallback an toàn:** `FinanceAgent` dùng `self.provider.generate_structured(...)` (qua `ProviderFactory` → `OpenAIProvider`, model `gpt-4o-mini` khai báo trong `logging/metadata.json`) để diễn giải và đóng gói `AgentFinding`; nếu API key chưa cấu hình hoặc lỗi mạng, `OpenAIProvider.generate_structured` trả thẳng `fallback_data` (chính là `fallback_finding` được tính từ tool xác định) — đảm bảo pipeline không bao giờ dừng vì lỗi provider.
4. **Nhánh 0-item:** `get_payment_reconciliation` không loại trừ riêng đơn 0-item ở tầng tool (vì `sum([])=0.0` tự nhiên đúng), nhưng Finance Agent nhận `n_items=0` như một tín hiệu hợp lệ — không gắn cờ bất thường — đúng tinh thần Bẫy 2 vì payment vẫn > 0 do khách đã trả tiền trước khi đơn bị hủy/không có hàng.

### Input, output và contract

| Thành phần | Mô tả |
| ------------------------ | -------------------------------------- |
| Input | `CaseContext` từ Intake Agent: `{case_id, order_id, claim_family, order_id_verified}`. |
| Output | `AgentFinding`: `{agent, signals: {n_rows, n_items, item_total, freight_total, payment_total, reconciled}, evidence_ids, data_complete, note}`. |
| Module phụ thuộc | `src/tools.py::get_payment_reconciliation`, `src/tools.py::build_evidence_id`, `src/providers/factory.py`. |
| Module sử dụng output | `src/agents/adjudicator.py` (fan-in 3 Finding → `apply_policy_v1` → `Ruling`), `src/verifier.py` (đối chiếu lại `recommended_refund_brl`). |
| Điều kiện lỗi cần xử lý | Đơn 0 item (`n_items=0`), payment lệch > 0.10 BRL (không reconciled), API key OpenAI chưa cấu hình/hết quota. |

### Cách xác minh

```bash
python -m unittest tests.test_finance_agent -v
python -m unittest discover tests
```

- **Kết quả mong đợi:** 2/2 test Finance Agent PASS, toàn bộ 21 unit test PASS.
- **Kết quả thực tế:** `test_valid_split_payment_case` PASS (EC_004, `n_rows>=2`, `reconciled=True`), `test_zero_item_order_case` PASS (EC_005, `n_items=0`, `item_total=0.0`, `freight_total=0.0`); full suite **21/21 PASSED**.
- **Artifact/log:** `logging/trace.jsonl` (finding của `finance_agent` cho từng case), `logging/metadata.json` (khai báo `finance_agent → gpt-4o-mini`).

---

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Cách xử lý case đơn hàng `unavailable`/`canceled` không có dòng item nào (EC_005, 011, 013, 019, 024, 027, 028, 036) nhưng vẫn có `payment_total > 0` — nếu Finance Agent coi đây là "lệch payment", nó sẽ tạo false alarm và làm sai `financial_resolution`.
- **Các phương án đã cân nhắc:**
  1. *Phương án 1:* Gắn cờ `data_incomplete`/bất thường mỗi khi `n_items == 0` nhưng `payment_total > 0`, để Adjudicator tự quyết định.
  2. *Phương án 2 (ĐÃ CHỌN):* Coi `n_items == 0` là tín hiệu hợp lệ, để tool xác định (`get_payment_reconciliation`) trả nguyên `item_total=0.0`, `freight_total=0.0`, `payment_total` giữ nguyên từ CSV — không suy diễn "lệch" — và để `apply_policy_v1` (nhánh `unavailable_order_paid`/`canceled_order_paid`) quyết định hoàn tiền dựa trên `order_status`, không dựa trên so khớp payment.
- **Lý do chọn Phương án 2:** Theo đúng nguyên tắc kiến trúc "LLM quyết định NHÌN VÀO ĐÂU — code xác định CÁI GÌ ĐÚNG": việc một đơn `unavailable` có `payment_total > 0` mà không có item không phải là lỗi đối soát tài chính — đó là bằng chứng khách đã trả tiền cho đơn không giao được, thuộc trách nhiệm của `policy_engine.py` (branch 1–2), không phải của Finance Agent. Nếu Finance Agent tự gắn cờ bất thường, nó sẽ đá lấn sang vai trò của Adjudicator/Policy Engine và có nguy cơ tạo mâu thuẫn giả giữa các Finding.
- **Bằng chứng:** `tests/test_finance_agent.py::test_zero_item_order_case` xác nhận `n_items=0`, `item_total=0.0`, `freight_total=0.0` cho EC_005; case này qua `apply_policy_v1` vẫn ra đúng `unavailable_order_paid` với `recommended_refund_brl = payment_total` mà không bị Finance Agent chặn hay báo sai.

---

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:**
  Khi chưa tách riêng `fallback_finding`, các case chạy không có `OPENAI_API_KEY` hợp lệ khiến `OpenAIProvider.generate_structured()` ném exception `urllib.error.URLError`/`KeyError` (do không có `fallback_data`), làm cả pipeline dừng ngay ở Finance Agent thay vì tiếp tục fan-in sang Adjudicator.
- **Lệnh hoặc bước tái hiện:** `python -m unittest tests.test_finance_agent -v` khi biến môi trường API key rỗng hoặc còn giá trị placeholder `your_...`.
- **Nguyên nhân gốc:**
  1. `FinanceAgent.run()` ban đầu gọi thẳng `self.provider.generate_structured(prompt=..., response_schema=AgentFinding)` mà không truyền `fallback_data`, nên khi API lỗi/hết quota, hàm `raise e` thẳng ra ngoài.
  2. Không có đường dẫn xác định (deterministic) nào để agent trả kết quả khi provider không sẵn sàng, vi phạm yêu cầu "không bao giờ để thiếu file trong `output/`" (`architecture.md` §5.3).
- **Cách xử lý:**
  1. Tính trước `fallback_finding` hoàn toàn từ tool xác định (`get_payment_reconciliation`, `build_evidence_id`) trước khi gọi LLM, rồi truyền vào tham số `fallback_data=fallback_finding` của `generate_structured`.
  2. Xác nhận `OpenAIProvider.generate_structured` (`src/providers/openai_provider.py`) có 2 điểm fallback: kiểm tra `api_key` rỗng/placeholder ngay từ đầu, và bọc `try/except` quanh lệnh gọi HTTP thật — cả hai đều trả `response_schema.model_validate(fallback_data)` thay vì để pipeline crash.
- **Cách xác minh sau khi sửa:**
  Chạy `python -m unittest tests.test_finance_agent -v` với API key chưa cấu hình → Finance Agent vẫn trả `AgentFinding` hợp lệ từ `fallback_finding`, 2/2 test PASS; chạy lại `python -m unittest discover tests` → 21/21 PASS, không còn case nào dừng giữa chừng ở Finance Agent.
- **Bài học kỹ thuật:** Với agent chỉ dùng model ≤10B và phụ thuộc API bên ngoài, đường fallback xác định (deterministic fallback) không phải tùy chọn — nó là điều kiện bắt buộc để giữ đúng cam kết "mọi case đều có output" của kiến trúc, tách bạch rõ giữa phần LLM diễn giải và phần code phải luôn đúng dù LLM có sẵn sàng hay không.

---

## 7. Hiểu biết về luồng end-to-end

**Câu trả lời:**

1. **Dữ liệu từ Input đến Output:** `input/EC_xxx.json` → Intake Agent xác thực `order_id` và sinh `CaseContext` → Orchestrator fan-out song song 3 agent domain, trong đó Finance Agent gọi `get_payment_reconciliation()` để lấy `item_total/freight_total/payment_total/reconciled` từ Data Plane và trả `AgentFinding` → Adjudicator fan-in 3 Finding, gọi `apply_policy_v1()` (bảng 6 nhánh ưu tiên) để sinh `Ruling`, trong đó `financial_resolution.recommended_refund_brl` phụ thuộc trực tiếp vào tín hiệu tài chính do Finance Agent cung cấp → Verifier tính lại toàn bộ số học và đối chiếu `Ruling` với `apply_policy_v1` một lần nữa (ground-truth cross-check) → `OutputWriter` ghi `output/EC_xxx.json` với số tiền là `float` làm tròn 2 chữ số.
2. **Evaluation Set & Ground Truth trong bài Lab:** `tests/golden.json` (10 case, gồm EC_004 — split payment và EC_005 — 0 item) là Evaluation Set để kiểm chứng Finance Agent và toàn hệ thống trước khi chạy hết 50 case; `apply_policy_v1` trong `src/policy_engine.py` chính là Ground Truth xác định mà Verifier dùng để so khớp `recommended_refund_brl`.
3. **Quality Checks vs Freshness:** Quality Checks với dữ liệu tài chính nghĩa là Verifier tính lại `item_total_brl + freight_total_brl` so với `payment_total_brl` bằng code (không tin số LLM tự khai), kiểm tra `recommended_refund_brl >= 0` và khớp với `apply_policy_v1`; Freshness đảm bảo `logging/trace.jsonl` chỉ ghi finding tài chính của lượt chạy mới nhất, không lẫn số liệu từ lần chạy cũ.
4. **Vì sao dùng cùng Test Set:** Dùng chung 50 case cho mọi agent (kể cả Finance) giúp so sánh trực tiếp: cùng một `order_id`, `get_payment_reconciliation()` phải trả cùng một kết quả ở mọi lượt chạy — nếu số liệu tài chính đổi giữa các lần chạy trên cùng test set, đó là dấu hiệu lỗi non-determinism cần điều tra ngay.
5. **Tiêu chí Repair thành công:** Với phạm vi Finance Agent, repair được coi là thành công khi `tests/test_finance_agent.py` PASS 2/2 (đúng split payment và đúng 0-item), toàn bộ 21 unit test PASS, và Verifier không còn báo `POLICY_REFUND_MISMATCH` hay `NEGATIVE_REFUND` cho bất kỳ case nào trong 50 case.

---

## 8. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi "đã chạy thành công" cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Hồ Phạm Đức Linh
**Ngày xác nhận:** 2026-08-05
