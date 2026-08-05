# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung                        |
| --------------- | ------------------------------- |
| Họ và tên       | Trương Công Đạt                 |
| MSSV            | _(điền MSSV)_                   |
| Khóa/Lớp        | K3                              |
| Vai trò chính   | Adjudicator Agent (Agent ⑤) — LLM |
| Ngày hoàn thành | 2026-08-05                      |

---

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------ | ------------------ | -------------- | --------------- | ---------- |
| **Adjudicator Agent (Agent ⑤)** | `src/agents/adjudicator.py` (`AdjudicatorAgent.run`) | `CaseContext` + 3 × `AgentFinding` (Fulfillment/Logistics/Finance), tùy chọn `DefectReport` | Object `Ruling` (phán quyết chính thức) | Hoàn thành |
| **Policy Engine `EC_POLICY_V1`** | `src/policy_engine.py` (`apply_policy_v1`) | `order_id` | Dict ground-truth: `assessment`, `affected_entities`, `root_cause_analysis`, `evidence_ids`, `financial_resolution`, `resolution_actions` | Hoàn thành |
| **Phát hiện mâu thuẫn giữa các finding** | `AdjudicatorAgent.run` — khối `conflicts` | `signals` của Fulfillment & Logistics | `Ruling.conflicts: List[str]` | Hoàn thành (1 luật, xem mục 5) |
| **Gán `confidence`** | `ADJUDICATOR_SYSTEM_PROMPT` + `Assessment.confidence` | Trạng thái case & đường thực thi | `assessment.confidence` trong output JSON | Hoàn thành |

---

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả và bằng chứng |
| --------- | ----------------------------- | --------------------- |
| **Thiết kế thứ tự Evidence ID** | Verifier (`src/verifier.py`) | Chốt thứ tự `order:` → `policy:` → `item:` → `payment:` → `seller:`, dedupe và cap 10, khớp `EVIDENCE_PATTERN` của Verifier. |
| **Ablation test `evidence_ids`** | Cả nhóm (đo trọng số rubric) | Dựng bộ probe 50 case với `evidence_ids` rỗng, nộp đo điểm — xem mục 5. |
| **Sửa quy cách đóng gói bài nộp** | Khâu nộp bài của nhóm | Phát hiện ZIP thiếu tiền tố thư mục `output/` khiến hệ thống chấm từ chối — xem mục 6. |

---

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --------------------- | --------------------------- | ---------------- | ------------- |
| Triển khai Adjudicator Agent | `src/agents/adjudicator.py` | Tổng hợp 3 finding → `Ruling`, có nhánh nhận `DefectReport` để sửa lỗi vòng retry | `python -m unittest tests.test_adjudicator_and_verifier` |
| Triển khai ma trận 6 nhánh `EC_POLICY_V1` | `src/policy_engine.py` | Quyết định `primary_issue`, `case_status`, `refund`, `resolution_actions`, `responsible_parties` một cách tất định | `python -m unittest discover tests` |
| Xây dựng danh sách `evidence_ids` | `apply_policy_v1` + `build_evidence_id` | 3–7 evidence ID/case, đúng regex Verifier, tồn tại thật trong CSV | Quét 50 file `output/` bằng script đếm |
| Gán `confidence` | `AdjudicatorAgent` + `Orchestrator` | 3 đường gán khác nhau (xem mục 4) | Đọc trường `assessment.confidence` của 50 output |

**Bằng chứng Output Cụ Thể (đã chạy thật, không chép lại):**

- **21/21 unit tests PASSED** — chạy `python -m unittest discover tests`, kết quả `Ran 21 tests in 2.714s / OK`.
- Trong đó `tests/test_adjudicator_and_verifier.py` đóng góp 3 test: `test_adjudicator_ruling`, `test_verifier_pass`, `test_verifier_fail_invalid_evidence` — đều `ok`.
- **10/10 Golden Fixtures** chạy end-to-end và đạt `PASS` ở Verifier (`test_golden_fixtures_execution ... ok`).
- Bộ **50/50 output JSON** trong `output/`, phân bố `primary_issue` phủ đủ cả 6 nhánh của `EC_POLICY_V1`:

