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
  "VNPAY_TMN_CODE",
  "VNPAY_HASH_SECRET",
  "VNPAY_URL",
  "VNPAY_RETURN_URL",
  "VNPAY_IPN_URL",
];

const validateEnv = () => {
  const missingEnvs = [];

  requiredEnvs.forEach((env) => {
    if (!process.env[env]) {
      missingEnvs.push(env);
    }
  });

  if (missingEnvs.length > 0) {
    throw new Error(
      `❌ Missing required environment variables: ${missingEnvs.join(", ")}`
    );
  }

  logger.info("All environment variables validated successfully");
};

module.exports = validateEnv;
