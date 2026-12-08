const request = require("supertest");
const app = require("../src/app");
const { createProduct, loginAgent } = require("./helpers");

/**
 * Size san pham: ton kho DUNG CHUNG cho moi size, size chi la lua chon bat buoc
 * voi san pham co mang `sizes` khong rong.
 */
describe("Product sizes", () => {
  describe("giỏ hàng", () => {
    test("sản phẩm không có size vẫn thêm được như cũ", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-none@example.com" });
      const product = await createProduct({ stock: 5 });

      const response = await agent.post("/api/cart").send({
        productId: product._id.toString(),
        qty: 1,
      });

      expect(response.status).toBe(201);
      expect(response.body.data.items[0].size).toBe("");
    });

    test("sản phẩm có size mà thiếu size thì bị từ chối", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-missing@example.com" });
      const product = await createProduct({ stock: 5, sizes: ["40", "41", "42"] });

      const response = await agent.post("/api/cart").send({
        productId: product._id.toString(),
        qty: 1,
      });

      expect(response.status).toBe(400);
      expect(response.body.message).toMatch(/chọn size/i);
      // Thong bao phai liet ke size co san de khach biet chon gi
      expect(response.body.message).toContain("40");
    });

    test("size không nằm trong danh sách thì bị từ chối", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-bad@example.com" });
      const product = await createProduct({ stock: 5, sizes: ["40", "41"] });

      const response = await agent.post("/api/cart").send({
        productId: product._id.toString(),
        qty: 1,
        size: "99",
      });

      expect(response.status).toBe(400);
      expect(response.body.message).toMatch(/không có cho/i);
    });

    test("cùng sản phẩm khác size là hai dòng riêng", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-two@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["40", "42"] });
      const productId = product._id.toString();

      await agent.post("/api/cart").send({ productId, qty: 1, size: "40" });
      const second = await agent.post("/api/cart").send({ productId, qty: 2, size: "42" });

      expect(second.status).toBe(201);
      expect(second.body.data.items).toHaveLength(2);
      const sizes = second.body.data.items.map((item) => item.size).sort();
      expect(sizes).toEqual(["40", "42"]);
    });

    test("thêm lại đúng size thì cộng dồn số lượng, không tạo dòng mới", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-merge@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["40"] });
      const productId = product._id.toString();

      await agent.post("/api/cart").send({ productId, qty: 1, size: "40" });
      const again = await agent.post("/api/cart").send({ productId, qty: 2, size: "40" });

      expect(again.body.data.items).toHaveLength(1);
      expect(again.body.data.items[0].qty).toBe(3);
    });

    test("cập nhật số lượng chỉ ảnh hưởng đúng dòng size đó", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-update@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["40", "42"] });
      const productId = product._id.toString();

      await agent.post("/api/cart").send({ productId, qty: 1, size: "40" });
      await agent.post("/api/cart").send({ productId, qty: 1, size: "42" });

      const updated = await agent.put("/api/cart").send({ productId, qty: 5, size: "42" });

      expect(updated.status).toBe(200);
      const bySize = Object.fromEntries(
        updated.body.data.items.map((item) => [item.size, item.qty])
      );
      expect(bySize["42"]).toBe(5);
      expect(bySize["40"]).toBe(1);
    });

    test("xóa theo size chỉ xóa dòng đó, các size khác giữ nguyên", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-remove@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["40", "42"] });
      const productId = product._id.toString();

      await agent.post("/api/cart").send({ productId, qty: 1, size: "40" });
      await agent.post("/api/cart").send({ productId, qty: 1, size: "42" });

      const removed = await agent.delete(`/api/cart/${productId}?size=40`);

      expect(removed.status).toBe(200);
      expect(removed.body.data.items).toHaveLength(1);
      expect(removed.body.data.items[0].size).toBe("42");
    });

    test("xóa không kèm size thì xóa mọi size của sản phẩm", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-removeall@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["40", "42"] });
      const productId = product._id.toString();

      await agent.post("/api/cart").send({ productId, qty: 1, size: "40" });
      await agent.post("/api/cart").send({ productId, qty: 1, size: "42" });

      const removed = await agent.delete(`/api/cart/${productId}`);

      expect(removed.status).toBe(200);
      expect(removed.body.data.items).toHaveLength(0);
    });
  });

  describe("đơn hàng", () => {
    test("đơn giữ lại size khách đã chọn", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-order@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["41"] });

      const response = await agent.post("/api/orders").send({
        items: [{ productId: product._id.toString(), qty: 1, size: "41" }],
        shippingAddress: {
          fullName: "Nguyen Van A",
          phone: "0912345678",
          address: "1 Bach Dang",
          city: "Da Nang",
          district: "Hai Chau",
          ward: "Thanh Binh",
        },
        paymentMethod: "COD",
      });

      expect(response.status).toBe(201);
      expect(response.body.data.items[0].size).toBe("41");
    });

    test("đặt đơn thiếu size cho sản phẩm có size thì bị từ chối", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-order-bad@example.com" });
      const product = await createProduct({ stock: 10, sizes: ["41"] });

      const response = await agent.post("/api/orders").send({
        items: [{ productId: product._id.toString(), qty: 1 }],
        shippingAddress: {
          fullName: "Nguyen Van A",
          phone: "0912345678",
          address: "1 Bach Dang",
          city: "Da Nang",
          district: "Hai Chau",
          ward: "Thanh Binh",
        },
        paymentMethod: "COD",
      });

      expect(response.status).toBeGreaterThanOrEqual(400);
      expect(String(response.body.message)).toMatch(/chọn size/i);
    });

    test("hai size khác nhau không bị coi là đơn trùng lặp", async () => {
      const { agent } = await loginAgent(request, app, { email: "size-dup@example.com" });
      const product = await createProduct({ stock: 20, sizes: ["40", "42"] });
      const shippingAddress = {
        fullName: "Nguyen Van A",
        phone: "0912345678",
        address: "1 Bach Dang",
        city: "Da Nang",
        district: "Hai Chau",
        ward: "Thanh Binh",
      };

      const first = await agent.post("/api/orders").send({
        items: [{ productId: product._id.toString(), qty: 1, size: "40" }],
        shippingAddress,
        paymentMethod: "COD",
      });
      const second = await agent.post("/api/orders").send({
        items: [{ productId: product._id.toString(), qty: 1, size: "42" }],
        shippingAddress,
        paymentMethod: "COD",
      });

      expect(first.status).toBe(201);
      expect(second.status).toBe(201);
      // Phai la HAI don khac nhau, khong phai don cu tra ve lai
      expect(second.body.data._id).not.toBe(first.body.data._id);
      expect(second.body.data.items[0].size).toBe("42");
    });
  });
});
