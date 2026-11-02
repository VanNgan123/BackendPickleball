const dotenv = require("dotenv");
const logger = require("./logger");
dotenv.config();

// Validate required environment variables
const requiredEnvs = [
  "PORT",
  "MONGO_DB",
  "ACCESS_TOKEN",
  "REFRESH_TOKEN",
  "CLIENT_URL",
];

const validateEnv = () => {
  const missingEnvs = [];

  requiredEnvs.forEach((env) => {
    if (!process.env[env]) {
      missingEnvs.push(env);
    }
  });

  // Khi chạy production, bắt buộc phải có thông tin xác thực cổng ZaloPay thật
  if (process.env.NODE_ENV === "production") {
    const requiredZaloPayEnvs = ["ZALOPAY_APP_ID", "ZALOPAY_KEY1", "ZALOPAY_KEY2"];
    requiredZaloPayEnvs.forEach((env) => {
      if (!process.env[env]) {
        missingEnvs.push(env);
      }
    });
  }

  if (missingEnvs.length > 0) {
    throw new Error(
      `❌ Missing required environment variables: ${missingEnvs.join(", ")}`
    );
  }

  logger.info("All environment variables validated successfully");
};

module.exports = validateEnv;
