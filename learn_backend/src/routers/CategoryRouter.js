const express = require("express");
const router = express.Router();

const categoryController = require("../controllers/CategoryController");
const {
  authMiddleware,
  Admin,
} = require("../middleware/authMiddleware");
const {
  uploadCategoryImage,
  handleMulterError,
  processUploadedImages,
} = require("../middleware/uploadMiddleware");
const {
  validateParams,
} = require("../middleware/validateMiddleware");
const {
  mongoIdSchema,
} = require("../validators/commonValidator");

// Public
router.get("/", categoryController.getAll);

router.get(
  "/:id",
  validateParams(mongoIdSchema),
  categoryController.getOne
);

// Admin
router.post(
  "/",
  authMiddleware,
  Admin,
  uploadCategoryImage,
  processUploadedImages,
  handleMulterError,
  categoryController.create
);

router.put(
  "/:id",
  authMiddleware,
  Admin,
  validateParams(mongoIdSchema),
  uploadCategoryImage,
  processUploadedImages,
  handleMulterError,
  categoryController.update
);

router.delete(
  "/:id",
  authMiddleware,
  Admin,
  validateParams(mongoIdSchema),
  categoryController.remove
);

module.exports = router;