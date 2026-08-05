# Architecture: Multi-Agent E-commerce Dispute Resolution System

## 1. Tong Quan

He thong su dung 6 agent chuyen biet de dieu tra va giai quyet 50 case khieu nai TMDT tren du lieu Olist. Moi agent phu trach mot domain du lieu cu the, handoff ket qua cho agent tiep theo trong pipeline.

**Approach**: Hybrid (rule-based data processing + LLM confidence scoring)
**Model**: Llama 3.1 8B (llama-3.1-8b-instant)
**Framework**: Custom Python agents (khong dung framework ben thu ba)

## 2. So Do Agent

```
                    +----------------------+
                    |  Coordinator Agent   |
                    |  (Dieu phoi)         |
                    +----------+-----------+
                               |
              +----------------+----------------+
              |                |                |
     +--------v------+  +-----v-------+  +-----v--------+
     | Order & Seller|  |  Payment    |  |  Delivery    |
     | Agent         |  |  Agent      |  |  Agent       |
     | (Don hang)    |  |  (Thanh     |  |  (Van chuyen)|
     |               |  |   toan)     |  |              |
     +--------+------+  +-----+-------+  +------+-------+
              |                |                 |
              +----------------+-----------------+
                               |
                    +----------v-----------+
                    |    Policy Agent       |
                    |    (Ap dung quy tac)  |
                    +----------+-----------+
                               |
                    +----------v-----------+
                    |   Verifier Agent      |
                    |   (Kiem tra output)   |
                    +----------+-----------+
                               |
                    +----------v-----------+
                    |    Output Writer      |
                    |    (Ghi file JSON)    |
                    +----------------------+
```

## 3. Chi Tiet Tung Agent

### 3.1 Coordinator Agent (`agents/coordinator.py`)

| Thuoc tinh       | Gia tri                                                  |
|------------------|----------------------------------------------------------|
| Vai tro          | Nhan case input, dispatch cong viec, tong hop ket qua    |
| Quyen truy cap   | Doc input JSON, ghi output JSON, ghi trace               |
| Input            | Case JSON (EC_xxx.json)                                  |
| Output           | Final output JSON + trace log entries                    |
| Dung LLM         | Khong                                                    |

**Luong xu ly:**
1. Doc case input JSON
2. Goi Order & Seller Agent voi `claimed_order_id`
3. Goi Payment Agent voi `order_id`
4. Goi Delivery Agent voi order data
5. Handoff tat ca data cho Policy Agent
6. Gui draft output cho Verifier Agent
7. Ghi output JSON va trace log

### 3.2 Order & Seller Agent (`agents/order_seller_agent.py`)

| Thuoc tinh       | Gia tri                                                  |
|------------------|----------------------------------------------------------|
| Vai tro          | Tra cuu trang thai don hang, items, sellers               |
| Quyen truy cap   | `olist_orders_dataset.csv`, `olist_order_items_dataset.csv`, `olist_sellers_dataset.csv` |
| Input            | `claimed_order_id`                                       |
| Output           | OrderData (status, items, sellers, item_total, freight)  |
| Dung LLM         | Khong                                                    |

**Du lieu tra ve:**
- `order_status`, cac timestamp (purchase, approved, carrier, customer, estimated)
- Danh sach items voi `order_item_id`, `seller_id`, `shipping_limit_date`, `price`, `freight_value`
- Tinh toan `item_total` = SUM(price), `freight_total` = SUM(freight_value)
- Danh sach seller IDs duy nhat

### 3.3 Payment Agent (`agents/payment_agent.py`)

| Thuoc tinh       | Gia tri                                                  |
|------------------|----------------------------------------------------------|
| Vai tro          | Doi soat thanh toan                                       |
| Quyen truy cap   | `olist_order_payments_dataset.csv`                       |
| Input            | `order_id`, `item_total`, `freight_total`                |
| Output           | PaymentData (payments, total, count, match)              |
| Dung LLM         | Khong                                                    |

**Logic:**
- Dem so payment rows (`payment_count`)
- Tinh `payment_total` = SUM(payment_value)
- Kiem tra match: |payment_total - (item_total + freight_total)| <= 0.10 BRL

### 3.4 Delivery Agent (`agents/delivery_agent.py`)

| Thuoc tinh       | Gia tri                                                  |
|------------------|----------------------------------------------------------|
| Vai tro          | Phan tich thoi gian giao hang                             |
| Quyen truy cap   | Du lieu tu Order Agent (khong truy cap CSV truc tiep)     |
| Input            | OrderData                                                 |
| Output           | DeliveryAnalysis (is_late, seller_late, carrier_late)     |
| Dung LLM         | Khong                                                    |

