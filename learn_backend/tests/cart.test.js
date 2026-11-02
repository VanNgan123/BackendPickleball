const request = require("supertest");
const app = require("../src/app");
const { createProduct, loginAgent } = require("./helpers");

describe("Cart", () => {
  test("requires authentication", async () => {
    const product = await createProduct();

    const response = await request(app).post("/api/cart").send({
      productId: product._id.toString(),
      qty: 1,
    });

    expect(response.status).toBe(401);
  });

  test("adds, updates, and removes cart items", async () => {
    const { agent } = await loginAgent(request, app, {
      email: "cart@example.com",
    });
    const product = await createProduct({ stock: 5 });

    const addResponse = await agent.post("/api/cart").send({
      productId: product._id.toString(),
      qty: 2,
    });

    expect(addResponse.status).toBe(201);
    expect(addResponse.body.data.items[0].qty).toBe(2);

    const updateResponse = await agent.put("/api/cart").send({
      productId: product._id.toString(),
      qty: 3,
    });

    expect(updateResponse.status).toBe(200);
    expect(updateResponse.body.data.items[0].qty).toBe(3);

    const removeResponse = await agent.delete(`/api/cart/${product._id}`);

    expect(removeResponse.status).toBe(200);
    expect(removeResponse.body.data.items).toHaveLength(0);
  });
});
