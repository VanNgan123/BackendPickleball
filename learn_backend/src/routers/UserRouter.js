const express = require("express");
const router = express.Router();
const userController = require("../controllers/UserController");
const { authMiddleware, AdminOnly } = require("../middleware/authMiddleware");
const { authLimiter } = require("../middleware/rateLimiter");
const { validateBody } = require("../middleware/validateMiddleware");
const { uploadUserAvatar, handleMulterError, processUploadedImages } = require("../middleware/uploadMiddleware");
const {
    registerSchema,
    loginSchema,
    changePasswordSchema,
} = require("../validators/userValidator");

router.post(
    "/register",
    authLimiter,
    validateBody(registerSchema),
    userController.createUser
);

router.post(
    "/login",
    authLimiter,
    validateBody(loginSchema),
    userController.loginUser
);

router.post(
    "/refresh-token",
    userController.refreshToken
);

router.post(
    "/logout",
    userController.logoutUser
);

router.get("/profile", authMiddleware, userController.getProfile);

// Upload avatar
router.put(
    "/avatar",
    authMiddleware,
    uploadUserAvatar,
    processUploadedImages,
    handleMulterError,
    userController.updateAvatar
);

// Cập nhật profile
router.put(
    "/profile",
    authMiddleware,
    userController.updateProfile
);

// Đổi mật khẩu
router.put(
    "/change-password",
    authMiddleware,
    validateBody(changePasswordSchema),
    userController.changePassword
);

// Admin Only: Quản lý user
router.get(
    "/admin/all",
    authMiddleware,
    AdminOnly,
    userController.getAllUsers
);

router.put(
    "/admin/:id/toggle-active",
    authMiddleware,
    AdminOnly,
    userController.toggleUserActive
);

router.put(
    "/admin/:id/role",
    authMiddleware,
    AdminOnly,
    userController.updateUserRole
);

module.exports = router;