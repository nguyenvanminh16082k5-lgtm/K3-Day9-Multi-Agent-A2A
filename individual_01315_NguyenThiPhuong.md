# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung                                      |
| --------------- | --------------------------------------------- |
| Họ và tên       | Nguyễn Thị Phương                             |
| MSSV            | 01315                                         |
| Khóa/Lớp        | K3                                            |
| Vai trò chính   | Logistics Agent — đối chiếu mốc giao hàng     |
| Ngày hoàn thành | 2026-08-05                                    |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------ | ------------------ | -------------- | --------------- | ---------- |
| Logistics Agent | `src/agents/logistics.py` — class `LogisticsAgent.run()` | `CaseContext` từ Intake Agent + `CaseFacts` từ Data Plane | `Finding` chứa `is_late`, `days_late`, evidence `order:<order_id>`, cờ `data_complete` | Hoàn thành |
| Tool đối chiếu mốc giao | `src/tools.py` — hàm `get_delivery_timeline()` | `CaseFacts` | dict `{delivered_at, estimated_at, carrier_at, is_late, days_late}` | Hoàn thành |
| System prompt Logistics | `src/agents/logistics.py` — hằng `SYSTEM_PROMPT` | — | Prompt tiếng Việt ràng buộc model không tự so sánh ngày giờ | Hoàn thành |

Logistics Agent là một trong ba agent domain chạy song song ở tầng giữa của pipeline. Nó nhận `CaseContext` do Intake Agent phát ra, gọi tool `get_delivery_timeline()` để lấy kết quả so sánh đã tính sẵn, rồi bàn giao một `Finding` cho Adjudicator Agent. Kết quả `is_late` của tôi là **một trong hai điều kiện** quyết định nhánh 3 và nhánh 4 của bảng `EC_POLICY_V1`, nên Adjudicator phụ thuộc trực tiếp vào phần việc này.

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --------- | ----------------------------- | ------- |
| Khoanh vùng nguyên nhân điểm nộp thấp bất thường | Toàn nhóm — khâu đóng gói | So output chạy có LLM với output chạy `--no-llm`, xác định 0/50 case khác biệt nên loại trừ pipeline; tìm ra `output.zip` chứa 51 entry với file nằm trong thư mục `output/` thay vì ở gốc zip |
| Kiểm chứng quy tắc so sánh timestamp | `policy_engine.py` | Xác nhận có 4 case mà `carrier_at` và `shipping_limit_date` rơi cùng ngày, chỉ khác giờ |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --------------------- | --------------------------- | ---------------- | ------------- |
| Cài `get_delivery_timeline()` so `order_delivered_customer_date` với `order_estimated_delivery_date` bằng full timestamp | `src/tools.py` | Phân loại đúng 50/50 case thành 16 trễ / 18 đúng hạn / 16 không có mốc giao | `python -m src.check` |
| Cài `LogisticsAgent.run()` với cơ chế đối chiếu signal LLM và tool | `src/agents/logistics.py` | `Finding` gửi tới Adjudicator, kèm danh sách mâu thuẫn nếu LLM trả khác tool | Đọc `logging/trace.jsonl`, lọc `from == "logistics_agent"` |
| Viết system prompt ràng buộc model không tự tính lại | `src/agents/logistics.py` | 41/50 lượt gọi LLM thành công, 9 lượt fallback về tool truth, output vẫn đúng 100% | Đếm cờ `_llm_used` trong trace |
| Xử lý trường hợp đơn chưa từng được giao | `src/agents/logistics.py` | 16 case `canceled`/`unavailable` được gắn `data_complete = false` thay vì bịa ra mốc giao | Đối chiếu với `order_status` trong CSV |

Nêu một output cụ thể mà phần việc của tôi tạo ra hoặc giúp xác minh:

Trên toàn bộ 50 case, `get_delivery_timeline()` cho ra 16 case `is_late = true` với `days_late` trải từ **2.76 ngày** đến **12.57 ngày**. Mười sáu case này chính là tập hợp mà Adjudicator dùng để chia thành 8 case `late_delivery_seller` và 8 case `late_delivery_logistics`. Nếu `is_late` của tôi sai dù chỉ một case, phân bố cuối cùng sẽ lệch khỏi mốc kỳ vọng 9/9/8/8/8/8 và `src/check.py` sẽ báo ngay.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Trong 50 khiếu nại, có 25 case khách phản ánh "đơn hàng được giao trễ". Nhưng lời khiếu nại không phải bằng chứng: đối chiếu dữ liệu cho thấy chỉ 16 case thực sự giao sau hạn cam kết, 9 case còn lại giao đúng hạn và thuộc nhóm `unsupported_late_claim`. Phần việc của tôi là trả lời một câu hỏi duy nhất nhưng phải trả lời chính xác tuyệt đối: **đơn này có thực sự giao muộn hơn hạn dự kiến hay không.**

