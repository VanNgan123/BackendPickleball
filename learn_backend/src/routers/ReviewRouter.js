const express = require("express");
const router = express.Router();
const ReviewController = require("../controllers/ReviewController");
const { authMiddleware, Admin, Staff } = require("../middleware/authMiddleware");
const { uploadReviewImages, handleMulterError, processUploadedImages } = require("../middleware/uploadMiddleware");

// User routes
router.post(
  "/",
  authMiddleware,
  uploadReviewImages,
  processUploadedImages,
  handleMulterError,
  ReviewController.createReview
);
router.get("/product/:productId", ReviewController.getProductReviews);
router.get("/rating/:productId", ReviewController.getProductRating);

// Staff routes (Admin, Manager, Support)
router.get("/", authMiddleware, Staff, ReviewController.getAllReviews);
router.put("/:reviewId/status", authMiddleware, Staff, ReviewController.updateReviewStatus);
router.put("/:reviewId/reply", authMiddleware, Staff, ReviewController.addAdminReply);
router.delete("/:reviewId", authMiddleware, Admin, ReviewController.deleteReview);

module.exports = router;
