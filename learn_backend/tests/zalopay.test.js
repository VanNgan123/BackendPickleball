/**
 * ZaloPay: callback (MAC + so tien), redirect checksum, tao link thanh toan va doi soat.
 * Khong goi ZaloPay that: createPaymentOrder / checkOrderStatus duoc gia lap.
 */
const crypto = require("crypto");
const request = require("supertest");
const app = require("../src/app");
const Order = require("../src/models/Order");
const PaymentAttempt = require("../src/models/PaymentAttempt");
const ZaloPayService = require("../src/services/ZaloPayService");
const { reconcilePendingZaloPayAttempts } = require("../src/jobs/paymentExpiryJob");
const { createProduct, loginAgent } = require("./helpers");

const key2 = () => ZaloPayService.getConfig().key2;
const sign = (data) => crypto.createHmac("sha256", key2()).update(data).digest("hex");

const makeOrder = async (userId, total, overrides = {}) => {
  const product = await createProduct({ price: total, stock: 5 });
  return Order.create({
    userId,
    items: [{ productId: product._id, qty: 1, price: total }],
    paymentMethod: "ZaloPay",
    paymentStatus: "Unpaid",
    status: "Pending",
    subtotal: total,
    shippingFee: 0,
    total,
    stockReserved: true,
    paymentExpiresAt: new Date(Date.now() + 10 * 60 * 1000),
    ...overrides,
  });
};

const makeAttempt = (order, txnRef, overrides = {}) =>
  PaymentAttempt.create({
    orderId: order._id,
    userId: order.userId,
    provider: "ZaloPay",
    txnRef,
    amount: order.total,
    status: "Pending",
    expiresAt: new Date(Date.now() + 10 * 60 * 1000),
    ...overrides,
  });

const callback = (payload) => {
  const data = JSON.stringify(payload);
  return request(app).post("/api/payments/zalopay/callback").send({ data, mac: sign(data), type: 1 });
};

afterEach(() => jest.restoreAllMocks());

describe("ZaloPay callback", () => {
  test("MAC hop le + dung so tien -> don Paid, goi lai van tra 1 (idempotent)", async () => {
    const { user } = await loginAgent(request, app, { email: "zp-cb-ok@example.com" });
    const order = await makeOrder(user._id, 120000);
    await makeAttempt(order, "261130_cbok");

    const payload = { app_trans_id: "261130_cbok", amount: 120000, zp_trans_id: 111 };
    const first = await callback(payload);
    const again = await callback(payload);

    expect(first.body.return_code).toBe(1);
    expect(again.body.return_code).toBe(1);
    const saved = await Order.findById(order._id);
    expect(saved.paymentStatus).toBe("Paid");
    expect(saved.status).toBe("Confirmed");
  });

  test("sai MAC hoac sai so tien -> khong danh dau Paid", async () => {
    const { user } = await loginAgent(request, app, { email: "zp-cb-bad@example.com" });
    const order = await makeOrder(user._id, 90000);
    await makeAttempt(order, "261130_cbbad");

    const data = JSON.stringify({ app_trans_id: "261130_cbbad", amount: 90000, zp_trans_id: 1 });
    const badMac = await request(app)
      .post("/api/payments/zalopay/callback")
      .send({ data, mac: "0".repeat(64) });
    const badAmount = await callback({ app_trans_id: "261130_cbbad", amount: 1000, zp_trans_id: 2 });

    expect(badMac.body.return_code).toBe(-1);
    expect(badAmount.body.return_code).toBe(-1);
    expect((await Order.findById(order._id)).paymentStatus).toBe("Unpaid");
  });

  test("tra tien cho don da huy -> ghi nhan giao dich, don van Cancelled", async () => {
    const { user } = await loginAgent(request, app, { email: "zp-cb-cancel@example.com" });
    const order = await makeOrder(user._id, 50000, { status: "Cancelled" });
    const attempt = await makeAttempt(order, "261130_cbcancel", { status: "Expired" });

    const res = await callback({ app_trans_id: "261130_cbcancel", amount: 50000, zp_trans_id: 3 });

    expect(res.body.return_code).toBe(1);
    expect((await Order.findById(order._id)).status).toBe("Cancelled");
    const savedAttempt = await PaymentAttempt.findById(attempt._id);
    expect(savedAttempt.status).toBe("Paid");
    expect(savedAttempt.transactionStatus).toBe("PaidAfterCancel");
  });
});

