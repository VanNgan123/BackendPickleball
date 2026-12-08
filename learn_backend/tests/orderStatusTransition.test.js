const request = require("supertest");
const app = require("../src/app");
const { createProduct, loginAgent } = require("./helpers");

/**
 * Don hang phai di TUAN TU, khong duoc nhay coc:
 *   Pending   -> Confirmed | Cancelled
 *   Confirmed -> Shipping  | Cancelled
 *   Shipping  -> Completed | Cancelled
 *   Completed -> (het)
 *   Cancelled -> (het)
 *
 * Backend la noi chan that (ALLOWED_TRANSITIONS trong OrderServices).
 * Giao dien admin chi lam mo nut cho de nhin, nen cac test nay moi la bang chung.
 */
describe("Chuyển trạng thái đơn hàng phải tuần tự", () => {
  const diaChi = {
    fullName: "Nguyen Van A",
    phone: "0912345678",
    address: "1 Bach Dang",
    city: "Da Nang",
    district: "Hai Chau",
    ward: "Thanh Binh",
  };

  /** Tao mot don moi (dang Pending) va tra ve { agent, orderId } */
  const taoDon = async (email) => {
    const { agent } = await loginAgent(request, app, { email, role: "admin" });
    const product = await createProduct({ price: 100000, stock: 10 });
    const res = await agent.post("/api/orders").send({
      items: [{ productId: product._id.toString(), qty: 1 }],
      shippingAddress: diaChi,
      paymentMethod: "COD",
    });
    expect(res.status).toBe(201);
    expect(res.body.data.status).toBe("Pending");
    return { agent, orderId: res.body.data._id };
  };

  const doiTrangThai = (agent, orderId, status) =>
    agent.put(`/api/orders/${orderId}`).send({ status });

  describe("từ Chờ xác nhận (Pending)", () => {
    test("KHÔNG nhảy thẳng sang Đang giao (Shipping)", async () => {
      const { agent, orderId } = await taoDon("tt-pending-ship@example.com");
      const res = await doiTrangThai(agent, orderId, "Shipping");
      expect(res.status).toBeGreaterThanOrEqual(400);
    });

    test("KHÔNG nhảy thẳng sang Hoàn thành (Completed)", async () => {
      const { agent, orderId } = await taoDon("tt-pending-done@example.com");
      const res = await doiTrangThai(agent, orderId, "Completed");
      expect(res.status).toBeGreaterThanOrEqual(400);
    });

    test("ĐƯỢC chuyển sang Đã xác nhận (Confirmed)", async () => {
      const { agent, orderId } = await taoDon("tt-pending-ok@example.com");
      const res = await doiTrangThai(agent, orderId, "Confirmed");
      expect(res.status).toBe(200);
      expect(res.body.data.status).toBe("Confirmed");
    });

    test("ĐƯỢC hủy", async () => {
      const { agent, orderId } = await taoDon("tt-pending-cancel@example.com");
      const res = await doiTrangThai(agent, orderId, "Cancelled");
      expect(res.status).toBe(200);
      expect(res.body.data.status).toBe("Cancelled");
    });
  });

  describe("từ Đã xác nhận (Confirmed)", () => {
    test("KHÔNG nhảy thẳng sang Hoàn thành", async () => {
      const { agent, orderId } = await taoDon("tt-confirmed-done@example.com");
      await doiTrangThai(agent, orderId, "Confirmed");
      const res = await doiTrangThai(agent, orderId, "Completed");
      expect(res.status).toBeGreaterThanOrEqual(400);
    });

    test("KHÔNG quay ngược về Chờ xác nhận", async () => {
      const { agent, orderId } = await taoDon("tt-confirmed-back@example.com");
      await doiTrangThai(agent, orderId, "Confirmed");
      const res = await doiTrangThai(agent, orderId, "Pending");
      expect(res.status).toBeGreaterThanOrEqual(400);
    });

    test("ĐƯỢC chuyển sang Đang giao", async () => {
      const { agent, orderId } = await taoDon("tt-confirmed-ok@example.com");
      await doiTrangThai(agent, orderId, "Confirmed");
      const res = await doiTrangThai(agent, orderId, "Shipping");
      expect(res.status).toBe(200);
      expect(res.body.data.status).toBe("Shipping");
    });
  });

  describe("đi hết vòng đời và trạng thái cuối", () => {
    test("Pending → Confirmed → Shipping → Completed chạy được", async () => {
      const { agent, orderId } = await taoDon("tt-full@example.com");
      for (const s of ["Confirmed", "Shipping", "Completed"]) {
        const res = await doiTrangThai(agent, orderId, s);
        expect(res.status).toBe(200);
        expect(res.body.data.status).toBe(s);
      }
    });

    test("đơn Hoàn thành KHÔNG chuyển đi đâu được nữa", async () => {
      const { agent, orderId } = await taoDon("tt-final@example.com");
      for (const s of ["Confirmed", "Shipping", "Completed"]) {
        await doiTrangThai(agent, orderId, s);
      }
      for (const s of ["Pending", "Confirmed", "Shipping", "Cancelled"]) {
        const res = await doiTrangThai(agent, orderId, s);
        expect(res.status).toBeGreaterThanOrEqual(400);
      }
    });

    test("đơn Đã hủy KHÔNG mở lại được", async () => {
      const { agent, orderId } = await taoDon("tt-cancelled@example.com");
      await doiTrangThai(agent, orderId, "Cancelled");
      const res = await doiTrangThai(agent, orderId, "Confirmed");
      expect(res.status).toBeGreaterThanOrEqual(400);
    });
  });
});
