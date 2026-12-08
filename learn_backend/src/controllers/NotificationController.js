const NotificationService = require("../services/NotificationService");

/**
 * GET /api/notifications
 * Lấy danh sách thông báo của user đang đăng nhập (phân trang)
 */
const getNotifications = async (req, res) => {
  try {
    const limit = Math.min(parseInt(req.query.limit) || 20, 50);
    const page = Math.max(parseInt(req.query.page) || 1, 1);

    // Truyen vai tro hien tai de loc thong bao danh rieng cho admin/staff
    const result = await NotificationService.getUserNotifications(req.user.id, {
      limit,
      page,
      role: req.user.role,
    });

    res.json({ status: "OK", ...result });
  } catch (error) {
    res.status(500).json({ status: "ERR", message: error.message });
  }
};

/**
 * GET /api/notifications/unread-count
 * Đếm số thông báo chưa đọc (dùng cho polling)
 */
const getUnreadCount = async (req, res) => {
  try {
    const count = await NotificationService.getUnreadCount(req.user.id, req.user.role);
    res.json({ status: "OK", count });
  } catch (error) {
    res.status(500).json({ status: "ERR", message: error.message });
  }
};

/**
 * PUT /api/notifications/:id/read
 * Đánh dấu một thông báo đã đọc
 */
const markAsRead = async (req, res) => {
  try {
    const notification = await NotificationService.markAsRead(
      req.params.id,
      req.user.id
    );
    res.json({ status: "OK", data: notification });
  } catch (error) {
    res.status(404).json({ status: "ERR", message: error.message });
  }
};

/**
 * PUT /api/notifications/read-all
 * Đánh dấu tất cả thông báo đã đọc
 */
const markAllAsRead = async (req, res) => {
  try {
    const updatedCount = await NotificationService.markAllAsRead(req.user.id, req.user.role);
    res.json({
      status: "OK",
      message: `Đã đánh dấu đã đọc ${updatedCount} thông báo.`,
      updatedCount,
    });
  } catch (error) {
    res.status(500).json({ status: "ERR", message: error.message });
  }
};

module.exports = {
  getNotifications,
  getUnreadCount,
  markAsRead,
  markAllAsRead,
};
