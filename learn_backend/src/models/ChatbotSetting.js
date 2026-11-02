const mongoose = require("mongoose");

const chatbotSettingSchema = new mongoose.Schema(
  {
    enabled: {
      type: Boolean,
      default: true,
    },
    mode: {
      type: String,
      enum: ["ai", "staff", "offline"],
      default: "ai",
    },
    offlineMessage: {
      type: String,
      default:
        "Hiện chatbot đang tạm ngưng. Nhân viên hỗ trợ sẽ phản hồi bạn sớm nhất.",
    },
    staffReplyMessage: {
      type: String,
      default:
        "Chế độ hỗ trợ nhân viên đang hoạt động. Nhân viên sẽ trả lời bạn trong giây lát.",
    },
    updatedBy: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      default: null,
    },
  },
  { timestamps: true }
);

chatbotSettingSchema.index({ _id: 1 });

module.exports = mongoose.model("ChatbotSetting", chatbotSettingSchema);
