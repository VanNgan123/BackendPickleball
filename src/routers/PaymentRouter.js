const express = require("express");
const router = express.Router();

const paymentController = require("../controllers/PaymentController");
const { authMiddleware } = require("../middleware/authMiddleware");

router.post(
  "/vnpay/create-payment-url",
  authMiddleware,
  paymentController.createVNPayUrl
);

router.get("/vnpay/return", paymentController.vnpayReturn);

router.get("/vnpay/ipn", paymentController.vnpayIpn);

module.exports = router;
