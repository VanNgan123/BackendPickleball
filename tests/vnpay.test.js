const request = require("supertest");
const app = require("../src/app");
const Order = require("../src/models/Order");
const {
  createProduct,
  loginAgent,
  shippingAddress,
  signVNPayQuery,
} = require("./helpers");

const createVNPayOrder = async (agent, productOverrides = {}) => {
  const product = await createProduct({
    price: 100000,
    stock: 5,
    ...productOverrides,
  });

  const response = await agent.post("/api/orders").send({
    items: [{ productId: product._id.toString(), qty: 1 }],
    shippingAddress,
    paymentMethod: "VNPay",
  });

  expect(response.status).toBe(201);
  return response.body.data;
};

const createVNPayAttempt = async (agent, order) => {
  const response = await agent
    .post("/api/payments/vnpay/create-payment-url")
    .send({ orderId: order._id });

  expect(response.status).toBe(200);
  expect(response.body.paymentUrl).toBeTruthy();

  const url = new URL(response.body.paymentUrl);

  return {
    paymentUrl: response.body.paymentUrl,
    txnRef: url.searchParams.get("vnp_TxnRef"),
  };
};

const ipnParamsFor = (order, overrides = {}) => {
  const { txnRef, ...vnpOverrides } = overrides;

  return {
    vnp_Amount: String(order.total * 100),
    vnp_BankCode: "NCB",
    vnp_CardType: "ATM",
    vnp_OrderInfo: `Thanh toan don hang ${order._id}`,
    vnp_PayDate: "20260618120000",
    vnp_ResponseCode: "00",
    vnp_TmnCode: process.env.VNPAY_TMN_CODE,
    vnp_TransactionNo: "123456",
    vnp_TransactionStatus: "00",
    vnp_TxnRef: txnRef || order._id.toString(),
    ...vnpOverrides,
  };
};

describe("VNPay", () => {
  test("rejects invalid signature", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "vnpay-invalid-signature@example.com",
    });
    const order = await createVNPayOrder(agent);
    const attempt = await createVNPayAttempt(agent, order);

    const response = await request(app).get("/api/payments/vnpay/ipn").query({
      ...ipnParamsFor(order, { txnRef: attempt.txnRef }),
      vnp_SecureHash: "invalid",
    });

    expect(response.status).toBe(200);
    expect(response.body.RspCode).toBe("97");
  });

  test("rejects invalid amount", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "vnpay-invalid-amount@example.com",
    });
    const order = await createVNPayOrder(agent);
    const attempt = await createVNPayAttempt(agent, order);

    const signedQuery = signVNPayQuery(
      ipnParamsFor(order, {
        txnRef: attempt.txnRef,
        vnp_Amount: String((order.total + 1000) * 100),
      })
    );

    const response = await request(app)
      .get("/api/payments/vnpay/ipn")
      .query(signedQuery);

    expect(response.status).toBe(200);
    expect(response.body.RspCode).toBe("04");
  });

  test("handles duplicate IPN idempotently", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "vnpay-duplicate-ipn@example.com",
    });
    const order = await createVNPayOrder(agent);
    const attempt = await createVNPayAttempt(agent, order);
    const signedQuery = signVNPayQuery(
      ipnParamsFor(order, { txnRef: attempt.txnRef })
    );

    const firstResponse = await request(app)
      .get("/api/payments/vnpay/ipn")
      .query(signedQuery);
    const secondResponse = await request(app)
      .get("/api/payments/vnpay/ipn")
      .query(signedQuery);

    expect(firstResponse.body.RspCode).toBe("00");
    expect(secondResponse.body.RspCode).toBe("02");

    const paidOrder = await Order.findById(order._id);
    expect(paidOrder.paymentStatus).toBe("Paid");
    expect(paidOrder.status).toBe("Confirmed");
  });

  test("allows payment URL retry for an unpaid VNPay order", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "vnpay-retry@example.com",
    });
    const order = await createVNPayOrder(agent);

    const firstResponse = await agent
      .post("/api/payments/vnpay/create-payment-url")
      .send({ orderId: order._id });
    const secondResponse = await agent
      .post("/api/payments/vnpay/create-payment-url")
      .send({ orderId: order._id });

    expect(firstResponse.status).toBe(200);
    expect(secondResponse.status).toBe(200);
    expect(firstResponse.body.paymentUrl).toContain("vnp_TxnRef=");
    expect(secondResponse.body.paymentUrl).toContain("vnp_TxnRef=");

    const unpaidOrder = await Order.findById(order._id);
    expect(unpaidOrder.paymentStatus).toBe("Unpaid");
    expect(unpaidOrder.status).toBe("Pending");
  });
});
