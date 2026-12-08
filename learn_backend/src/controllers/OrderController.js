const orderService = require("../services/OrderServices");
const agentCheckoutService = require("../services/AgentCheckoutService");

const getAgentCartQuote = async (req, res) => {
  try {
    const quote = await agentCheckoutService.getCartQuote(
      req.user.id,
      req.body.couponCode || null
    );
    return res.json({ status: "OK", data: quote });
  } catch (error) {
    return res.status(400).json({ status: "ERR", message: error.message });
  }
};

const createAgentCheckoutPreview = async (req, res) => {
  try {
    const preview = await agentCheckoutService.createOrderPreview({
      userId: req.user.id,
      shippingAddress: req.body.shippingAddress,
      paymentMethod: req.body.paymentMethod,
      couponCode: req.body.couponCode || null,
      selection: req.body.items || [],
    });
    return res.status(201).json({
      status: "OK",
      message: "Đã tạo bản xem trước đơn hàng. Chưa có đơn hàng nào được tạo.",
      data: preview,
    });
  } catch (error) {
    return res.status(400).json({ status: "ERR", message: error.message });
  }
};

const confirmAgentCheckout = async (req, res) => {
  try {
    const result = await agentCheckoutService.confirmOrderPreview({
      userId: req.user.id,
      confirmationToken: req.body.confirmationToken,
    });
    return res.status(result.replayed ? 200 : 201).json({
      status: "OK",
      message: result.replayed
        ? "Đơn hàng đã được tạo từ lần xác nhận trước."
        : "Đặt hàng thành công.",
      replayed: result.replayed,
      data: result.order,
    });
  } catch (error) {
    return res.status(400).json({ status: "ERR", message: error.message });
  }
};

/**
 * Tạo đơn hàng mới
 */
const createOrder = async (req, res) => {
  try {
    const order = await orderService.createOrder({
      ...req.body,
      userId: req.user.id,
    });
    res.status(201).json({
      status: "OK",
      message: "Đặt hàng thành công",
      data: order,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Tạo đơn hàng từ giỏ hàng
 */
const createOrderFromCart = async (req, res) => {
  try {
    const userId = req.user.id;
    const { shippingAddress, paymentMethod, couponCode } = req.body;
    const order = await orderService.createOrderFromCart(
      userId,
      shippingAddress,
      paymentMethod,
      couponCode
    );
    res.status(201).json({
      status: "OK",
      message: "Đặt hàng từ giỏ hàng thành công",
      data: order,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Lấy chi tiết đơn hàng theo ID
 */
const getOrderById = async (req, res) => {
  try {
    const order = await orderService.getOrderById(req.params.id);
    // Kiểm tra quyền: admin, staff hoặc chính chủ sở hữu đơn hàng
    if (
      req.user.role !== "admin" &&
      req.user.role !== "staff" &&
      req.user.id !== order.userId._id.toString()
    ) {
      return res.status(403).json({
        status: "ERR",
        message: "Bạn không có quyền truy cập đơn hàng này.",
      });
    }
    res.json({
      status: "OK",
      data: order,
    });
  } catch (error) {
    res.status(404).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Lấy tất cả đơn hàng (Admin)
 */
const getAllOrders = async (req, res) => {
  try {
    const orders = await orderService.getAllOrders();
    res.json({
      status: "OK",
      data: orders,
    });
  } catch (error) {
    res.status(500).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Lấy đơn hàng của user hiện tại
 */
const getMyOrders = async (req, res) => {
  try {
    const orders = await orderService.getOrdersByUser(req.user.id);
    res.json({
      status: "OK",
      data: orders,
    });
  } catch (error) {
    res.status(404).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Lấy đơn hàng theo userId
 */
const getOrdersByUser = async (req, res) => {
  try {
    const orders = await orderService.getOrdersByUser(req.params.userId);
    res.json({
      status: "OK",
      data: orders,
    });
  } catch (error) {
    res.status(404).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Cập nhật trạng thái đơn hàng (Admin)
 */
const updateOrderStatus = async (req, res) => {
  try {
    const order = await orderService.updateOrderStatus(
      req.params.id,
      req.body.status,
      { paymentStatus: req.body.paymentStatus },
    );
    res.json({
      status: "OK",
      message: "Cập nhật trạng thái thành công",
      data: order,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * Xóa đơn hàng (Admin)
 */
const deleteOrder = async (req, res) => {
  try {
    const result = await orderService.deleteOrder(req.params.id);
    res.json({
      status: "OK",
      message: result.message,
    });
  } catch (error) {
    res.status(404).json({
      status: "ERR",
      message: error.message,
    });
  }
};

/**
 * User tự hủy đơn hàng Pending
 */
const cancelMyOrder = async (req, res) => {
  try {
    const order = await orderService.cancelOrderByUser(
      req.params.id,
      req.user.id
    );
    res.json({
      status: "OK",
      message: "Đã hủy đơn hàng thành công",
      data: order,
    });
  } catch (error) {
    res.status(400).json({
      status: "ERR",
      message: error.message,
    });
  }
};

module.exports = {
  getAgentCartQuote,
  createAgentCheckoutPreview,
  confirmAgentCheckout,
  createOrder,
  getAllOrders,
  getOrdersByUser,
  getOrderById,
  getMyOrders,
  updateOrderStatus,
  deleteOrder,
  createOrderFromCart,
  cancelMyOrder,
};
