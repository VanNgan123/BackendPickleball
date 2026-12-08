/**
 * Doi soat ZaloPay moi phut: don dang cho duoc danh dau Paid khi ZaloPay xac nhan
 * thanh cong va so tien khop; khong danh dau khi so tien lech hoac giao dich chua xong.
 * (Khong goi ZaloPay that: checkOrderStatus duoc gia lap.)
 */
const mongoose = require("mongoose");
const Order = require("../src/models/Order");
const PaymentAttempt = require("../src/models/PaymentAttempt");
const ZaloPayService = require("../src/services/ZaloPayService");
const { reconcilePendingZaloPayAttempts } = require("../src/jobs/paymentExpiryJob");
const { createProduct, createUser } = require("./helpers");

const makePendingPayment = async (total, txnRef) => {
  const { user } = await createUser({ email: `${txnRef}@example.com` });
  const product = await createProduct({ price: total, stock: 5 });
  const order = await Order.create({
    userId: user._id,
    items: [{ productId: product._id, qty: 1, price: total }],
    paymentMethod: "ZaloPay",
    paymentStatus: "Unpaid",
    status: "Pending",
    subtotal: total,
    shippingFee: 0,
    total,
    stockReserved: true,
    paymentExpiresAt: new Date(Date.now() + 10 * 60 * 1000),
  });
  const attempt = await PaymentAttempt.create({
    orderId: order._id,
    userId: user._id,
    provider: "ZaloPay",
    txnRef,
    amount: total,
    status: "Pending",
    expiresAt: new Date(Date.now() + 10 * 60 * 1000),
  });
  // Giao dich da tao hon 20 giay truoc
  await PaymentAttempt.collection.updateOne(
    { _id: attempt._id },
    { $set: { createdAt: new Date(Date.now() - 60 * 1000) } }
  );
  return { order, attempt };
};

afterEach(() => jest.restoreAllMocks());

describe("ZaloPay reconciliation cho giao dich dang cho", () => {
  test("danh dau Paid khi ZaloPay xac nhan va so tien khop", async () => {
    const { order, attempt } = await makePendingPayment(250000, "261130_okpaid");
    jest.spyOn(ZaloPayService, "checkOrderStatus").mockResolvedValue({
      return_code: 1, amount: 250000, zp_trans_id: 999, server_time: Date.now(),
    });

    await reconcilePendingZaloPayAttempts();

    expect((await Order.findById(order._id)).paymentStatus).toBe("Paid");
    expect((await PaymentAttempt.findById(attempt._id)).status).toBe("Paid");
  });

  test("khong danh dau khi so tien lech hoac chua thanh toan", async () => {
    const a = await makePendingPayment(300000, "261130_mismatch");
    const b = await makePendingPayment(300000, "261130_notyet");
    jest.spyOn(ZaloPayService, "checkOrderStatus").mockImplementation(async (txnRef) =>
      txnRef === "261130_mismatch"
        ? { return_code: 1, amount: 1000 }
        : { return_code: 3, is_processing: true }
    );

    await reconcilePendingZaloPayAttempts();

    expect((await Order.findById(a.order._id)).paymentStatus).toBe("Unpaid");
    expect((await Order.findById(b.order._id)).paymentStatus).toBe("Unpaid");
    expect(mongoose.connection.readyState).toBe(1);
  });
});
