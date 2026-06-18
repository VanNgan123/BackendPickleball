const Order = require("../models/Order");
const VNPayService = require("../services/VNPayService");
const OrderService = require("../services/OrderServices");

const getIpAddress = (req) => {
  const forwarded = req.headers["x-forwarded-for"];

  if (forwarded) {
    return forwarded.split(",")[0];
  }

  return req.socket?.remoteAddress || "127.0.0.1";
};

const createVNPayUrl = async (req, res) => {
  try {
    const { orderId } = req.body;
    const userId = req.user.id;

    const order = await Order.findById(orderId);

    if (!order) {
      return res.status(404).json({
        status: "ERR",
        message: "Không tìm thấy đơn hàng",
      });
    }

    if (order.userId.toString() !== userId.toString()) {
      return res.status(403).json({
        status: "ERR",
        message: "Bạn không có quyền thanh toán đơn hàng này",
      });
    }

    if (order.paymentMethod !== "VNPay") {
      return res.status(400).json({
        status: "ERR",
        message: "Đơn hàng này không sử dụng VNPay",
      });
    }

    if (order.paymentStatus === "Paid") {
      return res.status(400).json({
        status: "ERR",
        message: "Đơn hàng đã được thanh toán",
      });
    }

    const paymentUrl = VNPayService.createPaymentUrl({
      order,
      ipAddr: getIpAddress(req),
    });

    return res.json({
      status: "OK",
      paymentUrl,
    });
  } catch (error) {
    return res.status(500).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * VNPay Return URL — Browser redirect callback
 * CHỈ verify signature và redirect về frontend hiển thị kết quả.
 * KHÔNG ghi trạng thái đơn hàng — để IPN (server-to-server) xử lý.
 * Lý do: Return URL phụ thuộc trình duyệt user (có thể đóng tab, mạng chậm),
 * không đáng tin cậy để làm nguồn xác thực thanh toán.
 */
const vnpayReturn = async (req, res) => {
  const clientUrl = process.env.CLIENT_URL || "http://localhost:5173";

  try {
    const isValidSignature = VNPayService.verifyVNPaySignature(req.query);
    const orderId = req.query.vnp_TxnRef;
    const responseCode = req.query.vnp_ResponseCode;

    if (!isValidSignature) {
      return res.redirect(
        `${clientUrl}/payment-result?status=failed&reason=invalid_signature&orderId=${orderId}`
      );
    }

    if (responseCode === "00") {
      return res.redirect(
        `${clientUrl}/payment-result?status=success&orderId=${orderId}`
      );
    }

    return res.redirect(
      `${clientUrl}/payment-result?status=failed&orderId=${orderId}`
    );
  } catch (error) {
    return res.redirect(
      `${clientUrl}/payment-result?status=failed&reason=server_error`
    );
  }
};

/**
 * VNPay IPN — Server-to-server callback (nguồn tin cậy duy nhất)
 * Đây là nơi DUY NHẤT ghi trạng thái đơn hàng khi thanh toán VNPay.
 * - Verify chữ ký
 * - So sánh số tiền VNPay trả về với order.total (server-calculated)
 * - Dùng atomic update trong markOrderAsPaid để tránh race condition
 * - Khi giao dịch thất bại, cũng dùng atomic update để tránh ghi đè
 */
const vnpayIpn = async (req, res) => {
  try {
    const isValidSignature = VNPayService.verifyVNPaySignature(req.query);

    if (!isValidSignature) {
      return res.json({
        RspCode: "97",
        Message: "Invalid signature",
      });
    }

    const orderId = req.query.vnp_TxnRef;
    const responseCode = req.query.vnp_ResponseCode;
    const transactionStatus = req.query.vnp_TransactionStatus;

    const order = await Order.findById(orderId);

    if (!order) {
      return res.json({
        RspCode: "01",
        Message: "Order not found",
      });
    }

    // So sánh số tiền VNPay trả về với total do server tính
    const amountFromVNPay = Number(req.query.vnp_Amount) / 100;

    if (amountFromVNPay !== order.total) {
      return res.json({
        RspCode: "04",
        Message: "Invalid amount",
      });
    }

    // Đã xử lý rồi → trả về thành công (idempotent)
    if (order.paymentStatus === "Paid") {
      return res.json({
        RspCode: "02",
        Message: "Order already confirmed",
      });
    }

    if (responseCode === "00" && transactionStatus === "00") {
      // Giao dịch thành công — atomic update qua markOrderAsPaid
      await OrderService.markOrderAsPaid(orderId, {
        provider: "VNPay",
        transactionId: req.query.vnp_TransactionNo,
        bankCode: req.query.vnp_BankCode,
        cardType: req.query.vnp_CardType,
        responseCode,
        transactionStatus,
        payDate: req.query.vnp_PayDate,
        rawData: req.query,
      });

      return res.json({
        RspCode: "00",
        Message: "Confirm Success",
      });
    }

    // Giao dịch thất bại — atomic update để tránh ghi đè nếu đã Paid
    await Order.findOneAndUpdate(
      { _id: orderId, paymentStatus: "Unpaid" },
      {
        $set: {
          paymentStatus: "Failed",
          paymentInfo: {
            provider: "VNPay",
            responseCode,
            transactionStatus,
            rawData: req.query,
          },
        },
      }
    );

    return res.json({
      RspCode: "00",
      Message: "Confirm Success",
    });
  } catch (error) {
    return res.json({
      RspCode: "99",
      Message: "Unknown error",
    });
  }
};

module.exports = {
  createVNPayUrl,
  vnpayReturn,
  vnpayIpn,
};
