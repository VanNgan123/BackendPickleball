const Joi = require("joi");

const productId = Joi.string().hex().length(24).required().messages({
  "string.empty": "ID sản phẩm không được để trống",
  "string.hex": "ID sản phẩm không hợp lệ",
  "string.length": "ID sản phẩm không hợp lệ",
  "any.required": "ID sản phẩm là bắt buộc",
});

// Size la tuy chon o tang validate; CartService moi la noi bat buoc theo tung san pham
// (san pham co `sizes` thi thieu size se bi tu choi voi thong bao ro rang).
const size = Joi.string().trim().max(20).allow("").messages({
  "string.base": "Size phải là chuỗi",
  "string.max": "Size không được dài quá 20 ký tự",
});

const addToCartSchema = Joi.object({
  productId,
  qty: Joi.number().integer().min(1).default(1).messages({
    "number.base": "Số lượng phải là số",
    "number.integer": "Số lượng phải là số nguyên",
    "number.min": "Số lượng phải ít nhất là 1",
  }),
  size,
});

const updateCartItemSchema = Joi.object({
  productId,
  qty: Joi.number().integer().min(0).required().messages({
    "number.base": "Số lượng phải là số",
    "number.integer": "Số lượng phải là số nguyên",
    "number.min": "Số lượng không được âm",
    "any.required": "Số lượng là bắt buộc",
  }),
  size,
});

const cartProductIdParamSchema = Joi.object({
  productId,
});

module.exports = {
  addToCartSchema,
  updateCartItemSchema,
  cartProductIdParamSchema,
};
