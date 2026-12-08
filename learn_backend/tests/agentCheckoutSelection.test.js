/**
 * Dat hang qua AI Agent:
 *  - Dong gio hang cu thieu size (san pham bat buoc chon size) phai bi chan.
 *  - "Mua ngay": chi dat dung dong (san pham + size) da chon, cac mon khac van o trong gio.
 */
const request = require("supertest");
const app = require("../src/app");
const Cart = require("../src/models/Cart");
const Order = require("../src/models/Order");
const { createProduct, loginAgent, shippingAddress } = require("./helpers");

const preview = (agent, extra = {}) =>
  agent.post("/api/orders/agent/preview").send({
    shippingAddress,
    paymentMethod: "COD",
    ...extra,
  });

describe("Agent checkout: size cua dong gio hang va Mua ngay", () => {
  test("chan dong gio hang cu khong co size cua san pham bat buoc chon size", async () => {
    const { agent, user } = await loginAgent(request, app, { email: "legacy-size@example.com" });
    const shoe = await createProduct({ name: "Giay Legacy", stock: 5, sizes: ["40", "41"] });
    // Mo phong dong gio duoc them truoc khi san pham co danh sach size
    await Cart.create({ userId: user._id, items: [{ productId: shoe._id, qty: 1 }] });

    const res = await preview(agent);
    expect(res.status).toBe(400);
    expect(res.body.message).toMatch(/chưa có size hợp lệ/);

    const fromCart = await agent.post("/api/orders/from-cart").send({ shippingAddress, paymentMethod: "COD" });
    expect(fromCart.status).toBeGreaterThanOrEqual(400);
    expect(await Order.countDocuments()).toBe(0);
  });

  test("Mua ngay chi dat dung san pham va size da chon, giu cac mon khac trong gio", async () => {
    const { agent, user } = await loginAgent(request, app, { email: "buy-now@example.com" });
    const paddle = await createProduct({ name: "Vot Co San", price: 1500000, stock: 5 });
    const shoe = await createProduct({ name: "Giay Moi", price: 1950000, stock: 5, sizes: ["40", "41"] });
    await agent.post("/api/cart").send({ productId: paddle._id.toString(), qty: 1 });
    await agent.post("/api/cart").send({ productId: shoe._id.toString(), qty: 1, size: "41" });

    const res = await preview(agent, { items: [{ productId: shoe._id.toString(), size: "41" }] });
    expect(res.status).toBe(201);
    expect(res.body.data.scope).toBe("selected");
    expect(res.body.data.items).toHaveLength(1);
    expect(res.body.data.items[0].size).toBe("41");
    expect(res.body.data.subtotal).toBe(1950000);

    const confirm = await agent
      .post("/api/orders/agent/confirm")
      .send({ confirmationToken: res.body.data.confirmation_token });
    expect(confirm.status).toBe(201);
    const order = await Order.findById(confirm.body.data._id);
    expect(order.items).toHaveLength(1);
    expect(order.items[0].size).toBe("41");
    expect(order.subtotal).toBe(1950000);

    const cart = await Cart.findOne({ userId: user._id });
    expect(cart.items).toHaveLength(1);
    expect(cart.items[0].productId.toString()).toBe(paddle._id.toString());
  });

  test("tu choi khi dong da chon khong co trong gio", async () => {
    const { agent } = await loginAgent(request, app, { email: "buy-now-missing@example.com" });
    const shoe = await createProduct({ stock: 5, sizes: ["40", "41"] });
    await agent.post("/api/cart").send({ productId: shoe._id.toString(), qty: 1, size: "40" });

    const res = await preview(agent, { items: [{ productId: shoe._id.toString(), size: "41" }] });
    expect(res.status).toBe(400);
    expect(await Order.countDocuments()).toBe(0);
  });
});
