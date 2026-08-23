const jwt = require("jsonwebtoken");
const dotenv = require("dotenv");
const User = require("../models/User");
dotenv.config();

const authMiddleware = async (req, res, next) => {
  try {
    let token;
    if (
      req.headers.authorization &&
      req.headers.authorization.startsWith("Bearer")
    ) {
      token = req.headers.authorization.split(" ")[1];
    }

    if (!token) {
      return res.status(401).json({
        status: "ERR",
        message: "Không xác thực, không có token",
      });
    }

    try {
      const decoded = jwt.verify(token, process.env.ACCESS_TOKEN);
      const user = await User.findById(decoded.payload.id).select("-password");
      if (!user) {
        return res.status(401).json({
          status: "ERR",
          message: "Người dùng không tồn tại",
        });
      }
      if (!user.isActive) {
        return res.status(403).json({
          status: "ERR",
          message: "Tài khoản đã bị vô hiệu hóa",
        });
      }
      req.user = user;
      next();
    } catch (error) {
      return res.status(401).json({
        status: "ERR",
        message: "Token không hợp lệ hoặc hết hạn",
      });
    }
  } catch (error) {
    return res.status(500).json({
      status: "ERR",
      message: "Lỗi server trong quá trình xác thực",
    });
  }
};

/**
 * Middleware phân quyền dựa trên danh sách roles được phép
 * @param {...string} allowedRoles - Các vai trò có quyền truy cập
 */
const requireRole = (...allowedRoles) => {
  return (req, res, next) => {
    if (req.user && allowedRoles.includes(req.user.role)) {
      next();
    } else {
      res.status(403).json({
        status: "ERR",
        message: `Truy cập bị từ chối. Yêu cầu quyền: ${allowedRoles.join(", ")}`,
      });
    }
  };
};

// Phân quyền cụ thể
const AdminOnly = requireRole("admin"); // Chỉ dành cho Admin (Superadmin)
const AdminOrManager = requireRole("admin", "manager"); // Admin và Manager
const Staff = requireRole("admin", "manager", "support"); // Tất cả nhân viên quản trị / hỗ trợ
const Admin = AdminOrManager; // Alias tương thích ngược

module.exports = {
  authMiddleware,
  requireRole,
  AdminOnly,
  AdminOrManager,
  Staff,
  Admin,
};