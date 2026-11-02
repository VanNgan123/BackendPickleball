const express = require("express");
const router = express.Router();

const paymentController = require("../controllers/PaymentController");
const { authMiddleware } = require("../middleware/authMiddleware");

// ─── ZaloPay Endpoints ───────────────────────────────────────────────────
router.post(
  "/zalopay/create-payment-url",
  authMiddleware,
  paymentController.createZaloPayUrl
);

router.get("/zalopay/return", paymentController.zaloPayReturn);

router.post("/zalopay/callback", paymentController.zaloPayCallback);

module.exports = router;