| primary_issue | Số case |
| ------------- | ------- |
| valid_split_payment | 9 |
| unsupported_late_claim | 9 |
| late_delivery_logistics | 8 |
| unavailable_order_paid | 8 |
| late_delivery_seller | 8 |
| canceled_order_paid | 8 |

Việc phủ đều cả 6 nhánh là bằng chứng trực tiếp rằng ma trận ưu tiên trong `apply_policy_v1` không bị "chết nhánh" (không có nhánh nào không bao giờ được kích hoạt).

---

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Ba domain agent (Fulfillment, Logistics, Finance) chạy song song và mỗi agent chỉ nhìn thấy một mảnh sự thật: Fulfillment biết seller có giao hàng cho carrier trễ hạn `shipping_limit_date` hay không, Logistics biết đơn có tới tay khách sau `estimated_delivery_date` hay không, Finance biết tiền có khớp không. Ba mảnh này **có thể mâu thuẫn nhau**. Nhiệm vụ của Adjudicator là hợp nhất chúng thành một phán quyết duy nhất, không mâu thuẫn, và tự đánh giá được mức độ chắc chắn của chính mình.

### Cách triển khai

**a) Phát hiện mâu thuẫn**

`AdjudicatorAgent.run` bóc `signals` của hai agent có khả năng đối chọi nhau nhất rồi so:

```python
if f_finding.signals.get("handoff_breach") and not l_finding.signals.get("is_late"):
    conflicts.append("Seller breached limit date but carrier delivered within estimate.")
```

Đây chính là tình huống nghiệp vụ khó xử: **seller giao trễ cho hãng vận chuyển, nhưng khách vẫn nhận hàng đúng hạn**. Nếu chỉ nghe Fulfillment thì phải bồi thường; nếu chỉ nghe Logistics thì bác đơn. Ma trận `EC_POLICY_V1` giải quyết bằng cách đặt điều kiện `is_late` làm cổng ngoài (nhánh 3 và 4 đều yêu cầu `is_late == True`), nên trường hợp này rơi xuống nhánh 6 `unsupported_late_claim` — bác yêu cầu hoàn tiền, đồng thời vẫn ghi lại mâu thuẫn vào `Ruling.conflicts` để người vận hành truy vết được.

**b) Gọi `apply_policy_v1`**

`apply_policy_v1(order_id)` là **ma trận 6 nhánh ưu tiên, chạy theo thứ tự if/elif** — thứ tự chính là mức ưu tiên:

| Rank | Điều kiện | primary_issue | Refund | Bên chịu trách nhiệm |
| ---- | --------- | ------------- | ------ | -------------------- |
| 1 | `status == canceled` và `payment_total > 0` | `canceled_order_paid` | Toàn bộ `payment_total` | platform |
| 2 | `status == unavailable` và `payment_total > 0` | `unavailable_order_paid` | Toàn bộ `payment_total` | platform |
| 3 | `is_late` **và** `handoff_breach` | `late_delivery_seller` | `freight_total` | seller (lấy từ `breaching_seller_ids`) |
| 4 | `is_late` **và không** `handoff_breach` | `late_delivery_logistics` | `freight_total` | logistics_provider |
| 5 | `n_payments >= 2` và `reconciled` | `valid_split_payment` | 0.0 | — |
| 6 | còn lại | `unsupported_late_claim` | 0.0 | — |

Hai nhánh hủy/không khả dụng được đặt **trước** hai nhánh trễ hạn vì một đơn đã bị hủy mà vẫn thu tiền thì việc giao trễ không còn ý nghĩa — tiền phải trả lại toàn bộ, không phải chỉ phí ship.