**Logic:**
- `is_late` = `order_delivered_customer_date > order_estimated_delivery_date`
- `seller_late` = `order_delivered_carrier_date > shipping_limit_date` (per item)
- `carrier_late` = `is_late AND NOT seller_late`

### 3.5 Policy Agent (`agents/policy_agent.py`)

| Thuoc tinh       | Gia tri                                                  |
|------------------|----------------------------------------------------------|
| Vai tro          | Ap dung EC_POLICY_V1 theo thu tu uu tien                  |
| Quyen truy cap   | Ket qua tu 3 agent tren                                  |
| Input            | OrderData, PaymentData, DeliveryAnalysis                 |
| Output           | PolicyResult (issue, cause, party, refund, action)       |
| Dung LLM         | Co - cho confidence scoring                               |

**6 Quy tac theo thu tu uu tien:**

| # | Primary Issue            | Dieu Kien                                  | Refund         | Action                      |
|---|--------------------------|---------------------------------------------|----------------|-----------------------------|
| 1 | canceled_order_paid      | status=canceled AND payment>0               | payment_total  | issue_full_refund           |
| 2 | unavailable_order_paid   | status=unavailable AND payment>0            | payment_total  | issue_full_refund           |
| 3 | late_delivery_seller     | is_late AND seller_late                     | freight_total  | refund_freight              |
| 4 | late_delivery_logistics  | is_late AND NOT seller_late                 | freight_total  | refund_freight              |
| 5 | valid_split_payment      | payment_count>=2 AND payment_matches        | 0              | explain_valid_split_payment |
| 6 | unsupported_late_claim   | NOT is_late AND payment_matches             | 0              | reject_late_refund          |

### 3.6 Verifier Agent (`agents/verifier_agent.py`)

| Thuoc tinh       | Gia tri                                                  |
|------------------|----------------------------------------------------------|
| Vai tro          | Kiem tra output truoc khi ghi file                        |
| Quyen truy cap   | Tat ca CSV (de validate evidence IDs)                    |
| Input            | Draft output dict                                         |
| Output           | VerificationResult (valid/invalid, errors, warnings)     |
| Dung LLM         | Khong                                                    |

**Kiem tra:**
- Schema Pydantic validation
- Evidence IDs ton tai trong CSV
- Entity set limits (<=5 moi set)
- Evidence limit (<=10)
- Root cause limit (<=3), responsible parties (<=3)
- Resolution actions (<=5)
- Confidence trong [0, 1]
- case_status nhat quan voi refund

## 4. Luong Handoff

```
Input JSON --> Coordinator
                 |
                 +--> Order&Seller Agent: query CSV --> OrderData
                 |
                 +--> Payment Agent: query CSV --> PaymentData
                 |        |
                 |        +--> check_payment_match(PaymentData, item_total, freight_total)
                 |
                 +--> Delivery Agent: analyze(OrderData) --> DeliveryAnalysis
                 |
                 +--> Policy Agent: evaluate(OrderData, PaymentData, DeliveryAnalysis)
                 |        |
                 |        +--> [LLM] get_confidence() --> confidence score
                 |        |
                 |        +--> PolicyResult
                 |
                 +--> Build output dict
                 |
                 +--> Verifier Agent: verify(output) --> VerificationResult
                 |
                 +--> Save output JSON + trace
```

## 5. Cau Truc Thu Muc

```
K3-Day9-Multi-Agent-A2A/
|-- agents/
|   |-- __init__.py
|   |-- coordinator.py           # Coordinator Agent
|   |-- order_seller_agent.py    # Order & Seller Agent
|   |-- payment_agent.py         # Payment Agent
|   |-- delivery_agent.py        # Delivery Agent
|   |-- policy_agent.py          # Policy Agent
|   |-- verifier_agent.py        # Verifier Agent
|-- core/
|   |-- __init__.py
|   |-- data_loader.py           # CSV data loading & caching
|   |-- schemas.py               # Pydantic input/output models
|   |-- evidence.py              # Evidence ID builder & validator
|   |-- llm_client.py            # LLM API wrapper
|-- data/                        # 9 Olist CSV files
|-- input/                       # 50 case JSON files
|-- output/                      # 50 result JSON files
|-- logging/
|   |-- trace.jsonl              # Agent trace log
|   |-- metadata.json            # Model & runtime info
|-- main.py                      # Entry point
|-- requirements.txt             # Dependencies
|-- architecture.md              # This file
|-- README.md
```

## 6. Model & Runtime

| Thuoc tinh      | Gia tri                |
|-----------------|------------------------|
| Model           | llama-3.1-8b-instant   |
| Parameter size  | 8B                     |
| Framework       | custom-python-agents   |
| Runtime         | Python 3.13            |
| Provider        | Groq / deterministic   |
