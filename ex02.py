"""
Quy tắc đúng của hệ thống:
- Trạng thái hợp lệ chỉ được phép là một trong ba chuỗi: "PENDING",
  "SHIPPING", "DELIVERED". Nếu gửi sai, hệ thống phải chặn lại ngay.
- Nếu order_id không tồn tại, hệ thống báo lỗi 404 Not Found.
- Khi cập nhật thành công, hệ thống lưu trạng thái mới và trả về 200 OK.

PHÂN TÍCH LỖI
BẢNG TEST CASE PHÁT HIỆN LỖI

STT | Dữ liệu/Endpoint gửi lên                          | Kết quả hiện tại (Mã HTTP + Body)                      | Kết quả đúng mong muốn                                  | Lỗi phát hiện
----|----------------------------------------------------|-----------------------------------------------------------|-------------------------------------------------------------|----------------------------------------------
1   | PUT /orders/999/status                             | 200 OK                                                     | 404 Not Found                                                | LỖI "PRINT RỒI CHẠY TIẾP" (không raise khi sai):
    | body: {"status": "SHIPPING"}                       | Body: {"statusCode": 200,                                  | Body: {"detail": "Order not found"}                         | Khi order không tồn tại, code chỉ print() ra
    |                                                      |   "message": "Cập nhật thành công", "data": null}         |                                                               | console (client không nhìn thấy) rồi CHẠY TIẾP
    |                                                      |                                                             |                                                               | xuống dưới. Vì data.status hợp lệ nên hàm đi
    |                                                      |                                                             |                                                               | tới return cuối, trả về statusCode giả 200
    |                                                      |                                                             |                                                               | (đây chỉ là field trong JSON, không phải HTTP
    |                                                      |                                                             |                                                               | status thật) kèm "data": null nhưng vẫn báo
    |                                                      |                                                             |                                                               | "Cập nhật thành công" -> sai hoàn toàn nghiệp vụ.
----|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
2   | PUT /orders/1/status                               | 200 OK                                                     | 422 Unprocessable Entity (do Enum tự validate)               | LỖI KHÔNG CHẶN DỮ LIỆU SAI + MAGIC STRING:
    | body: {"status": "TRONG_SANG"}                     | Body: {"error": "Trạng thái không hợp lệ"}                 | Body: chi tiết lỗi validate field "status" không thuộc       | (a) Vẫn trả HTTP 200 OK dù dữ liệu bị từ chối,
    |                                                      |                                                             | Enum PENDING/SHIPPING/DELIVERED                              | client tưởng request thành công vì mã HTTP là
    |                                                      |                                                             |                                                               | 200. (b) Danh sách trạng thái hợp lệ được viết
    |                                                      |                                                             |                                                               | cứng (magic string) trực tiếp trong if, không
    |                                                      |                                                             |                                                               | có một nguồn chân lý (single source of truth)
    |                                                      |                                                             |                                                               | dùng chung cho toàn hệ thống -> dễ gõ sai,
    |                                                      |                                                             |                                                               | khó bảo trì khi cần thêm/sửa trạng thái.

TỔNG KẾT NGUYÊN NHÂN GỐC (ROOT CAUSE):
- Lỗi 1: Vi phạm tư duy "Sai thì raise". Khi phát hiện order không tồn
  tại, code chỉ print() (log nội bộ, vô nghĩa với client) mà KHÔNG dừng
  luồng xử lý (không return, không raise), khiến code tiếp tục chạy
  xuống các dòng dưới và trả về response 200 OK sai lệch.
- Lỗi 2: Validate trạng thái status bằng if thủ công với danh sách
  string viết cứng (magic string), và khi sai chỉ return dict thường
  (vẫn là 200 OK theo HTTP thật) thay vì raise lỗi đúng chuẩn.

GIẢI PHÁP SỬA LỖI
- Tạo Enum OrderStatus (PENDING, SHIPPING, DELIVERED) làm một nguồn chân
  lý duy nhất cho các trạng thái hợp lệ -> loại bỏ magic string.
- Gán type của field "status" trong StatusUpdate là OrderStatus. FastAPI/
  Pydantic sẽ TỰ ĐỘNG chặn và trả 422 Unprocessable Entity nếu client gửi
  giá trị không thuộc Enum, không cần if thủ công.
- Trong hàm xử lý: nếu order không tồn tại -> raise HTTPException(404)
  NGAY LẬP TỨC để dừng luồng, tuyệt đối không print() rồi chạy tiếp.
- Chỉ khi mọi điều kiện đều đúng, hàm mới đi tới return kết quả thành
  công (đúng tư duy "Đúng thì return - Sai thì raise").
"""

from enum import Enum

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

app = FastAPI()

orders_db = [
    {"id": 1, "customer_name": "Nguyen Van A", "status": "PENDING"},
    {"id": 2, "customer_name": "Tran Thi B", "status": "SHIPPING"},
]


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    SHIPPING = "SHIPPING"
    DELIVERED = "DELIVERED"


class StatusUpdate(BaseModel):
    status: OrderStatus


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    order = next((o for o in orders_db if o["id"] == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@app.put("/orders/{order_id}/status")
def update_order_status(order_id: int, data: StatusUpdate):
    order = next((o for o in orders_db if o["id"] == order_id), None)

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    order["status"] = data.status.value
    return {"message": "Cập nhật thành công", "data": order}
