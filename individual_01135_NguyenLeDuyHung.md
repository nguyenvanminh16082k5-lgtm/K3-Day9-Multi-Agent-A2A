# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung |
| --------------- | -------- |
| Họ và tên       | Nguyễn Lê Duy Hưng |
| MSSV            | 2A202601135 |
| Khóa/Lớp        | K3/E402 |
| Vai trò chính   | Fulfillment Agent (LLM): order status + seller handoff |
| Ngày hoàn thành | 2026-08-05 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------ | ------------------ | -------------- | --------------- | ---------- |
| Fulfillment Agent | `src/agents/fulfillment.py`, `FulfillmentAgent.run()` | `CaseContext` từ Intake Agent gồm `case_id`, `order_id`, `claim_family`, `order_id_verified` | `AgentFinding` chứa `status`, `handoff_breach`, `breaching_seller_ids`, `evidence_ids`, `data_complete`, `note` | Hoàn thành |
| Kiểm tra trạng thái đơn hàng | `src/tools.py`, `get_order_status()` | `order_id` đã xác thực | `status`, `has_carrier_date`, `has_delivery_date` | Hoàn thành |
| Kiểm tra seller handoff | `src/tools.py`, `get_item_handoff()` | `order_id`, bảng orders và order_items qua Data Plane | Danh sách item, seller vi phạm, cờ `handoff_breach` | Hoàn thành |
| Dựng evidence ID cho fulfillment | `src/tools.py`, `build_evidence_id()` được gọi trong `FulfillmentAgent.run()` | `order_id`, `order_item_id`, `seller_id` | Evidence dạng `order:<order_id>`, `item:<order_id>:<item_id>`, `seller:<seller_id>` | Hoàn thành |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --------- | ----------------------------- | ------- |
| Chuẩn hóa contract `Finding` để agent khác tiêu thụ được | Adjudicator Agent và Verifier | Fulfillment trả signals rõ ràng, evidence deterministic, giúp policy phân biệt `late_delivery_seller`, `late_delivery_logistics`, `canceled_order_paid`, `unavailable_order_paid` |
| Bổ sung case kiểm thử cho fulfillment | Test suite | Có test cho seller handoff breach, canceled order và seller handoff đúng hạn trong `tests/test_fulfillment_agent.py` |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --------------------- | --------------------------- | ---------------- | ------------- |
| Xây dựng Fulfillment Agent nhận `CaseContext` và trả `AgentFinding` | `src/agents/fulfillment.py` | Agent tên `fulfillment_agent`, trả đúng schema `AgentFinding` | `pytest tests/test_fulfillment_agent.py` |
| Kiểm tra order status cho các case đặc biệt | `get_order_status()` | Nhận diện được `delivered`, `canceled`, `unavailable`, `unknown` khi thiếu order | Test case EC_008 kiểm tra status `canceled` |
| Kiểm tra seller bàn giao trễ so với `shipping_limit_date` | `get_item_handoff()` | Tạo tín hiệu `handoff_breach=True/False` và danh sách `breaching_seller_ids` | Test case EC_001 có breach, EC_009 không có breach |
| Tạo evidence ID hợp lệ cho handoff | `build_evidence_id()` trong Fulfillment Agent | Evidence không để LLM tự gõ, giảm lỗi sai format hoặc sai ID | Verifier và test schema kiểm tra output |

Một output cụ thể mà phần việc của tôi tạo ra là `AgentFinding` của `fulfillment_agent`. Ví dụ với case giao trễ do seller, finding trả `signals.handoff_breach = true`, có `breaching_seller_ids`, và evidence gồm `order:<order_id>`, `item:<order_id>:<order_item_id>`, `seller:<seller_id>`. Kết quả này được Adjudicator dùng để chọn root cause `SELLER_HANDOFF_AFTER_LIMIT` khi đồng thời Logistics xác nhận đơn giao sau estimated date.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Fulfillment Agent giải quyết phần dữ liệu liên quan đến trạng thái hoàn tất đơn hàng và trách nhiệm bàn giao của seller. Trong bài toán khiếu nại e-commerce, chỉ dựa vào câu khách hàng nói "giao trễ" là chưa đủ. Hệ thống cần biết đơn đang ở trạng thái nào và nếu có trễ thì seller có bàn giao hàng cho carrier sau `shipping_limit_date` hay không.

