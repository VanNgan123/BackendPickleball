const request = require("supertest");
const app = require("../src/app");
const Notification = require("../src/models/Notification");
const { loginAgent } = require("./helpers");

/**
 * Thong bao `new_order` chi danh cho admin/staff.
 *
 * Chung duoc gan cung userId luc TAO DON theo vai tro khi do. Neu tai khoan sau
 * nay bi ha xuong customer, thong bao cu van nam trong hop thu cua ho, nen phai
 * loc theo vai tro NGAY LUC DOC chu khong chi theo userId.
 */
describe("Notifications - lọc theo vai trò", () => {
  const seed = async (userId) => {
    await Notification.create([
      {
        userId,
        type: "new_order",
        title: "🛒 Đơn hàng mới!",
        message: "Vừa có đơn hàng #ABC123 cần xử lý.",
      },
      {
        userId,
        type: "order_status",
        title: "🎉 Đơn hàng đã được xác nhận!",
        message: "Đơn hàng #ABC123 của bạn đã được xác nhận.",
      },
    ]);
  };

  test("customer KHÔNG thấy thông báo new_order còn sót lại", async () => {
    const { agent, user } = await loginAgent(request, app, {
      email: "notif-customer@example.com",
      role: "customer",
    });
    await seed(user._id);

    const res = await agent.get("/api/notifications");

    expect(res.status).toBe(200);
    const types = res.body.notifications.map((n) => n.type);
    expect(types).not.toContain("new_order");
    expect(types).toContain("order_status");
    expect(res.body.total).toBe(1);
  });

  test("staff VẪN thấy thông báo new_order", async () => {
    const { agent, user } = await loginAgent(request, app, {
      email: "notif-staff@example.com",
      role: "staff",
    });
    await seed(user._id);

    const res = await agent.get("/api/notifications");

    expect(res.status).toBe(200);
    const types = res.body.notifications.map((n) => n.type);
    expect(types).toContain("new_order");
    expect(res.body.total).toBe(2);
  });

  test("admin VẪN thấy thông báo new_order", async () => {
    const { agent, user } = await loginAgent(request, app, {
      email: "notif-admin@example.com",
      role: "admin",
    });
    await seed(user._id);

    const res = await agent.get("/api/notifications");

    expect(res.body.notifications.map((n) => n.type)).toContain("new_order");
  });

  test("số chưa đọc của customer không tính new_order", async () => {
    const { agent, user } = await loginAgent(request, app, {
      email: "notif-count-customer@example.com",
      role: "customer",
    });
    await seed(user._id);

    const res = await agent.get("/api/notifications/unread-count");

    expect(res.status).toBe(200);
    expect(res.body.count).toBe(1); // chi order_status
  });

  test("số chưa đọc của staff tính cả new_order", async () => {
    const { agent, user } = await loginAgent(request, app, {
      email: "notif-count-staff@example.com",
      role: "staff",
    });
    await seed(user._id);

    const res = await agent.get("/api/notifications/unread-count");

    expect(res.body.count).toBe(2);
  });

  test("đánh dấu đã đọc tất cả không đụng tới new_order của customer", async () => {
    const { agent, user } = await loginAgent(request, app, {
      email: "notif-readall@example.com",
      role: "customer",
    });
    await seed(user._id);

    const res = await agent.put("/api/notifications/read-all");

    expect(res.status).toBe(200);
    expect(res.body.updatedCount).toBe(1);
    // new_order van chua doc, de khi duoc thang lai staff thi con nguyen
    const stillUnread = await Notification.countDocuments({
      userId: user._id,
      type: "new_order",
      isRead: false,
    });
    expect(stillUnread).toBe(1);
  });

  test("mỗi người chỉ thấy thông báo của chính mình", async () => {
    const a = await loginAgent(request, app, {
      email: "notif-a@example.com",
      role: "customer",
    });
    const b = await loginAgent(request, app, {
      email: "notif-b@example.com",
      role: "customer",
    });
    await Notification.create({
      userId: b.user._id,
      type: "order_status",
      title: "Đơn của B",
      message: "Chỉ B được thấy.",
    });

    const res = await a.agent.get("/api/notifications");

    expect(res.body.total).toBe(0);
  });
});
