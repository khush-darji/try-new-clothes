const expoConfig = require("eslint-config-expo/flat");

module.exports = [
  { ignores: [".expo/**", ".maestro/**", "node_modules/**", "expo-env.d.ts"] }, // .maestro scripts run in Maestro's GraalJS, not Node/RN
  ...expoConfig,
];