Phần này ảnh hưởng trực tiếp đến các nhánh policy:

- `canceled_order_paid`: status là `canceled`, có payment.
- `unavailable_order_paid`: status là `unavailable`, có payment.
- `late_delivery_seller`: đơn giao trễ và seller bàn giao sau hạn.
- `late_delivery_logistics`: đơn giao trễ nhưng seller bàn giao đúng hạn.

### Cách triển khai

Agent nhận `CaseContext` từ Intake Agent, lấy `order_id`, sau đó gọi tool xác định thay vì để LLM tự đọc CSV hoặc tự so sánh timestamp.

Quy trình chính:

1. Gọi `get_order_status(order_id)` để lấy `order_status` và kiểm tra có mốc carrier/delivery hay không.
2. Gọi `get_item_handoff(order_id)` để duyệt từng item trong đơn, so sánh `order_delivered_carrier_date` với `shipping_limit_date`.
3. Nếu `carrier_date > shipping_limit_date`, item đó bị đánh dấu breach và seller tương ứng được đưa vào `breaching_seller_ids`.
4. Dựng evidence ID bằng `build_evidence_id()` cho order, tối đa 2 item đầu tiên và tối đa 2 seller vi phạm.
5. Tạo `signals` gồm `status`, `handoff_breach`, `breaching_seller_ids`.
6. Gửi prompt ngắn cho provider LLM để sinh structured output theo `AgentFinding`; nếu provider offline hoặc thiếu API key thì dùng `fallback_finding` deterministic.

Điểm quan trọng là logic so sánh timestamp và dựng ID nằm ở code/tool, không nằm trong prompt. LLM chỉ diễn giải signals và đóng gói theo schema, nhờ đó giảm rủi ro hallucination và sai evidence.

### Input, output và contract

| Thành phần | Mô tả |
| ---------- | ----- |
| Input | `CaseContext(case_id, order_id, claim_family, order_id_verified)` từ Intake Agent |
| Output | `AgentFinding(agent="fulfillment_agent", signals, evidence_ids, data_complete, note)` |
| Module phụ thuộc | `src.schemas`, `src.agents.base`, `src.tools`, `src.data_plane` |
| Module sử dụng output | `src.agents.adjudicator`, `src.orchestrator`, `src.verifier`, `logging/trace.jsonl` |
| Điều kiện lỗi cần xử lý | Order không tồn tại, order không có item, thiếu `order_delivered_carrier_date`, thiếu `shipping_limit_date`, seller trùng giữa nhiều item, provider LLM chưa cấu hình |

### Cách xác minh

```bash
pytest tests/test_fulfillment_agent.py
```

