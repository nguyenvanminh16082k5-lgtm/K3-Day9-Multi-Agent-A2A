# Kiến trúc Multi-Agent — EC Dispute Resolution (MVP)

> Hệ thống điều tra 50 case khiếu nại thương mại điện tử trên dữ liệu Olist.
> Phiên bản: **MVP** — phạm vi tối thiểu đủ chạy end-to-end 50 case với handoff và kiểm chứng thật giữa các agent.

---

## 1. Nguyên tắc thiết kế

Bài toán này **hoàn toàn xác định (deterministic)**: bảng quy tắc `EC_POLICY_V1` là một chuỗi 6 nhánh ưu tiên, mọi kết luận đều suy ra được từ CSV. Trong khi đó ràng buộc của lab là **mỗi agent chỉ dùng model ≤ 10B parameters**.

Model 8B không đáng tin ở ba việc mà bài toán này đòi hỏi liên tục:

1. **Số học** — không thể tin `211.96 == 179.90 + 32.06`.
2. **Chuỗi ID hex 32 ký tự** — đọc rồi chép lại `e2a03ccf5ea816036608b2d8c3ab8e60` có tỉ lệ sai/nuốt ký tự cao, mà evidence sai định dạng bị tính là false positive.
3. **Áp bảng ưu tiên nhiều nhánh** — đặc biệt ở các so sánh timestamp sát nhau (xem §6, BẪY 1).

Vì vậy kiến trúc đi theo một nguyên tắc duy nhất:

> **LLM quyết định NHÌN VÀO ĐÂU — code xác định CÁI GÌ ĐÚNG — LLM diễn giải — code kiểm chứng.**

Cụ thể: agent **không bao giờ đọc CSV trực tiếp**, **không bao giờ tự gõ ID**, **không bao giờ tự cộng tiền**. Tất cả đi qua tool xác định ở Data Plane. LLM giữ đúng phần nó làm tốt: hiểu tiếng Việt, định tuyến, phát hiện mâu thuẫn giữa các nguồn bằng chứng, gán độ tin cậy và kiểm tra tính nhất quán ngữ nghĩa.

Đây là *tool-grounded agent* — agent được neo vào tool thay vì hallucinate, đúng tinh thần của lab. Ranh giới cần giữ:

- ✅ **Hợp lệ** — agent gọi tool xác định để lấy fact và áp policy; LLM làm routing, phát hiện mâu thuẫn, confidence, diễn giải, verify.
- ❌ **Không hợp lệ** — bỏ qua agent, chạy thẳng một script rồi tạo `trace.jsonl` giả. Trace bắt buộc là lượt chạy thật.

---

## 2. Sơ đồ agent

```mermaid
flowchart TD
    IN[["input/EC_xxx.json"]] --> ORC

    ORC{{"ORCHESTRATOR<br/>(code, không LLM)<br/>graph · retry · timeout · trace"}}

    ORC --> A1["① INTAKE AGENT (LLM)<br/>đọc message tiếng Việt<br/>→ claim_family<br/>→ validate order_id"]

    A1 -->|CaseContext| FAN(( ))

    FAN --> A2["② FULFILLMENT AGENT (LLM)<br/>order_status + seller handoff"]
    FAN --> A3["③ LOGISTICS AGENT (LLM)<br/>delivered vs estimated"]
    FAN --> A4["④ FINANCE AGENT (LLM)<br/>payment reconciliation"]

    A2 -->|Finding| JOIN(( ))
    A3 -->|Finding| JOIN
    A4 -->|Finding| JOIN

    JOIN --> A5["⑤ ADJUDICATOR AGENT (LLM)<br/>phát hiện mâu thuẫn<br/>gọi apply_policy_v1<br/>gán confidence"]

    A5 -->|Ruling| A6["⑥ VERIFIER (hybrid)<br/>code: schema · ID · số học · caps<br/>LLM: coherence"]

    A6 -->|"DefectReport (≤1 retry)"| A5
    A6 -->|PASS| OUT[["output/EC_xxx.json"]]

    DP[("DATA PLANE<br/>(thư viện xác định)<br/>join CSV · parse timestamp<br/>round tiền · build ID")]

    A1 -.tool.-> DP
    A2 -.tool.-> DP
    A3 -.tool.-> DP
    A4 -.tool.-> DP
    A5 -.tool.-> DP
    A6 -.tool.-> DP

    ORC --> TR[["logging/trace.jsonl"]]
```

