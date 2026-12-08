const Joi = require("joi");

// Schema địa chỉ giao hàng
const shippingAddressSchema = Joi.object({
    fullName: Joi.string().min(2).max(100).required().messages({
        "string.empty": "Họ tên không được để trống",
        "any.required": "Họ tên là bắt buộc",
    }),
    phone: Joi.string()
        .pattern(/^[0-9]{10,11}$/)
        .required()
        .messages({
            "string.pattern.base": "Số điện thoại phải có 10-11 chữ số",
            "any.required": "Số điện thoại là bắt buộc",
        }),
    address: Joi.string().required().messages({
        "string.empty": "Địa chỉ không được để trống",
        "any.required": "Địa chỉ là bắt buộc",
    }),
    city: Joi.string().optional(),
    district: Joi.string().optional(),
    ward: Joi.string().optional(),
});

// Schema item trong đơn hàng
const orderItemSchema = Joi.object({
    productId: Joi.string().required().messages({
        "string.empty": "ID sản phẩm không được để trống",
        "any.required": "ID sản phẩm là bắt buộc",
    }),
    qty: Joi.number().integer().min(1).required().messages({
        "number.base": "Số lượng phải là số",
        "number.min": "Số lượng phải ít nhất là 1",
        "any.required": "Số lượng là bắt buộc",
    }),
    // Tuy chon o day; OrderServices moi bat buoc theo tung san pham co `sizes`
    size: Joi.string().trim().max(20).allow("").messages({
        "string.base": "Size phải là chuỗi",
        "string.max": "Size không được dài quá 20 ký tự",
    }),
});

// Schema tạo đơn hàng
const createOrderSchema = Joi.object({
    items: Joi.array().items(orderItemSchema).min(1).required().messages({
        "array.min": "Đơn hàng phải có ít nhất 1 sản phẩm",
        "any.required": "Danh sách sản phẩm là bắt buộc",
    }),
    shippingAddress: shippingAddressSchema.required().messages({
        "any.required": "Địa chỉ giao hàng là bắt buộc",
    }),
    paymentMethod: Joi.string()
        .valid("COD", "ZaloPay")
        .default("COD")
        .messages({
            "any.only":
                "Phương thức thanh toán phải là COD hoặc ZaloPay",
        }),
    couponCode: Joi.string().allow(null, "").optional(),
});

// Schema tạo đơn hàng từ giỏ hàng
const createOrderFromCartSchema = Joi.object({
    shippingAddress: shippingAddressSchema.required().messages({
        "any.required": "Địa chỉ giao hàng là bắt buộc",
    }),
    paymentMethod: Joi.string()
        .valid("COD", "ZaloPay")
        .default("COD"),
    couponCode: Joi.string().allow(null, "").optional(),
});

const agentCartQuoteSchema = Joi.object({
    couponCode: Joi.string().trim().max(50).allow(null, "").optional(),
});

const agentCheckoutPreviewSchema = Joi.object({
    shippingAddress: shippingAddressSchema.required().messages({
        "any.required": "Địa chỉ giao hàng là bắt buộc",
    }),
    paymentMethod: Joi.string()
        .valid("COD", "ZaloPay")
        .default("COD"),
    couponCode: Joi.string().trim().max(50).allow(null, "").optional(),
    // "Mua ngay": chi dat cac dong gio hang nay; bo trong = dat ca gio hang
    items: Joi.array()
        .items(
            Joi.object({
                productId: Joi.string().hex().length(24).required().messages({
                    "string.hex": "ID sản phẩm không hợp lệ",
                    "string.length": "ID sản phẩm không hợp lệ",
                    "any.required": "ID sản phẩm là bắt buộc",
                }),
                size: Joi.string().trim().max(20).allow("").default(""),
            })
        )
        .max(20)
        .optional(),
});

const agentCheckoutConfirmSchema = Joi.object({
    confirmationToken: Joi.string()
        .hex()
        .length(64)
        .required()
        .messages({
            "string.hex": "Mã xác nhận không hợp lệ",
            "string.length": "Mã xác nhận không hợp lệ",
            "any.required": "Mã xác nhận là bắt buộc",
        }),
});

// Schema cập nhật trạng thái đơn hàng
const updateOrderStatusSchema = Joi.object({
    status: Joi.string()
        .valid("Pending", "Confirmed", "Shipping", "Completed", "Cancelled")
        .optional()
        .messages({
            "any.only":
                "Trạng thái phải là Pending, Confirmed, Shipping, Completed hoặc Cancelled",
        }),
    paymentStatus: Joi.string()
        .valid("Unpaid", "Paid", "Failed", "Refunded")
        .optional()
        .messages({
            "any.only":
                "Trạng thái thanh toán phải là Unpaid, Paid, Failed hoặc Refunded",
        }),
})
    .or("status", "paymentStatus")
    .messages({
        "object.missing":
            "Cần truyền trạng thái đơn hàng hoặc trạng thái thanh toán",
    });

module.exports = {
    createOrderSchema,
    createOrderFromCartSchema,
    agentCartQuoteSchema,
    agentCheckoutPreviewSchema,
    agentCheckoutConfirmSchema,
    updateOrderStatusSchema,
};