- **Kết quả mong đợi:** 3 test của Fulfillment Agent pass: case có seller handoff breach, case canceled order, case seller bàn giao đúng hạn.
- **Kết quả thực tế:** Trong môi trường kiểm tra hiện tại, test chưa chạy qua bước import vì thiếu dependency `pandas` (`ModuleNotFoundError: No module named 'pandas'`). Sau khi cài dependency từ `requirements.txt`, lệnh này là cách xác minh trực tiếp cho module Fulfillment.
- **Artifact/log:** `tests/test_fulfillment_agent.py`, `logging/trace.jsonl`, các file output trong `output/EC_001.json` đến `output/EC_050.json`.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Fulfillment Agent cần xác định seller có vi phạm deadline bàn giao hay không. Đây là phần dễ sai vì phải so sánh timestamp đầy đủ, không chỉ so ngày.
- **Các phương án đã cân nhắc:** Để LLM đọc dữ liệu và tự kết luận từ prompt; hoặc viết tool deterministic để lấy status, so timestamp, dựng evidence rồi LLM chỉ nhận signals đã chuẩn hóa.
- **Phương án đã chọn:** Dùng tool deterministic `get_order_status()` và `get_item_handoff()`, sau đó gọi LLM với fallback structured output.
- **Lý do:** So sánh thời gian và sinh ID là tác vụ cần correctness cao. Nếu để LLM tự gõ ID hoặc tự so sánh ngày giờ, output có thể sai định dạng evidence hoặc lật nhầm trách nhiệm seller/logistics. Tool deterministic giúp kết quả tái lập được và dễ kiểm thử.
- **Bằng chứng quyết định phù hợp:** Architecture xác định các bẫy same-day timestamp như EC_033, EC_034, EC_037, EC_044. Việc so đầy đủ `datetime` trong Data Plane giúp tránh nhầm các case carrier nhận hàng cùng ngày nhưng muộn hơn giờ giới hạn.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** Một số case giao trễ có `order_delivered_carrier_date` và `shipping_limit_date` cùng ngày, nếu chỉ so theo ngày sẽ kết luận seller không vi phạm.
- **Lệnh hoặc bước tái hiện:** Chạy các case có carrier date cùng ngày với shipping limit date nhưng giờ carrier muộn hơn giờ limit, ví dụ nhóm case được nêu trong `architecture.md`.
- **Nguyên nhân gốc:** Logic so sánh chỉ theo date làm mất phần giờ-phút-giây, trong khi policy yêu cầu so sánh đúng timestamp từ CSV.
- **Cách xử lý:** Đưa so sánh vào `get_item_handoff()` với giá trị timestamp đã parse bởi Data Plane; điều kiện breach là `carrier_date > shipping_limit_date`.
- **Cách xác minh sau khi sửa:** Fulfillment Agent trả `handoff_breach=True` cho case có seller bàn giao muộn và `False` cho case seller bàn giao đúng hạn; test `tests/test_fulfillment_agent.py` bao phủ hai hướng này.
- **Điều học được:** Với bài toán dispute resolution, lỗi nhỏ ở timestamp có thể làm sai toàn bộ responsible party, root cause, evidence và refund action. Những phép kiểm tra kiểu này nên neo vào code deterministic thay vì prompt.

## 7. Hiểu biết về luồng end-to-end

Mẫu báo cáo có nhắc Crossref/vector index, nhưng repo Day 9 này không dùng Crossref hay vector index. Luồng end-to-end thực tế của bài là:

1. Mỗi file `input/EC_xxx.json` đi vào Orchestrator. Intake Agent đọc message tiếng Việt, xác thực `claimed_order_id`, tạo `CaseContext`.
2. Từ `CaseContext`, ba agent domain chạy song song: Fulfillment kiểm tra order status và seller handoff, Logistics kiểm tra delivered date so với estimated date, Finance đối soát payment với item + freight.
3. Ba `Finding` được handoff sang Adjudicator Agent. Adjudicator phát hiện mâu thuẫn giữa signals, gọi `apply_policy_v1` để chọn primary issue, responsible party, root cause, refund và action theo thứ tự ưu tiên.
4. Verifier kiểm tra schema, evidence ID, caps, số học tiền, tính nhất quán giữa issue/action/status. Nếu fail thì trả `DefectReport` để Adjudicator sửa tối đa một lần.
5. Khi pass, Orchestrator ghi `output/EC_xxx.json` và append trace thật vào `logging/trace.jsonl`. Bộ 50 output và `output.zip` là artifact nộp bài.

Evaluation của bài này không đo retrieval/answer quality bằng ground-truth document IDs. Thay vào đó, chất lượng được chấm trên 50 output JSON theo các tiêu chí: primary issue/confidence, affected entities, root cause/responsible parties, evidence IDs, financial resolution và resolution actions. Golden fixture trong `tests/golden.json` được dùng như acceptance/regression test để bảo đảm các case quan trọng vẫn ra đúng sau khi sửa code.

## 8. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi “đã chạy thành công” cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Nguyễn Lê Duy Hưng 
**Ngày xác nhận:** 2026-08-05

