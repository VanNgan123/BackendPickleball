const request = require("supertest");
const app = require("../src/app");
const { createProduct } = require("./helpers");

describe("Product search", () => {
  beforeEach(async () => {
    await createProduct({
      name: "Vợt Pickleball Joola Hyperion Pro IV",
      brand: "JOOLA",
      description: "Vợt thi đấu chính hãng",
    });
    await createProduct({
      name: "Vợt Pickleball Kamito Alpha X",
      brand: "Kamito",
      description: "Vợt pickleball cho người mới",
    });
    await createProduct({
      name: "Balo Pickleball Joola Tour Elite",
      brand: "JOOLA",
      description: "Balo có ngăn đựng vợt chuyên dụng",
    });
  });

  test("matches all words even when they are not adjacent", async () => {
    const response = await request(app)
      .get("/api/products/search")
      .query({ search: "hyperion joola" });

    expect(response.status).toBe(200);
    expect(response.body.data).toHaveLength(1);
    expect(response.body.data[0].brand).toBe("JOOLA");
  });

  test("treats regex characters as literal search text", async () => {
    const response = await request(app)
      .get("/api/products/search")
      .query({ search: "[joola" });

    expect(response.status).toBe(200);
    expect(response.body.data).toHaveLength(0);
  });

  test("supports relaxed any-word matching for suggestions", async () => {
    const response = await request(app)
      .get("/api/products/search")
      .query({ search: "vợt spick", searchMode: "any" });

    expect(response.status).toBe(200);
    expect(response.body.data).toHaveLength(3);
  });

  test("catalog scope does not mistake an accessory description for a paddle", async () => {
    const response = await request(app)
      .get("/api/products/search")
      .query({ search: "vợt joola", searchScope: "catalog" });

    expect(response.status).toBe(200);
    expect(response.body.data).toHaveLength(1);
    expect(response.body.data[0].name).toContain("Vợt Pickleball Joola");
  });

  test("limit zero returns the complete product catalog", async () => {
    const response = await request(app)
      .get("/api/products")
      .query({ page: 1, limit: 0 });

    expect(response.status).toBe(200);
    expect(response.body.data).toHaveLength(3);
    expect(response.body.pagination).toMatchObject({ total: 3, page: 1, pages: 1 });
  });
});