Luồng gồm **6 agent LLM + 1 orchestrator xác định + 1 data plane xác định**. Ba agent domain (②③④) chạy **song song** vì không phụ thuộc nhau.

---

## 3. Vai trò từng thành phần

### Layer 0 — Data Plane (không phải agent)

Nơi duy nhất trong hệ thống được đọc CSV. Chịu trách nhiệm join, parse timestamp đầy đủ `giờ:phút:giây`, làm tròn tiền 2 chữ số và **dựng ID thay cho agent**.

| Tool | Trả về | Ghi chú |
|---|---|---|
| `load_case_facts(order_id)` | `CaseFacts` | Join 1 lần, đóng băng, dùng lại cho mọi agent trong case |
| `get_order_status()` | `{status, has_carrier_date, has_delivery_date}` | |
| `get_delivery_timeline()` | `{delivered_at, estimated_at, is_late, days_late}` | So sánh **full timestamp** |
| `get_item_handoff()` | `{items[], breaching_seller_ids[], handoff_breach}` | So `carrier_date` vs `shipping_limit_date` từng item |
| `get_payment_reconciliation()` | `{n_rows, item_total, freight_total, payment_total, reconciled}` | Sai số 0.10 BRL |
| `build_evidence_id(kind, **kw)` | `"item:<order_id>:2"` | **Agent không thể gõ ID bằng tay** |
| `apply_policy_v1(findings)` | `Ruling` | Bảng 6 nhánh ưu tiên là **code**, không phải prompt |

### Layer 1 — Agents

| # | Agent | LLM chịu trách nhiệm gì (giá trị thật) | Tool xác định lo phần nào |
|---|---|---|---|
| ① | **Intake** | Hiểu message tiếng Việt, phân loại `claim_family`, quyết định gọi agent nào | Validate `claimed_order_id` tồn tại trong CSV |
| ② | **Fulfillment** | Diễn giải trạng thái đơn, xác định seller liên đới, chọn evidence | So timestamp, trả `breaching_seller_ids` |
| ③ | **Logistics** | Diễn giải mức độ trễ, xác nhận đã đủ dữ kiện chưa | So `delivered` vs `estimated` |
| ④ | **Finance** | Phân biệt "split hợp lệ" vs "đơn không có item", xử lý case 0 item | Cộng tiền, round, so sai số 0.10 |
| ⑤ | **Adjudicator** | **Phát hiện mâu thuẫn giữa 3 finding**, gán `confidence`, yêu cầu chạy lại khi thiếu dữ kiện | `apply_policy_v1` sinh `Ruling` |
| ⑥ | **Verifier** | Kiểm tra *coherence*: action có khớp `case_status` không, kết luận có khớp bằng chứng không | Schema, ID tồn tại, **tính lại toàn bộ số học**, caps, dedupe |

### Layer 2 — Orchestrator (code, không LLM)

Chạy graph, fan-out song song ②③④, quản lý retry/timeout, ghi `logging/trace.jsonl`, ghi `logging/metadata.json`.

> **Ghi chú thiết kế:** README gợi ý Coordinator là agent LLM. MVP này cố ý làm điều phối bằng code — phần *quyết định định tuyến* (việc thật sự cần suy luận) đã giao cho Intake Agent, phần còn lại chỉ là thực thi graph, nơi tính xác định đáng giá hơn tính linh hoạt.

---

## 4. Quyền truy cập dữ liệu

Nguyên tắc **least privilege**: mỗi agent chỉ thấy đúng phần dữ liệu cần cho quyết định của nó. Không agent nào có quyền đọc file CSV.

| Agent | CSV trực tiếp | Tool được phép gọi | Nhận từ agent khác | Được ghi file |
|---|:---:|---|---|:---:|
| ① Intake | ❌ | `load_case_facts`, `get_order_status` | — | ❌ |
| ② Fulfillment | ❌ | `get_order_status`, `get_item_handoff`, `build_evidence_id` | `CaseContext` từ ① | ❌ |
| ③ Logistics | ❌ | `get_delivery_timeline`, `build_evidence_id` | `CaseContext` từ ① | ❌ |
| ④ Finance | ❌ | `get_payment_reconciliation`, `build_evidence_id` | `CaseContext` từ ① | ❌ |
| ⑤ Adjudicator | ❌ | `apply_policy_v1`, `build_evidence_id` | 3 × `Finding` từ ②③④ | ❌ |
| ⑥ Verifier | ❌ | toàn bộ tool (chỉ để **đối chiếu lại**) | `Ruling` từ ⑤ | ❌ |
| Orchestrator | ❌ | — | tất cả | ✅ `output/`, `logging/` |
| Data Plane | ✅ | — | — | ❌ |