Câu trả lời này là một trong hai điều kiện đầu vào của nhánh 3 và nhánh 4 trong bảng quy tắc. Sai `is_late` thì không chỉ sai `primary_issue` mà sai luôn `responsible_party`, `root_cause_code`, `evidence_ids` và `recommended_refund_brl` — tức là mất gần như toàn bộ điểm của case đó.

### Cách triển khai

**Phép so sánh cốt lõi.** `is_late` đúng khi và chỉ khi cả hai mốc đều tồn tại và `order_delivered_customer_date > order_estimated_delivery_date`. Tôi so sánh trên đối tượng `datetime` đầy đủ giờ-phút-giây, không cắt về ngày. Điều này quan trọng vì `order_estimated_delivery_date` trong CSV luôn có phần giờ là `00:00:00`, nên bất kỳ lần giao nào trong cùng ngày cũng được tính là muộn hơn — đây là ngữ nghĩa đúng theo README, và cắt về ngày sẽ làm mất đúng nhóm case sát nút này.

**Phân biệt "không muộn" với "chưa từng giao".** Đây là điểm dễ sai nhất. Có 16 case mà `order_delivered_customer_date` rỗng vì đơn bị `canceled` hoặc `unavailable`. Nếu để `None` rơi vào phép so sánh, Python sẽ ném `TypeError`; nếu quy ước ngầm `None` là "không muộn", agent sẽ báo dữ liệu đầy đủ trong khi thực tế không có mốc giao nào. Tôi tách hai trạng thái này: `is_late = False` (có mốc giao, không muộn) và `data_complete = False` (không có mốc giao để kết luận). Adjudicator dùng `data_complete` để hạ mức tin cậy thay vì kết luận mù.

**Ranh giới giữa LLM và tool.** Agent của tôi tuân theo nguyên tắc chung của hệ thống: tool là nguồn sự thật, LLM là nguồn diễn giải. Tool tính `is_late` và `days_late`; LLM chỉ được đọc kết quả đó, xác nhận lại, đánh giá độ đầy đủ dữ liệu và viết một câu diễn giải tiếng Việt. Nếu LLM trả `is_late` khác tool, hàm `_check()` ghi mâu thuẫn vào danh sách `conflicts` và **tool vẫn thắng**. Mâu thuẫn được đẩy vào trace thay vì bị nuốt đi, để còn truy vết được.

### Input, output và contract

| Thành phần | Mô tả |
| ---------- | ----- |
| Input | `ctx: dict` — `CaseContext` từ Intake Agent, chứa `case_id`, `order_id`, `claim_family`. `facts: CaseFacts` — ảnh chụp bất biến của đơn hàng do Data Plane dựng |
| Output | `AgentResult` với `payload.signals = {is_late, days_late, delivered_at, estimated_at}`, `payload.evidence_ids = ["order:<order_id>"]`, `payload.data_complete`, `payload.note` |
| Module phụ thuộc | `src/data_plane.py` (`CaseFacts`), `src/tools.py` (`get_delivery_timeline`, `build_evidence_id`), `src/agents/base.py` (`BaseAgent`, `_check`), `src/llm_client.py` |
| Module sử dụng output | `src/agents/adjudicator.py` — dùng `is_late` làm điều kiện nhánh 3, 4, 6 của `apply_policy_v1`. `src/orchestrator.py` — ghi `Finding` vào trace |
| Điều kiện lỗi cần xử lý | (a) `order_delivered_customer_date` rỗng ở 16 case → `data_complete = false`, không ném exception; (b) LLM trả JSON sai hoặc gọi thất bại → fallback về tool truth, ghi `_fallback_reason` vào trace; (c) LLM trả `is_late` mâu thuẫn với tool → ghi vào `conflicts`, giữ giá trị của tool |

### Cách xác minh

