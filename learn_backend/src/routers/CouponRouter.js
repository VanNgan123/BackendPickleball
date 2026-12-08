const express = require("express");
const router = express.Router();
const CouponController = require("../controllers/CouponController");
const { authMiddleware, Admin, Staff } = require("../middleware/authMiddleware");

// User routes
router.post("/validate", authMiddleware, CouponController.validateCoupon);
router.post("/calculate-discount", authMiddleware, CouponController.calculateDiscount);

// Staff doc duoc danh sach coupon de tu van khach; chi Admin duoc ghi.
router.get("/", authMiddleware, Staff, CouponController.getAllCoupons);

// Admin routes
router.post("/", authMiddleware, Admin, CouponController.createCoupon);
router.get("/:id", CouponController.getCouponById);
router.put("/:id", authMiddleware, Admin, CouponController.updateCoupon);
router.delete("/:id", authMiddleware, Admin, CouponController.deleteCoupon);

module.exports = router;