describe("ZaloPay redirect checksum", () => {
  test("chi chap nhan checksum ky bang key2", () => {
    const query = {
      appid: "2553", apptransid: "261130_x", pmcid: "38", bankcode: "",
      amount: "50000", discountamount: "0", status: "1",
    };
    const input = [query.appid, query.apptransid, query.pmcid, query.bankcode, query.amount, query.discountamount, query.status].join("|");
    expect(ZaloPayService.verifyRedirectChecksum({ ...query, checksum: sign(input) })).toBe(true);
    expect(ZaloPayService.verifyRedirectChecksum({ ...query, status: "1", amount: "1", checksum: sign(input) })).toBe(false);
    expect(ZaloPayService.verifyRedirectChecksum(query)).toBe(false);
  });
});

describe("Tao link thanh toan", () => {
  test("gia han giu don theo link moi, link cu van Pending de doi soat", async () => {
    const { agent, user } = await loginAgent(request, app, { email: "zp-link@example.com" });
    const order = await makeOrder(user._id, 70000, {
      paymentExpiresAt: new Date(Date.now() + 2 * 60 * 1000),
    });
    const oldAttempt = await makeAttempt(order, "261130_oldlink");
    const spy = jest.spyOn(ZaloPayService, "createPaymentOrder").mockResolvedValue({
      return_code: 1, order_url: "https://sb-openapi.zalopay.vn/fake", zp_trans_token: "t",
    });

    const res = await agent
      .post("/api/payments/zalopay/create-payment-url")
      .send({ orderId: order._id.toString() });

    expect(res.status).toBe(200);
    expect(res.body.paymentUrl).toContain("zalopay");
    expect(spy.mock.calls[0][0].expireDurationSeconds).toBe(900);
    const saved = await Order.findById(order._id);
    expect(saved.paymentExpiresAt.getTime()).toBeGreaterThan(Date.now() + 14 * 60 * 1000);
    expect((await PaymentAttempt.findById(oldAttempt._id)).status).toBe("Pending");
  });

  test("tu choi tao link cho don da qua han thanh toan", async () => {
    const { agent, user } = await loginAgent(request, app, { email: "zp-link-exp@example.com" });
    const order = await makeOrder(user._id, 70000, { paymentExpiresAt: new Date(Date.now() - 1000) });
    const spy = jest.spyOn(ZaloPayService, "createPaymentOrder");

    const res = await agent
      .post("/api/payments/zalopay/create-payment-url")
      .send({ orderId: order._id.toString() });

    expect(res.status).toBe(400);
    expect(spy).not.toHaveBeenCalled();
  });
});

describe("Doi soat moi phut", () => {
  const backdate = (attempt) =>
    PaymentAttempt.collection.updateOne(
      { _id: attempt._id },
      { $set: { createdAt: new Date(Date.now() - 60 * 1000) } }
    );

  test("ZaloPay bao that bai -> giao dich Failed, don van cho", async () => {
    const { user } = await loginAgent(request, app, { email: "zp-rec-fail@example.com" });
    const order = await makeOrder(user._id, 40000);
    const attempt = await makeAttempt(order, "261130_recfail");
    await backdate(attempt);
    jest.spyOn(ZaloPayService, "checkOrderStatus").mockResolvedValue({ return_code: 2, sub_return_code: -54 });

    await reconcilePendingZaloPayAttempts();

    expect((await PaymentAttempt.findById(attempt._id)).status).toBe("Failed");
    expect((await Order.findById(order._id)).paymentStatus).toBe("Unpaid");
  });
});