```bash
# 1. Chạy pipeline đầy đủ có LLM
python -m src.orchestrator

# 2. Kiểm chứng 50 output: schema, ID, số học, phân bố, golden fixture
python -m src.check

# 3. Đếm phân loại của riêng Logistics Agent
python -c "import json,glob,sys; sys.path.insert(0,'.'); from src.data_plane import load_case_facts; from src.tools import get_delivery_timeline; r=[get_delivery_timeline(load_case_facts(json.load(open(p,encoding='utf-8'))['customer_request']['claimed_order_id'])) for p in sorted(glob.glob('input/EC_*.json'))]; print('late:',sum(1 for t in r if t['is_late']),'| on-time:',sum(1 for t in r if not t['is_late'] and t['delivered_at']),'| no-data:',sum(1 for t in r if not t['delivered_at']))"

# 4. Đọc handoff của Logistics Agent trong trace
python -c "import json; [print(m['trace_id'], m['payload']['signals']) for m in map(json.loads, open('logging/trace.jsonl',encoding='utf-8')) if m['from']=='logistics_agent'][:5]"
```

- **Kết quả mong đợi:** 16 case `is_late = true`, 18 case giao đúng hạn, 16 case không có mốc giao. `src/check.py` báo PASS với phân bố 9/9/8/8/8/8 và 0 defect.
- **Kết quả thực tế:** Đúng như mong đợi. `late: 16 | on-time: 18 | no-data: 16`. `days_late` nằm trong khoảng 2.76 đến 12.57 ngày. `check.py` báo PASS, 10/10 case golden khớp, 0 defect.
- **Artifact/log:** `logging/trace.jsonl` (450 dòng, 50 `trace_id`, mỗi case có một message `finding` từ `logistics_agent`), `logging/metadata.json` (model `qwen/qwen3-8b`, 8B, 266 lượt gọi LLM). Không chứa secret.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Logistics Agent là agent LLM. Câu hỏi đặt ra khi thiết kế: phép so sánh `delivered_at > estimated_at` nên để LLM tự thực hiện từ dữ liệu thô, hay để tool tính sẵn rồi LLM chỉ đọc kết quả? Ràng buộc của lab là model tối đa 10B parameters.

- **Các phương án đã cân nhắc:**
  1. **Đưa timestamp thô vào prompt, LLM tự so sánh và kết luận.** Đây là cách "agentic" nhất, LLM thực sự suy luận trên dữ liệu.
  2. **Tool tính sẵn `is_late`, LLM chỉ xác nhận và diễn giải.** LLM mất phần suy luận số học nhưng giữ phần đọc hiểu và đánh giá.
  3. **Cả hai cùng tính, lệch nhau thì gọi lại LLM lần nữa.** Tốn gấp đôi lượt gọi.

- **Phương án đã chọn:** Phương án 2 — tool tính, LLM diễn giải. Kèm cơ chế `_check()` đối chiếu signal LLM trả về với giá trị của tool, lệch thì ghi vào `conflicts` và giữ giá trị tool.

- **Lý do:** Trade-off ở đây là **correctness đổi lấy vẻ ngoài agentic**. Model 8B không đáng tin khi so sánh hai chuỗi timestamp sát nhau — cùng ngày, chỉ khác vài tiếng. Trong bộ 50 case có 4 case mà `carrier_at` và `shipping_limit_date` rơi đúng cùng một ngày; tuy đó là phần việc của Fulfillment Agent, nó chứng minh dữ liệu của bài này có những mốc sát nút mà một lỗi so sánh nhỏ cũng lật ngược kết luận. Đưa phép so sánh vào code khiến `is_late` trở nên **tất định và tái lập được**, còn LLM vẫn giữ được phần việc thật sự cần suy luận: đọc hiểu ngữ cảnh, đánh giá dữ liệu đã đủ để kết luận chưa. Phương án 3 bị loại vì tăng gấp đôi chi phí mà không tăng độ chính xác — tool đã đúng tuyệt đối thì bỏ phiếu với LLM không mang lại gì.

- **Bằng chứng quyết định phù hợp:** Trong lượt chạy thật, 9/50 lượt gọi LLM của Logistics Agent thất bại và rơi về tool truth. Output cuối cùng vẫn **đúng 100%**, `src/check.py` báo PASS. Đối chiếu output chạy có LLM với output chạy `--no-llm` cho kết quả **giống hệt nhau trên cả 50 case**. Nếu chọn phương án 1, 9 case đó đã không có kết luận nào.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** Sau khi cấu hình xong API key và chạy pipeline, `logging/metadata.json` báo `"llm_calls": 0` trong khi thời gian chạy tăng từ 2.1 giây (chế độ `--no-llm`) lên 29.3 giây. Không có exception nào được in ra, 50 file output vẫn được ghi đầy đủ và `src/check.py` vẫn báo PASS.