Chỉ Orchestrator được ghi file. Agent trả kết quả qua message, không tự ghi output — nhờ đó mọi thứ vào `output/` đều đã đi qua Verifier.

---

## 5. Luồng handoff

### 5.1 Hợp đồng message (A2A envelope)

Mọi handoff dùng chung một envelope, ghi thẳng vào `trace.jsonl`:

```json
{
  "trace_id": "EC_001",
  "seq": 4,
  "from": "logistics_agent",
  "to": "adjudicator_agent",
  "type": "finding",
  "ts": "2026-08-05T10:14:22.881Z",
  "payload": {}
}
```

### 5.2 Các payload chính

**`CaseContext`** — ① → ②③④

```json
{
  "case_id": "EC_001",
  "order_id": "e2a03ccf5ea816036608b2d8c3ab8e60",
  "claim_family": "late_delivery",
  "order_id_verified": true
}
```

`claim_family ∈ {late_delivery, order_not_completed, duplicate_charge}` — chỉ dùng để **định tuyến**, tuyệt đối không dùng để kết luận (xem §6, BẪY 4).

**`Finding`** — ②③④ → ⑤

```json
{
  "agent": "fulfillment_agent",
  "signals": {
    "status": "delivered",
    "handoff_breach": true,
    "breaching_seller_ids": ["f7496d659ca9fdaf323c0aae84176632"]
  },
  "evidence_ids": ["order:...", "item:...:1", "seller:..."],
  "data_complete": true,
  "note": "carrier nhận hàng sau shipping_limit_date"
}
```

**`Ruling`** — ⑤ → ⑥ : đúng schema output ở §6 README, cộng thêm `rationale` và `conflicts[]`.

**`DefectReport`** — ⑥ → ⑤ (vòng kiểm chứng)

```json
{
  "verdict": "FAIL",
  "defects": [
    {
      "code": "ARITHMETIC_MISMATCH",
      "field": "recommended_refund_brl",
      "expected": 12.04,
      "got": 12.4
    }
  ]
}
```

### 5.3 Trình tự

```text
Orchestrator
  │
  ├─► ① Intake                                    ─── CaseContext
  │
  ├─► ② Fulfillment ─┐
  ├─► ③ Logistics   ─┼─ song song ──────────────── 3 × Finding
  ├─► ④ Finance     ─┘
  │
  ├─► ⑤ Adjudicator  ── apply_policy_v1 ────────── Ruling
  │
  ├─► ⑥ Verifier
  │      ├─ FAIL ──► DefectReport ──► quay lại ⑤   (tối đa 1 retry ở MVP)
  │      └─ PASS ──► ghi output/EC_xxx.json
  │
  └─► append logging/trace.jsonl
```

**Vòng lặp ⑥ → ⑤ chính là điểm kiểm chứng thật giữa các agent.** Nếu sau 1 retry vẫn FAIL, case bị đánh dấu `needs_review` trong trace và Orchestrator ghi output theo `Ruling` gần nhất còn hợp lệ schema — không bao giờ để thiếu file trong `output/`.

---

## 6. Các bẫy đã xác định và cách kiến trúc chặn

Phân tích 50 case đối chiếu `data/` cho phân bố: `unsupported_late_claim` 9 · `valid_split_payment` 9 · `late_delivery_seller` 8 · `canceled_order_paid` 8 · `unavailable_order_paid` 8 · `late_delivery_logistics` 8. Phân bố gần đều tuyệt đối → dùng làm **regression check**, không dùng để fit kết quả.