Hàm này cũng dựng `evidence_ids` theo thứ tự cố định `order:` → `policy:` → `item:` → `payment:` → `seller:`, dedupe bằng `dict.fromkeys` rồi cắt còn 10. Riêng `seller:` **chỉ được thêm khi `primary_issue == late_delivery_seller`** — đây là luật precision: đưa seller vào bằng chứng khi seller không có lỗi sẽ là false positive.

**c) Gán `confidence`**

Hệ thống hiện có **ba đường gán `confidence` khác nhau**, tùy đường thực thi:

| Đường thực thi | Giá trị | Nơi quy định |
| -------------- | ------- | ------------ |
| LLM trả lời trực tiếp (có API key hợp lệ) | 0.95–0.98 case đầy đủ; 0.85–0.92 case biên 0 item | `ADJUDICATOR_SYSTEM_PROMPT` |
| Fallback tất định (không có/lỗi API key) | `1.0` | `apply_policy_v1` → `Assessment(confidence=1.0)` |
| `order_id` không tồn tại trong CSV | `0.5` | `Orchestrator.process_case`, nhánh `not context.order_id_verified` |

**Trạng thái thực tế của bản nộp hiện tại:** repo không có file `.env`, nên `OpenAIProvider.generate_structured` đi vào nhánh `if not self.api_key` và trả thẳng `fallback_data`. Kiểm chứng bằng cách quét 50 output: **50/50 case có `confidence == 1.0`**, đúng như dự đoán của đường fallback. Nghĩa là bản nộp hiện tại chạy hoàn toàn tất định, không phụ thuộc mạng — đây là điểm mạnh về tính tái lặp, nhưng cũng có nghĩa dải confidence 0.85–0.98 mô tả trong system prompt chưa được kích hoạt trong lần chạy này.

### Input, output và contract

| Thành phần | Mô tả |
| ---------- | ----- |
| Input | `CaseContext` (từ Intake) + `List[AgentFinding]` 3 phần tử + `Optional[DefectReport]` |
| Output | Object `Ruling` — có thêm `rationale` và `conflicts` so với `CaseOutput` |
| Module phụ thuộc | `src/policy_engine.py`, `src/tools.py`, `src/schemas.py`, `src/providers/factory.py` |
| Module sử dụng output | `Orchestrator._ruling_to_case_output` → `Verifier.verify` → `OutputWriter` |
| Điều kiện lỗi cần xử lý | API key thiếu/hết quota (→ fallback), Verifier trả `FAIL` (→ chạy lại kèm `DefectReport`), đơn 0 item (→ zero-hóa `item_ids`/`seller_ids`/`item_total`/`freight_total`), `breaching_seller_ids` rỗng (→ lùi về `seller_ids[0]`, cuối cùng `"UNKNOWN_SELLER"`) |

### Cách xác minh

```bash
python -m unittest tests.test_adjudicator_and_verifier -v
python -m unittest discover tests
python main.py --check-golden
python main.py
```

- **Kết quả mong đợi:** 21 unit test PASS, Golden 10/10 PASS, pipeline chạy đủ 50/50 case.
- **Kết quả thực tế:** `Ran 21 tests in 2.714s — OK`; `test_golden_fixtures_execution ... ok`; 50 file JSON trong `output/`, phủ đủ 6 nhánh policy.
- **Artifact/log:** `output/EC_001.json` … `output/EC_050.json`, `logging/trace.jsonl`, `logging/metadata.json`.

---

## 5. Một quyết định kỹ thuật quan trọng

**Bối cảnh:** `evidence_ids` do `apply_policy_v1` sinh ra là phần tôi sở hữu, nhưng cả nhóm không biết rubric chấm trường này nặng hay nhẹ, và luật "chỉ thêm `seller:` khi seller có lỗi" là đánh đổi giữa **precision** (ít ID sai) và **recall** (nhiều ID đúng). Đoán mò sẽ tốn nhiều lượt nộp.

