const mongoose = require("mongoose");
const Order = require("../models/Order");
const PaymentAttempt = require("../models/PaymentAttempt");
const ZaloPayService = require("../services/ZaloPayService");
const OrderService = require("../services/OrderServices");
const logger = require("../config/logger");

// Thoi han moi link thanh toan ZaloPay (15 phut, trong khoang 300..2592000 giay ZaloPay cho phep)
const PAYMENT_LINK_TTL_MS = 15 * 60 * 1000;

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

    const now = Date.now();
    if (order.paymentExpiresAt && order.paymentExpiresAt.getTime() <= now) {
      return res.status(400).json({
        status: "ERR",
        message: "Đơn hàng đã hết thời hạn thanh toán. Vui lòng đặt lại đơn mới.",
      });
    }

    // Link thanh toan song PAYMENT_LINK_TTL_MS; don phai giu (giu kho) it nhat bang link,
    // tranh truong hop khach tra tien sau khi cron da huy don.
    // Link cu van de "Pending" vi khach co the van dang mo va tra bang link cu;
    // cron doi soat se hoi ZaloPay tung link va tu chuyen Expired khi het han.
    const linkExpiresAt = new Date(now + PAYMENT_LINK_TTL_MS);
    if (!order.paymentExpiresAt || order.paymentExpiresAt < linkExpiresAt) {
      await Order.updateOne(
        { _id: order._id, paymentStatus: "Unpaid", status: { $ne: "Cancelled" } },
        { $set: { paymentExpiresAt: linkExpiresAt } }
      );
    }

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
      expiresAt: linkExpiresAt,
    });

    // "zalopayapp" (mac dinh): cong ZaloPay hien thang ma QR de quet bang app ZaloPay
    // (ban Sandbox khi dev). Dat ZALOPAY_BANK_CODE= (rong) de hien man chon phuong thuc
    // (QR, the ATM, the quoc te...).
    const bankCode =
      process.env.ZALOPAY_BANK_CODE !== undefined
        ? process.env.ZALOPAY_BANK_CODE.trim()
        : "zalopayapp";

    const result = await ZaloPayService.createPaymentOrder({
      appTransId,
      appUser: userId.toString(),
      amount: order.total,
      description: `Thanh toan don hang #${order._id}`,
      items,
      embedData,
      bankCode,
      expireDurationSeconds: PAYMENT_LINK_TTL_MS / 1000,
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

    // Chi tin trang thai tren URL khi checksum (ky bang key2) hop le.
    // Trang ket qua van doi backend xac nhan (callback / doi soat) moi bao "da thanh toan".
    if (!ZaloPayService.verifyRedirectChecksum(req.query)) {
      logger.warn({ apptransid }, "ZaloPay return: invalid checksum");
      return res.redirect(
        `${clientUrl}/payment-result?status=failed&orderId=${orderId}&reason=invalid_checksum&provider=ZaloPay`
      );
    }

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

    // Khach da tra tien nhung don da bi huy (vd: het han giu hang): ghi nhan giao dich
    // de doi soat/hoan tien thu cong, khong mo lai don tu dong.
    if (order.status === "Cancelled") {
      await PaymentAttempt.findOneAndUpdate(
        { _id: paymentAttempt._id, status: { $ne: "Paid" } },
        {
          $set: {
            status: "Paid",
            transactionNo: String(zpTransId),
            responseCode: "1",
            transactionStatus: "PaidAfterCancel",
            rawData: dataJson,
            paidAt: new Date(),
          },
        }
      );
      logger.error(
        { orderId: order._id, appTransId, zpTransId, amount },
        "ZaloPay callback: payment received for CANCELLED order - manual refund required"
      );
      return res.json({ return_code: 1, return_message: "success" });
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

    // Cập nhật trạng thái PaymentAttempt (ke ca link cu da het han nhung khach van tra)
    await PaymentAttempt.findOneAndUpdate(
      { _id: paymentAttempt._id, status: { $ne: "Paid" } },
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