| # | Bẫy | Case bị ảnh hưởng | Chặn ở đâu |
|---|---|---|---|
| 1 | **So timestamp theo ngày thay vì đủ giờ.** `carrier_date` và `shipping_limit_date` **cùng ngày, khác giờ** | EC_033 (07:03 vs 03:30), EC_034 (16:22 vs 11:30), EC_037 (22:52 vs 02:37), EC_044 (18:44 vs 08:15) | Data Plane parse full `datetime`; so sánh nằm trong `get_item_handoff`, không nằm trong prompt. **Đây là bẫy đắt nhất** — so nhầm làm 4 case lật từ `late_delivery_seller` sang `late_delivery_logistics`, kéo sai cả responsible party, seller_ids, root cause và evidence |
| 2 | **Đơn `unavailable` không có dòng item nào**, payment vẫn > 0 (EC_005 = 1191.50 BRL) | EC_005, 011, 013, 019, 024, 027, 028, 036 | Finance Agent có nhánh riêng cho `n_items == 0` → `item_ids=[]`, `seller_ids=[]`, `item_total=0.0`, `freight_total=0.0`; **không** coi lệch payment là bất thường |
| 3 | **`canceled` nhưng vẫn có `order_delivered_carrier_date`** — test thứ tự ưu tiên | EC_008 | `apply_policy_v1` áp rule theo đúng thứ tự bảng; nhánh status thắng tuyệt đối trước mọi logic giao hàng |
| 4 | **Message của khách chỉ đúng ở mức "họ" vấn đề.** 25 case kêu "giao trễ" nhưng 9 case thực tế **không hề trễ** | 9 case `unsupported_late_claim` | `claim_family` chỉ đi vào routing; `Ruling` chỉ sinh từ `Finding` có tool backing |
| 5 | **Hai định dạng ID khác nhau** — `affected_entities` dùng `<order_id>:1` (không prefix), `evidence_ids` dùng `item:<order_id>:1` (có prefix) | toàn bộ | `build_evidence_id(kind=...)` sinh cả hai dạng từ cùng nguồn; Verifier check regex từng dạng |
| 6 | **Trùng seller khi đơn nhiều item** | EC_025, EC_029 (3 item / 1 seller) | Verifier dedupe + áp caps (5 ID mỗi entity set, 10 evidence, 3 cause, 3 party, 5 action) |
| 7 | **Kiểu số** — phải là `0.0` không phải `0`, tiền round 2 chữ số | toàn bộ | Writer serialize float tường minh; Verifier tính lại toàn bộ số học |

---

## 7. Ràng buộc kỹ thuật

| Hạng mục | Quyết định |
|---|---|
| Model | ≤ 10B parameters. Tên model **khai báo trong source code**, không đặt trong `.env`, đồng thời ghi vào `logging/metadata.json` |
| Structured output | JSON schema-constrained decoding cho **mọi** agent — với model 8B đây là bắt buộc, không phải tùy chọn |
| Enum | Mọi trường phân loại chỉ nhận giá trị trong enum, reject ngay ở tầng parse |
| Secret | API key chỉ trong `.env`, đã có trong `.gitignore`, không commit |
| Confidence | 0.95–0.98 khi đủ fact và không mâu thuẫn; 0.85–0.92 khi dữ liệu khuyết (case 0 item). Không bao giờ 1.0, không dưới 0.5 với ruling xác định |
| Retry | Tối đa 1 vòng ⑥ → ⑤ ở MVP |

---

## 8. Phạm vi MVP và phần mở rộng

**Trong phạm vi MVP**

- Data Plane + 7 tool xác định
- 6 agent theo §3, ba agent domain chạy song song
- Vòng kiểm chứng ⑥ → ⑤, 1 retry
- `trace.jsonl` ghi đầy đủ mọi handoff và tool call của lượt chạy mới nhất
- Golden fixture 10 case (1 case mỗi issue type + 4 case bẫy same-day + 1 case 0-item) làm acceptance test

**Ngoài phạm vi MVP (mở rộng nếu còn thời gian)**

- LLM coherence check ở Verifier — MVP chạy phần deterministic trước, phần LLM bật sau
- Vòng retry thứ hai và cơ chế Adjudicator chủ động yêu cầu agent domain chạy lại
- Self-consistency (chạy Adjudicator nhiều lần rồi vote)
- Dùng `order_reviews`, `products`, `geolocation` — MVP không cần, ba bảng này không tham gia `EC_POLICY_V1`

---

## 9. Cấu trúc thư mục