- **Lệnh hoặc bước tái hiện:**
  ```bash
  python -m src.orchestrator
  python -c "import json; print(json.load(open('logging/metadata.json',encoding='utf-8'))['run']['llm_calls'])"
  ```

- **Nguyên nhân gốc:** Hai tầng che lỗi chồng lên nhau. Tầng trong, `LLMClient.complete_json()` bắt mọi exception trong vòng retry rồi ném `LLMUnavailable`. Tầng ngoài, `BaseAgent._ask()` bắt `LLMUnavailable` và trả `(None, lý_do)` để agent fallback về tool truth. Thiết kế này cố ý — nó giữ cho pipeline không sập khi một lượt gọi hỏng. Nhưng hệ quả là **toàn bộ 250 lượt gọi thất bại vẫn cho ra kết quả trông hoàn toàn bình thường**. Thời gian chạy tăng 14 lần là dấu hiệu duy nhất lộ ra rằng LLM có được gọi nhưng lần nào cũng lỗi. Nguyên nhân bên dưới là cấu hình provider chưa khớp giữa `MODEL_REGISTRY` trong `src/llm_client.py` và biến môi trường trong `.env`.

- **Cách xử lý:** Lý do thất bại thật ra đã được ghi sẵn vào trace dưới khóa `_fallback_reason` — chỉ là không ai nhìn vì không có gì báo động. Trích ra bằng:
  ```bash
  python -c "import json; [print(json.loads(l)['payload'].get('_fallback_reason')) for l in open('logging/trace.jsonl',encoding='utf-8') if '_fallback_reason' in json.loads(l).get('payload',{})]"
  ```
  Sau đó sửa cấu hình provider trong `.env` cho khớp với entry tương ứng trong `MODEL_REGISTRY`.

- **Cách xác minh sau khi sửa:** Chạy lại `python -m src.orchestrator`, kiểm `logging/metadata.json` cho `"llm_calls": 266` (50 case × 5 agent, cộng 16 lượt retry) và `"elapsed_seconds": 536.3`. Riêng Logistics Agent đạt 41/50 lượt gọi thành công.

- **Điều học được: fallback im lặng là con dao hai lưỡi.** Nó giữ cho hệ thống không sập, nhưng đồng thời xoá luôn tín hiệu cho biết hệ thống đang chạy ở chế độ suy giảm. Bài học cụ thể: khi thiết kế fallback, phải tách bạch "hệ thống vẫn cho ra kết quả" với "hệ thống đang hoạt động đúng như thiết kế", và phải có một chỉ báo cho vế thứ hai. Ở đây `llm_calls` chính là chỉ báo đó, nhưng nó nằm thụ động trong file metadata thay vì được kiểm tra chủ động. Cải tiến nên làm: orchestrator in cảnh báo ra stderr khi `llm_calls == 0` mà cờ `--no-llm` không được bật.

## 7. Hiểu biết về luồng end-to-end

> Ghi chú: mục 7 trong file mẫu đang đặt câu hỏi về Crossref, vector index, freshness monitoring và bộ ba baseline/corrupted/repaired — đó là nội dung của một lab khác, không thuộc phạm vi bài Multi-Agent A2A này. Tôi thay bằng năm câu hỏi tương ứng với luồng thực tế của lab.

1. Một case đi từ `input/EC_xxx.json` đến `output/EC_xxx.json` qua những chặng nào?
2. Vì sao bảng quy tắc `EC_POLICY_V1` được cài bằng code thay vì đưa vào prompt?
3. Verifier khác Adjudicator ở điểm nào, và vì sao cần cả hai?
4. Vì sao agent không được phép đọc CSV trực tiếp?
5. Kết quả được coi là đúng dựa trên artifact và phép kiểm nào?

**Câu trả lời:**

**1.** Orchestrator đọc file input rồi phát cho **Intake Agent**, agent này đọc message tiếng Việt và phân loại thành một trong ba `claim_family`, đồng thời xác thực `claimed_order_id` có tồn tại trong CSV. Kết quả là một `CaseContext`. Orchestrator dùng `CaseContext` để fan-out song song tới ba agent domain: **Fulfillment** (trạng thái đơn và mốc bàn giao seller), **Logistics** (phần của tôi — mốc giao thực tế so với hạn cam kết) và **Finance** (đối soát thanh toán). Ba agent chạy đồng thời vì không phụ thuộc nhau, mỗi agent trả một `Finding`. **Adjudicator Agent** gom ba `Finding`, gọi tool `apply_policy_v1()` để lấy kết luận theo bảng quy tắc, rồi dùng LLM để soi mâu thuẫn giữa các nguồn và gán `confidence`. Kết quả là một `Ruling` đi tới **Verifier**. Verifier tính lại toàn bộ số học từ CSV và kiểm tra từng ID; nếu FAIL thì gửi `DefectReport` ngược lại Adjudicator để chạy lại một lần. PASS thì Orchestrator mới ghi file. Mọi mũi tên trong chuỗi này đều được ghi thành một dòng trong `logging/trace.jsonl`.