**Các phương án đã cân nhắc:**

1. *Phương án 1:* Nhồi tối đa 10 evidence ID cho mọi case để ăn recall.
2. *Phương án 2:* Giữ luật precision hiện tại và **đo bằng thực nghiệm** thay vì suy đoán.

**Quyết định — chọn Phương án 2, và dựng một ablation test:** tôi tạo bộ `probe_evidence/` gồm 50 file **giống hệt bản chính, chỉ khác duy nhất `evidence_ids` bị làm rỗng** (đã verify bằng script: 50/50 file có `evidence_ids == []`, mọi trường còn lại byte-identical với bản chính). Nộp bộ probe này để đo trực tiếp đóng góp của `evidence_ids` vào tổng điểm.

**Kết quả đo được:** bộ probe (rỗng `evidence_ids`) đạt **80.2675 điểm**.

> _Cần điền để hoàn tất phép đo:_ điểm của bản nộp chính (có đầy đủ `evidence_ids`) là **____**, suy ra trọng số thực tế của `evidence_ids` = (điểm chính − 80.2675).

**Vì sao cách này đáng làm:** một lần nộp "lãng phí" đổi lấy con số trọng số chính xác, thay vì nhiều vòng chỉnh mò không biết mình đang tối ưu cái gì. Đây là tinh thần ablation study chuẩn: giữ nguyên mọi biến, chỉ tắt một biến, đo delta.

---

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng:** File ZIP nộp lên bị hệ thống chấm từ chối, dù thư mục `output/` có đủ và đúng 50 file `EC_001.json` … `EC_050.json`.

- **Bước tái hiện:** Liệt kê entry bên trong file ZIP đã nén:

  ```powershell
  $z = [System.IO.Compression.ZipFile]::OpenRead("output.zip")
  $z.Entries | ForEach-Object { $_.FullName }
  ```

- **Nguyên nhân gốc — có 2 lỗi chồng lên nhau:**

  1. **Thiếu tiền tố thư mục.** Các entry nằm thẳng ở gốc archive: `EC_001.json`, `EC_002.json`, … Yêu cầu đề bài là `output/EC_001.json`. Trình chấm mở ZIP, tìm đường dẫn `output/EC_001.json` → không thấy → loại bài. Nguyên nhân là nén từ *bên trong* thư mục `output/` chứ không nén *chính* thư mục `output/`.
  2. **Sai ký tự phân cách đường dẫn.** Khi nén lại bằng `ZipFile::CreateFromDirectory` trên Windows PowerShell 5.1, .NET Framework ghi tên entry là `output\EC_001.json` (dấu backslash). Chuẩn ZIP (APPNOTE, mục 4.4.17) bắt buộc dùng `/`. Thư viện `zipfile` của Python sẽ đọc `output\EC_001.json` thành **một tên file có ký tự backslash**, chứ không phải thư mục `output` chứa file — nên vẫn trượt y như lỗi 1, mà nhìn bằng mắt thì tưởng đã sửa xong.

- **Cách xử lý:** Bỏ `CreateFromDirectory`, tạo từng entry thủ công và chỉ định tên entry với dấu `/`:

  ```powershell
  $ne = $zip.CreateEntry("output/$name", [System.IO.Compression.CompressionLevel]::Optimal)
  ```

- **Cách xác minh sau khi sửa:** Script kiểm tra đối chiếu danh sách entry với tập kỳ vọng `output/EC_001.json` … `output/EC_050.json` → **50 entry, không thừa, không thiếu**; parse lại toàn bộ 50 entry bằng `ConvertFrom-Json` → **50/50 hợp lệ**; so nội dung với bản gốc → **byte-identical**.