```text
.
├── data/                     9 file CSV Olist (chỉ Data Plane đọc)
├── input/                    50 case EC_001..EC_050.json
├── output/                   50 file kết quả (chỉ Orchestrator ghi)
├── logging/
│   ├── trace.jsonl           trace lượt chạy mới nhất, không append chồng
│   └── metadata.json         model · parameter size · framework · runtime
├── src/
│   ├── data_plane.py         load/join CSV, parse timestamp, index theo order_id
│   ├── tools.py              7 tool xác định
│   ├── policy_engine.py      apply_policy_v1 — bảng 6 nhánh ưu tiên
│   ├── a2a.py                message envelope, correlation id, handoff log
│   ├── llm_client.py         wrapper, tên model, structured output
│   ├── orchestrator.py       graph, fan-out, retry, timeout
│   ├── verifier.py           schema · ID · số học · caps · dedupe
│   ├── writer.py             serialize output đúng kiểu số
│   └── agents/
│       ├── intake.py
│       ├── fulfillment.py
│       ├── logistics.py
│       ├── finance.py
│       └── adjudicator.py
├── tests/
│   └── golden.json           10 case verify thủ công từ CSV
├── architecture.md
└── README.md
```

---

## 10. Cách xác minh

```bash
# chạy golden fixture trước khi chạy full
python -m src.orchestrator --cases tests/golden.json --check

# chạy full 50 case
python -m src.orchestrator --input input/ --output output/ --trace logging/trace.jsonl

# kiểm tra phân bố kết quả (kỳ vọng ~8/8/8/8/9/9)
python -m src.verifier --distribution output/
```

Tiêu chí chấp nhận trước khi nộp:

- [x] `output/` có đúng 50 file `EC_001.json` … `EC_050.json`, không có file lạ
- [ ] 10/10 case golden khớp kết quả verify thủ công (bỏ qua ở bản triển khai này, xem §11)
- [x] Phân bố primary issue gần 8/8/8/8/9/9 (khớp chính xác 8/8/8/8/9/9)
- [x] Verifier báo 0 defect còn tồn đọng
- [x] `trace.jsonl` là lượt chạy mới nhất, có đủ 50 `trace_id`
- [x] `metadata.json` khai báo đúng model đang chạy trong code
- [x] `.env` không có trong git

## 11. Ghi chú triển khai (thực tế so với thiết kế)

Bản triển khai thực tế giữ nguyên toàn bộ kiến trúc ở trên, với hai tinh
chỉnh ở tầng thực thi vì dùng lệnh gọi LLM single-shot (không dùng vòng
lặp tool-calling nhiều lượt):

1. **Không agent LLM nào từng thấy hoặc trả về một chuỗi ID.** Mọi field
   trong prompt của agent chỉ là boolean/số đếm/ngày tháng đã tính sẵn
   (`n_items`, `handoff_breach`, `is_late`, `item_total_brl`, …) — không
   có `order_id`/`seller_id` nào lọt vào ngữ cảnh của LLM. `evidence_ids`
   và `affected_entities` được `writer.py` dựng thẳng từ `CaseFacts`/
   `Ruling` qua `build_evidence_id`, không đi qua LLM. Đây là cách hiện
   thực hoá nghiêm ngặt hơn nguyên tắc "agent không bao giờ tự gõ ID" ở
   §1, vì loại bỏ hoàn toàn khả năng transcription-error thay vì chỉ dựa
   vào Verifier bắt lỗi sau đó.
2. **`apply_policy_v1` chạy một lần, bằng code, trước mọi lệnh gọi LLM**,
   sinh ra `Ruling` được đưa vào ngữ cảnh của Adjudicator dưới dạng
   `ruling_skeleton` (chỉ để tham khảo, không phải để tính lại). Việc
   Adjudicator "gọi apply_policy_v1" ở §3 được hiện thực bằng cách
   orchestrator gọi hàm này trước, thay vì để LLM chủ động invoke nó giữa
   hội thoại — vì pipeline không dùng multi-turn tool-calling. Phán quyết
   thật sự duy nhất của Adjudicator LLM là `confidence` (trường được chấm
   điểm 20%, gộp với `primary_issue`) và cờ `has_conflict`.

Kết quả kiểm chứng trên 50 case chính thức: phân bố `primary_issue` khớp
chính xác 8/8/8/8/9/9, toàn bộ case trap đã biết (EC_033/034/037/044,
EC_005/011/013/019/024/027/028/036, EC_008, EC_025/029) đều được phân
loại/khấu trừ đúng như phân tích ở §6, `validate_output.py` báo PASS toàn
bộ. Golden fixture 10 case bị bỏ qua theo quyết định của nhóm (ưu tiên
chạy thẳng 50 case thật và xác minh bằng `validate_output.py` độc lập
thay vì bộ test tay riêng).
