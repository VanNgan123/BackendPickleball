const Notification = require("../models/Notification");
const User = require("../models/User");
const logger = require("../config/logger");

/**
 * Nhãn trạng thái đơn hàng bằng tiếng Việt
 */
const STATUS_LABELS = {
  Pending: "Chờ xác nhận",
  Confirmed: "Đã xác nhận",
  Shipping: "Đang giao hàng",
  Completed: "Hoàn thành",
  Cancelled: "Đã hủy",
};

/**
 * Tạo một notification mới
 */
const createNotification = async (data) => {
  try {
    const notification = await Notification.create(data);
    return notification;
  } catch (err) {
    logger.error({ err }, "Failed to create notification");
  }
};

/**
 * Tạo thông báo cho User khi đơn hàng thay đổi trạng thái
 */
const createOrderStatusNotification = async (order, newStatus) => {
  try {
    const statusLabel = STATUS_LABELS[newStatus] || newStatus;

    let title = "";
    let message = "";

    switch (newStatus) {
      case "Confirmed":
        title = "🎉 Đơn hàng đã được xác nhận!";
        message = `Đơn hàng #${order._id.toString().slice(-6).toUpperCase()} của bạn đã được xác nhận và đang được chuẩn bị.`;
        break;
      case "Shipping":
        title = "🚚 Đơn hàng đang trên đường giao!";
        message = `Đơn hàng #${order._id.toString().slice(-6).toUpperCase()} đang được vận chuyển đến địa chỉ của bạn.`;
        break;
      case "Completed":
        title = "✅ Giao hàng thành công!";
        message = `Đơn hàng #${order._id.toString().slice(-6).toUpperCase()} đã được giao thành công. Cảm ơn bạn đã mua sắm!`;
        break;
      case "Cancelled":
        title = "❌ Đơn hàng đã bị hủy";
        message = `Đơn hàng #${order._id.toString().slice(-6).toUpperCase()} của bạn đã bị hủy.`;
        break;
      default:
        title = `Đơn hàng chuyển sang: ${statusLabel}`;
        message = `Đơn hàng #${order._id.toString().slice(-6).toUpperCase()} của bạn hiện đang ở trạng thái: ${statusLabel}.`;
    }

    await createNotification({
      userId: order.userId,
      type: "order_status",
      title,
      message,
      orderId: order._id,
      metadata: { newStatus, oldStatus: order.status },
    });
  } catch (err) {
    logger.error({ err, orderId: order._id }, "Failed to create order status notification");
  }
};

/**
 * Tạo thông báo cho tất cả Admin/Manager khi có đơn hàng mới
 */
const createNewOrderNotification = async (order) => {
  try {
    const staffUsers = await User.find({
      role: { $in: ["admin", "staff"] },
      isActive: true,
    }).select("_id");

    if (!staffUsers.length) return;

    const shortId = order._id.toString().slice(-6).toUpperCase();
    const totalFormatted = order.total.toLocaleString("vi-VN") + "đ";

    const notifications = staffUsers.map((staff) => ({
      userId: staff._id,
      type: "new_order",
      title: "🛒 Đơn hàng mới!",
      message: `Vừa có đơn hàng #${shortId} với tổng giá trị ${totalFormatted} cần xử lý.`,
      orderId: order._id,
      metadata: { total: order.total, paymentMethod: order.paymentMethod },
    }));

    await Notification.insertMany(notifications);
  } catch (err) {
    logger.error({ err, orderId: order._id }, "Failed to create new order notifications");
  }
};

/** Loai thong bao chi danh cho nguoi van hanh (admin/staff). */
const STAFF_ONLY_TYPES = ["new_order"];
const STAFF_ROLES = ["admin", "staff"];

/**
 * Dieu kien loc thong bao cua mot user.
 *
 * Thong báo `new_order` duoc gan cung userId luc TAO DON theo vai tro khi do.
 * Neu sau nay tai khoan bi ha xuong `customer`, cac thong bao cu van nam lai
 * trong hop thu cua ho. Vi vay phai kiem tra vai tro NGAY LUC DOC, khong the
 * chi tin userId. Cach nay tu dung cho ca du lieu cu lan moi lan doi vai tro.
 */
const notificationFilter = (userId, role) => {
  const filter = { userId };
  if (!STAFF_ROLES.includes(role)) {
    filter.type = { $nin: STAFF_ONLY_TYPES };
  }
  return filter;
};

/**
 * Lấy danh sách thông báo của user (phân trang)
 * @param {string} userId
 * @param {Object} options
 * @param {string} [options.role] - Vai tro hien tai; thieu thi coi nhu customer
 */
const getUserNotifications = async (
  userId,
  { limit = 20, page = 1, role } = {}
) => {
  const skip = (page - 1) * limit;
  const filter = notificationFilter(userId, role);
  const [notifications, total] = await Promise.all([
    Notification.find(filter)
      .sort({ createdAt: -1 })
      .skip(skip)
      .limit(limit)
      .lean(),
    Notification.countDocuments(filter),
  ]);

  return {
    notifications,
    total,
    page,
    totalPages: Math.ceil(total / limit),
  };
};

/**
 * Đánh dấu một thông báo đã đọc (kiểm tra ownership)
 */
const markAsRead = async (notificationId, userId) => {
  const notification = await Notification.findOneAndUpdate(
    { _id: notificationId, userId },
    { isRead: true },
    { new: true }
  );
  if (!notification) {
    throw new Error("Không tìm thấy thông báo hoặc bạn không có quyền.");
  }
  return notification;
};

/**
 * Đánh dấu tất cả thông báo của user là đã đọc
 */
const markAllAsRead = async (userId, role) => {
  const result = await Notification.updateMany(
    { ...notificationFilter(userId, role), isRead: false },
    { isRead: true }
  );
  return result.modifiedCount;
};

/**
 * Đếm số thông báo chưa đọc của user (cùng quy tắc lọc theo vai trò)
 */
const getUnreadCount = async (userId, role) => {
  return Notification.countDocuments({
    ...notificationFilter(userId, role),
    isRead: false,
  });
};

module.exports = {
  createNotification,
  createOrderStatusNotification,
  createNewOrderNotification,
  getUserNotifications,
  markAsRead,
  markAllAsRead,
  getUnreadCount,
};