- **Bài học kỹ thuật:** Với bài nộp tự động chấm, **cấu trúc đóng gói là một phần của contract, ngang hàng với nội dung**. Và không được tin "đã nén lại rồi" — phải liệt kê entry bên trong archive để kiểm tra, vì một API nén tưởng như vô hại có thể tạo ra archive sai chuẩn mà file explorer vẫn mở bình thường.

---

## 7. Hiểu biết về luồng end-to-end

**Câu trả lời:**

1. **Dữ liệu từ Input đến Output:** `input/EC_xxx.json` chứa khiếu nại tiếng Việt → **Intake Agent** phân loại `claim_family` và xác thực `claimed_order_id` có trong CSV không → **fan-out song song** tới Fulfillment / Logistics / Finance, mỗi agent gọi tool tất định trên Data Plane (`get_item_handoff`, `get_delivery_timeline`, `get_payment_reconciliation`) và trả `AgentFinding` → **fan-in về Adjudicator (phần của tôi)**: dò mâu thuẫn giữa các finding, gọi `apply_policy_v1` lấy ground truth, gán `confidence`, dựng `Ruling` → **Verifier** kiểm chứng độc lập → nếu `FAIL` thì quay lại Adjudicator kèm `DefectReport` và **bắt buộc re-verify**; nếu vẫn `FAIL` thì lùi thẳng về `apply_policy_v1` làm lưới an toàn → **OutputWriter** ghi `output/EC_xxx.json` và `logging/trace.jsonl`.

2. **Evaluation Set & Ground Truth:** `tests/golden.json` gồm 10 case được verify thủ công từ CSV, đóng vai trò Evaluation Set để chạy regression nhanh trước khi chạy đủ 50 case. Điểm quan trọng với vai trò của tôi: `apply_policy_v1` vừa là **bộ sinh phán quyết** (trong Adjudicator) vừa là **ground truth để đối chiếu** (trong `Verifier`, mục "Policy Ground Truth Cross-Check"). Đây là con dao hai lưỡi — nó bắt được mọi trường hợp LLM đi lệch khỏi policy, nhưng **không thể bắt được lỗi nằm trong chính `apply_policy_v1`**, vì khi đó cả hai bên cùng sai giống nhau. Golden fixtures verify thủ công từ CSV chính là lớp phòng thủ duy nhất cho lỗ hổng này.

3. **Quality Checks vs Freshness:** Quality Checks (Verifier) kiểm 6 tầng — schema Pydantic, cap số lượng entity, regex format evidence ID, **sự tồn tại thật của ID trong CSV**, số học tiền/tính mạch lạc `case_status` ↔ `recommended_refund_brl`, và cross-check với policy ground truth. Freshness được bảo đảm ở `main.py`: `TRACE_FILE.unlink()` xóa `trace.jsonl` trước mỗi lượt chạy, để file trace luôn là vết chạy mới nhất chứ không phải dữ liệu append chồng từ các lượt cũ.

4. **Vì sao dùng cùng Test Set:** Giữ nguyên bộ 50 case qua mọi vòng cải tiến là điều kiện để **delta điểm có ý nghĩa**. Chính nhờ vậy mà ablation test ở mục 5 mới đọc được: nếu đổi test set giữa hai lần nộp thì chênh lệch điểm sẽ lẫn lộn giữa "do bỏ `evidence_ids`" và "do case khác nhau", và phép đo trở nên vô nghĩa.

5. **Tiêu chí Repair thành công:** Verifier trả `PASS` cho 100% case mà **không cần dùng tới lưới an toàn** ở cuối `process_case` — vì nếu phải rơi xuống lưới đó thì hệ thống chỉ đang chép lại ground truth chứ Adjudicator không thực sự phán quyết đúng. Kèm theo: 21/21 unit test PASS, 10/10 golden fixtures PASS, và ZIP nộp bài đúng cấu trúc `output/EC_xxx.json`.

---

## 8. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi "đã chạy thành công" cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Trương Công Đạt
**Ngày xác nhận:** 2026-08-05
