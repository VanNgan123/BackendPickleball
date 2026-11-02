const User = require("../models/User");
const bcrypt = require("bcrypt");
const crypto = require("crypto");
const RefreshSession = require("../models/RefreshSession");
const logger = require("../config/logger");
const {
  generateTokenPair,
  verifyRefreshToken,
  generateAccessToken,
} = require("./JwtServices");
const { deleteImageFile } = require("../middleware/uploadMiddleware");

const REFRESH_TOKEN_DURATION = 7 * 24 * 60 * 60 * 1000;

const hashToken = (token) =>
  crypto
    .createHash("sha256")
    .update(token)
    .digest("hex");

/**
 * Tạo user mới
 */
const createUser = async (name, email, password, phone) => {
  try {
    if (!password) {
      throw new Error("Password is required");
    }
    const checkUser = await User.findOne({ email: email });

    if (checkUser) throw new Error("Email already exist");

    const hashedPassword = await bcrypt.hash(password, 10);
    const createdUser = await User.create({
      name,
      email,
      password: hashedPassword,
      phone,
    });

    // Không trả về password
    const userResponse = createdUser.toObject();
    delete userResponse.password;

    return {
      status: "OK",
      message: "User created successfully",
      data: userResponse,
    };
  } catch (error) {
    logger.error({ err: error }, "Failed to create user");
    throw error;
  }
};

/**
 * Đăng nhập user - trả về cả access_token và refresh_token
 */
const loginUser = async (email, password, metadata = {}) => {
  try {
    const user = await User.findOne({ email });
    if (!user) throw new Error("Email hoặc mật khẩu không đúng");

    if (!user.isActive) throw new Error("Tài khoản đã bị vô hiệu hóa");

    const comparePassword = await bcrypt.compare(password, user.password);
    if (!comparePassword) throw new Error("Email hoặc mật khẩu không đúng");

    // Tạo cặp tokens
    const tokens = generateTokenPair({
      id: user.id,
      role: user.role,
    });

    await RefreshSession.create({
      userId: user._id,
      tokenHash: hashToken(tokens.refreshToken),
      userAgent: metadata.userAgent || null,
      ipAddress: metadata.ipAddress || null,
      expiresAt: new Date(Date.now() + REFRESH_TOKEN_DURATION),
    });

    return {
      status: "OK",
      message: "Đăng nhập thành công",
      accessToken: tokens.accessToken,
      refreshToken: tokens.refreshToken,
      user: {
        id: user.id,
        name: user.name,
        email: user.email,
        role: user.role,
        avatar: user.avatar,
      },
    };
  } catch (error) {
    logger.error({ err: error, email }, "Failed to login user");
    throw error;
  }
};

/**
 * Refresh access token bằng refresh token
 */
const refreshAccessToken = async (refreshToken, metadata = {}) => {
  try {
    if (!refreshToken) {
      throw new Error("Không có refresh token");
    }

    const decoded = verifyRefreshToken(refreshToken);
    const userId = decoded.payload.id;

    // Kiểm tra user còn tồn tại và active
    const user = await User.findById(userId);
    if (!user || !user.isActive) {
      throw new Error("Phiên đăng nhập không hợp lệ");
    }

    // Tạo cặp tokens mới
    const tokens = generateTokenPair({
      id: user.id,
      role: user.role,
    });

    const session = await RefreshSession.findOneAndUpdate(
      {
        userId,
        tokenHash: hashToken(refreshToken),
        revokedAt: null,
        expiresAt: { $gt: new Date() },
      },
      {
        $set: {
          tokenHash: hashToken(tokens.refreshToken),
          userAgent: metadata.userAgent || null,
          ipAddress: metadata.ipAddress || null,
          expiresAt: new Date(Date.now() + REFRESH_TOKEN_DURATION),
        },
      },
      { new: true }
    );

    if (!session) {
      throw new Error("Refresh token đã hết hạn hoặc bị thu hồi");
    }

    return {
      status: "OK",
      accessToken: tokens.accessToken,
      refreshToken: tokens.refreshToken,
    };
  } catch (error) {
    logger.error({ err: error }, "Failed to refresh access token");
    throw error;
  }
};

/**
 * Lấy thông tin user theo ID
 */
const getUserById = async (id) => {
  const user = await User.findById(id).select("-password");
  if (!user) throw new Error("User không tồn tại");
  return user;
};

/**
 * Cập nhật avatar cho user
 */
const updateAvatar = async (userId, avatarUrl) => {
  const user = await User.findById(userId);
  if (!user) throw new Error("User không tồn tại");

  // Xoá avatar cũ nếu có
  if (user.avatar) {
    deleteImageFile(user.avatar);
  }

  user.avatar = avatarUrl;
  await user.save();

  const userResponse = user.toObject();
  delete userResponse.password;
  return userResponse;
};

/**
 * Cập nhật thông tin profile
 */
const updateProfile = async (userId, data) => {
  const user = await User.findById(userId);
  if (!user) throw new Error("User không tồn tại");

  if (data.name) user.name = data.name;
  if (data.phone) user.phone = data.phone;
  if (data.address) user.address = data.address;

  await user.save();

  const userResponse = user.toObject();
  delete userResponse.password;
  return userResponse;
};

/**
 * Đổi mật khẩu user
 */
const changePassword = async (userId, oldPassword, newPassword) => {
  const user = await User.findById(userId);
  if (!user) throw new Error("User không tồn tại");

  const comparePassword = await bcrypt.compare(oldPassword, user.password);
  if (!comparePassword) throw new Error("Mật khẩu cũ không chính xác");

  const hashedNewPassword = await bcrypt.hash(newPassword, 10);
  user.password = hashedNewPassword;
  await user.save();

  return { message: "Đổi mật khẩu thành công" };
};

/**
 * Lấy tất cả user (Admin)
 */
const getAllUsers = async () => {
  const users = await User.find().select("-password").sort({ createdAt: -1 });
  return users;
};

/**
 * Toggle trạng thái active/inactive của user (Admin)
 */
const toggleUserActive = async (userId) => {
  const user = await User.findById(userId);
  if (!user) throw new Error("User không tồn tại");

  user.isActive = !user.isActive;
  await user.save();

  const userResponse = user.toObject();
  delete userResponse.password;
  return userResponse;
};

/**
 * Cập nhật vai trò user (Admin)
 */
const updateUserRole = async (userId, role) => {
  const user = await User.findById(userId);
  if (!user) throw new Error("User không tồn tại");

  if (!["customer", "staff", "admin"].includes(role)) {
    throw new Error("Vai trò không hợp lệ (chỉ chấp nhận: customer, staff, admin)");
  }

  user.role = role;
  await user.save();

  const userResponse = user.toObject();
  delete userResponse.password;
  return userResponse;
};

/**
 * Đăng xuất user (thu hồi session)
 */
const logoutUser = async (refreshToken) => {
  if (!refreshToken) return;

  await RefreshSession.findOneAndUpdate(
    {
      tokenHash: hashToken(refreshToken),
      revokedAt: null,
    },
    {
      $set: {
        revokedAt: new Date(),
      },
    }
  );
};

module.exports = {
  createUser,
  loginUser,
  refreshAccessToken,
  getUserById,
  updateAvatar,
  updateProfile,
  changePassword,
  getAllUsers,
  toggleUserActive,
  updateUserRole,
  logoutUser,
};
