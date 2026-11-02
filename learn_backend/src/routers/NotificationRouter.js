const express = require("express");
const router = express.Router();
const NotificationController = require("../controllers/NotificationController");
const { authMiddleware } = require("../middleware/authMiddleware");

// Tất cả routes đều yêu cầu xác thực
router.get("/unread-count", authMiddleware, NotificationController.getUnreadCount);
router.get("/", authMiddleware, NotificationController.getNotifications);
router.put("/read-all", authMiddleware, NotificationController.markAllAsRead);
router.put("/:id/read", authMiddleware, NotificationController.markAsRead);

module.exports = router;