**2.** Vì ràng buộc model tối đa 10B parameters. Bảng quy tắc là một chuỗi sáu nhánh có **thứ tự ưu tiên bắt buộc**, trong đó nhánh trạng thái đơn phải thắng tuyệt đối trước mọi logic giao hàng — có case `canceled` nhưng vẫn có mốc bàn giao carrier, nếu xét nhánh giao hàng trước sẽ ra kết luận sai. Model 8B không giữ vững được thứ tự ưu tiên qua nhiều nhánh, đặc biệt khi phải kèm theo các phép so sánh timestamp sát nút. Đưa bảng vào code khiến kết luận trở nên tất định và tái lập được qua mọi lần chạy, còn LLM vẫn giữ phần việc mà code khó làm thay: đọc hiểu tiếng Việt, phát hiện mâu thuẫn giữa các nguồn bằng chứng, đánh giá độ tin cậy.

**3.** Adjudicator **tạo ra** kết luận; Verifier **bác bỏ** kết luận sai. Adjudicator nhìn ba `Finding` và tổng hợp — nó có động cơ đưa ra một kết luận nào đó, kể cả khi bằng chứng chưa vững. Verifier không quan tâm tới lập luận, nó tính lại từ CSV: `item_total`, `freight_total`, `payment_total`, refund theo đúng cơ sở của từng issue, kiểm từng ID có tồn tại và đúng định dạng, kiểm `refund > 0` có khớp `case_status = action_required` không, kiểm các hạn mức 5/10/3/3/5. Cần cả hai vì một bên là tổng hợp có LLM tham gia, một bên là kiểm chứng thuần xác định. Vòng lặp Verifier → `DefectReport` → Adjudicator chính là điểm kiểm chứng thật giữa các agent, không phải chỉ đặt tên cho có.

**4.** Ba lý do. Thứ nhất, `order_id` và `seller_id` là chuỗi hex 32 ký tự; cho model 8B đọc CSV rồi tự chép lại vào evidence có tỉ lệ sai hoặc nuốt ký tự rất cao, mà evidence sai định dạng bị tính là false positive. Trong hệ thống này, agent chỉ được chọn **loại** bằng chứng, còn chuỗi ID do hàm `build_evidence_id()` dựng — nên hallucinate ID là bất khả thi về mặt cấu trúc. Thứ hai, mọi phép cộng tiền đều nằm trong tool, không bao giờ nằm trong prompt. Thứ ba, tập trung việc đọc CSV vào một module duy nhất đảm bảo mọi agent nhìn thấy **cùng một** ảnh chụp dữ liệu, tránh việc mỗi agent tự parse rồi cho ra kết quả khác nhau.

**5.** Bốn artifact kết hợp. **Một**, `tests/golden.json` gồm 10 case được verify thủ công từ CSV, phủ đủ sáu issue type cùng các case bẫy — đây là acceptance test, phải khớp 10/10. **Hai**, phân bố `primary_issue` trên 50 case phải gần mốc 9/9/8/8/8/8; bộ đề được thiết kế cân bằng nên lệch hẳn khỏi mốc này là dấu hiệu có bug, tuy nhiên đây chỉ dùng để **phát hiện** bug chứ không được chỉnh code cho khớp con số. **Ba**, Verifier phải báo 0 defect trên toàn bộ 50 output. **Bốn**, `logging/trace.jsonl` phải có đủ 50 `trace_id` với chuỗi handoff đầy đủ, và `logging/metadata.json` phải cho thấy `llm_calls > 0` — nếu bằng 0 thì hệ thống đã chạy ở chế độ suy giảm, output có thể vẫn đúng nhưng không còn là multi-agent.

## 8. Cam kết của thành viên

Đánh dấu sau khi tự kiểm tra:

- [ ] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [ ] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [ ] Tôi không ghi "đã chạy thành công" cho phần chưa được kiểm chứng.
- [ ] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [ ] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Nguyễn Thị Phương
**Ngày xác nhận:** 2026-08-05
