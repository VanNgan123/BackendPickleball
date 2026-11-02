const request = require("supertest");
const app = require("../src/app");
const Product = require("../src/models/Product");
const {
  createProduct,
  loginAgent,
  shippingAddress,
} = require("./helpers");

const createOrderPayload = (product, overrides = {}) => ({
  items: [
    {
      productId: product._id.toString(),
      qty: overrides.qty || 1,
      price: overrides.price,
    },
  ],
  shippingAddress,
  paymentMethod: overrides.paymentMethod || "COD",
  total: overrides.total,
});

describe("Order", () => {
  test("ignores fake client price and uses database price", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "fake-price@example.com",
    });
    const product = await createProduct({ price: 150000, stock: 3 });

    const response = await agent.post("/api/orders").send(
      createOrderPayload(product, {
        price: 1,
      })
    );

    expect(response.status).toBe(201);
    expect(response.body.data.items[0].price).toBe(150000);
    expect(response.body.data.subtotal).toBe(150000);
  });

  test("ignores fake client total and calculates total server-side", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "fake-total@example.com",
    });
    const product = await createProduct({ price: 100000, stock: 3 });

    const response = await agent.post("/api/orders").send(
      createOrderPayload(product, {
        total: 1,
      })
    );

    expect(response.status).toBe(201);
    expect(response.body.data.total).toBe(130000);
  });

  test("rejects order when stock is insufficient", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "insufficient-stock@example.com",
    });
    const product = await createProduct({ price: 100000, stock: 1 });

    const response = await agent.post("/api/orders").send(
      createOrderPayload(product, {
        qty: 2,
      })
    );

    expect(response.status).toBe(400);
    expect(response.body.status).toBe("ERR");

    const reloadedProduct = await Product.findById(product._id);
    expect(reloadedProduct.stock).toBe(1);
  });

  test("only one of two concurrent requests can buy the final stock item", async () => {
    const buyerA = await loginAgent(request, app, {
      email: "last-stock-a@example.com",
    });
    const buyerB = await loginAgent(request, app, {
      email: "last-stock-b@example.com",
    });
    const product = await createProduct({ price: 100000, stock: 1 });

    const payload = createOrderPayload(product);
    const responses = await Promise.all([
      buyerA.agent.post("/api/orders").send(payload),
      buyerB.agent.post("/api/orders").send(payload),
    ]);

    const statuses = responses.map((response) => response.status).sort();
    expect(statuses).toEqual([201, 400]);

    const reloadedProduct = await Product.findById(product._id);
    expect(reloadedProduct.stock).toBe(0);
  });

  test("cancel restores reserved stock", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "cancel-stock@example.com",
    });
    const product = await createProduct({ price: 100000, stock: 2 });

    const createResponse = await agent
      .post("/api/orders")
      .send(createOrderPayload(product));

    expect(createResponse.status).toBe(201);

    let reloadedProduct = await Product.findById(product._id);
    expect(reloadedProduct.stock).toBe(1);

    const cancelResponse = await agent.put(
      `/api/orders/my-orders/${createResponse.body.data._id}/cancel`
    );

    expect(cancelResponse.status).toBe(200);
    expect(cancelResponse.body.data.status).toBe("Cancelled");

    reloadedProduct = await Product.findById(product._id);
    expect(reloadedProduct.stock).toBe(2);
  });

  test("staff can mark an order payment as paid and paidAt is recorded", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "admin-payment@example.com",
      role: "admin",
    });
    const product = await createProduct({ price: 100000, stock: 2 });

    const createResponse = await agent
      .post("/api/orders")
      .send(createOrderPayload(product));

    expect(createResponse.status).toBe(201);

    const updateResponse = await agent
      .put(`/api/orders/${createResponse.body.data._id}`)
      .send({ paymentStatus: "Paid" });

    expect(updateResponse.status).toBe(200);
    expect(updateResponse.body.data.paymentStatus).toBe("Paid");
    expect(updateResponse.body.data.paidAt).toBeTruthy();
  });

  test("staff can return a payment to unpaid and paidAt is cleared", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "admin-unpaid@example.com",
      role: "admin",
    });
    const product = await createProduct({ price: 100000, stock: 2 });

    const createResponse = await agent
      .post("/api/orders")
      .send(createOrderPayload(product));

    await agent
      .put(`/api/orders/${createResponse.body.data._id}`)
      .send({ paymentStatus: "Paid" });

    const updateResponse = await agent
      .put(`/api/orders/${createResponse.body.data._id}`)
      .send({ paymentStatus: "Unpaid" });

    expect(updateResponse.status).toBe(200);
    expect(updateResponse.body.data.paymentStatus).toBe("Unpaid");
    expect(updateResponse.body.data.paidAt).toBeNull();
  });
});
