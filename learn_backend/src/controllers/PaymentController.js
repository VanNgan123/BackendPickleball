const mongoose = require("mongoose");
const Order = require("../models/Order");
const PaymentAttempt = require("../models/PaymentAttempt");
const ZaloPayService = require("../services/ZaloPayService");
const OrderService = require("../services/OrderServices");
const logger = require("../config/logger");

/**
 * Tạo liên kết thanh toán ZaloPay (Gateway / QR Code)
 */
const createZaloPayUrl = async (req, res) => {
  try {
    const { orderId } = req.body;
    const userId = req.user.id;

    const order = await Order.findById(orderId).populate("items.productId");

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

    if (order.paymentMethod !== "ZaloPay") {
      return res.status(400).json({
        status: "ERR",
        message: "Đơn hàng này không sử dụng phương thức ZaloPay",
      });
    }

    if (order.paymentStatus === "Paid") {
      return res.status(400).json({
        status: "ERR",
        message: "Đơn hàng đã được thanh toán",
      });
    }

    if (order.status === "Cancelled") {
      return res.status(400).json({
        status: "ERR",
        message: "Đơn hàng đã bị hủy, không thể thanh toán",
      });
    }

    // Hủy các attempt Pending cũ của đơn hàng này để tránh duplicate rác
    await PaymentAttempt.updateMany(
      { orderId: order._id, status: "Pending" },
      { $set: { status: "Expired" } }
    );

    const attemptId = new mongoose.Types.ObjectId();
    const datePrefix = ZaloPayService.formatDateYYMMDD(new Date());
    // Format chuẩn ZaloPay v2: yyMMdd_xxx (tối đa 40 ký tự)
    const appTransId = `${datePrefix}_${attemptId.toString()}`;

    const clientUrl = process.env.CLIENT_URL || "http://localhost:5173";
    const zaloReturnUrl =
      process.env.ZALOPAY_RETURN_URL ||
      `${clientUrl}/payment-result?provider=ZaloPay`;

    const items = (order.items || []).map((item) => ({
      itemid: item.productId?._id?.toString() || item.productId?.toString() || "item",
      itemname: item.productId?.name || "Pickleball Item",
      itemprice: item.price,
      itemquantity: item.qty,
    }));

    const embedData = {
      redirecturl: zaloReturnUrl,
      orderId: order._id.toString(),
    };

    const paymentAttempt = await PaymentAttempt.create({
      _id: attemptId,
      orderId: order._id,
      userId: order.userId,
      provider: "ZaloPay",
      txnRef: appTransId,
      amount: order.total,
      status: "Pending",
      expiresAt: new Date(Date.now() + 15 * 60 * 1000),
    });

    const result = await ZaloPayService.createPaymentOrder({
      appTransId,
      appUser: userId.toString(),
      amount: order.total,
      description: `Thanh toan don hang #${order._id}`,
      items,
      embedData,
    });

    if (result.return_code !== 1) {
      logger.error({ result, orderId: order._id }, "ZaloPay create order error");
      return res.status(400).json({
        status: "ERR",
        message:
          result.return_message || "Không thể tạo liên kết thanh toán ZaloPay",
        subMessage: result.sub_return_message,
      });
    }

    return res.json({
      status: "OK",
      paymentUrl: result.order_url,
      orderUrl: result.order_url,
      zpTransToken: result.zp_trans_token,
    });
  } catch (error) {
    logger.error({ err: error }, "Error creating ZaloPay payment URL");
    return res.status(500).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * ZaloPay Return URL — Browser redirect callback
 */
const zaloPayReturn = async (req, res) => {
  const clientUrl = process.env.CLIENT_URL || "http://localhost:5173";

  try {
    const { apptransid, status } = req.query;

    if (!apptransid) {
      return res.redirect(
        `${clientUrl}/payment-result?status=failed&reason=missing_trans_id&provider=ZaloPay`
      );
    }

    const paymentAttempt = await PaymentAttempt.findOne({ txnRef: apptransid });

    if (!paymentAttempt) {
      return res.redirect(
        `${clientUrl}/payment-result?status=failed&reason=attempt_not_found&provider=ZaloPay`
      );
    }

    const orderId = paymentAttempt.orderId.toString();

    // status: 1 = thành công
    if (String(status) === "1") {
      return res.redirect(
        `${clientUrl}/payment-result?status=success&orderId=${orderId}&provider=ZaloPay`
      );
    }

    return res.redirect(
      `${clientUrl}/payment-result?status=failed&orderId=${orderId}&provider=ZaloPay`
    );
  } catch (error) {
    logger.error({ err: error }, "Error handling ZaloPay return");
    return res.redirect(
      `${clientUrl}/payment-result?status=failed&reason=server_error&provider=ZaloPay`
    );
  }
};

/**
 * ZaloPay Callback / Webhook — Server-to-server IPN callback (Nguồn tin cậy duy nhất)
 */
const zaloPayCallback = async (req, res) => {
  try {
    const { data: dataStr, mac: reqMac } = req.body || {};

    if (!dataStr || !reqMac) {
      return res.json({
        return_code: -1,
        return_message: "Missing data or mac",
      });
    }

    const isValidSignature = ZaloPayService.verifyCallbackSignature(
      dataStr,
      reqMac
    );

    if (!isValidSignature) {
      logger.warn({ reqBody: req.body }, "ZaloPay callback: invalid mac signature");
      return res.json({
        return_code: -1,
        return_message: "mac not equal",
      });
    }

    const dataJson = JSON.parse(dataStr);
    const {
      app_trans_id: appTransId,
      amount,
      zp_trans_id: zpTransId,
    } = dataJson;

    const paymentAttempt = await PaymentAttempt.findOne({ txnRef: appTransId });

    if (!paymentAttempt) {
      logger.error({ appTransId }, "ZaloPay callback: PaymentAttempt not found");
      return res.json({
        return_code: -1,
        return_message: "Payment attempt not found",
      });
    }

    const order = await Order.findById(paymentAttempt.orderId);

    if (!order) {
      logger.error(
        { orderId: paymentAttempt.orderId },
        "ZaloPay callback: Order not found"
      );
      return res.json({
        return_code: -1,
        return_message: "Order not found",
      });
    }

    // Kiểm tra số tiền
    if (
      Number(amount) !== paymentAttempt.amount ||
      Number(amount) !== order.total
    ) {
      logger.error(
        { amount, attemptAmount: paymentAttempt.amount, orderTotal: order.total },
        "ZaloPay callback: Invalid amount"
      );
      return res.json({
        return_code: -1,
        return_message: "Invalid amount",
      });
    }

    // Idempotency: nếu đơn hoặc attempt đã được đánh dấu Paid
    if (order.paymentStatus === "Paid" || paymentAttempt.status === "Paid") {
      return res.json({
        return_code: 1,
        return_message: "Order or payment already confirmed",
      });
    }

    // Ghi nhận thanh toán thành công atomic qua markOrderAsPaid
    await OrderService.markOrderAsPaid(order._id, {
      provider: "ZaloPay",
      transactionId: String(zpTransId),
      bankCode: dataJson.bank_code || "",
      cardType: dataJson.channel ? `Channel ${dataJson.channel}` : "ZaloPay",
      responseCode: "1",
      transactionStatus: "Success",
      payDate: String(dataJson.server_time || Date.now()),
      rawData: dataJson,
    });

    // Cập nhật trạng thái PaymentAttempt
    await PaymentAttempt.findOneAndUpdate(
      { _id: paymentAttempt._id, status: "Pending" },
      {
        $set: {
          status: "Paid",
          transactionNo: String(zpTransId),
          responseCode: "1",
          transactionStatus: "Success",
          rawData: dataJson,
          paidAt: new Date(),
        },
      }
    );

    logger.info(
      { orderId: order._id, appTransId, zpTransId },
      "ZaloPay order marked as Paid successfully"
    );

    return res.json({
      return_code: 1,
      return_message: "success",
    });
  } catch (error) {
    logger.error({ err: error }, "ZaloPay callback error");
    return res.json({
      return_code: 0,
      return_message: error.message,
    });
  }
};

module.exports = {
  createZaloPayUrl,
  zaloPayReturn,
  zaloPayCallback,
};
