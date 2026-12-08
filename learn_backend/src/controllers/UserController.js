const UserService = require("../services/UserServices");
const { getImageUrl } = require("../middleware/uploadMiddleware");

const isProduction = process.env.NODE_ENV === "production";
const isMobileClient = (req) => req.get("x-client-platform") === "mobile";

const refreshCookieOptions = {
  httpOnly: true,
  secure: isProduction,
  sameSite: isProduction ? "none" : "lax",
  maxAge: 7 * 24 * 60 * 60 * 1000,
  path: "/api/users",
};

/**
 * Đăng ký user mới
 */
const createUser = async (req, res) => {
  try {
    const { name, email, password, phone } = req.body;
    const response = await UserService.createUser(name, email, password, phone);
    return res.status(201).json(response);
  } catch (error) {
    return res.status(400).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

/**
 * Đăng nhập
 */
const loginUser = async (req, res) => {
  try {
    const { email, password } = req.body;
    const response = await UserService.loginUser(email, password, {
      userAgent: req.get("user-agent"),
      ipAddress: req.ip,
    });

    res.cookie("refreshToken", response.refreshToken, refreshCookieOptions);

    return res.status(200).json({
      status: response.status,
      message: response.message,
      accessToken: response.accessToken,
      ...(isMobileClient(req) ? { refreshToken: response.refreshToken } : {}),
      user: response.user,
    });
  } catch (error) {
    return res.status(401).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

/**
 * Refresh access token
 */
const refreshToken = async (req, res) => {
  try {
    const token = req.cookies.refreshToken || req.body?.refreshToken;
    const response = await UserService.refreshAccessToken(token, {
      userAgent: req.get("user-agent"),
      ipAddress: req.ip,
    });

    res.cookie("refreshToken", response.refreshToken, refreshCookieOptions);

    return res.status(200).json({
      status: "OK",
      accessToken: response.accessToken,
      ...(isMobileClient(req) ? { refreshToken: response.refreshToken } : {}),
    });
  } catch (error) {
    return res.status(401).json({
      status: "ERR",
      message: error.message || "Token refresh failed",
    });
  }
};

/**
 * Lấy profile user hiện tại
 */
const getProfile = async (req, res) => {
  try {
    const user = await UserService.getUserById(req.user.id);
    res.json({
      status: "OK",
      data: user,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Upload / cập nhật avatar
 */
const updateAvatar = async (req, res) => {
  try {
    if (!req.file) {
      return res.status(400).json({
        status: "ERR",
        message: "Vui lòng chọn file ảnh để upload",
      });
    }

    const avatarUrl = getImageUrl(req.file);
    const user = await UserService.updateAvatar(req.user.id, avatarUrl);

    res.json({
      status: "OK",
      message: "Cập nhật avatar thành công",
      data: user,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Cập nhật thông tin profile
 */
const updateProfile = async (req, res) => {
  try {
    const user = await UserService.updateProfile(req.user.id, req.body);
    res.json({
      status: "OK",
      message: "Cập nhật profile thành công",
      data: user,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Đổi mật khẩu
 */
const changePassword = async (req, res) => {
  try {
    const { oldPassword, newPassword } = req.body;
    const response = await UserService.changePassword(req.user.id, oldPassword, newPassword);
    return res.status(200).json({
      status: "OK",
      ...response,
    });
  } catch (error) {
    return res.status(400).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

/**
 * Lấy tất cả user (Admin)
 */
const getAllUsers = async (req, res) => {
  try {
    const users = await UserService.getAllUsers();
    return res.status(200).json({
      status: "OK",
      data: users,
    });
  } catch (error) {
    return res.status(400).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

/**
 * Toggle active status (Admin)
 */
const toggleUserActive = async (req, res) => {
  try {
    const user = await UserService.toggleUserActive(req.params.id);
    return res.status(200).json({
      status: "OK",
      message: "Cập nhật trạng thái hoạt động thành công",
      data: user,
    });
  } catch (error) {
    return res.status(400).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

/**
 * Update role status (Admin)
 */
const updateUserRole = async (req, res) => {
  try {
    const { role } = req.body;
    const user = await UserService.updateUserRole(req.params.id, role);
    return res.status(200).json({
      status: "OK",
      message: "Cập nhật vai trò thành công",
      data: user,
    });
  } catch (error) {
    return res.status(400).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

/**
 * Đăng xuất
 */
const logoutUser = async (req, res) => {
  try {
    await UserService.logoutUser(req.cookies.refreshToken || req.body?.refreshToken);

    res.clearCookie("refreshToken", refreshCookieOptions);

    return res.status(200).json({
      status: "OK",
      message: "Đăng xuất thành công",
    });
  } catch (error) {
    return res.status(400).json({
      status: "ERR",
      message: error.message || error,
    });
  }
};

module.exports = {
  createUser,
  loginUser,
  refreshToken,
  getProfile,
  updateAvatar,
  updateProfile,
  changePassword,
  getAllUsers,
  toggleUserActive,
  updateUserRole,
  logoutUser,
};
