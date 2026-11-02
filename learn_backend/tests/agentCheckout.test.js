const request = require("supertest");
const app = require("../src/app");
const Coupon = require("../src/models/Coupon");
const Order = require("../src/models/Order");
const Product = require("../src/models/Product");
const { createProduct, loginAgent, shippingAddress } = require("./helpers");

const addToCart = (agent, product, qty = 1) =>
  agent.post("/api/cart").send({
    productId: product._id.toString(),
    qty,
  });

const createPreview = (agent, overrides = {}) =>
  agent.post("/api/orders/agent/preview").send({
    shippingAddress,
    paymentMethod: "COD",
    ...overrides,
  });

describe("AI Agent checkout safety", () => {
  test("quote requires authentication", async () => {
    const response = await request(app)
      .post("/api/orders/agent/quote")
      .send({});

    expect(response.status).toBe(401);
  });

  test("quote derives prices, coupon discount, and shipping from the live cart", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "agent-quote@example.com",
    });
    const product = await createProduct({ price: 500000, stock: 5 });
    await addToCart(agent, product, 2);
    await Coupon.create({
      code: "SAFE10",
      discountType: "percentage",
      discountValue: 10,
      validFrom: new Date(Date.now() - 60_000),
      validTo: new Date(Date.now() + 86_400_000),
      isActive: true,
    });

    const response = await agent
      .post("/api/orders/agent/quote")
      .send({ couponCode: "SAFE10" });

    expect(response.status).toBe(200);
    expect(response.body.data.subtotal).toBe(1000000);
    expect(response.body.data.discount_amount).toBe(100000);
    expect(response.body.data.shipping_fee).toBe(30000);
    expect(response.body.data.total).toBe(930000);
    expect(response.body.data.coupon.code).toBe("SAFE10");
  });

  test("preview does not create an order or reserve stock", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "agent-preview@example.com",
    });
    const product = await createProduct({ price: 250000, stock: 3 });
    await addToCart(agent, product, 1);

    const response = await createPreview(agent);

    expect(response.status).toBe(201);
    expect(response.body.data.confirmation_token).toMatch(/^[a-f0-9]{64}$/);
    expect(await Order.countDocuments()).toBe(0);
    expect((await Product.findById(product._id)).stock).toBe(3);
  });

  test("confirmation creates exactly one order and is idempotent", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "agent-confirm@example.com",
    });
    const product = await createProduct({ price: 250000, stock: 3 });
    await addToCart(agent, product, 2);
    const preview = await createPreview(agent, { paymentMethod: "ZaloPay" });
    const token = preview.body.data.confirmation_token;

    const first = await agent
      .post("/api/orders/agent/confirm")
      .send({ confirmationToken: token });
    const replay = await agent
      .post("/api/orders/agent/confirm")
      .send({ confirmationToken: token });

    expect(first.status).toBe(201);
    expect(replay.status).toBe(200);
    expect(replay.body.replayed).toBe(true);
    expect(replay.body.data._id).toBe(first.body.data._id);
    expect(await Order.countDocuments()).toBe(1);
    expect((await Product.findById(product._id)).stock).toBe(1);
    expect(first.body.data.paymentStatus).toBe("Unpaid");
  });

  test("confirmation rejects a stale cart and creates no order", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "agent-stale@example.com",
    });
    const product = await createProduct({ price: 250000, stock: 5 });
    await addToCart(agent, product, 1);
    const preview = await createPreview(agent);

    await agent.put("/api/cart").send({
      productId: product._id.toString(),
      qty: 2,
    });
    const response = await agent
      .post("/api/orders/agent/confirm")
      .send({ confirmationToken: preview.body.data.confirmation_token });

    expect(response.status).toBe(400);
    expect(response.body.message).toMatch(/thay đổi/i);
    expect(await Order.countDocuments()).toBe(0);
    expect((await Product.findById(product._id)).stock).toBe(5);
  });

  test("a preview token cannot be consumed by another account", async () => {
    const owner = await loginAgent(request, app, {
      email: "agent-owner@example.com",
    });
    const attacker = await loginAgent(request, app, {
      email: "agent-other@example.com",
    });
    const product = await createProduct({ price: 250000, stock: 3 });
    await addToCart(owner.agent, product, 1);
    const preview = await createPreview(owner.agent);

    const response = await attacker.agent
      .post("/api/orders/agent/confirm")
      .send({ confirmationToken: preview.body.data.confirmation_token });

    expect(response.status).toBe(400);
    expect(await Order.countDocuments()).toBe(0);
  });
});
