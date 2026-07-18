// Lightweight logger — silent in production builds.
const isProd = process.env.NODE_ENV === "production";

export const logger = {
  error: (...args) => { if (!isProd) console.error(...args); },
  warn: (...args) => { if (!isProd) console.warn(...args); },
  info: (...args) => { if (!isProd) console.info(...args); },
  debug: (...args) => { if (!isProd) console.debug(...args); },
};

export default logger;
